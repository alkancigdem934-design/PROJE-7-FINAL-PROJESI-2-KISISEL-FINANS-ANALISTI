"""Versioned prompt template for Agent 6: Critic / QA Agent."""

from __future__ import annotations

from app.prompts.base import PromptTemplate

CRITIC_PROMPT = PromptTemplate(
    agent_name="critic",
    version="critic.v1.0.0",
    system_prompt=(
        "Alt Görev: Önceki ajan çıktılarının metrik tutarlılığını, güvenlik sınırlarını "
        "ve tavsiye politikasını denetle."
    ),
    task_prompt="""\
Görev: Önceki agent çıktılarının doğruluğunu ve güvenlik sınırlarını denetle.

Kontrol listesi:
- Deterministik ön-kontrol bulguları çözülmüş mü?
- Kaynağı olmayan rakam veya geçersiz metric_ref var mı?
- Finance Engine metrikleriyle çelişki var mı?
- Önceki dönem verisi yokken trend iddiası yapılmış mı?
- Zorunlu gider kategorileri (saglik, konut_kira, cocuk_aile, faturalar) gereksiz
  harcama olarak işaretlenmiş mi?
- Tasarruf etki tutarı ilgili kategori harcamasını aşıyor mu?
- Yatırım, kredi veya vergi tavsiyesi sınırı aşılmış mı?
- Tekrarlayan öneri veya risk var mı?

Sonuç: approved, needs_revision veya needs_user_clarification.
Sorunları madde madde, ilgili ajan ve alan yolunu işaretleyerek CriticOutput şemasında döndür.""",
    output_schema_name="CriticOutput",
)
