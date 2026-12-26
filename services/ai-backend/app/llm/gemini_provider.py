"""Google Gemini LLMProvider adapter using the modern google-genai SDK (lazy import)."""

from __future__ import annotations

import asyncio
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

DEPRECATED_GEMINI_MODELS: dict[str, str] = {
    "gemini-4-argon": "gemini-4-carbon veya gemini-4-neon",
    "gemini-1.0-pro": "gemini-3.8-flash",
    "gemini-1.5-pro": "gemini-3.8-flash",
    "gemini-1.5-flash": "gemini-3.5-flash-lite",
    "gemini-2.0-flash": "gemini-3.5-flash-lite",
    "gemini-2.5-pro": "gemini-3.8-flash",
    "gemini-2.5-flash": "gemini-3.5-flash-lite",
}


class GeminiProvider:
    """Google Gemini structured-output adapter supporting Google AI Studio and Paid Tier."""

    provider_name: str = "gemini"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = (
            api_key if api_key is not None else os.getenv("GOOGLE_API_KEY", "")
        ).strip()

    def validate_model(self, model_id: str) -> None:
        cleaned = model_id.strip().lower()
        if not cleaned or not cleaned.startswith("gemini-"):
            raise InvalidModelConfigError(
                f"Geçersiz Gemini model kimliği: '{model_id}'.",
                provider=self.provider_name,
                model_id=model_id,
            )
        if cleaned in DEPRECATED_GEMINI_MODELS:
            alt = DEPRECATED_GEMINI_MODELS[cleaned]
            raise InvalidModelConfigError(
                f"Kullanımdan kaldırılmış Gemini modeli seçildi: '{model_id}'. "
                f"Önerilen güncel alternatif: {alt}.",
                provider=self.provider_name,
                model_id=model_id,
            )

    def _require_configured(self, model_id: str) -> tuple[Any, Any]:
        if not self._api_key:
            raise ProviderNotConfiguredError(
                "GOOGLE_API_KEY ortam değişkeni tanımlı değil.",
                provider=self.provider_name,
                model_id=model_id,
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ProviderNotConfiguredError(
                "google-genai paketi yüklü değil. 'uv sync --extra llm' ile kurun.",
                provider=self.provider_name,
                model_id=model_id,
            ) from exc
        return genai, types

    async def generate_structured(
        self,
        request: LLMRequest,
        response_model: type[T],
    ) -> LLMResponse[T]:
        self.validate_model(request.model_id)
        genai, types = self._require_configured(request.model_id)
        started = time.perf_counter()

        client = genai.Client(api_key=self._api_key)
        config = types.GenerateContentConfig(
            system_instruction=request.system_prompt,
            response_mime_type="application/json",
            response_schema=response_model,
            temperature=request.temperature,
            max_output_tokens=request.max_output_tokens,
        )

        def _invoke() -> Any:
            return client.models.generate_content(
                model=request.model_id,
                contents=request.user_prompt,
                config=config,
            )

        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(_invoke),
                timeout=request.timeout_s,
            )
        except TimeoutError as exc:
            raise ProviderTimeoutError(
                "Gemini API isteği zaman aşımına uğradı.",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc
        except Exception as exc:
            status_code = int(getattr(exc, "code", 0) or getattr(exc, "status_code", 0) or 0)
            msg = str(exc)
            if status_code == 404 or "not found" in msg.lower():
                raise InvalidModelConfigError(
                    f"Gemini modeline erişilemedi (404): '{request.model_id}'.",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code in {401, 403}:
                raise ProviderNotConfiguredError(
                    "Gemini API kimlik doğrulaması başarısız (401/403).",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            if status_code == 429 or "quota" in msg.lower() or "rate" in msg.lower():
                raise ProviderRateLimitError(
                    "Gemini API oran limitine ulaşıldı (429).",
                    provider=self.provider_name,
                    model_id=request.model_id,
                ) from exc
            raise ProviderUpstreamError(
                f"Gemini API geçici hatası (HTTP {status_code or 'unknown'}).",
                provider=self.provider_name,
                model_id=request.model_id,
            ) from exc

        parsed_obj = getattr(response, "parsed", None)
        raw_text = str(getattr(response, "text", "") or "").strip()

        try:
            if parsed_obj is not None:
                parsed = response_model.model_validate(
                    parsed_obj.model_dump() if isinstance(parsed_obj, BaseModel) else parsed_obj
                )
            elif raw_text:
                parsed = response_model.model_validate_json(raw_text)
            else:
                raise StructuredOutputError(
                    "Gemini yanıtında doğrulanabilir JSON bulunamadı.",
                    provider=self.provider_name,
                    model_id=request.model_id,
                    validation_detail="response.parsed and response.text are both empty",
                )
        except ValidationError as exc:
            raise StructuredOutputError(
                "Gemini JSON çıktısı hedef Pydantic şemasına uymadı.",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail=str(exc.errors()[:3]),
            ) from exc

        usage_meta = getattr(response, "usage_metadata", None)
        in_tokens = int(getattr(usage_meta, "prompt_token_count", 0) or 0)
        out_tokens = int(getattr(usage_meta, "candidates_token_count", 0) or 0)
        reasoning_tokens = int(getattr(usage_meta, "thoughts_token_count", 0) or 0)
        total_tokens = int(
            getattr(usage_meta, "total_token_count", 0) or (in_tokens + out_tokens)
        )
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
