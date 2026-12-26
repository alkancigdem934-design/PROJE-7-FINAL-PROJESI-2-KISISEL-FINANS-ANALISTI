# API_STRATEGY.md — LLM Sağlayıcıları, Doğrulanmış Modeller ve API Stratejisi

> **Doğrulama Tarihi:** 26 Aralık 2026  
> **Sorumlu Ajanlar:** Agent 1 (AI Research & Model Specialist) · Agent 3 (Multi-Agent AI Engineer) · Agent 0 (Onay)  
> **Kural:** Model kimlikleri kod içine gömülmez; tüm çağrılar `LLMProvider` adaptörü üzerinden yapılır ve Faz 5 öncesinde kullanıcı API hesaplarında canlı `models.list` + structured output smoke testi ile doğrulanır.

---

## 1. Sağlayıcı Seçimi ve Çoklu Sağlayıcı Mimarisi

- **Birincil Sağlayıcı (MVP):** **OpenAI** (`DEFAULT_LLM_PROVIDER=openai`) — Responses API ile yerel katı JSON Schema (`strict: true`) desteği, çok düşük maliyetli extraction katmanı (`gpt-6-luna`) ve güçlü Türkçe dengeli analiz (`gpt-6.2-sol`).
- **Yedek Sağlayıcı (Faz 5 İkinci Adaptör):** **Anthropic** (`FALLBACK_LLM_PROVIDER=anthropic`) — `claude-haiku-5-5` + `claude-sonnet-5-6` ile OpenAI'a çok yakın maliyet/kalite profili ve `output_config.format` ile yerel structured output desteği.
- **Üçüncü Opsiyonel Sağlayıcı:** **Google Gemini** (`google-genai` SDK) — `gemini-3.5-flash-lite` + `gemini-3.8-flash` (üretimde mutlaka **Paid Tier** veri gizliliği koşuluyla).
- **Tembel (Lazy) Başlatma:** API anahtarı tanımlı olmayan sağlayıcı uygulamanın açılmasını engellemez; yalnızca ilgili sağlayıcı aktif seçildiğinde açık yapılandırma hatası (`ProviderNotConfiguredError`) üretir.

---

## 2. Doğrulanmış Güncel Modeller ve Fiyatlandırma (26 Aralık 2026)

### 2.1 OpenAI API (`developers.openai.com`)
*Kısa bağlam tarifesi ≤272K input token için geçerlidir (>272K Long Context tarifesi ~2× maliyetlidir; uygulamamız her çağrıyı ≤32K altında tutar).*

| Model ID | Durum | Bağlam / Max Çıktı | Giriş / 1M Token | Çıkış / 1M Token | Önerilen Kullanım |
|---|---|---|---|---|---|
| `gpt-6-luna` | Aktif | 1.05M / 128K | 0.10 USD | 0.50 USD | Extraction, Categorization, yüksek hacimli hafif görevler |
| `gpt-6.1-terra` | Aktif | 1.05M / 128K | 1.00 USD | 5.00 USD | Critic, Report Narrative, hızlı görsel/metin görevleri |
| `gpt-6.2-sol` | Aktif | 1.05M / 128K | 2.00 USD | 10.00 USD | Financial Analysis, Risk & Anomaly, Savings Coach |
| `gpt-6.3-astra` | Aktif (Frontier) | 1.05M / 128K | 8.00 USD | 40.00 USD | MVP'de varsayılan kullanılmaz; yalnızca karmaşık benchmark/eval karşılaştırması |

### 2.2 Anthropic Claude API (`platform.claude.com`)

| Model ID | Durum | Bağlam / Max Çıktı | Giriş / 1M Token | Çıkış / 1M Token | Önerilen Kullanım |
|---|---|---|---|---|---|
| `claude-haiku-5-5` | Aktif | 1M / 128K | 0.10 USD *(≤100K)* / 0.50 USD *(>100K)* | 0.50 USD *(≤100K)* / 2.50 USD *(>100K)* | Extraction, Categorization, Critic (yedek) |
| `claude-sonnet-5-6` | Aktif | 1M / 128K | 2.00 USD | 10.00 USD | Financial Analysis, Risk, Savings Coach, Report (yedek) |
| `claude-opus-5-6` | Aktif (Frontier) | 1M / 128K | 4.00 USD | 20.00 USD | Karmaşık muhakeme/eval kıyaslaması |
| `claude-fable-5-2` | Aktif (Frontier) | 1M / 128K | 8.00 USD | 40.00 USD | MVP için gereksiz/pahalı; kullanılmaz |

### 2.3 Google Gemini API (`ai.google.dev`)

| Model ID | Durum | Bağlam / Max Çıktı | Giriş / 1M Token | Çıkış / 1M Token | Not / Uyarı |
|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | Aktif | 1M / 65K | 0.30 USD | 2.50 USD | Extraction/Categorization için plan dışı önerilen ekonomik seçenek |
| `gemini-3.8-flash` | Aktif | 1M / 65K | 0.75 USD → **1.50 USD (1 Oca 2027)** | 3.75 USD → **7.50 USD (1 Oca 2027)** | **Fiyat uyarısı:** 1 Ocak 2027'de standart tarifeye (2×) geçer; bütçe 1.50/7.50 USD üzerinden hesaplanır |
| `gemini-helium` | Aktif | 1M / 65K | 1.50 USD | 7.50 USD | Hızlı/yüksek hacimli alternatif |
| `gemini-4-neon` | Aktif | 1M / 65K | 3.00 USD | 15.00 USD | Hızlı üst seviye muhakeme |
| `gemini-4-carbon` | Aktif | 1M / 65K | 4.00 USD | 20.00 USD | Üst seviye muhakeme (`gemini-4-argon` yerine) |
| `gemini-4-argon` | **DEPRECATED (15 Ara 2026)** | — | — | — | **KULLANILMAYACAK.** Yeni projelere kapalı; eski projeler otomatik `gemini-4-carbon`'a yönleniyor |
| `gemini-3.8-live` | Aktif (Live API) | 128K / 64K | 0.75 USD (text) / 3.00 USD (audio) | 4.50 USD (text) / 12.00 USD (audio) | MVP kapsam dışı (gerçek zamanlı ses/video) |

---

## 3. Kullanımdan Kaldırılmış / Kaçınılacak Eski Model ve SDK'lar

| Sağlayıcı | Emekli / Kapanacak Öğe | Tarih | Zorunlu Alternatif |
|---|---|---|---|
| **OpenAI** | `gpt-3.5-*`, `gpt-4`, `o1`, `o3-mini`, `o4-mini`, `gpt-5*`, `o3*` | Eki–Ara 2026 (Emekli) | `gpt-6-luna` / `gpt-6.2-sol` |
| **OpenAI** | `gpt-4o`, `gpt-4o-mini`, `gpt-4.1`, `gpt-4.1-mini` | **14 Ocak 2027 (Kapanış)** | `gpt-6-*` ailesi |
| **OpenAI** | `Assistants API` | Sunset | **Responses API** (`v1/responses`) |
| **Google** | `google-generativeai` Python paketi | Deprecated | **`google-genai`** SDK |
| **Google** | `gemini-4-argon` | **15 Aralık 2026 (Deprecated)** | `gemini-4-carbon` veya `gemini-4-neon` |
| **Google** | `gemini-2.5-pro` / `gemini-2.5-flash` | Ara 2026 (Auto-route) | Açık `gemini-3.8-flash` / `gemini-3.5-flash-lite` |
| **Anthropic** | `claude-3-*`, `claude-sonnet-4*`, `claude-opus-4*` | 2026 (Emekli) / `opus-4-5` **22 Oca 2027** | `claude-haiku-5-5` / `claude-sonnet-5-6` / `claude-opus-5-6` |
| **Anthropic** | Ham `output_format` üst-düzey parametresi | Deprecated | `output_config={"format": {"type": "json_schema", ...}}` veya `client.messages.parse()` |

---

## 4. SDK Kullanımı ve Çift Katmanlı Structured Output

Her sağlayıcı adaptörü ortak `LLMProvider` protokolünü uygular:

1. **OpenAI (`openai` Python SDK v3.x):**
   - `client.responses.parse(model=..., input=..., text_format=PydanticModel)` veya strict `json_schema`.
   - Yanıt `response.output_parsed` üzerinden okunur, ayrıca uygulama katmanında Pydantic v2 `model_validate` (`extra="forbid"`) ile doğrulanır.
2. **Anthropic (`anthropic` Python SDK v2.x):**
   - `client.messages.parse(..., output_format=PydanticModel)` veya ham API'de `output_config={"format": {"type": "json_schema", "schema": ...}}`.
   - `stop_reason` kontrol edilir (`max_tokens` veya `schema_enforcement_failed` durumları yakalanır).
3. **Google Gemini (`google-genai` Python SDK v3.x):**
   - `client.models.generate_content(model=..., contents=..., config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=PydanticModel, temperature=0.1))`.
   - `response.parsed is None` durumu mutlaka kontrol edilir.

---

## 5. Hata Yönetimi, Retry ve Fallback Kuralları

| Hata Sınıfı | Retry | Cross-Provider Fallback | Davranış |
|---|---|---|---|
| `404` / Geçersiz `model_id` | **Yok** | **Yok** | Açık `InvalidModelConfigError` (asla sessiz rastgele model değişimi yok) |
| `401` / `403` Yetki / API Key | **Yok** | **Yok** | Güvenli hata kodu + ops uyarısı (anahtar loglanmaz) |
| `400` Geçersiz şema/parametre | **Yok** | **Yok** | Uygulama hatası olarak yakalanır |
| Bozuk JSON / Pydantic `ValidationError` | **Maks 1 kez** schema-repair | Yok | Onarım başarısızsa `StructuredOutputError` → `needs_review` |
| `429` Rate Limit | `Retry-After` ile maks 2 deneme (≤10s) | Yalnızca tanımlı & eval'den geçmiş `FALLBACK_LLM_PROVIDER` | Telemetry'de `fallback_used=true` kaydedilir |
| `5xx` / Timeout | Jitter'lı exponential backoff (1–2 deneme) | Yalnızca tanımlı `FALLBACK_LLM_PROVIDER` | Kısmi tamamlanmış adımlar checkpoint'te korunur |

---

## 6. Veri Gizliliği, Kota ve Canlı Doğrulama Gereksinimleri

1. **Ücretsiz Katman Yasağı:** Google AI Studio Free Tier kullanıcı verisini model iyileştirmede kullanabileceğinden üretimde yalnızca **Paid Tier** ve **Zero Data Retention / eğitim dışı (no-training)** API koşulları geçerli hesaplar kullanılır.
2. **LLM Öncesi PII Maskeleme:** Kullanıcı adı, e-posta, TCKN, IBAN, kart/hesap numarası LLM çağrılarına gönderilmeden önce deterministik filtreyle maskelenir.
3. **Maliyet Kontrolü:** Her sağlayıcı panelinde aylık sert harcama limiti (Dev: 5–10 USD, Prod: bütçeye göre hard cap) ve %50/%80 uyarıları tanımlanır.
4. **Opsiyonel İleri Aşama (ADR Değerlendirmesi):** İleride birden fazla sağlayıcıyı tek uç nokta, OIDC kimlik doğrulama, bütçe limiti ve ZDR ile yönetmek için **Vercel AI Gateway** adaptörü eklenebilir; MVP'de `LLMProvider` soyutlaması doğrudan sağlayıcı SDK'larıyla başlar.
5. **Faz 5 Öncesi Zorunlu Canlı Test:** Kullanıcı API anahtarlarını `.env.local` içine girdikten sonra `models.list` smoke script'i ile her seçili model ID'sinin hesap erişimi, structured output uyumu ve latency'si canlı doğrulanır.
