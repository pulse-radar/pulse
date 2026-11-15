"""Upload validation: real type detection, size limits, safe names, ZIP-bomb checks."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass

from app.core.config import Settings
from app.domain.enums import ImportSourceType
from app.services.imports.errors import ImportError_

ALLOWED_EXTENSIONS: dict[str, ImportSourceType] = {
    ".xlsx": ImportSourceType.XLSX,
    ".csv": ImportSourceType.CSV,
    ".pdf": ImportSourceType.PDF,
}

MIME_BY_TYPE = {
    ImportSourceType.XLSX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ImportSourceType.CSV: "text/csv",
    ImportSourceType.PDF: "application/pdf",
    ImportSourceType.TEXT: "text/plain",
}

# Signatures of formats that must never be accepted as CSV/text.
_BINARY_SIGNATURES = (
    b"PK\x03\x04", b"%PDF", b"\xd0\xcf\x11\xe0", b"\x7fELF", b"MZ", b"\x89PNG", b"\xff\xd8\xff",
    b"GIF8", b"\x1f\x8b", b"Rar!", b"7z\xbc\xaf",
)


@dataclass(frozen=True)
class ValidatedFile:
    source_type: ImportSourceType
    safe_name: str
    mime: str
    size: int


def sanitize_filename(raw: str | None) -> str:
    """Display-only name: no directories, control chars or reserved characters."""
    name = (raw or "").replace("\\", "/").split("/")[-1]
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = re.sub(r'[<>:"|?*]', "_", name).strip().strip(".")
    if not name:
        name = "arquivo"
    if len(name) > 120:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: 110] + dot + ext[:8]) if dot else name[:120]
    return name


def _extension(name: str) -> str:
    dot = name.rfind(".")
    return name[dot:].lower() if dot != -1 else ""


def _check_xlsx_zip(content: bytes, settings: Settings) -> None:
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ImportError_("FILE_CORRUPTED", "A planilha está corrompida ou não é um XLSX válido.") from exc
    with zf:
        infos = zf.infolist()
        if len(infos) > settings.import_xlsx_max_zip_entries:
            raise ImportError_("FILE_TOO_COMPLEX", "A planilha possui estrutura interna excessiva.")
        names = {i.filename for i in infos}
        if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
            raise ImportError_("FILE_TYPE_MISMATCH", "O arquivo não é uma planilha XLSX válida.")
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise ImportError_(
                "FILE_HAS_MACROS",
                "Planilhas com macros não são aceitas. Salve como .xlsx sem macros e tente novamente.",
            )
        total = 0
        for info in infos:
            if info.filename.startswith("/") or ".." in info.filename.split("/"):
                raise ImportError_("FILE_CORRUPTED", "A planilha contém caminhos internos inválidos.")
            total += info.file_size
            if info.compress_size > 0 and info.file_size / info.compress_size > settings.import_xlsx_max_compression_ratio and info.file_size > 1_000_000:
                raise ImportError_("FILE_TOO_COMPLEX", "A planilha possui compressão suspeita e foi recusada.")
        if total > settings.import_xlsx_max_uncompressed_bytes:
            raise ImportError_("FILE_TOO_LARGE", "O conteúdo descompactado da planilha excede o limite.")
        bad = zf.testzip()
        if bad is not None:
            raise ImportError_("FILE_CORRUPTED", "A planilha está corrompida.")


def _looks_like_text(content: bytes) -> bool:
    if content.startswith(_BINARY_SIGNATURES):
        return False
    sample = content[:8192]
    if b"\x00" in sample:
        return False
    return True


def validate_upload(filename: str | None, content: bytes, settings: Settings) -> ValidatedFile:
    """Validate an uploaded file by content, not by the browser's claims."""
    safe = sanitize_filename(filename)
    size = len(content)
    if size == 0:
        raise ImportError_("FILE_EMPTY", "O arquivo está vazio.")
    if size > settings.import_max_file_bytes:
        mb = settings.import_max_file_bytes / (1024 * 1024)
        raise ImportError_("FILE_TOO_LARGE", f"O arquivo excede o limite de {mb:.0f} MB.", status_code=413)

    ext = _extension(safe)
    declared = ALLOWED_EXTENSIONS.get(ext)
    if declared is None:
        raise ImportError_(
            "UNSUPPORTED_FORMAT",
            "Formato não suportado. Envie XLSX, CSV ou PDF — ou cole o texto diretamente.",
        )

    if content.startswith(b"PK\x03\x04"):
        detected = ImportSourceType.XLSX
    elif content[:1024].lstrip().startswith(b"%PDF-") or b"%PDF-" in content[:1024]:
        detected = ImportSourceType.PDF
    elif _looks_like_text(content):
        detected = ImportSourceType.CSV
    else:
        detected = None

    if detected != declared:
        raise ImportError_(
            "FILE_TYPE_MISMATCH",
            "O conteúdo do arquivo não corresponde à extensão informada.",
        )

    if detected == ImportSourceType.XLSX:
        _check_xlsx_zip(content, settings)
    elif detected == ImportSourceType.PDF and b"%%EOF" not in content[-2048:]:
        raise ImportError_("FILE_CORRUPTED", "O PDF está incompleto ou corrompido.")

    return ValidatedFile(detected, safe, MIME_BY_TYPE[detected], size)
