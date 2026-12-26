"""Budget management endpoints enriched with deterministic utilization metrics."""

from __future__ import annotations

import calendar
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_current_claims, get_store
from app.core.errors import NotFoundError
from app.finance.currency import normalize_currency
from app.finance.metrics import compute_finance_metrics
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.finance import BudgetCreateRequest, BudgetResponse
from app.security.jwt import TokenClaims

router = APIRouter(prefix="/budgets", tags=["budgets"])


def _enrich_budgets(
    store: SQLiteStore,
    user_id: str,
    budgets: list[dict[str, object]],
) -> list[BudgetResponse]:
    if not budgets:
        return []
    # Group by (period_month, currency) so mixed currencies are never combined
    variance_by_id: dict[str, dict[str, object]] = {}
    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    for b in budgets:
        key = (str(b["period_month"]), str(b["currency"]))
        groups.setdefault(key, []).append(b)

    for (period_month, currency), group in groups.items():
        month_start = date.fromisoformat(period_month[:10])
        last_day = calendar.monthrange(month_start.year, month_start.month)[1]
        month_end = month_start.replace(day=last_day)
        txs, _ = store.list_transactions(
            user_id,
            start_date=month_start.isoformat(),
            end_date=month_end.isoformat(),
            currency=currency,
            limit=5000,
            offset=0,
        )
        metrics = compute_finance_metrics(
            txs,
            currency=currency,
            budgets=group,
            period_start=month_start,
            period_end=month_end,
        )
        for v in metrics["budget_variances"]:
            bid = v.get("budget_id")
            if bid:
                variance_by_id[str(bid)] = v

    enriched: list[BudgetResponse] = []
    for b in budgets:
        bid = str(b["id"])
        var = variance_by_id.get(bid, {})
        enriched.append(
            BudgetResponse(
                id=bid,
                category_id=str(b["category_id"]),
                category_slug=str(b["category_slug"]),
                category_name_tr=str(b["category_name_tr"]),
                period_month=str(b["period_month"]),
                limit_minor=int(str(b["limit_minor"])),
                spent_minor=int(str(var.get("spent_minor", 0))),
                remaining_minor=int(str(var.get("remaining_minor", b["limit_minor"]))),
                utilization_ratio=str(var["utilization_ratio"])
                if var.get("utilization_ratio") is not None
                else None,
                status=str(var.get("status", "ok")),
                currency=str(b["currency"]),
                alert_threshold_pct=int(str(b["alert_threshold_pct"])),
                created_at=str(b["created_at"]),
                updated_at=str(b["updated_at"]),
            )
        )
    return enriched


@router.get("", response_model=list[BudgetResponse])
def list_budgets(
    period_month: date | None = Query(default=None),
    currency: str | None = Query(default=None),
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> list[BudgetResponse]:
    user_id = str(claims.user_id)
    rows = store.list_budgets(
        user_id,
        period_month=period_month.isoformat() if period_month else None,
        currency=normalize_currency(currency) if currency else None,
    )
    return _enrich_budgets(store, user_id, rows)


@router.post("", response_model=BudgetResponse, status_code=status.HTTP_201_CREATED)
def upsert_budget(
    payload: BudgetCreateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> BudgetResponse:
    user_id = str(claims.user_id)
    data = payload.model_dump()
    data["currency"] = normalize_currency(payload.currency)
    data["period_month"] = payload.period_month.isoformat()
    row = store.upsert_budget(user_id, data)
    return _enrich_budgets(store, user_id, [row])[0]


@router.delete("/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    budget_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> Response:
    deleted = store.delete_budget(str(claims.user_id), budget_id)
    if not deleted:
        raise NotFoundError("Bütçe bulunamadı.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
