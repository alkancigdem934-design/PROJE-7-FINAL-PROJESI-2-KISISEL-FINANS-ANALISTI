# SUPABASE_SETUP.md — Supabase Ücretsiz Katman Kurulum Rehberi

> **Sürüm:** 1.0 · **Tarih:** 26 Aralık 2026  
> **Hedef Ortam:** Supabase Free Tier (PostgreSQL 15+, Bölge: `eu-central-1` / Frankfurt)  
> **Güvenlik Uyarısı:** Bu dokümanda **hiçbir gerçek API anahtarı, JWT veya `service_role` / `SUPABASE_SECRET_KEY` değeri yer almaz.** Gerçek değerleri yalnızca yerel `.env.local` dosyasına veya Vercel/Backend ortam değişkenleri paneline girin; Git'e ASLA işlemeyin.

---

## 1. Ücretsiz Supabase Projesi Oluşturma (`eu-central-1`)

1. [supabase.com/dashboard](https://supabase.com/dashboard) adresine gidin ve ücretsiz hesapla oturum açın.
2. **New project** seçeneğine tıklayın:
   - **Organization:** Kişisel/proje organizasyonunuzu seçin.
   - **Name:** `ai-finance-agent-dev` (veya ortam adını yansıtan bir isim; üretim verisi kullanmayın).
   - **Database Password:** En az 24 karakterli, rastgele oluşturulmuş güçlü bir parola belirleyin ve güvenli bir parola yöneticisinde saklayın.
   - **Region:** **`eu-central-1` (Frankfurt, Almanya)** — Türkiye'ye düşük gecikme ve AB veri koruma ekosistemi (GDPR/KVKK hazırlığı) için önerilen bölgedir.
   - **Pricing Plan:** **Free** ($0/ay).
3. Proje oluşturma tamamlandığında (~1–2 dakika) **Settings → API Keys** ve **Settings → Data API** bölümlerini doğrulayın.
4. **Data API (PostgREST) Şema Kısıtı:**
   - **Settings → Data API → Exposed schemas** listesinde yalnızca **`public`** (ve gerekiyorsa `graphql_public`) yer almalıdır.
   - **`langgraph`** şeması LangGraph checkpointer için ayrılmıştır ve **ASLA** `Exposed schemas` listesine eklenmemelidir (`20261226000001_initial_schema.sql` bu şemadan `PUBLIC, anon, authenticated` yetkilerini kaldırır).

---

## 2. Veritabanı Migrasyonları ve Seed Verisini Çalıştırma

Uygulama toplam **20 kullanıcı/sistem tablosunu** (`0001`: 14 çekirdek tablo, `0002`: 6 entegrasyon tablosu) ve **4 private Storage bucket'ını** içerir. Migrasyonlar sıralı ve `0002` idempotent olacak şekilde tasarlanmıştır.

> **Önemli:** Mevcut/canlı bir veritabanını izinsiz sıfırlamayın (`db reset` yalnızca yerel geliştirme içindir).

### Seçenek A — Supabase CLI (Önerilen)

1. Proje kök dizininde Supabase CLI ile giriş yapın ve uzak projeye bağlanın:
   ```powershell
   supabase login
   supabase link --project-ref <PROJECT_REF>
   ```
2. Migrasyonları sıralı olarak uygulayın:
   - `supabase/migrations/20261226000001_initial_schema.sql`
   - `supabase/migrations/20261226000002_integration_tables_and_storage.sql`
   ```powershell
   supabase db push
   ```
3. 15 standart Türkçe sistem kategorisini (`public.categories`) eklemek için `seed.sql` dosyasını çalıştırın (idempotenttir, tekrar çalıştırmak güvenlidir):
   ```powershell
   psql "$env:SUPABASE_DB_URL" -f supabase/seed.sql
   ```

### Seçenek B — Supabase Dashboard SQL Editor

1. Dashboard sol menüden **SQL Editor → New query** açın.
2. Sırayla aşağıdaki dosyaların tam içeriğini yapıştırıp **Run** ile çalıştırın:
   1. `supabase/migrations/20261226000001_initial_schema.sql`
   2. `supabase/migrations/20261226000002_integration_tables_and_storage.sql`
   3. `supabase/seed.sql`
3. Doğrulama sorgusu (20 `public` tablo + 15 sistem kategorisi + 4 private bucket beklenir):
   ```sql
   SELECT count(*) AS public_table_count
   FROM information_schema.tables
   WHERE table_schema = 'public' AND table_type = 'BASE TABLE';

   SELECT count(*) AS system_category_count
   FROM public.categories
   WHERE is_system = TRUE AND user_id IS NULL;

   SELECT id, public, file_size_limit, allowed_mime_types
   FROM storage.buckets
   WHERE id IN ('imports', 'reports', 'financial-reports', 'uploaded-documents')
   ORDER BY id;
   ```
4. Tüm `public` tablolarda **hem `RLS Enabled` hem `RLS Forced`** durumunun açık olduğunu doğrulayın:
   ```sql
   SELECT relname AS table_name,
          relrowsecurity AS rls_enabled,
          relforcerowsecurity AS rls_forced
   FROM pg_class c
   JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname = 'public' AND c.relkind = 'r'
   ORDER BY relname;
   ```
   Beklenen sonuç: **20 satırın tamamında `rls_enabled = true` ve `rls_forced = true`.**

---

## 3. Supabase Auth ve Yönlendirme (Redirect) URL Ayarları

1. **Authentication → Sign In / Providers → Email** bölümünde:
   - **Enable Email provider:** Açık.
   - **Confirm email:** Üretim/canlı ortamda **Açık** bırakın (yalnızca izole test/dev ortamında gerekirse kapatın).
   - **Minimum password length:** En az `8` (önerilen: `12`).
2. **Authentication → URL Configuration** bölümünde:
   - **Site URL:** `https://<YOUR_VERCEL_DOMAIN>` (yerelde sadece dev yapıyorsanız `http://localhost:3000`).
   - **Redirect URLs** listesine aşağıdakileri ekleyin:
     - `http://localhost:3000/**`
     - `http://127.0.0.1:3000/**`
     - `https://<YOUR_VERCEL_DOMAIN>/**`
     - `https://<YOUR_VERCEL_PROJECT>-*-<YOUR_TEAM>.vercel.app/**` (Vercel Preview dağıtımları için; genel `https://*.vercel.app/**` yerine proje/takım desenini tercih edin)
3. **Asimetrik JWT İmzalama ve JWKS Doğrulaması:**
   - Backend (`services/ai-backend/app/security/jwt.py`), `APP_STORAGE_MODE=supabase` modunda **yalnızca `ES256` ve `RS256`** algoritmalarını kabul eder ve `HS256` düşürme (downgrade) saldırılarını engeller.
   - Doğrulama uç noktası: `https://<PROJECT_REF>.supabase.co/auth/v1/.well-known/jwks.json`
   - **Authentication → JWT Keys** (veya Settings → JWT Keys) altında projenin asimetrik imzalama anahtarının (ES256/RS256) aktif olduğunu ve `iss` değerinin `https://<PROJECT_REF>.supabase.co/auth/v1`, `aud` değerinin `authenticated` olduğunu doğrulayın.
4. **Otomatik Kullanıcı Kayıt Trigger'ları:**
   - Yeni kullanıcı `auth.users` tablosuna eklendiğinde:
     - `on_auth_user_created` (`public.handle_new_user()`) → `public.profiles` satırını oluşturur.
     - `on_auth_user_created_settings` (`public.handle_new_user_settings()`) → `public.user_settings` satırını `ai_processing_consent = FALSE` (KVKK opt-in) ve `preferred_llm_provider = 'local_free'` ile oluşturur.
   - Her iki fonksiyon da `SECURITY DEFINER SET search_path = ''` ile sertleştirilmiştir ve `PUBLIC, anon, authenticated` rollerinden `REVOKE ALL` edilmiştir.

---

## 4. Private Storage Bucket Yapılandırması

Migrasyon `0001` ve `0002` toplam **4 adet kesinlikle private (`public = false`)** bucket oluşturur:

| Bucket ID | Public | Boyut Limiti | İzin Verilen MIME Türleri | Migration | Yol Kuralı |
| :--- | :---: | :---: | :--- | :---: | :--- |
| `imports` | `false` | 4 MB (`4194304`) | `text/csv`, `text/plain`, `application/csv` | `0001` | `{auth.uid()}/{dosya}` |
| `reports` | `false` | 10 MB (`10485760`) | `application/pdf` | `0001` | `{auth.uid()}/{dosya}` |
| `financial-reports` | `false` | 10 MB (`10485760`) | `application/pdf` | `0002` | `{auth.uid()}/{dosya}` |
| `uploaded-documents` | `false` | 4 MB (`4194304`) | `text/csv`, `text/plain`, `application/csv`, `application/pdf` | `0002` | `{auth.uid()}/{dosya}` |

- Dashboard → **Storage** altında 4 bucket'ın yanında **Private** rozeti göründüğünü doğrulayın.
- `storage.objects` RLS politikaları `(storage.foldername(name))[1] = (select auth.uid())::text` şartını zorlar.
- `financial-reports` ve `uploaded-documents` bucket'larında `UPDATE` politikaları hem `USING` hem `WITH CHECK` içerdiğinden bir kullanıcı kendi dosyasını başka bir kullanıcının klasörüne taşıyamaz.
- İstemciler hiçbir zaman kalıcı public URL almaz; indirmeler sahiplik kontrolü sonrası kısa ömürlü imzalı URL (signed URL) veya yetkili backend akışıyla sunulur.

---

## 5. pgTAP RLS & Çapraz Kullanıcı İzolasyon Testleri

Test dosyası: `supabase/tests/rls_isolation_test.sql` (**82 assertion**, tüm 20 tablo + 4 private Storage bucket + signup trigger'ları).

### Yerel Docker + Supabase CLI ile Çalıştırma

> **Not:** Bu ortamda `supabase`, `psql` ve `docker` CLI kurulu değilse testleri Docker kurulu bir geliştirici makinesinde veya GitHub Actions runner üzerinde çalıştırın. Testleri **ASLA** üretim kullanıcı verisi bulunan bir veritabanında çalıştırmayın.

```powershell
supabase start
supabase db reset       # Yalnızca yerel ephemeral geliştirme konteyneri!
supabase test db
```

Beklenen çıktı:
- `supabase/tests/rls_isolation_test.sql .. ok`
- `All tests successful.` (`82/82` assertion `ROLLBACK;` içinde çalışır, kalıcı veri bırakmaz.)

Testlerin doğruladığı başlıklar:
1. Signup trigger'larının `profiles` ve `user_settings` (`ai_processing_consent = FALSE`) satırlarını oluşturması.
2. `anon` rolünün **20 tablonun tamamında** `42501` (yetkisiz erişim) alması.
3. Alice'in Bob'a ait kayıtları **20 tablonun tamamında** `SELECT` edememesi (`0` satır).
4. 15 sistem kategorisinin okunabilir ancak değiştirilemez olması; `audit_events` tablosunun append-only kalması.
5. `user_id` sahteciliğiyle `INSERT` girişimlerinin `42501` ile reddedilmesi.
6. Kendi kaydında `user_id` alanını Bob'a çevirmeye çalışan `UPDATE` girişimlerinin **`WITH CHECK`** ile `42501` dönmesi.
7. Bileşik FK `(job_id, user_id)` sayesinde çapraz kiracı `analysis_results`, `financial_reports`, `ai_analysis_history` eklemelerinin `23503` ile engellenmesi.
8. Alice'in `UPDATE` / `DELETE` girişimlerinden sonra Bob'un kayıtlarının ve Storage nesnelerinin bozulmadan kalması.
9. 4 private Storage bucket'ında klasör izolasyonu ve dosya taşıma (`UPDATE` `WITH CHECK`) engeli.

---

## 6. Ortam Değişkenleri (`.env.local` / Vercel / Backend)

Aşağıdaki değerler **yalnızca yer tutucudur (placeholder)**; gerçek anahtarları koda veya dokümanlara yazmayın.

| Değişken | Konum | Açıklama / Örnek Yer Tutucu | Tarayıcıya Açık mı? |
| :--- | :--- | :--- | :---: |
| `APP_STORAGE_MODE` | Web + Backend | `"supabase"` (bulut) veya `"local"` (sıfır kurulum SQLite) | Hayır |
| `NEXT_PUBLIC_APP_URL` | Web + Backend | `https://<YOUR_VERCEL_DOMAIN>` veya `http://localhost:3000` | Evet |
| `NEXT_PUBLIC_SUPABASE_URL` | Web + Backend | `https://<PROJECT_REF>.supabase.co` | Evet |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Web + Backend | `<SUPABASE_PUBLISHABLE_OR_ANON_KEY>` | Evet (sadece RLS-kısıtlı anon/publishable) |
| `SUPABASE_SECRET_KEY` | **Yalnızca Backend** | `<SUPABASE_SECRET_KEY>` (`service_role` yetkili — **NEXT_PUBLIC_ ASLA!**) | **HAYIR** |
| `SUPABASE_DB_URL` | **Yalnızca Backend / CLI** | `postgresql://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-eu-central-1.pooler.supabase.com:6543/postgres?sslmode=require` | **HAYIR** |
| `BACKEND_BASE_URL` | Web BFF (Server) | `https://<YOUR_BACKEND_DOMAIN>` veya `http://127.0.0.1:8000` | Hayır |
| `API_INTERNAL_SECRET` | Web BFF + Backend | `<RANDOM_32+_BYTE_SECRET>` (`X-Internal-Secret` başlığı) | **HAYIR** |
| `API_INTERNAL_SECRET_PREVIOUS` | Backend (Opsiyonel) | Rotasyon sırasında önceki gizli anahtar | **HAYIR** |
| `LOCAL_JWT_SECRET` | Yalnızca `local` mod | `<RANDOM_32+_BYTE_SECRET>` (Supabase modunda kullanılmaz) | **HAYIR** |

> **Önemli Not:** Supabase Free Tier projelerinde uzun süre (7 gün) trafik yoksa proje otomatik olarak duraklatılabilir (paused). Demo/sunum öncesi Dashboard üzerinden projenin `Active` durumda olduğunu kontrol edin.

---

## 7. Hızlı Sorun Giderme

- **`42501 permission denied for table ...`**: `anon` anahtarıyla oturumsuz istek atılmıştır. Supabase Auth oturumu açın ve `Authorization: Bearer <access_token>` gönderin.
- **`42501 new row violates row-level security policy`**: `user_id` (veya `profiles.id` / `user_settings.user_id`) JWT `sub` değeriyle eşleşmiyor ya da Storage dosya yolu `{auth.uid()}/...` önekiyle başlamıyor.
- **`Desteklenmeyen JWT imzalama algoritması (yalnızca ES256/RS256)`**: Supabase projenizde hâlâ legacy HS256 JWT aktifse asimetrik JWT Signing Keys (ES256/RS256) yapılandırın.
- **`23503 foreign key violation` (`analysis_results` / `financial_reports` / `ai_analysis_history`)**: `job_id` başka bir kullanıcıya aittir veya mevcut değildir; bileşik FK `(job_id, user_id)` çapraz kiracı bağı engellemiştir.
- **Bağlantı havuzu (Pooler)**: Serverless ortamlardan (Vercel vb.) doğrudan `5432` yerine Supabase **Transaction Pooler (`6543`)** URL'sini `?sslmode=require` ile kullanın.


---

## Canlı Supabase Proje Bilgisi (Bağlandı & Doğrulandı — 27 Aralık 2026)

- **Proje Adı:** `ai-finance-agent`
- **Project Ref:** `xdadeshxyeqkjjbpgapn`
- **Plan:** Free Tier (`tier_free` — 0 USD)
- **Bölge:** `eu-central-1` (Frankfurt — Vercel `fra1` ile aynı metro)
- **API URL:** `https://xdadeshxyeqkjjbpgapn.supabase.co`
- **Uygulanan Migration'lar:** `initial_schema` (14 tablo + `FORCE RLS` + 2 bucket) ve `integration_tables_and_storage` (6 ek tablo + `FORCE RLS` + 2 bucket) + 15 sistem Türkçe kategorisi seed edildi.
- **Canlı RLS & Güvenlik Denetimi:** 20/20 tabloda `ENABLE + FORCE RLS`, 4/4 private Storage bucket, Alice/Bob çapraz erişim reddi, `anon` erişim reddi ve Supabase Security Advisor **0 uyarı (`lints: []`)** ile doğrulandı.
- **Not (Auth Redirect URL):** Supabase Dashboard → Authentication → URL Configuration ekranında **Site URL** = `https://ai-finance-agent-web-eight.vercel.app`, **Redirect URLs** = `https://ai-finance-agent-web-eight.vercel.app/auth/callback` değerlerini tanımlı tutun.
