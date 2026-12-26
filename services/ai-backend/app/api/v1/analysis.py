"""Multi-agent analysis lifecycle endpoints with HITL clarifications and explicit commit."""

from __future__ import annotations

import hashlib
import importlib
import inspect
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import check_rate_limit, get_current_claims, get_store
from app.core.config import Settings, get_settings
from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.core.logging import get_logger
from app.finance.currency import normalize_currency
from app.repositories.sqlite_store import SQLiteStore
from app.schemas.api import (
    AnalysisCancelResponse,
    AnalysisCommitRequest,
    AnalysisCommitResponse,
    AnalysisCreateRequest,
    AnalysisCreateResponse,
    AnalysisDetailResponse,
    ClarificationSubmitRequest,
    RecommendationUpdateRequest,
)
from app.security.jwt import TokenClaims
from app.security.pii import redact_pii

router = APIRouter(prefix="/analysis", tags=["analysis"])
logger = get_logger(__name__)


def _to_plain(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_to_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _to_plain(v) for k, v in value.items()}
    return value


def _map_critic_status(raw: str | None) -> str:
    val = (raw or "approved").strip().lower()
    if val in ("approved", "revised", "needs_review"):
        return val
    if val == "needs_revision":
        return "revised"
    if val == "needs_user_clarification":
        return "needs_review"
    return "approved"


def _map_job_status(raw: str | None) -> str:
    val = (raw or "completed").strip().lower()
    if val in ("queued", "running", "needs_input", "completed", "failed", "cancelled"):
        return val
    return "completed"


def _map_recommendation(raw: Any, default_currency: str) -> dict[str, Any]:
    rec = _to_plain(raw)
    if not isinstance(rec, dict):
        return {}
    est_min = rec.get("estimated_monthly_impact_minor_min")
    est_max = rec.get("estimated_monthly_impact_minor_max")
    est_single = rec.get("estimated_monthly_saving_minor")
    saving_minor: int | None = None
    if isinstance(est_single, int) and est_single >= 0:
        saving_minor = est_single
    elif isinstance(est_max, int) and est_max >= 0:
        saving_minor = est_max
    elif isinstance(est_min, int) and est_min >= 0:
        saving_minor = est_min

    description = str(rec.get("description_tr") or "").strip()
    if not description:
        parts = [
            str(rec.get("rationale_tr") or "").strip(),
            str(rec.get("action_tr") or "").strip(),
        ]
        description = " ".join(p for p in parts if p)

    effort = str(rec.get("effort_level") or rec.get("difficulty") or "medium").lower()
    if effort == "easy":
        effort = "low"
    elif effort == "hard":
        effort = "high"
    if effort not in ("low", "medium", "high"):
        effort = "medium"

    priority = str(rec.get("priority") or "medium").lower()
    if priority not in ("high", "medium", "low"):
        priority = "medium"

    evidence = rec.get("evidence_metric_ids") or rec.get("metric_refs") or []
    return {
        "title_tr": str(rec.get("title_tr") or "Tasarruf Önerisi")[:160],
        "description_tr": description[:800],
        "category_slug": rec.get("category_slug"),
        "estimated_monthly_saving_minor": saving_minor,
        "currency": str(rec.get("currency") or default_currency).upper(),
        "priority": priority,
        "effort_level": effort,
        "evidence_metric_ids": list(evidence) if isinstance(evidence, list) else [],
        "status": "proposed",
        "ai_generated": True,
    }


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _map_agent_run(raw: Any, seq: int) -> dict[str, Any]:
    run = _to_plain(raw)
    if not isinstance(run, dict):
        return {}
    usage = _as_dict(run.get("token_usage"))
    raw_status = str(run.get("status") or "completed").lower()
    if raw_status not in ("running", "completed", "failed", "skipped"):
        raw_status = "completed"
    return {
        "agent_name": str(run.get("agent_name") or f"agent_{seq}"),
        "sequence_no": int(run.get("sequence_no") or seq),
        "status": raw_status,
        "provider": str(run.get("provider") or run.get("model_provider") or "local_free"),
        "model_id": str(run.get("model_id") or "local_v1"),
        "prompt_version": str(run.get("prompt_version") or "v1"),
        "input_tokens": int(run.get("input_tokens") or usage.get("input_tokens") or 0),
        "output_tokens": int(run.get("output_tokens") or usage.get("output_tokens") or 0),
        "latency_ms": int(run.get("latency_ms") or 0),
        "estimated_cost_usd": str(
            run.get("estimated_cost_usd") or run.get("estimated_cost") or "0.000000"
        ),
        "fallback_used": bool(run.get("fallback_used", False)),
        "error_code": run.get("error_code"),
    }


async def _invoke_workflow(
    *,
    job_id: str,
    user_id: str,
    raw_text: str,
    currency: str,
    existing_transactions: list[dict[str, Any]],
    budgets: list[dict[str, Any]],
    goals: list[dict[str, Any]],
    period_start: str | None,
    period_end: str | None,
    clarification_answers: dict[str, str] | None = None,
    clarification_round: int = 0,
    previous_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    module = importlib.import_module("app.workflows.runner")
    runner = module.execute_analysis_workflow
    sig = inspect.signature(runner)
    candidate_kwargs: dict[str, Any] = {
        "job_id": job_id,
        "user_id": user_id,
        "raw_text": raw_text,
        "input_text": raw_text,
        "currency": currency,
        "existing_transactions": existing_transactions,
        "transactions": existing_transactions,
        "budgets": budgets,
        "goals": goals,
        "period_start": period_start,
        "period_end": period_end,
        "clarification_answers": clarification_answers,
        "clarification_round": clarification_round,
        "previous_metrics": previous_metrics,
    }
    accepted = (
        candidate_kwargs
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        else {k: v for k, v in candidate_kwargs.items() if k in sig.parameters}
    )
    output = runner(**accepted)
    if inspect.isawaitable(output):
        output = await output
    plain = _to_plain(output)
    return plain if isinstance(plain, dict) else {}


def _persist_workflow_result(
    store: SQLiteStore,
    user_id: str,
    job_id: str,
    currency: str,
    wf_out: dict[str, Any],
) -> str:
    final_status = _map_job_status(wf_out.get("status"))
    now_iso = datetime.now(UTC).isoformat()

    agent_runs_raw = wf_out.get("agent_runs") or []
    mapped_runs = [
        _map_agent_run(r, idx) for idx, r in enumerate(agent_runs_raw, start=1) if r is not None
    ]
    mapped_runs = [r for r in mapped_runs if r]

    total_tokens = sum(r["input_tokens"] + r["output_tokens"] for r in mapped_runs)
    total_cost = sum(
        (Decimal(str(r["estimated_cost_usd"])) for r in mapped_runs),
        start=Decimal("0"),
    )
    provider_used = (
        mapped_runs[0]["provider"]
        if mapped_runs
        else str(wf_out.get("provider_used") or "local_free")
    )

    # Extraction / pending items for explicit user approval
    extraction = _as_dict(wf_out.get("extraction"))
    pending_items = list(
        wf_out.get("pending_extractions")
        or wf_out.get("extracted_items")
        or extraction.get("items")
        or []
    )
    clarification_questions = list(
        wf_out.get("clarification_questions") or extraction.get("clarification_questions") or []
    )

    if final_status == "needs_input":
        store.update_analysis_job(
            user_id,
            job_id,
            {
                "status": "needs_input",
                "clarification_questions": clarification_questions,
                "pending_extractions": pending_items,
                "provider_used": provider_used,
                "total_tokens": total_tokens,
                "estimated_cost_usd": total_cost,
            },
        )
        store.save_analysis_output(user_id, job_id, agent_runs=mapped_runs)
        return "needs_input"

    if final_status == "failed":
        err = _as_dict(wf_out.get("error"))
        store.update_analysis_job(
            user_id,
            job_id,
            {
                "status": "failed",
                "error_code": str(err.get("code") or wf_out.get("error_code") or "WORKFLOW_FAILED"),
                "error_message": str(
                    err.get("message")
                    or wf_out.get("error_message")
                    or "Analiz iş akışı tamamlanamadı."
                )[:400],
                "provider_used": provider_used,
                "total_tokens": total_tokens,
                "estimated_cost_usd": total_cost,
                "completed_at": now_iso,
            },
        )
        store.save_analysis_output(user_id, job_id, agent_runs=mapped_runs)
        return "failed"

    metrics = wf_out.get("metrics") or wf_out.get("finance_metrics") or {}
    analysis_block = _as_dict(wf_out.get("analysis"))
    risk_block = _as_dict(wf_out.get("risk"))
    savings_block = _as_dict(wf_out.get("savings"))
    critic_block = _as_dict(wf_out.get("critic")) or _as_dict(wf_out.get("quality"))
    report_block = _as_dict(wf_out.get("report")) or _as_dict(wf_out.get("report_narrative"))

    summary_tr = str(
        wf_out.get("summary_tr")
        or report_block.get("executive_summary")
        or analysis_block.get("period_comparison_note_tr")
        or "Finansal analiz tamamlandı."
    )
    key_findings = list(
        wf_out.get("key_findings")
        or wf_out.get("insights")
        or analysis_block.get("insights")
        or []
    )
    risks = list(wf_out.get("risks") or risk_block.get("risks") or [])
    raw_recs = list(wf_out.get("recommendations") or savings_block.get("recommendations") or [])
    mapped_recs = [_map_recommendation(r, currency) for r in raw_recs if r is not None]
    mapped_recs = [r for r in mapped_recs if r]

    narrative = wf_out.get("report_narrative_tr") or report_block.get("executive_summary")
    if not narrative and report_block:
        parts: list[str] = []
        if report_block.get("executive_summary"):
            parts.append(str(report_block["executive_summary"]))
        highlights = report_block.get("highlights")
        if isinstance(highlights, list) and highlights:
            parts.extend(str(h) for h in highlights)
        if parts:
            narrative = "\n".join(parts)

    critic_status = _map_critic_status(
        critic_block.get("critic_status")
        or critic_block.get("status")
        or wf_out.get("critic_status")
    )
    critic_notes = list(critic_block.get("issues") or wf_out.get("critic_notes") or [])
    needs_review = bool(
        critic_block.get("needs_user_review")
        if "needs_user_review" in critic_block
        else wf_out.get("needs_user_review", False)
    )
    has_prev = (
        bool(metrics.get("has_previous_period", False)) if isinstance(metrics, dict) else False
    )

    store.save_analysis_output(
        user_id,
        job_id,
        result={
            "metrics_json": metrics if isinstance(metrics, dict) else {},
            "summary_tr": summary_tr,
            "key_findings_json": key_findings,
            "risks_json": risks,
            "report_narrative_tr": narrative,
            "critic_status": critic_status,
            "critic_notes_json": critic_notes,
            "needs_user_review": needs_review,
            "has_previous_period": has_prev,
            "ai_generated": True,
            "schema_version": "1.0",
        },
        recommendations=mapped_recs,
        agent_runs=mapped_runs,
    )
    store.update_analysis_job(
        user_id,
        job_id,
        {
            "status": "completed",
            "clarification_questions": [],
            "pending_extractions": pending_items,
            "provider_used": provider_used,
            "total_tokens": total_tokens,
            "estimated_cost_usd": total_cost,
            "completed_at": now_iso,
        },
    )
    return "completed"


@router.get("", response_model=list[AnalysisDetailResponse])
def list_analyses(
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> list[AnalysisDetailResponse]:
    user_id = str(claims.user_id)
    jobs = store.list_analysis_jobs(user_id, limit=30)
    details: list[AnalysisDetailResponse] = []
    for job in jobs:
        detail = store.get_analysis_job_detail(user_id, str(job["id"]))
        if detail is not None:
            details.append(AnalysisDetailResponse.model_validate(detail))
    return details


@router.post("", response_model=AnalysisCreateResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_analysis(
    payload: AnalysisCreateRequest,
    request: Request,
    claims: TokenClaims = Depends(get_current_claims),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore = Depends(get_store),
) -> AnalysisCreateResponse:
    user_id = str(claims.user_id)
    check_rate_limit(
        request,
        bucket="analysis",
        limit=settings.rate_limit_analysis_per_minute,
        subject=user_id,
    )

    currency = normalize_currency(payload.currency)
    if len(payload.input_text) > settings.analysis_max_input_chars:
        raise ValidationAppError(
            f"Metin en fazla {settings.analysis_max_input_chars} karakter olabilir.",
            code="INPUT_TOO_LONG",
        )

    # Redact PII immediately; never persist raw_text in database
    redacted_text = redact_pii(payload.input_text.strip())
    input_hash = (
        hashlib.sha256(redacted_text.encode("utf-8")).hexdigest() if redacted_text else None
    )

    period_start = payload.period_start.isoformat() if payload.period_start else None
    period_end = payload.period_end.isoformat() if payload.period_end else None

    job, created_new = store.create_analysis_job(
        user_id,
        {
            "input_mode": payload.input_mode,
            "currency": currency,
            "period_start": period_start,
            "period_end": period_end,
            "redacted_input_hash": input_hash,
            "idempotency_key": payload.idempotency_key,
        },
    )
    job_id = str(job["id"])
    if not created_new:
        return AnalysisCreateResponse(
            job_id=job_id,
            status=job["status"],
            message="Mevcut analiz işi döndürüldü.",
        )

    store.update_analysis_job(user_id, job_id, {"status": "running"})

    existing_txs: list[dict[str, Any]] = []
    if payload.include_existing_transactions:
        existing_txs, _ = store.list_transactions(
            user_id,
            start_date=period_start,
            end_date=period_end,
            currency=currency,
            limit=5000,
            offset=0,
        )
    budgets = store.list_budgets(user_id, currency=currency)
    goals = store.list_goals(user_id, currency=currency)

    try:
        wf_out = await _invoke_workflow(
            job_id=job_id,
            user_id=user_id,
            raw_text=redacted_text,
            currency=currency,
            existing_transactions=existing_txs,
            budgets=budgets,
            goals=goals,
            period_start=period_start,
            period_end=period_end,
        )
        final_status = _persist_workflow_result(store, user_id, job_id, currency, wf_out)
    except Exception as exc:
        logger.error(
            "analysis_workflow_failed",
            extra={"extra_fields": {"job_id": job_id, "error_type": type(exc).__name__}},
        )
        store.update_analysis_job(
            user_id,
            job_id,
            {
                "status": "failed",
                "error_code": "WORKFLOW_EXECUTION_ERROR",
                "error_message": "Analiz iş akışı şu anda tamamlanamadı. Lütfen tekrar deneyin.",
                "completed_at": datetime.now(UTC).isoformat(),
            },
        )
        final_status = "failed"

    store.log_audit_event(
        user_id,
        "analysis.created",
        entity_type="analysis_job",
        entity_id=job_id,
        metadata={"status": final_status, "currency": currency},
    )
    return AnalysisCreateResponse(
        job_id=job_id,
        status=final_status,
        message=(
            "Ek bilgi gerekiyor."
            if final_status == "needs_input"
            else "Analiz tamamlandı."
            if final_status == "completed"
            else "Analiz başarısız oldu."
        ),
    )


@router.get("/{job_id}", response_model=AnalysisDetailResponse)
def get_analysis(
    job_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> AnalysisDetailResponse:
    detail = store.get_analysis_job_detail(str(claims.user_id), job_id)
    if detail is None:
        raise NotFoundError("Analiz kaydı bulunamadı.")
    return AnalysisDetailResponse.model_validate(detail)


@router.post("/{job_id}/clarifications", response_model=AnalysisCreateResponse)
async def submit_clarifications(
    job_id: str,
    payload: ClarificationSubmitRequest,
    claims: TokenClaims = Depends(get_current_claims),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore = Depends(get_store),
) -> AnalysisCreateResponse:
    user_id = str(claims.user_id)
    detail = store.get_analysis_job_detail(user_id, job_id)
    if detail is None:
        raise NotFoundError("Analiz kaydı bulunamadı.")
    if detail["status"] != "needs_input":
        raise ConflictError(
            "Bu analiz işi şu anda ek bilgi beklemiyor.",
            code="ANALYSIS_NOT_WAITING_INPUT",
        )
    next_round = int(detail["clarification_round"]) + 1
    if next_round > settings.agent_max_clarification_rounds:
        raise ConflictError(
            "Maksimum netleştirme turu sayısına ulaşıldı.",
            code="MAX_CLARIFICATION_ROUNDS",
        )

    redacted_answers = {str(k): redact_pii(str(v)) for k, v in payload.answers.items()}
    currency = normalize_currency(str(detail["currency"]))
    existing_txs, _ = store.list_transactions(
        user_id,
        start_date=detail.get("period_start"),
        end_date=detail.get("period_end"),
        currency=currency,
        limit=5000,
        offset=0,
    )
    budgets = store.list_budgets(user_id, currency=currency)
    goals = store.list_goals(user_id, currency=currency)

    store.update_analysis_job(
        user_id,
        job_id,
        {"status": "running", "clarification_round": next_round},
    )

    # Reconstruct concise redacted clarification text without storing raw text in DB
    answer_text = "\n".join(f"{k}: {v}" for k, v in redacted_answers.items())
    try:
        wf_out = await _invoke_workflow(
            job_id=job_id,
            user_id=user_id,
            raw_text=answer_text,
            currency=currency,
            existing_transactions=existing_txs,
            budgets=budgets,
            goals=goals,
            period_start=detail.get("period_start"),
            period_end=detail.get("period_end"),
            clarification_answers=redacted_answers,
            clarification_round=next_round,
        )
        final_status = _persist_workflow_result(store, user_id, job_id, currency, wf_out)
    except Exception as exc:
        logger.error(
            "analysis_clarification_failed",
            extra={"extra_fields": {"job_id": job_id, "error_type": type(exc).__name__}},
        )
        store.update_analysis_job(
            user_id,
            job_id,
            {
                "status": "failed",
                "error_code": "WORKFLOW_RESUME_ERROR",
                "error_message": "Netleştirme yanıtı işlenemedi.",
                "completed_at": datetime.now(UTC).isoformat(),
            },
        )
        final_status = "failed"

    return AnalysisCreateResponse(
        job_id=job_id,
        status=final_status,
        message="Netleştirme yanıtı işlendi.",
    )


@router.post("/{job_id}/commit", response_model=AnalysisCommitResponse)
def commit_analysis_items(
    job_id: str,
    payload: AnalysisCommitRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> AnalysisCommitResponse:
    user_id = str(claims.user_id)
    detail = store.get_analysis_job_detail(user_id, job_id)
    if detail is None:
        raise NotFoundError("Analiz kaydı bulunamadı.")

    tx_ids: list[str] = []
    if payload.items:
        for idx, item in enumerate(payload.items):
            created = store.create_transaction(
                user_id,
                {
                    "type": item.type,
                    "amount_minor": item.amount_minor,
                    "currency": normalize_currency(item.currency),
                    "occurred_on": item.occurred_on.isoformat(),
                    "description": item.description,
                    "category_slug": item.category_slug,
                    "merchant": item.merchant,
                    "source": "ai_extracted",
                    "analysis_job_id": job_id,
                    "idempotency_key": f"analysis_{job_id}_commit_{idx}",
                },
            )
            tx_ids.append(str(created["id"]))
    elif payload.approve_all_pending:
        pending = list(detail.get("pending_extractions") or [])
        today_iso = date.today().isoformat()
        for idx, raw_item in enumerate(pending):
            if not isinstance(raw_item, dict):
                continue
            amount = raw_item.get("amount_minor")
            tx_type = str(raw_item.get("type") or "")
            if (
                not isinstance(amount, int)
                or amount <= 0
                or tx_type
                not in (
                    "income",
                    "expense",
                    "debt_payment",
                    "saving",
                )
            ):
                continue
            created = store.create_transaction(
                user_id,
                {
                    "type": tx_type,
                    "amount_minor": amount,
                    "currency": normalize_currency(
                        str(raw_item.get("currency") or detail["currency"])
                    ),
                    "occurred_on": str(
                        raw_item.get("occurred_date") or raw_item.get("occurred_on") or today_iso
                    ),
                    "description": str(raw_item.get("description") or "AI Çıkarımlı İşlem")[:300],
                    "category_slug": str(raw_item.get("category_slug") or "diger"),
                    "source": "ai_extracted",
                    "analysis_job_id": job_id,
                    "idempotency_key": f"analysis_{job_id}_pending_{idx}",
                },
            )
            tx_ids.append(str(created["id"]))

    if tx_ids:
        store.update_analysis_job(user_id, job_id, {"pending_extractions": []})
        store.log_audit_event(
            user_id,
            "analysis.committed",
            entity_type="analysis_job",
            entity_id=job_id,
            metadata={"committed_count": len(tx_ids)},
        )

    return AnalysisCommitResponse(
        job_id=job_id,
        committed_transactions=len(tx_ids),
        transaction_ids=tx_ids,
    )


@router.patch("/{job_id}/recommendations/{rec_id}")
def update_recommendation(
    job_id: str,
    rec_id: str,
    payload: RecommendationUpdateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> dict[str, Any]:
    updated = store.update_recommendation_status(
        str(claims.user_id),
        job_id,
        rec_id,
        payload.status,
    )
    if updated is None:
        raise NotFoundError("Öneri bulunamadı.")
    return updated


@router.post("/{job_id}/cancel", response_model=AnalysisCancelResponse)
def cancel_analysis(
    job_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> AnalysisCancelResponse:
    user_id = str(claims.user_id)
    detail = store.get_analysis_job_detail(user_id, job_id)
    if detail is None:
        raise NotFoundError("Analiz kaydı bulunamadı.")
    if detail["status"] in ("completed", "cancelled"):
        return AnalysisCancelResponse(job_id=job_id, status=detail["status"])
    store.update_analysis_job(
        user_id,
        job_id,
        {
            "status": "cancelled",
            "pending_extractions": [],
            "clarification_questions": [],
            "completed_at": datetime.now(UTC).isoformat(),
        },
    )
    return AnalysisCancelResponse(job_id=job_id, status="cancelled")
