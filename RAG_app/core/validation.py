"""Upload validation and filename hardening."""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from .config import Settings

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".html", ".htm"}
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class UploadValidationError(ValueError):
    """Raised when an uploaded file fails validation."""


def sanitize_filename(filename: str | None) -> str:
    """Return a safe basename without path components or control characters."""
    if not filename or not filename.strip():
        raise UploadValidationError("Filename is empty")

    # Normalize Windows separators before taking the basename.
    base = filename.replace("\\", "/").split("/")[-1]
    base = _CONTROL_CHARS.sub("", base).strip().strip(".")
    if not base:
        raise UploadValidationError("Filename is invalid")
    if len(base) > 255:
        suffix = Path(base).suffix[:20]
        base = base[: 255 - len(suffix)] + suffix
    return base


def _check_signature(ext: str, data: bytes, settings: Settings) -> None:
    if ext == ".pdf" and not data.lstrip().startswith(b"%PDF-"):
        raise UploadValidationError("File content is not a valid PDF")
    if ext in (".docx", ".pptx"):
        if not data.startswith(b"PK\x03\x04"):
            raise UploadValidationError("File content is not a valid Office document")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names:
                    raise UploadValidationError("Office document is missing required OOXML structure")
                uncompressed = sum(info.file_size for info in archive.infolist())
        except UploadValidationError:
            raise
        except (zipfile.BadZipFile, OSError) as exc:
            raise UploadValidationError("Office document is not a valid zip container") from exc
        # Bound zip-bomb expansion relative to the configured upload limit.
        if uncompressed > settings.max_upload_bytes * 4:
            raise UploadValidationError("Office document expands beyond the allowed size")
    if ext in (".html", ".htm") and b"file://" in data.lower():
        raise UploadValidationError("HTML documents may not reference local file:// resources")


def validate_upload(
    filename: str | None,
    data: bytes,
    settings: Settings,
    existing_count: int = 0,
) -> tuple[str, bytes]:
    """Validate and sanitize an upload, returning ``(safe_name, data)``."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Allowed: PDF, DOCX, PPTX, HTML"
        )
    if existing_count >= settings.max_files_per_session:
        raise UploadValidationError(
            f"Maximum of {settings.max_files_per_session} files per session reached"
        )
    if not data:
        raise UploadValidationError("File is empty")
    if len(data) > settings.max_upload_bytes:
        max_mb = settings.max_upload_bytes / (1024 * 1024)
        raise UploadValidationError(f"File exceeds the {max_mb:.1f} MB limit")
    _check_signature(ext, data, settings)
    return safe_name, data
