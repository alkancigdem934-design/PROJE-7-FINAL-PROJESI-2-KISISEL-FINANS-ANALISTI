"""API endpoint request/response contracts (dashboard, analysis, imports, reports, privacy)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import (
    AnalysisJobStatus,
    ConsentType,
    CurrencyMixin,
    ImportStatus,
    PositiveMinorAmount,
    RecommendationStatus,
    ReportStatus,
    StrictBaseModel,
    TransactionType,
)


class HealthResponse(BaseModel):
    status: str
    version: str
    storage_mode: str
    default_llm_provider: str
    database_ok: bool


class DashboardSummaryResponse(BaseModel):
    currency: str
    period_start: str
    period_end: str
    transaction_count: int
    total_income_minor: int
    total_expense_minor: int
    total_debt_payment_minor: int
    total_saving_minor: int
    total_outflow_minor: int
    net_cashflow_minor: int
    essential_expense_minor: int
    discretionary_expense_minor: int
    savings_rate: str | None
    debt_burden_ratio: str | None
    debt_burden_severity: str
    budget_utilization_ratio: str | None
    category_breakdowns: list[dict[str, Any]]
    budget_variances: list[dict[str, Any]]
    goal_projections: list[dict[str, Any]]
    has_previous_period: bool
    period_comparison: dict[str, Any] | None
    recent_transactions: list[dict[str, Any]]


class AnalysisCreateRequest(CurrencyMixin):
    input_text: str = Field(default="", max_length=10000)
    input_mode: Literal["text", "transactions", "combined"] = "combined"
    period_start: date | None = None
    period_end: date | None = None
    include_existing_transactions: bool = True
    idempotency_key: str | None = Field(default=None, max_length=128)


class AnalysisCreateResponse(BaseModel):
    job_id: str
    status: AnalysisJobStatus
    message: str


class AnalysisDetailResponse(BaseModel):
    id: str
    status: AnalysisJobStatus
    input_mode: str
    currency: str
    period_start: str | None = None
    period_end: str | None = None
    clarification_round: int
    clarification_questions: list[dict[str, Any]] = Field(default_factory=list)
    pending_extractions: list[dict[str, Any]] = Field(default_factory=list)
    provider_used: str | None = None
    total_tokens: int = 0
    estimated_cost_usd: str = "0.000000"
    error_code: str | None = None
    error_message: str | None = None
    result: dict[str, Any] | None = None
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    agent_runs: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str
    updated_at: str
    completed_at: str | None = None


class ClarificationSubmitRequest(StrictBaseModel):
    answers: dict[str, str] = Field(min_length=1)


class AnalysisCommitItem(StrictBaseModel):
    type: TransactionType
    amount_minor: PositiveMinorAmount
    currency: str = Field(default="TRY", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    occurred_on: date
    description: str = Field(min_length=1, max_length=300)
    category_slug: str = Field(default="diger", max_length=64)
    merchant: str | None = Field(default=None, max_length=160)


class AnalysisCommitRequest(StrictBaseModel):
    items: list[AnalysisCommitItem] = Field(default_factory=list)
    approve_all_pending: bool = False


class AnalysisCommitResponse(BaseModel):
    job_id: str
    committed_transactions: int
    transaction_ids: list[str]


class RecommendationUpdateRequest(StrictBaseModel):
    status: RecommendationStatus


class AnalysisCancelResponse(BaseModel):
    job_id: str
    status: AnalysisJobStatus


class ImportPreviewResponse(BaseModel):
    id: str
    filename_sanitized: str
    encoding: str
    delimiter: str
    currency: str
    status: ImportStatus
    total_rows: int
    valid_rows: int
    error_rows: int
    duplicate_rows: int
    preview_rows: list[dict[str, Any]]
    errors: list[dict[str, Any]]
    created_at: str


class ImportRecordResponse(BaseModel):
    id: str
    filename_sanitized: str
    file_size_bytes: int
    encoding: str
    delimiter: str
    currency: str
    status: ImportStatus
    total_rows: int
    valid_rows: int
    error_rows: int
    duplicate_rows: int
    committed_at: str | None = None
    created_at: str


class ImportConfirmResponse(BaseModel):
    import_id: str
    status: ImportStatus
    committed_transactions: int
    skipped_duplicates: int


class ReportCreateRequest(CurrencyMixin):
    job_id: str | None = None
    title_tr: str = Field(default="Kişisel Finans Analiz Raporu", min_length=1, max_length=200)
    period_start: date | None = None
    period_end: date | None = None


class ReportRecordResponse(BaseModel):
    id: str
    job_id: str | None = None
    title_tr: str
    period_start: str | None = None
    period_end: str | None = None
    currency: str
    file_size_bytes: int
    status: ReportStatus
    ai_generated: bool
    disclaimer_version: str
    created_at: str


class PrivacyConsentRequest(StrictBaseModel):
    consent_type: ConsentType
    version: str = Field(default="1.0", min_length=1, max_length=32)
    granted: bool


class PrivacyConsentResponse(BaseModel):
    id: str
    consent_type: ConsentType
    version: str
    granted: bool
    granted_at: str | None = None
    revoked_at: str | None = None
    created_at: str
    updated_at: str


class PrivacyExportResponse(BaseModel):
    exported_at: str
    schema_version: str = "1.0"
    data: dict[str, Any]


class PrivacyDeleteResponse(BaseModel):
    deleted: bool
    removed_files: int
    message: str
