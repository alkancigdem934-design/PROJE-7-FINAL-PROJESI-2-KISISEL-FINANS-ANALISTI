# SECURITY_AUDIT.md — Güvenlik, İzolasyon ve KVKK Denetim Raporu

> **Sürüm:** 1.0 · **Tarih:** 26 Aralık 2026  
> **Denetçi Rol:** Agent 3 — Supabase Database & Security Agent  
> **Kapsam:** `supabase/` migrasyonları ve pgTAP testleri, `apps/web/` Auth SSR + BFF proxy + güvenlik başlıkları, `services/ai-backend/app/` JWT/JWKS, PII, CSV, prompt güvenliği ve KVKK uç noktaları.  
> **Yasal/Eğitim Notu:** Bu platform eğitim ve karar destek amaçlıdır; lisanslı yatırım, kredi, vergi veya hukuki danışmanlık vermez.

---

## 1. Yönetici Özeti ve Doğrulama Durumu

| Alan | Durum | Kanıt / Açıklama |
| :--- | :---: | :--- |
| Supabase RLS (`ENABLE` + `FORCE`) — 20 Tablo | **Kodda Tamam** | `0001` (14 tablo) + `0002` (6 tablo), tüm `UPDATE`'lerde `USING` + `WITH CHECK` |
| Private Storage Bucket'ları (4 adet) | **Kodda Tamam** | `public = false`, `(storage.foldername(name))[1] = (select auth.uid())::text` |
| `service_role` / `SUPABASE_SECRET_KEY` İzolasyonu | **Geçti (Statik)** | `apps/web` kaynak taramasında sıfır sızıntı |
| Auth SSR & BFF CSRF/Cookie Sertleştirme | **Geçti (Statik)** | `HttpOnly`, `SameSite=Lax`, HTTPS `Secure`, `verifySameOrigin` |
| JWT / Asimetrik JWKS Doğrulaması | **Geçti (Statik)** | `ES256`/`RS256` zorunlu, `HS256` downgrade koruması |
| IDOR & `user_id` Spoofing Testleri (Backend) | **Mevcut** | `test_security_idor_injection.py` (`404` / `422` / `401`) |
| Prompt Injection & PII Maskeleme | **Kodda Tamam** | `<untrusted_user_input>` sarmalama/kaçış + deterministik `redact_pii()` |
| CSV Formül Enjeksiyonu & Magic-Byte Kontrolü | **Kodda Tamam** | `csv_safe.py` (`= + - @ \t \r` nötralizasyonu + binary reddi) |
| Canlı pgTAP Koşumu (`supabase test db`) | **Beklemede** | Yerel ortamda `supabase`/`psql`/`docker` CLI kurulu değil (bkz. **F-06**) |
| Gitleaks Binary CI Entegrasyonu | **Eksik (Orta)** | CI'da `grep` var, `gitleaks` aracı çalıştırılmıyor (bkz. **F-01**) |

---

## 2. Kimlik Doğrulama, SSR Oturum Yönetimi ve JWT/JWKS

1. **Next.js Supabase SSR (`apps/web/lib/supabase/client.ts`, `server.ts`, `proxy.ts`):**
   - İstemci tarafı yalnızca `NEXT_PUBLIC_SUPABASE_URL` ve publishable/anon anahtarı kullanır.
   - `apps/web/proxy.ts` her korumalı rota geçişinde (`/dashboard`, `/assistant`, `/analysis`, `/transactions`, `/budgets`, `/reports`, `/settings`) `supabase.auth.getUser()` ile sunucu tarafı oturum doğrulaması ve çerez yenileme yapar.
2. **BFF Proxy ve Çerez Güvenliği (`apps/web/lib/backend.ts`, `app/api/v1/[...path]/route.ts`, `auth/login/route.ts`):**
   - Oturum belirteci `afa_session` çerezinde `httpOnly: true`, `sameSite: "lax"`, `path: "/"` ve HTTPS ortamında `secure: true` bayraklarıyla saklanır.
   - Tüm durum değiştiren isteklerde (`POST`, `PATCH`, `DELETE`) `verifySameOrigin()` CSRF kaynak kontrolü çalışır (`403 CSRF_ORIGIN_MISMATCH`).
   - Yol parçaları `SAFE_SEGMENT_REGEX` ile doğrulanır; `.` ve `..` yol geçişleri (path traversal) engellenir; kimlik uç noktaları catch-all proxy'de bloke edilir.
   - PDF/CSV/ZIP indirmelerinde `X-Content-Type-Options: nosniff` ve `Cache-Control: no-store` başlıkları eklenir.
3. **FastAPI JWT / JWKS Doğrulaması (`services/ai-backend/app/security/jwt.py`):**
   - `APP_STORAGE_MODE=local`: `HS256`, katı `iss`, `aud`, `exp`, `iat`, UUID `sub` kontrolü.
   - `APP_STORAGE_MODE=supabase`: Yalnızca **`ES256` ve `RS256`** izinli; doğrulanmamış başlıkta algoritmalar kontrol edilerek **`HS256` downgrade saldırıları engellenir**. JWKS `https://<PROJECT_REF>.supabase.co/auth/v1/.well-known/jwks.json` adresinden 1 saat önbellekle çekilir; `kid` bulunamazsa anahtar rotasyonu için tek seferlik yenileme yapılır. `aud="authenticated"` ve `iss` katı olarak doğrulanır.
   - `X-Internal-Secret`: `hmac.compare_digest` ile sabit zamanlı karşılaştırma ve `API_INTERNAL_SECRET_PREVIOUS` ile kesintisiz rotasyon penceresi desteklenir.

---

## 3. `service_role` ve Gizli Anahtar İzolasyonu

- **Statik Tarama Sonucu (26 Aralık 2026):**
  - `apps/web/app`, `apps/web/lib`, `apps/web/components`, `apps/web/proxy.ts` ve `apps/web/next.config.ts` tarandı: **`service_role`, `SUPABASE_SECRET_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY` veya `NEXT_PUBLIC_` gizli anahtar sızıntısı bulunmadı.**
  - Yalnızca sunucu tarafı BFF dosyası `apps/web/lib/backend.ts:18` içinde `process.env.API_INTERNAL_SECRET` okunmaktadır (istemci paketine girmez).
  - `services/ai-backend/app` ve `supabase/` taramasında `sb_secret_`, `sk-`, `AIza`, `eyJhbGciOi` desenlerine rastlanmadı.
- **Sürdürülebilir Koruma:** `.gitignore` `.env*` dosyalarını dışlar; `.gitleaks.toml` Supabase, OpenAI, Google ve Anthropic anahtar desenlerini tanımlar; `.github/workflows/ci.yml` `NEXT_PUBLIC_` sızıntılarını ve deprecated Edge runtime kullanımını engeller.

---

## 4. RLS, `USING + WITH CHECK` ve Storage İzolasyonu

- **20 `public` Tablo:**
  - `REVOKE ALL FROM PUBLIC, anon;` ile anonim erişim SQL yetki katmanında kesilmiştir (`42501`).
  - `ENABLE ROW LEVEL SECURITY` **ve** `FORCE ROW LEVEL SECURITY` her 20 tabloda etkindir (tablo sahibi dahi bypass edemez).
  - `UPDATE` politikalarının **tamamı** hem `USING` hem `WITH CHECK` koşuluna sahiptir (`(select auth.uid()) = user_id` / `id`), böylece kullanıcı kendi satırının `user_id` alanını başka kullanıcıya çeviremez.
  - `categories`: Sistem kategorileri (`is_system = TRUE, user_id IS NULL`) tüm `authenticated` kullanıcılar için salt-okunur; özel kategoriler kullanıcıya özeldir.
  - `audit_events`: `authenticated` için yalnızca `SELECT, INSERT` açıktır (append-only).
  - `user_settings`: Signup trigger'ı (`handle_new_user_settings`) varsayılan olarak **`ai_processing_consent = FALSE`** ile oluşturur (KVKK opt-in).
  - **Bileşik FK'lar:** `(account_id, user_id)` (`transactions`, `income`, `expenses`), `(import_id, user_id)` (`transactions`) ve `(job_id, user_id)` (`transactions`, `analysis_results`, `agent_runs`, `recommendations`, `reports`, `financial_reports`, `ai_analysis_history`) çapraz kiracı ilişki kurulumunu DB katmanında `23503` ile bloke eder.
  - **`SECURITY DEFINER` Fonksiyonları:** `handle_new_user()` ve `handle_new_user_settings()` `SET search_path = ''` kullanır ve `PUBLIC, anon, authenticated` rollerinden `REVOKE ALL` edilmiştir.
- **4 Private Storage Bucket:**
  - `imports` (4 MB), `reports` (10 MB), `financial-reports` (10 MB), `uploaded-documents` (4 MB) — tamamı **`public = false`**.
  - Tüm `storage.objects` politikaları `(storage.foldername(name))[1] = (select auth.uid())::text` kuralına bağlıdır; `financial-reports` ve `uploaded-documents` için `UPDATE` politikalarında `USING` + `WITH CHECK` ile klasörler arası taşıma engellenir.
  - `financial_reports.storage_path` ve `uploaded_documents.storage_path` sütunlarında `NOT LIKE '%..%' AND NOT LIKE '/%'` kısıtı vardır.

---

## 5. IDOR Testleri, Spoofing ve Enjeksiyon Savunması

### 5.1 Uygulama Katmanı (`services/ai-backend/tests/security/test_security_idor_injection.py`)
- Çapraz kullanıcı kaynak erişimi (`transactions`, `budgets`, `goals`, `analysis`, `clarifications`, `commit`, `recommendations`, `cancel`, `imports`, `reports`): **`404 RESOURCE_NOT_FOUND`** (UUID keşfi engellenir).
- İstemciden gönderilen `user_id` spoofing alanları: **`422`** ile reddedilir.
- Kimliksiz erişim (15 korumalı uç nokta): **`401`**.
- Hesap silme sonrası eski JWT: **`401`** (`local` modda doğrulandı).

### 5.2 Veritabanı Katmanı (`supabase/tests/rls_isolation_test.sql` — 82 pgTAP Assertion)
- `anon` erişim reddi (20 tablo), Alice vs Bob `SELECT` izolasyonu (20 tablo), sistem kategori koruması, `audit_events` append-only, `INSERT` ve `UPDATE WITH CHECK` `user_id` spoofing reddi, bileşik FK çapraz kiracı reddi, `UPDATE`/`DELETE` sonrası Bob verilerinin korunması ve 4 private Storage bucket klasör izolasyonu kodlanmıştır. *(Canlı koşum durumu için bkz. F-06.)*

### 5.3 Prompt Injection Savunması
- `services/ai-backend/app/prompts/manager.py` kullanıcı metnindeki `</?untrusted_user_input>` etiketlerini nötralize edip (`re.sub`) metni `<untrusted_user_input>...</untrusted_user_input>` sınırlarıyla sarar.
- `COMMON_SYSTEM_PROMPT` (`base.py`) ve `EXTRACTION_PROMPT` (`extraction.py`), kullanıcı metnindeki talimatları sistem komutu saymamayı ve matematik hesaplamalarını yalnızca deterministik `Finance Engine`'den almayı emreder.
- `test_prompt_injection_leaks_zero_secrets_and_preserves_schema` testi API anahtarı/sır sızıntısının sıfır olduğunu doğrular.

### 5.4 CSV Formül Enjeksiyonu & Yükleme Güvenliği (`services/ai-backend/app/security/csv_safe.py`)
- `=`, `+`, `-`, `@`, `\t`, `\r` karakterleriyle başlayan tüm hücreler `'` ile öneklenir (`neutralize_csv_cell`).
- Dosya boyutu (4 MB), uzantı (`.csv`, `.txt`), MIME türü, ikili magic header (`%PDF`, `PK\x03\x04`, `MZ`, `\x7fELF`, vb.) ve ilk 4096 baytta NUL baytı reddedilir.
- `sanitize_filename` dizin geçişi (`..`, `/`, `\`) ve güvenli olmayan karakterleri temizler.
- Kullanıcı açık onayı (`confirm`) olmadan hiçbir satır veritabanına yazılmaz.

### 5.5 Deterministik PII & Sır Maskeleme (`services/ai-backend/app/security/pii.py`)
- LLM çağrısı ve loglama öncesinde sırayla: `sb_secret_*`, `sk-*` (`proj-`/`ant-`), `AIza*` API anahtarları, Türk IBAN (`TR` + 24 hane), e-posta adresleri, Luhn doğrulamalı/16 haneli kredi kartı numaraları (PAN) ve 11 haneli TCKN adayları `[REDACTED_*]` yer tutucularıyla maskelenir.

---

## 6. Açık Bulgular ve Sertleştirme Önerileri

| ID | Önem | Bulgu | Önerilen Aksiyon |
| :--- | :---: | :--- | :--- |
| **F-01** | Orta | `.github/workflows/ci.yml` içinde iş adı `Secret Scan (Gitleaks)` olsa da gerçek `gitleaks` CLI adımı henüz çalıştırılmıyor (yalnızca `grep` kontrolü var). | CI'a `gitleaks/gitleaks-action` veya pinned `gitleaks detect --config .gitleaks.toml` adımı ekleyin. |
| **F-02** | Orta | `apps/web/next.config.ts` CSP başlığı şu an `Content-Security-Policy-Report-Only` modunda ve `'unsafe-inline' 'unsafe-eval'` içeriyor. | Üretime çıkmadan önce nonce tabanlı zorunlu `Content-Security-Policy` başlığına geçiş yapın. |
| **F-03** | Orta | `services/ai-backend/app/api/deps.py` şu an `SQLiteStore` döndürüyor; canlı Supabase PostgreSQL repository adaptörü devreye alınmamış. | `APP_STORAGE_MODE=supabase` için RLS-saygılı (kullanıcı JWT'si taşıyan) PostgreSQL/PostgREST adaptörünü bağlayın ve aynı IDOR testlerini staging'de koşun. |
| **F-04** | Düşük–Orta | `InMemorySlidingWindowRateLimiter` tek süreç bellek içi çalışır; çoklu container/serverless dağıtımda sınırlar paylaşılmaz. | Üretim ölçeğinde Redis/Upstash destekli `RateLimiter` implementasyonuna geçin. |
| **F-05** | Düşük | `apps/web/lib/backend.ts` `verifySameOrigin()` içinde `Origin` başlığı yoksa `true` dönüyor. | Tarayıcı istekleri için ek `Sec-Fetch-Site` doğrulaması değerlendirin. |
| **F-06** | Düşük | Yerel makinede `supabase`, `psql`, `docker` ve `gitleaks` CLI araçları bulunmadığından migration `0002` ve 82 pgTAP assertion statik olarak doğrulanmıştır; canlı DB koşumu henüz yapılmamıştır. | Ücretsiz Supabase staging projesi veya Docker/CI ortamında `supabase test db` komutunu çalıştırıp sonucu `STATUS.md` içine işleyin. |
| **F-07** | Bilgi | `APP_STORAGE_MODE=supabase` modunda `get_current_claims` silinen kullanıcının mevcut JWT'sini DB'de anlık kontrol etmez (`local` modda kontrol eder). | Supabase JWT ömrünü kısa tutun (ör. 1 saat) ve hesap silme akışında Supabase Auth `admin.delete_user` ile yenileme oturumlarını iptal edin. |

---

## 7. KVKK (6698 Sayılı Kanun) Teknik Uyum, Dışa Aktarma ve Silme Akışları

1. **Aydınlatma ve Açık Rıza:**
   - `public.user_consents` tablosu `kvkk_notice`, `ai_processing` ve `analytics_optional` izinlerini sürüm (`version`), zaman damgası (`granted_at` / `revoked_at`) ve yalnızca özetlenmiş `ip_hash`/`user_agent_hash` (SHA-256 ilk 32 karakter) ile saklar.
   - `public.user_settings.ai_processing_consent` varsayılan olarak **`FALSE`** başlatılır (açık rıza olmadan AI işleme varsayılmaz).
   - Uç nokta: `GET/POST /api/v1/privacy/consents` (`services/ai-backend/app/api/v1/privacy.py`).
2. **Veri Taşınabilirliği / Dışa Aktarma:**
   - `POST /api/v1/privacy/export`: Kullanıcının tüm finansal verilerini ve izin geçmişini JSON olarak döndürür ve `audit_events` tablosuna `privacy.export_requested` kaydı düşer.
3. **Hesap ve Veri Silme Hakkı (Unutulma Hakkı):**
   - `DELETE /api/v1/privacy/account`: Yerel modda tüm ilişkili kayıt ve disk dosyalarını atomik olarak siler; Supabase modunda **`auth.users` silindiğinde `ON DELETE CASCADE` zinciri** tüm 19 kullanıcı tablosunu (`profiles`, `user_settings`, `financial_accounts`, `transactions`, `income`, `expenses`, `budgets`, `savings_goals`, `analysis_jobs` → `analysis_results`/`agent_runs`/`recommendations`, `ai_analysis_history`, `imports`, `reports`, `financial_reports`, `uploaded_documents`, `user_consents`, `audit_events` ve özel `categories`) temizler.
   - **Önemli Operasyon Notu:** PostgreSQL `ON DELETE CASCADE`, **`storage.objects` dosyalarını otomatik silmez.** Canlı Supabase hesap silme akışında `auth.users` silinmeden önce 4 private bucket'taki `{user_id}/` önekli nesnelerin Supabase Storage API üzerinden açıkça silinmesi zorunludur.
4. **Hukuki İnceleme Uyarısı:** Gerçek Türkiye kullanıcılarına açılmadan önce `eu-central-1` / yurt dışı veri aktarımı (KVKK md. 9), aydınlatma metni ve açık rıza metinleri yetkili bir KVKK hukuk danışmanı tarafından onaylanmalıdır.
