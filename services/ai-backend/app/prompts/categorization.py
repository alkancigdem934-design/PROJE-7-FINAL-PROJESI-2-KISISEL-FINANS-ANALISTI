"""Versioned prompt template for Agent 2: Categorization Agent."""

from __future__ import annotations

from app.prompts.base import PromptTemplate

CATEGORIZATION_PROMPT = PromptTemplate(
    agent_name="categorization",
    version="categorization.v1.0.0",
    system_prompt=(
        "Alt Görev: Çıkarılmış finansal işlem kayıtlarını standart 15 kategori sözlüğüne göre "
        "sınıflandır ve her atama için 0 ile 1 arasında güven puanı üret."
    ),
    task_prompt="""\
Görev: Verilen finansal işlem kayıtlarını tanımlı kategori sözlüğüne göre sınıflandır.

Standart kategori slug listesi:
konut_kira, faturalar, market_gida, restoran_yemek, ulasim, saglik, egitim, cocuk_aile,
giyim_bakim, eglence, abonelikler, borc_kredi, tasarruf, vergi_resmi, diger.

Kurallar:
- Her işlem için tek ana kategori slug'ı seç.
- Emin değilsen veya açıklama belirsizse ("Elden ödeme", "POS 1234", "Muhtelif" vb.)
  "diger" seç, confidence < 0.70 ver ve needs_user_review=true işaretle.
- İşlem açıklamasını değiştirme.
- Kategori gerekçesini (rationale_tr) kısa ve nesnel tut.
- Confidence değerini 0 ile 1 arasında döndür.
- Kişisel değer yargısı üretme.
- Yalnızca tanımlı CategorizationOutput JSON şemasına uygun çıktı üret.""",
    output_schema_name="CategorizationOutput",
)
