"""Application error hierarchy and standardized JSON error envelope."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base structured domain error safe to expose to API clients."""

    def __init__(
        self,
        code: str,
        status_code: int = 400,
        message: str = "İstek işlenemedi.",
        details: dict[str, Any] | list[Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.message = message
        self.details = details


class AuthenticationError(AppError):
    """401 Unauthorized error."""

    def __init__(
        self,
        message: str = "Kimlik doğrulama başarısız.",
        code: str = "UNAUTHORIZED",
    ) -> None:
        super().__init__(code=code, status_code=401, message=message)


class AuthorizationError(AppError):
    """403 Forbidden error."""

    def __init__(
        self,
        message: str = "Bu işlem için yetkiniz yok.",
        code: str = "FORBIDDEN",
    ) -> None:
        super().__init__(code=code, status_code=403, message=message)


class NotFoundError(AppError):
    """404 Resource not found (also returned for cross-tenant IDOR lookups)."""

    def __init__(
        self,
        message: str = "Kayıt bulunamadı.",
        code: str = "RESOURCE_NOT_FOUND",
    ) -> None:
        super().__init__(code=code, status_code=404, message=message)


class ConflictError(AppError):
    """409 Conflict error (duplicate record or invalid state transition)."""

    def __init__(
        self,
        message: str = "İşlem mevcut durumla çakışıyor.",
        code: str = "CONFLICT",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, status_code=409, message=message, details=details)


class ValidationAppError(AppError):
    """422 Domain validation error."""

    def __init__(
        self,
        message: str = "Geçersiz veri girdisi.",
        code: str = "VALIDATION_ERROR",
        details: dict[str, Any] | list[Any] | None = None,
    ) -> None:
        super().__init__(code=code, status_code=422, message=message, details=details)


class RateLimitError(AppError):
    """429 Rate limit exceeded."""

    def __init__(
        self,
        message: str = "Çok fazla istek gönderildi. Lütfen biraz bekleyin.",
        retry_after_seconds: int = 60,
    ) -> None:
        super().__init__(
            code="RATE_LIMIT_EXCEEDED",
            status_code=429,
            message=message,
            details={"retry_after_seconds": retry_after_seconds},
        )
        self.retry_after_seconds = retry_after_seconds


def build_error_envelope(
    *,
    code: str,
    message: str,
    request_id: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    """Build standard API error envelope without stack traces or secrets."""
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
            "details": details if details is not None else {},
        }
    }
