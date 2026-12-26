"""Public async entry point executing the compiled LangGraph 7-agent financial workflow."""

from __future__ import annotations

import os
from datetime import date
from typing import Any

from app.llm.router import LLMRouter
from app.schemas.agents import DISCLAIMER_TR
from app.workflows.graph import build_analysis_graph
from app.workflows.state import (
    HARD_COST_STOP_USD,
    MAX_CLARIFICATION_ROUNDS,
    MAX_JOB_LLM_CALLS,
    MAX_REVISIONS,
    AnalysisGraphState,
)


def _date_iso(value: date | str | None, fallback: date) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()[:10]
    return fallback.isoformat()


def _normalize_clarification_answers(
    raw: list[dict[str, str]] | dict[str, str] | None,
) -> list[dict[str, str]]:
    if raw is None:
        return []
    if isinstance(raw, dict):
        return [{"question_id": str(k), "answer": str(v)} for k, v in raw.items()]
    normalized: list[dict[str, str]] = []
    for entry in raw:
        if isinstance(entry, dict):
            normalized.append(
                {
                    "question_id": str(entry.get("question_id", "")),
                    "answer": str(entry.get("answer", "")),
                }
            )
    return normalized


def _build_summary(metrics: dict[str, Any] | None) -> dict[str, Any]:
    if not metrics:
        return {
            "total_income_minor": 0,
            "total_expense_minor": 0,
            "total_debt_payment_minor": 0,
            "total_saving_minor": 0,
            "total_outflow_minor": 0,
            "net_cashflow_minor": 0,
            "savings_rate": None,
            "debt_burden_ratio": None,
        }
    return {
        "total_income_minor": int(metrics.get("total_income_minor", 0) or 0),
        "total_expense_minor": int(metrics.get("total_expense_minor", 0) or 0),
        "total_debt_payment_minor": int(metrics.get("total_debt_payment_minor", 0) or 0),
        "total_saving_minor": int(metrics.get("total_saving_minor", 0) or 0),
        "total_outflow_minor": int(metrics.get("total_outflow_minor", 0) or 0),
        "net_cashflow_minor": int(metrics.get("net_cashflow_minor", 0) or 0),
        "savings_rate": metrics.get("savings_rate"),
        "debt_burden_ratio": metrics.get("debt_burden_ratio"),
    }


async def execute_analysis_workflow(
    *,
    job_id: str,
    user_id: str,
    raw_text: str,
    period_start: date | str | None = None,
    period_end: date | str | None = None,
    currency: str = "TRY",
    categories: list[dict[str, Any]] | None = None,
    budgets: list[dict[str, Any]] | None = None,
    goals: list[dict[str, Any]] | None = None,
    previous_metrics: dict[str, Any] | None = None,
    clarification_answers: list[dict[str, str]] | dict[str, str] | None = None,
    clarification_rounds: int = 0,
    clarification_round: int | None = None,
    router: LLMRouter | None = None,
    checkpointer: Any = None,
) -> dict[str, Any]:
    """Run the 7-agent LangGraph financial analysis workflow and return contract-compliant JSON."""
    today = date.today()
    start_default = today.replace(day=1)
    effective_rounds = (
        int(clarification_round) if clarification_round is not None else int(clarification_rounds)
    )

    max_clarif = int(os.getenv("AGENT_MAX_CLARIFICATION_ROUNDS", str(MAX_CLARIFICATION_ROUNDS)))
    max_revs = int(os.getenv("AGENT_MAX_CRITIC_REVISIONS", str(MAX_REVISIONS)))
    max_calls = int(os.getenv("AGENT_MAX_LLM_CALLS_PER_JOB", str(MAX_JOB_LLM_CALLS)))
    hard_stop = os.getenv("AGENT_HARD_COST_STOP_USD", str(HARD_COST_STOP_USD))

    initial_state: AnalysisGraphState = {
        "job_id": str(job_id),
        "user_id": str(user_id),
        "raw_text": raw_text,
        "redacted_text": None,
        "period_start": _date_iso(period_start, start_default),
        "period_end": _date_iso(period_end, today),
        "currency": (currency or "TRY").strip().upper(),
        "categories": list(categories or []),
        "budgets": list(budgets or []),
        "goals": list(goals or []),
        "previous_metrics": previous_metrics,
        "clarification_answers": _normalize_clarification_answers(clarification_answers),
        "clarification_rounds": effective_rounds,
        "max_clarification_rounds": max_clarif,
        "max_revisions": max_revs,
        "max_llm_calls": max_calls,
        "revision_count": 0,
        "llm_call_count": 0,
        "total_cost_usd": "0.000000",
        "hard_cost_stop_usd": hard_stop,
        "extracted_items": [],
        "extracted_goals": [],
        "clarification_questions": [],
        "categorized_items": [],
        "critic_feedback": [],
        "needs_user_review": False,
        "steps": [],
        "agent_runs": [],
        "errors": [],
    }

    compiled = build_analysis_graph(router=router, checkpointer=checkpointer)
    config = {"configurable": {"thread_id": str(job_id)}} if checkpointer is not None else None
    final_state: dict[str, Any] = await compiled.ainvoke(initial_state, config=config)

    metrics = final_state.get("metrics")
    analysis = final_state.get("analysis") or {}
    risk = final_state.get("risk") or {}
    savings = final_state.get("savings") or {}
    critic = final_state.get("critic") or {}
    raw_report = final_state.get("report_narrative")

    report_narrative: dict[str, Any] | None = None
    if isinstance(raw_report, dict):
        report_narrative = {
            "executive_summary": str(raw_report.get("executive_summary", "")),
            "highlights": list(raw_report.get("highlights") or []),
            "next_steps": list(raw_report.get("next_steps") or []),
        }

    return {
        "status": final_state.get("status", "completed"),
        "steps": list(final_state.get("steps") or []),
        "extracted_items": list(final_state.get("extracted_items") or []),
        "extracted_goals": list(final_state.get("extracted_goals") or []),
        "clarification_questions": list(final_state.get("clarification_questions") or []),
        "summary": _build_summary(metrics),
        "categories": (
            list(metrics.get("category_breakdowns") or []) if isinstance(metrics, dict) else []
        ),
        "metrics": metrics,
        "insights": list(analysis.get("insights") or []),
        "risks": list(risk.get("risks") or []),
        "recommendations": list(savings.get("recommendations") or []),
        "quality": {
            "critic_status": critic.get("status", "approved"),
            "needs_user_review": bool(final_state.get("needs_user_review", False)),
            "issues": list(critic.get("issues") or []),
        },
        "report_narrative": report_narrative,
        "agent_runs": list(final_state.get("agent_runs") or []),
        "disclaimer": DISCLAIMER_TR,
        "errors": list(final_state.get("errors") or []),
    }
