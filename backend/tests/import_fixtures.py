"""Builders for import test files (generated in memory; no binary fixtures committed)."""

import io
import zipfile
from datetime import datetime

import openpyxl


def build_xlsx_multi_sheet() -> bytes:
    wb = openpyxl.Workbook()
    resumo = wb.active
    resumo.title = "Resumo"
    resumo.append(["Planilha de controle — não importar"])
    resumo.append(["Total", 3])

    ws = wb.create_sheet("Tarefas")
    ws.append(["Atividade", "Responsável", "Data limite", "Urgência", "Situação", "Observações"])
    ws.append(["Entregar relatório trimestral", "João", datetime(2026, 11, 20), "Alta", "Em andamento", "Versão final"])
    ws.append(["Revisar contrato", "maria@pulse.dev", datetime(2026, 11, 22, 14, 30), "Urgente", "A fazer", None])
    ws.append(["Atualizar planilha de custos", None, None, "???", "Pendente", None])
    ws.append([None, None, None, None, None, None])  # blank row ignored
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_csv_cp1252() -> bytes:
    text = (
        "Tarefa;Prazo;Responsável;Valor\r\n"
        "Revisão do orçamento;25/11/2026;João;1,5\r\n"
        "Ação de divulgação;30/11/2026;;2.000,00\r\n"
    )
    return text.encode("cp1252")


def _pdf(pages_content: list[bytes]) -> bytes:
    """Minimal valid PDF; each page gets its own content stream (Helvetica text)."""
    objects: list[bytes] = []
    n_pages = len(pages_content)
    # 1: catalog, 2: pages, 3: font, then (page, stream) pairs
    kids = " ".join(f"{4 + i * 2} 0 R" for i in range(n_pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    for i, content in enumerate(pages_content):
        stream_id = 5 + i * 2
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>".encode()
        )
        objects.append(b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for idx, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{idx} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def _text_stream(lines: list[str]) -> bytes:
    parts = [b"BT /F1 12 Tf 72 720 Td 16 TL"]
    for line in lines:
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        parts.append(b"(" + escaped.encode("cp1252") + b") Tj T*")
    parts.append(b"ET")
    return b"\n".join(parts)


def build_text_pdf() -> bytes:
    return _pdf(
        [
            _text_stream(["Plano de acao", "- Enviar convites ate 25/11/2026", "- Reservar auditorio urgente"]),
            _text_stream(["- Confirmar buffet ate 28/11/2026"]),
        ]
    )


def build_scanned_pdf() -> bytes:
    # Pages that only draw shapes: no text layer at all.
    return _pdf([b"0 0 1 rg 100 100 200 200 re f", b"1 0 0 rg 50 50 100 100 re f"])


def build_zip_bomb_xlsx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/worksheets/sheet1.xml", b"0" * (8 * 1024 * 1024))
    return buf.getvalue()


def build_macro_xlsx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/vbaProject.bin", b"\x00\x01macro")
    return buf.getvalue()
