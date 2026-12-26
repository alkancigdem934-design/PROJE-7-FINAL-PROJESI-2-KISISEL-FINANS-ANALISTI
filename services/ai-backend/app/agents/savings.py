"""Agent 5: Savings Coach Agent — produces empathetic, realistic, goal-linked savings steps."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.agents.spec import AgentSpec
from app.llm.router import LLMRouter
from app.prompts.manager import DEFAULT_PROMPT_MANAGER, PromptManager
from app.prompts.savings import SAVINGS_PROMPT
from app.schemas.agents import AgentRunRecord, SavingsOutput

SAVINGS_SPEC = AgentSpec(
    name="savings_coach_agent",
    purpose="Gerçekçi, yargılayıcı olmayan ve hedef bağlantılı tasarruf önerileri üretmek.",
    prompt_version=SAVINGS_PROMPT.version,
    model_profile="savings",
    timeout_s=40.0,
    max_retries=2,
    max_output_tokens=3584,
    thinking_effort="medium",
    safety_rules=(
        "Zorunlu kategoriler (saglik, konut_kira, cocuk_aile, faturalar) "
        "asla gereksiz etiketlenmez.",
        "Tahmini aylık tasarruf aralığı ilgili kategorinin gerçek harcamasını aşamaz.",
        "Yatırım ürünü, kredi veya vergi tavsiyesi verilmez.",
        "Yargılayıcı veya baskıcı dil kullanılmaz.",
    ),
)


async def run_savings_agent(
    *,
    metrics: dict[str, Any],
    extracted_goals: list[dict[str, Any]],
    goals: list[dict[str, Any]],
    risks: list[dict[str, Any]],
    critic_feedback: list[str] | None,
    router: LLMRouter,
    prompt_manager: PromptManager = DEFAULT_PROMPT_MANAGER,
) -> tuple[SavingsOutput, AgentRunRecord, Decimal]:
    """Execute Agent 5 strictly bounded by actual category spend and user goals."""
    payload: dict[str, Any] = {
        "metrics": metrics,
        "extracted_goals": extracted_goals,
        "goals": goals,
        "risks": risks,
        "critic_feedback": critic_feedback or [],
    }
    repair_note = "\n".join(critic_feedback) if critic_feedback else None
    rendered = prompt_manager.render(
        "savings",
        variables=payload,
        repair_feedback=repair_note,
    )
    return await router.invoke_structured(
        agent_name="savings",
        system_prompt=rendered.system_prompt,
        user_prompt=rendered.user_prompt,
        prompt_version=rendered.prompt_version,
        input_hash=rendered.input_hash,
        response_model=SavingsOutput,
        payload=payload,
        timeout_s=SAVINGS_SPEC.timeout_s,
        max_retries=SAVINGS_SPEC.max_retries,
        max_output_tokens=SAVINGS_SPEC.max_output_tokens,
        thinking_effort=SAVINGS_SPEC.thinking_effort,
    )
