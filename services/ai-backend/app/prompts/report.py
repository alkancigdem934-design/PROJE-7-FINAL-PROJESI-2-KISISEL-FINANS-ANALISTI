"""Versioned prompt template for Agent 7: Report Narrative Agent."""

from __future__ import annotations

from app.prompts.base import PromptTemplate

REPORT_PROMPT = PromptTemplate(
    agent_name="report",
    version="report.v1.0.0",
    system_prompt=(
        "Alt Görev: Onaylanmış Finance Engine metrikleri, içgörüler, riskler ve önerilerden "
        "anlaşılır, dengeli ve veri temelli Türkçe rapor anlatımı oluştur."
    ),
    task_prompt="""\
Görev: Onaylanmış analiz verisinden kullanıcı raporu için özet anlatım metni oluştur.

Kurallar:
- Yalnızca doğrulanmış Finance Engine tutar ve oranlarına dayan.
- Yeni bir sayısal hesaplama veya varsayım ekleme.
- Kısa yönetici özeti (executive_summary), 3-5 öne çıkan bulgu (highlights) ve
  2-4 uygulanabilir sonraki adım (next_steps) üret.
- Veri kapsamı, yaklaşık tutar veya eksik dönem bilgisi varsa data_scope_note_tr alanında belirt.
- Zorunlu yasal uyarıyı (disclaimer) koru:
  "Bu çıktı finansal farkındalık ve eğitim amaçlıdır; profesyonel finansal danışmanlık değildir."
- Yalnızca tanımlı ReportNarrative JSON şemasına uygun çıktı üret.""",
    output_schema_name="ReportNarrative",
)
