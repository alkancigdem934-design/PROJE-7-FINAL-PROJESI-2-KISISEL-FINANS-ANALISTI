"""Pytest fixtures providing isolated temporary SQLite/disk storage and FastAPI TestClient."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from app.api.deps import get_rate_limiter
from app.core.config import get_settings
from app.main import create_app
from app.repositories.sqlite_store import reset_sqlite_store_cache
from app.security.jwt import clear_jwks_cache
from fastapi.testclient import TestClient


def _reset_runtime_caches() -> None:
    get_settings.cache_clear()
    reset_sqlite_store_cache()
    get_rate_limiter().reset()
    clear_jwks_cache()


@pytest.fixture()
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Configure isolated SQLite DB, local storage directory, and free local LLM provider."""
    data_dir = tmp_path / "storage"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "test_finance.db"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("APP_STORAGE_MODE", "local")
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("LOCAL_DATA_DIR", str(data_dir))
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(data_dir))
    monkeypatch.setenv("DEFAULT_LLM_PROVIDER", "local_free")
    monkeypatch.setenv("FALLBACK_LLM_PROVIDER", "local_free")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("API_INTERNAL_SECRET", "")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MINUTE", "500")
    monkeypatch.setenv("RATE_LIMIT_ANALYSIS_PER_MINUTE", "500")
    monkeypatch.setenv("RATE_LIMIT_DEFAULT_PER_MINUTE", "2000")

    _reset_runtime_caches()
    return data_dir


@pytest.fixture()
def client(isolated_env: Path) -> Iterator[TestClient]:
    """Yield an isolated FastAPI TestClient per test."""
    _ = isolated_env
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    _reset_runtime_caches()


def auth_headers(token: str) -> dict[str, str]:
    """Build Authorization Bearer header dict."""
    return {"Authorization": f"Bearer {token}"}


def register_user(
    client: TestClient,
    *,
    email: str,
    password: str = "GuvenliSifre123!",  # noqa: S107
    display_name: str = "Test Kullanıcısı",
    kvkk_accepted: bool = True,
) -> dict[str, Any]:
    """Register a user via /api/v1/auth/register and return token + user + headers."""
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": display_name,
            "kvkk_accepted": kvkk_accepted,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    token = body["access_token"]
    return {
        "id": body["user"]["id"],
        "email": body["user"]["email"],
        "token": token,
        "headers": auth_headers(token),
        "user": body["user"],
        "password": password,
    }


def login_user(
    client: TestClient,
    *,
    email: str,
    password: str = "GuvenliSifre123!",  # noqa: S107
) -> dict[str, Any]:
    """Login an existing user via /api/v1/auth/login and return token + user + headers."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    token = body["access_token"]
    return {
        "id": body["user"]["id"],
        "email": body["user"]["email"],
        "token": token,
        "headers": auth_headers(token),
        "user": body["user"],
        "password": password,
    }


@pytest.fixture()
def user_a(client: TestClient) -> dict[str, Any]:
    """Create and authenticate User A."""
    return register_user(
        client,
        email="user_a@example.test",
        display_name="Kullanıcı A",
    )


@pytest.fixture()
def user_b(client: TestClient) -> dict[str, Any]:
    """Create and authenticate User B."""
    return register_user(
        client,
        email="user_b@example.test",
        display_name="Kullanıcı B",
    )
