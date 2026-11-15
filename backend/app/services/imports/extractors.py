"""Content extraction layer — fully independent of the AI/interpretation layer.

Extractors never execute document content: openpyxl runs in read-only mode with
cached values (no formula evaluation, no macros, no external links) and pypdf
only reads text operators (embedded JavaScript is ignored).
"""

from __future__ import annotations

import csv
import io
import logging
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

from app.core.config import Settings
from app.services.imports.errors import ImportError_

logger = logging.getLogger("pulse.imports.extract")

CellValue = str | int | float | bool | datetime | date | time | None


@dataclass
class SheetPreview:
    name: str
    row_count: int
    header_row: int  # 1-based
    headers: list[str]
    sample_rows: list[list[str]]
    top_rows: list[list[str]] = field(default_factory=list)  # first raw rows, to pick another header row


@dataclass
class TabularInspection:
    sheets: list[SheetPreview]
    encoding: str | None = None
    delimiter: str | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass
class TabularData:
    headers: list[str]
    rows: list[tuple[int, list[CellValue]]]  # (1-based source row number, cells)


@dataclass
class TextBlock:
    ref: str  # "Página 2", "Texto"
    text: str


@dataclass
class TextDocument:
    blocks: list[TextBlock]
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(b.text for b in self.blocks)


def display_cell(value: CellValue) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if (value.hour, value.minute, value.second) == (0, 0, 0):
            return value.strftime("%d/%m/%Y")
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _is_blank_row(cells: list[CellValue]) -> bool:
    return all(display_cell(c) == "" for c in cells)


def _detect_header_row(rows: list[list[CellValue]]) -> int:
    """Index (0-based) of the first row that looks like a header line."""
    for idx, row in enumerate(rows[:15]):
        texts = [c for c in row if isinstance(c, str) and c.strip()]
        non_empty = [c for c in row if display_cell(c)]
        if non_empty and len(texts) >= max(1, min(2, len(non_empty))) and len(texts) == len(non_empty):
            return idx
    for idx, row in enumerate(rows):
        if not _is_blank_row(row):
            return idx
    return 0


def _normalize_headers(raw: list[CellValue], width: int) -> list[str]:
    headers: list[str] = []
    seen: dict[str, int] = {}
    for i in range(width):
        name = display_cell(raw[i]) if i < len(raw) else ""
        name = " ".join(name.split())[:80] or f"Coluna {i + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name} ({seen[name]})"
        else:
            seen[name] = 1
        headers.append(name)
    return headers


def _build_table(
    raw_rows: list[list[CellValue]], header_row: int | None, settings: Settings
) -> tuple[int, TabularData]:
    if not raw_rows or all(_is_blank_row(r) for r in raw_rows):
        raise ImportError_("CONTENT_EMPTY", "Não encontramos dados preenchidos neste arquivo.")
    h_idx = (header_row - 1) if header_row else _detect_header_row(raw_rows)
    if h_idx < 0 or h_idx >= len(raw_rows):
        raise ImportError_("INVALID_HEADER_ROW", "A linha de cabeçalho informada não existe.")
    width = max(len(r) for r in raw_rows)
    if width > settings.import_max_columns:
        raise ImportError_(
            "COLUMN_LIMIT_EXCEEDED",
            f"A planilha tem mais de {settings.import_max_columns} colunas.",
        )
    headers = _normalize_headers(raw_rows[h_idx], width)
    data: list[tuple[int, list[CellValue]]] = []
    for offset, row in enumerate(raw_rows[h_idx + 1 :], start=h_idx + 2):
        if _is_blank_row(row):
            continue
        padded = list(row) + [None] * (width - len(row))
        data.append((offset, padded[:width]))
    return h_idx + 1, TabularData(headers=headers, rows=data)


def _top_rows(raw_rows: list[list[CellValue]], limit: int = 10) -> list[list[str]]:
    rows = raw_rows[:limit]
    width = max((len(r) for r in rows), default=0)
    return [[display_cell(c) for c in r] + [""] * (width - len(r)) for r in rows]


def _preview(name: str, raw_rows: list[list[CellValue]], settings: Settings) -> SheetPreview:
    try:
        header_row, table = _build_table(raw_rows, None, settings)
    except ImportError_ as exc:
        if exc.code == "CONTENT_EMPTY":
            return SheetPreview(name=name, row_count=0, header_row=1, headers=[], sample_rows=[], top_rows=[])
        raise
    samples = [[display_cell(c) for c in cells] for _, cells in table.rows[:5]]
    return SheetPreview(
        name=name,
        row_count=len(table.rows),
        header_row=header_row,
        headers=table.headers,
        sample_rows=samples,
        top_rows=_top_rows(raw_rows),
    )


# --- XLSX ---------------------------------------------------------------------------


class XlsxExtractor:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _open(self, content: bytes):
        import openpyxl  # defusedxml is picked up automatically by openpyxl when installed

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return openpyxl.load_workbook(
                    io.BytesIO(content), read_only=True, data_only=True, keep_links=False
                )
        except Exception as exc:  # noqa: BLE001 - any parser failure means unreadable file
            logger.info("XLSX open failed: %s", type(exc).__name__)
            raise ImportError_("FILE_CORRUPTED", "Não foi possível ler a planilha. O arquivo pode estar corrompido.") from exc

    def _read_rows(self, ws) -> list[list[CellValue]]:
        limit = self.settings.import_max_rows + 15
        rows: list[list[CellValue]] = []
        for row in ws.iter_rows(values_only=True):
            rows.append(list(row))
            if len(rows) > limit:
                raise ImportError_(
                    "ROW_LIMIT_EXCEEDED",
                    f"A aba possui mais de {self.settings.import_max_rows} linhas. Divida o arquivo e tente novamente.",
                )
        while rows and _is_blank_row(rows[-1]):
            rows.pop()
        return rows

    def inspect(self, content: bytes) -> TabularInspection:
        wb = self._open(content)
        try:
            names = wb.sheetnames
            if len(names) > self.settings.import_max_sheets:
                raise ImportError_("SHEET_LIMIT_EXCEEDED", "A planilha possui abas demais.")
            sheets = [_preview(n, self._read_rows(wb[n]), self.settings) for n in names]
        finally:
            wb.close()
        if all(s.row_count == 0 for s in sheets):
            raise ImportError_("CONTENT_EMPTY", "Nenhuma aba da planilha possui dados preenchidos.")
        return TabularInspection(sheets=sheets)

    def extract(self, content: bytes, sheet_name: str | None, header_row: int | None) -> TabularData:
        wb = self._open(content)
        try:
            name = sheet_name or wb.sheetnames[0]
            if name not in wb.sheetnames:
                raise ImportError_("SHEET_NOT_FOUND", "A aba selecionada não existe nesta planilha.")
            raw = self._read_rows(wb[name])
        finally:
            wb.close()
        return _build_table(raw, header_row, self.settings)[1]


# --- CSV ----------------------------------------------------------------------------


def decode_text(content: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(enc), ("utf-8" if enc == "utf-8-sig" else enc)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1"), "latin-1"


def detect_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(sample, delimiters=";,\t|").delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in (";", ",", "\t", "|")}
        best = max(counts, key=counts.get)  # type: ignore[arg-type]
        return best if counts[best] > 0 else ","


class CsvExtractor:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _rows(self, content: bytes, delimiter: str | None) -> tuple[list[list[CellValue]], str, str]:
        text, encoding = decode_text(content)
        if not text.strip():
            raise ImportError_("CONTENT_EMPTY", "O arquivo CSV está vazio.")
        delim = delimiter or detect_delimiter(text)
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim)
        rows: list[list[CellValue]] = []
        try:
            for row in reader:
                rows.append([c.strip() if c.strip() else None for c in row])
                if len(rows) > self.settings.import_max_rows + 15:
                    raise ImportError_(
                        "ROW_LIMIT_EXCEEDED",
                        f"O CSV possui mais de {self.settings.import_max_rows} linhas. Divida o arquivo e tente novamente.",
                    )
        except csv.Error as exc:
            raise ImportError_("FILE_CORRUPTED", "O CSV está malformado e não pôde ser lido.") from exc
        while rows and _is_blank_row(rows[-1]):
            rows.pop()
        return rows, encoding, delim

    def inspect(self, content: bytes, delimiter: str | None = None) -> TabularInspection:
        rows, encoding, delim = self._rows(content, delimiter)
        preview = _preview("CSV", rows, self.settings)
        if preview.row_count == 0:
            raise ImportError_("CONTENT_EMPTY", "O CSV não possui linhas de dados.")
        warn = []
        if encoding != "utf-8":
            warn.append(f"Arquivo lido com a codificação {encoding}. Confira os acentos na prévia.")
        return TabularInspection(sheets=[preview], encoding=encoding, delimiter=delim, warnings=warn)

    def extract(self, content: bytes, delimiter: str | None, header_row: int | None) -> TabularData:
        rows, _, _ = self._rows(content, delimiter)
        return _build_table(rows, header_row, self.settings)[1]


# --- PDF ----------------------------------------------------------------------------


class PdfExtractor:
    MIN_TEXT_CHARS = 20

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def extract(self, content: bytes) -> TextDocument:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                reader = PdfReader(io.BytesIO(content), strict=False)
                if reader.is_encrypted:
                    try:
                        ok = reader.decrypt("")
                    except Exception:  # noqa: BLE001
                        ok = 0
                    if not ok:
                        raise ImportError_("PDF_ENCRYPTED", "O PDF está protegido por senha.")
                pages = reader.pages
                page_count = len(pages)
        except ImportError_:
            raise
        except (PdfReadError, Exception) as exc:  # noqa: BLE001
            logger.info("PDF open failed: %s", type(exc).__name__)
            raise ImportError_("FILE_CORRUPTED", "Não foi possível ler o PDF. O arquivo pode estar corrompido.") from exc

        if page_count == 0:
            raise ImportError_("CONTENT_EMPTY", "O PDF não possui páginas.")
        if page_count > self.settings.import_max_pdf_pages:
            raise ImportError_(
                "PAGE_LIMIT_EXCEEDED",
                f"O PDF possui mais de {self.settings.import_max_pdf_pages} páginas.",
            )

        blocks: list[TextBlock] = []
        empty_pages: list[int] = []
        total = 0
        warn: list[str] = []
        for idx, page in enumerate(pages, start=1):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    text = page.extract_text() or ""
            except Exception:  # noqa: BLE001
                text = ""
                warn.append(f"Não foi possível extrair o texto da página {idx}.")
            text = "\n".join(line.rstrip() for line in text.replace("\r", "\n").split("\n")).strip()
            if len(text.replace(" ", "").replace("\n", "")) < 3:
                empty_pages.append(idx)
                continue
            remaining = self.settings.import_max_extracted_chars - total
            if remaining <= 0:
                warn.append(
                    f"Limite de extração atingido: o conteúdo a partir da página {idx} não foi analisado."
                )
                break
            if len(text) > remaining:
                text = text[:remaining]
                warn.append(f"Limite de extração atingido na página {idx}; o restante não foi analisado.")
            total += len(text)
            blocks.append(TextBlock(ref=f"Página {idx}", text=text))

        visible = sum(len(b.text.strip()) for b in blocks)
        if visible < self.MIN_TEXT_CHARS:
            raise ImportError_(
                "PDF_NO_TEXT_LAYER",
                "Este PDF não possui texto selecionável (provavelmente é digitalizado). "
                "PDFs digitalizados ainda não são suportados — cole o texto manualmente.",
            )
        if empty_pages:
            listed = ", ".join(str(p) for p in empty_pages[:10])
            warn.append(f"Páginas sem texto extraível (possivelmente imagens): {listed}.")
        return TextDocument(blocks=blocks, page_count=page_count, warnings=warn)


# --- Plain text ---------------------------------------------------------------------


class TextExtractor:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def extract(self, text: str) -> TextDocument:
        normalized = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").strip()
        if len(normalized) < 3:
            raise ImportError_("CONTENT_EMPTY", "Informe um texto para analisar.")
        if len(normalized) > self.settings.import_max_text_chars:
            raise ImportError_(
                "TEXT_TOO_LONG",
                f"O texto excede o limite de {self.settings.import_max_text_chars} caracteres.",
            )
        return TextDocument(blocks=[TextBlock(ref="Texto", text=normalized)])


def stored_text_document(source_text: str, meta: dict[str, Any] | None) -> TextDocument:
    """Rebuild a TextDocument from the persisted extracted text (PDF/Text jobs)."""
    blocks_meta = (meta or {}).get("blocks")
    if blocks_meta:
        blocks = []
        for b in blocks_meta:
            start, end = b["start"], b["end"]
            blocks.append(TextBlock(ref=b["ref"], text=source_text[start:end]))
        return TextDocument(blocks=blocks, page_count=(meta or {}).get("page_count"))
    return TextDocument(blocks=[TextBlock(ref="Texto", text=source_text)])


def serialize_text_document(doc: TextDocument) -> tuple[str, list[dict[str, Any]]]:
    parts: list[str] = []
    blocks: list[dict[str, Any]] = []
    cursor = 0
    for b in doc.blocks:
        if parts:
            parts.append("\n\n")
            cursor += 2
        blocks.append({"ref": b.ref, "start": cursor, "end": cursor + len(b.text)})
        parts.append(b.text)
        cursor += len(b.text)
    return "".join(parts), blocks
