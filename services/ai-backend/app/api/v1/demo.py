"""Synthetic Turkish demo seed endpoint (zero real PII)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_claims, get_store
from app.finance.currency import normalize_currency
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.finance import DemoSeedResponse
from app.security.jwt import TokenClaims

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/seed", response_model=DemoSeedResponse)
def seed_demo(
    currency: str = Query(default="TRY"),
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> DemoSeedResponse:
    norm_currency = normalize_currency(currency)
    counts = store.seed_demo_data(str(claims.user_id), currency=norm_currency)
    return DemoSeedResponse(
        transactions_created=counts["transactions_created"],
        budgets_created=counts["budgets_created"],
        goals_created=counts["goals_created"],
        currency=norm_currency,
        message="Sentetik Türkçe demo işlemleri, bütçeleri ve tasarruf hedefi yüklendi.",
    )
