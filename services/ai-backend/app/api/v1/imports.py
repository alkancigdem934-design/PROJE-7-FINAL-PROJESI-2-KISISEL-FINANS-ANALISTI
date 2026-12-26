"""CSV import preview and explicit confirmation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.deps import get_current_claims, get_store
from app.core.config import Settings, get_settings
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.api import (
    ImportConfirmResponse,
    ImportPreviewResponse,
    ImportRecordResponse,
)
from app.security.jwt import TokenClaims
from app.services.csv_import import confirm_csv_import, preview_csv_import

router = APIRouter(prefix="/imports", tags=["imports"])


@router.get("", response_model=list[ImportRecordResponse])
def list_imports(
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> list[ImportRecordResponse]:
    rows = store.list_imports(str(claims.user_id))
    return [ImportRecordResponse.model_validate(row) for row in rows]


@router.post("/preview", response_model=ImportPreviewResponse)
async def preview_import(
    file: UploadFile = File(...),
    currency: str = Form(default="TRY"),
    claims: TokenClaims = Depends(get_current_claims),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore = Depends(get_store),
) -> ImportPreviewResponse:
    # Read at most max_bytes + 1 to enforce size limit before loading unbounded body
    content = await file.read(settings.csv_max_bytes + 1)
    record = preview_csv_import(
        store=store,
        settings=settings,
        user_id=str(claims.user_id),
        content=content,
        filename=file.filename or "import.csv",
        content_type=file.content_type,
        default_currency=currency,
    )
    return ImportPreviewResponse.model_validate(record)


@router.post("/{import_id}/confirm", response_model=ImportConfirmResponse)
def confirm_import(
    import_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> ImportConfirmResponse:
    outcome = confirm_csv_import(
        store=store,
        user_id=str(claims.user_id),
        import_id=import_id,
    )
    return ImportConfirmResponse.model_validate(outcome)
