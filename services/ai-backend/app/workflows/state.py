"""LangGraph AnalysisGraphState TypedDict with reducers and workflow guardrail constants."""

from __future__ import annotations

import operator
from decimal import Decimal
from typing import Annotated, Any, TypedDict

from app.schemas.agents import WorkflowStatus

MAX_CLARIFICATION_ROUNDS = 2
MAX_REVISIONS = 1
MAX_JOB_LLM_CALLS = 10
MAX_INPUT_CHARS = 10_000
SOFT_COST_WARN_USD = Decimal("0.15")
HARD_COST_STOP_USD = Decimal("0.40")


class AnalysisGraphState(TypedDict, total=False):
    """Typed state passed across all LangGraph workflow nodes."""

    # Identifiers & period metadata
    job_id: str
    user_id: str
    period_start: str
    period_end: str
    currency: str

    # Untrusted input (scrubbed to None immediately after extraction!)
    raw_text: str | None
    redacted_text: str | None

    # User context from database
    categories: list[dict[str, Any]]
    budgets: list[dict[str, Any]]
    goals: list[dict[str, Any]]
    previous_metrics: dict[str, Any] | None
    clarification_answers: list[dict[str, str]]
    clarification_rounds: int

    # Guardrail limits & counters
    max_clarification_rounds: int
    max_revisions: int
    max_llm_calls: int
    revision_count: int
    llm_call_count: int
    total_cost_usd: str
    hard_cost_stop_usd: str

    # Stage artifacts
    extraction: dict[str, Any] | None
    extracted_items: list[dict[str, Any]]
    extracted_goals: list[dict[str, Any]]
    clarification_questions: list[dict[str, Any]]
    categorization: dict[str, Any] | None
    categorized_items: list[dict[str, Any]]
    metrics: dict[str, Any] | None
    analysis: dict[str, Any] | None
    risk: dict[str, Any] | None
    savings: dict[str, Any] | None
    critic: dict[str, Any] | None
    critic_feedback: list[str]
    report_narrative: dict[str, Any] | None
    needs_user_review: bool

    # Final status & append-only audit logs
    status: WorkflowStatus
    steps: Annotated[list[dict[str, Any]], operator.add]
    agent_runs: Annotated[list[dict[str, Any]], operator.add]
    errors: Annotated[list[dict[str, Any]], operator.add]
