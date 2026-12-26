# ARCHITECTURE.md — AI Finance Agent Sistem Mimarisi

> **Sürüm:** 1.0 (FAZ 0 Tasarım Temeli)  
> **Tarih:** 26 Aralık 2026  
> **Kaynaklar:** `PROJECT_PLAN.md`, Agent 1–6 FAZ 0 Teknik Tasarım Raporları

---

## 1. Yüksek Seviye Sistem Mimarisi

**AI Finance Agent**, doğal dildeki gelir/gider metinlerini, manuel işlemleri ve CSV içe aktarmalarını deterministik finans matematiği ve çok ajanlı LangGraph iş akışıyla analiz eden tam yığın (full-stack) bir kişisel finans farkındalık platformudur.

### Temel Mimari İlkeler
1. **Sıfır LLM Aritmetiği:** Toplam, oran, net nakit akışı, bütçe sapması, borç yükü ve hedef hesapları yalnızca deterministik Python `Finance Engine` tarafından `int` minor unit (kuruş) ve `Decimal` ile yapılır; binary `float` kullanılmaz.
2. **Sıfır İstemci Sırrı:** Next.js frontend hiçbir LLM API anahtarını, `SUPABASE_SECRET_KEY`'i veya `API_INTERNAL_SECRET`'i görmez ve LLM sağlayıcılarına doğrudan bağlanmaz.
3. **Çok Katmanlı Yetkilendirme (Defense-in-Depth):** Kullanıcı kimliği istemciden gelen `user_id` üzerinden değil; Next.js SSR cookie (`getUser()`) → FastAPI JWKS JWT doğrulaması → Supabase PostgreSQL RLS (`auth.uid() = user_id`) zincirinden elde edilir.
4. **Sözleşme Öncelikli (Contract-First):** FastAPI Pydantic v2 şemaları tek doğruluk kaynağıdır; OpenAPI çıktısı CI sürecinde `packages/shared-contracts/` altına ihraç edilerek TypeScript tipleri üretilir.
5. **Kullanıcı Onay Kapıları ve KVKK Veri Minimizasyonu:** Çıkarılan işlemler, CSV satırları ve öneriler kullanıcı onayı olmadan kalıcılaştırılmaz; LLM çağrısı öncesinde PII (TCKN, IBAN, kart no, ad, e-posta) maskelenir ve `raw_text` extraction sonrasında durumdan (state) temizlenir.

```mermaid
flowchart TD
    U["Kullanıcı (Tarayıcı)"] --> WEB["Next.js 16 App Router (Node.js / Fluid Compute)"]
    WEB --> AUTH["Supabase Auth (SSR Cookies / PKCE)"]
    WEB --> BFF["Next.js BFF Route Handlers (/api/v1/*)"]
    BFF -- "Private Service Binding + User JWT + X-Internal-Secret" --> API["FastAPI Backend (Python 3.13 / Fluid Compute)"]
    API --> JWT["JWKS JWT Verifier (ES256/RS256)"]
    JWT --> JOB["Async Job Dispatch (202 + job_id)"]
    JOB --> LG["LangGraph Orchestrator (AnalysisGraphState)"]
    LG --> EX["Agent 1: Extraction"]
    EX --> HITL{"Belirsizlik / Eksik Alan?"}
    HITL -- "Evet (max 2 tur)" --> INT["interrupt() -> needs_input"]
    INT -- "Command(resume)" --> EX
    HITL -- "Hayır" --> CAT["Agent 2: Categorization"]
    CAT --> FE["Deterministic Finance Engine (int kuruş + Decimal)"]
    FE --> AN["Agent 3: Financial Analysis"]
    AN --> RK["Agent 4: Risk & Anomaly"]
    RK --> SV["Agent 5: Savings Coach"]
    SV --> CR["Agent 6: Pre-Check + Critic QA"]
    CR -- "Revizyon (max 1)" --> AN
    CR -- "Onay / needs_review" --> RP["Agent 7: Report Narrative + Deterministik PDF"]
    LG --> LLM["LLMProvider Adapter (Structured Output)"]
    LLM --> OAI["OpenAI (Responses API)"]
    LLM --> ANT["Anthropic (output_config)"]
    LLM --> GEM["Google Gemini (google-genai)"]
    API --> DB[("Supabase PostgreSQL + RLS (eu-central-1)")]
    LG --> CHK[("Private langgraph Schema Checkpointer")]
    RP --> ST["Supabase Storage (Private Buckets: reports, imports)"]
    WEB -- "Signed Upload / Signed Download URL" --> ST
```

---

## 2. Monorepo ve Katman Yapısı

Paket yöneticileri: JS/TS için **`pnpm` workspace**, Python için **`uv`** (`uv.lock` sabitli, `pip`/`poetry` karıştırılmaz).

```text
ai-finance-agent/
├── apps/web/                     # Next.js 16 App Router, React 19, TS strict, Tailwind v4, shadcn/ui, Recharts
│   ├── proxy.ts                  # SSR cookie yenileme & route koruması (Edge runtime YOK)
│   ├── app/
│   │   ├── (marketing)/          # Landing, gizlilik & finansal uyarı
│   │   ├── (auth)/               # Login, Register, Reset, Verify
│   │   ├── (dashboard)/          # Dashboard, Assistant, Analysis/[job_id], Transactions, Import, Budgets, Reports, Settings
│   │   └── api/v1/               # BFF Route Handlers (Node.js runtime)
│   ├── components/               # ui/, layout/, charts/ (next/dynamic), finance/ (MoneyDisplay, AiBadge, Disclaimer)
│   ├── features/                 # Domain dilimleri
│   └── lib/                      # supabase/ (client.ts, server.ts), auth/, api-client/, money/, date/
├── services/ai-backend/          # Python 3.13 + FastAPI + LangGraph + Pydantic v2 + uv
│   ├── app/
│   │   ├── main.py               # create_app(), lifespan, error envelope
│   │   ├── core/                 # pydantic-settings, AppError, PII scrubber loglama
│   │   ├── api/v1/               # İnce HTTP router'lar (/api/v1/*)
│   │   ├── security/             # JWKS JWT verifier, internal secret, rate limiter, PII redactor
│   │   ├── schemas/              # Pydantic v2 DTO'lar (extra="forbid", MinorAmount)
│   │   ├── finance/              # %100 saf deterministik Finance Engine (sıfır I/O, sıfır LLM)
│   │   ├── repositories/         # User-JWT bağlı DB adaptörleri
│   │   ├── prompts/              # Versiyonlu PromptManager (base, extraction, categorization, analysis, risk, savings, critic, report)
│   │   ├── llm/                  # LLMProvider Protocol + OpenAI / Anthropic / Gemini adaptörleri
│   │   ├── agents/               # 7 runtime ajan tanımı ve yürütücüleri
│   │   └── workflows/            # LangGraph grafiği, AnalysisGraphState, AsyncPostgresSaver
│   └── tests/                    # unit/, integration/, security/, evals/ (50+ Türkçe sentetik vaka)
├── packages/shared-contracts/    # FastAPI OpenAPI JSON + üretilen TypeScript tipleri
├── supabase/
│   ├── migrations/               # Zaman damgalı SQL migration dosyaları
│   ├── seed.sql                  # Sentetik Türkçe demo & 15 standart kategori
│   └── tests/                    # pgTAP RLS & IDOR izolasyon testleri
├── docs/                         # SECURITY.md, API.md, ADR/
├── .github/workflows/            # ci.yml, security.yml, supabase-rls.yml
└── vercel.json                   # (veya vercel.ts) kök dizin "." ile Vercel Services yapılandırması
```

---

## 3. Çok Ajanlı (LangGraph) Orkestrasyon Mimarisi

- **Durum Modeli:** Dış grafik durumu `TypedDict` (`AnalysisGraphState`, `Annotated` reducer'larla), tüm alt veri sözleşmeleri değişmez (`frozen=True`, `extra="forbid"`) **Pydantic v2** modelleri.
- **İnsan-Döngüsü (HITL):** `extract_node` eksik tutar, belirsiz tarih veya eksik para birimi tespit ederse `analysis_jobs.status = 'needs_input'` olarak işaretlenir ve LangGraph `interrupt()` çağrılır. Kullanıcı yanıtı `POST /api/v1/analysis/{job_id}/clarifications` üzerinden `Command(resume=answers)` ile devam ettirilir (`MAX_CLARIFICATION_ROUNDS = 2`).
- **Deterministik Finans + Kanıt Bağlama:** `finance_engine_node` her metriğe benzersiz bir `metric_id` atar (örn. `cat_share:market`, `net_cashflow`). `analysis_node`, `risk_node` ve `savings_node` yalnızca bu `metric_id` referanslarına dayanabilir; `has_previous_period == False` ise trend iddiası üretilmesi engellenir.
- **Deterministik Ön-Kontrol + Critic:** LLM Critic çağrısından önce deterministik doğrulayıcı tüm sayısal tutarları, para birimlerini, `metric_id` varlığını ve tasarruf etki üst sınırlarını kontrol eder. Revizyon turu `MAX_REVISIONS = 1` ile sınırlıdır; eşik aşılırsa sistem güvenli kapanış (`needs_user_review = True`) yapar.
- **Checkpointer ve `raw_text` Temizliği:** `AsyncPostgresSaver` yalnızca sunucuya açık özel `langgraph` şemasında çalışır (Supabase Supavisor transaction pooler için `prepare_threshold=None` veya session pooler). `raw_text`, extraction tamamlandığında durumdan temizlenir (`None`); checkpoint kayıtları iş bitiminde/iptalde/TTL dolduğunda ve hesap silmede temizlenir.

---

## 4. Veritabanı ve Güvenlik Mimarisi (Supabase PostgreSQL + RLS)

- **14 Ana Tablo:** `profiles`, `financial_accounts`, `categories` (15 standart sistem kategorisi + kullanıcı özel), `transactions`, `budgets`, `savings_goals`, `analysis_jobs`, `analysis_results`, `agent_runs`, `recommendations`, `imports`, `reports`, `user_consents`, `audit_events`.
- **Parasal Bütünlük:** Tüm tutarlar `amount_minor BIGINT` (pozitif büyüklük, `CHECK (amount_minor > 0)`), yanında `currency CHAR(3)` ve ISO 4217 ondalık haritası (`TRY=2`, `USD=2`, `EUR=2`). Muhasebe formülü: `total_outflow_minor = expense + debt_payment`, `net_cashflow_minor = income - total_outflow_minor`, `saving` ayrı takip edilir.
- **RLS ve Çapraz Kiracı Koruması:** Tüm 14 tabloda `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`, `anon` rolünden tüm özel erişimler kaldırılır, politikalar `TO authenticated` ve `(select auth.uid()) = user_id` ile tanımlanır. Alt tablolarda (`analysis_results`, `agent_runs`, `recommendations`) bileşik yabancı anahtar (`(job_id, user_id) -> analysis_jobs(id, user_id)`) ile çapraz kullanıcı eklemesi DB düzeyinde imkânsız hâle getirilir.
- **Storage İzolasyonu:** `imports` ve `reports` bucket'ları tamamen private'tır (`{auth.uid()}/{id}.ext`); CSV yüklemeleri Vercel 4.5 MB gövde limitini aşmamak için doğrudan kısa ömürlü imzalı upload URL ile yapılır, PDF indirmeleri 60–300 sn ömürlü imzalı URL ile sunulur.

---

## 5. Vercel + Supabase Dağıtım Topolojisi (2026 Güncel)

- **Bölge Hizalaması:** Vercel Functions **`fra1` (Frankfurt)** + Supabase **`eu-central-1` (Frankfurt)** — Türkiye'den en düşük gecikme (~30–50 ms) ve sıfır kıtalararası DB gecikmesi.
- **Çalışma Zamanları (Runtime):**
  - **Next.js Frontend & BFF:** **Node.js 26 LTS** üzerinde **Fluid Compute** (Edge runtime kullanılmaz; Next.js 16.3+ üzerinde desteklenmez; streaming/SSE ve `proxy.ts` Node.js üzerinde sıfır yapılandırmayla çalışır).
  - **FastAPI Backend:** **Python 3.13** üzerinde **Fluid Compute** (standart 500 MB paket limiti, gerekirse Large Functions Beta 5 GB; varsayılan 300s timeout Hobby dahil, Pro'da 800s GA / 1800s extended beta).
- **Aşama A (MVP — Önerilen Başlangıç):** Tek Vercel projesi içinde **Vercel Services (Beta)** ile `frontend` (`apps/web`) + özel (private) `backend` (`services/ai-backend`). `backend` için üst düzey public rewrite açılmaz; yalnızca Next.js BFF üzerinden özel servis bağlaması (`BACKEND_INTERNAL_URL`) + `X-Internal-Secret` + kullanıcı JWT ile erişilir. *(Beta riskini azaltmak için FastAPI standart ASGI `app.main:app` olarak yazılır; gerektiğinde sıfır kod değişikliğiyle ayrı Vercel projesine taşınabilir.)*
- **Aşama B (Üretim Ölçekleme Yolu):** Uzun süren ve kullanıcı netleştirmesi (HITL) bekleyen çok adımlı analizler için TypeScript **Vercel Workflows (GA, Workflow SDK 5)** devreye alınır (`"use step"` adımları private binding ile Python ajan düğümlerini çağırır, `createHook()`/`resumeHook()` ile sıfır boşta işlem maliyetiyle bekleme yapılır).

---

## 6. Güvenlik, Gözlemlenebilirlik ve KVKK Mimarisi

- **Üç Katmanlı Rate Limiting:** Vercel Firewall (DDoS + per-IP WAF kuralları) → Vercel BotID (auth & `/api/v1/analysis`) → Uygulama katmanı kullanıcı bazlı analiz kotası ve eşzamanlı iş limiti (maks 2 aktif job).
- **HTTP Güvenliği:** Phased CSP (`Report-Only` → enforced), `HSTS`, `X-Content-Type-Options: nosniff`, `frame-ancestors 'none'`, mutasyon yapan BFF rotalarında `Origin` CSRF kontrolü, private backend sayesinde tarayıcıdan FastAPI'ye CORS kapalı (`allow_origins=[]`).
- **Sentry & Log Hijyeni:** `sendDefaultPii: false`; `beforeSend` scrubber'ı `Authorization`, `Cookie`, `X-Internal-Secret`, TCKN, IBAN, kredi kartı PAN, e-posta, API anahtarı önekleri ve `raw_text` alanlarını maskeler.
- **KVKK (6698 Sayılı Kanun) Teknik Hazırlığı:** Ayrıntılı aydınlatma ve açık rıza kayıtları (`user_consents`, sunucu tarafı `403 CONSENT_REQUIRED` kapısı), LLM öncesi PII redaksiyonu, Madde 11 veri dışa aktarma (ZIP: JSON + formül-güvenli CSV), atomik hesap ve Storage silme akışı (silme sonrası eski PDF imzalı URL'sinin `404` dönmesi doğrulanır) ve saklama/imha süreleri (**Vercel Schedules** ile otomatik temizlik). *(Not: Türkiye'de canlıya alınmadan önce yurt dışına aktarım ve aydınlatma/rıza metinleri için KVKK hukuk danışmanı incelemesi zorunludur.)*
