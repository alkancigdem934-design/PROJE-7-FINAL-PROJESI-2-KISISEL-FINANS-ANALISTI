# DATABASE_SCHEMA.md — Supabase PostgreSQL Veri Şeması (20 Tablo)

> **Sürüm:** 1.0 · **Tarih:** 26 Aralık 2026  
> **Motor:** PostgreSQL 15+ (Supabase Free Tier, `eu-central-1`)  
> **Migrasyonlar:**  
> - `supabase/migrations/20261226000001_initial_schema.sql` (14 çekirdek tablo + `imports`/`reports` bucket'ları)  
> - `supabase/migrations/20261226000002_integration_tables_and_storage.sql` (6 entegrasyon tablosu + `financial-reports`/`uploaded-documents` bucket'ları)  
> - `supabase/seed.sql` (15 standart Türkçe sistem kategorisi)

---

## 1. Para Birimi ve Sayısal Hassasiyet Kuralları

Tüm parasal alanlar **floating-point (`FLOAT`/`DOUBLE`) kullanmadan** tamsayı minor unit (**kuruş / cent**) ve ISO 4217 para birimi koduyla saklanır:

- **Tutar tipi:** `BIGINT` (ör. `15.420,75 TRY` → `1542075`).
- **Pozitiflik kısıtı:** İşlem ve limit tutarlarında `CHECK (amount_minor > 0)` / `CHECK (limit_minor > 0)` / `CHECK (target_minor > 0)`; bakiye veya hedef birikim alanlarında `>= 0` (açılış bakiyesi eksi olabilir).
- **Para birimi:** `CHAR(3) NOT NULL DEFAULT 'TRY' CHECK (currency ~ '^[A-Z]{3}$')`.
- **Tarih / zaman:** İşlem ve dönem günleri `DATE`; denetim/sistem zaman damgaları `TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())`.
- **Ayrılmış şema:** `langgraph` şeması yalnızca checkpointer içindir; `PUBLIC, anon, authenticated` rollerinden tamamen kapatılmıştır.

---

## 2. Varlık-İlişki (ER) Diyagramı

```mermaid
erDiagram
    AUTH_USERS ||--o| PROFILES : "id -> id (CASCADE)"
    AUTH_USERS ||--o| USER_SETTINGS : "id -> user_id (CASCADE)"
    AUTH_USERS ||--o{ FINANCIAL_ACCOUNTS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ CATEGORIES : "custom user_id (NULL=system)"
    AUTH_USERS ||--o{ ANALYSIS_JOBS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ IMPORTS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ TRANSACTIONS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ INCOME : "user_id (CASCADE)"
    AUTH_USERS ||--o{ EXPENSES : "user_id (CASCADE)"
    AUTH_USERS ||--o{ BUDGETS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ SAVINGS_GOALS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ REPORTS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ FINANCIAL_REPORTS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ AI_ANALYSIS_HISTORY : "user_id (CASCADE)"
    AUTH_USERS ||--o{ UPLOADED_DOCUMENTS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ USER_CONSENTS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ AUDIT_EVENTS : "user_id (CASCADE)"

    FINANCIAL_ACCOUNTS ||--o{ TRANSACTIONS : "(id, user_id) composite FK"
    FINANCIAL_ACCOUNTS ||--o{ INCOME : "(id, user_id) composite FK"
    FINANCIAL_ACCOUNTS ||--o{ EXPENSES : "(id, user_id) composite FK"

    CATEGORIES ||--o{ TRANSACTIONS : "category_id (SET NULL)"
    CATEGORIES ||--o{ INCOME : "category_id (SET NULL)"
    CATEGORIES ||--o{ EXPENSES : "category_id (SET NULL)"
    CATEGORIES ||--o{ BUDGETS : "category_id (RESTRICT)"

    IMPORTS ||--o{ TRANSACTIONS : "(id, user_id) composite FK"

    ANALYSIS_JOBS ||--o{ TRANSACTIONS : "(id, user_id) composite FK"
    ANALYSIS_JOBS ||--o| ANALYSIS_RESULTS : "(id, user_id) composite FK (CASCADE)"
    ANALYSIS_JOBS ||--o{ AGENT_RUNS : "(id, user_id) composite FK (CASCADE)"
    ANALYSIS_JOBS ||--o{ RECOMMENDATIONS : "(id, user_id) composite FK (CASCADE)"
    ANALYSIS_JOBS ||--o{ REPORTS : "(id, user_id) composite FK (SET NULL)"
    ANALYSIS_JOBS ||--o{ FINANCIAL_REPORTS : "(id, user_id) composite FK (SET NULL)"
    ANALYSIS_JOBS ||--o{ AI_ANALYSIS_HISTORY : "(id, user_id) composite FK (SET NULL)"

    PROFILES {
        uuid id PK
        text display_name
        char3 preferred_currency
        text locale
        bigint monthly_income_target_minor
        bool onboarding_completed
    }
    USER_SETTINGS {
        uuid user_id PK
        char3 default_currency
        text timezone
        text locale
        bool ai_processing_consent
        bool email_notifications
        text preferred_llm_provider
    }
    FINANCIAL_ACCOUNTS {
        uuid id PK
        uuid user_id FK
        text name
        text account_type
        char3 currency
        bigint opening_balance_minor
    }
    CATEGORIES {
        uuid id PK
        uuid user_id FK
        text slug
        text name_tr
        text kind
        bool is_system
    }
    TRANSACTIONS {
        uuid id PK
        uuid user_id FK
        uuid account_id FK
        uuid category_id FK
        uuid import_id FK
        uuid analysis_job_id FK
        transaction_type type
        bigint amount_minor
        char3 currency
        date occurred_on
    }
    INCOME {
        uuid id PK
        uuid user_id FK
        uuid account_id FK
        uuid category_id FK
        bigint amount_minor
        char3 currency
        date received_at
        bool is_recurring
    }
    EXPENSES {
        uuid id PK
        uuid user_id FK
        uuid account_id FK
        uuid category_id FK
        text category_slug
        bigint amount_minor
        char3 currency
        date spent_at
        bool is_approximate
    }
    BUDGETS {
        uuid id PK
        uuid user_id FK
        uuid category_id FK
        date period_month
        bigint limit_minor
        char3 currency
    }
    SAVINGS_GOALS {
        uuid id PK
        uuid user_id FK
        text name
        bigint target_minor
        bigint current_minor
        char3 currency
        goal_status status
    }
    ANALYSIS_JOBS {
        uuid id PK
        uuid user_id FK
        analysis_job_status status
        char3 currency
        int clarification_round
    }
    ANALYSIS_RESULTS {
        uuid id PK
        uuid job_id FK
        uuid user_id FK
        jsonb metrics_json
        critic_status critic_status
    }
    AGENT_RUNS {
        uuid id PK
        uuid job_id FK
        uuid user_id FK
        text agent_name
        text provider
        text model_id
    }
    RECOMMENDATIONS {
        uuid id PK
        uuid job_id FK
        uuid user_id FK
        bigint estimated_monthly_saving_minor
        recommendation_status status
    }
    AI_ANALYSIS_HISTORY {
        uuid id PK
        uuid user_id FK
        uuid job_id FK
        analysis_job_status status
        text provider
        critic_status critic_status
    }
    IMPORTS {
        uuid id PK
        uuid user_id FK
        text storage_path
        int file_size_bytes
        import_status status
    }
    UPLOADED_DOCUMENTS {
        uuid id PK
        uuid user_id FK
        text filename
        text storage_bucket
        text storage_path
        bigint file_size_bytes
    }
    REPORTS {
        uuid id PK
        uuid user_id FK
        uuid job_id FK
        text storage_path
        int file_size_bytes
        report_status status
    }
    FINANCIAL_REPORTS {
        uuid id PK
        uuid user_id FK
        uuid job_id FK
        text storage_bucket
        text storage_path
        bigint file_size_bytes
    }
    USER_CONSENTS {
        uuid id PK
        uuid user_id FK
        consent_type consent_type
        text version
        bool granted
    }
    AUDIT_EVENTS {
        uuid id PK
        uuid user_id FK
        text event_type
        text entity_type
        uuid entity_id
    }
```

---

## 3. ENUM Tipleri (`0001`)

| ENUM | Değerler |
| :--- | :--- |
| `public.transaction_type` | `income`, `expense`, `debt_payment`, `saving` |
| `public.transaction_source` | `manual`, `ai_extracted`, `csv_import`, `demo_seed` |
| `public.goal_status` | `active`, `completed`, `paused`, `cancelled` |
| `public.analysis_job_status` | `queued`, `running`, `needs_input`, `completed`, `failed`, `cancelled` |
| `public.critic_status` | `approved`, `revised`, `needs_review` |
| `public.agent_run_status` | `running`, `completed`, `failed`, `skipped` |
| `public.recommendation_status` | `proposed`, `accepted`, `rejected`, `completed` |
| `public.import_status` | `previewed`, `committed`, `failed`, `cancelled` |
| `public.report_status` | `generating`, `ready`, `failed`, `deleted` |
| `public.consent_type` | `kvkk_notice`, `ai_processing`, `analytics_optional` |

---

## 4. Çekirdek Tablolar (14 Tablo — Migration `20261226000001`)

### 4.1 `public.profiles`
Kullanıcı profil bilgileri. `auth.users` kaydında `on_auth_user_created` trigger'ı otomatik satır üretir.
- **Sütunlar:** `id UUID PK REFERENCES auth.users(id) ON DELETE CASCADE`, `display_name TEXT NOT NULL DEFAULT ''`, `preferred_currency CHAR(3) NOT NULL DEFAULT 'TRY' CHECK (~'^[A-Z]{3}$')`, `locale TEXT NOT NULL DEFAULT 'tr-TR'`, `monthly_income_target_minor BIGINT CHECK (NULL OR >= 0)`, `onboarding_completed BOOLEAN NOT NULL DEFAULT FALSE`, `created_at TIMESTAMPTZ`, `updated_at TIMESTAMPTZ`.
- **Trigger:** `trg_profiles_updated_at` (`public.set_updated_at()`).

### 4.2 `public.financial_accounts`
Kullanıcının banka/nakit/kart hesapları.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `name TEXT NOT NULL (1..120)`, `account_type TEXT CHECK ('checking','savings','cash','credit_card','loan','other')`, `currency CHAR(3)`, `opening_balance_minor BIGINT NOT NULL DEFAULT 0`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`, `created_at`, `updated_at`.
- **Kısıtlar / İndeks:** `UNIQUE (id, user_id)` (bileşik FK hedefi), `idx_financial_accounts_user_id`.
- **Trigger:** `trg_financial_accounts_updated_at`.

### 4.3 `public.categories`
15 sistem kategorisi (`is_system = TRUE, user_id IS NULL`) ve kullanıcıya özel kategoriler (`is_system = FALSE, user_id IS NOT NULL`).
- **Sütunlar:** `id UUID PK`, `user_id UUID NULL FK auth.users`, `slug TEXT CHECK (~'^[a-z0-9_]{2,64}$')`, `name_tr TEXT (1..100)`, `kind TEXT CHECK ('income','expense','debt_payment','saving','both')`, `is_essential BOOLEAN`, `is_system BOOLEAN`, `icon TEXT`, `color_token TEXT`, `sort_order INT`, `created_at`, `updated_at`.
- **Kısıtlar / İndeksler:** `CHECK ((is_system AND user_id IS NULL) OR (NOT is_system AND user_id IS NOT NULL))`, `uq_categories_system_slug (slug) WHERE user_id IS NULL`, `uq_categories_user_slug (user_id, slug) WHERE user_id IS NOT NULL`, `idx_categories_user_id`.
- **Trigger:** `trg_categories_updated_at`.

### 4.4 `public.analysis_jobs`
Çok-ajanlı LangGraph analiz işlerinin durum ve maliyet izleme tablosu.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `status analysis_job_status`, `input_mode TEXT CHECK ('text','transactions','combined')`, `currency CHAR(3)`, `period_start DATE`, `period_end DATE`, `redacted_input_hash TEXT`, `clarification_round INT CHECK (0..2)`, `clarification_questions JSONB`, `pending_extractions JSONB`, `error_code TEXT`, `error_message TEXT`, `provider_used TEXT`, `total_tokens INT >= 0`, `estimated_cost_usd NUMERIC(10,6) >= 0`, `idempotency_key TEXT`, `started_at`, `completed_at`, `expires_at (+24h)`, `created_at`, `updated_at`.
- **Kısıtlar / İndeksler:** `UNIQUE (id, user_id)`, `CHECK (period_end >= period_start)`, `uq_analysis_jobs_user_idempotency`, `idx_analysis_jobs_user_status (user_id, status, created_at DESC)`.
- **Trigger:** `trg_analysis_jobs_updated_at`.

### 4.5 `public.imports`
CSV içe aktarma önizleme ve commit kayıtları.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `filename_sanitized TEXT`, `storage_path TEXT`, `file_size_bytes INT CHECK (1..4194304)`, `sha256_hash TEXT`, `encoding TEXT`, `delimiter TEXT CHECK (';', ',', '\t')`, `currency CHAR(3)`, `status import_status`, `total_rows/valid_rows/error_rows/duplicate_rows INT >= 0`, `preview_rows_json JSONB`, `errors_json JSONB`, `committed_at`, `created_at`, `updated_at`.
- **Kısıtlar / İndeksler:** `UNIQUE (id, user_id)`, `idx_imports_user_created (user_id, created_at DESC)`.
- **Trigger:** `trg_imports_updated_at`.

### 4.6 `public.transactions`
Birleşik işlem defteri (gelir, gider, borç ödemesi, tasarruf).
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `account_id UUID`, `category_id UUID FK categories (SET NULL)`, `import_id UUID`, `analysis_job_id UUID`, `type transaction_type`, `amount_minor BIGINT CHECK (> 0)`, `currency CHAR(3)`, `occurred_on DATE`, `description TEXT (1..300)`, `merchant TEXT`, `source transaction_source`, `is_recurring BOOLEAN`, `idempotency_key TEXT`, `metadata JSONB`, `created_at`, `updated_at`.
- **Bileşik FK'lar:** `(account_id, user_id) -> financial_accounts`, `(import_id, user_id) -> imports`, `(analysis_job_id, user_id) -> analysis_jobs` (hepsi `ON DELETE SET NULL (<col>)`).
- **İndeksler:** `uq_transactions_user_idempotency`, `idx_transactions_user_date (user_id, occurred_on DESC)`, `idx_transactions_user_type`, `idx_transactions_user_category`.
- **Trigger:** `trg_transactions_updated_at`.

### 4.7 `public.budgets`
Aylık kategori bazlı bütçe limitleri.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `category_id UUID NOT NULL FK categories (RESTRICT)`, `period_month DATE CHECK (EXTRACT(DAY)=1)`, `limit_minor BIGINT CHECK (> 0)`, `currency CHAR(3)`, `alert_threshold_pct INT CHECK (1..100)`, `created_at`, `updated_at`.
- **Kısıtlar / İndeks:** `UNIQUE (user_id, category_id, period_month, currency)`, `idx_budgets_user_month (user_id, period_month DESC)`.
- **Trigger:** `trg_budgets_updated_at`.

### 4.8 `public.savings_goals`
Tasarruf hedefleri ve birikim ilerlemesi.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `name TEXT (1..160)`, `target_minor BIGINT CHECK (> 0)`, `current_minor BIGINT CHECK (>= 0)`, `monthly_contribution_minor BIGINT CHECK (NULL OR >= 0)`, `currency CHAR(3)`, `target_date DATE`, `status goal_status`, `created_at`, `updated_at`.
- **İndeks / Trigger:** `idx_savings_goals_user_status (user_id, status)`, `trg_savings_goals_updated_at`.

### 4.9 `public.analysis_results`
Finance Engine metrikleri ve Critic onaylı Türkçe özetler.
- **Sütunlar:** `id UUID PK`, `job_id UUID NOT NULL`, `user_id UUID NOT NULL FK auth.users`, `metrics_json JSONB NOT NULL`, `summary_tr TEXT NOT NULL`, `key_findings_json JSONB`, `risks_json JSONB`, `report_narrative_tr TEXT`, `critic_status critic_status`, `critic_notes_json JSONB`, `needs_user_review BOOLEAN`, `has_previous_period BOOLEAN`, `ai_generated BOOLEAN`, `schema_version TEXT`, `created_at`, `updated_at`.
- **Bileşik FK / Kısıt:** `UNIQUE (job_id, user_id)`, `(job_id, user_id) -> analysis_jobs (CASCADE)`, `idx_analysis_results_user_job`.
- **Trigger:** `trg_analysis_results_updated_at`.

### 4.10 `public.agent_runs`
Ajan başına yürütme telemetrisi (sağlayıcı, model, token, gecikme, maliyet).
- **Sütunlar:** `id UUID PK`, `job_id UUID NOT NULL`, `user_id UUID NOT NULL FK auth.users`, `agent_name TEXT`, `sequence_no INT >= 1`, `status agent_run_status`, `provider TEXT`, `model_id TEXT`, `prompt_version TEXT`, `input_tokens INT >= 0`, `output_tokens INT >= 0`, `latency_ms INT >= 0`, `estimated_cost_usd NUMERIC(10,6) >= 0`, `fallback_used BOOLEAN`, `error_code TEXT`, `started_at`, `completed_at`, `created_at`.
- **Bileşik FK / İndeks:** `(job_id, user_id) -> analysis_jobs (CASCADE)`, `idx_agent_runs_user_job (user_id, job_id, sequence_no)`.

### 4.11 `public.recommendations`
AI tarafından üretilen ve kullanıcı onay/red kararı bekleyen tasarruf önerileri.
- **Sütunlar:** `id UUID PK`, `job_id UUID NOT NULL`, `user_id UUID NOT NULL FK auth.users`, `title_tr TEXT`, `description_tr TEXT`, `category_slug TEXT`, `estimated_monthly_saving_minor BIGINT CHECK (NULL OR >= 0)`, `currency CHAR(3)`, `priority TEXT CHECK ('high','medium','low')`, `effort_level TEXT CHECK ('low','medium','high')`, `evidence_metric_ids JSONB`, `status recommendation_status`, `ai_generated BOOLEAN`, `user_decided_at TIMESTAMPTZ`, `created_at`, `updated_at`.
- **Bileşik FK / İndeks / Trigger:** `(job_id, user_id) -> analysis_jobs (CASCADE)`, `idx_recommendations_user_job`, `trg_recommendations_updated_at`.

### 4.12 `public.reports`
Çekirdek PDF rapor üst verileri (`reports` private bucket).
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `job_id UUID`, `title_tr TEXT (1..200)`, `period_start DATE`, `period_end DATE`, `currency CHAR(3)`, `storage_path TEXT`, `file_size_bytes INT >= 0`, `sha256_hash TEXT`, `status report_status`, `ai_generated BOOLEAN`, `disclaimer_version TEXT`, `created_at`, `updated_at`.
- **Bileşik FK / İndeks / Trigger:** `(job_id, user_id) -> analysis_jobs (SET NULL job_id)`, `idx_reports_user_created`, `trg_reports_updated_at`.

### 4.13 `public.user_consents`
KVKK sürümlü aydınlatma ve açık rıza kayıtları.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `consent_type consent_type`, `version TEXT (1..32)`, `granted BOOLEAN`, `granted_at TIMESTAMPTZ`, `revoked_at TIMESTAMPTZ`, `ip_hash TEXT`, `user_agent_hash TEXT`, `created_at`, `updated_at`.
- **Kısıtlar / İndeks / Trigger:** `UNIQUE (user_id, consent_type, version)`, `idx_user_consents_user_type`, `trg_user_consents_updated_at`.

### 4.14 `public.audit_events`
Sır/PII içermeyen, kullanıcı için yalnızca eklenebilir (append-only) güvenlik ve gizlilik denetim günlüğü.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users`, `event_type TEXT (1..100)`, `entity_type TEXT`, `entity_id UUID`, `request_id TEXT`, `metadata_json JSONB`, `created_at TIMESTAMPTZ`.
- **İndeks:** `idx_audit_events_user_created (user_id, created_at DESC)`.
- **Yetki Farkı:** `authenticated` rolünde **yalnızca `SELECT, INSERT`** izni vardır (`UPDATE` ve `DELETE` engellidir).

---

## 5. Entegrasyon Tabloları (6 Yeni Tablo — Migration `20261226000002`)

### 5.1 `public.income`
Gelir kalemlerinin ayrı ve sorgulanabilir olarak tutulduğu tablo.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users (CASCADE)`, `account_id UUID`, `category_id UUID FK categories (SET NULL)`, `description TEXT (1..300)`, `amount_minor BIGINT CHECK (> 0)`, `currency CHAR(3) DEFAULT 'TRY'`, `received_at DATE DEFAULT CURRENT_DATE`, `is_recurring BOOLEAN DEFAULT FALSE`, `source transaction_source DEFAULT 'manual'`, `created_at`, `updated_at`.
- **Bileşik FK:** `(account_id, user_id) -> financial_accounts (SET NULL account_id)`.
- **İndeksler:** `idx_income_user_received_at (user_id, received_at DESC)`, `idx_income_user_category (user_id, category_id)`, `idx_income_user_account (user_id, account_id)`.
- **Trigger:** `trg_income_updated_at`.

### 5.2 `public.expenses`
Gider kalemlerinin kategori kodu ve yaklaşıklık bayrağıyla ayrı tutulduğu tablo.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users (CASCADE)`, `account_id UUID`, `category_id UUID FK categories (SET NULL)`, `category_slug TEXT CHECK (NULL OR ~'^[a-z0-9_]{2,64}$')`, `description TEXT (1..300)`, `amount_minor BIGINT CHECK (> 0)`, `currency CHAR(3) DEFAULT 'TRY'`, `spent_at DATE DEFAULT CURRENT_DATE`, `is_recurring BOOLEAN DEFAULT FALSE`, `is_approximate BOOLEAN DEFAULT FALSE`, `source transaction_source DEFAULT 'manual'`, `created_at`, `updated_at`.
- **Bileşik FK:** `(account_id, user_id) -> financial_accounts (SET NULL account_id)`.
- **İndeksler:** `idx_expenses_user_spent_at (user_id, spent_at DESC)`, `idx_expenses_user_category_id`, `idx_expenses_user_category_slug`, `idx_expenses_user_account`.
- **Trigger:** `trg_expenses_updated_at`.

### 5.3 `public.financial_reports`
Entegrasyon PDF finansal rapor üst verileri (`financial-reports` private bucket).
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users (CASCADE)`, `job_id UUID`, `title TEXT (1..200)`, `currency CHAR(3) DEFAULT 'TRY'`, `period_start DATE`, `period_end DATE`, `storage_bucket TEXT DEFAULT 'financial-reports' CHECK (IN ('financial-reports','reports'))`, `storage_path TEXT CHECK (NOT LIKE '%..%' AND NOT LIKE '/%')`, `file_size_bytes BIGINT DEFAULT 0 CHECK (>= 0)`, `sha256_hash TEXT DEFAULT ''`, `summary_json JSONB DEFAULT '{}'`, `created_at`.
- **Bileşik FK / Kısıt:** `(job_id, user_id) -> analysis_jobs (SET NULL job_id)`, `CHECK (period_end >= period_start)`.
- **İndeksler:** `idx_financial_reports_user_created (user_id, created_at DESC)`, `idx_financial_reports_user_job (user_id, job_id)`.

### 5.4 `public.ai_analysis_history`
Kullanıcının AI analiz geçmişi ve özet JSON kayıtları.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users (CASCADE)`, `job_id UUID`, `status analysis_job_status DEFAULT 'queued'`, `currency CHAR(3) DEFAULT 'TRY'`, `period_start DATE`, `period_end DATE`, `provider TEXT DEFAULT 'local_free' (1..64)`, `result_json JSONB DEFAULT '{}'`, `critic_status critic_status NULL`, `created_at`, `completed_at TIMESTAMPTZ`.
- **Bileşik FK / Kısıt:** `(job_id, user_id) -> analysis_jobs (SET NULL job_id)`, `CHECK (period_end >= period_start)`.
- **İndeksler:** `idx_ai_analysis_history_user_created (user_id, created_at DESC)`, `idx_ai_analysis_history_user_status (user_id, status, created_at DESC)`, `idx_ai_analysis_history_user_job`.

### 5.5 `public.user_settings`
Kullanıcı tercihleri ve varsayılan AI işleme izni (**KVKK gereği `ai_processing_consent = FALSE` başlar**).
- **Sütunlar:** `user_id UUID PK REFERENCES auth.users(id) ON DELETE CASCADE`, `default_currency CHAR(3) DEFAULT 'TRY'`, `timezone TEXT DEFAULT 'Europe/Istanbul'`, `locale TEXT DEFAULT 'tr-TR'`, `ai_processing_consent BOOLEAN DEFAULT FALSE`, `email_notifications BOOLEAN DEFAULT FALSE`, `preferred_llm_provider TEXT DEFAULT 'local_free' CHECK (IN ('local_free','ollama','gemini','openai','anthropic'))`, `updated_at`.
- **İndeks:** `idx_user_settings_user_provider (user_id, preferred_llm_provider)` (PK `user_id` zaten indekslidir).
- **Trigger'lar:** `trg_user_settings_updated_at`, `on_auth_user_created_settings` (`public.handle_new_user_settings()`, `ON CONFLICT (user_id) DO NOTHING`).

### 5.6 `public.uploaded_documents`
Yüklenen belgelerin (`uploaded-documents` private bucket) üst verileri.
- **Sütunlar:** `id UUID PK`, `user_id UUID NOT NULL FK auth.users (CASCADE)`, `filename TEXT (1..255)`, `mime_type TEXT CHECK (IN ('text/csv','text/plain','application/csv','application/pdf'))`, `file_size_bytes BIGINT CHECK (>= 0)`, `storage_bucket TEXT DEFAULT 'uploaded-documents' CHECK (IN ('uploaded-documents','imports'))`, `storage_path TEXT CHECK (NOT LIKE '%..%' AND NOT LIKE '/%')`, `row_count INT CHECK (NULL OR >= 0)`, `status TEXT DEFAULT 'uploaded' CHECK (IN ('uploaded','previewed','processed','committed','failed','deleted'))`, `created_at`.
- **İndeksler:** `idx_uploaded_documents_user_created (user_id, created_at DESC)`, `idx_uploaded_documents_user_status (user_id, status)`.

---

## 6. RLS Politika Matrisi (20 Tablo + 4 Private Bucket)

Tüm 20 `public` tabloda:
- `REVOKE ALL FROM PUBLIC, anon;` uygulanmıştır.
- `ENABLE ROW LEVEL SECURITY` **VE** `FORCE ROW LEVEL SECURITY` aktiftir.
- Tüm koşullar initPlan optimizasyonu için `(select auth.uid())` sarmalamasını kullanır.
- Tüm `UPDATE` politikalarında **hem `USING` hem `WITH CHECK`** tanımlıdır (`user_id` değiştirerek sahiplik devri/spoofing imkânsızdır).

| # | Tablo / Bucket | `anon` | `SELECT` | `INSERT` (`WITH CHECK`) | `UPDATE` (`USING` + `WITH CHECK`) | `DELETE` (`USING`) |
| :-: | :--- | :---: | :--- | :--- | :--- | :--- |
| 1 | `public.profiles` | Yok | `auth.uid() = id` | `auth.uid() = id` | `auth.uid() = id` | `auth.uid() = id` |
| 2 | `public.financial_accounts` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 3 | `public.categories` | Yok | `(is_system AND user_id IS NULL) OR auth.uid() = user_id` | `auth.uid() = user_id AND NOT is_system` | `auth.uid() = user_id AND NOT is_system` | `auth.uid() = user_id AND NOT is_system` |
| 4 | `public.transactions` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 5 | `public.budgets` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 6 | `public.savings_goals` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 7 | `public.analysis_jobs` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 8 | `public.analysis_results` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 9 | `public.agent_runs` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 10 | `public.recommendations` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 11 | `public.imports` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 12 | `public.reports` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 13 | `public.user_consents` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 14 | `public.audit_events` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | **Yok (Engelli)** | **Yok (Engelli)** |
| 15 | `public.income` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 16 | `public.expenses` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 17 | `public.financial_reports` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 18 | `public.ai_analysis_history` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 19 | `public.user_settings` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| 20 | `public.uploaded_documents` | Yok | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` | `auth.uid() = user_id` |
| S1 | `storage: imports` | Yok | `folder[1] = uid` | `folder[1] = uid` | Yok | `folder[1] = uid` |
| S2 | `storage: reports` | Yok | `folder[1] = uid` | `folder[1] = uid` | Yok | `folder[1] = uid` |
| S3 | `storage: financial-reports` | Yok | `folder[1] = uid` | `folder[1] = uid` | `folder[1] = uid` | `folder[1] = uid` |
| S4 | `storage: uploaded-documents` | Yok | `folder[1] = uid` | `folder[1] = uid` | `folder[1] = uid` | `folder[1] = uid` |

> **Sertleştirme Notu:** `service_role` / `SUPABASE_SECRET_KEY` `BYPASSRLS` yetkisine sahiptir ve yalnızca sunucu tarafında (backend) tutulmalıdır; tarayıcıya veya `NEXT_PUBLIC_` değişkenlerine asla aktarılmaz.
