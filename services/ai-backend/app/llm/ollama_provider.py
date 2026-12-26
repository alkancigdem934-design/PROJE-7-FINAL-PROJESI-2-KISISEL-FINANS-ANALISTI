"""Local free Ollama provider using /api/chat with JSON Schema structured output via httpx."""

from __future__ import annotations

import os
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.llm.protocol import (
    InvalidModelConfigError,
    LLMRequest,
    LLMResponse,
    ProviderTimeoutError,
    ProviderUpstreamError,
    StructuredOutputError,
    clean_schema_for_strict_json,
)
from app.schemas.agents import TokenUsage

T = TypeVar("T", bound=BaseModel)


class OllamaProvider:
    """100% free local open-source LLM provider backed by Ollama HTTP API."""

    provider_name: str = "ollama"

    def __init__(self, base_url: str | None = None) -> None:
        raw_url = (
            base_url
            if base_url is not None
            else os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        )
        self._base_url = raw_url.strip().rstrip("/")

    def validate_model(self, model_id: str) -> None:
        cleaned = model_id.strip()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise InvalidModelConfigError(
                f"Geçersiz Ollama model kimliği: '{model_id}'.",
                provider=self.provider_name,
                model_id=model_id,
            )

    async def generate_structured(
        self,
        request: LLMRequest,
        response_model: type[T],
    ) -> LLMResponse[T]:
        self.validate_model(request.model_id)
        started = time.perf_counter()

        schema = clean_schema_for_strict_json(response_model)
        body = {
            "model": request.model_id,
            "stream": False,
            "format": schema,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_output_tokens,
            },
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=request.timeout_s) as client:
                resp = await client.post(f"{self._base_url}/api/chat", json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Ollama isteği zaman aşımına uğradı.",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderUpstreamError(
                "Ollama yerel sunucusuna bağlanılamadı. Ollama'nın çalıştığını doğrulayın.",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc

        if resp.status_code == 404:
            raise InvalidModelConfigError(
                f"Ollama modeli bulunamadı: '{request.model_id}'. "
                f"Önce 'ollama pull {request.model_id}' çalıştırın.",
                provider=self.provider_name,
                model_id=request.model_id,
            )
        if resp.status_code >= 500:
            raise ProviderUpstreamError(
                f"Ollama sunucu hatası (HTTP {resp.status_code}).",
                provider=self.provider_name,
                model_id=request.model_id,
            )
        if resp.status_code >= 400:
            raise ProviderUpstreamError(
                f"Ollama istek hatası (HTTP {resp.status_code}).",
                provider=self.provider_name,
                model_id=request.model_id,
            )

        data = resp.json()
        raw_content = str(data.get("message", {}).get("content", "") or "").strip()
        if not raw_content:
            raise StructuredOutputError(
                "Ollama boş JSON yanıtı döndürdü.",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail="empty content",
            )

        try:
            parsed = response_model.model_validate_json(raw_content)
        except ValidationError as exc:
            raise StructuredOutputError(
                "Ollama çıktısı hedef Pydantic şemasına uymadı.",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail=str(exc.errors()[:3]),
            ) from exc

        in_tokens = int(data.get("prompt_eval_count", 0) or 0)
        out_tokens = int(data.get("eval_count", 0) or 0)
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
            raw_text_length=len(raw_content),
        )
