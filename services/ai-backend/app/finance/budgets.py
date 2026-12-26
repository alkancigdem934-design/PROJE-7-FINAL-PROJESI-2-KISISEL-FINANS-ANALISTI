"""Deterministic budget variance calculations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from app.finance.currency import assert_single_currency
from app.finance.money import safe_ratio_str


def _field(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def compute_budget_variances(
    spent_by_category: Mapping[str, int],
    budgets: Sequence[Any] | None,
    *,
    currency: str,
) -> tuple[list[dict[str, Any]], str | None]:
    """Calculate per-budget spent/remaining/utilization variance and overall ratio."""
    if not budgets:
        return [], None

    variances: list[dict[str, Any]] = []
    total_limit = 0
    total_spent_budgeted = 0

    for budget in budgets:
        b_currency = str(_field(budget, "currency", currency))
        assert_single_currency([b_currency], expected=currency)

        limit_minor = int(_field(budget, "limit_minor", 0))
        if limit_minor <= 0:
            continue

        slug = str(_field(budget, "category_slug", "") or "")
        cat_id = _field(budget, "category_id")
        cat_key = slug or (str(cat_id) if cat_id is not None else "")
        threshold_pct = int(_field(budget, "alert_threshold_pct", 80))

        spent_minor = int(spent_by_category.get(slug, 0))
        if spent_minor == 0 and cat_id is not None:
            spent_minor = int(spent_by_category.get(str(cat_id), 0))

        variance_minor = limit_minor - spent_minor
        ratio = safe_ratio_str(spent_minor, limit_minor, decimals=4)
        ratio_dec = Decimal(ratio) if ratio is not None else Decimal("0")
        threshold_dec = Decimal(threshold_pct) / Decimal(100)

        if spent_minor > limit_minor:
            status = "exceeded"
        elif ratio_dec >= threshold_dec:
            status = "warning"
        else:
            status = "ok"

        total_limit += limit_minor
        total_spent_budgeted += spent_minor

        variances.append(
            {
                "budget_id": str(_field(budget, "id", "")) or None,
                "category_id": str(cat_id) if cat_id is not None else None,
                "category_slug": cat_key,
                "category_name_tr": str(_field(budget, "category_name_tr", cat_key)),
                "currency": currency,
                "limit_minor": limit_minor,
                "spent_minor": spent_minor,
                "remaining_minor": variance_minor,
                "variance_minor": variance_minor,
                "utilization_ratio": ratio,
                "alert_threshold_pct": threshold_pct,
                "status": status,
            }
        )

    overall_ratio = safe_ratio_str(total_spent_budgeted, total_limit, decimals=4)
    return variances, overall_ratio
