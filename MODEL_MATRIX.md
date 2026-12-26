# MODEL_MATRIX.md — Ajan, Görev ve Model Eşleştirme Matrisi

> **Son Güncelleme:** 26 Aralık 2026  
> **Kritik Ayrım:** Bu doküman iki tamamen ayrı model katmanını açıkça ayırır:  
> 1. **Antigravity Geliştirme Ajan Modelleri** (kodu tasarlayan, yazan ve test eden IDE/subagent modelleri).  
> 2. **Ürün Çalışma Zamanı (Runtime) LLM Sağlayıcı Modelleri** (uygulama çalıştığında kullanıcı finans metinlerini analiz eden OpenAI / Anthropic / Google Gemini API modelleri).

---

## BÖLÜM A — Antigravity Geliştirme Ajan Model Matrisi (Agents 0–6)

Antigravity `invoke_subagent` arayüzünde standart desteklenen model katmanları: `inherit` (ana oturum modeli), `pro` (karmaşık muhakeme ve kodlama), `flash` (hızlı ve dengeli/ekonomik) ve `flash_lite` (en hafif/yüksek hacimli görevler).

| Geliştirme Ajanı | Subagent `TypeName` | Birincil Görev Profili | Seçilen Antigravity Model Katmanı | Gerekçe | Alternatif (Kota/Erişim Durumunda) |
|---|---|---|---|---|---|
| **AGENT 0** — Chief Architect / Orchestrator | Ana Oturum | Mimari kararlar, faz koordinasyonu, kod/güvenlik denetimi, entegrasyon | **Yüksek Muhakeme Ana Model** *(oturum ayarlı üst seviye Gemini modeli)* | En güçlü muhakeme ve uzun bağlam kapasitesiyle tüm proje tutarlılığını yönetir. | `pro` |
| **AGENT 1** — AI Research & Model Specialist | `ai-research-specialist` | Resmî dokümantasyon doğrulama, fiyat/limit karşılaştırma, model yönlendirme | **`pro`** | Çoklu sağlayıcı teknik dokümanlarını karşılaştırmak ve deprecation risklerini yakalamak için yüksek analiz kalitesi gerekir. | `inherit` |
| **AGENT 2** — Backend & Database Specialist | `backend-database-specialist` | FastAPI, Supabase PostgreSQL (14 tablo), RLS, JWT/JWKS, Finance Engine (`Decimal`) | **`pro`** | Kritik veri bütünlüğü, SQL güvenliği ve deterministik finansal hesaplama için güçlü kodlama ve teknik muhakeme gerekir. | `inherit` |
| **AGENT 3** — Multi-Agent AI Engineer | `multi-agent-ai-engineer` | LangGraph state machine, checkpoint/interrupt, `LLMProvider`, 7 runtime ajan, prompt güvenliği | **`inherit`** *(en yüksek muhakeme/kodlama)* | En karmaşık asenkron orkestrasyon, şema doğrulama ve LLM güvenlik sınırlarını geliştirir. | `pro` |
| **AGENT 4** — Frontend & UI/UX Specialist | `frontend-uiux-specialist` | Next.js App Router, TypeScript strict, Tailwind CSS v4, shadcn/ui, Recharts, Türkçe UX | **`pro`** | Modern React 19 / Next.js 16 SSR mimarisi, erişilebilir fintech arayüzü ve hassas Türkçe para/tarih girişi için yüksek kod kalitesi gerekir. | `flash` *(küçük stil/metin düzeltmeleri için)* |
| **AGENT 5** — DevOps & Security Engineer | `devops-security-engineer` | Vercel Services/Workflows, CI/CD, secret yönetişimi, RLS/CORS/CSP/CSRF, Sentry, KVKK | **`pro`** | Güvenlik mimarisi ve üretim dağıtım risk analizinde hata toleransı sıfırdır; güçlü muhakeme gerekir. | `inherit` |
| **AGENT 6** — QA & Test Engineer | `qa-test-engineer` | Pytest, Vitest, Playwright, pgTAP RLS, 50+ sentetik Türkçe eval seti, faz kontrol listeleri | **`flash`** | Yüksek hacimli test senaryosu üretimi, dokümantasyon/kalite denetimi ve tekrarlı QA görevlerinde hızlı ve maliyet-etkin çözüm sağlar. | `pro` *(karmaşık güvenlik/yarış durumu hata ayıklamasında)* |

**Maliyet ve Kalite Yönlendirme Prensibi:**
- Her görev için en pahalı model kullanılmaz; rutin test, şablon ve kontrol listesi işleri `flash` katmanına yönlendirilir.
- Bir model katmanına geçici kota/erişim engeli oluşursa alternatif katmana geçiş Agent 0 tarafından `STATUS.md` ve kullanıcı raporunda açıkça bildirilir.

---

## BÖLÜM B — Ürün Çalışma Zamanı (Runtime) Finans Ajanları Model Matrisi

> **Önemli:** Aşağıdaki model kimlikleri 26 Aralık 2026 itibarıyla resmî sağlayıcı dokümantasyonlarından doğrulanmıştır. Kod içine sabitlenmez; tamamı ortam değişkenlerinden okunur ve Faz 5 öncesinde canlı API hesap erişimi (`models.list`) ile tekrar doğrulanır.

| Runtime Bileşeni | Katman | Birincil: OpenAI (Önerilen MVP) | Yedek: Anthropic (Önerilen 2.) | Opsiyonel: Google Gemini | Thinking / Effort | Max Output Token | Timeout | Retry | Env Değişkeni (Örnek OpenAI) |
|---|---|---|---|---|---|---|---|---|---|
| **Orchestrator (LangGraph)** | Deterministik | *LLM kullanmaz* | *LLM kullanmaz* | *LLM kullanmaz* | — | — | — | — | — |
| **1. Extraction Agent** | Hızlı / Düşük Maliyet | `gpt-6-luna` | `claude-haiku-5-5` | `gemini-3.5-flash-lite` | `none` / `low` | 2,048 | 15s | 2 | `OPENAI_MODEL_EXTRACTION` |
| **2. Categorization Agent** | Hızlı / Düşük Maliyet | `gpt-6-luna` | `claude-haiku-5-5` | `gemini-3.5-flash-lite` | `none` / `low` | 1,536 | 15s | 2 | `OPENAI_MODEL_CATEGORIZATION` |
| **Finance Engine** | Deterministik | *LLM kullanmaz (`Decimal` / kuruş)* | *LLM kullanmaz* | *LLM kullanmaz* | — | — | — | 0 | — |
| **3. Financial Analysis Agent** | Dengeli | `gpt-6.2-sol` | `claude-sonnet-5-6` | `gemini-3.8-flash` | `medium` | 3,072 | 30s | 2 | `OPENAI_MODEL_ANALYSIS` |
| **4. Risk & Anomaly Agent** | Kural + Dengeli | `gpt-6.2-sol` *(eval sonrası `gpt-6.1-terra` adayı)* | `claude-sonnet-5-6` | `gemini-3.8-flash` | `medium` | 2,560 | 30s | 2 | `OPENAI_MODEL_RISK` |
| **5. Savings Coach Agent** | Dengeli / Güçlü | `gpt-6.2-sol` *(zor vaka → `gpt-6.3-astra`)* | `claude-sonnet-5-6` *(zor → `claude-opus-5-6`)* | `gemini-3.8-flash` *(zor → `gemini-4-carbon`)* | `medium` *(zor: `high`)* | 3,584 | 40s | 2 | `OPENAI_MODEL_SAVINGS` |
| **6. Critic / QA Agent** | Deterministik Ön Kontrol + Hızlı/Orta | `gpt-6.1-terra` *(veya eval sonrası `gpt-6-luna`)* | `claude-haiku-5-5` | `gemini-3.5-flash-lite` | `low` / `medium` | 2,048 | 20s | 1 (+1 repair) | `OPENAI_MODEL_CRITIC` |
| **7. Report Narrative Agent** | Dengeli / Yazım | `gpt-6.1-terra` *(veya `gpt-6.2-sol`)* | `claude-sonnet-5-6` | `gemini-3.8-flash` | `low` | 3,072 | 30s | 2 | `OPENAI_MODEL_REPORT` |

---

## BÖLÜM C — Analiz Başına Tahmini Maliyet ve Bütçe Sınırları

Mutlu yol (retry ve aşırı reasoning token hariç, ortalama kişisel finans metni):
- **Primary OpenAI (`gpt-6-luna` + `gpt-6.2-sol` + `gpt-6.1-terra`):** ~**0.063 USD / analiz** *(Critic `gpt-6-luna` seçilirse ~0.057 USD)*
- **Fallback Anthropic (`claude-haiku-5-5` + `claude-sonnet-5-6`):** ~**0.065 USD / analiz**
- **Opsiyonel Google Gemini (1 Ocak 2027 standart tarife ile `gemini-3.5-flash-lite` + `gemini-3.8-flash`):** ~**0.054 USD / analiz**

**Sert Maliyet ve Döngü Koruma Limitleri:**
- Maksimum netleştirme (clarification) turu: **2**
- Maksimum Critic revizyon turu: **1** *(yapılandırılabilir üst sınır ≤ 2)*
- Maksimum LLM çağrı sayısı / analiz işi: **10** (mutlu yol 7 + maks 1 Critic revizyonu + sınırlı şema onarım)
- Maksimum şema onarım (schema-repair) denemesi / adım: **1**
- Yumuşak maliyet uyarısı (telemetri): **0.15 USD / job**
- Sert maliyet durdurma eşiği (`budget_exceeded` → `needs_review`): **0.35–0.50 USD / job**
- Maksimum girdi token penceresi: her çağrı ≤ 16K–32K token (Anthropic 100K ve OpenAI 272K uzun bağlam fiyat kırılım eşiklerinin çok altında kalınır).
