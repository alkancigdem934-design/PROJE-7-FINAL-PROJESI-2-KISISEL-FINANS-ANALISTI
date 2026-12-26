"""FastAPI dependencies for auth, storage, internal secret, and rate limiting."""

from __future__ import annotations

from fastapi import Depends, Header, Request

from app.core.config import Settings, get_settings
from app.core.errors import AuthenticationError, AuthorizationError, RateLimitError
from app.repositories.sqlite_store import SQLiteStore, get_sqlite_store
from app.repositories.supabase_store import SupabaseStore
from app.security.jwt import TokenClaims, verify_access_token, verify_internal_secret
from app.security.rate_limit import InMemorySlidingWindowRateLimiter

_rate_limiter = InMemorySlidingWindowRateLimiter()


def get_rate_limiter() -> InMemorySlidingWindowRateLimiter:
    return _rate_limiter


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def get_store(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> SQLiteStore | SupabaseStore:
    if settings.app_storage_mode == "supabase":
        bearer_token = _extract_bearer_token(authorization)
        if bearer_token is not None:
            return SupabaseStore(settings=settings, user_jwt=bearer_token)
    return get_sqlite_store(settings)


def _check_internal_header(request: Request, settings: Settings) -> None:
    provided = request.headers.get("X-Internal-Secret")
    if settings.app_env == "production" and settings.api_internal_secret.strip():
        if not verify_internal_secret(provided, settings):
            raise AuthorizationError(
                "Geçersiz servis doğrulama anahtarı.", code="INVALID_INTERNAL_SECRET"
            )
    elif (
        provided is not None
        and settings.api_internal_secret.strip()
        and not verify_internal_secret(provided, settings)
    ):
        raise AuthorizationError(
            "Geçersiz servis doğrulama anahtarı.", code="INVALID_INTERNAL_SECRET"
        )


def get_current_claims(
    request: Request,
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore | SupabaseStore = Depends(get_store),
) -> TokenClaims:
    """Verify Authorization: Bearer <jwt> strictly and ensure user still exists."""
    _check_internal_header(request, settings)
    if not authorization:
        raise AuthenticationError("Oturum belirteci (Authorization header) gerekli.")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AuthenticationError("Authorization başlığı 'Bearer <token>' formatında olmalıdır.")
    claims = verify_access_token(parts[1], settings)
    if settings.app_storage_mode == "local":
        profile = store.get_profile(str(claims.user_id))
        if profile is None:
            raise AuthenticationError(
                "Oturum geçersiz veya hesap silinmiş.", code="ACCOUNT_NOT_FOUND"
            )
    return claims


def get_optional_claims(
    request: Request,
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore | SupabaseStore = Depends(get_store),
) -> TokenClaims | None:
    """Return verified claims if Authorization header is present, else None."""
    if not authorization:
        return None
    return get_current_claims(request, authorization, settings, store)


def check_rate_limit(
    request: Request,
    *,
    bucket: str,
    limit: int,
    window_seconds: int = 60,
    subject: str | None = None,
) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{bucket}:{subject or client_ip}"
    result = _rate_limiter.check(key, limit=limit, window_seconds=window_seconds)
    if not result.allowed:
        raise RateLimitError(retry_after_seconds=result.retry_after_seconds)
