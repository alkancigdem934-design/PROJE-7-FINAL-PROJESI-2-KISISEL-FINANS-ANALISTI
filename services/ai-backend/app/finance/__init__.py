"""Deterministic Finance Engine (zero binary float arithmetic)."""

from app.finance.budgets import compute_budget_variances
from app.finance.comparisons import compute_period_comparison
from app.finance.currency import (
    CURRENCY_EXPONENTS,
    assert_single_currency,
    get_currency_exponent,
    get_currency_symbol,
    normalize_currency,
)
from app.finance.debt import compute_debt_burden
from app.finance.goals import compute_goal_projections
from app.finance.metrics import compute_finance_metrics
from app.finance.money import (
    decimal_to_minor,
    format_money_tr,
    minor_to_decimal,
    safe_percentage_str,
    safe_ratio_str,
)
from app.finance.parsing import parse_turkish_amount_minor

__all__ = [
    "CURRENCY_EXPONENTS",
    "assert_single_currency",
    "compute_budget_variances",
    "compute_debt_burden",
    "compute_finance_metrics",
    "compute_goal_projections",
    "compute_period_comparison",
    "decimal_to_minor",
    "format_money_tr",
    "get_currency_exponent",
    "get_currency_symbol",
    "minor_to_decimal",
    "normalize_currency",
    "parse_turkish_amount_minor",
    "safe_percentage_str",
    "safe_ratio_str",
]
