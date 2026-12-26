"""Finance domain schemas: categories, transactions, budgets, goals, demo seed."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import (
    CurrencyMixin,
    GoalStatus,
    NonNegativeMinorAmount,
    PositiveMinorAmount,
    StrictBaseModel,
    TransactionSource,
    TransactionType,
)


class CategoryResponse(BaseModel):
    id: str
    slug: str
    name_tr: str
    kind: str
    is_essential: bool
    is_system: bool
    icon: str
    color_token: str
    sort_order: int


class TransactionCreateRequest(CurrencyMixin):
    type: TransactionType
    amount_minor: PositiveMinorAmount
    occurred_on: date
    description: str = Field(min_length=1, max_length=300)
    category_id: str | None = None
    category_slug: str | None = Field(default=None, max_length=64)
    account_id: str | None = None
    merchant: str | None = Field(default=None, max_length=160)
    source: TransactionSource = "manual"
    is_recurring: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)


class TransactionUpdateRequest(StrictBaseModel):
    type: TransactionType | None = None
    amount_minor: PositiveMinorAmount | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    occurred_on: date | None = None
    description: str | None = Field(default=None, min_length=1, max_length=300)
    category_id: str | None = None
    category_slug: str | None = Field(default=None, max_length=64)
    merchant: str | None = Field(default=None, max_length=160)
    is_recurring: bool | None = None

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None


class TransactionResponse(BaseModel):
    id: str
    account_id: str | None = None
    category_id: str | None = None
    category_slug: str = "diger"
    category_name_tr: str = "Diğer"
    is_essential: bool = False
    import_id: str | None = None
    analysis_job_id: str | None = None
    type: TransactionType
    amount_minor: int
    currency: str
    occurred_on: str
    description: str
    merchant: str | None = None
    source: TransactionSource
    is_recurring: bool
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class TransactionListResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    limit: int
    offset: int


class BudgetCreateRequest(CurrencyMixin):
    category_id: str | None = None
    category_slug: str | None = Field(default=None, max_length=64)
    period_month: date
    limit_minor: PositiveMinorAmount
    alert_threshold_pct: int = Field(default=80, ge=1, le=100)

    @field_validator("period_month")
    @classmethod
    def _normalize_month(cls, value: date) -> date:
        return value.replace(day=1)


class BudgetResponse(BaseModel):
    id: str
    category_id: str
    category_slug: str
    category_name_tr: str
    period_month: str
    limit_minor: int
    spent_minor: int = 0
    remaining_minor: int = 0
    utilization_ratio: str | None = None
    status: str = "ok"
    currency: str
    alert_threshold_pct: int
    created_at: str
    updated_at: str


class GoalCreateRequest(CurrencyMixin):
    name: str = Field(min_length=1, max_length=160)
    target_minor: PositiveMinorAmount
    current_minor: NonNegativeMinorAmount = 0
    monthly_contribution_minor: NonNegativeMinorAmount | None = None
    target_date: date | None = None
    status: GoalStatus = "active"


class GoalUpdateRequest(StrictBaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    target_minor: PositiveMinorAmount | None = None
    current_minor: NonNegativeMinorAmount | None = None
    monthly_contribution_minor: NonNegativeMinorAmount | None = None
    target_date: date | None = None
    status: GoalStatus | None = None


class GoalResponse(BaseModel):
    id: str
    name: str
    target_minor: int
    current_minor: int
    remaining_minor: int
    progress_ratio: str | None = None
    monthly_contribution_minor: int | None = None
    estimated_months_to_goal: int | None = None
    currency: str
    target_date: str | None = None
    status: GoalStatus
    created_at: str
    updated_at: str


class DemoSeedResponse(BaseModel):
    transactions_created: int
    budgets_created: int
    goals_created: int
    currency: str
    message: str
