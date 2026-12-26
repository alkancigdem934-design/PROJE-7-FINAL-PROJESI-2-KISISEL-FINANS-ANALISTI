"""Real LangGraph 7-agent orchestration StateGraph with HITL pause, revision cap, and PII scrub."""

from __future__ import annotations

import time
from datetime import date
from decimal import Decimal
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.analysis import run_analysis_agent
from app.agents.categorization import run_categorization_agent
from app.agents.critic import run_critic_agent
from app.agents.extraction import run_extraction_agent
from app.agents.report import run_report_agent
from app.agents.risk import run_risk_agent
from app.agents.savings import run_savings_agent
from app.finance.metrics import compute_finance_metrics
from app.llm.protocol import LLMError
from app.llm.router import LLMRouter
from app.prompts.manager import DEFAULT_PROMPT_MANAGER, PromptManager
from app.schemas.agents import (
    DISCLAIMER_TR,
    ESSENTIAL_CATEGORY_SLUGS,
    AgentError,
    ReportNarrative,
)
from app.security.pii import redact_pii
from app.workflows.state import (
    HARD_COST_STOP_USD,
    MAX_CLARIFICATION_ROUNDS,
    MAX_INPUT_CHARS,
    MAX_JOB_LLM_CALLS,
    MAX_REVISIONS,
    AnalysisGraphState,
)

_STANDARD_CATEGORY_LABELS_TR: dict[str, str] = {
    "konut_kira": "Konut ve Kira",
    "faturalar": "Faturalar",
    "market_gida": "Market ve Gıda",
    "restoran_yemek": "Restoran ve Dışarıda Yemek",
    "ulasim": "Ulaşım",
    "saglik": "Sağlık",
    "egitim": "Eğitim",
    "cocuk_aile": "Çocuk ve Aile",
    "giyim_bakim": "Giyim ve Bakım",
    "eglence": "Eğlence ve Hobi",
    "abonelikler": "Abonelikler",
    "borc_kredi": "Borç ve Kredi",
    "tasarruf": "Tasarruf",
    "vergi_resmi": "Vergi ve Resmî Ödemeler",
    "diger": "Diğer",
}


def _step(
    step_id: str,
    label_tr: str,
    status: str,
    started: float,
) -> dict[str, Any]:
    return {
        "step": step_id,
        "label_tr": label_tr,
        "status": status,
        "latency_ms": max(0, int((time.perf_counter() - started) * 1000)),
    }


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _add_cost(current: str | None, delta: Decimal) -> str:
    base = Decimal(current or "0.000000")
    return f"{(base + delta):.6f}"


def _budget_allows_call(state: AnalysisGraphState) -> bool:
    calls = int(state.get("llm_call_count", 0))
    max_calls = int(state.get("max_llm_calls", MAX_JOB_LLM_CALLS))
    cost = Decimal(state.get("total_cost_usd", "0.000000"))
    hard_stop = Decimal(state.get("hard_cost_stop_usd", str(HARD_COST_STOP_USD)))
    return calls < max_calls and cost < hard_stop


def build_analysis_graph(
    *,
    router: LLMRouter | None = None,
    prompt_manager: PromptManager = DEFAULT_PROMPT_MANAGER,
    checkpointer: Any = None,
) -> Any:
    """Compile and return the 7-agent LangGraph StateGraph for financial analysis."""
    llm_router = router or LLMRouter()

    async def validate_input_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        raw_text = (state.get("raw_text") or "").strip()

        if len(raw_text) > MAX_INPUT_CHARS:
            err = AgentError(
                agent_name="validate_input",
                code="INPUT_TOO_LONG",
                message=f"Girdi metni maksimum {MAX_INPUT_CHARS} karakter sınırını aşıyor.",
                recoverable=False,
            )
            return {
                "status": "failed",
                "raw_text": None,
                "redacted_text": None,
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("validate_input", "Girdi doğrulama", "failed", started)],
            }

        redacted = redact_pii(raw_text)
        return {
            "redacted_text": redacted,
            "steps": [
                _step(
                    "validate_input",
                    "Girdi doğrulama ve gizlilik maskeleme",
                    "completed",
                    started,
                )
            ],
        }

    async def extract_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        if state.get("status") == "failed":
            return {"raw_text": None, "redacted_text": None}

        redacted_text = state.get("redacted_text") or ""
        try:
            extraction, run_record, cost = await run_extraction_agent(
                redacted_text=redacted_text,
                default_currency=state.get("currency", "TRY"),
                period_start=state.get("period_start", ""),
                period_end=state.get("period_end", ""),
                clarification_answers=state.get("clarification_answers") or [],
                clarification_rounds=int(state.get("clarification_rounds", 0)),
                router=llm_router,
                prompt_manager=prompt_manager,
            )
        except LLMError as exc:
            err = AgentError(
                agent_name="extraction",
                code=exc.code,
                message=exc.message,
                recoverable=exc.recoverable,
            )
            return {
                "status": "failed",
                "raw_text": None,
                "redacted_text": None,
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("extract", "Gelir ve gider çıkarımı", "failed", started)],
            }

        ext_dict = extraction.model_dump(mode="json")
        # Immediately scrub raw_text & redacted_text from graph state after extraction!
        return {
            "raw_text": None,
            "redacted_text": None,
            "extraction": ext_dict,
            "extracted_items": ext_dict["items"],
            "extracted_goals": ext_dict["goals"],
            "clarification_questions": ext_dict["clarification_questions"],
            "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
            "total_cost_usd": _add_cost(state.get("total_cost_usd"), cost),
            "agent_runs": [run_record.model_dump(mode="json")],
            "steps": [_step("extract", "Gelir ve gider çıkarımı", "completed", started)],
        }

    def route_after_extract(state: AnalysisGraphState) -> str:
        if state.get("status") == "failed":
            return "finalize"
        questions = list(state.get("clarification_questions") or [])
        required_questions = [q for q in questions if q.get("required", True)]
        rounds = int(state.get("clarification_rounds", 0))
        max_rounds = int(state.get("max_clarification_rounds", MAX_CLARIFICATION_ROUNDS))
        items = list(state.get("extracted_items") or [])

        if required_questions and rounds < max_rounds:
            return "clarification_pause"
        if not items and questions:
            return "clarification_pause"
        return "categorize"

    async def clarification_pause_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        return {
            "status": "needs_input",
            "raw_text": None,
            "redacted_text": None,
            "steps": [
                _step("clarification", "Kullanıcı netleştirmesi bekleniyor", "waiting", started)
            ],
        }

    async def categorize_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        items = list(state.get("extracted_items") or [])
        categories = list(state.get("categories") or [])

        if not items:
            return {
                "categorization": {"categorized_items": [], "unmapped_count": 0},
                "categorized_items": [],
                "steps": [_step("categorize", "Kategori sınıflandırması", "skipped", started)],
            }

        try:
            cat_out, run_record, cost = await run_categorization_agent(
                extracted_items=items,
                categories=categories,
                router=llm_router,
                prompt_manager=prompt_manager,
            )
        except LLMError as exc:
            err = AgentError(
                agent_name="categorization",
                code=exc.code,
                message=exc.message,
                recoverable=exc.recoverable,
            )
            return {
                "status": "failed",
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("categorize", "Kategori sınıflandırması", "failed", started)],
            }

        cat_dict = cat_out.model_dump(mode="json")
        by_id = {c["item_id"]: c for c in cat_dict["categorized_items"]}
        cat_meta_by_slug = {
            str(c.get("slug", "")).strip(): c for c in categories if c.get("slug")
        }

        enriched_items: list[dict[str, Any]] = []
        any_review = bool(state.get("needs_user_review", False))
        for it in items:
            item_id = str(it.get("item_id", ""))
            assigned = by_id.get(item_id, {})
            slug = str(assigned.get("category_slug") or "diger")
            meta = cat_meta_by_slug.get(slug, {})
            name_tr = str(
                meta.get("name_tr")
                or _STANDARD_CATEGORY_LABELS_TR.get(slug)
                or slug
            )
            is_essential = bool(meta.get("is_essential", slug in ESSENTIAL_CATEGORY_SLUGS))
            needs_review = bool(assigned.get("needs_user_review", False))
            if needs_review:
                any_review = True
            enriched_items.append(
                {
                    **it,
                    "id": item_id,
                    "category_slug": slug,
                    "category_name_tr": name_tr,
                    "is_essential": is_essential,
                    "category_confidence": str(assigned.get("confidence", "0.50")),
                    "category_rationale_tr": str(assigned.get("rationale_tr", "")),
                    "needs_user_review": needs_review,
                }
            )

        return {
            "categorization": cat_dict,
            "extracted_items": enriched_items,
            "categorized_items": cat_dict["categorized_items"],
            "needs_user_review": any_review,
            "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
            "total_cost_usd": _add_cost(state.get("total_cost_usd"), cost),
            "agent_runs": [run_record.model_dump(mode="json")],
            "steps": [_step("categorize", "Kategori sınıflandırması", "completed", started)],
        }

    async def finance_engine_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        target_currency = str(state.get("currency", "TRY")).upper()
        items = list(state.get("extracted_items") or [])
        budgets = list(state.get("budgets") or [])
        db_goals = list(state.get("goals") or [])
        extracted_goals = list(state.get("extracted_goals") or [])

        # Separate same-currency vs foreign-currency items so Finance Engine never mixes currencies
        eligible_items: list[dict[str, Any]] = []
        foreign_excluded_ids: list[str] = []
        for item in items:
            item_cur = str(item.get("currency") or target_currency).upper()
            if item_cur != target_currency:
                foreign_excluded_ids.append(str(item.get("item_id") or item.get("id") or ""))
                continue
            eligible_items.append({**item, "currency": target_currency})

        eligible_budgets = [
            b for b in budgets if str(b.get("currency", target_currency)).upper() == target_currency
        ]

        # Combine DB goals with newly extracted goals for deterministic projection
        combined_goals: list[dict[str, Any]] = [
            g
            for g in db_goals
            if str(g.get("currency", target_currency)).upper() == target_currency
        ]
        for eg in extracted_goals:
            if str(eg.get("currency", target_currency)).upper() != target_currency:
                continue
            combined_goals.append(
                {
                    "id": eg.get("goal_id"),
                    "name": eg.get("title", "Tasarruf hedefi"),
                    "target_minor": int(eg.get("target_amount_minor", 0) or 0),
                    "current_minor": 0,
                    "currency": target_currency,
                    "target_date": eg.get("target_date"),
                }
            )

        metrics = compute_finance_metrics(
            eligible_items,
            currency=target_currency,
            budgets=eligible_budgets or None,
            goals=combined_goals or None,
            previous_metrics=state.get("previous_metrics"),
            period_start=_parse_iso_date(state.get("period_start")),
            period_end=_parse_iso_date(state.get("period_end")),
        )

        if foreign_excluded_ids:
            existing_excluded = list(metrics.get("excluded_item_ids") or [])
            metrics["excluded_item_ids"] = [*existing_excluded, *foreign_excluded_ids]

        return {
            "metrics": metrics,
            "steps": [
                _step(
                    "finance_engine",
                    "Deterministik finans hesaplaması",
                    "completed",
                    started,
                )
            ],
        }

    async def analysis_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        if not _budget_allows_call(state):
            return {
                "needs_user_review": True,
                "steps": [_step("analysis", "Finansal analiz", "skipped", started)],
            }
        try:
            out, run_record, cost = await run_analysis_agent(
                metrics=dict(state.get("metrics") or {}),
                extracted_items=list(state.get("extracted_items") or []),
                goals=[*list(state.get("extracted_goals") or []), *list(state.get("goals") or [])],
                critic_feedback=state.get("critic_feedback"),
                router=llm_router,
                prompt_manager=prompt_manager,
            )
        except LLMError as exc:
            err = AgentError(
                agent_name="analysis",
                code=exc.code,
                message=exc.message,
                recoverable=exc.recoverable,
            )
            return {
                "status": "failed",
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("analysis", "Finansal analiz", "failed", started)],
            }

        return {
            "analysis": out.model_dump(mode="json"),
            "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
            "total_cost_usd": _add_cost(state.get("total_cost_usd"), cost),
            "agent_runs": [run_record.model_dump(mode="json")],
            "steps": [_step("analysis", "Finansal içgörü analizi", "completed", started)],
        }

    async def risk_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        if state.get("status") == "failed" or not _budget_allows_call(state):
            return {
                "needs_user_review": state.get("status") != "failed",
                "steps": [_step("risk", "Risk ve anomali tespiti", "skipped", started)],
            }
        try:
            out, run_record, cost = await run_risk_agent(
                metrics=dict(state.get("metrics") or {}),
                extracted_items=list(state.get("extracted_items") or []),
                categorized_items=list(state.get("categorized_items") or []),
                critic_feedback=state.get("critic_feedback"),
                router=llm_router,
                prompt_manager=prompt_manager,
            )
        except LLMError as exc:
            err = AgentError(
                agent_name="risk",
                code=exc.code,
                message=exc.message,
                recoverable=exc.recoverable,
            )
            return {
                "status": "failed",
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("risk", "Risk ve anomali tespiti", "failed", started)],
            }

        return {
            "risk": out.model_dump(mode="json"),
            "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
            "total_cost_usd": _add_cost(state.get("total_cost_usd"), cost),
            "agent_runs": [run_record.model_dump(mode="json")],
            "steps": [_step("risk", "Risk ve anomali tespiti", "completed", started)],
        }

    async def savings_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        if state.get("status") == "failed" or not _budget_allows_call(state):
            return {
                "needs_user_review": state.get("status") != "failed",
                "steps": [_step("savings", "Tasarruf önerileri", "skipped", started)],
            }
        risk_dict = dict(state.get("risk") or {})
        try:
            out, run_record, cost = await run_savings_agent(
                metrics=dict(state.get("metrics") or {}),
                extracted_goals=list(state.get("extracted_goals") or []),
                goals=list(state.get("goals") or []),
                risks=list(risk_dict.get("risks") or []),
                critic_feedback=state.get("critic_feedback"),
                router=llm_router,
                prompt_manager=prompt_manager,
            )
        except LLMError as exc:
            err = AgentError(
                agent_name="savings",
                code=exc.code,
                message=exc.message,
                recoverable=exc.recoverable,
            )
            return {
                "status": "failed",
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("savings", "Tasarruf önerileri", "failed", started)],
            }

        return {
            "savings": out.model_dump(mode="json"),
            "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
            "total_cost_usd": _add_cost(state.get("total_cost_usd"), cost),
            "agent_runs": [run_record.model_dump(mode="json")],
            "steps": [_step("savings", "Tasarruf koçu önerileri", "completed", started)],
        }

    async def critic_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        if state.get("status") == "failed":
            return {"steps": [_step("critic", "Kalite ve güvenlik denetimi", "skipped", started)]}

        if not _budget_allows_call(state):
            return {
                "critic": {
                    "status": "needs_user_clarification",
                    "needs_user_review": True,
                    "issues": [],
                    "revision_targets": [],
                    "summary_tr": "Çağrı/bütçe limiti nedeniyle kullanıcı incelemesi önerildi.",
                },
                "needs_user_review": True,
                "steps": [_step("critic", "Kalite ve güvenlik denetimi", "skipped", started)],
            }

        try:
            out, run_record, cost = await run_critic_agent(
                metrics=dict(state.get("metrics") or {}),
                analysis=dict(state.get("analysis") or {}),
                risk=dict(state.get("risk") or {}),
                savings=dict(state.get("savings") or {}),
                router=llm_router,
                prompt_manager=prompt_manager,
            )
        except LLMError as exc:
            err = AgentError(
                agent_name="critic",
                code=exc.code,
                message=exc.message,
                recoverable=exc.recoverable,
            )
            return {
                "status": "failed",
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("critic", "Kalite ve güvenlik denetimi", "failed", started)],
            }

        critic_dict = out.model_dump(mode="json")
        needs_review = bool(state.get("needs_user_review", False)) or bool(out.needs_user_review)
        return {
            "critic": critic_dict,
            "needs_user_review": needs_review,
            "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
            "total_cost_usd": _add_cost(state.get("total_cost_usd"), cost),
            "agent_runs": [run_record.model_dump(mode="json")],
            "steps": [_step("critic", "Kalite ve güvenlik denetimi", "completed", started)],
        }

    def route_after_critic(state: AnalysisGraphState) -> str:
        if state.get("status") == "failed":
            return "finalize"
        critic = dict(state.get("critic") or {})
        rev_count = int(state.get("revision_count", 0))
        max_revs = int(state.get("max_revisions", MAX_REVISIONS))
        if (
            critic.get("status") == "needs_revision"
            and rev_count < max_revs
            and _budget_allows_call(state)
        ):
            return "revise"
        return "report"

    async def revise_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        critic = dict(state.get("critic") or {})
        targets = list(critic.get("revision_targets") or [])
        if not targets:
            targets = ["savings"]

        feedback = [
            f"[{iss.get('agent_name')}:{iss.get('code')}] {iss.get('description_tr')}"
            for iss in (critic.get("issues") or [])
            if iss.get("severity") == "error"
        ]

        updates: dict[str, Any] = {
            "revision_count": int(state.get("revision_count", 0)) + 1,
            "critic_feedback": feedback,
        }
        new_runs: list[dict[str, Any]] = []
        calls = int(state.get("llm_call_count", 0))
        cost_str = state.get("total_cost_usd", "0.000000")
        max_calls = int(state.get("max_llm_calls", MAX_JOB_LLM_CALLS))

        for target in targets:
            if calls >= max_calls:
                break
            if target == "analysis":
                out_a, rec_a, c_a = await run_analysis_agent(
                    metrics=dict(state.get("metrics") or {}),
                    extracted_items=list(state.get("extracted_items") or []),
                    goals=[
                        *list(state.get("extracted_goals") or []),
                        *list(state.get("goals") or []),
                    ],
                    critic_feedback=feedback,
                    router=llm_router,
                    prompt_manager=prompt_manager,
                )
                updates["analysis"] = out_a.model_dump(mode="json")
                new_runs.append(rec_a.model_dump(mode="json"))
                calls += 1
                cost_str = _add_cost(cost_str, c_a)
            elif target == "risk":
                out_r, rec_r, c_r = await run_risk_agent(
                    metrics=dict(state.get("metrics") or {}),
                    extracted_items=list(state.get("extracted_items") or []),
                    categorized_items=list(state.get("categorized_items") or []),
                    critic_feedback=feedback,
                    router=llm_router,
                    prompt_manager=prompt_manager,
                )
                updates["risk"] = out_r.model_dump(mode="json")
                new_runs.append(rec_r.model_dump(mode="json"))
                calls += 1
                cost_str = _add_cost(cost_str, c_r)
            elif target == "savings":
                risk_dict = dict(updates.get("risk") or state.get("risk") or {})
                out_s, rec_s, c_s = await run_savings_agent(
                    metrics=dict(state.get("metrics") or {}),
                    extracted_goals=list(state.get("extracted_goals") or []),
                    goals=list(state.get("goals") or []),
                    risks=list(risk_dict.get("risks") or []),
                    critic_feedback=feedback,
                    router=llm_router,
                    prompt_manager=prompt_manager,
                )
                updates["savings"] = out_s.model_dump(mode="json")
                new_runs.append(rec_s.model_dump(mode="json"))
                calls += 1
                cost_str = _add_cost(cost_str, c_s)

        updates["llm_call_count"] = calls
        updates["total_cost_usd"] = cost_str
        updates["agent_runs"] = new_runs
        updates["steps"] = [_step("revise", "Kalite revizyonu", "completed", started)]
        return updates

    async def report_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        if state.get("status") == "failed":
            return {"steps": [_step("report", "Rapor anlatımı", "skipped", started)]}

        analysis = dict(state.get("analysis") or {})
        risk = dict(state.get("risk") or {})
        savings = dict(state.get("savings") or {})
        critic = dict(state.get("critic") or {})

        needs_review = bool(state.get("needs_user_review", False))
        if critic.get("status") != "approved":
            needs_review = True

        if not _budget_allows_call(state):
            fallback_report = ReportNarrative(
                executive_summary=(
                    "Finansal verileriniz deterministik motorla hesaplandı; bütçe/çağrı "
                    "limiti nedeniyle kısa standart özet oluşturuldu."
                ),
                highlights=[],
                next_steps=[
                    "Özet kartları ve kategori dağılımını inceleyerek bütçe "
                    "hedeflerinizi doğrulayın."
                ],
                disclaimer=DISCLAIMER_TR,
            )
            return {
                "report_narrative": fallback_report.model_dump(mode="json"),
                "needs_user_review": True,
                "steps": [_step("report", "Rapor anlatımı", "completed", started)],
            }

        try:
            narrative, run_record, cost = await run_report_agent(
                metrics=dict(state.get("metrics") or {}),
                insights=list(analysis.get("insights") or []),
                risks=list(risk.get("risks") or []),
                recommendations=list(savings.get("recommendations") or []),
                quality={
                    "critic_status": critic.get("status", "approved"),
                    "needs_user_review": needs_review,
                    "issues": list(critic.get("issues") or []),
                },
                router=llm_router,
                prompt_manager=prompt_manager,
            )
        except LLMError as exc:
            err = AgentError(
                agent_name="report",
                code=exc.code,
                message=exc.message,
                recoverable=exc.recoverable,
            )
            return {
                "status": "failed",
                "errors": [err.model_dump(mode="json")],
                "steps": [_step("report", "Rapor anlatımı", "failed", started)],
            }

        return {
            "report_narrative": narrative.model_dump(mode="json"),
            "needs_user_review": needs_review,
            "llm_call_count": int(state.get("llm_call_count", 0)) + 1,
            "total_cost_usd": _add_cost(state.get("total_cost_usd"), cost),
            "agent_runs": [run_record.model_dump(mode="json")],
            "steps": [_step("report", "Rapor anlatımı", "completed", started)],
        }

    async def finalize_node(state: AnalysisGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        current_status = state.get("status")
        final_status = (
            current_status if current_status in {"needs_input", "failed"} else "completed"
        )
        return {
            "status": final_status,
            "raw_text": None,
            "redacted_text": None,
            "steps": [_step("finalize", "Analiz sonuçlandırıldı", "completed", started)],
        }

    graph = StateGraph(AnalysisGraphState)
    graph.add_node("validate_input", validate_input_node)
    graph.add_node("extract", extract_node)
    graph.add_node("clarification_pause", clarification_pause_node)
    graph.add_node("categorize", categorize_node)
    graph.add_node("finance_engine", finance_engine_node)
    graph.add_node("analysis", analysis_node)
    graph.add_node("risk", risk_node)
    graph.add_node("savings", savings_node)
    graph.add_node("critic", critic_node)
    graph.add_node("revise", revise_node)
    graph.add_node("report", report_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "validate_input")
    graph.add_edge("validate_input", "extract")
    graph.add_conditional_edges(
        "extract",
        route_after_extract,
        {
            "clarification_pause": "clarification_pause",
            "categorize": "categorize",
            "finalize": "finalize",
        },
    )
    graph.add_edge("clarification_pause", "finalize")
    graph.add_edge("categorize", "finance_engine")
    graph.add_edge("finance_engine", "analysis")
    graph.add_edge("analysis", "risk")
    graph.add_edge("risk", "savings")
    graph.add_edge("savings", "critic")
    graph.add_conditional_edges(
        "critic",
        route_after_critic,
        {
            "revise": "revise",
            "report": "report",
            "finalize": "finalize",
        },
    )
    graph.add_edge("revise", "critic")
    graph.add_edge("report", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile(checkpointer=checkpointer)
