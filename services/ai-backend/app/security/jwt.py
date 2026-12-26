"""JWT creation and verification for local HS256 and Supabase asymmetric JWKS."""

from __future__ import annotations

import hmac
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import jwt
from jwt import PyJWKSet
from jwt.exceptions import InvalidTokenError

from app.core.config import Settings
from app.core.errors import AuthenticationError

_SUPABASE_ALLOWED_ALGS = ("ES256", "RS256")
_JWKS_CACHE_TTL_SECONDS = 3600

_jwks_lock = threading.Lock()
_jwks_cache: dict[str, tuple[float, PyJWKSet]] = {}


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """Verified identity extracted exclusively from a validated JWT."""

    user_id: UUID
    email: str | None
    role: str
    issuer: str
    expires_at: int
    raw_token: str


def create_local_access_token(
    *,
    user_id: UUID,
    email: str,
    settings: Settings,
    role: str = "authenticated",
) -> tuple[str, int]:
    """Sign a local HS256 JWT with strict iss, aud, exp, iat, and UUID sub claims."""
    now = datetime.now(UTC)
    expires_in = settings.local_jwt_ttl_seconds
    exp = now + timedelta(seconds=expires_in)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "iss": settings.local_jwt_issuer,
        "aud": settings.local_jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.local_jwt_secret, algorithm="HS256")
    return token, expires_in


def _parse_user_uuid(sub: Any) -> UUID:
    if not isinstance(sub, str) or not sub.strip():
        raise AuthenticationError("Geçersiz kullanıcı kimliği (sub).")
    try:
        return UUID(sub)
    except ValueError as exc:
        raise AuthenticationError("Kullanıcı kimliği geçerli UUID değil.") from exc


def _fetch_supabase_jwks(jwks_url: str, *, force_refresh: bool = False) -> PyJWKSet:
    now = time.monotonic()
    with _jwks_lock:
        cached = _jwks_cache.get(jwks_url)
        if cached is not None and not force_refresh and cached[0] > now:
            return cached[1]
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(jwks_url)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AuthenticationError("JWKS anahtar sunucusuna ulaşılamadı.") from exc

    if not isinstance(payload, dict) or "keys" not in payload:
        raise AuthenticationError("Geçersiz JWKS yanıtı.")

    jwk_set = PyJWKSet.from_dict(payload)
    with _jwks_lock:
        _jwks_cache[jwks_url] = (now + _JWKS_CACHE_TTL_SECONDS, jwk_set)
    return jwk_set


def _verify_local_hs256(token: str, settings: Settings) -> TokenClaims:
    try:
        payload = jwt.decode(
            token,
            settings.local_jwt_secret,
            algorithms=["HS256"],
            issuer=settings.local_jwt_issuer,
            audience=settings.local_jwt_audience,
            options={"require": ["sub", "iss", "aud", "exp", "iat"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError("Oturum belirteci geçersiz veya süresi dolmuş.") from exc

    user_id = _parse_user_uuid(payload.get("sub"))
    email = payload.get("email") if isinstance(payload.get("email"), str) else None
    role = str(payload.get("role") or "authenticated")
    return TokenClaims(
        user_id=user_id,
        email=email,
        role=role,
        issuer=str(payload["iss"]),
        expires_at=int(payload["exp"]),
        raw_token=token,
    )


def _verify_supabase_jwks(token: str, settings: Settings) -> TokenClaims:
    supabase_url = settings.supabase_url
    if not supabase_url:
        raise AuthenticationError("Supabase URL yapılandırılmamış.")

    # Inspect unverified header strictly to block HS256 downgrade attacks
    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise AuthenticationError("Oturum belirteci başlığı okunamadı.") from exc

    alg = header.get("alg")
    kid = header.get("kid")
    if alg not in _SUPABASE_ALLOWED_ALGS:
        raise AuthenticationError("Desteklenmeyen JWT imzalama algoritması (yalnızca ES256/RS256).")

    jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
    jwk_set = _fetch_supabase_jwks(jwks_url)
    matching_key = None
    for key in jwk_set.keys:
        if kid is None or key.key_id == kid:
            matching_key = key
            break
    if matching_key is None:
        # Refresh once to support key rotation
        jwk_set = _fetch_supabase_jwks(jwks_url, force_refresh=True)
        for key in jwk_set.keys:
            if kid is None or key.key_id == kid:
                matching_key = key
                break
    if matching_key is None:
        raise AuthenticationError("JWT anahtar kimliği (kid) bulunamadı.")

    issuer = f"{supabase_url}/auth/v1"
    try:
        payload = jwt.decode(
            token,
            matching_key.key,
            algorithms=list(_SUPABASE_ALLOWED_ALGS),
            issuer=issuer,
            audience="authenticated",
            options={"require": ["sub", "iss", "aud", "exp"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError("Supabase oturum belirteci geçersiz veya süresi dolmuş.") from exc

    user_id = _parse_user_uuid(payload.get("sub"))
    email = payload.get("email") if isinstance(payload.get("email"), str) else None
    role = str(payload.get("role") or "authenticated")
    return TokenClaims(
        user_id=user_id,
        email=email,
        role=role,
        issuer=str(payload["iss"]),
        expires_at=int(payload["exp"]),
        raw_token=token,
    )


def verify_access_token(token: str, settings: Settings) -> TokenClaims:
    """Verify Bearer token strictly according to APP_STORAGE_MODE."""
    cleaned = token.strip()
    if not cleaned:
        raise AuthenticationError("Eksik oturum belirteci.")
    if settings.app_storage_mode == "supabase":
        return _verify_supabase_jwks(cleaned, settings)
    return _verify_local_hs256(cleaned, settings)


def verify_internal_secret(header_value: str | None, settings: Settings) -> bool:
    """Constant-time check for X-Internal-Secret with optional previous-secret rotation window."""
    current = settings.api_internal_secret.strip()
    previous = settings.api_internal_secret_previous.strip()
    if not current and not previous:
        return True
    if not header_value:
        return False
    candidate = header_value.strip()
    matched = False
    if current and hmac.compare_digest(candidate, current):
        matched = True
    if previous and hmac.compare_digest(candidate, previous):
        matched = True
    return matched


def clear_jwks_cache() -> None:
    """Clear cached JWKS sets (useful in tests)."""
    with _jwks_lock:
        _jwks_cache.clear()
