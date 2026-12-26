"""Savings goals CRUD endpoints enriched with deterministic projections."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_current_claims, get_store
from app.core.errors import NotFoundError
from app.finance.currency import normalize_currency
from app.finance.goals import compute_goal_projections
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.finance import GoalCreateRequest, GoalResponse, GoalUpdateRequest
from app.security.jwt import TokenClaims

router = APIRouter(prefix="/goals", tags=["goals"])


def _to_goal_response(goal: dict[str, object]) -> GoalResponse:
    currency = str(goal["currency"])
    proj = compute_goal_projections(
        [goal],
        currency=currency,
        net_cashflow_minor=0,
        total_saving_minor=0,
    )
    info = proj[0] if proj else {}
    target_minor = int(str(goal["target_minor"]))
    current_minor = int(str(goal["current_minor"]))
    monthly_raw = goal.get("monthly_contribution_minor")
    monthly = int(str(monthly_raw)) if monthly_raw is not None else None
    est_raw = info.get("estimated_months_to_goal")
    return GoalResponse(
        id=str(goal["id"]),
        name=str(goal["name"]),
        target_minor=target_minor,
        current_minor=current_minor,
        remaining_minor=int(str(info.get("remaining_minor", max(0, target_minor - current_minor)))),
        progress_ratio=str(info["progress_ratio"])
        if info.get("progress_ratio") is not None
        else None,
        monthly_contribution_minor=monthly,
        estimated_months_to_goal=int(str(est_raw)) if est_raw is not None else None,
        currency=currency,
        target_date=str(goal["target_date"]) if goal.get("target_date") else None,
        status=str(goal["status"]),
        created_at=str(goal["created_at"]),
        updated_at=str(goal["updated_at"]),
    )


@router.get("", response_model=list[GoalResponse])
def list_goals(
    currency: str | None = Query(default=None),
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> list[GoalResponse]:
    rows = store.list_goals(
        str(claims.user_id),
        currency=normalize_currency(currency) if currency else None,
    )
    return [_to_goal_response(row) for row in rows]


@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: GoalCreateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> GoalResponse:
    data = payload.model_dump()
    data["currency"] = normalize_currency(payload.currency)
    data["target_date"] = payload.target_date.isoformat() if payload.target_date else None
    row = store.create_goal(str(claims.user_id), data)
    return _to_goal_response(row)


@router.patch("/{goal_id}", response_model=GoalResponse)
def update_goal(
    goal_id: str,
    payload: GoalUpdateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> GoalResponse:
    updates = payload.model_dump(exclude_none=True)
    if "target_date" in updates and payload.target_date is not None:
        updates["target_date"] = payload.target_date.isoformat()
    row = store.update_goal(str(claims.user_id), goal_id, updates)
    if row is None:
        raise NotFoundError("Tasarruf hedefi bulunamadı.")
    return _to_goal_response(row)


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    goal_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> Response:
    deleted = store.delete_goal(str(claims.user_id), goal_id)
    if not deleted:
        raise NotFoundError("Tasarruf hedefi bulunamadı.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
