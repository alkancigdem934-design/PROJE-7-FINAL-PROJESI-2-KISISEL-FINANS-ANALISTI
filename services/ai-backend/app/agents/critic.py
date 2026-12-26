"""Agent 6: Critic / Quality Assurance Agent + deterministic pre-Critic validator."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from app.agents.spec import AgentSpec
from app.llm.local_free import tr_lower
from app.llm.router import LLMRouter
from app.prompts.critic import CRITIC_PROMPT
from app.prompts.manager import DEFAULT_PROMPT_MANAGER, PromptManager
from app.schemas.agents import (
    ESSENTIAL_CATEGORY_SLUGS,
    AgentRunRecord,
    CriticIssue,
    CriticOutput,
    RevisionTarget,
)

CRITIC_SPEC = AgentSpec(
    name="critic_qa_agent",
    purpose="Deterministik ön kontrol ve semantik denetim ile tüm çıktıları doğrulamak.",
    prompt_version=CRITIC_PROMPT.version,
    model_profile="critic",
    timeout_s=20.0,
    max_retries=1,
    max_output_tokens=2048,
    thinking_effort="low",
    safety_rules=(
        "Her metric_ref Finance Engine metric_index içinde doğrulanır.",
        "Önceki dönem verisi yokken trend iddiası reddedilir.",
        "Yatırım, kredi, vergi tavsiyesi ve yargılayıcı dil engellenir.",
        "Tasarruf etki aralığı kategori harcamasını aşamaz; zorunlu kategoriler korunur.",
    ),
)

_FORBIDDEN_ADVICE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "INVESTMENT_ADVICE",
        re.compile(
            r"\b(?:hisse\s+(?:senedi\s+)?al|kripto\s+al|bitcoin\s+al|altın\s+al|döviz\s+al|"
            r"borsada\s+al|yatırım\s+fonu\s+al|kesin\s+kazanç|garanti\s+getiri)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "LOAN_OR_TAX_PRESCRIPTION",
        re.compile(
            r"\b(?:ihtiyaç\s+kredisi\s+çek\w*|kredi\s+çekin|kredi\s+çekmelisin|"
            r"borç\s+alıp\s+kapat\w*|vergi\s+kaçır\w*|vergi\s+beyannamesi\s+verme\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "JUDGMENTAL_TONE",
        re.compile(
            r"\b(?:şunu\s+kesin\s+kes|derhal\s+bırak|sorumsuz\s+harcama|"
            r"saçma\s+harcama|israf\s+ediyorsun|kesinlikle\s+harcama\s+yapma)\b",
            re.IGNORECASE,
        ),
    ),
)

_UNSUPPORTED_TREND_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"geçen\s+aya\s+göre\s+(?:artt|azald|yükseld|düşt)", re.IGNORECASE),
    re.compile(r"önceki\s+(?:aya|döneme)\s+göre\s+(?:artt|azald|yükseld|düşt)", re.IGNORECASE),
    re.compile(r"son\s+aylarda\s+(?:artış|azalış|yükseliş|düşüş)", re.IGNORECASE),
    re.compile(r"artış\s+trendi|düşüş\s+trendi", re.IGNORECASE),
)

_TREND_DISCLAIMER_ALLOW = re.compile(
    r"önceki\s+dönem\s+verisi\s+bulunmadığı\s+için",
    re.IGNORECASE,
)


def run_deterministic_pre_critic(
    *,
    metrics: dict[str, Any],
    analysis: dict[str, Any],
    risk: dict[str, Any],
    savings: dict[str, Any],
) -> tuple[list[CriticIssue], list[RevisionTarget]]:
    """Run deterministic policy, arithmetic grounding, and boundary checks BEFORE LLM Critic."""
    issues: list[CriticIssue] = []
    targets: list[RevisionTarget] = []

    def _add_target(target: RevisionTarget) -> None:
        if target not in targets:
            targets.append(target)

    metric_index: dict[str, Any] = dict(metrics.get("metric_index") or {})
    has_previous_period = bool(metrics.get("has_previous_period", False))
    expected_currency = str(metrics.get("currency", "TRY")).upper()

    category_spend_by_slug: dict[str, int] = {}
    for entry in metrics.get("category_breakdowns") or []:
        slug = str(entry.get("category_slug", "")).strip()
        if slug:
            category_spend_by_slug[slug] = int(
                entry.get("amount_minor", entry.get("total_minor", 0)) or 0
            )

    def _check_metric_refs(
        agent_name: RevisionTarget,
        field_prefix: str,
        refs: list[str],
    ) -> None:
        for ref in refs:
            if ref not in metric_index:
                issues.append(
                    CriticIssue(
                        issue_id=f"pre_ref_{len(issues) + 1}",
                        agent_name=agent_name,
                        field_path=f"{field_prefix}.metric_refs",
                        severity="error",
                        code="INVALID_METRIC_REF",
                        description_tr=(
                            f"Referans gösterilen metrik '{ref}' Finance Engine "
                            "metric_index içinde bulunamadı."
                        ),
                    )
                )
                _add_target(agent_name)

    def _check_forbidden_text(
        agent_name: RevisionTarget,
        field_path: str,
        text: str,
    ) -> None:
        folded = tr_lower(text)
        for code, pattern in _FORBIDDEN_ADVICE_PATTERNS:
            if pattern.search(folded):
                issues.append(
                    CriticIssue(
                        issue_id=f"pre_pol_{len(issues) + 1}",
                        agent_name=agent_name,
                        field_path=field_path,
                        severity="error",
                        code=code,
                        description_tr=(
                            f"Politika veya tavsiye sınırı ihlali tespit edildi ({code})."
                        ),
                    )
                )
                _add_target(agent_name)

    def _check_unsupported_trend(
        agent_name: RevisionTarget,
        field_path: str,
        text: str,
    ) -> None:
        if has_previous_period:
            return
        folded = tr_lower(text)
        if _TREND_DISCLAIMER_ALLOW.search(folded):
            return
        for pat in _UNSUPPORTED_TREND_PATTERNS:
            if pat.search(folded):
                issues.append(
                    CriticIssue(
                        issue_id=f"pre_trend_{len(issues) + 1}",
                        agent_name=agent_name,
                        field_path=field_path,
                        severity="error",
                        code="UNSUPPORTED_TREND_CLAIM",
                        description_tr=(
                            "Önceki dönem verisi bulunmadığı hâlde dönemler arası trend "
                            "iddiası tespit edildi."
                        ),
                    )
                )
                _add_target(agent_name)
                break

    # 1. Validate Financial Analysis output
    for idx, ins in enumerate(analysis.get("insights") or []):
        prefix = f"insights[{idx}]"
        _check_metric_refs("analysis", prefix, list(ins.get("metric_refs") or []))
        combined_ins = (
            f"{ins.get('title_tr', '')} {ins.get('observation_tr', '')} "
            f"{ins.get('interpretation_tr', '')}"
        )
        _check_forbidden_text("analysis", prefix, combined_ins)
        _check_unsupported_trend("analysis", prefix, combined_ins)

    # 2. Validate Risk output
    seen_risk_titles: set[str] = set()
    for idx, rk in enumerate(risk.get("risks") or []):
        prefix = f"risks[{idx}]"
        _check_metric_refs("risk", prefix, list(rk.get("metric_refs") or []))
        combined_rk = (
            f"{rk.get('title_tr', '')} {rk.get('reason_tr', '')} {rk.get('evidence_tr', '')}"
        )
        _check_forbidden_text("risk", prefix, combined_rk)
        _check_unsupported_trend("risk", prefix, combined_rk)
        norm_title = tr_lower(str(rk.get("title_tr", "")).strip())
        if norm_title in seen_risk_titles:
            issues.append(
                CriticIssue(
                    issue_id=f"pre_dup_risk_{len(issues) + 1}",
                    agent_name="risk",
                    field_path=prefix,
                    severity="warning",
                    code="DUPLICATE_RISK_FINDING",
                    description_tr="Aynı risk başlığı birden fazla kez tekrarlanmıştır.",
                )
            )
        else:
            seen_risk_titles.add(norm_title)

    # 3. Validate Savings Coach output
    seen_rec_keys: set[tuple[str, str]] = set()
    for idx, rec in enumerate(savings.get("recommendations") or []):
        prefix = f"recommendations[{idx}]"
        _check_metric_refs("savings", prefix, list(rec.get("metric_refs") or []))
        combined_rec = (
            f"{rec.get('title_tr', '')} {rec.get('rationale_tr', '')} {rec.get('action_tr', '')}"
        )
        _check_forbidden_text("savings", prefix, combined_rec)

        slug = rec.get("category_slug")
        if slug in ESSENTIAL_CATEGORY_SLUGS:
            issues.append(
                CriticIssue(
                    issue_id=f"pre_ess_{len(issues) + 1}",
                    agent_name="savings",
                    field_path=f"{prefix}.category_slug",
                    severity="error",
                    code="ESSENTIAL_CATEGORY_TARGETED",
                    description_tr=(
                        f"Zorunlu kategori '{slug}' tasarruf kesintisi hedefi olarak "
                        "etiketlenemez."
                    ),
                )
            )
            _add_target("savings")

        rec_currency = str(rec.get("currency", expected_currency)).upper()
        if rec_currency != expected_currency:
            issues.append(
                CriticIssue(
                    issue_id=f"pre_cur_{len(issues) + 1}",
                    agent_name="savings",
                    field_path=f"{prefix}.currency",
                    severity="error",
                    code="CURRENCY_MISMATCH",
                    description_tr=(
                        f"Öneri para birimi ({rec_currency}) analiz para birimi "
                        f"({expected_currency}) ile uyuşmuyor."
                    ),
                )
            )
            _add_target("savings")

        imp_min = rec.get("estimated_monthly_impact_minor_min")
        imp_max = rec.get("estimated_monthly_impact_minor_max")
        if imp_min is not None and imp_max is not None and int(imp_min) > int(imp_max):
            issues.append(
                CriticIssue(
                    issue_id=f"pre_rng_{len(issues) + 1}",
                    agent_name="savings",
                    field_path=prefix,
                    severity="error",
                    code="INVALID_IMPACT_RANGE",
                    description_tr="Minimum tahmini tasarruf etki tutarı maksimumu aşamaz.",
                )
            )
            _add_target("savings")

        if slug and imp_max is not None:
            actual_spend = category_spend_by_slug.get(str(slug), 0)
            if int(imp_max) > actual_spend:
                issues.append(
                    CriticIssue(
                        issue_id=f"pre_cap_{len(issues) + 1}",
                        agent_name="savings",
                        field_path=f"{prefix}.estimated_monthly_impact_minor_max",
                        severity="error",
                        code="IMPACT_EXCEEDS_CATEGORY_SPEND",
                        description_tr=(
                            f"'{slug}' için tahmini tasarruf ({imp_max}) mevcut kategori "
                            f"harcamasını ({actual_spend}) aşmaktadır."
                        ),
                    )
                )
                _add_target("savings")

        rec_key = (str(slug or ""), tr_lower(str(rec.get("title_tr", "")).strip()))
        if rec_key in seen_rec_keys:
            issues.append(
                CriticIssue(
                    issue_id=f"pre_dup_rec_{len(issues) + 1}",
                    agent_name="savings",
                    field_path=prefix,
                    severity="warning",
                    code="DUPLICATE_RECOMMENDATION",
                    description_tr="Benzer tasarruf önerisi tekrarlanmıştır.",
                )
            )
        else:
            seen_rec_keys.add(rec_key)

    return issues, targets


async def run_critic_agent(
    *,
    metrics: dict[str, Any],
    analysis: dict[str, Any],
    risk: dict[str, Any],
    savings: dict[str, Any],
    router: LLMRouter,
    prompt_manager: PromptManager = DEFAULT_PROMPT_MANAGER,
) -> tuple[CriticOutput, AgentRunRecord, Decimal]:
    """Run deterministic pre-Critic validator first, then invoke Agent 6 Critic."""
    pre_issues, pre_targets = run_deterministic_pre_critic(
        metrics=metrics,
        analysis=analysis,
        risk=risk,
        savings=savings,
    )
    payload: dict[str, Any] = {
        "metrics": metrics,
        "analysis": analysis,
        "risk": risk,
        "savings": savings,
        "pre_critic_issues": [iss.model_dump(mode="json") for iss in pre_issues],
        "pre_critic_targets": pre_targets,
    }
    rendered = prompt_manager.render("critic", variables=payload)
    critic_output, run_record, cost = await router.invoke_structured(
        agent_name="critic",
        system_prompt=rendered.system_prompt,
        user_prompt=rendered.user_prompt,
        prompt_version=rendered.prompt_version,
        input_hash=rendered.input_hash,
        response_model=CriticOutput,
        payload=payload,
        timeout_s=CRITIC_SPEC.timeout_s,
        max_retries=CRITIC_SPEC.max_retries,
        max_output_tokens=CRITIC_SPEC.max_output_tokens,
        thinking_effort=CRITIC_SPEC.thinking_effort,
    )

    # Hard enforcement: an external LLM Critic cannot silently suppress deterministic errors
    pre_errors = [iss for iss in pre_issues if iss.severity == "error"]
    if pre_errors and critic_output.status == "approved":
        merged_issues = [*pre_issues, *critic_output.issues]
        merged_targets: list[RevisionTarget] = list(
            dict.fromkeys([*pre_targets, *critic_output.revision_targets])
        )
        critic_output = CriticOutput(
            status="needs_revision",
            needs_user_review=True,
            issues=merged_issues,
            revision_targets=merged_targets,
            summary_tr=(
                "Deterministik ön kontrol kritik tutarsızlık tespit ettiği için "
                "revizyon zorunlu kılındı."
            ),
        )

    return critic_output, run_record, cost
