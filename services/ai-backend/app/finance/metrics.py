"""Master deterministic Finance Engine entry point (zero I/O, zero float, zero LLM)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from app.finance.budgets import compute_budget_variances
from app.finance.comparisons import compute_period_comparison
from app.finance.currency import assert_single_currency, normalize_currency
from app.finance.debt import compute_debt_burden
from app.finance.goals import compute_goal_projections
from app.finance.money import safe_ratio_str

_VALID_TYPES = {"income", "expense", "debt_payment", "saving"}


def _field(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _date_to_str(val: date | str | None) -> str | None:
    if val is None:
        return None
    return val.isoformat() if isinstance(val, date) else str(val)


def compute_finance_metrics(
    items: Sequence[Any],
    *,
    currency: str = "TRY",
    budgets: Sequence[Any] | None = None,
    goals: Sequence[Any] | None = None,
    previous_metrics: Mapping[str, Any] | None = None,
    period_start: date | str | None = None,
    period_end: date | str | None = None,
) -> dict[str, Any]:
    """Compute exact deterministic cashflow, category, budget, debt, and goal metrics.

    Accounting formula (ADR-006):
      total_outflow_minor = total_expense_minor + total_debt_payment_minor
      net_cashflow_minor  = total_income_minor - total_outflow_minor
      total_saving_minor is tracked separately so savings are never double-counted as expense.
    """
    target_currency = normalize_currency(currency)

    total_income_minor = 0
    total_expense_minor = 0
    total_debt_payment_minor = 0
    total_saving_minor = 0
    essential_expense_minor = 0
    discretionary_expense_minor = 0

    excluded_item_ids: list[str] = []
    valid_count = 0

    category_totals: dict[str, dict[str, Any]] = {}
    spent_by_category_slug: dict[str, int] = {}

    for idx, item in enumerate(items):
        item_id = str(_field(item, "id", f"item_{idx}") or f"item_{idx}")
        item_currency_raw = _field(item, "currency", target_currency)
        if item_currency_raw is not None:
            assert_single_currency([str(item_currency_raw)], expected=target_currency)

        item_type = str(_field(item, "type", "") or "").strip().lower()
        raw_amount = _field(item, "amount_minor")

        if (
            item_type not in _VALID_TYPES
            or not isinstance(raw_amount, int)
            or isinstance(raw_amount, bool)
            or raw_amount <= 0
        ):
            excluded_item_ids.append(item_id)
            continue

        valid_count += 1
        cat_slug = str(_field(item, "category_slug", "diger") or "diger").strip().lower()
        cat_name = str(_field(item, "category_name_tr", cat_slug) or cat_slug)
        is_essential = bool(_field(item, "is_essential", False))

        if item_type == "income":
            total_income_minor += raw_amount
        elif item_type == "expense":
            total_expense_minor += raw_amount
            if is_essential:
                essential_expense_minor += raw_amount
            else:
                discretionary_expense_minor += raw_amount
            spent_by_category_slug[cat_slug] = spent_by_category_slug.get(cat_slug, 0) + raw_amount
        elif item_type == "debt_payment":
            total_debt_payment_minor += raw_amount
            spent_by_category_slug[cat_slug] = spent_by_category_slug.get(cat_slug, 0) + raw_amount
        elif item_type == "saving":
            total_saving_minor += raw_amount
            spent_by_category_slug[cat_slug] = spent_by_category_slug.get(cat_slug, 0) + raw_amount

        if item_type in ("expense", "debt_payment"):
            entry = category_totals.setdefault(
                cat_slug,
                {
                    "category_slug": cat_slug,
                    "category_name_tr": cat_name,
                    "is_essential": is_essential,
                    "amount_minor": 0,
                    "transaction_count": 0,
                    "currency": target_currency,
                },
            )
            entry["amount_minor"] += raw_amount
            entry["transaction_count"] += 1

    total_outflow_minor = total_expense_minor + total_debt_payment_minor
    net_cashflow_minor = total_income_minor - total_outflow_minor

    # Category shares relative to total outflow (zero-division safe)
    category_breakdowns: list[dict[str, Any]] = []
    for entry in sorted(
        category_totals.values(),
        key=lambda row: (-int(row["amount_minor"]), str(row["category_slug"])),
    ):
        share = safe_ratio_str(int(entry["amount_minor"]), total_outflow_minor, decimals=4)
        category_breakdowns.append(
            {
                **entry,
                "share_of_outflow": share,
            }
        )

    savings_rate = safe_ratio_str(total_saving_minor, total_income_minor, decimals=4)
    debt_info = compute_debt_burden(total_income_minor, total_debt_payment_minor)
    debt_burden_ratio: str | None = debt_info["debt_burden_ratio"]
    essential_ratio = safe_ratio_str(essential_expense_minor, total_expense_minor, decimals=4)

    budget_variances, budget_utilization_ratio = compute_budget_variances(
        spent_by_category_slug,
        budgets,
        currency=target_currency,
    )
    goal_projections = compute_goal_projections(
        goals,
        currency=target_currency,
        net_cashflow_minor=net_cashflow_minor,
        total_saving_minor=total_saving_minor,
    )

    base_metrics: dict[str, Any] = {
        "currency": target_currency,
        "total_income_minor": total_income_minor,
        "total_expense_minor": total_expense_minor,
        "total_debt_payment_minor": total_debt_payment_minor,
        "total_saving_minor": total_saving_minor,
        "total_outflow_minor": total_outflow_minor,
        "net_cashflow_minor": net_cashflow_minor,
    }
    period_comparison = compute_period_comparison(base_metrics, previous_metrics)
    has_previous_period = period_comparison is not None

    # Metric index for strict evidence-grounded AI agent references
    metric_index: dict[str, dict[str, Any]] = {
        "total_income": {
            "value": total_income_minor,
            "label_tr": "Toplam Gelir",
            "unit": "minor",
        },
        "total_expense": {
            "value": total_expense_minor,
            "label_tr": "Toplam Gider",
            "unit": "minor",
        },
        "total_debt_payment": {
            "value": total_debt_payment_minor,
            "label_tr": "Toplam Borç ve Kredi Ödemesi",
            "unit": "minor",
        },
        "total_saving": {
            "value": total_saving_minor,
            "label_tr": "Toplam Tasarruf",
            "unit": "minor",
        },
        "total_outflow": {
            "value": total_outflow_minor,
            "label_tr": "Toplam Nakit Çıkışı",
            "unit": "minor",
        },
        "net_cashflow": {
            "value": net_cashflow_minor,
            "label_tr": "Net Nakit Akışı",
            "unit": "minor",
        },
        "savings_rate": {
            "value": savings_rate,
            "label_tr": "Tasarruf Oranı",
            "unit": "ratio",
        },
        "debt_burden_ratio": {
            "value": debt_burden_ratio,
            "label_tr": "Borç Yükü Oranı",
            "unit": "ratio",
        },
        "budget_utilization_ratio": {
            "value": budget_utilization_ratio,
            "label_tr": "Bütçe Kullanım Oranı",
            "unit": "ratio",
        },
        "essential_expense": {
            "value": essential_expense_minor,
            "label_tr": "Zorunlu Giderler",
            "unit": "minor",
        },
        "discretionary_expense": {
            "value": discretionary_expense_minor,
            "label_tr": "İsteğe Bağlı Giderler",
            "unit": "minor",
        },
        "essential_ratio": {
            "value": essential_ratio,
            "label_tr": "Zorunlu Gider Oranı",
            "unit": "ratio",
        },
    }

    for cat in category_breakdowns:
        slug = str(cat["category_slug"])
        name_tr = str(cat["category_name_tr"])
        metric_index[f"cat_total:{slug}"] = {
            "value": int(cat["amount_minor"]),
            "label_tr": f"{name_tr} Toplamı",
            "unit": "minor",
        }
        metric_index[f"cat_share:{slug}"] = {
            "value": cat["share_of_outflow"],
            "label_tr": f"{name_tr} Payı",
            "unit": "ratio",
        }

    for variance in budget_variances:
        slug = str(variance["category_slug"])
        name_tr = str(variance["category_name_tr"])
        metric_index[f"budget_util:{slug}"] = {
            "value": variance["utilization_ratio"],
            "label_tr": f"{name_tr} Bütçe Kullanımı",
            "unit": "ratio",
        }

    return {
        "currency": target_currency,
        "period_start": _date_to_str(period_start),
        "period_end": _date_to_str(period_end),
        "transaction_count": valid_count,
        "total_income_minor": total_income_minor,
        "total_expense_minor": total_expense_minor,
        "total_debt_payment_minor": total_debt_payment_minor,
        "total_saving_minor": total_saving_minor,
        "total_outflow_minor": total_outflow_minor,
        "net_cashflow_minor": net_cashflow_minor,
        "essential_expense_minor": essential_expense_minor,
        "discretionary_expense_minor": discretionary_expense_minor,
        "essential_ratio": essential_ratio,
        "savings_rate": savings_rate,
        "debt_burden_ratio": debt_burden_ratio,
        "debt_burden_severity": debt_info["severity"],
        "budget_utilization_ratio": budget_utilization_ratio,
        "category_breakdowns": category_breakdowns,
        "budget_variances": budget_variances,
        "goal_projections": goal_projections,
        "has_previous_period": has_previous_period,
        "period_comparison": period_comparison,
        "metric_index": metric_index,
        "excluded_item_ids": excluded_item_ids,
    }
