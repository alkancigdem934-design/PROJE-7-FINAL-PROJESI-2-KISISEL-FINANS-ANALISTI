"""Unit tests for User-JWT SupabaseStore, Storage, config serverless safety, and deps routing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import jwt
import pytest
from app.api.deps import get_store
from app.core.config import Settings
from app.repositories.sqlite_store import SQLiteStore
from app.repositories.supabase_store import SupabaseStore

_FAKE_PUBLISHABLE_KEY = "sb_publishable_test_public_key_12345"
_FAKE_SECRET_KEY = "sb_secret_NEVER_SEND_THIS_ON_USER_CRUD_99999"
_USER_ID = "11111111-1111-4111-8111-111111111111"
_OTHER_USER_ID = "22222222-2222-4222-8222-222222222222"


def _make_user_jwt(user_id: str = _USER_ID, email: str = "ayse@example.com") -> str:
    return jwt.encode(
        {"sub": user_id, "email": email, "role": "authenticated"},
        "unit-test-only-signing-secret-32-chars",
        algorithm="HS256",
    )


def _make_settings(tmp_path: Path, *, mode: str = "supabase") -> Settings:
    return Settings(
        app_storage_mode="supabase" if mode == "supabase" else "local",
        next_public_supabase_url="https://demo-project.supabase.co",
        next_public_supabase_publishable_key=_FAKE_PUBLISHABLE_KEY,
        supabase_secret_key=_FAKE_SECRET_KEY,
        local_data_dir=str(tmp_path),
    )


def _assert_user_jwt_only_headers(request: httpx.Request, expected_jwt: str) -> None:
    auth = request.headers.get("authorization")
    apikey = request.headers.get("apikey")
    assert auth == f"Bearer {expected_jwt}"
    assert apikey == _FAKE_PUBLISHABLE_KEY
    assert _FAKE_SECRET_KEY not in (auth or "")
    assert _FAKE_SECRET_KEY not in (apikey or "")
    for val in request.headers.values():
        assert _FAKE_SECRET_KEY not in val


def test_config_vercel_tmp_fallback_and_supabase_aliases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("LOCAL_DATA_DIR", raising=False)
    monkeypatch.delenv("SQLITE_DB_PATH", raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://alias-project.supabase.co/")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_alias_key")

    settings = Settings(
        local_data_dir="",
        sqlite_db_path="",
        next_public_supabase_url="",
        next_public_supabase_publishable_key="",
    )
    assert settings.is_vercel_runtime is True
    assert settings.resolved_data_dir == Path("/tmp/ai-finance-data")
    assert settings.resolved_sqlite_db_path == Path("/tmp/ai-finance-data/finance.db")
    assert settings.supabase_url == "https://alias-project.supabase.co"
    assert settings.supabase_publishable_key == "sb_publishable_alias_key"


def test_get_store_routing_for_supabase_and_local(tmp_path: Path) -> None:
    supa_settings = _make_settings(tmp_path, mode="supabase")
    user_jwt = _make_user_jwt()

    supa_store = get_store(authorization=f"Bearer {user_jwt}", settings=supa_settings)
    assert isinstance(supa_store, SupabaseStore)
    assert supa_store.user_jwt == user_jwt
    supa_store.close()

    # Without Bearer token (e.g. unauthenticated /health or /categories), safe fallback to SQLite
    fallback_store = get_store(authorization=None, settings=supa_settings)
    assert isinstance(fallback_store, SQLiteStore)

    # Local mode always returns SQLiteStore even when Authorization header is present
    local_settings = _make_settings(tmp_path, mode="local")
    local_store = get_store(authorization=f"Bearer {user_jwt}", settings=local_settings)
    assert isinstance(local_store, SQLiteStore)


def test_supabase_store_user_jwt_headers_and_zero_secret_key(tmp_path: Path) -> None:
    user_jwt = _make_user_jwt()
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        _assert_user_jwt_only_headers(request, user_jwt)

        if request.url.path.endswith("/rest/v1/profiles") and request.method == "GET":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": _USER_ID,
                        "display_name": "Ayşe Yılmaz",
                        "preferred_currency": "TRY",
                        "locale": "tr-TR",
                        "monthly_income_target_minor": 5_000_000,
                        "onboarding_completed": True,
                        "created_at": "2026-12-26T10:00:00+00:00",
                        "updated_at": "2026-12-26T10:00:00+00:00",
                    }
                ],
            )
        if request.url.path.endswith("/rest/v1/transactions") and request.method == "GET":
            return httpx.Response(
                200,
                headers={"Content-Range": "0-0/1"},
                json=[
                    {
                        "id": "tx-1",
                        "user_id": _USER_ID,
                        "category_id": "00000000-0000-4000-8000-000000000003",
                        "type": "expense",
                        "amount_minor": 125_000,
                        "currency": "TRY",
                        "occurred_on": "2026-12-20",
                        "description": "Haftalık Market",
                        "merchant": "Örnek Market",
                        "source": "manual",
                        "is_recurring": False,
                        "metadata": {},
                        "created_at": "2026-12-20T10:00:00+00:00",
                        "updated_at": "2026-12-20T10:00:00+00:00",
                        "category": {
                            "slug": "market_gida",
                            "name_tr": "Market & Gıda",
                            "is_essential": True,
                        },
                    }
                ],
            )
        return httpx.Response(404, json={"message": "Not found"})

    store = SupabaseStore(
        _make_settings(tmp_path),
        user_jwt=user_jwt,
        transport=httpx.MockTransport(handler),
    )
    try:
        profile = store.get_profile(_USER_ID)
        assert profile is not None
        assert profile["display_name"] == "Ayşe Yılmaz"
        assert profile["email"] == "ayse@example.com"

        txs, total = store.list_transactions(_USER_ID, currency="TRY")
        assert total == 1
        assert len(txs) == 1
        assert txs[0]["category_slug"] == "market_gida"
        assert txs[0]["is_essential"] is True
        assert "user_id" not in txs[0]
        assert len(captured) == 2
    finally:
        store.close()


def test_supabase_store_idor_empty_list_returns_none_and_false(tmp_path: Path) -> None:
    user_jwt = _make_user_jwt(user_id=_USER_ID)

    def handler(request: httpx.Request) -> httpx.Response:
        _assert_user_jwt_only_headers(request, user_jwt)
        # Under PostgreSQL RLS, cross-tenant lookups return empty list []
        return httpx.Response(200, json=[])

    store = SupabaseStore(
        _make_settings(tmp_path),
        user_jwt=user_jwt,
        transport=httpx.MockTransport(handler),
    )
    try:
        assert store.get_profile(_OTHER_USER_ID) is None
        assert store.get_transaction(_USER_ID, "foreign-tx-id") is None
        assert (
            store.update_transaction(_USER_ID, "foreign-tx-id", {"description": "hacked"}) is None
        )
        assert store.delete_transaction(_USER_ID, "foreign-tx-id") is False
        assert store.delete_budget(_USER_ID, "foreign-budget-id") is False
        assert store.get_goal(_USER_ID, "foreign-goal-id") is None
        assert store.delete_goal(_USER_ID, "foreign-goal-id") is False
        assert store.get_report(_USER_ID, "foreign-report-id") is None
        assert store.delete_report(_USER_ID, "foreign-report-id") is None
        assert store.get_analysis_job_detail(_USER_ID, "foreign-job-id") is None
        assert store.update_recommendation_status(_USER_ID, "j1", "r1", "accepted") is None
    finally:
        store.close()


def test_supabase_store_create_transaction_and_nonfatal_mirror(tmp_path: Path) -> None:
    user_jwt = _make_user_jwt()
    mirror_hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        _assert_user_jwt_only_headers(request, user_jwt)
        path = request.url.path

        if path.endswith("/rest/v1/categories"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "00000000-0000-4000-8000-000000000003",
                        "slug": "market_gida",
                        "name_tr": "Market & Gıda",
                        "kind": "expense",
                        "is_essential": True,
                        "is_system": True,
                        "icon": "shopping-cart",
                        "color_token": "emerald",
                        "sort_order": 30,
                    }
                ],
            )
        if path.endswith("/rest/v1/transactions") and request.method == "POST":
            body: dict[str, Any] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                201,
                json=[
                    {
                        **body,
                        "created_at": "2026-12-26T10:00:00+00:00",
                        "updated_at": "2026-12-26T10:00:00+00:00",
                        "category": {
                            "slug": "market_gida",
                            "name_tr": "Market & Gıda",
                            "is_essential": True,
                        },
                    }
                ],
            )
        if path.endswith("/rest/v1/expenses") and request.method == "POST":
            mirror_body: dict[str, Any] = json.loads(request.content.decode("utf-8"))
            assert mirror_body["spent_at"] == "2026-12-26"
            assert mirror_body["amount_minor"] == 45_000
            mirror_hits.append("expenses")
            # Simulate optional table not migrated yet -> must remain non-fatal!
            return httpx.Response(404, json={"code": "PGRST205"})
        return httpx.Response(200, json=[])

    store = SupabaseStore(
        _make_settings(tmp_path),
        user_jwt=user_jwt,
        transport=httpx.MockTransport(handler),
    )
    try:
        tx = store.create_transaction(
            _USER_ID,
            {
                "type": "expense",
                "amount_minor": 45_000,
                "currency": "TRY",
                "occurred_on": "2026-12-26",
                "description": "Market alışverişi",
                "category_slug": "market_gida",
            },
        )
        assert tx["amount_minor"] == 45_000
        assert tx["category_slug"] == "market_gida"
        assert mirror_hits == ["expenses"]
    finally:
        store.close()


def test_supabase_storage_upload_download_delete_headers(tmp_path: Path) -> None:
    user_jwt = _make_user_jwt()
    sample_pdf = b"%PDF-1.4\n%fake-turkish-finance-report\n%%EOF"
    seen_calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        _assert_user_jwt_only_headers(request, user_jwt)
        seen_calls.append((request.method, request.url.path))
        if request.method == "POST" and "/storage/v1/object/financial-reports/" in request.url.path:
            assert request.headers.get("content-type") == "application/pdf"
            assert request.headers.get("x-upsert") == "true"
            assert request.content == sample_pdf
            return httpx.Response(200, json={"Key": f"financial-reports/{_USER_ID}/rep-1.pdf"})
        if (
            request.method == "GET"
            and "/storage/v1/object/authenticated/financial-reports/" in request.url.path
        ):
            return httpx.Response(
                200,
                content=sample_pdf,
                headers={"Content-Type": "application/pdf"},
            )
        if (
            request.method == "DELETE"
            and "/storage/v1/object/financial-reports/" in request.url.path
        ):
            return httpx.Response(200, json={"message": "Deleted"})
        return httpx.Response(404)

    store = SupabaseStore(
        _make_settings(tmp_path),
        user_jwt=user_jwt,
        transport=httpx.MockTransport(handler),
    )
    try:
        storage_path = store.upload_report_pdf(_USER_ID, "rep-1", sample_pdf)
        assert storage_path == f"supabase://financial-reports/{_USER_ID}/rep-1.pdf"

        downloaded = store.download_report_pdf(storage_path)
        assert downloaded == sample_pdf

        deleted = store.delete_report_pdf(storage_path)
        assert deleted is True
        assert seen_calls == [
            ("POST", f"/storage/v1/object/financial-reports/{_USER_ID}/rep-1.pdf"),
            ("GET", f"/storage/v1/object/authenticated/financial-reports/{_USER_ID}/rep-1.pdf"),
            ("DELETE", f"/storage/v1/object/financial-reports/{_USER_ID}/rep-1.pdf"),
        ]
    finally:
        store.close()
