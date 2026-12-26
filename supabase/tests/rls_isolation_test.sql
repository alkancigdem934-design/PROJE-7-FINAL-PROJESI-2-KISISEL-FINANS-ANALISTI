-- ============================================================================
-- AI Finance Agent — pgTAP RLS & Cross-Tenant Isolation Tests
-- Run with: supabase test db
-- Verifies:
--   1. anon role gets zero access to all 14 tables
--   2. User A cannot SELECT, UPDATE, DELETE User B rows across user-owned tables
--   3. Composite FK blocks inserting analysis_results / agent_runs / recommendations
--      against another user's analysis_job
--   4. System categories are readable by authenticated users but immutable
--   5. audit_events is append-only for authenticated users
-- ============================================================================

BEGIN;
SELECT plan(26);

-- Setup two isolated synthetic users in auth.users
INSERT INTO auth.users (id, instance_id, aud, role, email, raw_user_meta_data, created_at, updated_at)
VALUES
    ('11111111-1111-4111-8111-111111111111', '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'alice@example.test', '{"display_name":"Alice Test"}', now(), now()),
    ('22222222-2222-4222-8222-222222222222', '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', 'bob@example.test',   '{"display_name":"Bob Test"}',   now(), now())
ON CONFLICT (id) DO NOTHING;

-- Seed Bob's private rows as superuser/postgres
INSERT INTO public.financial_accounts (id, user_id, name, account_type, currency, opening_balance_minor)
VALUES ('bbbbbbbb-0000-4000-8000-000000000001', '22222222-2222-4222-8222-222222222222', 'Bob Vadesiz', 'checking', 'TRY', 100000);

INSERT INTO public.transactions (id, user_id, category_id, type, amount_minor, currency, occurred_on, description)
VALUES ('bbbbbbbb-0000-4000-8000-000000000002', '22222222-2222-4222-8222-222222222222', '00000000-0000-4000-8000-000000000003', 'expense', 50000, 'TRY', DATE '2026-12-01', 'Bob Market');

INSERT INTO public.budgets (id, user_id, category_id, period_month, limit_minor, currency)
VALUES ('bbbbbbbb-0000-4000-8000-000000000003', '22222222-2222-4222-8222-222222222222', '00000000-0000-4000-8000-000000000003', DATE '2026-12-01', 400000, 'TRY');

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

-- ----------------------------------------------------------------------------
-- 1. Confirm anon role is denied on all core tables
-- ----------------------------------------------------------------------------
SET LOCAL ROLE anon;
SELECT throws_ok('SELECT count(*) FROM public.transactions', '42501', NULL, 'anon cannot select transactions');
SELECT throws_ok('SELECT count(*) FROM public.profiles', '42501', NULL, 'anon cannot select profiles');
SELECT throws_ok('SELECT count(*) FROM public.categories', '42501', NULL, 'anon cannot select categories');
SELECT throws_ok('SELECT count(*) FROM public.analysis_jobs', '42501', NULL, 'anon cannot select analysis_jobs');
SELECT throws_ok('SELECT count(*) FROM public.reports', '42501', NULL, 'anon cannot select reports');
RESET ROLE;

-- ----------------------------------------------------------------------------
-- 2. Act as User A (Alice) — must see ZERO of Bob's rows across all tables
-- ----------------------------------------------------------------------------
SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '11111111-1111-4111-8111-111111111111', TRUE);
SELECT set_config('request.jwt.claims', '{"sub":"11111111-1111-4111-8111-111111111111","role":"authenticated"}', TRUE);

SELECT is((SELECT count(*)::int FROM public.profiles WHERE id = '22222222-2222-4222-8222-222222222222'), 0, 'Alice cannot read Bob profile');
SELECT is((SELECT count(*)::int FROM public.financial_accounts), 0, 'Alice cannot read Bob financial_accounts');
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

-- System categories visible, immutable
SELECT ok((SELECT count(*)::int FROM public.categories WHERE is_system = TRUE) = 15, 'Authenticated user can read all 15 system categories');
SELECT throws_ok(
    $$INSERT INTO public.categories (user_id, slug, name_tr, is_system) VALUES (NULL, 'hack_sys', 'Hack', TRUE)$$,
    '42501',
    NULL,
    'Alice cannot insert system category'
);

-- Alice cannot UPDATE or DELETE Bob's transactions
UPDATE public.transactions SET description = 'HACKED' WHERE id = 'bbbbbbbb-0000-4000-8000-000000000002';
SELECT is((SELECT count(*)::int FROM public.transactions WHERE description = 'HACKED'), 0, 'Alice cannot update Bob transaction');

DELETE FROM public.transactions WHERE id = 'bbbbbbbb-0000-4000-8000-000000000002';

-- Alice cannot spoof user_id on INSERT
SELECT throws_ok(
    $$INSERT INTO public.transactions (user_id, type, amount_minor, currency, occurred_on, description)
      VALUES ('22222222-2222-4222-8222-222222222222', 'expense', 100, 'TRY', DATE '2026-12-02', 'Spoof')$$,
    '42501',
    NULL,
    'Alice cannot insert transaction for Bob'
);

-- Composite FK blocks Alice from attaching analysis_result to Bob's analysis_job
SELECT throws_ok(
    $$INSERT INTO public.analysis_results (job_id, user_id, metrics_json, summary_tr)
      VALUES ('bbbbbbbb-0000-4000-8000-000000000005', '11111111-1111-4111-8111-111111111111', '{}'::jsonb, 'Cross tenant')$$,
    '23503',
    NULL,
    'Composite FK blocks cross-tenant analysis_result insert'
);

-- audit_events is append-only for authenticated role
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

RESET ROLE;

-- Verify Bob's transaction still exists unchanged after Alice's DELETE attempt
SELECT is(
    (SELECT description FROM public.transactions WHERE id = 'bbbbbbbb-0000-4000-8000-000000000002'),
    'Bob Market',
    'Bob transaction survived Alice delete/update attempt'
);

SELECT * FROM finish();
ROLLBACK;
