"""Attachment validation: the real type comes from the bytes, never from the browser.

Allowed: images (PNG, JPEG, GIF, WEBP, HEIC), PDF, Office Open XML without macros
(DOCX, XLSX, PPTX), plain text/CSV. Everything else is refused (executables, scripts,
archives, legacy Office files that may carry macros, SVG/HTML that could run code).
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass

from app.core.exceptions import PulseError
from app.services.imports.validation import sanitize_filename

# extension -> (kind, canonical MIME)
ALLOWED: dict[str, tuple[str, str]] = {
    ".png": ("png", "image/png"),
    ".jpg": ("jpeg", "image/jpeg"),
    ".jpeg": ("jpeg", "image/jpeg"),
    ".gif": ("gif", "image/gif"),
    ".webp": ("webp", "image/webp"),
    ".heic": ("heic", "image/heic"),
    ".heif": ("heic", "image/heif"),
    ".pdf": ("pdf", "application/pdf"),
    ".docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".xlsx": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ".pptx": ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ".txt": ("text", "text/plain"),
    ".csv": ("text", "text/csv"),
}
IMAGE_KINDS = {"png", "jpeg", "gif", "webp", "heic"}
_OOXML_PART = {"docx": "word/", "xlsx": "xl/", "pptx": "ppt/"}
_DANGEROUS_PREFIXES = (b"MZ", b"\x7fELF", b"\xca\xfe\xba\xbe", b"#!", b"\xd0\xcf\x11\xe0", b"Rar!", b"7z\xbc\xaf", b"\x1f\x8b")
MAX_ZIP_ENTRIES = 2000
MAX_UNCOMPRESSED = 100 * 1024 * 1024


@dataclass(frozen=True)
class ValidatedAttachment:
    safe_name: str
    extension: str
    mime: str
    size: int
    is_image: bool


def _reject(code: str, message: str, status: int = 422) -> PulseError:
    return PulseError(code=code, message=message, status_code=status)


def _detect(content: bytes) -> str | None:
    head = content[:64]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1"):
        return "heic"
    if b"%PDF-" in content[:1024]:
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        return "zip"
    if head.startswith(_DANGEROUS_PREFIXES):
        return None
    sample = content[:8192]
    if b"\x00" in sample:
        return None
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        try:
            sample.decode("latin-1")
        except UnicodeDecodeError:  # pragma: no cover - latin-1 decodes everything
            return None
    lowered = sample.lstrip().lower()
    if lowered.startswith((b"<!doctype", b"<html", b"<svg", b"<?xml", b"<script")):
        return None  # markup that a browser could execute
    return "text"


def _check_ooxml(content: bytes, kind: str) -> None:
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise _reject("FILE_CORRUPTED", "O arquivo está corrompido.") from exc
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise _reject("FILE_TOO_COMPLEX", "O arquivo possui estrutura interna excessiva.")
        names = {i.filename for i in infos}
        if "[Content_Types].xml" not in names or not any(n.startswith(_OOXML_PART[kind]) for n in names):
            raise _reject("FILE_TYPE_MISMATCH", "O conteúdo do arquivo não corresponde à extensão.")
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise _reject("FILE_HAS_MACROS", "Arquivos com macros não são aceitos. Salve sem macros e tente de novo.")
        total = 0
        for info in infos:
            if info.filename.startswith("/") or ".." in info.filename.split("/"):
                raise _reject("FILE_CORRUPTED", "O arquivo contém caminhos internos inválidos.")
            total += info.file_size
        if total > MAX_UNCOMPRESSED:
            raise _reject("FILE_TOO_COMPLEX", "O conteúdo descompactado excede o limite.")


def validate_attachment(filename: str | None, content: bytes, max_bytes: int) -> ValidatedAttachment:
    safe = sanitize_filename(filename)
    size = len(content)
    if size == 0:
        raise _reject("FILE_EMPTY", "O arquivo está vazio.")
    if size > max_bytes:
        raise _reject("FILE_TOO_LARGE", f"O arquivo passa do limite de {max_bytes // (1024 * 1024)} MB.", 413)
    dot = safe.rfind(".")
    ext = safe[dot:].lower() if dot != -1 else ""
    if ext not in ALLOWED:
        raise _reject(
            "UNSUPPORTED_FORMAT",
            "Tipo de arquivo não permitido. Envie imagens, PDF, Word, Excel, PowerPoint, TXT ou CSV.",
        )
    declared_kind, mime = ALLOWED[ext]
    detected = _detect(content)
    if detected == "zip" and declared_kind in _OOXML_PART:
        _check_ooxml(content, declared_kind)
        detected = declared_kind
    if detected != declared_kind:
        raise _reject("FILE_TYPE_MISMATCH", "O conteúdo do arquivo não corresponde à extensão informada.")
    return ValidatedAttachment(safe_name=safe, extension=ext, mime=mime, size=size, is_image=declared_kind in IMAGE_KINDS)
