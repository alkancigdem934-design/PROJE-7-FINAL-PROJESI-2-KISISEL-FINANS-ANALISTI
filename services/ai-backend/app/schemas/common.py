"""Shared strict Pydantic v2 base types and literal enums."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CurrencyCode = Annotated[str, Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")]
PositiveMinorAmount = Annotated[int, Field(gt=0, le=10**15)]
NonNegativeMinorAmount = Annotated[int, Field(ge=0, le=10**15)]

TransactionType = Literal["income", "expense", "debt_payment", "saving"]
TransactionSource = Literal["manual", "ai_extracted", "csv_import", "demo_seed"]
GoalStatus = Literal["active", "completed", "paused", "cancelled"]
AnalysisJobStatus = Literal["queued", "running", "needs_input", "completed", "failed", "cancelled"]
RecommendationStatus = Literal["proposed", "accepted", "rejected", "completed"]
ConsentType = Literal["kvkk_notice", "ai_processing", "analytics_optional"]
ImportStatus = Literal["previewed", "committed", "failed", "cancelled"]
ReportStatus = Literal["generating", "ready", "failed", "deleted"]


class StrictBaseModel(BaseModel):
    """Base DTO forbidding extra fields (prevents client-supplied user_id spoofing)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CurrencyMixin(StrictBaseModel):
    """Normalizes ISO 4217 currency codes to uppercase."""

    currency: CurrencyCode = "TRY"

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str
    details: dict[str, Any] | list[Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorBody
