"""Agent 3: Financial Analysis Agent — interprets verified Finance Engine metrics only."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.agents.spec import AgentSpec
from app.llm.router import LLMRouter
from app.prompts.analysis import ANALYSIS_PROMPT
from app.prompts.manager import DEFAULT_PROMPT_MANAGER, PromptManager
from app.schemas.agents import AgentRunRecord, AnalysisOutput

ANALYSIS_SPEC = AgentSpec(
    name="financial_analysis_agent",
    purpose="Deterministik Finance Engine metriklerinden kanıtlı içgörüler üretmek.",
    prompt_version=ANALYSIS_PROMPT.version,
    model_profile="analysis",
    timeout_s=30.0,
    max_retries=2,
    max_output_tokens=3072,
    thinking_effort="medium",
    safety_rules=(
        "Hiçbir finansal toplam veya oran LLM tarafından yeniden hesaplanmaz.",
        "has_previous_period=false iken trend veya artış/azalış iddiası üretilmez.",
        "Her içgörü geçerli metric_refs ile desteklenir; gözlem ve yorum ayrılır.",
    ),
)


async def run_analysis_agent(
    *,
    metrics: dict[str, Any],
    extracted_items: list[dict[str, Any]],
    goals: list[dict[str, Any]],
    critic_feedback: list[str] | None,
    router: LLMRouter,
    prompt_manager: PromptManager = DEFAULT_PROMPT_MANAGER,
) -> tuple[AnalysisOutput, AgentRunRecord, Decimal]:
    """Execute Agent 3 strictly grounded in FinanceMetrics."""
    payload: dict[str, Any] = {
        "metrics": metrics,
        "extracted_items": extracted_items,
        "goals": goals,
        "critic_feedback": critic_feedback or [],
    }
    repair_note = "\n".join(critic_feedback) if critic_feedback else None
    rendered = prompt_manager.render(
        "analysis",
        variables=payload,
        repair_feedback=repair_note,
    )
    return await router.invoke_structured(
        agent_name="analysis",
        system_prompt=rendered.system_prompt,
        user_prompt=rendered.user_prompt,
        prompt_version=rendered.prompt_version,
        input_hash=rendered.input_hash,
        response_model=AnalysisOutput,
        payload=payload,
        timeout_s=ANALYSIS_SPEC.timeout_s,
        max_retries=ANALYSIS_SPEC.max_retries,
        max_output_tokens=ANALYSIS_SPEC.max_output_tokens,
        thinking_effort=ANALYSIS_SPEC.thinking_effort,
    )
