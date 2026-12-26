"""Application settings loaded from environment variables and optional .env files."""

from __future__ import annotations

import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent.parent if len(BACKEND_ROOT.parents) >= 2 else BACKEND_ROOT

ENV_FILES: tuple[str, ...] = (
    str(PROJECT_ROOT / ".env"),
    str(PROJECT_ROOT / ".env.local"),
    str(BACKEND_ROOT / ".env"),
    str(BACKEND_ROOT / ".env.local"),
)


class Settings(BaseSettings):
    """Typed runtime configuration. Missing external API keys never block startup."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILES,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 1. Core runtime
    app_env: Literal["development", "test", "production"] = "development"
    app_storage_mode: Literal["local", "supabase"] = "local"
    next_public_app_url: str = "http://localhost:3000"
    cors_allowed_origins: str = ""
    backend_base_url: str = "http://127.0.0.1:8000"
    log_level: str = "INFO"
    sentry_dsn: str = ""

    # 2. Local SQLite & disk storage
    local_data_dir: str = ""
    sqlite_db_path: str = ""

    # 3. Authentication & internal service secrets
    local_jwt_secret: str = "local-dev-only-jwt-secret-change-me-min-32-chars"  # noqa: S105
    local_jwt_issuer: str = "ai-finance-local"
    local_jwt_audience: str = "ai-finance-api"
    local_jwt_ttl_seconds: int = Field(default=86400, ge=300, le=604800)

    api_internal_secret: str = ""
    api_internal_secret_previous: str = ""

    # 4. Optional Supabase Free Tier configuration
    next_public_supabase_url: str = ""
    supabase_url_env: str = Field(default="", validation_alias="SUPABASE_URL")
    next_public_supabase_publishable_key: str = ""
    supabase_publishable_key_env: str = Field(
        default="", validation_alias="SUPABASE_PUBLISHABLE_KEY"
    )
    next_public_supabase_anon_key: str = ""
    supabase_anon_key: str = ""
    supabase_secret_key: str = ""
    supabase_db_url: str = ""
    supabase_reports_bucket: str = "financial-reports"

    # 5. LLM provider configuration (default: 100% free local_free)
    default_llm_provider: Literal["local_free", "ollama", "gemini", "openai", "anthropic"] = (
        "local_free"
    )
    fallback_llm_provider: Literal["local_free", "ollama", "gemini", "openai", "anthropic"] = (
        "local_free"
    )

    # Ollama (local free open-source LLM)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model_default: str = "qwen2.5:7b"

    # Google Gemini (google-genai SDK)
    google_api_key: str = ""
    gemini_model_extraction: str = "gemini-3.5-flash-lite"
    gemini_model_categorization: str = "gemini-3.5-flash-lite"
    gemini_model_analysis: str = "gemini-3.8-flash"
    gemini_model_risk: str = "gemini-3.8-flash"
    gemini_model_savings: str = "gemini-3.8-flash"
    gemini_model_critic: str = "gemini-3.5-flash-lite"
    gemini_model_report: str = "gemini-3.8-flash"

    # OpenAI (optional — Responses API)
    openai_api_key: str = ""
    openai_model_extraction: str = "gpt-6-luna"
    openai_model_categorization: str = "gpt-6-luna"
    openai_model_analysis: str = "gpt-6.2-sol"
    openai_model_risk: str = "gpt-6.2-sol"
    openai_model_savings: str = "gpt-6.2-sol"
    openai_model_critic: str = "gpt-6.1-terra"
    openai_model_report: str = "gpt-6.1-terra"

    # Anthropic Claude (optional — output_config.format)
    anthropic_api_key: str = ""
    claude_model_extraction: str = "claude-haiku-5-5"
    claude_model_categorization: str = "claude-haiku-5-5"
    claude_model_analysis: str = "claude-sonnet-5-6"
    claude_model_risk: str = "claude-sonnet-5-6"
    claude_model_savings: str = "claude-sonnet-5-6"
    claude_model_critic: str = "claude-haiku-5-5"
    claude_model_report: str = "claude-sonnet-5-6"

    # 6. Agent guardrails & cost limits
    agent_max_llm_calls_per_job: int = Field(default=10, ge=1, le=50)
    agent_max_clarification_rounds: int = Field(default=2, ge=0, le=5)
    agent_max_critic_revisions: int = Field(default=1, ge=0, le=3)
    agent_soft_cost_warn_usd: Decimal = Decimal("0.15")
    agent_hard_cost_stop_usd: Decimal = Decimal("0.40")
    analysis_max_input_chars: int = Field(default=10000, ge=100, le=50000)

    # 7. Upload & rate limits
    csv_max_bytes: int = Field(default=4 * 1024 * 1024, ge=1024, le=10 * 1024 * 1024)
    csv_max_rows: int = Field(default=5000, ge=1, le=50000)
    rate_limit_auth_per_minute: int = Field(default=30, ge=1)
    rate_limit_analysis_per_minute: int = Field(default=15, ge=1)
    rate_limit_default_per_minute: int = Field(default=120, ge=1)

    @property
    def is_vercel_runtime(self) -> bool:
        return os.getenv("VERCEL") == "1"

    @property
    def resolved_data_dir(self) -> Path:
        if self.local_data_dir.strip():
            return Path(self.local_data_dir).expanduser().resolve()
        if self.sqlite_db_path.strip():
            return Path(self.sqlite_db_path).expanduser().resolve().parent
        if self.is_vercel_runtime:
            return Path("/tmp/ai-finance-data")  # noqa: S108
        return (BACKEND_ROOT / "data").resolve()

    @property
    def resolved_sqlite_db_path(self) -> Path:
        if self.sqlite_db_path.strip():
            return Path(self.sqlite_db_path).expanduser().resolve()
        return self.resolved_data_dir / "finance.db"

    @property
    def reports_dir(self) -> Path:
        return self.resolved_data_dir / "reports"

    @property
    def imports_dir(self) -> Path:
        return self.resolved_data_dir / "imports"

    @property
    def allowed_origins(self) -> list[str]:
        origins: list[str] = []
        if self.cors_allowed_origins.strip():
            origins.extend(
                item.strip().rstrip("/")
                for item in self.cors_allowed_origins.split(",")
                if item.strip()
            )
        if self.next_public_app_url.strip():
            normalized = self.next_public_app_url.strip().rstrip("/")
            if normalized not in origins:
                origins.append(normalized)
        if "http://localhost:3000" not in origins and self.app_env != "production":
            origins.append("http://localhost:3000")
        return origins

    @property
    def supabase_url(self) -> str:
        raw = self.next_public_supabase_url.strip() or self.supabase_url_env.strip()
        return raw.rstrip("/")

    @property
    def supabase_publishable_key(self) -> str:
        return (
            self.next_public_supabase_publishable_key.strip()
            or self.supabase_publishable_key_env.strip()
            or self.next_public_supabase_anon_key.strip()
            or self.supabase_anon_key.strip()
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
