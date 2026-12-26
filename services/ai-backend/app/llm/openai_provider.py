"""OpenAI LLMProvider adapter using Responses API structured outputs (lazy import)."""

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
)
from app.schemas.agents import TokenUsage

T = TypeVar("T", bound=BaseModel)

DEPRECATED_OPENAI_PREFIXES: tuple[str, ...] = (
    "gpt-3.5",
    "gpt-4",
    "gpt-5",
    "o1",
    "o3",
    "o4",
)


class OpenAIProvider:
    """OpenAI Responses API structured-output adapter."""

    provider_name: str = "openai"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = (
            api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        ).strip()

    def validate_model(self, model_id: str) -> None:
        cleaned = model_id.strip().lower()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise InvalidModelConfigError(
                f"Geçersiz OpenAI model kimliği: '{model_id}'.",
                provider=self.provider_name,
                model_id=model_id,
            )
        is_deprecated = any(
            cleaned == prefix
            or cleaned.startswith(f"{prefix}-")
            or cleaned.startswith(f"{prefix}.")
            or cleaned.startswith(f"{prefix}o")
            for prefix in DEPRECATED_OPENAI_PREFIXES
        )
        if is_deprecated:
            raise InvalidModelConfigError(
                f"Kullanımdan kaldırılmış OpenAI modeli seçildi: '{model_id}'. "
                "Güncel gpt-6-* ailesinden bir model yapılandırın.",
                provider=self.provider_name,
                model_id=model_id,
            )

    def _require_configured(self, model_id: str) -> Any:
        if not self._api_key:
            raise ProviderNotConfiguredError(
                "OPENAI_API_KEY ortam değişkeni tanımlı değil.",
                provider=self.provider_name,
                model_id=model_id,
            )
        try:
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise ProviderNotConfiguredError(
                "openai paketi yüklü değil. 'uv sync --extra llm' ile kurun.",
                provider=self.provider_name,
                model_id=model_id,
            ) from exc
        return AsyncOpenAI

    async def generate_structured(
        self,
        request: LLMRequest,
        response_model: type[T],
    ) -> LLMResponse[T]:
        self.validate_model(request.model_id)
        async_openai_cls = self._require_configured(request.model_id)
        started = time.perf_counter()

        client = async_openai_cls(api_key=self._api_key, timeout=request.timeout_s, max_retries=0)
        try:
            response = await client.responses.parse(
                model=request.model_id,
                instructions=request.system_prompt,
                input=request.user_prompt,
                text_format=response_model,
                max_output_tokens=request.max_output_tokens,
                temperature=request.temperature,
            )
        except TimeoutError as exc:
            raise ProviderTimeoutError(
                "OpenAI Responses API isteği zaman aşımına uğradı.",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc
        except Exception as exc:
            exc_name = type(exc).__name__
            status_code = int(getattr(exc, "status_code", 0) or 0)
            if "Timeout" in exc_name:
                raise ProviderTimeoutError(
                    "OpenAI Responses API isteği zaman aşımına uğradı.",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code == 404:
                raise InvalidModelConfigError(
                    f"OpenAI modeli bulunamadı (404): '{request.model_id}'.",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code in {401, 403}:
                raise ProviderNotConfiguredError(
                    "OpenAI API kimlik doğrulaması başarısız (401/403).",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code == 429:
                retry_after = None
                resp_obj = getattr(exc, "response", None)
                if resp_obj is not None and hasattr(resp_obj, "headers"):
                    raw_ra = resp_obj.headers.get("retry-after")
                    if raw_ra:
                        try:
                            retry_after = float(raw_ra)
                        except ValueError:
                            retry_after = None
                raise ProviderRateLimitError(
                    "OpenAI API oran limitine ulaşıldı (429).",
                    provider=self.provider_name,
                    model_id=request.model_id,
                    retry_after_s=retry_after,
                ) from exc
            raise ProviderUpstreamError(
                f"OpenAI API geçici hatası (HTTP {status_code or exc_name}).",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc
        finally:
            await client.close()

        parsed_obj = getattr(response, "output_parsed", None)
        raw_text = str(getattr(response, "output_text", "") or "").strip()

        try:
            if parsed_obj is not None:
                parsed = response_model.model_validate(
                    parsed_obj.model_dump() if isinstance(parsed_obj, BaseModel) else parsed_obj
                )
            elif raw_text:
                parsed = response_model.model_validate_json(raw_text)
            else:
                raise StructuredOutputError(
                    "OpenAI yanıtında ayrıştırılabilir structured output bulunamadı.",
                    provider=self.provider_name,
                    model_id=request.model_id,
                    validation_detail="output_parsed and output_text empty",
                )
        except ValidationError as exc:
            raise StructuredOutputError(
                "OpenAI çıktısı hedef Pydantic şemasına uymadı.",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail=str(exc.errors()[:3]),
            ) from exc

        usage = getattr(response, "usage", None)
        in_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        out_tokens = int(getattr(usage, "output_tokens", 0) or 0)
        details = getattr(usage, "output_tokens_details", None)
        reasoning_tokens = int(getattr(details, "reasoning_tokens", 0) or 0)
        total_tokens = int(getattr(usage, "total_tokens", 0) or (in_tokens + out_tokens))
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return LLMResponse(
            parsed=parsed,
            provider=self.provider_name,
            model_id=request.model_id,
            token_usage=TokenUsage(
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                reasoning_tokens=reasoning_tokens,
                total_tokens=total_tokens,
            ),
            latency_ms=latency_ms,
            raw_text_length=len(raw_text),
        )
