-- ============================================================================
-- AI Finance Agent — pgTAP RLS & Cross-Tenant Isolation Tests (All 20 Tables)
-- Run with: supabase test db
-- Covers:
--   - 14 Core Tables (migration 20261226000001)
--   -  6 Integration Tables (migration 20261226000002)
--   -  4 Private Storage Buckets (imports, reports, financial-reports, uploaded-documents)
-- Verifies:
--   1. on_auth_user_created / on_auth_user_created_settings triggers work (ai_processing_consent = FALSE)
--   2. anon role gets zero access (42501) on ALL 20 tables
--   3. Alice cannot SELECT any of Bob's rows across ALL 20 tables
--   4. System categories (15) are readable by authenticated users and immutable
--   5. audit_events is append-only for authenticated users
--   6. Spoofed user_id INSERT rejected (42501)
--   7. Spoofed user_id UPDATE rejected by WITH CHECK (42501)
--   8. Composite FK blocks cross-tenant job_id links (23503)
--   9. Alice cannot UPDATE or DELETE Bob's rows (data survives unchanged)
--  10. Private Storage buckets isolate objects per (storage.foldername(name))[1]
-- ============================================================================

BEGIN;
SELECT plan(82);

-- Setup two isolated synthetic users in auth.users
INSERT INTO auth.users (id, instance_id, aud, role, email, raw_user_meta_data, created_at, updated_at)
VALUES
    ('11111111-1111-4111-8111-111111111111', '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'alice@example.test', '{"display_name":"Alice Test"}', now(), now()),
    ('22222222-2222-4222-8222-222222222222', '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'bob@example.test',   '{"display_name":"Bob Test"}',   now(), now())
ON CONFLICT (id) DO NOTHING;

-- ----------------------------------------------------------------------------
-- 0. Verify signup triggers auto-created profiles & user_settings (consent=FALSE)
--    [Assertions 1-3]
-- ----------------------------------------------------------------------------
SELECT is(
    (SELECT count(*)::int FROM public.profiles WHERE id = '22222222-2222-4222-8222-222222222222'),
    1,
    'Trigger auto-created Bob profile row'
);
SELECT is(
    (SELECT ai_processing_consent FROM public.user_settings WHERE user_id = '11111111-1111-4111-8111-111111111111'),
    FALSE,
    'Trigger auto-created Alice user_settings with ai_processing_consent = FALSE'
);
SELECT is(
    (SELECT ai_processing_consent FROM public.user_settings WHERE user_id = '22222222-2222-4222-8222-222222222222'),
    FALSE,
    'Trigger auto-created Bob user_settings with ai_processing_consent = FALSE'
);

-- Seed Bob's private rows across all user-owned tables as superuser/postgres
INSERT INTO public.financial_accounts (id, user_id, name, account_type, currency, opening_balance_minor)
VALUES ('bbbbbbbb-0000-4000-8000-000000000001', '22222222-2222-4222-8222-222222222222', 'Bob Vadesiz', 'checking', 'TRY', 100000);

INSERT INTO public.categories (id, user_id, slug, name_tr, kind, is_essential, is_system)
VALUES ('bbbbbbbb-0000-4000-8000-000000000013', '22222222-2222-4222-8222-222222222222', 'bob_ozel', 'Bob Ozel', 'expense', FALSE, FALSE);

INSERT INTO public.transactions (id, user_id, account_id, category_id, type, amount_minor, currency, occurred_on, description)
VALUES ('bbbbbbbb-0000-4000-8000-000000000002', '22222222-2222-4222-8222-222222222222', 'bbbbbbbb-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000003', 'expense', 50000, 'TRY', DATE '2026-12-01', 'Bob Market');

INSERT INTO public.budgets (id, user_id, category_id, period_month, limit_minor, currency)
VALUES ('bbbbbbbb-0000-4000-8000-000000000003', '22222222-2222-4222-8222-222222222222', '00000000-0000-4000-8000-000000000003', DATE '2026-12-01', 40000, 'TRY');

INSERT INTO public.savings_goals (id, user_id, name, target_minor, current_minor, currency)
VALUES ('bbbbbbbb-0000-4000-8000-000000000004', '22222222-2222-4222-8222-222222222222', 'Bob Hedef', 1000000, 200000, 'TRY');

INSERT INTO public.analysis_jobs (id, user_id, status, currency)
VALUES ('bbbbbbbb-0000-4000-8000-000000000005', '22222222-2222-4222-8222-222222222222', 'completed', 'TRY');

INSERT INTO public.analysis_results (id, job_id, user_id, metrics_json, summary_tr)
VALUES ('bbbbbbbb-0000-4000-8000-000000000006', 'bbbbbbbb-0000-4000-8000-000000000005', '22222222-2222-4222-8222-222222222222', '{}'::jsonb, 'Bob ozel ozet');

INSERT INTO public.agent_runs (id, job_id, user_id, agent_name, provider, model_id)
VALUES ('bbbbbbbb-0000-4000-8000-000000000007', 'bbbbbbbb-0000-4000-8000-000000000005', '22222222-2222-4222-8222-222222222222', 'extraction', 'local_free', 'local_v1');

INSERT INTO public.recommendations (id, job_id, user_id, title_tr, description_tr)
VALUES ('bbbbbbbb-0000-4000-8000-000000000008', 'bbbbbbbb-0000-4000-8000-000000000005', '22222222-2222-4222-8222-222222222222', 'Bob Oneri', 'Bob ozel oneri');

INSERT INTO public.imports (id, user_id, filename_sanitized, storage_path, file_size_bytes, sha256_hash)
VALUES ('bbbbbbbb-0000-4000-8000-000000000009', '22222222-2222-4222-8222-222222222222', 'bob.csv', '22222222-2222-4222-8222-222222222222/bob.csv', 120, 'abc123');

INSERT INTO public.reports (id, user_id, job_id, title_tr, storage_path, file_size_bytes, sha256_hash)
VALUES ('bbbbbbbb-0000-4000-8000-000000000010', '22222222-2222-4222-8222-222222222222', 'bbbbbbbb-0000-4000-8000-000000000005', 'Bob Rapor', '22222222-2222-4222-8222-222222222222/bob.pdf', 1024, 'def456');

INSERT INTO public.user_consents (id, user_id, consent_type, version, granted, granted_at)
VALUES ('bbbbbbbb-0000-4000-8000-000000000011', '22222222-2222-4222-8222-222222222222', 'ai_processing', '1.0', TRUE, now());

INSERT INTO public.audit_events (id, user_id, event_type)
VALUES ('bbbbbbbb-0000-4000-8000-000000000012', '22222222-2222-4222-8222-222222222222', 'login');

-- Seed Bob's private rows for the 6 new integration tables (user_settings already created)
INSERT INTO public.income (id, user_id, account_id, category_id, description, amount_minor, currency, received_at, is_recurring, source)
VALUES ('bbbbbbbb-0000-4000-8000-000000000014', '22222222-2222-4222-8222-222222222222', 'bbbbbbbb-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000015', 'Bob Maas', 5000000, 'TRY', DATE '2026-12-01', TRUE, 'manual');

INSERT INTO public.expenses (id, user_id, account_id, category_id, category_slug, description, amount_minor, currency, spent_at, is_recurring, is_approximate, source)
VALUES ('bbbbbbbb-0000-4000-8000-000000000015', '22222222-2222-4222-8222-222222222222', 'bbbbbbbb-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000001', 'konut_kira', 'Bob Kira', 1500000, 'TRY', DATE '2026-12-01', TRUE, FALSE, 'manual');

INSERT INTO public.financial_reports (id, user_id, job_id, title, currency, period_start, period_end, storage_bucket, storage_path, file_size_bytes, sha256_hash, summary_json)
VALUES ('bbbbbbbb-0000-4000-8000-000000000016', '22222222-2222-4222-8222-222222222222', 'bbbbbbbb-0000-4000-8000-000000000005', 'Bob Finansal Rapor', 'TRY', DATE '2026-12-01', DATE '2026-12-31', 'financial-reports', '22222222-2222-4222-8222-222222222222/bob-fin-report.pdf', 2048, 'ghi789', '{}'::jsonb);

INSERT INTO public.ai_analysis_history (id, user_id, job_id, status, currency, period_start, period_end, provider, result_json, critic_status, completed_at)
VALUES ('bbbbbbbb-0000-4000-8000-000000000017', '22222222-2222-4222-8222-222222222222', 'bbbbbbbb-0000-4000-8000-000000000005', 'completed', 'TRY', DATE '2026-12-01', DATE '2026-12-31', 'local_free', '{}'::jsonb, 'approved', now());

INSERT INTO public.uploaded_documents (id, user_id, filename, mime_type, file_size_bytes, storage_bucket, storage_path, row_count, status)
VALUES ('bbbbbbbb-0000-4000-8000-000000000018', '22222222-2222-4222-8222-222222222222', 'bob-doc.csv', 'text/csv', 512, 'uploaded-documents', '22222222-2222-4222-8222-222222222222/bob-doc.csv', 10, 'uploaded');

-- Seed Bob's private objects in all 4 private Storage buckets
INSERT INTO storage.objects (bucket_id, name)
VALUES
    ('imports',            '22222222-2222-4222-8222-222222222222/bob.csv'),
    ('reports',            '22222222-2222-4222-8222-222222222222/bob.pdf'),
    ('financial-reports',  '22222222-2222-4222-8222-222222222222/bob-fin-report.pdf'),
    ('uploaded-documents', '22222222-2222-4222-8222-222222222222/bob-doc.csv')
ON CONFLICT (bucket_id, name) DO NOTHING;

-- Verify new buckets exist and are strictly private [Assertions 73-74 placed here logically — numbered below]
SELECT is(
    (SELECT public FROM storage.buckets WHERE id = 'financial-reports'),
    FALSE,
    'Storage bucket financial-reports is strictly private'
);
SELECT is(
    (SELECT public FROM storage.buckets WHERE id = 'uploaded-documents'),
    FALSE,
    'Storage bucket uploaded-documents is strictly private'
);

-- ----------------------------------------------------------------------------
-- 1. Confirm anon role is denied (42501) on ALL 20 tables
--    [Assertions 6-25]
-- ----------------------------------------------------------------------------
SET LOCAL ROLE anon;
SELECT throws_ok('SELECT count(*) FROM public.profiles',            '42501', NULL, 'anon cannot select profiles');
SELECT throws_ok('SELECT count(*) FROM public.financial_accounts',  '42501', NULL, 'anon cannot select financial_accounts');
SELECT throws_ok('SELECT count(*) FROM public.categories',          '42501', NULL, 'anon cannot select categories');
SELECT throws_ok('SELECT count(*) FROM public.transactions',        '42501', NULL, 'anon cannot select transactions');
SELECT throws_ok('SELECT count(*) FROM public.budgets',             '42501', NULL, 'anon cannot select budgets');
SELECT throws_ok('SELECT count(*) FROM public.savings_goals',       '42501', NULL, 'anon cannot select savings_goals');
SELECT throws_ok('SELECT count(*) FROM public.analysis_jobs',       '42501', NULL, 'anon cannot select analysis_jobs');
SELECT throws_ok('SELECT count(*) FROM public.analysis_results',    '42501', NULL, 'anon cannot select analysis_results');
SELECT throws_ok('SELECT count(*) FROM public.agent_runs',          '42501', NULL, 'anon cannot select agent_runs');
SELECT throws_ok('SELECT count(*) FROM public.recommendations',     '42501', NULL, 'anon cannot select recommendations');
SELECT throws_ok('SELECT count(*) FROM public.imports',             '42501', NULL, 'anon cannot select imports');
SELECT throws_ok('SELECT count(*) FROM public.reports',             '42501', NULL, 'anon cannot select reports');
SELECT throws_ok('SELECT count(*) FROM public.user_consents',       '42501', NULL, 'anon cannot select user_consents');
SELECT throws_ok('SELECT count(*) FROM public.audit_events',        '42501', NULL, 'anon cannot select audit_events');
SELECT throws_ok('SELECT count(*) FROM public.income',              '42501', NULL, 'anon cannot select income');
SELECT throws_ok('SELECT count(*) FROM public.expenses',            '42501', NULL, 'anon cannot select expenses');
SELECT throws_ok('SELECT count(*) FROM public.financial_reports',   '42501', NULL, 'anon cannot select financial_reports');
SELECT throws_ok('SELECT count(*) FROM public.ai_analysis_history', '42501', NULL, 'anon cannot select ai_analysis_history');
SELECT throws_ok('SELECT count(*) FROM public.user_settings',       '42501', NULL, 'anon cannot select user_settings');
SELECT throws_ok('SELECT count(*) FROM public.uploaded_documents',  '42501', NULL, 'anon cannot select uploaded_documents');
RESET ROLE;

-- ----------------------------------------------------------------------------
-- 2. Act as User A (Alice) — must see ZERO of Bob's rows across ALL 20 tables
--    [Assertions 26-45]
-- ----------------------------------------------------------------------------
SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '11111111-1111-4111-8111-111111111111', TRUE);
SELECT set_config('request.jwt.claims', '{"sub":"11111111-1111-4111-8111-111111111111","role":"authenticated"}', TRUE);

SELECT is((SELECT count(*)::int FROM public.profiles WHERE id = '22222222-2222-4222-8222-222222222222'), 0, 'Alice cannot read Bob profile');
SELECT is((SELECT count(*)::int FROM public.financial_accounts), 0, 'Alice cannot read Bob financial_accounts');
SELECT is((SELECT count(*)::int FROM public.categories WHERE is_system = FALSE), 0, 'Alice cannot read Bob custom categories');
SELECT is((SELECT count(*)::int FROM public.transactions), 0, 'Alice cannot read Bob transactions');
SELECT is((SELECT count(*)::int FROM public.budgets), 0, 'Alice cannot read Bob budgets');
SELECT is((SELECT count(*)::int FROM public.savings_goals), 0, 'Alice cannot read Bob savings_goals');
SELECT is((SELECT count(*)::int FROM public.analysis_jobs), 0, 'Alice cannot read Bob analysis_jobs');
SELECT is((SELECT count(*)::int FROM public.analysis_results), 0, 'Alice cannot read Bob analysis_results');
SELECT is((SELECT count(*)::int FROM public.agent_runs), 0, 'Alice cannot read Bob agent_runs');
SELECT is((SELECT count(*)::int FROM public.recommendations), 0, 'Alice cannot read Bob recommendations');
SELECT is((SELECT count(*)::int FROM public.imports), 0, 'Alice cannot read Bob imports');
SELECT is((SELECT count(*)::int FROM public.reports), 0, 'Alice cannot read Bob reports');
SELECT is((SELECT count(*)::int FROM public.user_consents), 0, 'Alice cannot read Bob user_consents');
SELECT is((SELECT count(*)::int FROM public.audit_events), 0, 'Alice cannot read Bob audit_events');
SELECT is((SELECT count(*)::int FROM public.income), 0, 'Alice cannot read Bob income');
SELECT is((SELECT count(*)::int FROM public.expenses), 0, 'Alice cannot read Bob expenses');
SELECT is((SELECT count(*)::int FROM public.financial_reports), 0, 'Alice cannot read Bob financial_reports');
SELECT is((SELECT count(*)::int FROM public.ai_analysis_history), 0, 'Alice cannot read Bob ai_analysis_history');
SELECT is((SELECT count(*)::int FROM public.user_settings WHERE user_id = '22222222-2222-4222-8222-222222222222'), 0, 'Alice cannot read Bob user_settings');
SELECT is((SELECT count(*)::int FROM public.uploaded_documents), 0, 'Alice cannot read Bob uploaded_documents');

-- ----------------------------------------------------------------------------
-- 3. System categories readable & immutable; audit_events append-only
--    [Assertions 46-49]
-- ----------------------------------------------------------------------------
SELECT ok((SELECT count(*)::int FROM public.categories WHERE is_system = TRUE) = 15, 'Authenticated user can read all 15 system categories');
SELECT throws_ok(
    $$INSERT INTO public.categories (user_id, slug, name_tr, is_system) VALUES (NULL, 'hack_sys', 'Hack', TRUE)$$,
    '42501',
    NULL,
    'Alice cannot insert system category'
);
SELECT throws_ok(
    $$UPDATE public.audit_events SET event_type = 'tampered' WHERE id = 'bbbbbbbb-0000-4000-8000-000000000012'$$,
    '42501',
    NULL,
    'authenticated cannot update audit_events'
);
SELECT throws_ok(
    $$DELETE FROM public.audit_events WHERE id = 'bbbbbbbb-0000-4000-8000-000000000012'$$,
    '42501',
    NULL,
    'authenticated cannot delete audit_events'
);

-- ----------------------------------------------------------------------------
-- 4. Spoofed user_id on INSERT rejected (42501)
--    [Assertions 50-56]
-- ----------------------------------------------------------------------------
SELECT throws_ok(
    $$INSERT INTO public.transactions (user_id, type, amount_minor, currency, occurred_on, description)
      VALUES ('22222222-2222-4222-8222-222222222222', 'expense', 100, 'TRY', DATE '2026-12-02', 'Spoof')$$,
    '42501', NULL, 'Alice cannot insert transaction for Bob'
);
SELECT throws_ok(
    $$INSERT INTO public.income (user_id, description, amount_minor, currency, received_at)
      VALUES ('22222222-2222-4222-8222-222222222222', 'Spoof Income', 100, 'TRY', DATE '2026-12-02')$$,
    '42501', NULL, 'Alice cannot insert income for Bob'
);
SELECT throws_ok(
    $$INSERT INTO public.expenses (user_id, description, amount_minor, currency, spent_at)
      VALUES ('22222222-2222-4222-8222-222222222222', 'Spoof Expense', 100, 'TRY', DATE '2026-12-02')$$,
    '42501', NULL, 'Alice cannot insert expense for Bob'
);
SELECT throws_ok(
    $$INSERT INTO public.financial_reports (user_id, title, currency, storage_path)
      VALUES ('22222222-2222-4222-8222-222222222222', 'Spoof Report', 'TRY', '22222222-2222-4222-8222-222222222222/spoof.pdf')$$,
    '42501', NULL, 'Alice cannot insert financial_reports for Bob'
);
SELECT throws_ok(
    $$INSERT INTO public.ai_analysis_history (user_id, status, currency, provider)
      VALUES ('22222222-2222-4222-8222-222222222222', 'completed', 'TRY', 'local_free')$$,
    '42501', NULL, 'Alice cannot insert ai_analysis_history for Bob'
);
SELECT throws_ok(
    $$INSERT INTO public.user_settings (user_id, default_currency)
      VALUES ('33333333-3333-4333-8333-333333333333', 'USD')$$,
    '42501', NULL, 'Alice cannot insert user_settings for another user'
);
SELECT throws_ok(
    $$INSERT INTO public.uploaded_documents (user_id, filename, file_size_bytes, storage_path)
      VALUES ('22222222-2222-4222-8222-222222222222', 'spoof.csv', 10, '22222222-2222-4222-8222-222222222222/spoof.csv')$$,
    '42501', NULL, 'Alice cannot insert uploaded_documents for Bob'
);

-- ----------------------------------------------------------------------------
-- 5. Alice creates her own rows, then attempts spoofed user_id UPDATE
--    -> rejected by WITH CHECK (42501)
--    [Assertions 57-63]
-- ----------------------------------------------------------------------------
INSERT INTO public.transactions (id, user_id, type, amount_minor, currency, occurred_on, description)
VALUES ('aaaaaaaa-0000-4000-8000-000000000002', '11111111-1111-4111-8111-111111111111', 'expense', 25000, 'TRY', DATE '2026-12-02', 'Alice Market');
INSERT INTO public.income (id, user_id, description, amount_minor, currency, received_at)
VALUES ('aaaaaaaa-0000-4000-8000-000000000014', '11111111-1111-4111-8111-111111111111', 'Alice Maas', 4000000, 'TRY', DATE '2026-12-02');
INSERT INTO public.expenses (id, user_id, description, amount_minor, currency, spent_at)
VALUES ('aaaaaaaa-0000-4000-8000-000000000015', '11111111-1111-4111-8111-111111111111', 'Alice Fatura', 120000, 'TRY', DATE '2026-12-02');
INSERT INTO public.financial_reports (id, user_id, title, currency, storage_path)
VALUES ('aaaaaaaa-0000-4000-8000-000000000016', '11111111-1111-4111-8111-111111111111', 'Alice Rapor', 'TRY', '11111111-1111-4111-8111-111111111111/alice.pdf');
INSERT INTO public.ai_analysis_history (id, user_id, status, currency, provider)
VALUES ('aaaaaaaa-0000-4000-8000-000000000017', '11111111-1111-4111-8111-111111111111', 'queued', 'TRY', 'local_free');
INSERT INTO public.uploaded_documents (id, user_id, filename, file_size_bytes, storage_path)
VALUES ('aaaaaaaa-0000-4000-8000-000000000018', '11111111-1111-4111-8111-111111111111', 'alice.csv', 100, '11111111-1111-4111-8111-111111111111/alice.csv');

SELECT throws_ok(
    $$UPDATE public.transactions SET user_id = '22222222-2222-4222-8222-222222222222' WHERE id = 'aaaaaaaa-0000-4000-8000-000000000002'$$,
    '42501', NULL, 'WITH CHECK blocks Alice spoofing user_id on transactions UPDATE'
);
SELECT throws_ok(
    $$UPDATE public.income SET user_id = '22222222-2222-4222-8222-222222222222' WHERE id = 'aaaaaaaa-0000-4000-8000-000000000014'$$,
    '42501', NULL, 'WITH CHECK blocks Alice spoofing user_id on income UPDATE'
);
SELECT throws_ok(
    $$UPDATE public.expenses SET user_id = '22222222-2222-4222-8222-222222222222' WHERE id = 'aaaaaaaa-0000-4000-8000-000000000015'$$,
    '42501', NULL, 'WITH CHECK blocks Alice spoofing user_id on expenses UPDATE'
);
SELECT throws_ok(
    $$UPDATE public.financial_reports SET user_id = '22222222-2222-4222-8222-222222222222' WHERE id = 'aaaaaaaa-0000-4000-8000-000000000016'$$,
    '42501', NULL, 'WITH CHECK blocks Alice spoofing user_id on financial_reports UPDATE'
);
SELECT throws_ok(
    $$UPDATE public.ai_analysis_history SET user_id = '22222222-2222-4222-8222-222222222222' WHERE id = 'aaaaaaaa-0000-4000-8000-000000000017'$$,
    '42501', NULL, 'WITH CHECK blocks Alice spoofing user_id on ai_analysis_history UPDATE'
);
SELECT throws_ok(
    $$UPDATE public.user_settings SET user_id = '22222222-2222-4222-8222-222222222222' WHERE user_id = '11111111-1111-4111-8111-111111111111'$$,
    '42501', NULL, 'WITH CHECK blocks Alice spoofing user_id on user_settings UPDATE'
);
SELECT throws_ok(
    $$UPDATE public.uploaded_documents SET user_id = '22222222-2222-4222-8222-222222222222' WHERE id = 'aaaaaaaa-0000-4000-8000-000000000018'$$,
    '42501', NULL, 'WITH CHECK blocks Alice spoofing user_id on uploaded_documents UPDATE'
);

-- ----------------------------------------------------------------------------
-- 6. Composite FK blocks attaching records to Bob's analysis_job (23503)
--    [Assertions 64-66]
-- ----------------------------------------------------------------------------
SELECT throws_ok(
    $$INSERT INTO public.analysis_results (job_id, user_id, metrics_json, summary_tr)
      VALUES ('bbbbbbbb-0000-4000-8000-000000000005', '11111111-1111-4111-8111-111111111111', '{}'::jsonb, 'Cross tenant')$$,
    '23503', NULL, 'Composite FK blocks cross-tenant analysis_result insert'
);
SELECT throws_ok(
    $$INSERT INTO public.financial_reports (user_id, job_id, title, currency, storage_path)
      VALUES ('11111111-1111-4111-8111-111111111111', 'bbbbbbbb-0000-4000-8000-000000000005', 'Cross tenant', 'TRY', '11111111-1111-4111-8111-111111111111/x.pdf')$$,
    '23503', NULL, 'Composite FK blocks cross-tenant financial_reports insert'
);
SELECT throws_ok(
    $$INSERT INTO public.ai_analysis_history (user_id, job_id, status, currency, provider)
      VALUES ('11111111-1111-4111-8111-111111111111', 'bbbbbbbb-0000-4000-8000-000000000005', 'completed', 'TRY', 'local_free')$$,
    '23503', NULL, 'Composite FK blocks cross-tenant ai_analysis_history insert'
);

-- ----------------------------------------------------------------------------
-- 7. Alice attempts UPDATE and DELETE on Bob's rows (must affect 0 rows)
-- ----------------------------------------------------------------------------
UPDATE public.financial_accounts  SET name = 'HACKED'              WHERE id = 'bbbbbbbb-0000-4000-8000-000000000001';
DELETE FROM public.financial_accounts                              WHERE id = 'bbbbbbbb-0000-4000-8000-000000000001';
UPDATE public.transactions        SET description = 'HACKED'       WHERE id = 'bbbbbbbb-0000-4000-8000-000000000002';
DELETE FROM public.transactions                                    WHERE id = 'bbbbbbbb-0000-4000-8000-000000000002';
UPDATE public.income              SET description = 'HACKED'       WHERE id = 'bbbbbbbb-0000-4000-8000-000000000014';
DELETE FROM public.income                                          WHERE id = 'bbbbbbbb-0000-4000-8000-000000000014';
UPDATE public.expenses            SET description = 'HACKED'       WHERE id = 'bbbbbbbb-0000-4000-8000-000000000015';
DELETE FROM public.expenses                                        WHERE id = 'bbbbbbbb-0000-4000-8000-000000000015';
UPDATE public.financial_reports   SET title = 'HACKED'             WHERE id = 'bbbbbbbb-0000-4000-8000-000000000016';
DELETE FROM public.financial_reports                               WHERE id = 'bbbbbbbb-0000-4000-8000-000000000016';
UPDATE public.ai_analysis_history SET provider = 'hacked'          WHERE id = 'bbbbbbbb-0000-4000-8000-000000000017';
DELETE FROM public.ai_analysis_history                             WHERE id = 'bbbbbbbb-0000-4000-8000-000000000017';
UPDATE public.user_settings       SET default_currency = 'USD'     WHERE user_id = '22222222-2222-4222-8222-222222222222';
DELETE FROM public.user_settings                                   WHERE user_id = '22222222-2222-4222-8222-222222222222';
UPDATE public.uploaded_documents  SET filename = 'hacked.csv'      WHERE id = 'bbbbbbbb-0000-4000-8000-000000000018';
DELETE FROM public.uploaded_documents                              WHERE id = 'bbbbbbbb-0000-4000-8000-000000000018';

-- ----------------------------------------------------------------------------
-- 8. Private Storage isolation for Alice across all 4 private buckets
--    [Assertions 67-73]
-- ----------------------------------------------------------------------------
SELECT is((SELECT count(*)::int FROM storage.objects WHERE bucket_id = 'imports'),            0, 'Alice cannot list Bob objects in imports bucket');
SELECT is((SELECT count(*)::int FROM storage.objects WHERE bucket_id = 'reports'),            0, 'Alice cannot list Bob objects in reports bucket');
SELECT is((SELECT count(*)::int FROM storage.objects WHERE bucket_id = 'financial-reports'),  0, 'Alice cannot list Bob objects in financial-reports bucket');
SELECT is((SELECT count(*)::int FROM storage.objects WHERE bucket_id = 'uploaded-documents'), 0, 'Alice cannot list Bob objects in uploaded-documents bucket');

SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name) VALUES ('financial-reports', '22222222-2222-4222-8222-222222222222/evil.pdf')$$,
    '42501', NULL, 'Alice cannot upload into Bob folder in financial-reports'
);
SELECT throws_ok(
    $$INSERT INTO storage.objects (bucket_id, name) VALUES ('uploaded-documents', '22222222-2222-4222-8222-222222222222/evil.csv')$$,
    '42501', NULL, 'Alice cannot upload into Bob folder in uploaded-documents'
);

-- Alice uploads her own object, then attempts moving it into Bob's folder (WITH CHECK)
INSERT INTO storage.objects (bucket_id, name)
VALUES ('financial-reports', '11111111-1111-4111-8111-111111111111/alice.pdf');
SELECT throws_ok(
    $$UPDATE storage.objects SET name = '22222222-2222-4222-8222-222222222222/stolen.pdf'
      WHERE bucket_id = 'financial-reports' AND name = '11111111-1111-4111-8111-111111111111/alice.pdf'$$,
    '42501', NULL, 'WITH CHECK blocks Alice moving object into Bob folder in financial-reports'
);

-- Attempt cross-tenant storage DELETE (must affect 0 rows)
DELETE FROM storage.objects
WHERE bucket_id IN ('financial-reports', 'uploaded-documents')
  AND name LIKE '22222222-2222-4222-8222-222222222222/%';

RESET ROLE;

-- ----------------------------------------------------------------------------
-- 9. Verify all of Bob's database rows & storage objects survived unchanged
--    [Assertions 74-82]
-- ----------------------------------------------------------------------------
SELECT is((SELECT name             FROM public.financial_accounts  WHERE id = 'bbbbbbbb-0000-4000-8000-000000000001'), 'Bob Vadesiz',        'Bob financial_accounts survived Alice update/delete');
SELECT is((SELECT description      FROM public.transactions        WHERE id = 'bbbbbbbb-0000-4000-8000-000000000002'), 'Bob Market',         'Bob transactions survived Alice update/delete');
SELECT is((SELECT description      FROM public.income              WHERE id = 'bbbbbbbb-0000-4000-8000-000000000014'), 'Bob Maas',           'Bob income survived Alice update/delete');
SELECT is((SELECT description      FROM public.expenses            WHERE id = 'bbbbbbbb-0000-4000-8000-000000000015'), 'Bob Kira',           'Bob expenses survived Alice update/delete');
SELECT is((SELECT title            FROM public.financial_reports   WHERE id = 'bbbbbbbb-0000-4000-8000-000000000016'), 'Bob Finansal Rapor', 'Bob financial_reports survived Alice update/delete');
SELECT is((SELECT provider         FROM public.ai_analysis_history WHERE id = 'bbbbbbbb-0000-4000-8000-000000000017'), 'local_free',         'Bob ai_analysis_history survived Alice update/delete');
SELECT is((SELECT default_currency FROM public.user_settings       WHERE user_id = '22222222-2222-4222-8222-222222222222'), 'TRY',           'Bob user_settings survived Alice update/delete');
SELECT is((SELECT filename         FROM public.uploaded_documents  WHERE id = 'bbbbbbbb-0000-4000-8000-000000000018'), 'bob-doc.csv',        'Bob uploaded_documents survived Alice update/delete');
SELECT is(
    (SELECT count(*)::int FROM storage.objects
     WHERE bucket_id IN ('financial-reports', 'uploaded-documents')
       AND name LIKE '22222222-2222-4222-8222-222222222222/%'),
    2,
    'Bob private storage objects survived Alice delete attempt'
);

SELECT * FROM finish();
ROLLBACK;
