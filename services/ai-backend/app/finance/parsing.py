"""Strict Turkish numeric and monetary string parser returning integer minor units."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.core.errors import ValidationAppError
from app.finance.currency import get_currency_exponent, normalize_currency
from app.finance.money import decimal_to_minor

_MULTIPLIER_RE = re.compile(
    r"^\s*([+\-]?\d[\d.,]*)\s*(bin|b|milyon|mln|k|m)\s*$",
    re.IGNORECASE,
)
_CURRENCY_STRIP_RE = re.compile(
    r"(?i)(?:₺|€|\$|£|\btry\b|\btl\b|\busd\b|\beur\b|\bgbp\b|\bjpy\b|\bbhd\b|\blira\b|\blirası\b|\blirasi\b)"
)
_CLEAN_NUMBER_RE = re.compile(r"^[+\-]?\d[\d.,]*$")
_THOUSANDS_DOT_ONLY_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_TURKISH_FULL_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d+$")
_US_FULL_RE = re.compile(r"^\d{1,3}(?:,\d{3})+\.\d+$")
_SINGLE_DOT_DECIMAL_RE = re.compile(r"^\d+\.\d+$")
_SINGLE_COMMA_DECIMAL_RE = re.compile(r"^\d+,\d+$")
_PLAIN_INT_RE = re.compile(r"^\d+$")


def _parse_numeric_decimal(token: str, *, allow_ambiguous_dot_thousands: bool, exp: int) -> Decimal:
    """Parse normalized numeric token (without currency/multiplier) into exact Decimal."""
    if not token or not _CLEAN_NUMBER_RE.match(token):
        raise ValidationAppError(f"Geçersiz tutar formatı: '{token}'", code="INVALID_AMOUNT")

    sign = Decimal("1")
    body = token
    if body[0] in ("+", "-"):
        sign = Decimal("-1") if body[0] == "-" else Decimal("1")
        body = body[1:]

    if not body or not body[0].isdigit() or not body[-1].isdigit():
        raise ValidationAppError(f"Geçersiz tutar formatı: '{token}'", code="INVALID_AMOUNT")

    dot_count = body.count(".")
    comma_count = body.count(",")

    try:
        if dot_count == 0 and comma_count == 0 and _PLAIN_INT_RE.match(body):
            value = Decimal(body)
        elif dot_count >= 1 and comma_count == 1 and _TURKISH_FULL_RE.match(body):
            frac = body.split(",", 1)[1]
            if len(frac) > exp:
                raise ValidationAppError(
                    f"Tutar {exp} ondalık basamaktan fazla olamaz: '{token}'",
                    code="AMBIGUOUS_AMOUNT",
                )
            value = Decimal(body.replace(".", "").replace(",", "."))
        elif comma_count >= 1 and dot_count == 1 and _US_FULL_RE.match(body):
            frac = body.split(".", 1)[1]
            if len(frac) > exp:
                raise ValidationAppError(
                    f"Tutar {exp} ondalık basamaktan fazla olamaz: '{token}'",
                    code="AMBIGUOUS_AMOUNT",
                )
            value = Decimal(body.replace(",", ""))
        elif comma_count == 0 and dot_count >= 1:
            if _THOUSANDS_DOT_ONLY_RE.match(body) and allow_ambiguous_dot_thousands:
                # Turkish standard: '52.000', '14.500', '1.250.000'
                value = Decimal(body.replace(".", ""))
            elif dot_count == 1 and _SINGLE_DOT_DECIMAL_RE.match(body):
                frac = body.split(".", 1)[1]
                if len(frac) > exp:
                    raise ValidationAppError(
                        f"Belirsiz ondalık formatı: '{token}'",
                        code="AMBIGUOUS_AMOUNT",
                    )
                value = Decimal(body)
            else:
                raise ValidationAppError(
                    f"Belirsiz nokta kullanımı: '{token}'",
                    code="AMBIGUOUS_AMOUNT",
                )
        elif dot_count == 0 and comma_count == 1 and _SINGLE_COMMA_DECIMAL_RE.match(body):
            frac = body.split(",", 1)[1]
            if len(frac) > exp:
                # Reject ambiguous '12,345' (could be US thousands or 3 decimals)
                raise ValidationAppError(
                    f"Belirsiz virgül kullanımı: '{token}'",
                    code="AMBIGUOUS_AMOUNT",
                )
            value = Decimal(body.replace(",", "."))
        else:
            raise ValidationAppError(
                f"Belirsiz tutar formatı: '{token}'",
                code="AMBIGUOUS_AMOUNT",
            )
    except InvalidOperation as exc:
        raise ValidationAppError(
            f"Tutar ayrıştırılamadı: '{token}'",
            code="INVALID_AMOUNT",
        ) from exc

    return sign * value


def parse_turkish_amount_minor(
    raw: str,
    currency: str = "TRY",
    *,
    allow_negative: bool = False,
) -> int:
    """Parse Turkish currency/number text into exact integer minor units.

    Supported examples (TRY):
      '1.250,50 TL' -> 125050
      '52.000'      -> 5200000
      '48 bin'      -> 4800000
      '48,5 bin TL' -> 4850000
      '14.500'      -> 1450000
      '1250.50'     -> 125050
      '2,5 milyon'  -> 250000000
    """
    norm_currency = normalize_currency(currency)
    exp = get_currency_exponent(norm_currency)

    cleaned = raw.replace("\u00a0", " ").replace("\u202f", " ").strip()
    if not cleaned:
        raise ValidationAppError("Tutar boş olamaz.", code="INVALID_AMOUNT")

    # Strip currency markers
    cleaned = _CURRENCY_STRIP_RE.sub(" ", cleaned).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)

    mult_match = _MULTIPLIER_RE.match(cleaned)
    if mult_match:
        num_part = mult_match.group(1)
        unit = mult_match.group(2).lower()
        multiplier = Decimal("1000") if unit in ("bin", "b", "k") else Decimal("1000000")
        # For shorthand like "48,5 bin" or "48.5 bin", allow decimal fractions up to 3 digits
        base_value = _parse_numeric_decimal(
            num_part,
            allow_ambiguous_dot_thousands=False,
            exp=max(exp, 3),
        )
        final_decimal = base_value * multiplier
    else:
        compact = cleaned.replace(" ", "")
        final_decimal = _parse_numeric_decimal(
            compact,
            allow_ambiguous_dot_thousands=True,
            exp=exp,
        )

    minor = decimal_to_minor(final_decimal, norm_currency)
    if not allow_negative and minor <= 0:
        raise ValidationAppError(
            "Tutar sıfırdan büyük olmalıdır.",
            code="INVALID_AMOUNT",
        )
    return minor
