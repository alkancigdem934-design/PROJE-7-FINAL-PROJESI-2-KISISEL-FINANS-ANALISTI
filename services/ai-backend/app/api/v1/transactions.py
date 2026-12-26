"""Transactions CRUD endpoints with strict user ownership isolation."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_current_claims, get_store
from app.core.errors import NotFoundError
from app.finance.currency import normalize_currency
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.finance import (
    TransactionCreateRequest,
    TransactionListResponse,
    TransactionResponse,
    TransactionUpdateRequest,
)
from app.security.jwt import TokenClaims

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionListResponse)
def list_transactions(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    tx_type: str | None = Query(default=None, alias="type"),
    category_slug: str | None = Query(default=None),
    currency: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> TransactionListResponse:
    norm_currency = normalize_currency(currency) if currency else None
    rows, total = store.list_transactions(
        str(claims.user_id),
        start_date=start_date.isoformat() if start_date else None,
        end_date=end_date.isoformat() if end_date else None,
        tx_type=tx_type,
        category_slug=category_slug,
        currency=norm_currency,
        search=search,
        limit=limit,
        offset=offset,
    )
    return TransactionListResponse(
        items=[TransactionResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> TransactionResponse:
    data = payload.model_dump()
    data["currency"] = normalize_currency(payload.currency)
    data["occurred_on"] = payload.occurred_on.isoformat()
    created = store.create_transaction(str(claims.user_id), data)
    store.log_audit_event(
        str(claims.user_id),
        "transaction.created",
        entity_type="transaction",
        entity_id=created["id"],
        metadata={"type": created["type"], "currency": created["currency"]},
    )
    return TransactionResponse.model_validate(created)


@router.patch("/{tx_id}", response_model=TransactionResponse)
def update_transaction(
    tx_id: str,
    payload: TransactionUpdateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> TransactionResponse:
    updates = payload.model_dump(exclude_none=True)
    if "currency" in updates:
        updates["currency"] = normalize_currency(str(updates["currency"]))
    if "occurred_on" in updates:
        updates["occurred_on"] = payload.occurred_on.isoformat() if payload.occurred_on else None
    updated = store.update_transaction(str(claims.user_id), tx_id, updates)
    if updated is None:
        raise NotFoundError("İşlem bulunamadı.")
    return TransactionResponse.model_validate(updated)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    tx_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> Response:
    deleted = store.delete_transaction(str(claims.user_id), tx_id)
    if not deleted:
        raise NotFoundError("İşlem bulunamadı.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
