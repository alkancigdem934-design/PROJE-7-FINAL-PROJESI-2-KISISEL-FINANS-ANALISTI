"""Versioned prompt template for Agent 3: Financial Analysis Agent."""

from __future__ import annotations

from app.prompts.base import PromptTemplate

ANALYSIS_PROMPT = PromptTemplate(
    agent_name="analysis",
    version="analysis.v1.0.0",
    system_prompt=(
        "Alt Görev: Deterministik Finance Engine tarafından hesaplanan metrikleri yorumla. "
        "Hiçbir toplamı veya oranı yeniden hesaplama; yalnızca metric_index anahtarlarına atıf yap."
    ),
    task_prompt="""\
Görev: Finance Engine tarafından hesaplanmış metrikleri yorumla.

Kurallar:
- Toplam veya oranları yeniden hesaplama; yalnızca verilen metrics sözlüğünü kullan.
- Yalnızca sağlanan metriklerden çıkarım yap.
- has_previous_period=false ise ASLA önceki ay veya dönem trendi iddiasında bulunma;
  period_comparison_note_tr alanında önceki dönem verisinin bulunmadığını açıkça belirt.
- Her içgörünün dayandığı metric_refs listesini metrics.metric_index anahtarlarından doldur.
- Gözlem (observation_tr) ile yorumu (interpretation_tr) ayrı alanlarda döndür.
- Eksik veri veya yaklaşık tutar varsa data_gaps alanına ekle.
- Yalnızca tanımlı AnalysisOutput JSON şemasına uygun çıktı üret.""",
    output_schema_name="AnalysisOutput",
)
