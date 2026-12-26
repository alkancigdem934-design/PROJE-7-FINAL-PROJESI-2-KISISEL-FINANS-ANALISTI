"""FastAPI application factory, middleware, error handlers, and ASGI entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.core.errors import AppError, RateLimitError, build_error_envelope
from app.core.logging import configure_logging, get_logger, request_id_var
from app.repositories.sqlite_store import get_sqlite_store

logger = get_logger(__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.app_storage_mode == "local":
        get_sqlite_store(settings)
    logger.info(
        "backend_started",
        extra={
            "extra_fields": {
                "storage_mode": settings.app_storage_mode,
                "default_llm_provider": settings.default_llm_provider,
                "env": settings.app_env,
            }
        },
    )
    yield
    logger.info("backend_stopped")


def create_app() -> FastAPI:
    """Create and configure the ASGI FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="AI Finance Agent API",
        version=__version__,
        description=(
            "Deterministik Finance Engine, güvenli SQLite/Supabase veri katmanı, "
            "CSV/PDF servisleri ve çok ajanlı analiz orkestrasyon API'si."
        ),
        openapi_url="/openapi.json",
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-Id",
            "X-Internal-Secret",
            "Idempotency-Key",
        ],
    )

    @app.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-Id", "").strip() or str(uuid4())
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-Id"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        req_id = request_id_var.get() or str(uuid4())
        headers: dict[str, str] = {}
        if isinstance(exc, RateLimitError):
            headers["Retry-After"] = str(exc.retry_after_seconds)
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_envelope(
                code=exc.code,
                message=exc.message,
                request_id=req_id,
                details=exc.details,
            ),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        req_id = request_id_var.get() or str(uuid4())
        safe_errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": str(err.get("msg", "Geçersiz alan.")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=build_error_envelope(
                code="VALIDATION_ERROR",
                message="İstek verisi doğrulamadan geçemedi.",
                request_id=req_id,
                details=safe_errors,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        req_id = request_id_var.get() or str(uuid4())
        code = "NOT_FOUND" if exc.status_code == 404 else f"HTTP_{exc.status_code}"
        message = "İstenen kaynak bulunamadı." if exc.status_code == 404 else "İstek işlenemedi."
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_envelope(
                code=code,
                message=message,
                request_id=req_id,
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        req_id = request_id_var.get() or str(uuid4())
        logger.error(
            "unhandled_exception",
            extra={"extra_fields": {"error_type": type(exc).__name__}},
        )
        return JSONResponse(
            status_code=500,
            content=build_error_envelope(
                code="INTERNAL_ERROR",
                message="Beklenmeyen bir sunucu hatası oluştu.",
                request_id=req_id,
            ),
        )

    app.include_router(api_v1_router)
    return app


app = create_app()
