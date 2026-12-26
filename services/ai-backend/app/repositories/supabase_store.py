"""User-JWT Supabase PostgREST & Storage repository enforcing strict RLS isolation.

Every database and Storage operation forwards the authenticated user's Supabase JWT
(`Authorization: Bearer <user_jwt>`) alongside the public `apikey` (publishable key).
`SUPABASE_SECRET_KEY` / `service_role` is NEVER used on user CRUD reads or writes so
PostgreSQL Row Level Security (ENABLE + FORCE RLS) remains the authoritative boundary.
"""

from __future__ import annotations

import re
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx
import jwt

from app.core.config import Settings
from app.core.errors import AppError, AuthenticationError, ConflictError, ValidationAppError
from app.core.logging import get_logger
from app.repositories.sqlite_store import SYSTEM_CATEGORIES

logger = get_logger(__name__)

_POSTGREST_FILTER_UNSAFE = re.compile(r"[,()*]")


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _format_decimal_6(value: Any) -> str:
    if value is None:
        return "0.000000"
    return f"{Decimal(str(value)).quantize(Decimal('0.000001'))}"


def _extract_email_from_jwt(token: str) -> str | None:
    try:
        payload = jwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False},
        )
    except Exception:
        return None
    email = payload.get("email")
    return email if isinstance(email, str) and email.strip() else None


class SupabaseStore:
    """PostgREST + Supabase Storage repository scoped strictly to one user's JWT."""

    def __init__(
        self,
        settings: Settings,
        *,
        user_jwt: str,
        client: httpx.Client | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.settings = settings
        self.base_url = settings.supabase_url
        self.publishable_key = settings.supabase_publishable_key
        self.reports_bucket = settings.supabase_reports_bucket.strip() or "financial-reports"
        self.user_jwt = user_jwt.strip()
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout, transport=transport)
        self._jwt_email = _extract_email_from_jwt(self.user_jwt)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _rest_url(self, table: str) -> str:
        return f"{self.base_url}/rest/v1/{table}"

    def _storage_url(self, suffix: str) -> str:
        return f"{self.base_url}/storage/v1/{suffix.lstrip('/')}"

    def _user_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        """Build headers using ONLY publishable apikey + authenticated user JWT."""
        if not self.base_url or not self.publishable_key:
            raise AppError(
                code="SUPABASE_NOT_CONFIGURED",
                status_code=503,
                message="Supabase bağlantı ayarları yapılandırılmamış.",
            )
        headers: dict[str, str] = {
            "apikey": self.publishable_key,
            "Authorization": f"Bearer {self.user_jwt}",
            "Accept": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def _request(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> httpx.Response:
        extra: dict[str, str] = {}
        if json_body is not None:
            extra["Content-Type"] = "application/json"
        if prefer:
            extra["Prefer"] = prefer
        try:
            response = self._client.request(
                method,
                self._rest_url(table),
                params=params,
                json=json_body,
                headers=self._user_headers(extra),
            )
        except httpx.HTTPError as exc:
            logger.error(
                "supabase_rest_network_error",
                extra={"extra_fields": {"table": table, "error_type": type(exc).__name__}},
            )
            raise AppError(
                code="SUPABASE_UNAVAILABLE",
                status_code=503,
                message="Veritabanı servisine şu anda ulaşılamıyor.",
            ) from exc

        if response.status_code == 401:
            raise AuthenticationError("Supabase oturumu geçersiz veya süresi dolmuş.")
        if response.status_code == 409:
            raise ConflictError("Kayıt çakışması oluştu.", code="CONFLICT")
        if response.status_code >= 400:
            logger.warning(
                "supabase_rest_error",
                extra={"extra_fields": {"table": table, "status": response.status_code}},
            )
            raise AppError(
                code="DATABASE_ERROR",
                status_code=502 if response.status_code >= 500 else 400,
                message="Veritabanı işlemi tamamlanamadı.",
            )
        return response

    @staticmethod
    def _parse_rows(response: httpx.Response) -> list[dict[str, Any]]:
        if response.status_code == 204 or not response.content:
            return []
        data = response.json()
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
        if isinstance(data, dict):
            return [data]
        return []

    @staticmethod
    def _parse_content_range_total(response: httpx.Response, fallback: int) -> int:
        header = response.headers.get("content-range") or response.headers.get("Content-Range")
        if not header or "/" not in header:
            return fallback
        total_part = header.rsplit("/", 1)[1].strip()
        if total_part.isdigit():
            return int(total_part)
        return fallback

    def _try_mirror(self, table: str, payload: dict[str, Any]) -> None:
        """Gracefully mirror to optional auxiliary Supabase tables (non-fatal)."""
        if not self.base_url or not self.publishable_key:
            return
        try:
            response = self._client.post(
                self._rest_url(table),
                json=payload,
                headers=self._user_headers(
                    {
                        "Content-Type": "application/json",
                        "Prefer": "return=minimal",
                    }
                ),
            )
            if response.status_code >= 400:
                logger.debug(
                    "supabase_optional_mirror_skipped",
                    extra={"extra_fields": {"table": table, "status": response.status_code}},
                )
        except Exception as exc:
            logger.debug(
                "supabase_optional_mirror_error",
                extra={"extra_fields": {"table": table, "error_type": type(exc).__name__}},
            )

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------
    def ping(self) -> bool:
        if not self.base_url or not self.publishable_key:
            return False
        try:
            response = self._client.get(
                self._rest_url("categories"),
                params={"select": "id", "limit": "1"},
                headers=self._user_headers(),
            )
            return response.status_code < 500
        except httpx.HTTPError:
            return False

    # ------------------------------------------------------------------
    # Profiles
    # ------------------------------------------------------------------
    def _format_profile(self, row: dict[str, Any]) -> dict[str, Any]:
        data = dict(row)
        data["preferred_currency"] = str(data.get("preferred_currency") or "TRY").strip().upper()
        data["onboarding_completed"] = bool(data.get("onboarding_completed", False))
        if not data.get("email") and self._jwt_email:
            data["email"] = self._jwt_email
        return data

    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        resp = self._request(
            "GET",
            "profiles",
            params={"id": f"eq.{user_id}", "select": "*"},
        )
        rows = self._parse_rows(resp)
        if not rows:
            return None
        return self._format_profile(rows[0])

    def update_profile(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "display_name",
            "preferred_currency",
            "locale",
            "monthly_income_target_minor",
            "onboarding_completed",
        }
        filtered = {k: v for k, v in updates.items() if k in allowed and v is not None}
        if not filtered:
            return self.get_profile(user_id)
        if "onboarding_completed" in filtered:
            filtered["onboarding_completed"] = bool(filtered["onboarding_completed"])
        filtered["updated_at"] = _now_iso()
        resp = self._request(
            "PATCH",
            "profiles",
            params={"id": f"eq.{user_id}", "select": "*"},
            json_body=filtered,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        if not rows:
            return None
        return self._format_profile(rows[0])

    # ------------------------------------------------------------------
    # Categories
    # ------------------------------------------------------------------
    def list_categories(self, user_id: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "select": "id,slug,name_tr,kind,is_essential,is_system,icon,color_token,sort_order",
            "order": "sort_order.asc,name_tr.asc",
        }
        if not user_id:
            params["is_system"] = "eq.true"
        resp = self._request("GET", "categories", params=params)
        rows = self._parse_rows(resp)
        if not rows:
            return [
                {
                    **cat,
                    "is_system": True,
                }
                for cat in SYSTEM_CATEGORIES
            ]
        result: list[dict[str, Any]] = []
        for row in rows:
            d = dict(row)
            d["is_essential"] = bool(d.get("is_essential", False))
            d["is_system"] = bool(d.get("is_system", False))
            result.append(d)
        return result

    def resolve_category(
        self,
        user_id: str,
        *,
        category_id: str | None = None,
        category_slug: str | None = None,
    ) -> dict[str, Any] | None:
        categories = self.list_categories(user_id=user_id)
        if category_id:
            for cat in categories:
                if str(cat["id"]) == category_id:
                    return cat
        if category_slug:
            target = category_slug.strip().lower()
            # Prefer user custom category over system category if both exist
            matches = [cat for cat in categories if str(cat["slug"]).lower() == target]
            if matches:
                matches.sort(key=lambda c: bool(c.get("is_system", True)))
                return matches[0]
        for cat in categories:
            if str(cat["slug"]).lower() == "diger":
                return cat
        return categories[0] if categories else None

    # ------------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------------
    @staticmethod
    def _format_transaction(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        cat_embed = d.pop("category", None)
        if isinstance(cat_embed, dict):
            d["category_slug"] = str(cat_embed.get("slug") or "diger")
            d["category_name_tr"] = str(cat_embed.get("name_tr") or "Diğer")
            d["is_essential"] = bool(cat_embed.get("is_essential", False))
        else:
            d["category_slug"] = str(d.get("category_slug") or "diger")
            d["category_name_tr"] = str(d.get("category_name_tr") or "Diğer")
            d["is_essential"] = bool(d.get("is_essential", False))
        d["currency"] = str(d.get("currency") or "TRY").strip().upper()
        d["is_recurring"] = bool(d.get("is_recurring", False))
        if not isinstance(d.get("metadata"), dict):
            d["metadata"] = {}
        d.pop("user_id", None)
        d.pop("idempotency_key", None)
        return d

    def create_transaction(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        select_expr = "*,category:categories(slug,name_tr,is_essential)"
        idemp = data.get("idempotency_key")
        if idemp:
            existing_resp = self._request(
                "GET",
                "transactions",
                params={
                    "user_id": f"eq.{user_id}",
                    "idempotency_key": f"eq.{idemp}",
                    "select": select_expr,
                },
            )
            existing_rows = self._parse_rows(existing_resp)
            if existing_rows:
                return self._format_transaction(existing_rows[0])

        cat = self.resolve_category(
            user_id,
            category_id=data.get("category_id"),
            category_slug=data.get("category_slug"),
        )
        tx_id = str(data.get("id") or uuid4())
        currency = str(data.get("currency", "TRY")).strip().upper()
        tx_type = str(data["type"])
        amount_minor = int(data["amount_minor"])
        occurred_on = str(data["occurred_on"])
        description = str(data["description"]).strip()[:300]
        merchant = data.get("merchant")
        source = str(data.get("source", "manual"))
        is_recurring = bool(data.get("is_recurring", False))

        payload: dict[str, Any] = {
            "id": tx_id,
            "user_id": user_id,
            "account_id": data.get("account_id"),
            "category_id": cat["id"] if cat else None,
            "import_id": data.get("import_id"),
            "analysis_job_id": data.get("analysis_job_id"),
            "type": tx_type,
            "amount_minor": amount_minor,
            "currency": currency,
            "occurred_on": occurred_on,
            "description": description,
            "merchant": merchant,
            "source": source,
            "is_recurring": is_recurring,
            "idempotency_key": idemp,
            "metadata": data.get("metadata") or {},
        }
        resp = self._request(
            "POST",
            "transactions",
            params={"select": select_expr},
            json_body=payload,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        created = (
            self._format_transaction(rows[0])
            if rows
            else self._format_transaction(
                {
                    **payload,
                    "category_slug": cat["slug"] if cat else "diger",
                    "category_name_tr": cat["name_tr"] if cat else "Diğer",
                    "is_essential": bool(cat.get("is_essential", False)) if cat else False,
                    "created_at": _now_iso(),
                    "updated_at": _now_iso(),
                }
            )
        )

        # Non-fatal mirror to optional domain tables (income / expenses from migration 0002)
        if tx_type == "income":
            self._try_mirror(
                "income",
                {
                    "user_id": user_id,
                    "account_id": data.get("account_id"),
                    "category_id": cat["id"] if cat else None,
                    "description": description,
                    "amount_minor": amount_minor,
                    "currency": currency,
                    "received_at": occurred_on,
                    "is_recurring": is_recurring,
                    "source": source,
                },
            )
        elif tx_type == "expense":
            self._try_mirror(
                "expenses",
                {
                    "user_id": user_id,
                    "account_id": data.get("account_id"),
                    "category_id": cat["id"] if cat else None,
                    "category_slug": created["category_slug"],
                    "description": description,
                    "amount_minor": amount_minor,
                    "currency": currency,
                    "spent_at": occurred_on,
                    "is_recurring": is_recurring,
                    "is_approximate": False,
                    "source": source,
                },
            )
        return created

    def get_transaction(self, user_id: str, tx_id: str) -> dict[str, Any] | None:
        resp = self._request(
            "GET",
            "transactions",
            params={
                "id": f"eq.{tx_id}",
                "user_id": f"eq.{user_id}",
                "select": "*,category:categories(slug,name_tr,is_essential)",
            },
        )
        rows = self._parse_rows(resp)
        return self._format_transaction(rows[0]) if rows else None

    def list_transactions(
        self,
        user_id: str,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        tx_type: str | None = None,
        category_slug: str | None = None,
        currency: str | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        params: list[tuple[str, str | int | float | bool | None]] = [
            ("user_id", f"eq.{user_id}"),
            ("select", "*,category:categories(slug,name_tr,is_essential)"),
            ("order", "occurred_on.desc,created_at.desc"),
            ("limit", str(limit)),
            ("offset", str(offset)),
        ]
        if start_date:
            params.append(("occurred_on", f"gte.{start_date}"))
        if end_date:
            params.append(("occurred_on", f"lte.{end_date}"))
        if tx_type:
            params.append(("type", f"eq.{tx_type}"))
        if category_slug:
            categories = self.list_categories(user_id=user_id)
            target = category_slug.strip().lower()
            matching_ids = [str(c["id"]) for c in categories if str(c["slug"]).lower() == target]
            if not matching_ids:
                return [], 0
            if len(matching_ids) == 1:
                params.append(("category_id", f"eq.{matching_ids[0]}"))
            else:
                params.append(("category_id", f"in.({','.join(matching_ids)})"))
        if currency:
            params.append(("currency", f"eq.{currency.strip().upper()}"))
        if search:
            safe_q = _POSTGREST_FILTER_UNSAFE.sub(" ", search.strip()).strip()
            if safe_q:
                params.append(("or", f"(description.ilike.*{safe_q}*,merchant.ilike.*{safe_q}*)"))

        try:
            response = self._client.get(
                self._rest_url("transactions"),
                params=params,
                headers=self._user_headers({"Prefer": "count=exact"}),
            )
        except httpx.HTTPError as exc:
            raise AppError(
                code="SUPABASE_UNAVAILABLE",
                status_code=503,
                message="İşlem listesi yüklenemedi.",
            ) from exc

        if response.status_code == 401:
            raise AuthenticationError("Supabase oturumu geçersiz veya süresi dolmuş.")
        if response.status_code >= 400:
            raise AppError(
                code="DATABASE_ERROR",
                status_code=502 if response.status_code >= 500 else 400,
                message="İşlemler okunamadı.",
            )

        rows = [self._format_transaction(r) for r in self._parse_rows(response)]
        total = self._parse_content_range_total(response, fallback=len(rows))
        return rows, total

    def update_transaction(
        self,
        user_id: str,
        tx_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        db_updates: dict[str, Any] = {}
        for key in ("type", "amount_minor", "currency", "occurred_on", "description", "merchant"):
            if key in updates and updates[key] is not None:
                db_updates[key] = updates[key]
        if "is_recurring" in updates and updates["is_recurring"] is not None:
            db_updates["is_recurring"] = bool(updates["is_recurring"])
        if updates.get("category_id") or updates.get("category_slug"):
            cat = self.resolve_category(
                user_id,
                category_id=updates.get("category_id"),
                category_slug=updates.get("category_slug"),
            )
            if cat is not None:
                db_updates["category_id"] = cat["id"]
        if not db_updates:
            return self.get_transaction(user_id, tx_id)
        db_updates["updated_at"] = _now_iso()

        resp = self._request(
            "PATCH",
            "transactions",
            params={
                "id": f"eq.{tx_id}",
                "user_id": f"eq.{user_id}",
                "select": "*,category:categories(slug,name_tr,is_essential)",
            },
            json_body=db_updates,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        return self._format_transaction(rows[0]) if rows else None

    def delete_transaction(self, user_id: str, tx_id: str) -> bool:
        resp = self._request(
            "DELETE",
            "transactions",
            params={"id": f"eq.{tx_id}", "user_id": f"eq.{user_id}", "select": "id"},
            prefer="return=representation",
        )
        return bool(self._parse_rows(resp))

    def find_duplicate_signatures(self, user_id: str) -> set[tuple[str, int, str, str]]:
        resp = self._request(
            "GET",
            "transactions",
            params={
                "user_id": f"eq.{user_id}",
                "select": "occurred_on,amount_minor,type,description",
                "limit": "5000",
            },
        )
        rows = self._parse_rows(resp)
        return {
            (
                str(r["occurred_on"]),
                int(r["amount_minor"]),
                str(r["type"]),
                str(r["description"]).strip().lower(),
            )
            for r in rows
        }

    # ------------------------------------------------------------------
    # Budgets
    # ------------------------------------------------------------------
    @staticmethod
    def _format_budget(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        cat_embed = d.pop("category", None)
        if isinstance(cat_embed, dict):
            d["category_slug"] = str(cat_embed.get("slug") or "diger")
            d["category_name_tr"] = str(cat_embed.get("name_tr") or "Diğer")
        else:
            d["category_slug"] = str(d.get("category_slug") or "diger")
            d["category_name_tr"] = str(d.get("category_name_tr") or "Diğer")
        d["currency"] = str(d.get("currency") or "TRY").strip().upper()
        d.pop("user_id", None)
        return d

    def upsert_budget(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        cat = self.resolve_category(
            user_id,
            category_id=data.get("category_id"),
            category_slug=data.get("category_slug"),
        )
        if cat is None:
            raise ValidationAppError("Geçerli kategori bulunamadı.", code="INVALID_CATEGORY")
        period_month = str(data["period_month"])[:7] + "-01"
        currency = str(data.get("currency", "TRY")).strip().upper()
        payload = {
            "user_id": user_id,
            "category_id": cat["id"],
            "period_month": period_month,
            "limit_minor": int(data["limit_minor"]),
            "currency": currency,
            "alert_threshold_pct": int(data.get("alert_threshold_pct", 80)),
            "updated_at": _now_iso(),
        }
        resp = self._request(
            "POST",
            "budgets",
            params={
                "on_conflict": "user_id,category_id,period_month,currency",
                "select": "*,category:categories(slug,name_tr)",
            },
            json_body=payload,
            prefer="resolution=merge-duplicates,return=representation",
        )
        rows = self._parse_rows(resp)
        assert rows
        return self._format_budget(rows[0])

    # Alias matching Supabase repository interface
    create_budget = upsert_budget

    def list_budgets(
        self,
        user_id: str,
        *,
        period_month: str | None = None,
        currency: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "user_id": f"eq.{user_id}",
            "select": "*,category:categories(slug,name_tr)",
            "order": "period_month.desc",
        }
        if period_month:
            params["period_month"] = f"eq.{period_month[:7]}-01"
        if currency:
            params["currency"] = f"eq.{currency.strip().upper()}"
        resp = self._request("GET", "budgets", params=params)
        return [self._format_budget(r) for r in self._parse_rows(resp)]

    def delete_budget(self, user_id: str, budget_id: str) -> bool:
        resp = self._request(
            "DELETE",
            "budgets",
            params={"id": f"eq.{budget_id}", "user_id": f"eq.{user_id}", "select": "id"},
            prefer="return=representation",
        )
        return bool(self._parse_rows(resp))

    # ------------------------------------------------------------------
    # Savings Goals
    # ------------------------------------------------------------------
    @staticmethod
    def _format_goal(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["currency"] = str(d.get("currency") or "TRY").strip().upper()
        d.pop("user_id", None)
        return d

    def create_goal(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "id": str(data.get("id") or uuid4()),
            "user_id": user_id,
            "name": str(data["name"]).strip()[:160],
            "target_minor": int(data["target_minor"]),
            "current_minor": int(data.get("current_minor", 0)),
            "monthly_contribution_minor": data.get("monthly_contribution_minor"),
            "currency": str(data.get("currency", "TRY")).strip().upper(),
            "target_date": str(data["target_date"]) if data.get("target_date") else None,
            "status": str(data.get("status", "active")),
        }
        resp = self._request(
            "POST",
            "savings_goals",
            params={"select": "*"},
            json_body=payload,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        assert rows
        return self._format_goal(rows[0])

    def get_goal(self, user_id: str, goal_id: str) -> dict[str, Any] | None:
        resp = self._request(
            "GET",
            "savings_goals",
            params={"id": f"eq.{goal_id}", "user_id": f"eq.{user_id}", "select": "*"},
        )
        rows = self._parse_rows(resp)
        return self._format_goal(rows[0]) if rows else None

    def list_goals(self, user_id: str, *, currency: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "user_id": f"eq.{user_id}",
            "select": "*",
            "order": "created_at.desc",
        }
        if currency:
            params["currency"] = f"eq.{currency.strip().upper()}"
        resp = self._request("GET", "savings_goals", params=params)
        return [self._format_goal(r) for r in self._parse_rows(resp)]

    def update_goal(
        self, user_id: str, goal_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        allowed = {
            "name",
            "target_minor",
            "current_minor",
            "monthly_contribution_minor",
            "target_date",
            "status",
        }
        filtered = {k: v for k, v in updates.items() if k in allowed and v is not None}
        if not filtered:
            return self.get_goal(user_id, goal_id)
        filtered["updated_at"] = _now_iso()
        resp = self._request(
            "PATCH",
            "savings_goals",
            params={"id": f"eq.{goal_id}", "user_id": f"eq.{user_id}", "select": "*"},
            json_body=filtered,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        return self._format_goal(rows[0]) if rows else None

    def delete_goal(self, user_id: str, goal_id: str) -> bool:
        resp = self._request(
            "DELETE",
            "savings_goals",
            params={"id": f"eq.{goal_id}", "user_id": f"eq.{user_id}", "select": "id"},
            prefer="return=representation",
        )
        return bool(self._parse_rows(resp))

    # ------------------------------------------------------------------
    # Analysis Jobs, Results, Recommendations & Agent Runs
    # ------------------------------------------------------------------
    @staticmethod
    def _format_analysis_job(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["currency"] = str(d.get("currency") or "TRY").strip().upper()
        d["clarification_questions"] = list(d.get("clarification_questions") or [])
        d["pending_extractions"] = list(d.get("pending_extractions") or [])
        d["estimated_cost_usd"] = _format_decimal_6(d.get("estimated_cost_usd"))
        d.pop("user_id", None)
        d.pop("idempotency_key", None)
        return d

    def create_analysis_job(
        self, user_id: str, data: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        idemp = data.get("idempotency_key")
        if idemp:
            existing_resp = self._request(
                "GET",
                "analysis_jobs",
                params={
                    "user_id": f"eq.{user_id}",
                    "idempotency_key": f"eq.{idemp}",
                    "select": "*",
                },
            )
            existing_rows = self._parse_rows(existing_resp)
            if existing_rows:
                return self._format_analysis_job(existing_rows[0]), False

        now = _now_iso()
        expires = (datetime.now(UTC) + timedelta(hours=24)).isoformat()
        payload: dict[str, Any] = {
            "id": str(uuid4()),
            "user_id": user_id,
            "status": "queued",
            "input_mode": str(data.get("input_mode", "combined")),
            "currency": str(data.get("currency", "TRY")).strip().upper(),
            "period_start": data.get("period_start"),
            "period_end": data.get("period_end"),
            "redacted_input_hash": data.get("redacted_input_hash"),
            "clarification_round": 0,
            "clarification_questions": [],
            "pending_extractions": [],
            "idempotency_key": idemp,
            "started_at": now,
            "expires_at": expires,
        }
        resp = self._request(
            "POST",
            "analysis_jobs",
            params={"select": "*"},
            json_body=payload,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        assert rows
        return self._format_analysis_job(rows[0]), True

    def list_analysis_jobs(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        resp = self._request(
            "GET",
            "analysis_jobs",
            params={
                "user_id": f"eq.{user_id}",
                "select": "*",
                "order": "created_at.desc",
                "limit": str(limit),
            },
        )
        return [self._format_analysis_job(r) for r in self._parse_rows(resp)]

    def update_analysis_job(
        self, user_id: str, job_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        db_updates: dict[str, Any] = {}
        scalar_cols = (
            "status",
            "clarification_round",
            "error_code",
            "error_message",
            "provider_used",
            "total_tokens",
            "completed_at",
            "clarification_questions",
            "pending_extractions",
        )
        for col in scalar_cols:
            if col in updates:
                db_updates[col] = updates[col]
        if "estimated_cost_usd" in updates and updates["estimated_cost_usd"] is not None:
            db_updates["estimated_cost_usd"] = _format_decimal_6(updates["estimated_cost_usd"])
        db_updates["updated_at"] = _now_iso()

        resp = self._request(
            "PATCH",
            "analysis_jobs",
            params={"id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "select": "*"},
            json_body=db_updates,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        return self._format_analysis_job(rows[0]) if rows else None

    def save_analysis_output(
        self,
        user_id: str,
        job_id: str,
        *,
        result: dict[str, Any] | None = None,
        recommendations: list[dict[str, Any]] | None = None,
        agent_runs: list[dict[str, Any]] | None = None,
    ) -> None:
        owner_resp = self._request(
            "GET",
            "analysis_jobs",
            params={"id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "select": "id"},
        )
        if not self._parse_rows(owner_resp):
            return

        now = _now_iso()
        if result is not None:
            metrics_json = result.get("metrics_json") or result.get("metrics") or {}
            summary_tr = str(result.get("summary_tr", ""))
            key_findings = result.get("key_findings_json") or result.get("key_findings") or []
            risks_json = result.get("risks_json") or result.get("risks") or []
            critic_status = str(result.get("critic_status", "approved"))
            critic_notes = result.get("critic_notes_json") or result.get("critic_notes") or []

            res_payload = {
                "job_id": job_id,
                "user_id": user_id,
                "metrics_json": metrics_json,
                "summary_tr": summary_tr,
                "key_findings_json": key_findings,
                "risks_json": risks_json,
                "report_narrative_tr": result.get("report_narrative_tr"),
                "critic_status": critic_status,
                "critic_notes_json": critic_notes,
                "needs_user_review": bool(result.get("needs_user_review", False)),
                "has_previous_period": bool(result.get("has_previous_period", False)),
                "ai_generated": bool(result.get("ai_generated", True)),
                "schema_version": str(result.get("schema_version", "1.0")),
                "updated_at": now,
            }
            self._request(
                "POST",
                "analysis_results",
                params={"on_conflict": "job_id,user_id"},
                json_body=res_payload,
                prefer="resolution=merge-duplicates,return=minimal",
            )
            self._try_mirror(
                "ai_analysis_history",
                {
                    "user_id": user_id,
                    "job_id": job_id,
                    "status": "completed",
                    "currency": str(
                        (metrics_json.get("currency") if isinstance(metrics_json, dict) else None)
                        or "TRY"
                    )
                    .strip()
                    .upper(),
                    "provider": str(
                        (agent_runs[0].get("provider") if agent_runs else None)
                        or self.settings.default_llm_provider
                    ),
                    "result_json": {
                        "summary_tr": summary_tr,
                        "metrics_json": metrics_json,
                        "key_findings_json": key_findings,
                        "risks_json": risks_json,
                        "ai_generated": True,
                    },
                    "critic_status": critic_status,
                    "completed_at": now,
                },
            )

        if recommendations is not None:
            self._request(
                "DELETE",
                "recommendations",
                params={"job_id": f"eq.{job_id}", "user_id": f"eq.{user_id}"},
                prefer="return=minimal",
            )
            rec_payloads: list[dict[str, Any]] = []
            for rec in recommendations:
                est = rec.get("estimated_monthly_saving_minor")
                est_int = int(est) if isinstance(est, int) and est >= 0 else None
                rec_payloads.append(
                    {
                        "id": str(rec.get("id") or uuid4()),
                        "job_id": job_id,
                        "user_id": user_id,
                        "title_tr": str(rec.get("title_tr", "Tasarruf Önerisi")),
                        "description_tr": str(rec.get("description_tr", "")),
                        "category_slug": rec.get("category_slug"),
                        "estimated_monthly_saving_minor": est_int,
                        "currency": str(rec.get("currency", "TRY")).strip().upper(),
                        "priority": str(rec.get("priority", "medium")),
                        "effort_level": str(rec.get("effort_level", "medium")),
                        "evidence_metric_ids": list(rec.get("evidence_metric_ids") or []),
                        "status": str(rec.get("status", "proposed")),
                        "ai_generated": bool(rec.get("ai_generated", True)),
                    }
                )
            if rec_payloads:
                self._request(
                    "POST",
                    "recommendations",
                    json_body=rec_payloads,
                    prefer="return=minimal",
                )

        if agent_runs:
            run_payloads: list[dict[str, Any]] = []
            for idx, run in enumerate(agent_runs, start=1):
                run_payloads.append(
                    {
                        "id": str(uuid4()),
                        "job_id": job_id,
                        "user_id": user_id,
                        "agent_name": str(run.get("agent_name", "unknown")),
                        "sequence_no": int(run.get("sequence_no", idx)),
                        "status": str(run.get("status", "completed")),
                        "provider": str(run.get("provider", "local_free")),
                        "model_id": str(run.get("model_id", "local_v1")),
                        "prompt_version": str(run.get("prompt_version", "v1")),
                        "input_tokens": int(run.get("input_tokens", 0)),
                        "output_tokens": int(run.get("output_tokens", 0)),
                        "latency_ms": int(run.get("latency_ms", 0)),
                        "estimated_cost_usd": _format_decimal_6(
                            run.get("estimated_cost_usd", "0.000000")
                        ),
                        "fallback_used": bool(run.get("fallback_used", False)),
                        "error_code": run.get("error_code"),
                        "started_at": str(run.get("started_at") or now),
                        "completed_at": run.get("completed_at") or now,
                    }
                )
            self._request(
                "POST",
                "agent_runs",
                json_body=run_payloads,
                prefer="return=minimal",
            )

    def get_analysis_job_detail(self, user_id: str, job_id: str) -> dict[str, Any] | None:
        job_resp = self._request(
            "GET",
            "analysis_jobs",
            params={"id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "select": "*"},
        )
        job_rows = self._parse_rows(job_resp)
        if not job_rows:
            return None
        job = self._format_analysis_job(job_rows[0])

        res_resp = self._request(
            "GET",
            "analysis_results",
            params={"job_id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "select": "*"},
        )
        res_rows = self._parse_rows(res_resp)
        if res_rows:
            res = dict(res_rows[0])
            res.pop("user_id", None)
            res["needs_user_review"] = bool(res.get("needs_user_review", False))
            res["has_previous_period"] = bool(res.get("has_previous_period", False))
            res["ai_generated"] = bool(res.get("ai_generated", True))
            job["result"] = res
        else:
            job["result"] = None

        rec_resp = self._request(
            "GET",
            "recommendations",
            params={
                "job_id": f"eq.{job_id}",
                "user_id": f"eq.{user_id}",
                "select": "*",
                "order": "created_at.asc",
            },
        )
        recs: list[dict[str, Any]] = []
        for rr in self._parse_rows(rec_resp):
            rd = dict(rr)
            rd.pop("user_id", None)
            rd["currency"] = str(rd.get("currency") or "TRY").strip().upper()
            rd["evidence_metric_ids"] = list(rd.get("evidence_metric_ids") or [])
            rd["ai_generated"] = bool(rd.get("ai_generated", True))
            recs.append(rd)
        job["recommendations"] = recs

        run_resp = self._request(
            "GET",
            "agent_runs",
            params={
                "job_id": f"eq.{job_id}",
                "user_id": f"eq.{user_id}",
                "select": "*",
                "order": "sequence_no.asc",
            },
        )
        runs: list[dict[str, Any]] = []
        for ar in self._parse_rows(run_resp):
            ad = dict(ar)
            ad.pop("user_id", None)
            ad["estimated_cost_usd"] = _format_decimal_6(ad.get("estimated_cost_usd"))
            ad["fallback_used"] = bool(ad.get("fallback_used", False))
            runs.append(ad)
        job["agent_runs"] = runs
        return job

    def update_recommendation_status(
        self,
        user_id: str,
        job_id: str,
        rec_id: str,
        status: str,
    ) -> dict[str, Any] | None:
        now = _now_iso()
        decided_at = now if status in ("accepted", "rejected", "completed") else None
        resp = self._request(
            "PATCH",
            "recommendations",
            params={
                "id": f"eq.{rec_id}",
                "job_id": f"eq.{job_id}",
                "user_id": f"eq.{user_id}",
                "select": "*",
            },
            json_body={
                "status": status,
                "user_decided_at": decided_at,
                "updated_at": now,
            },
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        if not rows:
            return None
        rd = dict(rows[0])
        rd.pop("user_id", None)
        rd["currency"] = str(rd.get("currency") or "TRY").strip().upper()
        rd["evidence_metric_ids"] = list(rd.get("evidence_metric_ids") or [])
        rd["ai_generated"] = bool(rd.get("ai_generated", True))
        return rd

    # ------------------------------------------------------------------
    # Imports
    # ------------------------------------------------------------------
    @staticmethod
    def _format_import(row: dict[str, Any], *, include_preview: bool = True) -> dict[str, Any]:
        d = dict(row)
        d["currency"] = str(d.get("currency") or "TRY").strip().upper()
        d.pop("user_id", None)
        preview = d.pop("preview_rows_json", [])
        errors = d.pop("errors_json", [])
        if include_preview:
            d["preview_rows"] = list(preview) if isinstance(preview, list) else []
            d["errors"] = list(errors) if isinstance(errors, list) else []
        return d

    def create_import(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "id": str(data.get("id") or uuid4()),
            "user_id": user_id,
            "filename_sanitized": str(data["filename_sanitized"]),
            "storage_path": str(data["storage_path"]),
            "file_size_bytes": int(data["file_size_bytes"]),
            "sha256_hash": str(data["sha256_hash"]),
            "encoding": str(data.get("encoding", "utf-8")),
            "delimiter": str(data.get("delimiter", ";")),
            "currency": str(data.get("currency", "TRY")).strip().upper(),
            "status": str(data.get("status", "previewed")),
            "total_rows": int(data.get("total_rows", 0)),
            "valid_rows": int(data.get("valid_rows", 0)),
            "error_rows": int(data.get("error_rows", 0)),
            "duplicate_rows": int(data.get("duplicate_rows", 0)),
            "preview_rows_json": list(data.get("preview_rows") or []),
            "errors_json": list(data.get("errors") or []),
        }
        resp = self._request(
            "POST",
            "imports",
            params={"select": "*"},
            json_body=payload,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        assert rows
        return self._format_import(rows[0], include_preview=True)

    def get_import(self, user_id: str, import_id: str) -> dict[str, Any] | None:
        resp = self._request(
            "GET",
            "imports",
            params={"id": f"eq.{import_id}", "user_id": f"eq.{user_id}", "select": "*"},
        )
        rows = self._parse_rows(resp)
        return self._format_import(rows[0], include_preview=True) if rows else None

    def list_imports(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        resp = self._request(
            "GET",
            "imports",
            params={
                "user_id": f"eq.{user_id}",
                "select": "*",
                "order": "created_at.desc",
                "limit": str(limit),
            },
        )
        return [self._format_import(r, include_preview=False) for r in self._parse_rows(resp)]

    def update_import(
        self, user_id: str, import_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        allowed = {"status", "committed_at", "valid_rows", "error_rows", "duplicate_rows"}
        filtered = {k: v for k, v in updates.items() if k in allowed}
        if not filtered:
            return self.get_import(user_id, import_id)
        filtered["updated_at"] = _now_iso()
        resp = self._request(
            "PATCH",
            "imports",
            params={"id": f"eq.{import_id}", "user_id": f"eq.{user_id}", "select": "*"},
            json_body=filtered,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        return self._format_import(rows[0], include_preview=True) if rows else None

    def mark_import_committed(self, user_id: str, import_id: str) -> None:
        self.update_import(
            user_id,
            import_id,
            {"status": "committed", "committed_at": _now_iso()},
        )

    # ------------------------------------------------------------------
    # Reports & Private Supabase Storage (`financial-reports`)
    # ------------------------------------------------------------------
    @staticmethod
    def _format_report(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["currency"] = str(d.get("currency") or "TRY").strip().upper()
        d["ai_generated"] = bool(d.get("ai_generated", True))
        d.pop("user_id", None)
        return d

    def _parse_storage_target(self, storage_path: str) -> tuple[str, str]:
        cleaned = storage_path.strip()
        if cleaned.startswith("supabase://"):
            remainder = cleaned[len("supabase://") :]
            if "/" not in remainder:
                raise ValidationAppError("Geçersiz depolama yolu.", code="INVALID_PATH")
            bucket, object_key = remainder.split("/", 1)
        else:
            bucket = self.reports_bucket
            object_key = cleaned.lstrip("/")

        if not object_key or ".." in object_key.split("/") or object_key.startswith("/"):
            raise ValidationAppError("Geçersiz depolama yolu.", code="INVALID_PATH")
        return bucket, object_key

    def upload_report_pdf(self, user_id: str, report_id: str, pdf_bytes: bytes) -> str:
        """Upload PDF report into private Supabase Storage bucket using user's JWT."""
        object_key = f"{user_id}/{report_id}.pdf"
        encoded_key = quote(object_key, safe="/")
        url = self._storage_url(f"object/{self.reports_bucket}/{encoded_key}")
        try:
            response = self._client.post(
                url,
                content=pdf_bytes,
                headers=self._user_headers(
                    {
                        "Content-Type": "application/pdf",
                        "x-upsert": "true",
                    }
                ),
            )
        except httpx.HTTPError as exc:
            raise AppError(
                code="STORAGE_UNAVAILABLE",
                status_code=503,
                message="Rapor depolama servisine ulaşılamıyor.",
            ) from exc

        if response.status_code == 401:
            raise AuthenticationError("Depolama oturumu geçersiz.")
        if response.status_code >= 400:
            raise AppError(
                code="STORAGE_UPLOAD_FAILED",
                status_code=502,
                message="PDF raporu depolama alanına yüklenemedi.",
            )
        return f"supabase://{self.reports_bucket}/{object_key}"

    def download_report_pdf(self, storage_path: str) -> bytes | None:
        """Download PDF report from private Supabase Storage bucket using user's JWT."""
        bucket, object_key = self._parse_storage_target(storage_path)
        encoded_key = quote(object_key, safe="/")
        url = self._storage_url(f"object/authenticated/{bucket}/{encoded_key}")
        try:
            response = self._client.get(
                url,
                headers=self._user_headers({"Accept": "application/pdf"}),
            )
        except httpx.HTTPError as exc:
            raise AppError(
                code="STORAGE_UNAVAILABLE",
                status_code=503,
                message="Rapor depolama servisine ulaşılamıyor.",
            ) from exc

        if response.status_code in (400, 404):
            return None
        if response.status_code == 401:
            raise AuthenticationError("Depolama oturumu geçersiz.")
        if response.status_code >= 400:
            return None
        return response.content

    def delete_report_pdf(self, storage_path: str) -> bool:
        """Delete PDF object from private Supabase Storage bucket (non-fatal)."""
        try:
            bucket, object_key = self._parse_storage_target(storage_path)
            encoded_key = quote(object_key, safe="/")
            url = self._storage_url(f"object/{bucket}/{encoded_key}")
            response = self._client.delete(url, headers=self._user_headers())
            return response.status_code < 400
        except Exception:
            return False

    def create_report(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        report_id = str(data.get("id") or uuid4())
        currency = str(data.get("currency", "TRY")).strip().upper()
        payload = {
            "id": report_id,
            "user_id": user_id,
            "job_id": data.get("job_id"),
            "title_tr": str(data["title_tr"])[:200],
            "period_start": data.get("period_start"),
            "period_end": data.get("period_end"),
            "currency": currency,
            "storage_path": str(data["storage_path"]),
            "file_size_bytes": int(data.get("file_size_bytes", 0)),
            "sha256_hash": str(data["sha256_hash"]),
            "status": str(data.get("status", "ready")),
            "ai_generated": bool(data.get("ai_generated", True)),
            "disclaimer_version": str(data.get("disclaimer_version", "1.0")),
        }
        resp = self._request(
            "POST",
            "reports",
            params={"select": "*"},
            json_body=payload,
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        assert rows
        record = self._format_report(rows[0])

        raw_sp = str(payload["storage_path"])
        rel_storage_path = (
            raw_sp.split(f"supabase://{self.reports_bucket}/", 1)[1]
            if raw_sp.startswith(f"supabase://{self.reports_bucket}/")
            else raw_sp.lstrip("/")
        )
        self._try_mirror(
            "financial_reports",
            {
                "user_id": user_id,
                "job_id": data.get("job_id"),
                "title": payload["title_tr"],
                "currency": currency,
                "period_start": data.get("period_start"),
                "period_end": data.get("period_end"),
                "storage_bucket": self.reports_bucket,
                "storage_path": rel_storage_path,
                "file_size_bytes": payload["file_size_bytes"],
                "sha256_hash": payload["sha256_hash"],
                "summary_json": {
                    "report_id": report_id,
                    "status": payload["status"],
                    "ai_generated": payload["ai_generated"],
                    "disclaimer_version": payload["disclaimer_version"],
                },
            },
        )
        return record

    def get_report(self, user_id: str, report_id: str) -> dict[str, Any] | None:
        resp = self._request(
            "GET",
            "reports",
            params={"id": f"eq.{report_id}", "user_id": f"eq.{user_id}", "select": "*"},
        )
        rows = self._parse_rows(resp)
        return self._format_report(rows[0]) if rows else None

    def list_reports(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        resp = self._request(
            "GET",
            "reports",
            params={
                "user_id": f"eq.{user_id}",
                "select": "*",
                "order": "created_at.desc",
                "limit": str(limit),
            },
        )
        return [self._format_report(r) for r in self._parse_rows(resp)]

    def delete_report(self, user_id: str, report_id: str) -> str | None:
        resp = self._request(
            "DELETE",
            "reports",
            params={
                "id": f"eq.{report_id}",
                "user_id": f"eq.{user_id}",
                "select": "storage_path",
            },
            prefer="return=representation",
        )
        rows = self._parse_rows(resp)
        if not rows:
            return None
        return str(rows[0]["storage_path"])

    # ------------------------------------------------------------------
    # Consents & Audit Events
    # ------------------------------------------------------------------
    @staticmethod
    def _format_consent(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d.pop("user_id", None)
        d.pop("ip_hash", None)
        d.pop("user_agent_hash", None)
        d["granted"] = bool(d.get("granted", False))
        return d

    def upsert_consent(
        self,
        user_id: str,
        *,
        consent_type: str,
        version: str,
        granted: bool,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
    ) -> dict[str, Any]:
        now = _now_iso()
        payload: dict[str, Any] = {
            "user_id": user_id,
            "consent_type": consent_type,
            "version": version,
            "granted": bool(granted),
            "granted_at": now if granted else None,
            "revoked_at": None if granted else now,
            "ip_hash": ip_hash,
            "user_agent_hash": user_agent_hash,
            "updated_at": now,
        }
        resp = self._request(
            "POST",
            "user_consents",
            params={"on_conflict": "user_id,consent_type,version", "select": "*"},
            json_body=payload,
            prefer="resolution=merge-duplicates,return=representation",
        )
        rows = self._parse_rows(resp)
        assert rows
        return self._format_consent(rows[0])

    def list_consents(self, user_id: str) -> list[dict[str, Any]]:
        resp = self._request(
            "GET",
            "user_consents",
            params={
                "user_id": f"eq.{user_id}",
                "select": "*",
                "order": "updated_at.desc",
            },
        )
        return [self._format_consent(r) for r in self._parse_rows(resp)]

    def log_audit_event(
        self,
        user_id: str,
        event_type: str,
        *,
        entity_type: str | None = None,
        entity_id: str | None = None,
        request_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        payload = {
            "id": str(uuid4()),
            "user_id": user_id,
            "event_type": event_type[:100],
            "entity_type": entity_type,
            "entity_id": entity_id,
            "request_id": request_id,
            "metadata_json": metadata or {},
        }
        try:
            self._request(
                "POST",
                "audit_events",
                json_body=payload,
                prefer="return=minimal",
            )
        except Exception as exc:
            logger.debug(
                "supabase_audit_log_failed",
                extra={"extra_fields": {"event_type": event_type, "error": type(exc).__name__}},
            )

    # ------------------------------------------------------------------
    # KVKK Data Export & Account Deletion
    # ------------------------------------------------------------------
    def export_user_data(self, user_id: str) -> dict[str, Any]:
        profile = self.get_profile(user_id)
        txs, _ = self.list_transactions(user_id, limit=5000, offset=0)
        budgets = self.list_budgets(user_id)
        goals = self.list_goals(user_id)
        imports = self.list_imports(user_id, limit=1000)
        reports = self.list_reports(user_id, limit=1000)
        consents = self.list_consents(user_id)
        jobs = [
            self.get_analysis_job_detail(user_id, str(j["id"]))
            for j in self.list_analysis_jobs(user_id, limit=1000)
        ]

        acct_resp = self._request(
            "GET",
            "financial_accounts",
            params={"user_id": f"eq.{user_id}", "select": "*"},
        )
        accounts = [
            {k: v for k, v in r.items() if k != "user_id"} for r in self._parse_rows(acct_resp)
        ]

        audit_resp = self._request(
            "GET",
            "audit_events",
            params={
                "user_id": f"eq.{user_id}",
                "select": "event_type,entity_type,entity_id,request_id,metadata_json,created_at",
                "order": "created_at.desc",
                "limit": "1000",
            },
        )
        audits = self._parse_rows(audit_resp)

        return {
            "profile": profile,
            "financial_accounts": accounts,
            "transactions": txs,
            "budgets": budgets,
            "savings_goals": goals,
            "analysis_jobs": [j for j in jobs if j is not None],
            "imports": imports,
            "reports": reports,
            "user_consents": consents,
            "audit_events": audits,
        }

    def delete_user_account(self, user_id: str) -> int:
        """Delete user-owned storage objects and rows under the user's own JWT."""
        removed_files = 0
        reports = self.list_reports(user_id, limit=1000)
        for rep in reports:
            sp = str(rep.get("storage_path") or "")
            if sp.startswith("supabase://") and self.delete_report_pdf(sp):
                removed_files += 1

        # Best-effort cleanup of optional integration mirror tables (migration 0002)
        for opt_table in (
            "income",
            "expenses",
            "financial_reports",
            "ai_analysis_history",
            "uploaded_documents",
            "user_settings",
        ):
            with suppress(Exception):
                self._client.delete(
                    self._rest_url(opt_table),
                    params={"user_id": f"eq.{user_id}"},
                    headers=self._user_headers({"Prefer": "return=minimal"}),
                )

        # Delete user-owned rows in FK-safe order using user JWT (RLS enforced)
        for table in (
            "transactions",
            "budgets",
            "savings_goals",
            "reports",
            "imports",
            "analysis_jobs",
            "financial_accounts",
            "user_consents",
        ):
            self._request(
                "DELETE",
                table,
                params={"user_id": f"eq.{user_id}"},
                prefer="return=minimal",
            )
        self._request(
            "DELETE",
            "profiles",
            params={"id": f"eq.{user_id}"},
            prefer="return=minimal",
        )
        return removed_files

    # ------------------------------------------------------------------
    # Synthetic Turkish Demo Data Seeder (zero real PII)
    # ------------------------------------------------------------------
    def seed_demo_data(self, user_id: str, *, currency: str = "TRY") -> dict[str, int]:
        today = date.today()
        month_start = today.replace(day=1)
        prev_month_end = month_start - timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)

        def safe_day(base: date, day_num: int) -> str:
            return base.replace(day=min(day_num, 28)).isoformat()

        demo_rows: list[tuple[str, str, int, str, str, str, bool]] = [
            (
                "income",
                "diger",
                5_200_000,
                safe_day(month_start, 1),
                "Aylık Maaş (Sentetik)",
                "Örnek İşveren A.Ş.",
                True,
            ),
            (
                "expense",
                "konut_kira",
                1_650_000,
                safe_day(month_start, 2),
                "Kira Ödemesi",
                "Ev Sahibi",
                True,
            ),
            (
                "expense",
                "faturalar",
                245_000,
                safe_day(month_start, 5),
                "Elektrik, Su ve Doğalgaz",
                "Enerji A.Ş.",
                True,
            ),
            (
                "expense",
                "market_gida",
                620_000,
                safe_day(month_start, 6),
                "Haftalık Market Alışverişi",
                "Örnek Market",
                False,
            ),
            (
                "expense",
                "market_gida",
                480_000,
                safe_day(month_start, 14),
                "Gıda ve Manav",
                "Semt Pazarı",
                False,
            ),
            (
                "expense",
                "restoran_yemek",
                295_000,
                safe_day(month_start, 9),
                "Dışarıda Akşam Yemeği & Kahve",
                "Örnek Kafe",
                False,
            ),
            (
                "expense",
                "ulasim",
                185_000,
                safe_day(month_start, 7),
                "Toplu Taşıma & Akaryakıt",
                "Ulaşım A.Ş.",
                True,
            ),
            (
                "expense",
                "abonelikler",
                79_000,
                safe_day(month_start, 10),
                "Dijital Yayın ve Bulut Abonelikleri",
                "Medya Platformu",
                True,
            ),
            (
                "expense",
                "giyim_bakim",
                210_000,
                safe_day(month_start, 12),
                "Kişisel Bakım & Giyim",
                "Mağaza",
                False,
            ),
            (
                "debt_payment",
                "borc_kredi",
                550_000,
                safe_day(month_start, 15),
                "Kredi Kartı Taksit Ödemesi",
                "Örnek Banka",
                True,
            ),
            (
                "saving",
                "tasarruf",
                450_000,
                safe_day(month_start, 16),
                "Acil Durum Fonu Transferi",
                "Birikim Hesabı",
                True,
            ),
            (
                "income",
                "diger",
                5_000_000,
                safe_day(prev_month_start, 1),
                "Önceki Ay Maaş (Sentetik)",
                "Örnek İşveren A.Ş.",
                True,
            ),
            (
                "expense",
                "konut_kira",
                1_650_000,
                safe_day(prev_month_start, 2),
                "Kira Ödemesi",
                "Ev Sahibi",
                True,
            ),
            (
                "expense",
                "faturalar",
                220_000,
                safe_day(prev_month_start, 5),
                "Faturalar",
                "Enerji A.Ş.",
                True,
            ),
            (
                "expense",
                "market_gida",
                980_000,
                safe_day(prev_month_start, 8),
                "Aylık Market",
                "Örnek Market",
                False,
            ),
            (
                "expense",
                "restoran_yemek",
                340_000,
                safe_day(prev_month_start, 11),
                "Restoran & Kafe",
                "Örnek Kafe",
                False,
            ),
            (
                "debt_payment",
                "borc_kredi",
                600_000,
                safe_day(prev_month_start, 15),
                "Kredi Kartı Taksiti",
                "Örnek Banka",
                True,
            ),
            (
                "saving",
                "tasarruf",
                350_000,
                safe_day(prev_month_start, 18),
                "Birikim Transferi",
                "Birikim Hesabı",
                True,
            ),
        ]

        norm_curr = currency.strip().upper()
        tx_created = 0
        for idx, (tx_type, slug, amount_minor, occ_date, desc, merchant, recurring) in enumerate(
            demo_rows
        ):
            self.create_transaction(
                user_id,
                {
                    "type": tx_type,
                    "category_slug": slug,
                    "amount_minor": amount_minor,
                    "currency": norm_curr,
                    "occurred_on": occ_date,
                    "description": desc,
                    "merchant": merchant,
                    "source": "demo_seed",
                    "is_recurring": recurring,
                    "idempotency_key": f"demo_seed_{norm_curr}_{month_start.isoformat()}_{idx}",
                },
            )
            tx_created += 1

        demo_budgets = [
            ("market_gida", 1_000_000),
            ("restoran_yemek", 250_000),
            ("ulasim", 250_000),
            ("abonelikler", 100_000),
        ]
        for slug, limit_minor in demo_budgets:
            self.upsert_budget(
                user_id,
                {
                    "category_slug": slug,
                    "period_month": month_start.isoformat(),
                    "limit_minor": limit_minor,
                    "currency": norm_curr,
                    "alert_threshold_pct": 80,
                },
            )

        existing_goals = self.list_goals(user_id, currency=norm_curr)
        goals_created = 0
        if not any(g["name"] == "Acil Durum Fonu (6 Aylık)" for g in existing_goals):
            self.create_goal(
                user_id,
                {
                    "name": "Acil Durum Fonu (6 Aylık)",
                    "target_minor": 12_000_000,
                    "current_minor": 3_450_000,
                    "monthly_contribution_minor": 450_000,
                    "currency": norm_curr,
                    "target_date": (today + timedelta(days=540)).isoformat(),
                    "status": "active",
                },
            )
            goals_created = 1

        self.log_audit_event(user_id, "demo.seeded", metadata={"transactions": tx_created})
        return {
            "transactions_created": tx_created,
            "budgets_created": len(demo_budgets),
            "goals_created": goals_created,
        }
