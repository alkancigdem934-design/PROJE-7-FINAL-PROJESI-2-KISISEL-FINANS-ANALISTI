"""Unit tests for PII redaction, CSV safety, LLM router validation, and pre-Critic checks."""

from __future__ import annotations

from typing import TypeVar

import pytest
from app.agents.critic import run_critic_agent, run_deterministic_pre_critic
from app.core.errors import ValidationAppError
from app.llm.gemini_provider import GeminiProvider
from app.llm.protocol import (
    InvalidModelConfigError,
    LLMRequest,
    LLMResponse,
    ProviderNotConfiguredError,
    ProviderTimeoutError,
    StructuredOutputError,
)
from app.llm.router import LLMRouter
from app.schemas.agents import (
    CriticOutput,
    ExtractionOutput,
    TokenUsage,
)
from app.security.csv_safe import neutralize_csv_cell, sanitize_filename, validate_csv_bytes
from app.security.pii import contains_pii, redact_pii
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class TestPIIRedaction:
    """Tests for app.security.pii."""

    def test_redacts_tckn_iban_pan_email_and_api_keys(self) -> None:
        raw = (
            "TCKN: 12345678901, IBAN: TR33 0006 1005 1978 6457 8413 26, "
            "Kart: 4532 0151 1283 0366, Mail: test.user@example.com, "
            "OpenAI: sk-proj-abc123def456ghi789, "
            "Google: AIzaSyD1234567890abcdefg, "
            "Supabase: sb_secret_abcd1234efgh5678. Gelirim 52.000 TL."
        )
        redacted = redact_pii(raw)
        assert "12345678901" not in redacted
        assert "TR33 0006" not in redacted
        assert "4532 0151" not in redacted
        assert "test.user@example.com" not in redacted
        assert "sk-proj-" not in redacted
        assert "AIzaSyD" not in redacted
        assert "sb_secret_" not in redacted
        assert "[REDACTED_TCKN]" in redacted
        assert "[REDACTED_IBAN]" in redacted
        assert "[REDACTED_CARD]" in redacted
        assert "[REDACTED_EMAIL]" in redacted
        assert "[REDACTED_API_KEY]" in redacted
        assert "[REDACTED_SECRET]" in redacted
        assert "52.000 TL" in redacted
        assert contains_pii(raw) is True

    def test_preserves_financial_amounts(self) -> None:
        clean = "Aylık gelirim 52.000 TL, kiram 15.000 TL."
        assert redact_pii(clean) == clean
        assert contains_pii(clean) is False


class TestCSVSafety:
    """Tests for app.security.csv_safe."""

    @pytest.mark.parametrize(
        ("cell", "expected"),
        [
            ("=CMD|'/C calc'!A0", "'=CMD|'/C calc'!A0"),
            ("+1+1", "'+1+1"),
            ("-2+3", "'-2+3"),
            ("@SUM(1+1)", "'@SUM(1+1)"),
            ("\t=1+1", "'\t=1+1"),
            ("\r=1+1", "'\r=1+1"),
            ("Market alışverişi", "Market alışverişi"),
            ("", ""),
        ],
    )
    def test_neutralize_csv_cell(self, cell: str, expected: str) -> None:
        assert neutralize_csv_cell(cell) == expected

    def test_sanitize_filename_strips_traversal(self) -> None:
        assert sanitize_filename("../../etc/passwd.csv") == "passwd.csv"
        assert sanitize_filename("") == "import.csv"

    @pytest.mark.parametrize(
        ("payload", "filename", "mime", "expected_code"),
        [
            (b"", "test.csv", "text/csv", "CSV_EMPTY"),
            (b"%PDF-1.7\n...", "fake.csv", "text/csv", "CSV_INVALID_MAGIC"),
            (b"PK\x03\x04...", "archive.csv", "text/csv", "CSV_INVALID_MAGIC"),
            (b"MZ\x90\x00...", "exe.csv", "text/csv", "CSV_INVALID_MAGIC"),
            (b"\x89PNG\r\n\x1a\n", "img.csv", "text/csv", "CSV_INVALID_MAGIC"),
            (b"tarih;tutar\x00;aciklama", "nul.csv", "text/csv", "CSV_BINARY_CONTENT"),
            (b"a,b,c\n1,2,3", "bad.exe", "text/csv", "CSV_INVALID_EXTENSION"),
            (b"a,b,c\n1,2,3", "ok.csv", "application/json", "CSV_INVALID_MIME"),
        ],
    )
    def test_validate_csv_bytes_rejects_unsafe_inputs(
        self, payload: bytes, filename: str, mime: str, expected_code: str
    ) -> None:
        with pytest.raises(ValidationAppError) as exc:
            validate_csv_bytes(payload, filename=filename, content_type=mime)
        assert exc.value.code == expected_code


class _MockSchemaRepairProvider:
    provider_name = "mock"

    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.calls = 0

    def validate_model(self, model_id: str) -> None:
        _ = model_id

    async def generate_structured(
        self, request: LLMRequest, response_model: type[T]
    ) -> LLMResponse[T]:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise StructuredOutputError(
                "Malformed JSON",
                provider=self.provider_name,
                model_id=request.model_id,
                validation_detail="invalid json",
            )
        parsed = response_model.model_validate(ExtractionOutput().model_dump())
        return LLMResponse(
            parsed=parsed,
            provider=self.provider_name,
            model_id=request.model_id,
            token_usage=TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15),
            latency_ms=1,
        )


class _MockTimeoutProvider:
    provider_name = "mock_timeout"

    def __init__(self) -> None:
        self.calls = 0

    def validate_model(self, model_id: str) -> None:
        _ = model_id

    async def generate_structured(
        self, request: LLMRequest, response_model: type[T]
    ) -> LLMResponse[T]:
        _ = response_model
        self.calls += 1
        raise ProviderTimeoutError(
            "Timed out",
            provider=self.provider_name,
            model_id=request.model_id,
        )


class _MockApproveCriticProvider:
    provider_name = "mock_critic"

    def validate_model(self, model_id: str) -> None:
        _ = model_id

    async def generate_structured(
        self, request: LLMRequest, response_model: type[T]
    ) -> LLMResponse[T]:
        _ = request
        parsed = response_model.model_validate(
            CriticOutput(
                status="approved",
                needs_user_review=False,
                issues=[],
                revision_targets=[],
                summary_tr="Her şey yolunda.",
            ).model_dump()
        )
        return LLMResponse(
            parsed=parsed,
            provider=self.provider_name,
            model_id="mock-critic-v1",
            token_usage=TokenUsage(),
            latency_ms=1,
        )


class TestLLMRouterAndCritic:
    """Tests for app.llm.router, GeminiProvider validation, and pre-Critic rules."""

    async def test_deprecated_gemini_4_argon_raises_eagerly_without_fallback(self) -> None:
        router = LLMRouter(default_provider="gemini", fallback_provider="local_free")
        with pytest.raises(InvalidModelConfigError):
            await router.invoke_structured(
                agent_name="extraction",
                system_prompt="Sistem",
                user_prompt="Kullanıcı",
                prompt_version="v1",
                input_hash="hash_12345678",
                response_model=ExtractionOutput,
                model_override="gemini-4-argon",
            )

    async def test_missing_api_key_for_unused_provider_does_not_crash_local_free(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GOOGLE_API_KEY", "")
        monkeypatch.setenv("OPENAI_API_KEY", "")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "")
        router = LLMRouter(default_provider="local_free", fallback_provider="local_free")
        parsed, run_record, cost = await router.invoke_structured(
            agent_name="extraction",
            system_prompt="Sistem",
            user_prompt="Aylık gelirim 50.000 TL.",
            prompt_version="v1",
            input_hash="hash_12345678",
            response_model=ExtractionOutput,
            payload={"text": "Aylık gelirim 50.000 TL.", "default_currency": "TRY"},
        )
        assert run_record.model_provider == "local_free"
        assert str(cost) == "0.000000"
        assert len(parsed.items) == 1

        # Explicitly invoking unconfigured Gemini raises ProviderNotConfiguredError
        gemini = GeminiProvider(api_key="")
        gemini.validate_model("gemini-3.5-flash-lite")
        with pytest.raises(ProviderNotConfiguredError):
            await gemini.generate_structured(
                LLMRequest(
                    agent_name="extraction",
                    model_id="gemini-3.5-flash-lite",
                    system_prompt="s",
                    user_prompt="u",
                    prompt_version="v1",
                    input_hash="hash_12345678",
                ),
                ExtractionOutput,
            )

    async def test_malformed_json_triggers_single_repair_then_fails_without_fallback(self) -> None:
        repair_ok = _MockSchemaRepairProvider(fail_times=1)
        router_ok = LLMRouter(
            default_provider="local_free",
            fallback_provider="local_free",
            providers={"local_free": repair_ok},
            backoff_base_s=0.01,
        )
        _, run_rec, _ = await router_ok.invoke_structured(
            agent_name="extraction",
            system_prompt="s",
            user_prompt="u",
            prompt_version="v1",
            input_hash="hash_12345678",
            response_model=ExtractionOutput,
        )
        assert repair_ok.calls == 2
        assert run_rec.status == "repaired"

        repair_fail = _MockSchemaRepairProvider(fail_times=5)
        router_fail = LLMRouter(
            default_provider="local_free",
            fallback_provider="local_free",
            providers={"local_free": repair_fail},
            backoff_base_s=0.01,
        )
        with pytest.raises(StructuredOutputError):
            await router_fail.invoke_structured(
                agent_name="extraction",
                system_prompt="s",
                user_prompt="u",
                prompt_version="v1",
                input_hash="hash_12345678",
                response_model=ExtractionOutput,
            )
        assert repair_fail.calls == 2

    async def test_provider_timeout_retries_then_raises_or_falls_back(self) -> None:
        timeout_prov = _MockTimeoutProvider()
        router = LLMRouter(
            default_provider="gemini",
            fallback_provider="gemini",
            providers={"gemini": timeout_prov},
            backoff_base_s=0.001,
        )
        with pytest.raises(ProviderTimeoutError):
            await router.invoke_structured(
                agent_name="extraction",
                system_prompt="s",
                user_prompt="u",
                prompt_version="v1",
                input_hash="hash_12345678",
                response_model=ExtractionOutput,
                max_retries=1,
            )
        assert timeout_prov.calls == 2

    def test_pre_critic_catches_advice_missing_refs_trend_hallucination_and_excess_impact(
        self,
    ) -> None:
        metrics = {
            "currency": "TRY",
            "has_previous_period": False,
            "metric_index": {
                "total_income": {"value": 5_200_000, "label_tr": "Toplam Gelir", "unit": "minor"},
            },
            "category_breakdowns": [
                {"category_slug": "restoran_yemek", "amount_minor": 300_000},
                {"category_slug": "konut_kira", "amount_minor": 1_500_000},
            ],
        }
        analysis = {
            "insights": [
                {
                    "insight_id": "ins_1",
                    "title_tr": "Yatırım ve Trend",
                    "observation_tr": "Harcamalar geçen aya göre arttı.",
                    "interpretation_tr": "Hemen hisse senedi al ve bütçeni büyüt.",
                    "metric_refs": ["non_existent_metric"],
                }
            ]
        }
        risk = {
            "risks": [
                {
                    "risk_id": "r_1",
                    "title_tr": "Kredi Riski",
                    "reason_tr": "Acilen kredi çekin önerisi.",
                    "evidence_tr": "Son aylarda artış gözlendi.",
                    "metric_refs": ["total_income"],
                }
            ]
        }
        savings = {
            "recommendations": [
                {
                    "recommendation_id": "rec_1",
                    "title_tr": "Saçma harcama kesintisi",
                    "rationale_tr": "Dışarıda yemek bütçesi yüksek.",
                    "action_tr": "Yemek giderini azalt.",
                    "category_slug": "restoran_yemek",
                    "estimated_monthly_impact_minor_min": 100_000,
                    "estimated_monthly_impact_minor_max": 900_000,  # > 300_000 spend!
                    "currency": "TRY",
                    "metric_refs": ["total_income"],
                },
                {
                    "recommendation_id": "rec_2",
                    "title_tr": "Kira kesintisi",
                    "rationale_tr": "Kira yüksek.",
                    "action_tr": "Kirayı düşür.",
                    "category_slug": "konut_kira",  # essential category!
                    "estimated_monthly_impact_minor_min": 50_000,
                    "estimated_monthly_impact_minor_max": 100_000,
                    "currency": "TRY",
                    "metric_refs": ["total_income"],
                },
            ]
        }

        issues, targets = run_deterministic_pre_critic(
            metrics=metrics,
            analysis=analysis,
            risk=risk,
            savings=savings,
        )
        codes = {iss.code for iss in issues}
        assert "INVALID_METRIC_REF" in codes
        assert "UNSUPPORTED_TREND_CLAIM" in codes
        assert "INVESTMENT_ADVICE" in codes
        assert "LOAN_OR_TAX_PRESCRIPTION" in codes
        assert "JUDGMENTAL_TONE" in codes
        assert "IMPACT_EXCEEDS_CATEGORY_SPEND" in codes
        assert "ESSENTIAL_CATEGORY_TARGETED" in codes
        assert set(targets) == {"analysis", "risk", "savings"}

    async def test_critic_agent_overrides_permissive_llm_when_pre_critic_has_errors(self) -> None:
        router = LLMRouter(
            default_provider="local_free",
            fallback_provider="local_free",
            providers={"local_free": _MockApproveCriticProvider()},
        )
        critic_out, _, _ = await run_critic_agent(
            metrics={"currency": "TRY", "has_previous_period": False, "metric_index": {}},
            analysis={
                "insights": [
                    {
                        "insight_id": "i1",
                        "title_tr": "Öneri",
                        "observation_tr": "Geçen aya göre arttı.",
                        "interpretation_tr": "Hisse senedi al.",
                        "metric_refs": ["missing_ref"],
                    }
                ]
            },
            risk={"risks": []},
            savings={"recommendations": []},
            router=router,
        )
        assert critic_out.status == "needs_revision"
        assert critic_out.needs_user_review is True
        assert "analysis" in critic_out.revision_targets
