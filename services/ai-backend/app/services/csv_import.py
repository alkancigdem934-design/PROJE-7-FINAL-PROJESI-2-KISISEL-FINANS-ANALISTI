"""Safe CSV import service: encoding/delimiter detection, validation, preview, explicit confirm."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime
from typing import Any
from uuid import uuid4

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.finance.currency import normalize_currency
from app.finance.parsing import parse_turkish_amount_minor
from app.repositories.sqlite_store import SQLiteStore
from app.security.csv_safe import neutralize_csv_cell, validate_csv_bytes

_DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y")

_COLUMN_ALIASES: dict[str, str] = {
    "tarih": "occurred_on",
    "islem_tarihi": "occurred_on",
    "date": "occurred_on",
    "occurred_on": "occurred_on",
    "tutar": "amount",
    "miktar": "amount",
    "amount": "amount",
    "tur": "type",
    "islem_turu": "type",
    "tip": "type",
    "type": "type",
    "aciklama": "description",
    "detay": "description",
    "description": "description",
    "kategori": "category_slug",
    "category": "category_slug",
    "category_slug": "category_slug",
    "isyeri": "merchant",
    "kurum": "merchant",
    "merchant": "merchant",
    "para_birimi": "currency",
    "doviz": "currency",
    "currency": "currency",
}

_TYPE_ALIASES: dict[str, str] = {
    "gelir": "income",
    "income": "income",
    "maas": "income",
    "gider": "expense",
    "harcama": "expense",
    "expense": "expense",
    "borc": "debt_payment",
    "kredi": "debt_payment",
    "debt": "debt_payment",
    "debt_payment": "debt_payment",
    "tasarruf": "saving",
    "birikim": "saving",
    "saving": "saving",
}

_CATEGORY_NAME_TO_SLUG: dict[str, str] = {
    "konut": "konut_kira",
    "kira": "konut_kira",
    "konut_kira": "konut_kira",
    "fatura": "faturalar",
    "faturalar": "faturalar",
    "market": "market_gida",
    "gida": "market_gida",
    "market_gida": "market_gida",
    "restoran": "restoran_yemek",
    "yemek": "restoran_yemek",
    "restoran_yemek": "restoran_yemek",
    "ulasim": "ulasim",
    "saglik": "saglik",
    "egitim": "egitim",
    "cocuk": "cocuk_aile",
    "aile": "cocuk_aile",
    "cocuk_aile": "cocuk_aile",
    "giyim": "giyim_bakim",
    "bakim": "giyim_bakim",
    "giyim_bakim": "giyim_bakim",
    "eglence": "eglence",
    "hobi": "eglence",
    "abonelik": "abonelikler",
    "abonelikler": "abonelikler",
    "borc": "borc_kredi",
    "kredi": "borc_kredi",
    "borc_kredi": "borc_kredi",
    "tasarruf": "tasarruf",
    "birikim": "tasarruf",
    "vergi": "vergi_resmi",
    "resmi": "vergi_resmi",
    "vergi_resmi": "vergi_resmi",
    "diger": "diger",
}


def _normalize_header(raw: str) -> str:
    trans = str.maketrans("çğıöşüÇĞİÖŞÜ ", "cgiosuCGIOSU_")
    cleaned = raw.strip().lstrip("\ufeff").translate(trans).lower()
    cleaned = re.sub(r"[^a-z0-9_]+", "_", cleaned).strip("_")
    return _COLUMN_ALIASES.get(cleaned, cleaned)


def _normalize_token(raw: str) -> str:
    trans = str.maketrans("çğıöşüÇĞİÖŞÜ ", "cgiosuCGIOSU_")
    cleaned = raw.strip().translate(trans).lower()
    return re.sub(r"[^a-z0-9_]+", "_", cleaned).strip("_")


def _decode_csv_bytes(content: bytes) -> tuple[str, str]:
    """Detect UTF-8-BOM, UTF-8, or Windows-1254 (Turkish) encoding."""
    if content.startswith(b"\xef\xbb\xbf"):
        return content.decode("utf-8-sig"), "utf-8-sig"
    try:
        return content.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        try:
            return content.decode("cp1254"), "windows-1254"
        except UnicodeDecodeError as exc:
            raise ValidationAppError(
                "CSV karakter kodlaması okunamadı (UTF-8 veya Windows-1254 kullanın).",
                code="CSV_ENCODING_ERROR",
            ) from exc


def _detect_delimiter(text: str) -> str:
    first_non_empty = ""
    for line in text.splitlines():
        if line.strip():
            first_non_empty = line
            break
    semicolons = first_non_empty.count(";")
    commas = first_non_empty.count(",")
    if semicolons > commas:
        return ";"
    if commas > 0:
        return ","
    return ";"


def _parse_date(raw: str) -> date:
    cleaned = raw.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValidationAppError(f"Geçersiz tarih formatı: '{cleaned}'", code="INVALID_DATE")


def _map_category_slug(raw: str | None) -> str:
    if not raw:
        return "diger"
    token = _normalize_token(raw)
    if token in _CATEGORY_NAME_TO_SLUG:
        return _CATEGORY_NAME_TO_SLUG[token]
    for key, slug in _CATEGORY_NAME_TO_SLUG.items():
        if key in token:
            return slug
    return "diger"


def preview_csv_import(
    *,
    store: SQLiteStore,
    settings: Settings,
    user_id: str,
    content: bytes,
    filename: str,
    content_type: str | None = None,
    default_currency: str = "TRY",
) -> dict[str, Any]:
    """Validate and preview uploaded CSV without persisting any transactions."""
    sanitized_name = validate_csv_bytes(
        content,
        filename=filename,
        content_type=content_type,
        max_bytes=settings.csv_max_bytes,
    )
    target_currency = normalize_currency(default_currency)
    decoded_text, encoding_name = _decode_csv_bytes(content)
    delimiter = _detect_delimiter(decoded_text)

    reader = csv.reader(io.StringIO(decoded_text), delimiter=delimiter)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise ValidationAppError("CSV dosyasında okunabilir satır bulunamadı.", code="CSV_EMPTY")

    header_row = [_normalize_header(col) for col in rows[0]]
    data_rows = rows[1:]
    if len(data_rows) == 0:
        raise ValidationAppError("CSV dosyası yalnızca başlık satırı içeriyor.", code="CSV_NO_ROWS")
    if len(data_rows) > settings.csv_max_rows:
        raise ValidationAppError(
            f"CSV dosyası en fazla {settings.csv_max_rows} satır içerebilir.",
            code="CSV_TOO_MANY_ROWS",
        )

    required_cols = {"occurred_on", "amount", "description"}
    missing = sorted(required_cols - set(header_row))
    if missing:
        raise ValidationAppError(
            f"Eksik zorunlu CSV sütunları: {', '.join(missing)}. "
            "(Beklenen: tarih, tutar, aciklama; isteğe bağlı: tur, kategori, isyeri, para_birimi)",
            code="CSV_MISSING_COLUMNS",
        )

    existing_sigs = store.find_duplicate_signatures(user_id)
    seen_in_file: set[tuple[str, int, str, str]] = set()

    preview_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    valid_count = 0
    duplicate_count = 0

    for line_no, raw_row in enumerate(data_rows, start=2):
        row_map: dict[str, str] = {}
        for idx, col_name in enumerate(header_row):
            if idx < len(raw_row):
                row_map[col_name] = raw_row[idx].strip()

        try:
            occ_date = _parse_date(row_map.get("occurred_on", ""))
            raw_amount = row_map.get("amount", "")
            raw_currency = row_map.get("currency") or target_currency
            row_currency = normalize_currency(raw_currency)

            signed_minor = parse_turkish_amount_minor(
                raw_amount,
                row_currency,
                allow_negative=True,
            )
            if signed_minor == 0:
                raise ValidationAppError("Tutar sıfır olamaz.", code="INVALID_AMOUNT")

            raw_type = _normalize_token(row_map.get("type", ""))
            tx_type = _TYPE_ALIASES.get(raw_type, "expense" if signed_minor < 0 else "income")
            amount_minor = abs(signed_minor)

            raw_desc = row_map.get("description", "").strip()
            if not raw_desc:
                raise ValidationAppError("Açıklama alanı boş olamaz.", code="MISSING_DESCRIPTION")

            safe_desc = neutralize_csv_cell(raw_desc)[:300]
            raw_merchant = row_map.get("merchant", "").strip()
            safe_merchant = neutralize_csv_cell(raw_merchant)[:160] if raw_merchant else None
            cat_slug = _map_category_slug(row_map.get("category_slug"))

            sig = (occ_date.isoformat(), amount_minor, tx_type, safe_desc.strip().lower())
            is_duplicate = sig in existing_sigs or sig in seen_in_file
            seen_in_file.add(sig)
            if is_duplicate:
                duplicate_count += 1
            else:
                valid_count += 1

            preview_rows.append(
                {
                    "row_number": line_no,
                    "occurred_on": occ_date.isoformat(),
                    "type": tx_type,
                    "amount_minor": amount_minor,
                    "currency": row_currency,
                    "description": safe_desc,
                    "merchant": safe_merchant,
                    "category_slug": cat_slug,
                    "is_duplicate": is_duplicate,
                    "valid": True,
                }
            )
        except ValidationAppError as exc:
            errors.append(
                {
                    "row_number": line_no,
                    "code": exc.code,
                    "message": exc.message,
                }
            )

    import_id = str(uuid4())
    user_dir = settings.imports_dir / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    storage_path = (user_dir / f"{import_id}.csv").resolve()
    if not storage_path.is_relative_to(settings.imports_dir.resolve()):
        raise ValidationAppError("Geçersiz dosya yolu.", code="INVALID_PATH")
    storage_path.write_bytes(content)

    sha256_hash = hashlib.sha256(content).hexdigest()
    record = store.create_import(
        user_id,
        {
            "id": import_id,
            "filename_sanitized": sanitized_name,
            "storage_path": str(storage_path),
            "file_size_bytes": len(content),
            "sha256_hash": sha256_hash,
            "encoding": encoding_name,
            "delimiter": delimiter,
            "currency": target_currency,
            "status": "previewed",
            "total_rows": len(data_rows),
            "valid_rows": valid_count,
            "error_rows": len(errors),
            "duplicate_rows": duplicate_count,
            "preview_rows": preview_rows,
            "errors": errors,
        },
    )
    store.log_audit_event(
        user_id,
        "csv.previewed",
        entity_type="import",
        entity_id=import_id,
        metadata={
            "total_rows": len(data_rows),
            "valid_rows": valid_count,
            "error_rows": len(errors),
        },
    )
    return record


def confirm_csv_import(
    *,
    store: SQLiteStore,
    user_id: str,
    import_id: str,
) -> dict[str, Any]:
    """Commit previously previewed non-duplicate valid rows into transactions."""
    record = store.get_import(user_id, import_id)
    if record is None:
        raise NotFoundError("İçe aktarma kaydı bulunamadı.")
    if record["status"] == "committed":
        raise ConflictError(
            "Bu CSV içe aktarması zaten onaylandı.",
            code="IMPORT_ALREADY_COMMITTED",
        )
    if record["status"] != "previewed":
        raise ConflictError(
            "Bu içe aktarma kaydı onaylanabilir durumda değil.",
            code="IMPORT_INVALID_STATUS",
        )

    preview_rows: list[dict[str, Any]] = record.get("preview_rows") or []
    committed = 0
    skipped_duplicates = 0
    for row in preview_rows:
        if not row.get("valid"):
            continue
        if row.get("is_duplicate"):
            skipped_duplicates += 1
            continue
        store.create_transaction(
            user_id,
            {
                "type": row["type"],
                "amount_minor": int(row["amount_minor"]),
                "currency": row["currency"],
                "occurred_on": row["occurred_on"],
                "description": row["description"],
                "merchant": row.get("merchant"),
                "category_slug": row.get("category_slug", "diger"),
                "source": "csv_import",
                "import_id": import_id,
                "idempotency_key": f"csv_{import_id}_{row['row_number']}",
            },
        )
        committed += 1

    store.mark_import_committed(user_id, import_id)
    store.log_audit_event(
        user_id,
        "csv.committed",
        entity_type="import",
        entity_id=import_id,
        metadata={"committed": committed, "skipped_duplicates": skipped_duplicates},
    )
    return {
        "import_id": import_id,
        "status": "committed",
        "committed_transactions": committed,
        "skipped_duplicates": skipped_duplicates,
    }
