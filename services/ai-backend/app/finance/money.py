"""Exact Decimal and integer minor-unit monetary helpers (zero binary float)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.core.errors import ValidationAppError
from app.finance.currency import get_currency_exponent, get_currency_symbol, normalize_currency


def minor_to_decimal(amount_minor: int, currency: str = "TRY") -> Decimal:
    """Convert integer minor units (e.g. kurus) to exact quantized Decimal."""
    if not isinstance(amount_minor, int) or isinstance(amount_minor, bool):
        raise ValidationAppError("Tutar tam sayı minor unit (kuruş) olmalıdır.")
    exp = get_currency_exponent(currency)
    scale = Decimal(10) ** exp
    quant = Decimal(1) if exp == 0 else Decimal(1) / scale
    return (Decimal(amount_minor) / scale).quantize(quant, rounding=ROUND_HALF_UP)


def decimal_to_minor(amount: Decimal | str | int, currency: str = "TRY") -> int:
    """Convert exact Decimal/string/int amount to rounded integer minor units."""
    if isinstance(amount, bool):
        raise ValidationAppError("Geçersiz parasal değer.")
    if isinstance(amount, float):
        raise ValidationAppError("Binary float parasal hesaplamalarda yasaktır.")
    try:
        dec = amount if isinstance(amount, Decimal) else Decimal(str(amount).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValidationAppError("Tutar geçerli bir sayı değil.") from exc
    if not dec.is_finite():
        raise ValidationAppError("Tutar sonlu bir sayı olmalıdır.")
    exp = get_currency_exponent(currency)
    scale = Decimal(10) ** exp
    rounded = (dec * scale).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(rounded)


def format_money_tr(amount_minor: int, currency: str = "TRY") -> str:
    """Format integer minor units using Turkish standard (e.g. '52.000,00 TL')."""
    norm = normalize_currency(currency)
    exp = get_currency_exponent(norm)
    symbol = get_currency_symbol(norm)

    negative = amount_minor < 0
    abs_minor = abs(amount_minor)
    if exp == 0:
        int_part = abs_minor
        frac_part_str = ""
    else:
        divisor = 10**exp
        int_part, frac_part = divmod(abs_minor, divisor)
        frac_part_str = f",{frac_part:0{exp}d}"

    int_str = f"{int_part:,}".replace(",", ".")
    sign = "-" if negative else ""
    return f"{sign}{int_str}{frac_part_str} {symbol}"


def safe_ratio_str(
    numerator: int | Decimal,
    denominator: int | Decimal,
    *,
    decimals: int = 4,
) -> str | None:
    """Return numerator / denominator rounded HALF_UP as fixed decimal string, or None if 0."""
    num = Decimal(numerator)
    den = Decimal(denominator)
    if den == 0:
        return None
    quant = Decimal(1) if decimals == 0 else Decimal(1) / (Decimal(10) ** decimals)
    return str((num / den).quantize(quant, rounding=ROUND_HALF_UP))


def safe_percentage_str(
    numerator: int | Decimal,
    denominator: int | Decimal,
    *,
    decimals: int = 2,
) -> str | None:
    """Return (numerator / denominator) * 100 rounded HALF_UP as string, or None if 0."""
    num = Decimal(numerator) * Decimal(100)
    den = Decimal(denominator)
    if den == 0:
        return None
    quant = Decimal(1) if decimals == 0 else Decimal(1) / (Decimal(10) ** decimals)
    return str((num / den).quantize(quant, rounding=ROUND_HALF_UP))
