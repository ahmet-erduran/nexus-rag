"""Upload validation. Nothing here trusts the client's filename or content type."""

import re
import zipfile
from io import BytesIO
from pathlib import PurePosixPath

from nexus_rag.config import Settings
from nexus_rag.errors import FileRejectedError

EXTENSIONS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "markdown",
    ".markdown": "markdown",
    ".csv": "csv",
    ".html": "html",
    ".htm": "html",
}
_UNSAFE_NAME = re.compile(r'[\x00-\x1f\x7f<>:"|?*​-‏‪-‮⁦-⁩]')
# Signatures of binary formats that are sometimes renamed to a text extension.
_BINARY_MAGIC = (b"%PDF-", b"PK\x03\x04", b"MZ", b"\x7fELF", b"\xd0\xcf\x11\xe0", b"\x89PNG")


def sanitize_filename(raw: str | None) -> str:
    """Reduce a client filename to a safe display name. It is never used as a path."""
    name = PurePosixPath((raw or "").replace("\\", "/")).name
    name = _UNSAFE_NAME.sub("", name).strip(". ")
    if not name:
        raise FileRejectedError("The file needs a name")
    if len(name) > 255:
        stem, dot, suffix = name.rpartition(".")
        name = f"{stem[: 254 - len(suffix)]}{dot}{suffix}" if dot else name[:255]
    return name


def detect_file_type(filename: str) -> str:
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in EXTENSIONS:
        allowed = ", ".join(sorted(EXTENSIONS))
        raise FileRejectedError(f"Unsupported file type. Allowed: {allowed}")
    return EXTENSIONS[suffix]


def validate_content(data: bytes, file_type: str, settings: Settings) -> None:
    """Check that the bytes match the claimed type."""
    if not data.strip():
        raise FileRejectedError("The file is empty")
    if file_type == "pdf":
        # Readers accept a short preamble before the header.
        if b"%PDF-" not in data[:1024]:
            raise FileRejectedError("The file is not a valid PDF")
    elif file_type == "docx":
        _validate_docx(data, settings)
    else:
        if data.startswith(_BINARY_MAGIC):
            raise FileRejectedError("The file content is binary, not text")
        if b"\x00" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise FileRejectedError("The file content is binary, not text")


def _validate_docx(data: bytes, settings: Settings) -> None:
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile as exc:
        raise FileRejectedError("The file is not a valid DOCX") from exc
    names = {entry.filename for entry in entries}
    if "word/document.xml" not in names or "[Content_Types].xml" not in names:
        raise FileRejectedError("The file is not a valid DOCX")
    if any(name.lower().endswith("vbaproject.bin") for name in names):
        raise FileRejectedError("Macro-enabled documents are not accepted")
    total = sum(entry.file_size for entry in entries)
    if len(entries) > 10_000 or total > settings.max_archive_uncompressed_bytes:
        raise FileRejectedError("The DOCX expands to more data than allowed")
    for entry in entries:
        # Small entries compress extremely well legitimately, so only check large ones.
        if entry.file_size > 1_000_000 and (
            entry.file_size > settings.max_archive_ratio * max(entry.compress_size, 1)
        ):
            raise FileRejectedError("The DOCX has a suspicious compression ratio")
