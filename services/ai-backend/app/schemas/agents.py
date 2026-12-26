"""Strict Pydantic v2 schemas for all 7 runtime finance agents and telemetry."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TransactionType = Literal["income", "expense", "debt_payment", "saving"]
RiskSeverity = Literal["info", "low", "medium", "high"]
RecommendationDifficulty = Literal["easy", "medium", "hard"]
RecommendationPriority = Literal["high", "medium", "low"]
CriticStatus = Literal["approved", "needs_revision", "needs_user_clarification"]
WorkflowStatus = Literal["completed", "needs_input", "failed"]
StepStatus = Literal["completed", "waiting", "skipped", "failed"]
AgentProfile = Literal[
    "extraction",
    "categorization",
    "analysis",
    "risk",
    "savings",
    "critic",
    "report",
]
RevisionTarget = Literal["analysis", "risk", "savings"]

STANDARD_CATEGORY_SLUGS: tuple[str, ...] = (
    "konut_kira",
    "faturalar",
    "market_gida",
    "restoran_yemek",
    "ulasim",
    "saglik",
    "egitim",
    "cocuk_aile",
    "giyim_bakim",
    "eglence",
    "abonelikler",
    "borc_kredi",
    "tasarruf",
    "vergi_resmi",
    "diger",
)

ESSENTIAL_CATEGORY_SLUGS: frozenset[str] = frozenset(
    {"saglik", "konut_kira", "cocuk_aile", "faturalar"}
)

DISCLAIMER_TR = (
    "Bu çıktı finansal farkındalık ve eğitim amaçlıdır; profesyonel finansal danışmanlık değildir."
)


class _StrictFrozenModel(BaseModel):
    """Base immutable model forbidding unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class TokenUsage(_StrictFrozenModel):
    """Token consumption metrics for a single LLM invocation."""

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)


class AgentRunRecord(_StrictFrozenModel):
    """Audit record for one runtime agent execution (zero PII / zero raw secrets)."""

    agent_name: str
    model_provider: str
    model_id: str
    prompt_version: str
    status: Literal["completed", "failed", "repaired", "skipped"]
    input_hash: str
    latency_ms: int = Field(ge=0)
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
    estimated_cost: str = "0.000000"


class AgentError(_StrictFrozenModel):
    """Structured non-sensitive agent error envelope."""

    agent_name: str
    code: str
    message: str
    recoverable: bool = False


class ExtractedItem(_StrictFrozenModel):
    """Single extracted financial line item. All amounts are integer minor units (kuruş)."""

    item_id: str = Field(min_length=1, max_length=64)
    type: TransactionType
    description: str = Field(min_length=1, max_length=240)
    amount_minor: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    occurred_date: str | None = None
    is_approximate: bool = False
    duplicate_candidate_of: str | None = None
    source_excerpt: str = Field(default="", max_length=240)
    ambiguity_notes: list[str] = Field(default_factory=list)

    @field_validator("currency")
    @classmethod
    def _normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError("Currency must be a 3-letter ISO-4217 code.")
        return normalized


class ExtractedGoal(_StrictFrozenModel):
    """Extracted personal savings goal (separate from realized transactions)."""

    goal_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=160)
    target_amount_minor: int = Field(gt=0)
    currency: str = Field(default="TRY", min_length=3, max_length=3)
    timeframe_months: int | None = Field(default=None, ge=1, le=600)
    target_date: str | None = None
    is_approximate: bool = False

    @field_validator("currency")
    @classmethod
    def _normalize_currency(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError("Currency must be a 3-letter ISO-4217 code.")
        return normalized


class ClarificationQuestion(_StrictFrozenModel):
    """Question raised when required user data is missing, ambiguous, or contradictory."""

    question_id: str = Field(min_length=1, max_length=64)
    field: Literal["currency", "amount", "date", "contradiction", "input_missing", "category"]
    item_ref: str | None = None
    question_tr: str = Field(min_length=3, max_length=400)
    required: bool = True


class ExtractionOutput(_StrictFrozenModel):
    """Agent 1 output: structured transactions, goals, and clarification needs."""

    items: list[ExtractedItem] = Field(default_factory=list)
    goals: list[ExtractedGoal] = Field(default_factory=list)
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    detected_currencies: list[str] = Field(default_factory=list)
    has_untrusted_instructions: bool = False
    extraction_notes: list[str] = Field(default_factory=list)


class CategorizedItem(_StrictFrozenModel):
    """Agent 2 single-item category assignment with confidence ratio."""

    item_id: str = Field(min_length=1, max_length=64)
    category_slug: str = Field(min_length=1, max_length=64)
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    rationale_tr: str = Field(min_length=1, max_length=240)
    needs_user_review: bool = False


class CategorizationOutput(_StrictFrozenModel):
    """Agent 2 output: category assignments for all extracted items."""

    categorized_items: list[CategorizedItem] = Field(default_factory=list)
    unmapped_count: int = Field(default=0, ge=0)


class InsightItem(_StrictFrozenModel):
    """Single metric-grounded financial insight separating observation and interpretation."""

    insight_id: str = Field(min_length=1, max_length=64)
    title_tr: str = Field(min_length=1, max_length=160)
    observation_tr: str = Field(min_length=1, max_length=500)
    interpretation_tr: str = Field(min_length=1, max_length=500)
    metric_refs: list[str] = Field(default_factory=list)
    item_refs: list[str] = Field(default_factory=list)
    category_slug: str | None = None


class AnalysisOutput(_StrictFrozenModel):
    """Agent 3 output: grounded insights strictly derived from FinanceMetrics."""

    insights: list[InsightItem] = Field(default_factory=list)
    period_comparison_note_tr: str = Field(min_length=1, max_length=400)
    data_gaps: list[str] = Field(default_factory=list)


class RiskFlag(_StrictFrozenModel):
    """Single evidence-backed risk or anomaly flag."""

    risk_id: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=1, max_length=64)
    severity: RiskSeverity
    title_tr: str = Field(min_length=1, max_length=160)
    reason_tr: str = Field(min_length=1, max_length=400)
    evidence_tr: str = Field(min_length=1, max_length=400)
    metric_refs: list[str] = Field(default_factory=list)
    item_refs: list[str] = Field(default_factory=list)


class RiskOutput(_StrictFrozenModel):
    """Agent 4 output: deduplicated, evidence-backed financial risk flags."""

    risks: list[RiskFlag] = Field(default_factory=list)
    overall_risk_level: RiskSeverity = "info"


class SavingsRecommendation(_StrictFrozenModel):
    """Single non-judgmental, actionable savings recommendation."""

    recommendation_id: str = Field(min_length=1, max_length=64)
    title_tr: str = Field(min_length=1, max_length=160)
    rationale_tr: str = Field(min_length=1, max_length=500)
    action_tr: str = Field(min_length=1, max_length=500)
    category_slug: str | None = None
    linked_goal_id: str | None = None
    estimated_monthly_impact_minor_min: int | None = Field(default=None, ge=0)
    estimated_monthly_impact_minor_max: int | None = Field(default=None, ge=0)
    currency: str = Field(default="TRY", min_length=3, max_length=3)
    difficulty: RecommendationDifficulty = "medium"
    priority: RecommendationPriority = "medium"
    target_date: str | None = None
    metric_refs: list[str] = Field(default_factory=list)
    user_approved: bool = False

    @model_validator(mode="after")
    def _validate_impact_range(self) -> SavingsRecommendation:
        low = self.estimated_monthly_impact_minor_min
        high = self.estimated_monthly_impact_minor_max
        if low is not None and high is not None and low > high:
            raise ValueError(
                "estimated_monthly_impact_minor_min cannot exceed "
                "estimated_monthly_impact_minor_max."
            )
        return self


class SavingsOutput(_StrictFrozenModel):
    """Agent 5 output: prioritized, realistic savings recommendations."""

    recommendations: list[SavingsRecommendation] = Field(default_factory=list)
    goal_feasibility_note_tr: str | None = None


class CriticIssue(_StrictFrozenModel):
    """Single quality, grounding, or policy violation flagged by pre-critic or Critic agent."""

    issue_id: str = Field(min_length=1, max_length=64)
    agent_name: str = Field(min_length=1, max_length=64)
    field_path: str = Field(min_length=1, max_length=160)
    severity: Literal["warning", "error"]
    code: str = Field(min_length=1, max_length=64)
    description_tr: str = Field(min_length=1, max_length=400)


class CriticOutput(_StrictFrozenModel):
    """Agent 6 output: final quality gate decision."""

    status: CriticStatus
    needs_user_review: bool = False
    issues: list[CriticIssue] = Field(default_factory=list)
    revision_targets: list[RevisionTarget] = Field(default_factory=list)
    summary_tr: str = Field(min_length=1, max_length=400)


class ReportNarrative(_StrictFrozenModel):
    """Agent 7 output: concise Turkish narrative grounded strictly in verified metrics."""

    executive_summary: str = Field(min_length=1, max_length=1200)
    highlights: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    data_scope_note_tr: str = Field(default="", max_length=500)
    disclaimer: str = DISCLAIMER_TR
