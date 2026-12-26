"""Provider-agnostic LLMProvider protocol, typed request/response contracts, and error hierarchy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.agents import AgentProfile, TokenUsage

T = TypeVar("T", bound=BaseModel)

ThinkingEffort = Literal["none", "low", "medium", "high"]


class LLMError(Exception):
    """Base exception for all LLM provider adapter errors."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "LLM_ERROR",
        provider: str = "unknown",
        model_id: str = "",
        recoverable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.provider = provider
        self.model_id = model_id
        self.recoverable = recoverable


class InvalidModelConfigError(LLMError):
    """Raised when a configured model_id is invalid, deprecated, or unsupported (NEVER fallback)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model_id: str,
    ) -> None:
        super().__init__(
            message,
            code="INVALID_MODEL_CONFIG",
            provider=provider,
            model_id=model_id,
            recoverable=False,
        )


class ProviderNotConfiguredError(LLMError):
    """Raised when an active provider lacks required credentials or optional SDK dependency."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model_id: str = "",
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_NOT_CONFIGURED",
            provider=provider,
            model_id=model_id,
            recoverable=False,
        )


class StructuredOutputError(LLMError):
    """Raised when a provider response fails JSON parsing or Pydantic schema validation."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model_id: str,
        validation_detail: str = "",
    ) -> None:
        super().__init__(
            message,
            code="STRUCTURED_OUTPUT_ERROR",
            provider=provider,
            model_id=model_id,
            recoverable=True,
        )
        self.validation_detail = validation_detail


class ProviderTimeoutError(LLMError):
    """Raised when a provider request exceeds its configured timeout budget."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model_id: str,
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_TIMEOUT",
            provider=provider,
            model_id=model_id,
            recoverable=True,
        )


class ProviderRateLimitError(LLMError):
    """Raised on HTTP 429 rate-limit responses from an upstream LLM provider."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model_id: str,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_RATE_LIMIT",
            provider=provider,
            model_id=model_id,
            recoverable=True,
        )
        self.retry_after_s = retry_after_s


class ProviderUpstreamError(LLMError):
    """Raised on transient HTTP 5xx or network connectivity failures."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model_id: str,
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_UPSTREAM_ERROR",
            provider=provider,
            model_id=model_id,
            recoverable=True,
        )


class LLMRequest(BaseModel):
    """Typed provider-agnostic structured generation request."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_name: AgentProfile
    model_id: str = Field(min_length=1, max_length=128)
    system_prompt: str = Field(min_length=1)
    user_prompt: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1, max_length=64)
    input_hash: str = Field(min_length=8, max_length=128)
    payload: dict[str, Any] = Field(default_factory=dict)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_output_tokens: int = Field(default=2048, ge=128, le=32768)
    timeout_s: float = Field(default=30.0, gt=0.0, le=300.0)
    thinking_effort: ThinkingEffort = "low"


@dataclass(frozen=True, slots=True)
class LLMResponse[T: BaseModel]:
    """Validated structured output returned by an LLMProvider."""

    parsed: T
    provider: str
    model_id: str
    token_usage: TokenUsage
    latency_ms: int
    raw_text_length: int = 0


@runtime_checkable
class LLMProvider(Protocol):
    """Uniform protocol implemented by all 5 LLM providers."""

    provider_name: str

    def validate_model(self, model_id: str) -> None:
        """Validate model_id eagerly; raise InvalidModelConfigError if invalid or deprecated."""
        ...

    async def generate_structured(
        self,
        request: LLMRequest,
        response_model: type[T],
    ) -> LLMResponse[T]:
        """Execute a structured generation call and return a Pydantic-validated object."""
        ...


def clean_schema_for_strict_json(model: type[BaseModel]) -> dict[str, Any]:
    """Produce a provider-friendly JSON Schema with additionalProperties=false on objects."""
    schema = model.model_json_schema()

    def _walk(node: Any) -> Any:
        if isinstance(node, dict):
            cleaned: dict[str, Any] = {}
            for key, value in node.items():
                if key == "title" and isinstance(value, str):
                    continue
                cleaned[key] = _walk(value)
            if cleaned.get("type") == "object":
                cleaned["additionalProperties"] = False
                props = cleaned.get("properties")
                if isinstance(props, dict):
                    cleaned["required"] = list(props.keys())
            return cleaned
        if isinstance(node, list):
            return [_walk(item) for item in node]
        return node

    result = _walk(schema)
    return result if isinstance(result, dict) else schema
