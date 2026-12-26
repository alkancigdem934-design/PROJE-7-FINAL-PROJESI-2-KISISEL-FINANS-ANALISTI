"""ISO 4217 currency minor-unit exponent registry and single-currency guards."""

from __future__ import annotations

from collections.abc import Iterable

from app.core.errors import AppError, ValidationAppError

CURRENCY_EXPONENTS: dict[str, int] = {
    "TRY": 2,
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "CHF": 2,
    "CAD": 2,
    "AUD": 2,
    "SEK": 2,
    "NOK": 2,
    "DKK": 2,
    "PLN": 2,
    "JPY": 0,
    "KRW": 0,
    "BHD": 3,
    "KWD": 3,
    "OMR": 3,
}

CURRENCY_SYMBOLS: dict[str, str] = {
    "TRY": "TL",
    "USD": "USD",
    "EUR": "EUR",
    "GBP": "GBP",
    "CHF": "CHF",
    "JPY": "JPY",
    "BHD": "BHD",
    "KWD": "KWD",
    "OMR": "OMR",
}


def normalize_currency(code: str) -> str:
    """Normalize and validate an ISO 4217 3-letter currency code."""
    normalized = code.strip().upper()
    if len(normalized) != 3 or not normalized.isalpha():
        raise ValidationAppError(
            f"Geçersiz para birimi kodu: {code}",
            code="INVALID_CURRENCY",
        )
    if normalized not in CURRENCY_EXPONENTS:
        raise ValidationAppError(
            f"Desteklenmeyen para birimi: {normalized}",
            code="UNSUPPORTED_CURRENCY",
        )
    return normalized


def get_currency_exponent(currency: str) -> int:
    """Return minor-unit decimal exponent for an ISO 4217 currency."""
    return CURRENCY_EXPONENTS[normalize_currency(currency)]


def get_currency_symbol(currency: str) -> str:
    """Return consistent display code/symbol for a currency."""
    norm = normalize_currency(currency)
    return CURRENCY_SYMBOLS.get(norm, norm)


def assert_single_currency(currencies: Iterable[str], expected: str | None = None) -> str:
    """Ensure all items share exactly one currency; raise 422 CURRENCY_MISMATCH otherwise."""
    unique = {normalize_currency(c) for c in currencies if c}
    if expected is not None:
        exp = normalize_currency(expected)
        mismatched = sorted(unique - {exp})
        if mismatched:
            raise AppError(
                code="CURRENCY_MISMATCH",
                status_code=422,
                message=(
                    f"Farklı para birimleri sessizce toplanamaz. "
                    f"Beklenen: {exp}, bulunan: {', '.join(mismatched)}."
                ),
                details={"expected": exp, "found": sorted(unique)},
            )
        return exp
    if len(unique) > 1:
        raise AppError(
            code="CURRENCY_MISMATCH",
            status_code=422,
            message=(f"Farklı para birimleri sessizce toplanamaz: {', '.join(sorted(unique))}."),
            details={"found": sorted(unique)},
        )
    return next(iter(unique), "TRY")
