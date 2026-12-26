"""Agent 2: Categorization Agent — maps extracted items to the 15 standard Turkish categories."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.agents.spec import AgentSpec
from app.llm.router import LLMRouter
from app.prompts.categorization import CATEGORIZATION_PROMPT
from app.prompts.manager import DEFAULT_PROMPT_MANAGER, PromptManager
from app.schemas.agents import AgentRunRecord, CategorizationOutput

CATEGORIZATION_SPEC = AgentSpec(
    name="categorization_agent",
    purpose="İşlemleri standart 15 kategori sözlüğüne ayırmak ve güven puanı üretmek.",
    prompt_version=CATEGORIZATION_PROMPT.version,
    model_profile="categorization",
    timeout_s=15.0,
    max_retries=2,
    max_output_tokens=1536,
    thinking_effort="low",
    safety_rules=(
        "İşlem açıklaması değiştirilmez.",
        "Belirsiz açıklamalar 'diger' kategorisine düşük güven ve kullanıcı incelemesiyle atanır.",
        "Kişisel değer yargısı üretilmez.",
    ),
)


async def run_categorization_agent(
    *,
    extracted_items: list[dict[str, Any]],
    categories: list[dict[str, Any]],
    router: LLMRouter,
    prompt_manager: PromptManager = DEFAULT_PROMPT_MANAGER,
) -> tuple[CategorizationOutput, AgentRunRecord, Decimal]:
    """Execute Agent 2 to classify extracted items into category slugs."""
    payload: dict[str, Any] = {
        "items": extracted_items,
        "categories": categories,
    }
    rendered = prompt_manager.render("categorization", variables=payload)
    return await router.invoke_structured(
        agent_name="categorization",
        system_prompt=rendered.system_prompt,
        user_prompt=rendered.user_prompt,
        prompt_version=rendered.prompt_version,
        input_hash=rendered.input_hash,
        response_model=CategorizationOutput,
        payload=payload,
        timeout_s=CATEGORIZATION_SPEC.timeout_s,
        max_retries=CATEGORIZATION_SPEC.max_retries,
        max_output_tokens=CATEGORIZATION_SPEC.max_output_tokens,
        thinking_effort=CATEGORIZATION_SPEC.thinking_effort,
    )
