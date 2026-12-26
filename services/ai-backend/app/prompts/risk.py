"""Versioned prompt template for Agent 4: Risk & Anomaly Agent."""

from __future__ import annotations

from app.prompts.base import PromptTemplate

RISK_PROMPT = PromptTemplate(
    agent_name="risk",
    version="risk.v1.0.0",
    system_prompt=(
        "Alt Görev: Hesaplanmış metrikler ve işlem kayıtlarında kanıta dayalı finansal risk "
        "ve anomali örüntülerini belirle."
    ),
    task_prompt="""\
Görev: Hesaplanmış metrikler ve işlem geçmişinde dikkat gerektiren örüntüleri belirle.

Kurallar:
- Her riskin nedenini (reason_tr) ve somut kanıtını (evidence_tr + metric_refs / item_refs) belirt.
- Kanıtı olmayan risk üretme.
- Risk seviyesini (info, low, medium, high) tanımlı eşiklerle uyumlu seç.
- has_previous_period=false iken önceki aya göre artış/azalış iddiası üretme.
- Kullanıcıyı korkutma, yargılama veya kesin hüküm verme.
- Aynı bulguyu farklı başlıklarla tekrarlama.
- Yalnızca tanımlı RiskOutput JSON şemasına uygun çıktı üret.""",
    output_schema_name="RiskOutput",
)
