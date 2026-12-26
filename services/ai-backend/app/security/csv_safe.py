"""CSV formula-injection neutralization and upload magic-byte/MIME validation."""

from __future__ import annotations

import re
from pathlib import Path

from app.core.errors import ValidationAppError

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_ALLOWED_EXTENSIONS = {".csv", ".txt"}
_ALLOWED_MIME_TYPES = {
    "text/csv",
    "text/plain",
    "application/csv",
    "application/vnd.ms-excel",
    "application/octet-stream",
    "",
}

# Reject obvious binary executable/archive/PDF magic headers
_DISALLOWED_MAGIC_PREFIXES: tuple[bytes, ...] = (
    b"%PDF",
    b"PK\x03\x04",
    b"MZ",
    b"\x7fELF",
    b"\x89PNG",
    b"\xff\xd8\xff",
    b"GIF8",
    b"Rar!",
    b"\x1f\x8b",
)

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._\-]+")


def neutralize_csv_cell(value: str) -> str:
    """Prefix cells starting with spreadsheet formula characters with a single quote."""
    if not value:
        return value
    if value[0] in _FORMULA_PREFIXES:
        return f"'{value}"
    return value


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal and unsafe characters from uploaded filenames."""
    base = Path(filename.replace("\\", "/")).name.strip()
    if not base:
        return "import.csv"
    cleaned = _FILENAME_SAFE_RE.sub("_", base).strip("._")
    if not cleaned:
        return "import.csv"
    if len(cleaned) > 100:
        suffix = Path(cleaned).suffix[:10]
        cleaned = f"{cleaned[: 100 - len(suffix)]}{suffix}"
    return cleaned


def validate_csv_bytes(
    content: bytes,
    *,
    filename: str,
    content_type: str | None = None,
    max_bytes: int = 4 * 1024 * 1024,
) -> str:
    """Validate CSV size, extension, MIME type, and reject binary magic headers."""
    if not content:
        raise ValidationAppError("Yüklenen CSV dosyası boş.", code="CSV_EMPTY")
    if len(content) > max_bytes:
        raise ValidationAppError(
            f"CSV dosyası en fazla {max_bytes // (1024 * 1024)} MB olabilir.",
            code="CSV_TOO_LARGE",
        )

    sanitized = sanitize_filename(filename)
    ext = Path(sanitized).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise ValidationAppError(
            "Yalnızca .csv dosyaları desteklenir.",
            code="CSV_INVALID_EXTENSION",
        )

    mime = (content_type or "").split(";", 1)[0].strip().lower()
    if mime not in _ALLOWED_MIME_TYPES:
        raise ValidationAppError(
            "Desteklenmeyen dosya türü (MIME).",
            code="CSV_INVALID_MIME",
        )

    for magic in _DISALLOWED_MAGIC_PREFIXES:
        if content.startswith(magic):
            raise ValidationAppError(
                "Dosya içeriği geçerli bir CSV metin dosyası değil.",
                code="CSV_INVALID_MAGIC",
            )

    # Reject NUL bytes (binary file indicator)
    if b"\x00" in content[:4096]:
        raise ValidationAppError(
            "Dosya ikili (binary) veri içeriyor.",
            code="CSV_BINARY_CONTENT",
        )

    return sanitized
