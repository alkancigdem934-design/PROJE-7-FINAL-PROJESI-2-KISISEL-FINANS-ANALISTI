"""Health check endpoint."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends

from app import __version__
from app.api.deps import get_store
from app.core.config import Settings, get_settings
from app.repositories.sqlite_store import SQLiteStore
from app.repositories.supabase_store import SupabaseStore
from app.schemas.api import HealthResponse

router = APIRouter(tags=["health"])


def _ping_supabase(settings: Settings) -> bool:
    if not settings.supabase_url or not settings.supabase_publishable_key:
        return False
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{settings.supabase_url}/auth/v1/.well-known/jwks.json")
            return resp.status_code == 200
    except httpx.HTTPError:
        return False


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    store: SQLiteStore | SupabaseStore = Depends(get_store),
) -> HealthResponse:
    db_ok = _ping_supabase(settings) if settings.app_storage_mode == "supabase" else store.ping()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        version=__version__,
        storage_mode=settings.app_storage_mode,
        default_llm_provider=settings.default_llm_provider,
        database_ok=db_ok,
    )
