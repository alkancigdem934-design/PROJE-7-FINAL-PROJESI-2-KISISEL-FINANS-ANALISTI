"""Thread-safe zero-setup SQLite repository implementing all 14 tables + local auth.

Mirrors the Supabase PostgreSQL schema and strict user_id isolation rules so
local mode behaves identically to production RLS (cross-tenant lookups return None -> 404).
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.config import Settings, get_settings
from app.core.errors import ConflictError

SYSTEM_CATEGORIES: tuple[dict[str, Any], ...] = (
    {
        "id": "00000000-0000-4000-8000-000000000001",
        "slug": "konut_kira",
        "name_tr": "Konut & Kira",
        "kind": "expense",
        "is_essential": True,
        "icon": "home",
        "color_token": "navy",
        "sort_order": 10,
    },
    {
        "id": "00000000-0000-4000-8000-000000000002",
        "slug": "faturalar",
        "name_tr": "Faturalar",
        "kind": "expense",
        "is_essential": True,
        "icon": "zap",
        "color_token": "amber",
        "sort_order": 20,
    },
    {
        "id": "00000000-0000-4000-8000-000000000003",
        "slug": "market_gida",
        "name_tr": "Market & Gıda",
        "kind": "expense",
        "is_essential": True,
        "icon": "shopping-cart",
        "color_token": "emerald",
        "sort_order": 30,
    },
    {
        "id": "00000000-0000-4000-8000-000000000004",
        "slug": "restoran_yemek",
        "name_tr": "Restoran & Yemek",
        "kind": "expense",
        "is_essential": False,
        "icon": "utensils",
        "color_token": "orange",
        "sort_order": 40,
    },
    {
        "id": "00000000-0000-4000-8000-000000000005",
        "slug": "ulasim",
        "name_tr": "Ulaşım",
        "kind": "expense",
        "is_essential": True,
        "icon": "car",
        "color_token": "sky",
        "sort_order": 50,
    },
    {
        "id": "00000000-0000-4000-8000-000000000006",
        "slug": "saglik",
        "name_tr": "Sağlık",
        "kind": "expense",
        "is_essential": True,
        "icon": "heart-pulse",
        "color_token": "rose",
        "sort_order": 60,
    },
    {
        "id": "00000000-0000-4000-8000-000000000007",
        "slug": "egitim",
        "name_tr": "Eğitim",
        "kind": "expense",
        "is_essential": True,
        "icon": "graduation-cap",
        "color_token": "indigo",
        "sort_order": 70,
    },
    {
        "id": "00000000-0000-4000-8000-000000000008",
        "slug": "cocuk_aile",
        "name_tr": "Çocuk & Aile",
        "kind": "expense",
        "is_essential": True,
        "icon": "users",
        "color_token": "teal",
        "sort_order": 80,
    },
    {
        "id": "00000000-0000-4000-8000-000000000009",
        "slug": "giyim_bakim",
        "name_tr": "Giyim & Kişisel Bakım",
        "kind": "expense",
        "is_essential": False,
        "icon": "shirt",
        "color_token": "pink",
        "sort_order": 90,
    },
    {
        "id": "00000000-0000-4000-8000-000000000010",
        "slug": "eglence",
        "name_tr": "Eğlence & Hobi",
        "kind": "expense",
        "is_essential": False,
        "icon": "music",
        "color_token": "violet",
        "sort_order": 100,
    },
    {
        "id": "00000000-0000-4000-8000-000000000011",
        "slug": "abonelikler",
        "name_tr": "Abonelikler",
        "kind": "expense",
        "is_essential": False,
        "icon": "repeat",
        "color_token": "cyan",
        "sort_order": 110,
    },
    {
        "id": "00000000-0000-4000-8000-000000000012",
        "slug": "borc_kredi",
        "name_tr": "Borç & Kredi Ödemeleri",
        "kind": "debt_payment",
        "is_essential": True,
        "icon": "credit-card",
        "color_token": "red",
        "sort_order": 120,
    },
    {
        "id": "00000000-0000-4000-8000-000000000013",
        "slug": "tasarruf",
        "name_tr": "Tasarruf & Birikim",
        "kind": "saving",
        "is_essential": False,
        "icon": "piggy-bank",
        "color_token": "green",
        "sort_order": 130,
    },
    {
        "id": "00000000-0000-4000-8000-000000000014",
        "slug": "vergi_resmi",
        "name_tr": "Vergi & Resmi Ödemeler",
        "kind": "expense",
        "is_essential": True,
        "icon": "landmark",
        "color_token": "zinc",
        "sort_order": 140,
    },
    {
        "id": "00000000-0000-4000-8000-000000000015",
        "slug": "diger",
        "name_tr": "Diğer",
        "kind": "both",
        "is_essential": False,
        "icon": "tag",
        "color_token": "slate",
        "sort_order": 150,
    },
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS local_users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL DEFAULT 'Kullanıcı',
    preferred_currency TEXT NOT NULL DEFAULT 'TRY',
    locale TEXT NOT NULL DEFAULT 'tr-TR',
    monthly_income_target_minor INTEGER CHECK (
        monthly_income_target_minor IS NULL OR monthly_income_target_minor >= 0
    ),
    onboarding_completed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS financial_accounts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    account_type TEXT NOT NULL DEFAULT 'checking',
    currency TEXT NOT NULL DEFAULT 'TRY',
    opening_balance_minor INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (id, user_id),
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    slug TEXT NOT NULL,
    name_tr TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'expense',
    is_essential INTEGER NOT NULL DEFAULT 0,
    is_system INTEGER NOT NULL DEFAULT 0,
    icon TEXT NOT NULL DEFAULT 'tag',
    color_token TEXT NOT NULL DEFAULT 'slate',
    sort_order INTEGER NOT NULL DEFAULT 100,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_system_slug
    ON categories(slug) WHERE user_id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_user_slug
    ON categories(user_id, slug) WHERE user_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS analysis_jobs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    input_mode TEXT NOT NULL DEFAULT 'combined',
    currency TEXT NOT NULL DEFAULT 'TRY',
    period_start TEXT,
    period_end TEXT,
    redacted_input_hash TEXT,
    clarification_round INTEGER NOT NULL DEFAULT 0,
    clarification_questions TEXT NOT NULL DEFAULT '[]',
    pending_extractions TEXT NOT NULL DEFAULT '[]',
    error_code TEXT,
    error_message TEXT,
    provider_used TEXT,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd TEXT NOT NULL DEFAULT '0.000000',
    idempotency_key TEXT,
    started_at TEXT,
    completed_at TEXT,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (id, user_id),
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_analysis_jobs_idemp
    ON analysis_jobs(user_id, idempotency_key) WHERE idempotency_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS imports (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    filename_sanitized TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL CHECK (file_size_bytes > 0 AND file_size_bytes <= 4194304),
    sha256_hash TEXT NOT NULL,
    encoding TEXT NOT NULL DEFAULT 'utf-8',
    delimiter TEXT NOT NULL DEFAULT ';',
    currency TEXT NOT NULL DEFAULT 'TRY',
    status TEXT NOT NULL DEFAULT 'previewed',
    total_rows INTEGER NOT NULL DEFAULT 0,
    valid_rows INTEGER NOT NULL DEFAULT 0,
    error_rows INTEGER NOT NULL DEFAULT 0,
    duplicate_rows INTEGER NOT NULL DEFAULT 0,
    preview_rows_json TEXT NOT NULL DEFAULT '[]',
    errors_json TEXT NOT NULL DEFAULT '[]',
    committed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (id, user_id),
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    account_id TEXT,
    category_id TEXT,
    import_id TEXT,
    analysis_job_id TEXT,
    type TEXT NOT NULL CHECK (type IN ('income', 'expense', 'debt_payment', 'saving')),
    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
    currency TEXT NOT NULL DEFAULT 'TRY',
    occurred_on TEXT NOT NULL,
    description TEXT NOT NULL,
    merchant TEXT,
    source TEXT NOT NULL DEFAULT 'manual',
    is_recurring INTEGER NOT NULL DEFAULT 0,
    idempotency_key TEXT,
    metadata TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL,
    FOREIGN KEY (account_id, user_id) REFERENCES financial_accounts(id, user_id) ON DELETE SET NULL,
    FOREIGN KEY (import_id, user_id) REFERENCES imports(id, user_id) ON DELETE SET NULL,
    FOREIGN KEY (analysis_job_id, user_id) REFERENCES analysis_jobs(id, user_id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_transactions_idemp
    ON transactions(user_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_transactions_user_date ON transactions(user_id, occurred_on DESC);

CREATE TABLE IF NOT EXISTS budgets (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    category_id TEXT NOT NULL,
    period_month TEXT NOT NULL,
    limit_minor INTEGER NOT NULL CHECK (limit_minor > 0),
    currency TEXT NOT NULL DEFAULT 'TRY',
    alert_threshold_pct INTEGER NOT NULL DEFAULT 80,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (user_id, category_id, period_month, currency),
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS savings_goals (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    target_minor INTEGER NOT NULL CHECK (target_minor > 0),
    current_minor INTEGER NOT NULL DEFAULT 0 CHECK (current_minor >= 0),
    monthly_contribution_minor INTEGER CHECK (
        monthly_contribution_minor IS NULL OR monthly_contribution_minor >= 0
    ),
    currency TEXT NOT NULL DEFAULT 'TRY',
    target_date TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS analysis_results (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    summary_tr TEXT NOT NULL,
    key_findings_json TEXT NOT NULL DEFAULT '[]',
    risks_json TEXT NOT NULL DEFAULT '[]',
    report_narrative_tr TEXT,
    critic_status TEXT NOT NULL DEFAULT 'approved',
    critic_notes_json TEXT NOT NULL DEFAULT '[]',
    needs_user_review INTEGER NOT NULL DEFAULT 0,
    has_previous_period INTEGER NOT NULL DEFAULT 0,
    ai_generated INTEGER NOT NULL DEFAULT 1,
    schema_version TEXT NOT NULL DEFAULT '1.0',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (job_id, user_id),
    FOREIGN KEY (job_id, user_id) REFERENCES analysis_jobs(id, user_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    sequence_no INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'completed',
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL DEFAULT 'v1',
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd TEXT NOT NULL DEFAULT '0.000000',
    fallback_used INTEGER NOT NULL DEFAULT 0,
    error_code TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id, user_id) REFERENCES analysis_jobs(id, user_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recommendations (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    title_tr TEXT NOT NULL,
    description_tr TEXT NOT NULL,
    category_slug TEXT,
    estimated_monthly_saving_minor INTEGER CHECK (
        estimated_monthly_saving_minor IS NULL OR estimated_monthly_saving_minor >= 0
    ),
    currency TEXT NOT NULL DEFAULT 'TRY',
    priority TEXT NOT NULL DEFAULT 'medium',
    effort_level TEXT NOT NULL DEFAULT 'medium',
    evidence_metric_ids TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'proposed',
    ai_generated INTEGER NOT NULL DEFAULT 1,
    user_decided_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (job_id, user_id) REFERENCES analysis_jobs(id, user_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    job_id TEXT,
    title_tr TEXT NOT NULL,
    period_start TEXT,
    period_end TEXT,
    currency TEXT NOT NULL DEFAULT 'TRY',
    storage_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    sha256_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ready',
    ai_generated INTEGER NOT NULL DEFAULT 1,
    disclaimer_version TEXT NOT NULL DEFAULT '1.0',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE,
    FOREIGN KEY (job_id, user_id) REFERENCES analysis_jobs(id, user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS user_consents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    consent_type TEXT NOT NULL,
    version TEXT NOT NULL,
    granted INTEGER NOT NULL,
    granted_at TEXT,
    revoked_at TEXT,
    ip_hash TEXT,
    user_agent_hash TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (user_id, consent_type, version),
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    request_id TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES local_users(id) ON DELETE CASCADE
);
"""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except ValueError:
        return fallback


class SQLiteStore:
    """Thread-safe local SQLite store with strict user ownership checks on all queries."""

    def __init__(self, db_path: Path, data_dir: Path | None = None) -> None:
        self.db_path = db_path
        self.data_dir = data_dir or db_path.parent
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "reports").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "imports").mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=10.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def initialize(self) -> None:
        """Create all 14 core tables + local_users and seed 15 Turkish categories."""
        now = _now_iso()
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            for cat in SYSTEM_CATEGORIES:
                conn.execute(
                    """
                    INSERT INTO categories (
                        id, user_id, slug, name_tr, kind, is_essential, is_system,
                        icon, color_token, sort_order, created_at, updated_at
                    ) VALUES (?, NULL, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        slug = excluded.slug,
                        name_tr = excluded.name_tr,
                        kind = excluded.kind,
                        is_essential = excluded.is_essential,
                        is_system = 1,
                        icon = excluded.icon,
                        color_token = excluded.color_token,
                        sort_order = excluded.sort_order,
                        updated_at = excluded.updated_at
                    """,
                    (
                        cat["id"],
                        cat["slug"],
                        cat["name_tr"],
                        cat["kind"],
                        1 if cat["is_essential"] else 0,
                        cat["icon"],
                        cat["color_token"],
                        cat["sort_order"],
                        now,
                        now,
                    ),
                )

    def ping(self) -> bool:
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    # ------------------------------------------------------------------
    # Users & Profiles
    # ------------------------------------------------------------------
    def create_user(
        self,
        *,
        email: str,
        password_hash: str,
        display_name: str,
        preferred_currency: str = "TRY",
        kvkk_accepted: bool = False,
    ) -> dict[str, Any]:
        user_id = str(uuid4())
        now = _now_iso()
        normalized_email = email.strip().lower()
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO local_users (id, email, password_hash, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (user_id, normalized_email, password_hash, now),
                )
                conn.execute(
                    """
                    INSERT INTO profiles (
                        id, display_name, preferred_currency, locale,
                        monthly_income_target_minor, onboarding_completed, created_at, updated_at
                    ) VALUES (?, ?, ?, 'tr-TR', NULL, 0, ?, ?)
                    """,
                    (user_id, display_name.strip()[:120], preferred_currency.upper(), now, now),
                )
                if kvkk_accepted:
                    conn.execute(
                        """
                        INSERT INTO user_consents (
                            id, user_id, consent_type, version, granted,
                            granted_at, revoked_at, created_at, updated_at
                        ) VALUES (?, ?, 'kvkk_notice', '1.0', 1, ?, NULL, ?, ?)
                        """,
                        (str(uuid4()), user_id, now, now, now),
                    )
                self._insert_audit(conn, user_id, "auth.register", "profile", user_id, None, {})
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                "Bu e-posta adresi zaten kayıtlı.",
                code="EMAIL_ALREADY_EXISTS",
            ) from exc

        profile = self.get_profile(user_id)
        assert profile is not None
        return profile

    def get_user_credentials_by_email(self, email: str) -> dict[str, Any] | None:
        normalized_email = email.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, email, password_hash FROM local_users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT p.id, u.email, p.display_name, p.preferred_currency, p.locale,
                       p.monthly_income_target_minor, p.onboarding_completed,
                       p.created_at, p.updated_at
                FROM profiles p
                JOIN local_users u ON u.id = p.id
                WHERE p.id = ?
                """,
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["onboarding_completed"] = bool(data["onboarding_completed"])
        return data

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
            filtered["onboarding_completed"] = 1 if filtered["onboarding_completed"] else 0
        filtered["updated_at"] = _now_iso()
        assignments = ", ".join(f"{col} = ?" for col in filtered)
        values = [*filtered.values(), user_id]
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE profiles SET {assignments} WHERE id = ?",  # noqa: S608
                values,
            )
            if cur.rowcount == 0:
                return None
        return self.get_profile(user_id)

    # ------------------------------------------------------------------
    # Categories
    # ------------------------------------------------------------------
    def list_categories(self, user_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if user_id:
                rows = conn.execute(
                    """
                    SELECT id, slug, name_tr, kind, is_essential, is_system,
                           icon, color_token, sort_order
                    FROM categories
                    WHERE (is_system = 1 AND user_id IS NULL) OR user_id = ?
                    ORDER BY sort_order ASC, name_tr ASC
                    """,
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, slug, name_tr, kind, is_essential, is_system,
                           icon, color_token, sort_order
                    FROM categories
                    WHERE is_system = 1 AND user_id IS NULL
                    ORDER BY sort_order ASC, name_tr ASC
                    """
                ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            d = dict(row)
            d["is_essential"] = bool(d["is_essential"])
            d["is_system"] = bool(d["is_system"])
            result.append(d)
        return result

    def resolve_category(
        self,
        user_id: str,
        *,
        category_id: str | None = None,
        category_slug: str | None = None,
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            if category_id:
                row = conn.execute(
                    """
                    SELECT * FROM categories
                    WHERE id = ? AND ((is_system = 1 AND user_id IS NULL) OR user_id = ?)
                    """,
                    (category_id, user_id),
                ).fetchone()
                if row is not None:
                    return dict(row)
            if category_slug:
                row = conn.execute(
                    """
                    SELECT * FROM categories
                    WHERE slug = ? AND ((is_system = 1 AND user_id IS NULL) OR user_id = ?)
                    ORDER BY is_system ASC
                    LIMIT 1
                    """,
                    (category_slug.strip().lower(), user_id),
                ).fetchone()
                if row is not None:
                    return dict(row)
            # Fallback to 'diger' system category
            row = conn.execute(
                "SELECT * FROM categories WHERE slug = 'diger' AND user_id IS NULL LIMIT 1"
            ).fetchone()
            return dict(row) if row is not None else None

    # ------------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_transaction(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["is_recurring"] = bool(d.get("is_recurring", 0))
        d["is_essential"] = bool(d.get("is_essential", 0))
        d["category_slug"] = d.get("category_slug") or "diger"
        d["category_name_tr"] = d.get("category_name_tr") or "Diğer"
        d["metadata"] = _json_loads(d.get("metadata"), {})
        d.pop("user_id", None)
        d.pop("idempotency_key", None)
        return d

    def create_transaction(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        idemp = data.get("idempotency_key")
        with self._connect() as conn:
            if idemp:
                existing = conn.execute(
                    """
                    SELECT t.*, c.slug AS category_slug, c.name_tr AS category_name_tr,
                           c.is_essential AS is_essential
                    FROM transactions t
                    LEFT JOIN categories c ON c.id = t.category_id
                    WHERE t.user_id = ? AND t.idempotency_key = ?
                    """,
                    (user_id, idemp),
                ).fetchone()
                if existing is not None:
                    return self._row_to_transaction(existing)

        cat = self.resolve_category(
            user_id,
            category_id=data.get("category_id"),
            category_slug=data.get("category_slug"),
        )
        tx_id = str(uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO transactions (
                    id, user_id, account_id, category_id, import_id, analysis_job_id,
                    type, amount_minor, currency, occurred_on, description, merchant,
                    source, is_recurring, idempotency_key, metadata, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tx_id,
                    user_id,
                    data.get("account_id"),
                    cat["id"] if cat else None,
                    data.get("import_id"),
                    data.get("analysis_job_id"),
                    data["type"],
                    int(data["amount_minor"]),
                    str(data.get("currency", "TRY")).upper(),
                    str(data["occurred_on"]),
                    str(data["description"]).strip()[:300],
                    data.get("merchant"),
                    str(data.get("source", "manual")),
                    1 if data.get("is_recurring") else 0,
                    idemp,
                    _json_dumps(data.get("metadata") or {}),
                    now,
                    now,
                ),
            )
            row = conn.execute(
                """
                SELECT t.*, c.slug AS category_slug, c.name_tr AS category_name_tr,
                       c.is_essential AS is_essential
                FROM transactions t
                LEFT JOIN categories c ON c.id = t.category_id
                WHERE t.id = ? AND t.user_id = ?
                """,
                (tx_id, user_id),
            ).fetchone()
        assert row is not None
        return self._row_to_transaction(row)

    def get_transaction(self, user_id: str, tx_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT t.*, c.slug AS category_slug, c.name_tr AS category_name_tr,
                       c.is_essential AS is_essential
                FROM transactions t
                LEFT JOIN categories c ON c.id = t.category_id
                WHERE t.id = ? AND t.user_id = ?
                """,
                (tx_id, user_id),
            ).fetchone()
        return self._row_to_transaction(row) if row is not None else None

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
        clauses = ["t.user_id = ?"]
        params: list[Any] = [user_id]
        if start_date:
            clauses.append("t.occurred_on >= ?")
            params.append(start_date)
        if end_date:
            clauses.append("t.occurred_on <= ?")
            params.append(end_date)
        if tx_type:
            clauses.append("t.type = ?")
            params.append(tx_type)
        if category_slug:
            clauses.append("c.slug = ?")
            params.append(category_slug.strip().lower())
        if currency:
            clauses.append("t.currency = ?")
            params.append(currency.strip().upper())
        if search:
            clauses.append("(t.description LIKE ? OR COALESCE(t.merchant, '') LIKE ?)")
            like = f"%{search.strip()}%"
            params.extend([like, like])

        where = " AND ".join(clauses)
        with self._connect() as conn:
            count_row = conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM transactions t
                LEFT JOIN categories c ON c.id = t.category_id
                WHERE {where}
                """,  # noqa: S608
                params,
            ).fetchone()
            total = int(count_row["cnt"]) if count_row else 0
            rows = conn.execute(
                f"""
                SELECT t.*, c.slug AS category_slug, c.name_tr AS category_name_tr,
                       c.is_essential AS is_essential
                FROM transactions t
                LEFT JOIN categories c ON c.id = t.category_id
                WHERE {where}
                ORDER BY t.occurred_on DESC, t.created_at DESC
                LIMIT ? OFFSET ?
                """,  # noqa: S608
                [*params, limit, offset],
            ).fetchall()
        return [self._row_to_transaction(r) for r in rows], total

    def update_transaction(
        self,
        user_id: str,
        tx_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        existing = self.get_transaction(user_id, tx_id)
        if existing is None:
            return None
        db_updates: dict[str, Any] = {}
        for key in ("type", "amount_minor", "currency", "occurred_on", "description", "merchant"):
            if key in updates and updates[key] is not None:
                db_updates[key] = updates[key]
        if "is_recurring" in updates and updates["is_recurring"] is not None:
            db_updates["is_recurring"] = 1 if updates["is_recurring"] else 0
        if updates.get("category_id") or updates.get("category_slug"):
            cat = self.resolve_category(
                user_id,
                category_id=updates.get("category_id"),
                category_slug=updates.get("category_slug"),
            )
            if cat is not None:
                db_updates["category_id"] = cat["id"]
        if not db_updates:
            return existing
        db_updates["updated_at"] = _now_iso()
        assignments = ", ".join(f"{col} = ?" for col in db_updates)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE transactions SET {assignments} WHERE id = ? AND user_id = ?",  # noqa: S608
                [*db_updates.values(), tx_id, user_id],
            )
            if cur.rowcount == 0:
                return None
        return self.get_transaction(user_id, tx_id)

    def delete_transaction(self, user_id: str, tx_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM transactions WHERE id = ? AND user_id = ?",
                (tx_id, user_id),
            )
            return cur.rowcount > 0

    def find_duplicate_signatures(self, user_id: str) -> set[tuple[str, int, str, str]]:
        """Return (occurred_on, amount_minor, type, lower_description) for duplicate detection."""
        with self._connect() as conn:
            rows = conn.execute(
                (
                    "SELECT occurred_on, amount_minor, type, description "
                    "FROM transactions WHERE user_id = ?"
                ),
                (user_id,),
            ).fetchall()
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
    def upsert_budget(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        cat = self.resolve_category(
            user_id,
            category_id=data.get("category_id"),
            category_slug=data.get("category_slug"),
        )
        assert cat is not None
        period_month = str(data["period_month"])[:7] + "-01"
        currency = str(data.get("currency", "TRY")).upper()
        now = _now_iso()
        budget_id = str(uuid4())
        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id FROM budgets
                WHERE user_id = ? AND category_id = ? AND period_month = ? AND currency = ?
                """,
                (user_id, cat["id"], period_month, currency),
            ).fetchone()
            if existing is not None:
                budget_id = str(existing["id"])
                conn.execute(
                    """
                    UPDATE budgets
                    SET limit_minor = ?, alert_threshold_pct = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        int(data["limit_minor"]),
                        int(data.get("alert_threshold_pct", 80)),
                        now,
                        budget_id,
                        user_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO budgets (
                        id, user_id, category_id, period_month, limit_minor,
                        currency, alert_threshold_pct, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        budget_id,
                        user_id,
                        cat["id"],
                        period_month,
                        int(data["limit_minor"]),
                        currency,
                        int(data.get("alert_threshold_pct", 80)),
                        now,
                        now,
                    ),
                )
            row = conn.execute(
                """
                SELECT b.*, c.slug AS category_slug, c.name_tr AS category_name_tr
                FROM budgets b
                JOIN categories c ON c.id = b.category_id
                WHERE b.id = ? AND b.user_id = ?
                """,
                (budget_id, user_id),
            ).fetchone()
        assert row is not None
        d = dict(row)
        d.pop("user_id", None)
        return d

    def list_budgets(
        self,
        user_id: str,
        *,
        period_month: str | None = None,
        currency: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["b.user_id = ?"]
        params: list[Any] = [user_id]
        if period_month:
            clauses.append("b.period_month = ?")
            params.append(period_month[:7] + "-01")
        if currency:
            clauses.append("b.currency = ?")
            params.append(currency.upper())
        where = " AND ".join(clauses)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT b.*, c.slug AS category_slug, c.name_tr AS category_name_tr
                FROM budgets b
                JOIN categories c ON c.id = b.category_id
                WHERE {where}
                ORDER BY b.period_month DESC, c.sort_order ASC
                """,  # noqa: S608
                params,
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d.pop("user_id", None)
            result.append(d)
        return result

    def delete_budget(self, user_id: str, budget_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM budgets WHERE id = ? AND user_id = ?",
                (budget_id, user_id),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Savings Goals
    # ------------------------------------------------------------------
    def create_goal(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        goal_id = str(uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO savings_goals (
                    id, user_id, name, target_minor, current_minor,
                    monthly_contribution_minor, currency, target_date, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    goal_id,
                    user_id,
                    str(data["name"]).strip()[:160],
                    int(data["target_minor"]),
                    int(data.get("current_minor", 0)),
                    data.get("monthly_contribution_minor"),
                    str(data.get("currency", "TRY")).upper(),
                    str(data["target_date"]) if data.get("target_date") else None,
                    str(data.get("status", "active")),
                    now,
                    now,
                ),
            )
        goal = self.get_goal(user_id, goal_id)
        assert goal is not None
        return goal

    def get_goal(self, user_id: str, goal_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM savings_goals WHERE id = ? AND user_id = ?",
                (goal_id, user_id),
            ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d.pop("user_id", None)
        return d

    def list_goals(self, user_id: str, *, currency: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if currency:
                rows = conn.execute(
                    (
                        "SELECT * FROM savings_goals "
                        "WHERE user_id = ? AND currency = ? ORDER BY created_at DESC"
                    ),
                    (user_id, currency.upper()),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM savings_goals WHERE user_id = ? ORDER BY created_at DESC",
                    (user_id,),
                ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d.pop("user_id", None)
            result.append(d)
        return result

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
        assignments = ", ".join(f"{col} = ?" for col in filtered)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE savings_goals SET {assignments} WHERE id = ? AND user_id = ?",  # noqa: S608
                [*filtered.values(), goal_id, user_id],
            )
            if cur.rowcount == 0:
                return None
        return self.get_goal(user_id, goal_id)

    def delete_goal(self, user_id: str, goal_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM savings_goals WHERE id = ? AND user_id = ?",
                (goal_id, user_id),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Analysis Jobs, Results, Recommendations & Agent Runs
    # ------------------------------------------------------------------
    def create_analysis_job(
        self, user_id: str, data: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        """Create analysis job; returns (job_dict, created_new_bool)."""
        idemp = data.get("idempotency_key")
        with self._connect() as conn:
            if idemp:
                existing = conn.execute(
                    "SELECT * FROM analysis_jobs WHERE user_id = ? AND idempotency_key = ?",
                    (user_id, idemp),
                ).fetchone()
                if existing is not None:
                    return self._format_analysis_job(existing), False
            job_id = str(uuid4())
            now = _now_iso()
            expires = (datetime.now(UTC) + timedelta(hours=24)).isoformat()
            conn.execute(
                """
                INSERT INTO analysis_jobs (
                    id, user_id, status, input_mode, currency, period_start, period_end,
                    redacted_input_hash, clarification_round, clarification_questions,
                    pending_extractions, idempotency_key, started_at, expires_at,
                    created_at, updated_at
                ) VALUES (?, ?, 'queued', ?, ?, ?, ?, ?, 0, '[]', '[]', ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    user_id,
                    str(data.get("input_mode", "combined")),
                    str(data.get("currency", "TRY")).upper(),
                    data.get("period_start"),
                    data.get("period_end"),
                    data.get("redacted_input_hash"),
                    idemp,
                    now,
                    expires,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM analysis_jobs WHERE id = ? AND user_id = ?",
                (job_id, user_id),
            ).fetchone()
        assert row is not None
        return self._format_analysis_job(row), True

    @staticmethod
    def _format_analysis_job(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["clarification_questions"] = _json_loads(d.get("clarification_questions"), [])
        d["pending_extractions"] = _json_loads(d.get("pending_extractions"), [])
        d.pop("user_id", None)
        d.pop("idempotency_key", None)
        return d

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
        )
        for col in scalar_cols:
            if col in updates:
                db_updates[col] = updates[col]
        if "estimated_cost_usd" in updates and updates["estimated_cost_usd"] is not None:
            db_updates["estimated_cost_usd"] = str(
                Decimal(str(updates["estimated_cost_usd"])).quantize(Decimal("0.000001"))
            )
        if "clarification_questions" in updates:
            db_updates["clarification_questions"] = _json_dumps(updates["clarification_questions"])
        if "pending_extractions" in updates:
            db_updates["pending_extractions"] = _json_dumps(updates["pending_extractions"])
        db_updates["updated_at"] = _now_iso()
        assignments = ", ".join(f"{col} = ?" for col in db_updates)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE analysis_jobs SET {assignments} WHERE id = ? AND user_id = ?",  # noqa: S608
                [*db_updates.values(), job_id, user_id],
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM analysis_jobs WHERE id = ? AND user_id = ?",
                (job_id, user_id),
            ).fetchone()
        return self._format_analysis_job(row) if row is not None else None

    def save_analysis_output(
        self,
        user_id: str,
        job_id: str,
        *,
        result: dict[str, Any] | None = None,
        recommendations: list[dict[str, Any]] | None = None,
        agent_runs: list[dict[str, Any]] | None = None,
    ) -> None:
        now = _now_iso()
        with self._connect() as conn:
            owner = conn.execute(
                "SELECT id FROM analysis_jobs WHERE id = ? AND user_id = ?",
                (job_id, user_id),
            ).fetchone()
            if owner is None:
                return
            if result is not None:
                res_id = str(uuid4())
                conn.execute(
                    """
                    INSERT INTO analysis_results (
                        id, job_id, user_id, metrics_json, summary_tr, key_findings_json,
                        risks_json, report_narrative_tr, critic_status, critic_notes_json,
                        needs_user_review, has_previous_period, ai_generated, schema_version,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_id, user_id) DO UPDATE SET
                        metrics_json = excluded.metrics_json,
                        summary_tr = excluded.summary_tr,
                        key_findings_json = excluded.key_findings_json,
                        risks_json = excluded.risks_json,
                        report_narrative_tr = excluded.report_narrative_tr,
                        critic_status = excluded.critic_status,
                        critic_notes_json = excluded.critic_notes_json,
                        needs_user_review = excluded.needs_user_review,
                        has_previous_period = excluded.has_previous_period,
                        updated_at = excluded.updated_at
                    """,
                    (
                        res_id,
                        job_id,
                        user_id,
                        _json_dumps(result.get("metrics_json") or result.get("metrics") or {}),
                        str(result.get("summary_tr", "")),
                        _json_dumps(
                            result.get("key_findings_json") or result.get("key_findings") or []
                        ),
                        _json_dumps(result.get("risks_json") or result.get("risks") or []),
                        result.get("report_narrative_tr"),
                        str(result.get("critic_status", "approved")),
                        _json_dumps(
                            result.get("critic_notes_json") or result.get("critic_notes") or []
                        ),
                        1 if result.get("needs_user_review") else 0,
                        1 if result.get("has_previous_period") else 0,
                        1 if result.get("ai_generated", True) else 0,
                        str(result.get("schema_version", "1.0")),
                        now,
                        now,
                    ),
                )
            if recommendations is not None:
                conn.execute(
                    "DELETE FROM recommendations WHERE job_id = ? AND user_id = ?",
                    (job_id, user_id),
                )
                for rec in recommendations:
                    est = rec.get("estimated_monthly_saving_minor")
                    est_int = int(est) if isinstance(est, int) and est >= 0 else None
                    conn.execute(
                        """
                        INSERT INTO recommendations (
                            id, job_id, user_id, title_tr, description_tr, category_slug,
                            estimated_monthly_saving_minor, currency, priority, effort_level,
                            evidence_metric_ids, status, ai_generated, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(rec.get("id") or uuid4()),
                            job_id,
                            user_id,
                            str(rec.get("title_tr", "Tasarruf Önerisi")),
                            str(rec.get("description_tr", "")),
                            rec.get("category_slug"),
                            est_int,
                            str(rec.get("currency", "TRY")).upper(),
                            str(rec.get("priority", "medium")),
                            str(rec.get("effort_level", "medium")),
                            _json_dumps(rec.get("evidence_metric_ids") or []),
                            str(rec.get("status", "proposed")),
                            1 if rec.get("ai_generated", True) else 0,
                            now,
                            now,
                        ),
                    )
            if agent_runs is not None:
                for idx, run in enumerate(agent_runs, start=1):
                    conn.execute(
                        """
                        INSERT INTO agent_runs (
                            id, job_id, user_id, agent_name, sequence_no, status,
                            provider, model_id, prompt_version, input_tokens, output_tokens,
                            latency_ms, estimated_cost_usd, fallback_used, error_code,
                            started_at, completed_at, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid4()),
                            job_id,
                            user_id,
                            str(run.get("agent_name", "unknown")),
                            int(run.get("sequence_no", idx)),
                            str(run.get("status", "completed")),
                            str(run.get("provider", "local_free")),
                            str(run.get("model_id", "local_v1")),
                            str(run.get("prompt_version", "v1")),
                            int(run.get("input_tokens", 0)),
                            int(run.get("output_tokens", 0)),
                            int(run.get("latency_ms", 0)),
                            str(run.get("estimated_cost_usd", "0.000000")),
                            1 if run.get("fallback_used") else 0,
                            run.get("error_code"),
                            str(run.get("started_at") or now),
                            run.get("completed_at") or now,
                            now,
                        ),
                    )

    def get_analysis_job_detail(self, user_id: str, job_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            job_row = conn.execute(
                "SELECT * FROM analysis_jobs WHERE id = ? AND user_id = ?",
                (job_id, user_id),
            ).fetchone()
            if job_row is None:
                return None
            job = self._format_analysis_job(job_row)

            res_row = conn.execute(
                "SELECT * FROM analysis_results WHERE job_id = ? AND user_id = ?",
                (job_id, user_id),
            ).fetchone()
            if res_row is not None:
                res = dict(res_row)
                res.pop("user_id", None)
                res["metrics_json"] = _json_loads(res.get("metrics_json"), {})
                res["key_findings_json"] = _json_loads(res.get("key_findings_json"), [])
                res["risks_json"] = _json_loads(res.get("risks_json"), [])
                res["critic_notes_json"] = _json_loads(res.get("critic_notes_json"), [])
                res["needs_user_review"] = bool(res["needs_user_review"])
                res["has_previous_period"] = bool(res["has_previous_period"])
                res["ai_generated"] = bool(res["ai_generated"])
                job["result"] = res
            else:
                job["result"] = None

            rec_rows = conn.execute(
                (
                    "SELECT * FROM recommendations "
                    "WHERE job_id = ? AND user_id = ? ORDER BY created_at ASC"
                ),
                (job_id, user_id),
            ).fetchall()
            recs: list[dict[str, Any]] = []
            for rr in rec_rows:
                rd = dict(rr)
                rd.pop("user_id", None)
                rd["evidence_metric_ids"] = _json_loads(rd.get("evidence_metric_ids"), [])
                rd["ai_generated"] = bool(rd["ai_generated"])
                recs.append(rd)
            job["recommendations"] = recs

            run_rows = conn.execute(
                (
                    "SELECT * FROM agent_runs "
                    "WHERE job_id = ? AND user_id = ? ORDER BY sequence_no ASC"
                ),
                (job_id, user_id),
            ).fetchall()
            runs: list[dict[str, Any]] = []
            for ar in run_rows:
                ad = dict(ar)
                ad.pop("user_id", None)
                ad["fallback_used"] = bool(ad["fallback_used"])
                runs.append(ad)
            job["agent_runs"] = runs
        return job

    def list_analysis_jobs(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM analysis_jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [self._format_analysis_job(r) for r in rows]

    def update_recommendation_status(
        self,
        user_id: str,
        job_id: str,
        rec_id: str,
        status: str,
    ) -> dict[str, Any] | None:
        now = _now_iso()
        decided_at = now if status in ("accepted", "rejected", "completed") else None
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE recommendations
                SET status = ?, user_decided_at = ?, updated_at = ?
                WHERE id = ? AND job_id = ? AND user_id = ?
                """,
                (status, decided_at, now, rec_id, job_id, user_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM recommendations WHERE id = ? AND job_id = ? AND user_id = ?",
                (rec_id, job_id, user_id),
            ).fetchone()
        if row is None:
            return None
        rd = dict(row)
        rd.pop("user_id", None)
        rd["evidence_metric_ids"] = _json_loads(rd.get("evidence_metric_ids"), [])
        rd["ai_generated"] = bool(rd["ai_generated"])
        return rd

    # ------------------------------------------------------------------
    # Imports
    # ------------------------------------------------------------------
    def create_import(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        import_id = str(data.get("id") or uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO imports (
                    id, user_id, filename_sanitized, storage_path, file_size_bytes,
                    sha256_hash, encoding, delimiter, currency, status,
                    total_rows, valid_rows, error_rows, duplicate_rows,
                    preview_rows_json, errors_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    import_id,
                    user_id,
                    str(data["filename_sanitized"]),
                    str(data["storage_path"]),
                    int(data["file_size_bytes"]),
                    str(data["sha256_hash"]),
                    str(data.get("encoding", "utf-8")),
                    str(data.get("delimiter", ";")),
                    str(data.get("currency", "TRY")).upper(),
                    str(data.get("status", "previewed")),
                    int(data.get("total_rows", 0)),
                    int(data.get("valid_rows", 0)),
                    int(data.get("error_rows", 0)),
                    int(data.get("duplicate_rows", 0)),
                    _json_dumps(data.get("preview_rows") or []),
                    _json_dumps(data.get("errors") or []),
                    now,
                    now,
                ),
            )
        rec = self.get_import(user_id, import_id)
        assert rec is not None
        return rec

    def get_import(self, user_id: str, import_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM imports WHERE id = ? AND user_id = ?",
                (import_id, user_id),
            ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d.pop("user_id", None)
        d["preview_rows"] = _json_loads(d.pop("preview_rows_json", "[]"), [])
        d["errors"] = _json_loads(d.pop("errors_json", "[]"), [])
        return d

    def list_imports(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM imports WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d.pop("user_id", None)
            d.pop("preview_rows_json", None)
            d.pop("errors_json", None)
            result.append(d)
        return result

    def mark_import_committed(self, user_id: str, import_id: str) -> None:
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE imports SET status = 'committed', committed_at = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (now, now, import_id, user_id),
            )

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------
    def create_report(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        report_id = str(data.get("id") or uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reports (
                    id, user_id, job_id, title_tr, period_start, period_end, currency,
                    storage_path, file_size_bytes, sha256_hash, status, ai_generated,
                    disclaimer_version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    user_id,
                    data.get("job_id"),
                    str(data["title_tr"])[:200],
                    data.get("period_start"),
                    data.get("period_end"),
                    str(data.get("currency", "TRY")).upper(),
                    str(data["storage_path"]),
                    int(data.get("file_size_bytes", 0)),
                    str(data["sha256_hash"]),
                    str(data.get("status", "ready")),
                    1 if data.get("ai_generated", True) else 0,
                    str(data.get("disclaimer_version", "1.0")),
                    now,
                    now,
                ),
            )
        rec = self.get_report(user_id, report_id)
        assert rec is not None
        return rec

    def get_report(self, user_id: str, report_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM reports WHERE id = ? AND user_id = ?",
                (report_id, user_id),
            ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d.pop("user_id", None)
        d["ai_generated"] = bool(d["ai_generated"])
        return d

    def list_reports(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM reports WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d.pop("user_id", None)
            d["ai_generated"] = bool(d["ai_generated"])
            result.append(d)
        return result

    def delete_report(self, user_id: str, report_id: str) -> str | None:
        """Delete report row owned by user_id and return storage_path for disk removal."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT storage_path FROM reports WHERE id = ? AND user_id = ?",
                (report_id, user_id),
            ).fetchone()
            if row is None:
                return None
            storage_path = str(row["storage_path"])
            conn.execute(
                "DELETE FROM reports WHERE id = ? AND user_id = ?",
                (report_id, user_id),
            )
        return storage_path

    # ------------------------------------------------------------------
    # Consents & Audit Events
    # ------------------------------------------------------------------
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
        granted_at = now if granted else None
        revoked_at = None if granted else now
        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id FROM user_consents
                WHERE user_id = ? AND consent_type = ? AND version = ?
                """,
                (user_id, consent_type, version),
            ).fetchone()
            if existing is not None:
                consent_id = str(existing["id"])
                conn.execute(
                    """
                    UPDATE user_consents
                    SET granted = ?, granted_at = COALESCE(?, granted_at),
                        revoked_at = ?, ip_hash = ?, user_agent_hash = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        1 if granted else 0,
                        granted_at,
                        revoked_at,
                        ip_hash,
                        user_agent_hash,
                        now,
                        consent_id,
                        user_id,
                    ),
                )
            else:
                consent_id = str(uuid4())
                conn.execute(
                    """
                    INSERT INTO user_consents (
                        id, user_id, consent_type, version, granted,
                        granted_at, revoked_at, ip_hash, user_agent_hash, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        consent_id,
                        user_id,
                        consent_type,
                        version,
                        1 if granted else 0,
                        granted_at,
                        revoked_at,
                        ip_hash,
                        user_agent_hash,
                        now,
                        now,
                    ),
                )
            row = conn.execute(
                "SELECT * FROM user_consents WHERE id = ? AND user_id = ?",
                (consent_id, user_id),
            ).fetchone()
        assert row is not None
        d = dict(row)
        d.pop("user_id", None)
        d.pop("ip_hash", None)
        d.pop("user_agent_hash", None)
        d["granted"] = bool(d["granted"])
        return d

    def list_consents(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM user_consents WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d.pop("user_id", None)
            d.pop("ip_hash", None)
            d.pop("user_agent_hash", None)
            d["granted"] = bool(d["granted"])
            result.append(d)
        return result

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
        with self._connect() as conn:
            self._insert_audit(
                conn, user_id, event_type, entity_type, entity_id, request_id, metadata or {}
            )

    @staticmethod
    def _insert_audit(
        conn: sqlite3.Connection,
        user_id: str,
        event_type: str,
        entity_type: str | None,
        entity_id: str | None,
        request_id: str | None,
        metadata: dict[str, Any],
    ) -> None:
        conn.execute(
            """
            INSERT INTO audit_events (
                id, user_id, event_type, entity_type, entity_id,
                request_id, metadata_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                user_id,
                event_type[:100],
                entity_type,
                entity_id,
                request_id,
                _json_dumps(metadata),
                _now_iso(),
            ),
        )

    # ------------------------------------------------------------------
    # KVKK Data Export & Atomic Account Deletion
    # ------------------------------------------------------------------
    def export_user_data(self, user_id: str) -> dict[str, Any]:
        """Export all user-owned records as JSON-safe dict (excludes password_hash)."""
        profile = self.get_profile(user_id)
        txs, _ = self.list_transactions(user_id, limit=50000, offset=0)
        budgets = self.list_budgets(user_id)
        goals = self.list_goals(user_id)
        imports = self.list_imports(user_id, limit=1000)
        reports = self.list_reports(user_id, limit=1000)
        consents = self.list_consents(user_id)
        jobs = [
            self.get_analysis_job_detail(user_id, j["id"])
            for j in self.list_analysis_jobs(user_id, limit=1000)
        ]
        with self._connect() as conn:
            acct_rows = conn.execute(
                "SELECT * FROM financial_accounts WHERE user_id = ?", (user_id,)
            ).fetchall()
            audit_rows = conn.execute(
                (
                    "SELECT event_type, entity_type, entity_id, request_id, "
                    "metadata_json, created_at FROM audit_events "
                    "WHERE user_id = ? ORDER BY created_at DESC"
                ),
                (user_id,),
            ).fetchall()
        accounts = [{k: v for k, v in dict(r).items() if k != "user_id"} for r in acct_rows]
        audits = [
            {
                **dict(r),
                "metadata_json": _json_loads(r["metadata_json"], {}),
            }
            for r in audit_rows
        ]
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
        """Atomically delete all DB rows (ON DELETE CASCADE) and remove disk artifacts."""
        removed_files = 0
        with self._connect() as conn:
            report_paths = [
                str(r["storage_path"])
                for r in conn.execute(
                    "SELECT storage_path FROM reports WHERE user_id = ?", (user_id,)
                ).fetchall()
            ]
            import_paths = [
                str(r["storage_path"])
                for r in conn.execute(
                    "SELECT storage_path FROM imports WHERE user_id = ?", (user_id,)
                ).fetchall()
            ]
            conn.execute("DELETE FROM local_users WHERE id = ?", (user_id,))

        for path_str in [*report_paths, *import_paths]:
            file_path = Path(path_str)
            if file_path.is_file():
                try:
                    file_path.unlink()
                    removed_files += 1
                except OSError:
                    pass

        for folder in (self.data_dir / "reports" / user_id, self.data_dir / "imports" / user_id):
            if folder.exists():
                for child in folder.rglob("*"):
                    if child.is_file():
                        removed_files += 1
                shutil.rmtree(folder, ignore_errors=True)

        return removed_files

    # ------------------------------------------------------------------
    # Synthetic Turkish Demo Data Seeder (zero real PII)
    # ------------------------------------------------------------------
    def seed_demo_data(self, user_id: str, *, currency: str = "TRY") -> dict[str, int]:
        """Populate realistic synthetic Turkish transactions, budgets, and savings goal."""
        today = date.today()
        month_start = today.replace(day=1)
        prev_month_end = month_start - timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)

        def safe_day(base: date, day_num: int) -> str:
            max_day = 28
            return base.replace(day=min(day_num, max_day)).isoformat()

        demo_rows: list[tuple[str, str, int, str, str, str, bool]] = [
            # Current month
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
            # Previous month for period comparison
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
                    "currency": currency.upper(),
                    "occurred_on": occ_date,
                    "description": desc,
                    "merchant": merchant,
                    "source": "demo_seed",
                    "is_recurring": recurring,
                    "idempotency_key": (
                        f"demo_seed_{currency.upper()}_{month_start.isoformat()}_{idx}"
                    ),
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
                    "currency": currency.upper(),
                    "alert_threshold_pct": 80,
                },
            )

        existing_goals = self.list_goals(user_id, currency=currency.upper())
        goals_created = 0
        if not any(g["name"] == "Acil Durum Fonu (6 Aylık)" for g in existing_goals):
            self.create_goal(
                user_id,
                {
                    "name": "Acil Durum Fonu (6 Aylık)",
                    "target_minor": 12_000_000,
                    "current_minor": 3_450_000,
                    "monthly_contribution_minor": 450_000,
                    "currency": currency.upper(),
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


_store_lock = threading.Lock()
_store_cache: dict[Path, SQLiteStore] = {}


def get_sqlite_store(settings: Settings | None = None) -> SQLiteStore:
    """Return cached SQLiteStore keyed by resolved database path."""
    cfg = settings or get_settings()
    db_path = cfg.resolved_sqlite_db_path
    with _store_lock:
        store = _store_cache.get(db_path)
        if store is None:
            store = SQLiteStore(db_path=db_path, data_dir=cfg.resolved_data_dir)
            _store_cache[db_path] = store
        return store


def reset_sqlite_store_cache() -> None:
    """Clear singleton store cache (useful in tests)."""
    with _store_lock:
        _store_cache.clear()
