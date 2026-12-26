"""Anthropic Claude LLMProvider adapter using output_config JSON Schema (lazy import)."""

from __future__ import annotations

import os
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.llm.protocol import (
    InvalidModelConfigError,
    LLMRequest,
    LLMResponse,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUpstreamError,
    StructuredOutputError,
    clean_schema_for_strict_json,
)
from app.schemas.agents import TokenUsage

T = TypeVar("T", bound=BaseModel)

DEPRECATED_CLAUDE_PREFIXES: tuple[str, ...] = (
    "claude-2",
    "claude-3",
    "claude-sonnet-4",
    "claude-opus-4",
    "claude-haiku-4",
)


class AnthropicProvider:
    """Anthropic Messages API structured-output adapter via output_config.format."""

    provider_name: str = "anthropic"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = (
            api_key if api_key is not None else os.getenv("ANTHROPIC_API_KEY", "")
        ).strip()

    def validate_model(self, model_id: str) -> None:
        cleaned = model_id.strip().lower()
        if not cleaned or not cleaned.startswith("claude-"):
            raise InvalidModelConfigError(
                f"Geçersiz Anthropic model kimliği: '{model_id}'.",
                provider=self.provider_name,
                model_id=model_id,
            )
        if any(cleaned.startswith(prefix) for prefix in DEPRECATED_CLAUDE_PREFIXES):
            raise InvalidModelConfigError(
                f"Kullanımdan kaldırılmış Anthropic modeli seçildi: '{model_id}'. "
                "Güncel claude-haiku-5-5 / claude-sonnet-5-6 ailesini kullanın.",
                provider=self.provider_name,
                model_id=model_id,
            )

    def _require_configured(self, model_id: str) -> Any:
        if not self._api_key:
            raise ProviderNotConfiguredError(
                "ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.",
                provider=self.provider_name,
                model_id=model_id,
            )
        try:
            from anthropic import AsyncAnthropic
        except ImportError as exc:
            raise ProviderNotConfiguredError(
                "anthropic paketi yüklü değil. 'uv sync --extra llm' ile kurun.",
                provider=self.provider_name,
                model_id=model_id,
            ) from exc
        return AsyncAnthropic

    async def generate_structured(
        self,
        request: LLMRequest,
        response_model: type[T],
    ) -> LLMResponse[T]:
        self.validate_model(request.model_id)
        async_anthropic_cls = self._require_configured(request.model_id)
        started = time.perf_counter()

        schema = clean_schema_for_strict_json(response_model)
        client = async_anthropic_cls(
            api_key=self._api_key,
            timeout=request.timeout_s,
            max_retries=0,
        )

        try:
            response = await client.messages.create(
                model=request.model_id,
                system=request.system_prompt,
                messages=[{"role": "user", "content": request.user_prompt}],
                max_tokens=request.max_output_tokens,
                temperature=request.temperature,
                output_config={
                    "format": {
                        "type": "json_schema",
                        "schema": schema,
                    }
                },
            )
        except TimeoutError as exc:
            raise ProviderTimeoutError(
                "Anthropic API isteği zaman aşımına uğradı.",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc
        except Exception as exc:
            exc_name = type(exc).__name__
            status_code = int(getattr(exc, "status_code", 0) or 0)
            if "Timeout" in exc_name:
                raise ProviderTimeoutError(
                    "Anthropic API isteği zaman aşımına uğradı.",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code == 404:
                raise InvalidModelConfigError(
                    f"Anthropic modeli bulunamadı (404): '{request.model_id}'.",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code in {401, 403}:
                raise ProviderNotConfiguredError(
                    "Anthropic API kimlik doğrulaması başarısız (401/403).",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code == 429:
                raise ProviderRateLimitError(
                    "Anthropic API oran limitine ulaşıldı (429).",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            raise ProviderUpstreamError(
                f"Anthropic API geçici hatası (HTTP {status_code or exc_name}).",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc
        finally:
            await client.close()

        stop_reason = str(getattr(response, "stop_reason", "") or "")
        if stop_reason in {"max_tokens", "refusal", "schema_enforcement_failed"}:
            raise StructuredOutputError(
                f"Anthropic yanıtı tamamlanamadı (stop_reason={stop_reason}).",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail=f"stop_reason={stop_reason}",
            )

        content_blocks = getattr(response, "content", None) or []
        raw_text = "".join(
            str(getattr(block, "text", "") or "")
            for block in content_blocks
            if getattr(block, "type", "") == "text"
        ).strip()

        if not raw_text:
            raise StructuredOutputError(
                "Anthropic yanıtında JSON metin bloğu bulunamadı.",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail="empty text blocks",
            )

        try:
            parsed = response_model.model_validate_json(raw_text)
        except ValidationError as exc:
            raise StructuredOutputError(
                "Anthropic çıktısı hedef Pydantic şemasına uymadı.",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail=str(exc.errors()[:3]),
            ) from exc

        usage = getattr(response, "usage", None)
        in_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        out_tokens = int(getattr(usage, "output_tokens", 0) or 0)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return LLMResponse(
            parsed=parsed,
            provider=self.provider_name,
            model_id=request.model_id,
            token_usage=TokenUsage(
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                reasoning_tokens=0,
                total_tokens=in_tokens + out_tokens,
            ),
            latency_ms=latency_ms,
            raw_text_length=len(raw_text),
        )
