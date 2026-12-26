"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app import __version__
from app.api.deps import get_store
from app.core.config import Settings, get_settings
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.api import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    store: SQLiteStore = Depends(get_store),
) -> HealthResponse:
    db_ok = store.ping()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        version=__version__,
        storage_mode=settings.app_storage_mode,
        default_llm_provider=settings.default_llm_provider,
        database_ok=db_ok,
    )
