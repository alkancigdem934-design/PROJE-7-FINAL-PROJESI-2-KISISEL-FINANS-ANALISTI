"""Authentication and profile endpoints (zero-cost local HS256 JWT mode)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import check_rate_limit, get_current_claims, get_store
from app.core.config import Settings, get_settings
from app.core.errors import AppError, AuthenticationError, NotFoundError
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    PasswordResetRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    RegisterRequest,
)
from app.security.jwt import TokenClaims, create_local_access_token
from app.security.passwords import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _ensure_local_auth(settings: Settings) -> None:
    if settings.app_storage_mode != "local":
        raise AppError(
            code="USE_SUPABASE_AUTH",
            status_code=400,
            message="Supabase modunda kayıt ve giriş işlemleri Supabase Auth üzerinden yapılır.",
        )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    store: SQLiteStore = Depends(get_store),
) -> AuthTokenResponse:
    check_rate_limit(
        request,
        bucket="auth_register",
        limit=settings.rate_limit_auth_per_minute,
    )
    _ensure_local_auth(settings)
    pw_hash = hash_password(payload.password)
    profile = store.create_user(
        email=payload.email,
        password_hash=pw_hash,
        display_name=payload.display_name,
        kvkk_accepted=payload.kvkk_accepted,
    )
    token, expires_in = create_local_access_token(
        user_id=UUID(profile["id"]),
        email=payload.email,
        settings=settings,
    )
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=ProfileResponse.model_validate(profile),
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    store: SQLiteStore = Depends(get_store),
) -> AuthTokenResponse:
    check_rate_limit(
        request,
        bucket="auth_login",
        limit=settings.rate_limit_auth_per_minute,
    )
    _ensure_local_auth(settings)
    creds = store.get_user_credentials_by_email(payload.email)
    if creds is None or not verify_password(payload.password, creds["password_hash"]):
        raise AuthenticationError("E-posta veya şifre hatalı.", code="INVALID_CREDENTIALS")
    profile = store.get_profile(creds["id"])
    if profile is None:
        raise AuthenticationError("Kullanıcı profili bulunamadı.", code="INVALID_CREDENTIALS")
    token, expires_in = create_local_access_token(
        user_id=UUID(profile["id"]),
        email=creds["email"],
        settings=settings,
    )
    store.log_audit_event(profile["id"], "auth.login")
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=ProfileResponse.model_validate(profile),
    )


@router.post("/reset-password")
def reset_password(
    payload: PasswordResetRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    check_rate_limit(
        request,
        bucket="auth_reset",
        limit=settings.rate_limit_auth_per_minute,
    )
    # Non-enumerating response: never confirm whether email exists
    _ = payload.email
    return {
        "message": (
            "Eğer bu e-posta adresi sistemde kayıtlıysa, "
            "şifre sıfırlama talimatları gönderilecektir. "
            "(Lokal ücretsiz modda e-posta gönderimi devre dışıdır.)"
        )
    }


@router.get("/me", response_model=ProfileResponse)
def get_me(
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> ProfileResponse:
    profile = store.get_profile(str(claims.user_id))
    if profile is None:
        raise NotFoundError("Kullanıcı profili bulunamadı.")
    return ProfileResponse.model_validate(profile)


@router.patch("/profile", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> ProfileResponse:
    updates = payload.model_dump(exclude_none=True)
    updated = store.update_profile(str(claims.user_id), updates)
    if updated is None:
        raise NotFoundError("Kullanıcı profili bulunamadı.")
    store.log_audit_event(
        str(claims.user_id),
        "profile.updated",
        entity_type="profile",
        entity_id=str(claims.user_id),
        metadata={"fields": sorted(updates.keys())},
    )
    return ProfileResponse.model_validate(updated)
