"""Immutable runtime AgentSpec definition shared across all 7 finance agents."""

from __future__ import annotations

from dataclasses import dataclass

from app.llm.protocol import ThinkingEffort
from app.schemas.agents import AgentProfile


@dataclass(frozen=True, slots=True)
class AgentSpec:
    """Formal specification for a specialized runtime agent."""

    name: str
    purpose: str
    prompt_version: str
    model_profile: AgentProfile
    timeout_s: float
    max_retries: int
    max_output_tokens: int
    thinking_effort: ThinkingEffort
    safety_rules: tuple[str, ...]
    allowed_tools: tuple[str, ...] = ()
