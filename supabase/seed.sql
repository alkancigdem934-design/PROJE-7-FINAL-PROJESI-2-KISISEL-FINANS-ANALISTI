-- ============================================================================
-- AI Finance Agent — Seed Data (15 Standard Turkish Categories)
-- Zero real PII. Safe and idempotent across repeated runs.
-- ============================================================================

INSERT INTO public.categories (
    id, user_id, slug, name_tr, kind, is_essential, is_system, icon, color_token, sort_order
)
VALUES
    ('00000000-0000-4000-8000-000000000001', NULL, 'konut_kira',     'Konut & Kira',             'expense',      TRUE,  TRUE, 'home',          'navy',    10),
    ('00000000-0000-4000-8000-000000000002', NULL, 'faturalar',      'Faturalar',                'expense',      TRUE,  TRUE, 'zap',           'amber',   20),
    ('00000000-0000-4000-8000-000000000003', NULL, 'market_gida',    'Market & Gıda',            'expense',      TRUE,  TRUE, 'shopping-cart', 'emerald', 30),
    ('00000000-0000-4000-8000-000000000004', NULL, 'restoran_yemek', 'Restoran & Yemek',         'expense',      FALSE, TRUE, 'utensils',      'orange',  40),
    ('00000000-0000-4000-8000-000000000005', NULL, 'ulasim',         'Ulaşım',                   'expense',      TRUE,  TRUE, 'car',           'sky',     50),
    ('00000000-0000-4000-8000-000000000006', NULL, 'saglik',         'Sağlık',                   'expense',      TRUE,  TRUE, 'heart-pulse',   'rose',    60),
    ('00000000-0000-4000-8000-000000000007', NULL, 'egitim',         'Eğitim',                   'expense',      TRUE,  TRUE, 'graduation-cap','indigo',  70),
    ('00000000-0000-4000-8000-000000000008', NULL, 'cocuk_aile',     'Çocuk & Aile',             'expense',      TRUE,  TRUE, 'users',         'teal',    80),
    ('00000000-0000-4000-8000-000000000009', NULL, 'giyim_bakim',    'Giyim & Kişisel Bakım',    'expense',      FALSE, TRUE, 'shirt',         'pink',    90),
    ('00000000-0000-4000-8000-000000000010', NULL, 'eglence',        'Eğlence & Hobi',           'expense',      FALSE, TRUE, 'music',         'violet',  100),
    ('00000000-0000-4000-8000-000000000011', NULL, 'abonelikler',    'Abonelikler',              'expense',      FALSE, TRUE, 'repeat',        'cyan',    110),
    ('00000000-0000-4000-8000-000000000012', NULL, 'borc_kredi',     'Borç & Kredi Ödemeleri',   'debt_payment', TRUE,  TRUE, 'credit-card',   'red',     120),
    ('00000000-0000-4000-8000-000000000013', NULL, 'tasarruf',       'Tasarruf & Birikim',       'saving',       FALSE, TRUE, 'piggy-bank',    'green',   130),
    ('00000000-0000-4000-8000-000000000014', NULL, 'vergi_resmi',    'Vergi & Resmi Ödemeler',   'expense',      TRUE,  TRUE, 'landmark',      'zinc',    140),
    ('00000000-0000-4000-8000-000000000015', NULL, 'diger',          'Diğer',                    'both',         FALSE, TRUE, 'tag',           'slate',   150)
ON CONFLICT (id) DO UPDATE SET
    slug = EXCLUDED.slug,
    name_tr = EXCLUDED.name_tr,
    kind = EXCLUDED.kind,
    is_essential = EXCLUDED.is_essential,
    is_system = TRUE,
    icon = EXCLUDED.icon,
    color_token = EXCLUDED.color_token,
    sort_order = EXCLUDED.sort_order;
