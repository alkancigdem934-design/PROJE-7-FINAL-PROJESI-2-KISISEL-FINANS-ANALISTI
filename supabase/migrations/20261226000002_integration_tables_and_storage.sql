-- ============================================================================
-- AI Finance Agent — Integration Tables & Private Storage Buckets
-- Migration: 20261226000002_integration_tables_and_storage.sql
-- Standards: PostgreSQL 15+ / Supabase Free Tier (eu-central-1)
-- Compatibility: Additive & idempotent on top of 20261226000001_initial_schema.sql
-- Security:
--   - Zero anon/PUBLIC access on all 6 new tables
--   - ENABLE + FORCE ROW LEVEL SECURITY on all 6 new tables
--   - Strict TO authenticated policies: SELECT, INSERT (WITH CHECK),
--     UPDATE (USING + WITH CHECK), DELETE (USING) using (select auth.uid())
--   - Composite FKs (account_id, user_id) & (job_id, user_id) prevent cross-tenant writes
--   - Private Storage buckets: financial-reports, uploaded-documents (public = false)
--     scoped by (storage.foldername(name))[1] = (select auth.uid())::text
-- Money: Positive BIGINT amount_minor (kurus/cents) + ISO 4217 currency CHAR(3)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. INTEGRATION TABLES (6 Additional Tables; preserves all 14 tables from 0001)
-- ----------------------------------------------------------------------------

-- 1.1 public.income
CREATE TABLE IF NOT EXISTS public.income (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    account_id UUID,
    category_id UUID REFERENCES public.categories(id) ON DELETE SET NULL,
    description TEXT NOT NULL CHECK (char_length(trim(description)) BETWEEN 1 AND 300),
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    received_at DATE NOT NULL DEFAULT CURRENT_DATE,
    is_recurring BOOLEAN NOT NULL DEFAULT FALSE,
    source public.transaction_source NOT NULL DEFAULT 'manual',
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    FOREIGN KEY (account_id, user_id)
        REFERENCES public.financial_accounts(id, user_id)
        ON DELETE SET NULL (account_id)
);

CREATE INDEX IF NOT EXISTS idx_income_user_received_at
    ON public.income (user_id, received_at DESC);
CREATE INDEX IF NOT EXISTS idx_income_user_category
    ON public.income (user_id, category_id);
CREATE INDEX IF NOT EXISTS idx_income_user_account
    ON public.income (user_id, account_id);

DROP TRIGGER IF EXISTS trg_income_updated_at ON public.income;
CREATE TRIGGER trg_income_updated_at
    BEFORE UPDATE ON public.income
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 1.2 public.expenses
CREATE TABLE IF NOT EXISTS public.expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    account_id UUID,
    category_id UUID REFERENCES public.categories(id) ON DELETE SET NULL,
    category_slug TEXT
        CHECK (category_slug IS NULL OR category_slug ~ '^[a-z0-9_]{2,64}$'),
    description TEXT NOT NULL CHECK (char_length(trim(description)) BETWEEN 1 AND 300),
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    spent_at DATE NOT NULL DEFAULT CURRENT_DATE,
    is_recurring BOOLEAN NOT NULL DEFAULT FALSE,
    is_approximate BOOLEAN NOT NULL DEFAULT FALSE,
    source public.transaction_source NOT NULL DEFAULT 'manual',
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    FOREIGN KEY (account_id, user_id)
        REFERENCES public.financial_accounts(id, user_id)
        ON DELETE SET NULL (account_id)
);

CREATE INDEX IF NOT EXISTS idx_expenses_user_spent_at
    ON public.expenses (user_id, spent_at DESC);
CREATE INDEX IF NOT EXISTS idx_expenses_user_category_id
    ON public.expenses (user_id, category_id);
CREATE INDEX IF NOT EXISTS idx_expenses_user_category_slug
    ON public.expenses (user_id, category_slug);
CREATE INDEX IF NOT EXISTS idx_expenses_user_account
    ON public.expenses (user_id, account_id);

DROP TRIGGER IF EXISTS trg_expenses_updated_at ON public.expenses;
CREATE TRIGGER trg_expenses_updated_at
    BEFORE UPDATE ON public.expenses
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 1.3 public.financial_reports
CREATE TABLE IF NOT EXISTS public.financial_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    job_id UUID,
    title TEXT NOT NULL CHECK (char_length(trim(title)) BETWEEN 1 AND 200),
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    period_start DATE,
    period_end DATE,
    storage_bucket TEXT NOT NULL DEFAULT 'financial-reports'
        CHECK (storage_bucket IN ('financial-reports', 'reports')),
    storage_path TEXT NOT NULL
        CHECK (storage_path NOT LIKE '%..%' AND storage_path NOT LIKE '/%'),
    file_size_bytes BIGINT NOT NULL DEFAULT 0 CHECK (file_size_bytes >= 0),
    sha256_hash TEXT NOT NULL DEFAULT '',
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    CHECK (period_start IS NULL OR period_end IS NULL OR period_end >= period_start),
    FOREIGN KEY (job_id, user_id)
        REFERENCES public.analysis_jobs(id, user_id)
        ON DELETE SET NULL (job_id)
);

CREATE INDEX IF NOT EXISTS idx_financial_reports_user_created
    ON public.financial_reports (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_financial_reports_user_job
    ON public.financial_reports (user_id, job_id);

-- 1.4 public.ai_analysis_history
CREATE TABLE IF NOT EXISTS public.ai_analysis_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    job_id UUID,
    status public.analysis_job_status NOT NULL DEFAULT 'queued',
    currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (currency ~ '^[A-Z]{3}$'),
    period_start DATE,
    period_end DATE,
    provider TEXT NOT NULL DEFAULT 'local_free'
        CHECK (char_length(trim(provider)) BETWEEN 1 AND 64),
    result_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    critic_status public.critic_status,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    completed_at TIMESTAMPTZ,
    CHECK (period_start IS NULL OR period_end IS NULL OR period_end >= period_start),
    FOREIGN KEY (job_id, user_id)
        REFERENCES public.analysis_jobs(id, user_id)
        ON DELETE SET NULL (job_id)
);

CREATE INDEX IF NOT EXISTS idx_ai_analysis_history_user_created
    ON public.ai_analysis_history (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_analysis_history_user_status
    ON public.ai_analysis_history (user_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_analysis_history_user_job
    ON public.ai_analysis_history (user_id, job_id);

-- 1.5 public.user_settings (KVKK: ai_processing_consent defaults to FALSE)
CREATE TABLE IF NOT EXISTS public.user_settings (
    user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    default_currency CHAR(3) NOT NULL DEFAULT 'TRY'
        CHECK (default_currency ~ '^[A-Z]{3}$'),
    timezone TEXT NOT NULL DEFAULT 'Europe/Istanbul'
        CHECK (char_length(trim(timezone)) BETWEEN 1 AND 64),
    locale TEXT NOT NULL DEFAULT 'tr-TR'
        CHECK (char_length(trim(locale)) BETWEEN 2 AND 16),
    ai_processing_consent BOOLEAN NOT NULL DEFAULT FALSE,
    email_notifications BOOLEAN NOT NULL DEFAULT FALSE,
    preferred_llm_provider TEXT NOT NULL DEFAULT 'local_free'
        CHECK (preferred_llm_provider IN ('local_free', 'ollama', 'gemini', 'openai', 'anthropic')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_user_settings_user_provider
    ON public.user_settings (user_id, preferred_llm_provider);

DROP TRIGGER IF EXISTS trg_user_settings_updated_at ON public.user_settings;
CREATE TRIGGER trg_user_settings_updated_at
    BEFORE UPDATE ON public.user_settings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 1.6 public.uploaded_documents
CREATE TABLE IF NOT EXISTS public.uploaded_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    filename TEXT NOT NULL CHECK (char_length(trim(filename)) BETWEEN 1 AND 255),
    mime_type TEXT NOT NULL DEFAULT 'text/csv'
        CHECK (mime_type IN ('text/csv', 'text/plain', 'application/csv', 'application/pdf')),
    file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes >= 0),
    storage_bucket TEXT NOT NULL DEFAULT 'uploaded-documents'
        CHECK (storage_bucket IN ('uploaded-documents', 'imports')),
    storage_path TEXT NOT NULL
        CHECK (storage_path NOT LIKE '%..%' AND storage_path NOT LIKE '/%'),
    row_count INT CHECK (row_count IS NULL OR row_count >= 0),
    status TEXT NOT NULL DEFAULT 'uploaded'
        CHECK (status IN ('uploaded', 'previewed', 'processed', 'committed', 'failed', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_uploaded_documents_user_created
    ON public.uploaded_documents (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_uploaded_documents_user_status
    ON public.uploaded_documents (user_id, status);

-- ----------------------------------------------------------------------------
-- 2. AUTO-CREATE DEFAULT USER SETTINGS ON SIGNUP (Hardened SECURITY DEFINER)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.handle_new_user_settings()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.user_settings (
        user_id,
        default_currency,
        timezone,
        locale,
        ai_processing_consent,
        email_notifications,
        preferred_llm_provider
    )
    VALUES (
        NEW.id,
        'TRY',
        'Europe/Istanbul',
        'tr-TR',
        FALSE,
        FALSE,
        'local_free'
    )
    ON CONFLICT (user_id) DO NOTHING;
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.handle_new_user_settings() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS on_auth_user_created_settings ON auth.users;
CREATE TRIGGER on_auth_user_created_settings
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user_settings();

-- Idempotent backfill for any pre-existing auth.users rows
INSERT INTO public.user_settings (user_id)
SELECT id FROM auth.users
ON CONFLICT (user_id) DO NOTHING;

-- ----------------------------------------------------------------------------
-- 3. REVOKE ALL FROM PUBLIC & anon, GRANT TO authenticated
-- ----------------------------------------------------------------------------
REVOKE ALL ON TABLE
    public.income,
    public.expenses,
    public.financial_reports,
    public.ai_analysis_history,
    public.user_settings,
    public.uploaded_documents
FROM PUBLIC, anon;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.income,
    public.expenses,
    public.financial_reports,
    public.ai_analysis_history,
    public.user_settings,
    public.uploaded_documents
TO authenticated;

-- ----------------------------------------------------------------------------
-- 4. ENABLE + FORCE ROW LEVEL SECURITY ON ALL 6 NEW TABLES
-- ----------------------------------------------------------------------------
ALTER TABLE public.income ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.income FORCE ROW LEVEL SECURITY;

ALTER TABLE public.expenses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.expenses FORCE ROW LEVEL SECURITY;

ALTER TABLE public.financial_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.financial_reports FORCE ROW LEVEL SECURITY;

ALTER TABLE public.ai_analysis_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_analysis_history FORCE ROW LEVEL SECURITY;

ALTER TABLE public.user_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_settings FORCE ROW LEVEL SECURITY;

ALTER TABLE public.uploaded_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.uploaded_documents FORCE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 5. STRICT TO authenticated RLS POLICIES USING (select auth.uid()) = user_id
--    Every UPDATE policy enforces BOTH USING and WITH CHECK.
-- ----------------------------------------------------------------------------

-- income
DROP POLICY IF EXISTS income_select_own ON public.income;
CREATE POLICY income_select_own ON public.income
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS income_insert_own ON public.income;
CREATE POLICY income_insert_own ON public.income
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS income_update_own ON public.income;
CREATE POLICY income_update_own ON public.income
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS income_delete_own ON public.income;
CREATE POLICY income_delete_own ON public.income
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- expenses
DROP POLICY IF EXISTS expenses_select_own ON public.expenses;
CREATE POLICY expenses_select_own ON public.expenses
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS expenses_insert_own ON public.expenses;
CREATE POLICY expenses_insert_own ON public.expenses
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS expenses_update_own ON public.expenses;
CREATE POLICY expenses_update_own ON public.expenses
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS expenses_delete_own ON public.expenses;
CREATE POLICY expenses_delete_own ON public.expenses
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- financial_reports
DROP POLICY IF EXISTS financial_reports_select_own ON public.financial_reports;
CREATE POLICY financial_reports_select_own ON public.financial_reports
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS financial_reports_insert_own ON public.financial_reports;
CREATE POLICY financial_reports_insert_own ON public.financial_reports
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS financial_reports_update_own ON public.financial_reports;
CREATE POLICY financial_reports_update_own ON public.financial_reports
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS financial_reports_delete_own ON public.financial_reports;
CREATE POLICY financial_reports_delete_own ON public.financial_reports
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- ai_analysis_history
DROP POLICY IF EXISTS ai_analysis_history_select_own ON public.ai_analysis_history;
CREATE POLICY ai_analysis_history_select_own ON public.ai_analysis_history
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS ai_analysis_history_insert_own ON public.ai_analysis_history;
CREATE POLICY ai_analysis_history_insert_own ON public.ai_analysis_history
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS ai_analysis_history_update_own ON public.ai_analysis_history;
CREATE POLICY ai_analysis_history_update_own ON public.ai_analysis_history
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS ai_analysis_history_delete_own ON public.ai_analysis_history;
CREATE POLICY ai_analysis_history_delete_own ON public.ai_analysis_history
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- user_settings
DROP POLICY IF EXISTS user_settings_select_own ON public.user_settings;
CREATE POLICY user_settings_select_own ON public.user_settings
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS user_settings_insert_own ON public.user_settings;
CREATE POLICY user_settings_insert_own ON public.user_settings
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS user_settings_update_own ON public.user_settings;
CREATE POLICY user_settings_update_own ON public.user_settings
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS user_settings_delete_own ON public.user_settings;
CREATE POLICY user_settings_delete_own ON public.user_settings
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- uploaded_documents
DROP POLICY IF EXISTS uploaded_documents_select_own ON public.uploaded_documents;
CREATE POLICY uploaded_documents_select_own ON public.uploaded_documents
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS uploaded_documents_insert_own ON public.uploaded_documents;
CREATE POLICY uploaded_documents_insert_own ON public.uploaded_documents
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS uploaded_documents_update_own ON public.uploaded_documents;
CREATE POLICY uploaded_documents_update_own ON public.uploaded_documents
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);
DROP POLICY IF EXISTS uploaded_documents_delete_own ON public.uploaded_documents;
CREATE POLICY uploaded_documents_delete_own ON public.uploaded_documents
    FOR DELETE TO authenticated
    USING ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 6. PRIVATE STORAGE BUCKETS & POLICIES (financial-reports, uploaded-documents)
--    Path convention: {auth.uid()}/{object_id}.{ext}
--    Both buckets are strictly private (public = false).
-- ----------------------------------------------------------------------------
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
    ('financial-reports',  'financial-reports',  FALSE, 10485760, ARRAY['application/pdf']),
    ('uploaded-documents', 'uploaded-documents', FALSE,  4194304, ARRAY['text/csv', 'text/plain', 'application/csv', 'application/pdf'])
ON CONFLICT (id) DO NOTHING;

-- financial-reports bucket policies
DROP POLICY IF EXISTS storage_financial_reports_select_own ON storage.objects;
CREATE POLICY storage_financial_reports_select_own ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'financial-reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
DROP POLICY IF EXISTS storage_financial_reports_insert_own ON storage.objects;
CREATE POLICY storage_financial_reports_insert_own ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'financial-reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
DROP POLICY IF EXISTS storage_financial_reports_update_own ON storage.objects;
CREATE POLICY storage_financial_reports_update_own ON storage.objects
    FOR UPDATE TO authenticated
    USING (
        bucket_id = 'financial-reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    )
    WITH CHECK (
        bucket_id = 'financial-reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
DROP POLICY IF EXISTS storage_financial_reports_delete_own ON storage.objects;
CREATE POLICY storage_financial_reports_delete_own ON storage.objects
    FOR DELETE TO authenticated
    USING (
        bucket_id = 'financial-reports'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

-- uploaded-documents bucket policies
DROP POLICY IF EXISTS storage_uploaded_documents_select_own ON storage.objects;
CREATE POLICY storage_uploaded_documents_select_own ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'uploaded-documents'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
DROP POLICY IF EXISTS storage_uploaded_documents_insert_own ON storage.objects;
CREATE POLICY storage_uploaded_documents_insert_own ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'uploaded-documents'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
DROP POLICY IF EXISTS storage_uploaded_documents_update_own ON storage.objects;
CREATE POLICY storage_uploaded_documents_update_own ON storage.objects
    FOR UPDATE TO authenticated
    USING (
        bucket_id = 'uploaded-documents'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    )
    WITH CHECK (
        bucket_id = 'uploaded-documents'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
DROP POLICY IF EXISTS storage_uploaded_documents_delete_own ON storage.objects;
CREATE POLICY storage_uploaded_documents_delete_own ON storage.objects
    FOR DELETE TO authenticated
    USING (
        bucket_id = 'uploaded-documents'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
