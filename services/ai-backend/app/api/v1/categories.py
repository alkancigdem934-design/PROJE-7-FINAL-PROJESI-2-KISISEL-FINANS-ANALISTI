"""Category listing endpoint (15 standard Turkish categories + user custom)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_optional_claims, get_store
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.finance import CategoryResponse
from app.security.jwt import TokenClaims

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    claims: TokenClaims | None = Depends(get_optional_claims),
    store: SQLiteStore = Depends(get_store),
) -> list[CategoryResponse]:
    user_id = str(claims.user_id) if claims is not None else None
    rows = store.list_categories(user_id=user_id)
    return [CategoryResponse.model_validate(row) for row in rows]
