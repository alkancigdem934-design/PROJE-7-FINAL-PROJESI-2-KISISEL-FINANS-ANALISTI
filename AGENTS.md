# AGENTS.md — AI Finance Agent Uzman Ajan Ekibi ve Çalışma Kuralları

> **Son Güncelleme:** 26 Aralık 2026  
> **Durum:** FAZ 0 (Analiz ve Hazırlık)  
> **Ana Şartname:** `PROJECT_PLAN.md`

Bu doküman, **AI Finance Agent** platformunu geliştiren **Antigravity geliştirme ajan ekibini** (Agents 0–6) ve bunların çalışma protokolünü tanımlar.  
*(Not: Geliştirme ajan ekibi ile ürün içinde çalışma zamanında (runtime) çalışan LangGraph finans ajanları — Extraction, Categorization, Analysis, Risk, Savings Coach, Critic, Report — birbirinden ayrı katmanlardır. Detaylar için `MODEL_MATRIX.md` ve `ARCHITECTURE.md` dosyalarına bakın.)*

---

## 1. Geliştirme Ajan Ekibi (Antigravity Subagent Yapısı)

Antigravity, `define_subagent` ve `invoke_subagent` araçlarıyla gerçek çoklu uzman ajan (subagent) tanımlama, paralel çalıştırma ve orkestrasyon desteği sunar. Proje ekibi aşağıdaki 7 rolden oluşur:

| Ajan Kodu | Subagent Adı (`TypeName`) | Rol | Antigravity Model Katmanı | Yazma Yetkisi |
|---|---|---|---|---|
| **AGENT 0** | *(Ana Oturum / Coordinator)* | Chief Software Architect, Teknik Proje Yöneticisi & Orchestrator | Yüksek Muhakeme (Ana Oturum Modeli) | Tam (Koordinasyon ve entegrasyon) |
| **AGENT 1** | `ai-research-specialist` | AI Research & Model Specialist | `pro` | Salt okunur (`false`) |
| **AGENT 2** | `backend-database-specialist` | Backend & Database Specialist | `pro` | Aktif (`true`, FAZ 0'da salt okunur görev) |
| **AGENT 3** | `multi-agent-ai-engineer` | Multi-Agent AI Engineer | `inherit` *(en yüksek muhakeme/kodlama)* | Aktif (`true`, FAZ 0'da salt okunur görev) |
| **AGENT 4** | `frontend-uiux-specialist` | Frontend & UI/UX Specialist | `pro` | Aktif (`true`, FAZ 0'da salt okunur görev) |
| **AGENT 5** | `devops-security-engineer` | DevOps & Security Engineer | `pro` | Aktif (`true`, FAZ 0'da salt okunur görev) |
| **AGENT 6** | `qa-test-engineer` | QA & Test Engineer | `flash` *(hızlı & ekonomik)* | Aktif (`true`, FAZ 0'da salt okunur görev) |

---

## 2. Ajan Sorumlulukları ve Dosya Sahipliği (Ownership Boundaries)

Çakışan dosya değişikliklerini önlemek için her ajanın birincil sorumluluk alanı kesin olarak sınırlandırılmıştır:

### AGENT 0 — Chief Architect / Orchestrator
- **Görev:** Tüm fazları (FAZ 0–17) yönetmek, görevleri dağıtmak, ajan çıktılarını denetlemek, mimari bütünlüğü ve ortak sözleşmeleri korumak, çakışmaları çözmek, her faz sonunda kalite kapılarını doğrulamak, `STATUS.md` ve `DECISIONS.md` dosyalarını güncel tutmak, kullanıcı onayı olmadan sonraki faza geçmemek.
- **Sahip Olduğu Dosyalar:** `PROJECT_PLAN.md`, `AGENTS.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `STATUS.md`, `TASKS.md`, `MODEL_MATRIX.md`, `API_STRATEGY.md`, kök `package.json`, `pnpm-workspace.yaml`, `README.md`.

### AGENT 1 — AI Research & Model Specialist (`ai-research-specialist`)
- **Görev:** OpenAI, Google Gemini ve Anthropic Claude resmî API dokümantasyonlarını, model kimliklerini, fiyatlandırmalarını, token limitlerini, structured output özelliklerini ve deprecation takvimlerini doğrulamak; runtime ajanlar için model yönlendirme önerileri sunmak.
- **Kural:** Model kimliği veya fiyat asla tahmin edilmez; yalnızca resmî kaynaklar ve canlı API listeleme ile doğrulanmış veriler raporlanır.
- **Sorumlu Olduğu Doküman Girdileri:** `API_STRATEGY.md`, `MODEL_MATRIX.md` (runtime bölümü).

### AGENT 2 — Backend & Database Specialist (`backend-database-specialist`)
- **Görev:** Python 3.13 + FastAPI + `uv` backend mimarisi, 14 tablolu Supabase PostgreSQL şeması, migration yönetimi, Supabase JWT/JWKS doğrulaması, tüm tablolarda RLS politikaları, Pydantic v2 sözleşmeleri, OpenAPI ihracı ve sıfır `float` kullanan deterministik Finance Engine (`int` minor unit + `Decimal`).
- **Sahip Olduğu Dizinler:**
  - `services/ai-backend/app/api/`
  - `services/ai-backend/app/core/`
  - `services/ai-backend/app/finance/`
  - `services/ai-backend/app/repositories/`
  - `services/ai-backend/app/schemas/`
  - `services/ai-backend/app/security/`
  - `services/ai-backend/app/main.py`
  - `supabase/migrations/`, `supabase/seed.sql`
  - `packages/shared-contracts/` (OpenAPI çıktısı)

### AGENT 3 — Multi-Agent AI Engineer (`multi-agent-ai-engineer`)
- **Görev:** LangGraph orkestrasyon grafiği (`AnalysisGraphState`), insan-döngüsü (`interrupt`/`Command(resume=...)`) netleştirme akışı, sınırlı Critic revizyon döngüsü, `AsyncPostgresSaver` checkpoint yönetimi, `LLMProvider` soyutlama katmanı (OpenAI / Anthropic / Gemini), versiyonlu Prompt Manager, 7 runtime finans ajanı (Extraction, Categorization, Analysis, Risk, Savings Coach, Critic, Report), prompt injection savunması ve token/maliyet telemetrisi.
- **Sahip Olduğu Dizinler:**
  - `services/ai-backend/app/agents/`
  - `services/ai-backend/app/llm/`
  - `services/ai-backend/app/prompts/`
  - `services/ai-backend/app/workflows/`

### AGENT 4 — Frontend & UI/UX Specialist (`frontend-uiux-specialist`)
- **Görev:** Next.js App Router, React, TypeScript strict, Tailwind CSS v4, shadcn/ui, React Hook Form + Zod, Recharts grafikleri, `@supabase/ssr` cookie tabanlı oturum yönetimi, BFF Route Handler katmanı, Türkçe fintech SaaS arayüzü (Landing, Auth, Dashboard, AI Asistan, Analiz Sonucu, İşlemler, CSV İçe Aktarma, Bütçe/Hedefler, Raporlar, Ayarlar), erişilebilirlik ve mobil uyumluluk.
- **Sahip Olduğu Dizinler:**
  - `apps/web/**`

### AGENT 5 — DevOps & Security Engineer (`devops-security-engineer`)
- **Görev:** GitHub monorepo ve branch koruma kuralları, CI/CD iş akışları, Vercel dağıtım mimarisi (Vercel Services / Fluid Compute / Vercel Workflows), bölge hizalaması (`fra1` + `eu-central-1`), ortam değişkeni ve secret yönetişimi, RLS/CORS/CSP/CSRF/rate-limit denetimi, Sentry PII maskeleme, CSV/PDF güvenlik sınırları ve KVKK teknik hazırlık kontrol listesi.
- **Sahip Olduğu Dizinler:**
  - `.github/workflows/`, `.github/CODEOWNERS`, `.github/dependabot.yml`
  - `vercel.json` (veya `vercel.ts`), `.gitleaks.toml`, `.gitignore`, `.env.example`
  - `docs/SECURITY.md`

### AGENT 6 — QA & Test Engineer (`qa-test-engineer`)
- **Görev:** Pytest (unit + Finance Engine + API entegrasyon), Vitest (frontend bileşen/formatter), Playwright (uçtan uca akışlar), Supabase pgTAP RLS/IDOR izolasyon testleri, en az 50+ sentetik Türkçe örnekten oluşan Agent Evaluation veri seti, güvenlik testleri (prompt injection, CSV formül enjeksiyonu, silinmiş hesap rapor iptali) ve faz kalite kapısı denetimleri.
- **Sahip Olduğu Dizinler:**
  - `services/ai-backend/tests/**`
  - `apps/web/tests/**` (veya `__tests__/`, `e2e/`)
  - `supabase/tests/**`

---

## 3. Kesin Çalışma Kuralları

1. **Bağımsız Analiz, Kontrollü Entegrasyon:** Ajanlar görevlerini bağımsız analiz eder; çıktılar Agent 0 tarafından birleştirilir.
2. **Dosya Çakışma Yasağı:** Hiçbir ajan başka bir ajanın sahip olduğu dosyayı Agent 0 onayı olmadan değiştiremez; aynı dosyada eş zamanlı yazım yapılmaz.
3. **Önce Sözleşme (Contract-First):** Backend (Agent 2), AI (Agent 3) ve Frontend (Agent 4) kodlamaya geçmeden önce `packages/shared-contracts/` altındaki OpenAPI / Pydantic şemaları sabitlenir.
4. **Testten Geçmeyen Kod Tamamlanmış Sayılmaz:** Her faz sonunda `Ruff`, `mypy --strict`, `ESLint`, `Prettier`, `tsc --noEmit` ve ilgili test paketi yeşil olmadan faz kapanmaz.
5. **Kullanıcı Onay Kapısı:** Her fazın sonunda çalışma durdurulur, `STATUS.md` güncellenir ve kullanıcı onayı alınmadan bir sonraki faza geçilmez.
6. **Sıfır Gizli Bilgi Sızıntısı:** LLM API anahtarları, `SUPABASE_SECRET_KEY` veya `API_INTERNAL_SECRET` asla frontend koduna, `NEXT_PUBLIC_*` değişkenlerine, Git geçmişine veya loglara yazılmaz.
7. **Sıfır LLM Aritmetiği ve Sıfır Float Para Hesabı:** Tüm finansal toplamlar, oranlar ve sapmalar deterministik Finance Engine tarafından `int` minor unit (kuruş) ve `Decimal` ile hesaplanır.
8. **Güvenilmeyen Girdi İlkesi:** Kullanıcı metni ve CSV hücreleri güvenilmeyen veri kabul edilir; prompt injection, CSV formül enjeksiyonu ve XSS savunmaları zorunludur.
9. **Kullanıcı Onayı Olmadan Kalıcı İşlem Yok:** Ayıklanan işlemler, CSV içe aktarma kayıtları veya tasarruf aksiyonları kullanıcı açık onayı olmadan kalıcılaştırılmaz; banka bağlantısı veya ödeme/transfer işlemi MVP kapsamı dışındadır.
10. **Gereksiz Teknoloji Yasağı:** Streamlit kullanılmaz; plan dışı yeni servis veya paketler `DECISIONS.md` kaydı ve kullanıcı onayı olmadan eklenmez.
