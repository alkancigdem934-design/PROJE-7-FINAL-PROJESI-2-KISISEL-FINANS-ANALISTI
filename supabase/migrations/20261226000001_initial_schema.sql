-- ============================================================================
-- AI Finance Agent — Initial Database Schema (14 Core Tables + Strict RLS)
-- Migration: 20261226000001_initial_schema.sql
-- Standards: PostgreSQL 15+ / Supabase Free Tier (eu-central-1)
-- Security: ENABLE + FORCE ROW LEVEL SECURITY, zero anon access, composite FKs
-- Money: Positive BIGINT amount_minor (kurus/cents) + ISO 4217 currency CHAR(3)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Private schema reserved exclusively for LangGraph checkpointer (never exposed via PostgREST)
CREATE SCHEMA IF NOT EXISTS langgraph;
REVOKE ALL ON SCHEMA langgraph FROM PUBLIC, anon, authenticated;

-- ----------------------------------------------------------------------------
-- 1. ENUM TYPES
-- ----------------------------------------------------------------------------
CREATE TYPE public.transaction_type AS ENUM (
    'income',
    'expense',
    'debt_payment',
    'saving'
);

CREATE TYPE public.transaction_source AS ENUM (
    'manual',
    'ai_extracted',
    'csv_import',
    'demo_seed'
);

CREATE TYPE public.goal_status AS ENUM (
    'active',
    'completed',
    'paused',
    'cancelled'
);

CREATE TYPE public.analysis_job_status AS ENUM (
    'queued',
    'running',
    'needs_input',
    'completed',
    'failed',
    'cancelled'
);

CREATE TYPE public.critic_status AS ENUM (
    'approved',
    'revised',
    'needs_review'
);

CREATE TYPE public.agent_run_status AS ENUM (
    'running',
    'completed',
    'failed',
    'skipped'
);

CREATE TYPE public.recommendation_status AS ENUM (
    'proposed',
    'accepted',
    'rejected',
    'completed'
);

CREATE TYPE public.import_status AS ENUM (
    'previewed',
    'committed',
    'failed',
    'cancelled'
);

CREATE TYPE public.report_status AS ENUM (
    'generating',
    'ready',
    'failed',
    'deleted'
);

CREATE TYPE public.consent_type AS ENUM (
    'kvkk_notice',
    'ai_processing',
    'analytics_optional'
);

-- ----------------------------------------------------------------------------
-- 2. UTILITY TRIGGER FUNCTIONS (Hardened search_path)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    NEW.updated_at := timezone('utc', now());
    RETURN NEW;
END;
$$;

-- ----------------------------------------------------------------------------
-- 3. CORE TABLES (14 Tables)
-- ----------------------------------------------------------------------------

-- 3.1 profiles
CREATE TABLE public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    display_name TEXT NOT NULL DEFAULT '',
    preferred_currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (preferred_currency ~ '^[A-Z]{3}$'),
    locale TEXT NOT NULL DEFAULT 'tr-TR',
    monthly_income_target_minor BIGINT
        CHECK (monthly_income_target_minor IS NULL OR monthly_income_target_minor >= 0),
    onboarding_completed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Auto-create profile row on Supabase Auth signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_name TEXT;
BEGIN
    v_name := COALESCE(
        NULLIF(trim(NEW.raw_user_meta_data ->> 'display_name'), ''),
        NULLIF(trim(NEW.raw_user_meta_data ->> 'full_name'), ''),
        'Kullanici'
    );
    INSERT INTO public.profiles (id, display_name, preferred_currency, locale)
    VALUES (NEW.id, left(v_name, 120), 'TRY', 'tr-TR')
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.handle_new_user() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- 3.2 financial_accounts
CREATE TABLE public.financial_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    name TEXT NOT NULL CHECK (char_length(trim(name)) BETWEEN 1 AND 120),
    account_type TEXT NOT NULL DEFAULT 'checking'
        CHECK (account_type IN ('checking', 'savings', 'cash', 'credit_card', 'loan', 'other')),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    opening_balance_minor BIGINT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    UNIQUE (id, user_id)
);

CREATE INDEX idx_financial_accounts_user_id ON public.financial_accounts (user_id);

CREATE TRIGGER trg_financial_accounts_updated_at
    BEFORE UPDATE ON public.financial_accounts
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.3 categories (15 system categories with user_id IS NULL + optional user custom)
CREATE TABLE public.categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
    slug TEXT NOT NULL CHECK (slug ~ '^[a-z0-9_]{2,64}$'),
    name_tr TEXT NOT NULL CHECK (char_length(trim(name_tr)) BETWEEN 1 AND 100),
    kind TEXT NOT NULL DEFAULT 'expense'
        CHECK (kind IN ('income', 'expense', 'debt_payment', 'saving', 'both')),
    is_essential BOOLEAN NOT NULL DEFAULT FALSE,
    is_system BOOLEAN NOT NULL DEFAULT FALSE,
    icon TEXT NOT NULL DEFAULT 'tag',
    color_token TEXT NOT NULL DEFAULT 'slate',
    sort_order INT NOT NULL DEFAULT 100,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    CHECK (
        (is_system = TRUE AND user_id IS NULL)
        OR (is_system = FALSE AND user_id IS NOT NULL)
    )
);

CREATE UNIQUE INDEX uq_categories_system_slug
    ON public.categories (slug)
    WHERE user_id IS NULL;

CREATE UNIQUE INDEX uq_categories_user_slug
    ON public.categories (user_id, slug)
    WHERE user_id IS NOT NULL;

CREATE INDEX idx_categories_user_id ON public.categories (user_id);

CREATE TRIGGER trg_categories_updated_at
    BEFORE UPDATE ON public.categories
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.4 analysis_jobs (created before transactions so FK exists cleanly)
CREATE TABLE public.analysis_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    status public.analysis_job_status NOT NULL DEFAULT 'queued',
    input_mode TEXT NOT NULL DEFAULT 'text'
        CHECK (input_mode IN ('text', 'transactions', 'combined')),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    period_start DATE,
    period_end DATE,
    redacted_input_hash TEXT,
    clarification_round INT NOT NULL DEFAULT 0
        CHECK (clarification_round BETWEEN 0 AND 2),
    clarification_questions JSONB NOT NULL DEFAULT '[]'::jsonb,
    pending_extractions JSONB NOT NULL DEFAULT '[]'::jsonb,
    error_code TEXT,
    error_message TEXT,
    provider_used TEXT,
    total_tokens INT NOT NULL DEFAULT 0 CHECK (total_tokens >= 0),
    estimated_cost_usd NUMERIC(10, 6) NOT NULL DEFAULT 0 CHECK (estimated_cost_usd >= 0),
    idempotency_key TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (timezone('utc', now()) + interval '24 hours'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    CHECK (period_start IS NULL OR period_end IS NULL OR period_end >= period_start),
    UNIQUE (id, user_id)
);

CREATE UNIQUE INDEX uq_analysis_jobs_user_idempotency
    ON public.analysis_jobs (user_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX idx_analysis_jobs_user_status ON public.analysis_jobs (user_id, status, created_at DESC);

CREATE TRIGGER trg_analysis_jobs_updated_at
    BEFORE UPDATE ON public.analysis_jobs
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.5 imports (created before transactions for FK)
CREATE TABLE public.imports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    filename_sanitized TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    file_size_bytes INT NOT NULL CHECK (file_size_bytes > 0 AND file_size_bytes <= 4194304),
    sha256_hash TEXT NOT NULL,
    encoding TEXT NOT NULL DEFAULT 'utf-8',
    delimiter TEXT NOT NULL DEFAULT ';' CHECK (delimiter IN (';', ',', E'\t')),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    status public.import_status NOT NULL DEFAULT 'previewed',
    total_rows INT NOT NULL DEFAULT 0 CHECK (total_rows >= 0),
    valid_rows INT NOT NULL DEFAULT 0 CHECK (valid_rows >= 0),
    error_rows INT NOT NULL DEFAULT 0 CHECK (error_rows >= 0),
    duplicate_rows INT NOT NULL DEFAULT 0 CHECK (duplicate_rows >= 0),
    preview_rows_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    errors_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    committed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    UNIQUE (id, user_id)
);

CREATE INDEX idx_imports_user_created ON public.imports (user_id, created_at DESC);

CREATE TRIGGER trg_imports_updated_at
    BEFORE UPDATE ON public.imports
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.6 transactions
CREATE TABLE public.transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    account_id UUID,
    category_id UUID REFERENCES public.categories(id) ON DELETE SET NULL,
    import_id UUID,
    analysis_job_id UUID,
    type public.transaction_type NOT NULL,
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    occurred_on DATE NOT NULL,
    description TEXT NOT NULL CHECK (char_length(trim(description)) BETWEEN 1 AND 300),
    merchant TEXT,
    source public.transaction_source NOT NULL DEFAULT 'manual',
    is_recurring BOOLEAN NOT NULL DEFAULT FALSE,
    idempotency_key TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    FOREIGN KEY (account_id, user_id)
        REFERENCES public.financial_accounts(id, user_id)
        ON DELETE SET NULL (account_id),
    FOREIGN KEY (import_id, user_id)
        REFERENCES public.imports(id, user_id)
        ON DELETE SET NULL (import_id),
    FOREIGN KEY (analysis_job_id, user_id)
        REFERENCES public.analysis_jobs(id, user_id)
        ON DELETE SET NULL (analysis_job_id)
);

CREATE UNIQUE INDEX uq_transactions_user_idempotency
    ON public.transactions (user_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX idx_transactions_user_date ON public.transactions (user_id, occurred_on DESC);
CREATE INDEX idx_transactions_user_type ON public.transactions (user_id, type);
CREATE INDEX idx_transactions_user_category ON public.transactions (user_id, category_id);

CREATE TRIGGER trg_transactions_updated_at
    BEFORE UPDATE ON public.transactions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.7 budgets
CREATE TABLE public.budgets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    category_id UUID NOT NULL REFERENCES public.categories(id) ON DELETE RESTRICT,
    period_month DATE NOT NULL CHECK (EXTRACT(DAY FROM period_month) = 1),
    limit_minor BIGINT NOT NULL CHECK (limit_minor > 0),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    alert_threshold_pct INT NOT NULL DEFAULT 80 CHECK (alert_threshold_pct BETWEEN 1 AND 100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    UNIQUE (user_id, category_id, period_month, currency)
);

CREATE INDEX idx_budgets_user_month ON public.budgets (user_id, period_month DESC);

CREATE TRIGGER trg_budgets_updated_at
    BEFORE UPDATE ON public.budgets
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.8 savings_goals
CREATE TABLE public.savings_goals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    name TEXT NOT NULL CHECK (char_length(trim(name)) BETWEEN 1 AND 160),
    target_minor BIGINT NOT NULL CHECK (target_minor > 0),
    current_minor BIGINT NOT NULL DEFAULT 0 CHECK (current_minor >= 0),
    monthly_contribution_minor BIGINT
        CHECK (monthly_contribution_minor IS NULL OR monthly_contribution_minor >= 0),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    target_date DATE,
    status public.goal_status NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX idx_savings_goals_user_status ON public.savings_goals (user_id, status);

CREATE TRIGGER trg_savings_goals_updated_at
    BEFORE UPDATE ON public.savings_goals
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.9 analysis_results (composite FK prevents cross-tenant insert)
CREATE TABLE public.analysis_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID NOT NULL,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    metrics_json JSONB NOT NULL,
    summary_tr TEXT NOT NULL,
    key_findings_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    risks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    report_narrative_tr TEXT,
    critic_status public.critic_status NOT NULL DEFAULT 'approved',
    critic_notes_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    needs_user_review BOOLEAN NOT NULL DEFAULT FALSE,
    has_previous_period BOOLEAN NOT NULL DEFAULT FALSE,
    ai_generated BOOLEAN NOT NULL DEFAULT TRUE,
    schema_version TEXT NOT NULL DEFAULT '1.0',
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    UNIQUE (job_id, user_id),
    FOREIGN KEY (job_id, user_id)
        REFERENCES public.analysis_jobs(id, user_id)
        ON DELETE CASCADE
);

CREATE INDEX idx_analysis_results_user_job ON public.analysis_results (user_id, job_id);

CREATE TRIGGER trg_analysis_results_updated_at
    BEFORE UPDATE ON public.analysis_results
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.10 agent_runs (composite FK prevents cross-tenant insert)
CREATE TABLE public.agent_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID NOT NULL,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    agent_name TEXT NOT NULL,
    sequence_no INT NOT NULL DEFAULT 1 CHECK (sequence_no >= 1),
    status public.agent_run_status NOT NULL DEFAULT 'completed',
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL DEFAULT 'v1',
    input_tokens INT NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    output_tokens INT NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    latency_ms INT NOT NULL DEFAULT 0 CHECK (latency_ms >= 0),
    estimated_cost_usd NUMERIC(10, 6) NOT NULL DEFAULT 0 CHECK (estimated_cost_usd >= 0),
    fallback_used BOOLEAN NOT NULL DEFAULT FALSE,
    error_code TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    FOREIGN KEY (job_id, user_id)
        REFERENCES public.analysis_jobs(id, user_id)
        ON DELETE CASCADE
);

CREATE INDEX idx_agent_runs_user_job ON public.agent_runs (user_id, job_id, sequence_no);

-- 3.11 recommendations (composite FK prevents cross-tenant insert)
CREATE TABLE public.recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID NOT NULL,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    title_tr TEXT NOT NULL,
    description_tr TEXT NOT NULL,
    category_slug TEXT,
    estimated_monthly_saving_minor BIGINT
        CHECK (estimated_monthly_saving_minor IS NULL OR estimated_monthly_saving_minor >= 0),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK (priority IN ('high', 'medium', 'low')),
    effort_level TEXT NOT NULL DEFAULT 'medium'
        CHECK (effort_level IN ('low', 'medium', 'high')),
    evidence_metric_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    status public.recommendation_status NOT NULL DEFAULT 'proposed',
    ai_generated BOOLEAN NOT NULL DEFAULT TRUE,
    user_decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    FOREIGN KEY (job_id, user_id)
        REFERENCES public.analysis_jobs(id, user_id)
        ON DELETE CASCADE
);

CREATE INDEX idx_recommendations_user_job ON public.recommendations (user_id, job_id);

CREATE TRIGGER trg_recommendations_updated_at
    BEFORE UPDATE ON public.recommendations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.12 reports
CREATE TABLE public.reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    job_id UUID,
    title_tr TEXT NOT NULL CHECK (char_length(trim(title_tr)) BETWEEN 1 AND 200),
    period_start DATE,
    period_end DATE,
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    storage_path TEXT NOT NULL,
    file_size_bytes INT NOT NULL CHECK (file_size_bytes >= 0),
    sha256_hash TEXT NOT NULL,
    status public.report_status NOT NULL DEFAULT 'ready',
    ai_generated BOOLEAN NOT NULL DEFAULT TRUE,
    disclaimer_version TEXT NOT NULL DEFAULT '1.0',
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    FOREIGN KEY (job_id, user_id)
        REFERENCES public.analysis_jobs(id, user_id)
        ON DELETE SET NULL (job_id)
);

CREATE INDEX idx_reports_user_created ON public.reports (user_id, created_at DESC);

CREATE TRIGGER trg_reports_updated_at
    BEFORE UPDATE ON public.reports
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.13 user_consents (KVKK versioned notice & explicit consent records)
CREATE TABLE public.user_consents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    consent_type public.consent_type NOT NULL,
    version TEXT NOT NULL CHECK (char_length(trim(version)) BETWEEN 1 AND 32),
    granted BOOLEAN NOT NULL,
    granted_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    ip_hash TEXT,
    user_agent_hash TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    UNIQUE (user_id, consent_type, version)
);

CREATE INDEX idx_user_consents_user_type ON public.user_consents (user_id, consent_type);

CREATE TRIGGER trg_user_consents_updated_at
    BEFORE UPDATE ON public.user_consents
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3.14 audit_events (append-only security & privacy audit trail; no secrets/PII)
CREATE TABLE public.audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL CHECK (char_length(trim(event_type)) BETWEEN 1 AND 100),
    entity_type TEXT,
    entity_id UUID,
    request_id TEXT,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX idx_audit_events_user_created ON public.audit_events (user_id, created_at DESC);

-- ----------------------------------------------------------------------------
-- 4. REVOKE ALL FROM anon & PUBLIC, GRANT MINIMAL TO authenticated
-- ----------------------------------------------------------------------------
REVOKE ALL ON TABLE
    public.profiles,
    public.financial_accounts,
    public.categories,
    public.transactions,
    public.budgets,
    public.savings_goals,
    public.analysis_jobs,
    public.analysis_results,
    public.agent_runs,
    public.recommendations,
    public.imports,
    public.reports,
    public.user_consents,
    public.audit_events
FROM PUBLIC, anon;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.profiles,
    public.financial_accounts,
    public.categories,
    public.transactions,
    public.budgets,
    public.savings_goals,
    public.analysis_jobs,
    public.analysis_results,
    public.agent_runs,
    public.recommendations,
    public.imports,
    public.reports,
    public.user_consents
TO authenticated;

GRANT SELECT, INSERT ON TABLE public.audit_events TO authenticated;

-- ----------------------------------------------------------------------------
-- 5. ENABLE + FORCE ROW LEVEL SECURITY ON ALL 14 TABLES
-- ----------------------------------------------------------------------------
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles FORCE ROW LEVEL SECURITY;

ALTER TABLE public.financial_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.financial_accounts FORCE ROW LEVEL SECURITY;

ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.categories FORCE ROW LEVEL SECURITY;

ALTER TABLE public.transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transactions FORCE ROW LEVEL SECURITY;

ALTER TABLE public.budgets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.budgets FORCE ROW LEVEL SECURITY;

ALTER TABLE public.savings_goals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.savings_goals FORCE ROW LEVEL SECURITY;

ALTER TABLE public.analysis_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.analysis_jobs FORCE ROW LEVEL SECURITY;

ALTER TABLE public.analysis_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.analysis_results FORCE ROW LEVEL SECURITY;

ALTER TABLE public.agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_runs FORCE ROW LEVEL SECURITY;

ALTER TABLE public.recommendations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recommendations FORCE ROW LEVEL SECURITY;

ALTER TABLE public.imports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.imports FORCE ROW LEVEL SECURITY;

ALTER TABLE public.reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reports FORCE ROW LEVEL SECURITY;

ALTER TABLE public.user_consents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_consents FORCE ROW LEVEL SECURITY;

ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_events FORCE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 6. STRICT TO authenticated POLICIES USING (select auth.uid())
-- ----------------------------------------------------------------------------

-- profiles
CREATE POLICY profiles_select_own ON public.profiles
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = id);
CREATE POLICY profiles_insert_own ON public.profiles
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = id);
CREATE POLICY profiles_update_own ON public.profiles
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = id)
    WITH CHECK ((select auth.uid()) = id);
CREATE POLICY profiles_delete_own ON public.profiles
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = id);

-- financial_accounts
CREATE POLICY financial_accounts_select_own ON public.financial_accounts
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY financial_accounts_insert_own ON public.financial_accounts
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY financial_accounts_update_own ON public.financial_accounts
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY financial_accounts_delete_own ON public.financial_accounts
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- categories (system categories read-only; custom categories scoped to owner)
CREATE POLICY categories_select_visible ON public.categories
    FOR SELECT TO authenticated
    USING ((is_system = TRUE AND user_id IS NULL) OR (select auth.uid()) = user_id);
CREATE POLICY categories_insert_own ON public.categories
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id AND is_system = FALSE);
CREATE POLICY categories_update_own ON public.categories
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id AND is_system = FALSE)
    WITH CHECK ((select auth.uid()) = user_id AND is_system = FALSE);
CREATE POLICY categories_delete_own ON public.categories
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id AND is_system = FALSE);

-- transactions
CREATE POLICY transactions_select_own ON public.transactions
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY transactions_insert_own ON public.transactions
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY transactions_update_own ON public.transactions
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY transactions_delete_own ON public.transactions
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- budgets
CREATE POLICY budgets_select_own ON public.budgets
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY budgets_insert_own ON public.budgets
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY budgets_update_own ON public.budgets
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY budgets_delete_own ON public.budgets
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- savings_goals
CREATE POLICY savings_goals_select_own ON public.savings_goals
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY savings_goals_insert_own ON public.savings_goals
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY savings_goals_update_own ON public.savings_goals
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY savings_goals_delete_own ON public.savings_goals
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- analysis_jobs
CREATE POLICY analysis_jobs_select_own ON public.analysis_jobs
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY analysis_jobs_insert_own ON public.analysis_jobs
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY analysis_jobs_update_own ON public.analysis_jobs
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY analysis_jobs_delete_own ON public.analysis_jobs
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- analysis_results
CREATE POLICY analysis_results_select_own ON public.analysis_results
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY analysis_results_insert_own ON public.analysis_results
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY analysis_results_update_own ON public.analysis_results
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY analysis_results_delete_own ON public.analysis_results
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- agent_runs
CREATE POLICY agent_runs_select_own ON public.agent_runs
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY agent_runs_insert_own ON public.agent_runs
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY agent_runs_update_own ON public.agent_runs
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY agent_runs_delete_own ON public.agent_runs
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- recommendations
CREATE POLICY recommendations_select_own ON public.recommendations
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY recommendations_insert_own ON public.recommendations
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY recommendations_update_own ON public.recommendations
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY recommendations_delete_own ON public.recommendations
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- imports
CREATE POLICY imports_select_own ON public.imports
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY imports_insert_own ON public.imports
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY imports_update_own ON public.imports
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY imports_delete_own ON public.imports
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- reports
CREATE POLICY reports_select_own ON public.reports
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY reports_insert_own ON public.reports
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY reports_update_own ON public.reports
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY reports_delete_own ON public.reports
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- user_consents
CREATE POLICY user_consents_select_own ON public.user_consents
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY user_consents_insert_own ON public.user_consents
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY user_consents_update_own ON public.user_consents
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY user_consents_delete_own ON public.user_consents
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- audit_events (append-only for users: SELECT + INSERT own only)
CREATE POLICY audit_events_select_own ON public.audit_events
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
CREATE POLICY audit_events_insert_own ON public.audit_events
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 7. PRIVATE STORAGE BUCKETS & POLICIES (imports, reports)
--    Path convention: {auth.uid()}/{object_id}.{ext}
-- ----------------------------------------------------------------------------
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
    ('imports', 'imports', FALSE, 4194304, ARRAY['text/csv', 'text/plain', 'application/csv']),
    ('reports', 'reports', FALSE, 10485760, ARRAY['application/pdf'])
ON CONFLICT (id) DO UPDATE SET
    public = FALSE,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

CREATE POLICY storage_imports_select_own ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'imports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
CREATE POLICY storage_imports_insert_own ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'imports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
CREATE POLICY storage_imports_delete_own ON storage.objects
    FOR DELETE TO authenticated
    USING (
        bucket_id = 'imports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY storage_reports_select_own ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
CREATE POLICY storage_reports_insert_own ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
CREATE POLICY storage_reports_delete_own ON storage.objects
    FOR DELETE TO authenticated
    USING (
        bucket_id = 'reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
