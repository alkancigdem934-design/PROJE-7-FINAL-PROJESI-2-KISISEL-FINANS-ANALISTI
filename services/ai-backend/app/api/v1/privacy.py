"""KVKK privacy endpoints: consents, full JSON export, and atomic account deletion."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_current_claims, get_store
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.api import (
    PrivacyConsentRequest,
    PrivacyConsentResponse,
    PrivacyDeleteResponse,
    PrivacyExportResponse,
)
from app.security.jwt import TokenClaims

router = APIRouter(prefix="/privacy", tags=["privacy"])


def _sha256_short(raw: str | None) -> str | None:
    if not raw:
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


@router.get("/consents", response_model=list[PrivacyConsentResponse])
def list_consents(
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> list[PrivacyConsentResponse]:
    rows = store.list_consents(str(claims.user_id))
    return [PrivacyConsentResponse.model_validate(row) for row in rows]


@router.post("/consents", response_model=PrivacyConsentResponse)
def upsert_consent(
    payload: PrivacyConsentRequest,
    request: Request,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> PrivacyConsentResponse:
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    record = store.upsert_consent(
        str(claims.user_id),
        consent_type=payload.consent_type,
        version=payload.version,
        granted=payload.granted,
        ip_hash=_sha256_short(client_ip),
        user_agent_hash=_sha256_short(user_agent),
    )
    store.log_audit_event(
        str(claims.user_id),
        "privacy.consent_updated",
        entity_type="user_consent",
        entity_id=record["id"],
        metadata={
            "consent_type": payload.consent_type,
            "granted": payload.granted,
            "version": payload.version,
        },
    )
    return PrivacyConsentResponse.model_validate(record)


@router.post("/export", response_model=PrivacyExportResponse)
def export_data(
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> PrivacyExportResponse:
    user_id = str(claims.user_id)
    store.log_audit_event(user_id, "privacy.export_requested")
    data = store.export_user_data(user_id)
    return PrivacyExportResponse(
        exported_at=datetime.now(UTC).isoformat(),
        data=data,
    )


@router.delete("/account", response_model=PrivacyDeleteResponse)
def delete_account(
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> PrivacyDeleteResponse:
    removed_files = store.delete_user_account(str(claims.user_id))
    return PrivacyDeleteResponse(
        deleted=True,
        removed_files=removed_files,
        message=(
            "Hesabınız ve ilişkili tüm veriler ile rapor/içe aktarma "
            "dosyalarınız kalıcı olarak silindi."
        ),
    )
