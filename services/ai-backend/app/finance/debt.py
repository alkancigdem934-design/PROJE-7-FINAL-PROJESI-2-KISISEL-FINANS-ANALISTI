"""Deterministic debt-burden ratio and severity classification."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.finance.money import safe_ratio_str


def compute_debt_burden(
    total_income_minor: int,
    total_debt_payment_minor: int,
) -> dict[str, Any]:
    """Classify debt payment burden relative to period income without floating point."""
    ratio = safe_ratio_str(total_debt_payment_minor, total_income_minor, decimals=4)
    if ratio is None:
        return {
            "debt_burden_ratio": None,
            "severity": "no_income" if total_debt_payment_minor > 0 else "none",
        }

    dec = Decimal(ratio)
    if dec == 0:
        severity = "none"
    elif dec <= Decimal("0.20"):
        severity = "low"
    elif dec <= Decimal("0.35"):
        severity = "moderate"
    elif dec <= Decimal("0.50"):
        severity = "high"
    else:
        severity = "critical"

    return {
        "debt_burden_ratio": ratio,
        "severity": severity,
    }
