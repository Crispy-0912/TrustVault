"""Content-based file validation and safe filename/header helpers."""

import io
import os
import re
import zipfile
from urllib.parse import quote

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]")


class FileValidationError(ValueError):
    """Raised when uploaded file content or size fails security validation."""


def sanitize_filename(raw_filename: str | None) -> str:
    """Strip directory components and dangerous characters from a filename."""
    if not raw_filename:
        return "document"

    # Handle both Windows and POSIX path separators regardless of host OS
    name = raw_filename.replace("\\", "/").split("/")[-1]
    name = name.replace("\x00", "").strip()
    name = _SAFE_FILENAME_RE.sub("_", name)
    name = name.lstrip(".")

    if not name:
        return "document"

    if len(name) > 180:
        stem, ext = os.path.splitext(name)
        name = f"{stem[: 180 - len(ext)]}{ext}"

    return name


def detect_and_validate_content(content: bytes, raw_filename: str | None, max_bytes: int) -> str:
    """
    Validate file size and inspect actual magic bytes / internal structure.
    Returns the verified canonical MIME type; raises FileValidationError otherwise.
    """
    if not content:
        raise FileValidationError("Empty files are not permitted.")

    if len(content) > max_bytes:
        raise FileValidationError(
            f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )

    # 1. PDF signature
    if content.startswith(b"%PDF-"):
        return "application/pdf"

    # 2. PNG signature
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"

    # 3. JPEG signature
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"

    # 4. GIF signature
    if content.startswith(b"GIF87a") or content.startswith(b"GIF89a"):
        return "image/gif"

    # 5. WEBP signature (RIFF....WEBP)
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"

    # 6. DOCX (ZIP container with OOXML word/ structure)
    if content.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
                # Guard against zip bombs by inspecting declared uncompressed size
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > max_bytes * 10:
                    raise FileValidationError("Archive expands beyond safe limits.")
                if "[Content_Types].xml" in names and any(n.startswith("word/") for n in names):
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        except zipfile.BadZipFile as exc:
            raise FileValidationError("Invalid or corrupted DOCX archive.") from exc

        raise FileValidationError("Unsupported ZIP archive; only valid DOCX documents are allowed.")

    # 7. Plain text (.txt) — strict UTF-8 without null bytes or binary control characters
    ext = os.path.splitext((raw_filename or "").lower())[1]
    if ext == ".txt":
        if b"\x00" in content:
            raise FileValidationError("Binary data is not allowed in text files.")
        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise FileValidationError("Text files must be valid UTF-8.") from exc

        # Reject non-whitespace ASCII control bytes (< 0x20 except \t, \n, \r)
        for ch in decoded:
            code = ord(ch)
            if code < 32 and ch not in ("\t", "\n", "\r"):
                raise FileValidationError("Disallowed control characters in text file.")
        return "text/plain"

    raise FileValidationError(
        "Unsupported file format. Allowed formats: PDF, DOCX, TXT, PNG, JPEG, GIF, WEBP."
    )


def build_content_disposition(disposition: str, filename: str) -> str:
    """Build a safe RFC 6266 / RFC 5987 Content-Disposition header."""
    if disposition not in {"inline", "attachment"}:
        raise ValueError("disposition must be 'inline' or 'attachment'")
    clean = sanitize_filename(filename)
    ascii_fallback = clean.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "document"
    utf8_encoded = quote(clean, safe="")
    return f'{disposition}; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_encoded}'
