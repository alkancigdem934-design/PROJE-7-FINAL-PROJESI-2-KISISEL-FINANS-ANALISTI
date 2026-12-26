"""Dashboard summary endpoint powered purely by the deterministic Finance Engine."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_claims, get_store
from app.finance.currency import normalize_currency
from app.finance.metrics import compute_finance_metrics
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.api import DashboardSummaryResponse
from app.security.jwt import TokenClaims

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _default_month_range(today: date) -> tuple[date, date]:
    start = today.replace(day=1)
    last_day = calendar.monthrange(today.year, today.month)[1]
    return start, today.replace(day=last_day)


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    period_start: date | None = Query(default=None),
    period_end: date | None = Query(default=None),
    currency: str | None = Query(default=None),
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> DashboardSummaryResponse:
    user_id = str(claims.user_id)
    profile = store.get_profile(user_id)
    target_currency = normalize_currency(
        currency or (profile["preferred_currency"] if profile else "TRY")
    )

    default_start, default_end = _default_month_range(date.today())
    start = period_start or default_start
    end = period_end or default_end

    # Current period transactions scoped to target currency
    current_txs, _ = store.list_transactions(
        user_id,
        start_date=start.isoformat(),
        end_date=end.isoformat(),
        currency=target_currency,
        limit=5000,
        offset=0,
    )

    # Previous period of equal duration immediately prior to start
    duration_days = max(1, (end - start).days + 1)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=duration_days - 1)
    prev_txs, _ = store.list_transactions(
        user_id,
        start_date=prev_start.isoformat(),
        end_date=prev_end.isoformat(),
        currency=target_currency,
        limit=5000,
        offset=0,
    )
    previous_metrics = (
        compute_finance_metrics(
            prev_txs,
            currency=target_currency,
            period_start=prev_start,
            period_end=prev_end,
        )
        if prev_txs
        else None
    )

    budgets = store.list_budgets(
        user_id,
        period_month=start.replace(day=1).isoformat(),
        currency=target_currency,
    )
    goals = store.list_goals(user_id, currency=target_currency)

    metrics = compute_finance_metrics(
        current_txs,
        currency=target_currency,
        budgets=budgets,
        goals=goals,
        previous_metrics=previous_metrics,
        period_start=start,
        period_end=end,
    )

    recent_txs, _ = store.list_transactions(
        user_id,
        currency=target_currency,
        limit=8,
        offset=0,
    )

    return DashboardSummaryResponse(
        currency=metrics["currency"],
        period_start=start.isoformat(),
        period_end=end.isoformat(),
        transaction_count=metrics["transaction_count"],
        total_income_minor=metrics["total_income_minor"],
        total_expense_minor=metrics["total_expense_minor"],
        total_debt_payment_minor=metrics["total_debt_payment_minor"],
        total_saving_minor=metrics["total_saving_minor"],
        total_outflow_minor=metrics["total_outflow_minor"],
        net_cashflow_minor=metrics["net_cashflow_minor"],
        essential_expense_minor=metrics["essential_expense_minor"],
        discretionary_expense_minor=metrics["discretionary_expense_minor"],
        savings_rate=metrics["savings_rate"],
        debt_burden_ratio=metrics["debt_burden_ratio"],
        debt_burden_severity=metrics["debt_burden_severity"],
        budget_utilization_ratio=metrics["budget_utilization_ratio"],
        category_breakdowns=metrics["category_breakdowns"],
        budget_variances=metrics["budget_variances"],
        goal_projections=metrics["goal_projections"],
        has_previous_period=metrics["has_previous_period"],
        period_comparison=metrics["period_comparison"],
        recent_transactions=recent_txs,
    )
