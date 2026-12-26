"""Deterministic period-over-period comparisons (never fabricated when missing)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.finance.currency import assert_single_currency
from app.finance.money import safe_ratio_str


def _delta_block(current: int, previous: int) -> dict[str, Any]:
    delta = current - previous
    change_ratio = safe_ratio_str(delta, abs(previous), decimals=4) if previous != 0 else None
    return {
        "current_minor": current,
        "previous_minor": previous,
        "delta_minor": delta,
        "change_ratio": change_ratio,
    }


def compute_period_comparison(
    current_metrics: Mapping[str, Any],
    previous_metrics: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Compare current and previous period metrics safely; return None when unavailable."""
    if not previous_metrics:
        return None

    cur_currency = str(current_metrics.get("currency", "TRY"))
    prev_currency = str(previous_metrics.get("currency", cur_currency))
    assert_single_currency([prev_currency], expected=cur_currency)

    return {
        "currency": cur_currency,
        "income": _delta_block(
            int(current_metrics.get("total_income_minor", 0)),
            int(previous_metrics.get("total_income_minor", 0)),
        ),
        "expense": _delta_block(
            int(current_metrics.get("total_expense_minor", 0)),
            int(previous_metrics.get("total_expense_minor", 0)),
        ),
        "debt_payment": _delta_block(
            int(current_metrics.get("total_debt_payment_minor", 0)),
            int(previous_metrics.get("total_debt_payment_minor", 0)),
        ),
        "saving": _delta_block(
            int(current_metrics.get("total_saving_minor", 0)),
            int(previous_metrics.get("total_saving_minor", 0)),
        ),
        "total_outflow": _delta_block(
            int(current_metrics.get("total_outflow_minor", 0)),
            int(previous_metrics.get("total_outflow_minor", 0)),
        ),
        "net_cashflow": _delta_block(
            int(current_metrics.get("net_cashflow_minor", 0)),
            int(previous_metrics.get("net_cashflow_minor", 0)),
        ),
    }
