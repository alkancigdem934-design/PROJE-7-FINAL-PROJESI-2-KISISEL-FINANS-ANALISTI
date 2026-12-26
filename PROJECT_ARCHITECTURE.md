# AI Finance Agent — Proje Mimarisi (`PROJECT_ARCHITECTURE.md`)

> **Platform:** Next.js 16 (App Router) · React 19 · TypeScript Strict · Tailwind CSS v4 · FastAPI · Python 3.13 · LangGraph (8-Ajan İş Akışı) · Deterministik Finance Engine · Supabase Free Tier (PostgreSQL + RLS + Auth + Storage) · Vercel Hobby (2 Proje, `fra1`)  
> **Kapsam:** Sıfır Streamlit bağımlılığı, sıfır `float` para aritmetiği, sıfır LLM aritmetiği, ikili çalışma modu (Sıfır Kurulum Lokal SQLite + Canlı Supabase/Vercel Bulut).

---

## 1. Üst Düzey Sistem Mimarisi

```mermaid
flowchart TD
    User["Kullanıcı (Tarayıcı)"] --> Proxy["Next.js proxy.ts (Oturum Koruması & Cookie Yenileme)"]
    Proxy --> WebUI["apps/web — Next.js 16 App Router (Vercel Proje 1 · fra1)"]
    WebUI --> AuthRoutes["BFF Auth Routes (/api/v1/auth/* & /auth/callback)"]
    WebUI --> ProxyRoute["BFF Catch-All Proxy (/api/v1/[...path])"]

    AuthRoutes --> SupaAuth["Supabase Auth (@supabase/ssr PKCE + Cookie)"]
    AuthRoutes -. "Lokal Mod (Fallback)" .-> LocalAuth["FastAPI HS256 JWT + HttpOnly afa_session"]

    ProxyRoute --> |"HTTPS + Bearer User JWT + X-Internal-Secret"| FastAPI["services/ai-backend — FastAPI ASGI (Vercel Proje 2 · fra1)"]

    FastAPI --> JWKS["JWT Doğrulama (Supabase ES256/RS256 JWKS veya Lokal HS256)"]
    FastAPI --> Orchestrator["LangGraph 8-Ajan Orkestrasyon Hattı"]
    Orchestrator --> FinanceEngine["Deterministik Finance Engine (int kuruş + Decimal)"]
    Orchestrator --> LLMRouter["LLMProvider (local_free / Ollama / Gemini / OpenAI / Anthropic)"]

    FastAPI --> StoreRouter{"APP_STORAGE_MODE"}
    StoreRouter --> |"supabase + Bearer JWT"| SupaStore["SupabaseStore (User-JWT PostgREST + Storage)"]
    StoreRouter --> |"local (veya fallback)"| SQLiteStore["SQLiteStore (Lokal / Vercel /tmp/ai-finance-data)"]

    SupaStore --> |"Authorization: Bearer user_jwt + apikey"| Postgres[("Supabase PostgreSQL (14+ Tablo · ENABLE + FORCE RLS)")]
    SupaStore --> |"User-JWT Storage API"| Bucket[("Supabase Storage Private Bucket: financial-reports")]
    FastAPI --> PDF["fpdf2 Türkçe PDF Motoru"]
    PDF --> Bucket
```

---

## 2. Monorepo ve Katman Ayrımı

| Dizin / Katman | Teknoloji | Sorumluluk |
| --- | --- | --- |
| `apps/web/` | Next.js 16.1, React 19, TypeScript Strict, Tailwind CSS v4, Recharts, `@supabase/ssr` | Türkçe Fintech SaaS arayüzü, `proxy.ts` rota koruması, CSRF korumalı BFF route handler'ları (`/api/v1/*`, `/auth/callback`). Hiçbir LLM veya veritabanı gizli anahtarı tarayıcıya sızmaz. |
| `services/ai-backend/` | Python 3.13, FastAPI, Pydantic v2, LangGraph, `httpx`, `pyjwt[crypto]`, `fpdf2` | 30 uç noktalı REST API (`/api/v1/*`), Vercel serverless ASGI giriş noktası (`api/index.py`), deterministik Finance Engine, 8-ajanlı LangGraph iş akışı, ikili repository (`SQLiteStore` + User-JWT `SupabaseStore`), CSV güvenli içe aktarma ve PDF rapor üretimi. |
| `packages/shared-contracts/` | OpenAPI v3 JSON | Frontend ve backend arasında paylaşılan API şema sözleşmesi. |
| `supabase/` | PostgreSQL 15+, SQL Migrations, RLS Testleri | 14 temel tablo + isteğe bağlı yardımcı aynalama tabloları, `ENABLE + FORCE ROW LEVEL SECURITY`, bileşik FK'lar (`(id, user_id)`), 15 sistem Türkçe kategorisi ve özel `financial-reports` depolama kovası. |

---

## 3. Deterministik Finance Engine ve 8-Ajanlı LangGraph İş Akışı

### 3.1 Deterministik Matematik Garantisi
- Tüm para tutarları pozitif tamsayı **`amount_minor` (`BIGINT` / Python `int` kuruş/cent)** olarak saklanır.
- Oran, yüzde, bütçe kullanımı ve tasarruf hedefleri yalnızca **`decimal.Decimal`** ile hesaplanır (`float` yasaktır).
- Hiçbir LLM ajanı toplama, çıkarma, oran veya bütçe varyansı hesaplamaz; ajanlar yalnızca doğrulanmış `metric_id` değerlerine referans vererek Türkçe yorum ve tasarruf önerisi üretir.
- Çoklu para birimleri (`TRY`, `USD`, `EUR`, vb.) asla birbirine karıştırılmaz; metrikler para birimi bazında izole edilir.

### 3.2 8-Ajanlı Kontrollü Orkestrasyon Rolleri
1. **Input Validator & PII Redactor (`validate_input`):** TCKN, IBAN, kredi kartı numarası, telefon ve gizli anahtar kalıplarını iş akışına girmeden maskeler; ham kullanıcı metni veritabanına kaydedilmez.
2. **Extraction Agent:** Doğal dil Türkçe finansal metinlerden gelir, gider, borç ödemesi ve tasarruf kalemlerini yapılandırılmış şemaya çıkarır; eksik tutar/para birimini tespit eder.
3. **Human-in-the-Loop (HITL) Clarification Gate:** Belirsiz kalemler varsa iş akışını `needs_input` durumunda durdurur (maksimum 2 netleştirme turu); kullanıcı yanıtıyla devam eder. Çıkarılan işlemler yalnızca kullanıcının açık `POST /api/v1/analysis/{job_id}/commit` onayıyla deftere işlenir.
4. **Categorization Agent:** 15 standart Türkçe finans kategorisine (`konut_kira`, `faturalar`, `market_gida`, `borc_kredi`, `tasarruf`, vb.) eşler; düşük güven skorlu öğeleri kullanıcı incelemesine işaretler.
5. **Deterministic Finance Engine Node:** Net nakit akışı, tasarruf oranı, borç yükü şiddeti, kategori dağılımı, bütçe varyansları, dönem karşılaştırması ve hedef projeksiyonlarını deterministik hesaplar.
6. **Financial Analysis Agent:** Yalnızca doğrulanmış metriklere dayalı yapılandırılmış gözlemler üretir; önceki dönem verisi yoksa trend uydurmaz.
7. **Risk & Anomaly Agent:** Kanıta dayalı `info` / `low` / `medium` / `high` seviyeli finansal risk ve anomali uyarıları çıkarır.
8. **Savings Coach + Deterministic Pre-Critic + Critic QA + Report Narrative:** Zorunlu yaşam giderlerini koruyan, yatırım/kredi tavsiyesi sınırına uyan tasarruf önerileri üretir, sayısal tutarlılığı doğrular ve Türkçe rapor anlatısını hazırlar.

---

## 4. İkili Kimlik Doğrulama ve Veri Depolama Mimarisi

### 4.1 İkili Mod Geçişi (Zero-Cost Local ↔ Live Supabase)

| Bileşen | Lokal Ücretsiz Mod (`APP_STORAGE_MODE=local`) | Bulut Supabase Modu (`APP_STORAGE_MODE=supabase`) |
| --- | --- | --- |
| Frontend Auth (`apps/web`) | `afa_session` `HttpOnly` cookie + FastAPI `/api/v1/auth/*` | `@supabase/ssr` `createServerClient` (`signInWithPassword`, `signUp`, `signOut`, PKCE `/auth/callback`) |
| BFF Yetkilendirme (`[...path]`) | `afa_session` cookie → `Authorization: Bearer <local_jwt>` | `supabase.auth.getUser()` doğrulaması + `session.access_token` → `Authorization: Bearer <supabase_jwt>` |
| Backend JWT Doğrulama | Lokal HS256 (`LOCAL_JWT_SECRET`, `iss`, `aud`, `exp`, `iat`) | Supabase asimetrik JWKS (`ES256`/`RS256`, HS256 downgrade koruması, anahtar rotasyonu) |
| Backend Repository (`deps.py`) | `SQLiteStore` (`data/finance.db` veya Vercel üzerinde `/tmp/ai-finance-data/finance.db`) | `SupabaseStore` (User-JWT PostgREST + özel `financial-reports` Storage) |
| PDF Depolama | Yerel `reports/{user_id}/{report_id}.pdf` | Özel Supabase Storage `supabase://financial-reports/{user_id}/{report_id}.pdf` |

### 4.2 Güvenlik ve RLS İlkeleri
- **Sıfır `service_role` Kuralı:** `SupabaseStore` hiçbir kullanıcı CRUD okuma/yazma veya Storage işleminde `SUPABASE_SECRET_KEY` kullanmaz; her istek yalnızca `apikey: <publishable_key>` ve `Authorization: Bearer <user_jwt>` taşır.
- **IDOR Koruması:** PostgreSQL RLS altında başka bir kullanıcıya ait kaynak sorguları boş liste (`[]`) döner; `SupabaseStore` bunu `None`/`False` olarak yorumlar ve FastAPI standart `404 Not Found` yanıtı üretir.
- **Sunucular Arası Güvenlik:** Next.js BFF ile FastAPI arasında `X-Internal-Secret` sabit zamanlı (`hmac.compare_digest`) doğrulama ve rotasyon desteği bulunur.
- **KVKK Uyumluluğu:** Sürümlendirilmiş rıza kayıtları (`user_consents`), tam JSON veri dışa aktarma (`POST /api/v1/privacy/export`), kalıcı hesap + Storage dosya silme (`DELETE /api/v1/privacy/account`) ve PII maskeli loglama sağlanır.

---

## 5. Vercel 2-Proje Dağıtım Topolojisi (`fra1`)

1. **Proje 1 — Frontend (`apps/web`):**
   - Root Directory: `apps/web`
   - Yapılandırma: `apps/web/vercel.json` (`framework: "nextjs"`, `regions: ["fra1"]`)
   - Rol: SSR/RSC sayfalar, `proxy.ts`, `@supabase/ssr` kimlik doğrulama ve `/api/v1/*` BFF katmanı.
2. **Proje 2 — AI Backend (`services/ai-backend`):**
   - Root Directory: `services/ai-backend`
   - Giriş Noktası: `services/ai-backend/api/index.py` (FastAPI `app` export)
   - Yapılandırma: `services/ai-backend/vercel.json` (`regions: ["fra1"]`, `maxDuration: 300`, `/(.*) -> /api/index.py`)
   - Bağımlılıklar: `services/ai-backend/requirements.txt` (yalnızca üretim paketleri, Vercel Hobby 500 MB limiti altında).
   - Serverless Dosya Sistemi Güvenliği: `VERCEL=1` algılandığında yerel veri dizini otomatik olarak `/tmp/ai-finance-data` altına yönlendirilir.
