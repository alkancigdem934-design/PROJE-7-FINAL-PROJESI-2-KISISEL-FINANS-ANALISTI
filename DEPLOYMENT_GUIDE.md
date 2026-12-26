# AI Finance Agent — Bulut Dağıtım Rehberi (`DEPLOYMENT_GUIDE.md`)

> **Hedef Topoloji:** GitHub + Supabase Free Tier (`eu-central-1` / Frankfurt) + Vercel Hobby 2 Proje (`fra1` / Frankfurt)  
> **Maliyet:** %100 Ücretsiz Katman (Supabase Free + Vercel Hobby + `local_free` veya Google AI Studio Gemini Free Tier)  
> **Güvenlik Uyarısı:** Bu dokümanda hiçbir gerçek API anahtarı, şifre veya gizli token yer almaz. Tüm değerleri yalnızca Vercel Dashboard veya yerel `.env.local` üzerinden tanımlayın.

---

## 1. Ön Gereksinimler

1. GitHub deposu (`main` dalında güncel kod).
2. Ücretsiz **Supabase** hesabı ve yeni bir proje (önerilen bölge: **Frankfurt `eu-central-1`**).
3. Ücretsiz **Vercel Hobby** hesabı (GitHub entegrasyonu bağlı).
4. İsteğe bağlı ücretsiz LLM anahtarı (örn. Google AI Studio `GOOGLE_API_KEY`); girilmezse `DEFAULT_LLM_PROVIDER=local_free` ile %100 ücretsiz çalışır.

---

## 2. Adım 1 — Supabase Free Tier Kurulumu

1. Supabase Dashboard üzerinden **Frankfurt (`eu-central-1`)** bölgesinde yeni bir proje oluşturun.
2. **SQL Editor** ekranından sırasıyla aşağıdaki SQL dosyalarını çalıştırın:
   - `supabase/migrations/20261226000001_initial_schema.sql` (14 temel tablo, bileşik FK'lar, `ENABLE + FORCE RLS` politikaları ve `handle_new_user` profil tetikleyicisi).
   - `supabase/migrations/20261226000002_integration_tables_and_storage.sql` (6 entegrasyon tablosu: `income`, `expenses`, `financial_reports`, `ai_analysis_history`, `user_settings`, `uploaded_documents` + özel `financial-reports` & `uploaded-documents` Storage bucket ve RLS politikaları).
   - `supabase/seed.sql` (15 standart Türkçe finans kategorisi).
3. **Storage** bölümünde `financial-reports` adlı **özel (Private)** bir bucket oluşturun ve yalnızca `(storage.foldername(name))[1] = auth.uid()::text` koşulunu sağlayan `authenticated` SELECT/INSERT/DELETE politikalarını tanımlayın (bkz. `SUPABASE_SETUP.md`).
4. **Authentication → URL Configuration** bölümünü yapılandırın:
   - **Site URL:** `https://<FRONTEND_VERCEL_DOMAIN>`
   - **Redirect URLs:** `https://<FRONTEND_VERCEL_DOMAIN>/auth/callback`, `http://localhost:3000/auth/callback`
5. **Project Settings → API** bölümünden yalnızca şu iki değeri alın:
   - `Project URL` → `NEXT_PUBLIC_SUPABASE_URL` / `SUPABASE_URL`
   - `Publishable / anon key` → `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` / `SUPABASE_PUBLISHABLE_KEY`
   - *Not: `service_role` / `SUPABASE_SECRET_KEY` normal kullanıcı CRUD işlemleri için gerekli değildir ve istemciye asla eklenmez.*

---

## 3. Adım 2 — Vercel Proje 2: FastAPI AI Backend (`services/ai-backend`)

Önce backend projesini dağıtın ki üretim backend URL'sini frontend projesine bağlayabilesiniz.

1. Vercel Dashboard → **Add New… → Project** → GitHub deponuzu seçin.
2. **Proje Ayarları:**
   - **Project Name:** `ai-finance-backend` (örnek)
   - **Root Directory:** `services/ai-backend`
   - **Framework Preset:** `Other` (Vercel, `services/ai-backend/vercel.json`, `api/index.py` ve `requirements.txt` dosyalarını otomatik algılar)
   - **Region:** `fra1` (`vercel.json` ile sabitlenmiştir)
3. **Environment Variables (Production & Preview):**

| Değişken | Zorunlu? | Örnek / Açıklama |
| --- | --- | --- |
| `APP_ENV` | Evet | `production` |
| `APP_STORAGE_MODE` | Evet | `supabase` (veya tek başına demo için `local`) |
| `SUPABASE_URL` | Supabase modunda Evet | `https://<PROJECT_REF>.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | Supabase modunda Evet | `<SUPABASE_PUBLISHABLE_KEY>` |
| `NEXT_PUBLIC_APP_URL` | Evet | `https://<FRONTEND_VERCEL_DOMAIN>` |
| `CORS_ALLOWED_ORIGINS` | Evet | `https://<FRONTEND_VERCEL_DOMAIN>` |
| `API_INTERNAL_SECRET` | Önerilen (Üretimde Evet) | `<MIN_32_BYTE_RANDOM_SECRET>` |
| `DEFAULT_LLM_PROVIDER` | Evet | `local_free` (veya `gemini`) |
| `FALLBACK_LLM_PROVIDER` | Evet | `local_free` |
| `GOOGLE_API_KEY` | Opsiyonel | Yalnızca `DEFAULT_LLM_PROVIDER=gemini` ise |
| `LOG_LEVEL` | Opsiyonel | `INFO` |

4. **Deploy** butonuna tıklayın ve dağıtım tamamlandığında sağlık kontrolünü doğrulayın:
   ```powershell
   Invoke-RestMethod "https://<BACKEND_VERCEL_DOMAIN>/api/v1/health"
   ```
   Beklenen yanıt: `{"status": "ok", "storage_mode": "supabase", "database_ok": true, ...}`

---

## 4. Adım 3 — Vercel Proje 1: Next.js Web Frontend (`apps/web`)

1. Vercel Dashboard → **Add New… → Project** → Aynı GitHub deposunu tekrar seçin.
2. **Proje Ayarları:**
   - **Project Name:** `ai-finance-web` (örnek)
   - **Root Directory:** `apps/web`
   - **Framework Preset:** `Next.js` (`apps/web/vercel.json` ile `fra1` bölgesinde)
   - **Install Command:** Varsayılan (`pnpm install`)
   - **Build Command:** `pnpm run build`
3. **Environment Variables (Production & Preview):**

| Değişken | Zorunlu? | Örnek / Açıklama |
| --- | --- | --- |
| `NEXT_PUBLIC_APP_URL` | Evet | `https://<FRONTEND_VERCEL_DOMAIN>` |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase modunda Evet | `https://<PROJECT_REF>.supabase.co` |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Supabase modunda Evet | `<SUPABASE_PUBLISHABLE_KEY>` |
| `BACKEND_INTERNAL_URL` | Evet | `https://<BACKEND_VERCEL_DOMAIN>` |
| `API_INTERNAL_SECRET` | Backend ile aynı | `<MIN_32_BYTE_RANDOM_SECRET>` |

> **Önemli Güvenlik Kuralı:** `SUPABASE_SECRET_KEY`, `SUPABASE_DB_URL`, `GOOGLE_API_KEY`, `OPENAI_API_KEY` ve `ANTHROPIC_API_KEY` değişkenlerini **ASLA** `NEXT_PUBLIC_*` önekiyle veya frontend projesine eklemeyin.

4. **Deploy** butonuna tıklayın. Frontend domaini belli olduktan sonra:
   - Backend projesindeki `NEXT_PUBLIC_APP_URL` ve `CORS_ALLOWED_ORIGINS` değerlerini kesin frontend URL'si ile güncelleyip yeniden dağıtın.
   - Supabase **Authentication → URL Configuration** ayarındaki `Site URL` ve `Redirect URLs` alanlarını kesin frontend URL'si ile güncelleyin.

---

## 5. Dağıtım Sonrası Doğrulama Kontrol Listesi

- [ ] `GET https://<BACKEND_VERCEL_DOMAIN>/api/v1/health` → `200 OK` ve `database_ok: true`
- [ ] `GET https://<FRONTEND_VERCEL_DOMAIN>/` → Açılış sayfası `200 OK`, konsolda CORS veya CSP hatası yok
- [ ] `/register` üzerinden yeni kullanıcı kaydı → Supabase Auth kullanıcısı + `public.profiles` satırı otomatik oluşur
- [ ] `/login` → Oturum açılır, `/dashboard` yüklenir, yenilemede oturum korunur
- [ ] `/dashboard` → "Örnek Sentetik Veri Yükle" veya yeni işlem ekleme → Supabase `transactions` tablosuna user-JWT ile yazılır
- [ ] `/assistant` → Türkçe finansal metinle 8-ajanlı analiz çalışır, onaylanan işlemler kaydedilir
- [ ] `/reports` → PDF rapor oluşturulur, özel `financial-reports` bucket'ına yüklenir ve yetkili kullanıcı tarafından indirilir
- [ ] İkinci bir kullanıcı hesabı ile çapraz kaynak ID'sine erişim denemesi → `404 Not Found` (RLS + IDOR koruması doğrulanır)
- [ ] `/settings` → KVKK JSON veri dışa aktarma ve hesap silme uçtan uca çalışır

---

## 6. Sorun Giderme

| Belirti | Olası Neden | Çözüm |
| --- | --- | --- |
| Backend `500` veya `Read-only file system` | `VERCEL=1` dışında salt-okunur dizine yazma | `config.py` `VERCEL=1` ortamında otomatik `/tmp/ai-finance-data` kullanır; ayrıca `APP_STORAGE_MODE=supabase` olduğundan emin olun. |
| Frontend BFF `403 INVALID_INTERNAL_SECRET` | Frontend ve backend `API_INTERNAL_SECRET` uyumsuz | Her iki Vercel projesinde birebir aynı 32+ baytlık gizli değeri tanımlayıp redeploy edin. |
| Backend `401` (`Desteklenmeyen JWT algoritması`) | `APP_STORAGE_MODE=supabase` iken lokal HS256 token gönderilmesi | Frontend projesinde `NEXT_PUBLIC_SUPABASE_URL` ve `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` tanımlı olmalı; tarayıcı çerezlerini temizleyip Supabase ile giriş yapın. |
| PDF indirme `404` | `financial-reports` private bucket veya Storage RLS politikası eksik | Supabase Storage'da `financial-reports` bucket'ını ve kullanıcı klasör RLS politikalarını oluşturun. |


---

## Canlı Production Dağıtım Kaydı (Doğrulandı — 26 Aralık 2026)

| Bileşen | Vercel Projesi | Canlı Production URL | Bölge | Durum |
|---|---|---|---|---|
| **Web Frontend (Next.js 16.5.3)** | `ai-finance-agent-web` | https://ai-finance-agent-web-eight.vercel.app | `fra1` (Frankfurt) | **READY & Doğrulandı** |
| **Backend API (FastAPI Python 3.13)** | `ai-finance-agent-api` | https://ai-finance-agent-api-eta.vercel.app | `fra1` (Frankfurt) | **READY & Doğrulandı** |
| **GitHub Repository** | `alkancigdem934-design/PROJE-7-FINAL-PROJESI-2-KISISEL-FINANS-ANALISTI` | `main` branch | — | **Bağlı & Otomatik Deploy** |

### Canlı Supabase Kalıcı Depolamaya Geçiş (2 Dakika — Ücretsiz Katman)
1. Ücretsiz Supabase (`eu-central-1`) projenizde SQL Editor'den sırasıyla `supabase/migrations/20261226000001_initial_schema.sql`, `20261226000002_integration_tables_and_storage.sql` ve `supabase/seed.sql` dosyalarını çalıştırın.
2. Supabase Auth → URL Configuration: Site URL = `https://ai-finance-agent-web-eight.vercel.app`, Redirect URL = `https://ai-finance-agent-web-eight.vercel.app/auth/callback`.
3. Vercel Dashboard'da hem `ai-finance-agent-web` hem `ai-finance-agent-api` projelerine `NEXT_PUBLIC_SUPABASE_URL` ve `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` ekleyin; `ai-finance-agent-api` üzerinde `APP_STORAGE_MODE=supabase` yapıp yeniden dağıtın.
