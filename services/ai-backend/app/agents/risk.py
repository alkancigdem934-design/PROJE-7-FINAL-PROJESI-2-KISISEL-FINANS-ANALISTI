"""Agent 4: Risk & Anomaly Agent — identifies evidence-backed risk flags."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.agents.spec import AgentSpec
from app.llm.router import LLMRouter
from app.prompts.manager import DEFAULT_PROMPT_MANAGER, PromptManager
from app.prompts.risk import RISK_PROMPT
from app.schemas.agents import AgentRunRecord, RiskOutput

RISK_SPEC = AgentSpec(
    name="risk_anomaly_agent",
    purpose="Hesaplanmış metrikler ve işlemlerde kanıta dayalı risk ve anomalileri saptamak.",
    prompt_version=RISK_PROMPT.version,
    model_profile="risk",
    timeout_s=30.0,
    max_retries=2,
    max_output_tokens=2560,
    thinking_effort="medium",
    safety_rules=(
        "Kanıtsız veya metrik dışı risk bayrağı üretilmez.",
        "Risk seviyeleri tanımlı eşiklerle uyumludur (info, low, medium, high).",
        "Aynı bulgu farklı başlıklarla tekrarlanmaz.",
    ),
)


async def run_risk_agent(
    *,
    metrics: dict[str, Any],
    extracted_items: list[dict[str, Any]],
    categorized_items: list[dict[str, Any]],
    critic_feedback: list[str] | None,
    router: LLMRouter,
    prompt_manager: PromptManager = DEFAULT_PROMPT_MANAGER,
) -> tuple[RiskOutput, AgentRunRecord, Decimal]:
    """Execute Agent 4 on verified FinanceMetrics and transaction metadata."""
    payload: dict[str, Any] = {
        "metrics": metrics,
        "extracted_items": extracted_items,
        "categorized_items": categorized_items,
        "critic_feedback": critic_feedback or [],
    }
    repair_note = "\n".join(critic_feedback) if critic_feedback else None
    rendered = prompt_manager.render(
        "risk",
        variables=payload,
        repair_feedback=repair_note,
    )
    return await router.invoke_structured(
        agent_name="risk",
        system_prompt=rendered.system_prompt,
        user_prompt=rendered.user_prompt,
        prompt_version=rendered.prompt_version,
        input_hash=rendered.input_hash,
        response_model=RiskOutput,
        payload=payload,
        timeout_s=RISK_SPEC.timeout_s,
        max_retries=RISK_SPEC.max_retries,
        max_output_tokens=RISK_SPEC.max_output_tokens,
        thinking_effort=RISK_SPEC.thinking_effort,
    )
