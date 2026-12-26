# AI Finance Agent — Çok Ajanlı Çalışma Günlüğü (`AGENT_WORK_LOG.md`)

Bu doküman, **AI Finance Agent** projesinin GitHub + Vercel + Supabase entegrasyon sürecindeki çok ajanlı orkestrasyon, denetim, uygulama ve doğrulama adımlarını kayıt altına alır.

---

## Ajan Rolleri ve Sorumluluk Matrisi

| Ajan | Rol | Sorumluluk Alanı |
| --- | --- | --- |
| **Orchestrator** | Merkezi Koordinatör | Faz planlaması, dosya sahipliği sınırları, ajanlar arası entegrasyon doğrulaması ve son yayın onayı. |
| **Agent 1 (GitHub Development Agent)** | Kod, Mimari, Test & BFF/Backend Entegrasyonu | Depo denetimi, sıfır Streamlit doğrulaması, Vercel serverless Python uyumluluğu, User-JWT `SupabaseStore`, dual-mode `@supabase/ssr` Auth/BFF, birim/entegrasyon testleri ve ana mimari/dağıtım dokümanları. |
| **Agent 2 (Vercel Deployment Agent)** | Bulut Altyapı & CI/CD | Vercel Hobby 2-proje topolojisi (`fra1`), ortam değişkeni sözleşmesi, domain/CORS eşlemesi ve canlı dağıtım doğrulaması. |
| **Agent 3 (Supabase Database & Security Agent)** | PostgreSQL Şema, RLS, Storage & Güvenlik Denetimi | SQL migration'ları, `ENABLE + FORCE RLS` politikaları, özel `financial-reports` Storage bucket kuralları, `SUPABASE_SETUP.md`, `DATABASE_SCHEMA.md` ve `SECURITY_AUDIT.md`. |

---

## Faz 1 — Salt-Okunur Keşif ve Denetim

- **Depo Yapısı Denetimi:** Monorepo ayrımı (`apps/web`, `services/ai-backend`, `packages/shared-contracts`, `supabase`) doğrulandı.
- **Sıfır Streamlit Doğrulaması:** Proje genelinde hiçbir Streamlit bağımlılığı, importu veya kalıntısı bulunmadığı doğrulandı.
- **Deterministik Motor & Çok Ajanlı Sistem Kontrolü:** `app/finance/*` içinde sıfır `float` / sıfır LLM aritmetiği ve LangGraph 8-ajanlı iş akışının eksiksiz olduğu teyit edildi.
- **Mevcut Test Baz Çizgisi:** Backend 139 Pytest testi ve Frontend Vitest + TypeScript strict + ESLint + Next.js production build baz çizgisi doğrulandı.

---

## Faz 2 — Uygulama ve Entegrasyon

### Agent 1 (GitHub Development Agent) Teslimatları

1. **Vercel Serverless Güvenli Yapılandırma ve Python Giriş Noktası (`services/ai-backend/`):**
   - `services/ai-backend/app/core/config.py` güncellendi: `VERCEL=1` ortamında `LOCAL_DATA_DIR` / `SQLITE_DB_PATH` varsayılanı salt-okunur dosya sisteminde hata vermeyecek şekilde `/tmp/ai-finance-data` olarak ayarlandı; hem `NEXT_PUBLIC_SUPABASE_URL`/`SUPABASE_URL` hem de `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`/`SUPABASE_PUBLISHABLE_KEY` değişkenleri desteklendi.
   - `services/ai-backend/api/index.py` oluşturuldu (FastAPI `app` ASGI export).
   - `services/ai-backend/vercel.json` oluşturuldu (`fra1`, `maxDuration: 300`, `/(.*) -> /api/index.py`).
   - `services/ai-backend/requirements.txt` oluşturuldu (yalnızca üretim bağımlılıkları, Vercel Hobby 500 MB limiti için hafif tutuldu).

2. **Gerçek User-JWT Supabase PostgREST + Storage Katmanı (`services/ai-backend/`):**
   - `services/ai-backend/app/repositories/supabase_store.py` oluşturuldu:
     - Tüm okuma/yazma ve Storage çağrılarında yalnızca `apikey: <publishable_key>` + `Authorization: Bearer <user_jwt>` kullanılır; kullanıcı CRUD işlemlerinde `SUPABASE_SECRET_KEY` / `service_role` kesinlikle kullanılmaz.
     - Tüm FastAPI uç noktalarının kullandığı repository metotları eksiksiz uygulandı (`profiles`, `categories`, `transactions`, `budgets`, `savings_goals`, `analysis_jobs/results/recommendations/agent_runs`, `imports`, `reports`, `user_consents`, `audit_events`, KVKK export/delete, synthetic demo seed).
     - `income`, `expenses`, `ai_analysis_history`, `financial_reports` opsiyonel tablolarına hata vermeyen (non-fatal) aynalama eklendi.
     - Özel `financial-reports` Supabase Storage bucket'ı için `upload_report_pdf`, `download_report_pdf`, `delete_report_pdf` metotları eklendi.
   - `services/ai-backend/app/api/deps.py` güncellendi: `APP_STORAGE_MODE=supabase` ve Bearer token varlığında `SupabaseStore`, aksi durumda `SQLiteStore` döner (139 mevcut testle %100 geriye uyumlu).
   - `services/ai-backend/app/services/pdf_report.py` ve `services/ai-backend/app/api/v1/reports.py` güncellendi: Supabase modunda PDF dosyaları özel `financial-reports` bucket'ına yüklenir/indirilir/silinir; lokal modda mevcut güvenli disk akışı korunur.
   - `services/ai-backend/tests/unit/test_supabase_store.py` eklendi: Mock `httpx.MockTransport` ile user-JWT başlıkları, sıfır secret key garantisi, IDOR boş liste → `None`/`False` dönüşü, non-fatal aynalama, Storage yükleme/indirme/silme başlıkları, `VERCEL=1` `/tmp` güvenliği ve `get_store` yönlendirmesi test edildi.

3. **Frontend İkili Mod `@supabase/ssr` Auth + BFF (`apps/web/`):**
   - `apps/web/vercel.json` oluşturuldu (`framework: "nextjs"`, `regions: ["fra1"]`).
   - `apps/web/app/auth/callback/route.ts` oluşturuldu: PKCE `exchangeCodeForSession` + göreli yol (`next`) open-redirect sanitizasyonu.
   - `apps/web/app/api/v1/auth/{login,register,logout,me}/route.ts`, `apps/web/app/api/v1/[...path]/route.ts` ve `apps/web/proxy.ts` ikili mod destekli hale getirildi:
     - Supabase ortam değişkenleri tanımlıysa `@supabase/ssr` `createServerClient` ile oturum yönetimi, `getUser()` doğrulaması ve `session.access_token`'ın `Authorization: Bearer <token>` olarak FastAPI'ye iletilmesi.
     - Supabase ortam değişkenleri boşsa mevcut `afa_session` HttpOnly cookie tabanlı sıfır maliyetli lokal mod %100 korunur.

4. **Mimari ve Dağıtım Dokümantasyonu:**
   - `PROJECT_ARCHITECTURE.md` oluşturuldu.
   - `DEPLOYMENT_GUIDE.md` oluşturuldu.
   - `AGENT_WORK_LOG.md` oluşturuldu.

### Agent 3 (Supabase Database & Security Agent) & Agent 2 (Vercel Deployment Agent) Koordinasyonu
- Agent 3 tarafından yönetilen `supabase/**`, `SUPABASE_SETUP.md`, `DATABASE_SCHEMA.md` ve `SECURITY_AUDIT.md` dosyalarına dokunulmadı; sözleşme uyumu (14 tablo, RLS politikaları, `financial-reports` bucket yapısı ve opsiyonel aynalama tabloları) tam korundu.
- Agent 2 dağıtım aşaması için `apps/web/vercel.json`, `services/ai-backend/vercel.json`, `services/ai-backend/api/index.py` ve `services/ai-backend/requirements.txt` hazırlandı.

---

## Faz 2 Yerel Doğrulama Sonuçları

| Katman | Komut | Durum |
| --- | --- | --- |
| Backend Lint | `ruff check app tests api` | Geçti (0 hata) |
| Backend Tip Kontrolü | `mypy app` | Geçti (79 dosya, 0 hata) |
| Backend Testler | `pytest -q` | Geçti (145/145 test — 139 mevcut + 6 yeni `SupabaseStore` testi) |
| Frontend Tip Kontrolü | `pnpm run typecheck` | Geçti (0 hata) |
| Frontend Lint | `pnpm run lint` | Geçti (0 hata) |
| Frontend Testler | `pnpm run test` | Geçti |
| Frontend Üretim Derlemesi | `pnpm run build` | Geçti |
