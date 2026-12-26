"""Provider router with env-driven model resolution, retry/backoff, repair, and cost tracking."""

from __future__ import annotations

import asyncio
import os
import secrets
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, TypeVar

from pydantic import BaseModel

from app.llm.anthropic_provider import AnthropicProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.local_free import LocalFreeProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from app.llm.protocol import (
    InvalidModelConfigError,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUpstreamError,
    StructuredOutputError,
    ThinkingEffort,
)
from app.schemas.agents import AgentProfile, AgentRunRecord, TokenUsage

T = TypeVar("T", bound=BaseModel)

ProviderName = Literal["local_free", "ollama", "gemini", "openai", "anthropic"]
SUPPORTED_PROVIDERS: frozenset[str] = frozenset(
    {"local_free", "ollama", "gemini", "openai", "anthropic"}
)

# Verified USD pricing per 1M tokens (input, output) per API_STRATEGY.md (Dec 26, 2026)
_MODEL_PRICING_PER_1M: dict[str, tuple[Decimal, Decimal]] = {
    # OpenAI
    "gpt-6-luna": (Decimal("0.10"), Decimal("0.50")),
    "gpt-6.1-terra": (Decimal("1.00"), Decimal("5.00")),
    "gpt-6.2-sol": (Decimal("2.00"), Decimal("10.00")),
    "gpt-6.3-astra": (Decimal("8.00"), Decimal("40.00")),
    # Anthropic
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
    "claude-sonnet-5-6": (Decimal("2.00"), Decimal("10.00")),
    "claude-opus-5-6": (Decimal("4.00"), Decimal("20.00")),
    # Google Gemini (budgeted at Jan 2027 standard tariff)
    "gemini-3.5-flash-lite": (Decimal("0.30"), Decimal("2.50")),
    "gemini-3.8-flash": (Decimal("1.50"), Decimal("7.50")),
    "gemini-helium": (Decimal("1.50"), Decimal("7.50")),
    "gemini-4-neon": (Decimal("3.00"), Decimal("15.00")),
    "gemini-4-carbon": (Decimal("4.00"), Decimal("20.00")),
}

_DEFAULT_MODELS: dict[ProviderName, dict[AgentProfile, str]] = {
    "local_free": {
        "extraction": "local-free-tr-v1",
        "categorization": "local-free-tr-v1",
        "analysis": "local-free-tr-v1",
        "risk": "local-free-tr-v1",
        "savings": "local-free-tr-v1",
        "critic": "local-free-tr-v1",
        "report": "local-free-tr-v1",
    },
    "ollama": {
        "extraction": "qwen2.5:7b",
        "categorization": "qwen2.5:7b",
        "analysis": "qwen2.5:7b",
        "risk": "qwen2.5:7b",
        "savings": "qwen2.5:7b",
        "critic": "qwen2.5:7b",
        "report": "qwen2.5:7b",
    },
    "gemini": {
        "extraction": "gemini-3.5-flash-lite",
        "categorization": "gemini-3.5-flash-lite",
        "analysis": "gemini-3.8-flash",
        "risk": "gemini-3.8-flash",
        "savings": "gemini-3.8-flash",
        "critic": "gemini-3.5-flash-lite",
        "report": "gemini-3.8-flash",
    },
    "openai": {
        "extraction": "gpt-6-luna",
        "categorization": "gpt-6-luna",
        "analysis": "gpt-6.2-sol",
        "risk": "gpt-6.2-sol",
        "savings": "gpt-6.2-sol",
        "critic": "gpt-6.1-terra",
        "report": "gpt-6.1-terra",
    },
    "anthropic": {
        "extraction": "claude-haiku-5-5",
        "categorization": "claude-haiku-5-5",
        "analysis": "claude-sonnet-5-6",
        "risk": "claude-sonnet-5-6",
        "savings": "claude-sonnet-5-6",
        "critic": "claude-haiku-5-5",
        "report": "claude-sonnet-5-6",
    },
}

_ENV_PREFIX: dict[ProviderName, str] = {
    "local_free": "LOCAL_FREE_MODEL",
    "ollama": "OLLAMA_MODEL",
    "gemini": "GEMINI_MODEL",
    "openai": "OPENAI_MODEL",
    "anthropic": "CLAUDE_MODEL",
}


def estimate_cost_usd(provider: str, model_id: str, usage: TokenUsage) -> Decimal:
    """Compute exact USD cost as Decimal (6 decimal places); zero for local_free and ollama."""
    if provider in {"local_free", "ollama"}:
        return Decimal("0.000000")
    rates = _MODEL_PRICING_PER_1M.get(model_id.strip().lower())
    if rates is None:
        return Decimal("0.000000")
    in_rate, out_rate = rates
    million = Decimal("1000000")
    in_cost = (Decimal(usage.input_tokens) / million) * in_rate
    out_cost = (Decimal(usage.output_tokens + usage.reasoning_tokens) / million) * out_rate
    return (in_cost + out_cost).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class RoutedCallResult:
    """Result bundle returning parsed structured object, AgentRunRecord, and cost."""

    parsed: Any
    run_record: AgentRunRecord
    estimated_cost_usd: Decimal
    fallback_used: bool = False


def _jitter_seconds(base_delay: float, cap: float = 10.0) -> float:
    jitter_ms = secrets.randbelow(250)
    return min(cap, base_delay + (jitter_ms / 1000.0))


class LLMRouter:
    """Routes agent calls across 5 providers with strict model validation and bounded retries."""

    def __init__(
        self,
        *,
        default_provider: ProviderName | None = None,
        fallback_provider: ProviderName | None = None,
        providers: dict[str, LLMProvider] | None = None,
        backoff_base_s: float = 0.5,
    ) -> None:
        env_default = (
            os.getenv("DEFAULT_LLM_PROVIDER", "local_free") or "local_free"
        ).strip().lower()
        env_fallback = (
            os.getenv("FALLBACK_LLM_PROVIDER", "local_free") or "local_free"
        ).strip().lower()

        chosen_default = default_provider or (
            env_default if env_default in SUPPORTED_PROVIDERS else "local_free"
        )
        chosen_fallback = fallback_provider or (
            env_fallback if env_fallback in SUPPORTED_PROVIDERS else "local_free"
        )

        self.default_provider: ProviderName = chosen_default  # type: ignore[assignment]
        self.fallback_provider: ProviderName = chosen_fallback  # type: ignore[assignment]
        self._backoff_base_s = backoff_base_s

        self._providers: dict[str, LLMProvider] = (
            dict(providers)
            if providers is not None
            else {
                "local_free": LocalFreeProvider(),
                "ollama": OllamaProvider(),
                "gemini": GeminiProvider(),
                "openai": OpenAIProvider(),
                "anthropic": AnthropicProvider(),
            }
        )

    def get_provider(self, provider_name: str) -> LLMProvider:
        """Return registered LLMProvider instance or raise ProviderNotConfiguredError."""
        provider = self._providers.get(provider_name)
        if provider is None:
            raise ProviderNotConfiguredError(
                f"Bilinmeyen LLM sağlayıcısı: '{provider_name}'.",
                provider=provider_name,
            )
        return provider

    def resolve_model_id(self, provider_name: ProviderName, agent_profile: AgentProfile) -> str:
        """Resolve per-agent model_id from environment variables with documented defaults."""
        prefix = _ENV_PREFIX[provider_name]
        specific_env = os.getenv(f"{prefix}_{agent_profile.upper()}", "").strip()
        if specific_env:
            return specific_env
        if provider_name == "ollama":
            ollama_default = os.getenv("OLLAMA_MODEL_DEFAULT", "").strip()
            if ollama_default:
                return ollama_default
        return _DEFAULT_MODELS[provider_name][agent_profile]

    async def invoke_structured(
        self,
        *,
        agent_name: AgentProfile,
        system_prompt: str,
        user_prompt: str,
        prompt_version: str,
        input_hash: str,
        response_model: type[T],
        payload: dict[str, Any] | None = None,
        timeout_s: float = 30.0,
        max_retries: int = 2,
        max_output_tokens: int = 2048,
        thinking_effort: ThinkingEffort = "low",
        temperature: float = 0.1,
        provider_override: ProviderName | None = None,
        model_override: str | None = None,
    ) -> tuple[T, AgentRunRecord, Decimal]:
        """Execute a structured call with validation, 1x schema-repair, and bounded retries."""
        primary_name: ProviderName = provider_override or self.default_provider
        primary_model = model_override or self.resolve_model_id(primary_name, agent_name)
        primary_provider = self.get_provider(primary_name)

        # Eager model validation — NEVER silently switch on invalid/deprecated model ID!
        primary_provider.validate_model(primary_model)

        base_request = LLMRequest(
            agent_name=agent_name,
            model_id=primary_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            prompt_version=prompt_version,
            input_hash=input_hash,
            payload=payload or {},
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            timeout_s=timeout_s,
            thinking_effort=thinking_effort,
        )

        try:
            response, status_label = await self._call_with_retry_and_repair(
                provider=primary_provider,
                request=base_request,
                response_model=response_model,
                max_retries=max_retries,
            )
        except (InvalidModelConfigError, ProviderNotConfiguredError, StructuredOutputError):
            # Strict policy: NEVER fallback on bad model ID, auth failure, or schema failure
            raise
        except (ProviderRateLimitError, ProviderTimeoutError, ProviderUpstreamError):
            if self.fallback_provider == primary_name:
                raise
            fb_name = self.fallback_provider
            fb_model = self.resolve_model_id(fb_name, agent_name)
            fb_provider = self.get_provider(fb_name)
            fb_provider.validate_model(fb_model)
            fb_request = base_request.model_copy(update={"model_id": fb_model})
            response, status_label = await self._call_with_retry_and_repair(
                provider=fb_provider,
                request=fb_request,
                response_model=response_model,
                max_retries=min(1, max_retries),
            )

        cost = estimate_cost_usd(response.provider, response.model_id, response.token_usage)
        run_record = AgentRunRecord(
            agent_name=agent_name,
            model_provider=response.provider,
            model_id=response.model_id,
            prompt_version=prompt_version,
            status=status_label,
            input_hash=input_hash,
            latency_ms=response.latency_ms,
            token_usage=response.token_usage,
            estimated_cost=f"{cost:.6f}",
        )
        return response.parsed, run_record, cost

    async def _call_with_retry_and_repair(
        self,
        *,
        provider: LLMProvider,
        request: LLMRequest,
        response_model: type[T],
        max_retries: int,
    ) -> tuple[LLMResponse[T], Literal["completed", "repaired"]]:
        schema_repaired = False
        active_request = request
        attempts = max(0, max_retries) + 1

        for attempt in range(attempts):
            try:
                resp = await provider.generate_structured(active_request, response_model)
                return resp, ("repaired" if schema_repaired else "completed")
            except StructuredOutputError as exc:
                if schema_repaired:
                    raise
                schema_repaired = True
                repair_suffix = (
                    "\n\n[ŞEMA ONARIM TALİMATI]: Önceki yanıt JSON şema doğrulamasından geçemedi. "
                    f"Hata özeti: {exc.validation_detail[:300]}. "
                    "Lütfen yalnızca hedef JSON şemasına %100 uygun geçerli JSON döndür."
                )
                active_request = active_request.model_copy(
                    update={"user_prompt": active_request.user_prompt + repair_suffix}
                )
                # Perform exactly 1 schema-repair attempt
                resp = await provider.generate_structured(active_request, response_model)
                return resp, "repaired"
            except (ProviderRateLimitError, ProviderTimeoutError, ProviderUpstreamError) as exc:
                if attempt >= attempts - 1:
                    raise
                if isinstance(exc, ProviderRateLimitError) and exc.retry_after_s is not None:
                    delay = min(10.0, max(0.05, exc.retry_after_s))
                else:
                    delay = _jitter_seconds(self._backoff_base_s * (2**attempt), cap=10.0)
                await asyncio.sleep(delay)

        raise ProviderUpstreamError(
            "Beklenmeyen yeniden deneme sonlanması.",
            provider=provider.provider_name,
            model_id=request.model_id,
        )
