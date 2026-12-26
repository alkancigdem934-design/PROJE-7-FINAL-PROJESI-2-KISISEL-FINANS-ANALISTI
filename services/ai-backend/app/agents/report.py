"""Agent 7: Report Narrative Agent — turns approved analysis artifacts into Turkish narrative."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.agents.spec import AgentSpec
from app.llm.router import LLMRouter
from app.prompts.manager import DEFAULT_PROMPT_MANAGER, PromptManager
from app.prompts.report import REPORT_PROMPT
from app.schemas.agents import DISCLAIMER_TR, AgentRunRecord, ReportNarrative

REPORT_SPEC = AgentSpec(
    name="report_narrative_agent",
    purpose="Onaylanmış metrik ve önerilerden özet, bulgu ve sonraki adım anlatımı üretmek.",
    prompt_version=REPORT_PROMPT.version,
    model_profile="report",
    timeout_s=30.0,
    max_retries=2,
    max_output_tokens=3072,
    thinking_effort="low",
    safety_rules=(
        "Yalnızca doğrulanmış Finance Engine rakamları kullanılır.",
        "Zorunlu finansal farkındalık uyarısı her raporda yer alır.",
        "Grafik ve tablolar deterministik kodla oluşturulur; LLM yalnızca anlatım üretir.",
    ),
)


async def run_report_agent(
    *,
    metrics: dict[str, Any],
    insights: list[dict[str, Any]],
    risks: list[dict[str, Any]],
    recommendations: list[dict[str, Any]],
    quality: dict[str, Any],
    router: LLMRouter,
    prompt_manager: PromptManager = DEFAULT_PROMPT_MANAGER,
) -> tuple[ReportNarrative, AgentRunRecord, Decimal]:
    """Execute Agent 7 to build concise Turkish report narrative."""
    payload: dict[str, Any] = {
        "metrics": metrics,
        "insights": insights,
        "risks": risks,
        "recommendations": recommendations,
        "quality": quality,
    }
    rendered = prompt_manager.render("report", variables=payload)
    narrative, run_record, cost = await router.invoke_structured(
        agent_name="report",
        system_prompt=rendered.system_prompt,
        user_prompt=rendered.user_prompt,
        prompt_version=rendered.prompt_version,
        input_hash=rendered.input_hash,
        response_model=ReportNarrative,
        payload=payload,
        timeout_s=REPORT_SPEC.timeout_s,
        max_retries=REPORT_SPEC.max_retries,
        max_output_tokens=REPORT_SPEC.max_output_tokens,
        thinking_effort=REPORT_SPEC.thinking_effort,
    )
    if narrative.disclaimer != DISCLAIMER_TR:
        narrative = narrative.model_copy(update={"disclaimer": DISCLAIMER_TR})
    return narrative, run_record, cost
