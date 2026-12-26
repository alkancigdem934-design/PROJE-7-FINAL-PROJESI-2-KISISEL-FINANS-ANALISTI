# DECISIONS.md — Teknik Karar Kayıtları (ADR)

> **Durum:** **Onaylandı (Approved — 100% Ücretsiz Eğitim Projesi Modu)**  
> **Tarih:** 26 Aralık 2026

Bu dosya, `PROJECT_PLAN.md` içindeki belirsizlikleri ve çelişkileri gideren, ayrıca 26 Aralık 2026 güncel platform/model doğrulamalarına dayanan Mimari Karar Kayıtlarını (ADR) içerir.

---

### ADR-001: Monorepo Kök Yapısı ve Standart Dizin/Rota Konvansiyonları
- **Durum:** Önerildi (Onay Bekliyor)
- **Bağlam:** `PROJECT_PLAN.md` §5.1 `backend/app/agents/prompts/`, §9 ise `services/ai-backend/app/prompts/` dizinini kullanıyor. Ayrıca Faz 10 `/analysis` derken §7.1 `/api/v1/analysis` önekini zorunlu kılıyor; §4.2 `saving_goal`, §6.2 ise `transactions.type = 'saving'` kullanıyor.
- **Karar:**
  1. Dizin yapısı olarak **§9** standart alınır (`apps/web`, `services/ai-backend/app/prompts/`, `packages/shared-contracts`, `supabase/`).
  2. Tüm API uç noktaları **`/api/v1/...`** önekini kullanır.
  3. `transactions.type` enum'u `income | expense | debt_payment | saving` olarak kalır; Extraction Agent'ın çıkardığı `saving_goal` öğeleri işlem defterine değil `savings_goals` tablosuna yönlendirilir.

### ADR-002: Vercel + Supabase Dağıtım Topolojisi ve Bölge Hizalaması
- **Durum:** Önerildi (Onay Bekliyor)
- **Bağlam:** `PROJECT_PLAN.md` Faz 16 Adım 2'de `apps/web` root directory önerilirken §2.2 tek monorepo içinde Next.js + Python FastAPI çalıştırmayı tarif eder.
- **Karar:**
  1. **Aşama A (MVP):** Kök dizin `.` üzerinde **Vercel Services (Beta)** kullanarak `frontend` (`apps/web`, Node.js 26 LTS / Fluid Compute) + özel/private `backend` (`services/ai-backend`, Python 3.13 / Fluid Compute) tek projede dağıtılır. `backend` public internete açılmaz; yalnızca private service binding (`BACKEND_INTERNAL_URL`) + `X-Internal-Secret` + kullanıcı JWT ile erişilir.
  2. **Beta Risk Azaltma:** FastAPI standart ASGI (`app.main:app`) olarak tutulur; Vercel Services kaynaklı bir kısıt çıkarsa sıfır uygulama kodu değişikliğiyle iki ayrı Vercel projesine ayrılabilir.
  3. **Aşama B (Üretim):** Uzun/HITL analizler için TypeScript **Vercel Workflows (GA)** adım orkestratörüne geçilir.
  4. **Bölge:** Vercel **`fra1` (Frankfurt)** + Supabase **`eu-central-1` (Frankfurt)**; DB bağlantısında **Supavisor Transaction Pooler (port 6543)** kullanılır.
  5. **Edge Runtime Yasağı:** Next.js 16.3+ üzerinde desteklenmediği için `runtime = 'edge'` hiçbir dosyada kullanılmaz.

### ADR-003: Runtime Çalışma Zamanları ve Paket Yöneticileri
- **Durum:** Önerildi (Onay Bekliyor)
- **Karar:**
  - **Node.js:** `>=22` (Lokal: `v26.15.1` — Vercel varsayılan Node.js 26 LTS ile birebir uyumlu). Paket yöneticisi: **`pnpm` workspace** (`pnpm-lock.yaml`).
  - **Python:** **`>=3.13,<3.14`** (Lokal: `3.13.15` — Vercel Fluid Compute Python 3.12/3.13/3.14 matrisiyle birebir uyumlu; Python 3.15 Vercel desteği doğrulana kadar 3.13 sabitlenir). Paket yöneticisi: yalnızca **`uv`** (`uv.lock`).
  - **Lokal Klasör / OneDrive Uyarısı:** Aktif proje klasörü şu an OneDrive altında (`...\OneDrive\Desktop\...`). `.venv` ve `node_modules` klasörlerinin OneDrive senkronizasyonu dosya kilitleme ve performans sorununa yol açabilir; Faz 1 öncesinde kullanıcıyla proje kökünün OneDrive dışı bir yola (veya OneDrive hariç tutma kuralına) taşınması değerlendirilecektir.

### ADR-004: LLM Sağlayıcı Stratejisi ve Güncel Model Yönlendirmesi
- **Durum:** Önerildi (Onay Bekliyor)
- **Bağlam:** 26 Aralık 2026 resmî dokümantasyon doğrulamasında `gemini-4-argon`'un 15 Aralık 2026'da deprecated olduğu, `gemini-3.8-flash` fiyatının 1 Ocak 2027'de %100 artacağı ve `gpt-4o`/`gpt-4.1`'in 14 Ocak 2027'de kapanacağı tespit edildi.
- **Karar:**
  1. **Birincil MVP Sağlayıcı:** **OpenAI** (Responses API, `gpt-6-luna` + `gpt-6.2-sol` + `gpt-6.1-terra`).
  2. **İkinci Yedek Sağlayıcı:** **Anthropic** (`output_config.format`, `claude-haiku-5-5` + `claude-sonnet-5-6`).
  3. **Opsiyonel Üçüncü Sağlayıcı:** **Google Gemini** (`google-genai` SDK, Paid Tier zorunlu; `gemini-4-argon` yasak, yerine `gemini-3.5-flash-lite` + `gemini-3.8-flash` / `gemini-4-carbon`).
  4. **Sıfır Sessiz Değişim:** Geçersiz `model_id` durumunda rastgele başka modele geçilmez; açık yapılandırma hatası (`InvalidModelConfigError`) fırlatılır.

### ADR-005: Supabase Anahtar Standardizasyonu ve JWT Doğrulama
- **Durum:** Önerildi (Onay Bekliyor)
- **Bağlam:** `PROJECT_PLAN.md` §3.5 hem `SUPABASE_SECRET_KEY` hem `SUPABASE_SERVICE_ROLE_KEY` içerirken eski/yeni isimlerin karıştırılmamasını istiyor.
- **Karar:** Yalnızca yeni Supabase anahtar modeli standartlaştırılır: tarayıcıda `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, sunucu admin işlemlerinde `SUPABASE_SECRET_KEY`. Normal kullanıcı API rotalarında `SUPABASE_SECRET_KEY` kesinlikle yasaktır; FastAPI her istekte kullanıcı JWT'sini JWKS (`ES256`/`RS256`, `HS256` downgrade kapalı) ile doğrular ve kullanıcı JWT'si ile RLS altında çalışır.

### ADR-006: Parasal Temsil ve Deterministik Muhasebe Formülü
- **Durum:** Önerildi (Onay Bekliyor)
- **Karar:**
  1. Veritabanında ve API sözleşmelerinde tüm tutarlar pozitif `amount_minor BIGINT` (TRY için kuruş) + `currency CHAR(3)` olarak taşınır. Binary `float` kullanımı `mypy`/test kurallarıyla yasaklanır.
  2. Muhasebe formülü: `total_outflow_minor = expense + debt_payment`, `net_cashflow_minor = income - total_outflow_minor`. `saving` kayıtları harcama olarak çifte sayılmaz, ayrı izlenir.
  3. Farklı para birimleri sessizce toplanmaz (`422 CURRENCY_MISMATCH` veya para birimi bazlı gruplama).

### ADR-007: Alt Tablolarda Bileşik FK + `user_id` ile Katı RLS
- **Durum:** Önerildi (Onay Bekliyor)
- **Karar:** `analysis_results`, `agent_runs` ve `recommendations` tablolarına `user_id` sütunu + `(job_id, user_id) -> analysis_jobs(id, user_id)` bileşik yabancı anahtarı eklenir. Böylece çapraz kiracı kayıt ekleme DB seviyesinde imkânsız hâle gelir ve RLS politikaları per-row alt sorgu yerine hızlı `(select auth.uid()) = user_id` indeks taraması kullanır.

### ADR-008: LangGraph Checkpointer ve `raw_text` Veri Minimizasyonu
- **Durum:** Önerildi (Onay Bekliyor)
- **Karar:** `AsyncPostgresSaver` yalnızca özel `langgraph` şemasında (PostgREST'e kapalı) ve Supavisor uyumlu `prepare_threshold=None` (veya session pooler) ile çalışır. `raw_text` extraction sonrasında durumdan temizlenir (`None`); checkpoint satırları iş bitiminde, iptalde, 24 saatlik terk edilmiş TTL sonunda ve hesap silmede temizlenir.

### ADR-009: PDF Üretim Motoru Seçimi (Faz 13 Paket Boyutu Önlemi)
- **Durum:** Önerildi (Onay Bekliyor)
- **Bağlam:** WeasyPrint (Pango/Cairo) veya Chromium (Playwright) yerel sistem kütüphanesi gerektirdiğinden Python serverless paketini 500 MB üzerine çıkarır veya Docker container (`Dockerfile.vercel`) gerektirir.
- **Karar:** MVP'de Türkçe UTF-8 font gömülü saf Python PDF kütüphanesi (**`fpdf2`** veya **`reportlab`**) + deterministik SVG/PNG grafik yerleştirme tercih edilir; böylece 500 MB standart Python Fluid Compute limiti içinde kalınır. İleride karmaşık HTML-to-PDF gerekirse izole container servisine geçilir.

### ADR-010: CSV Yükleme Mimarisi (Vercel 4.5 MB Limitine Uyum)
- **Durum:** Önerildi (Onay Bekliyor)
- **Karar:** CSV dosyaları Vercel Function üzerinden proxy edilmez; tarayıcı sunucudan aldığı kısa ömürlü imzalı URL ile doğrudan özel Supabase Storage `imports/{user_id}/{import_id}.csv` bucket'ına yükler, FastAPI dosyayı Storage'dan doğrulayarak (magic-byte, satır/boyut sınırı, formül enjeksiyon koruması) önizleme üretir.

### ADR-011: MVP İlerleme Takibi ve Türkçe Para Gösterim Standardı
- **Durum:** Önerildi (Onay Bekliyor)
- **Karar:**
  1. MVP'de analiz ilerlemesi sınırlı backoff polling (`GET /api/v1/analysis/{job_id}`, 1.5s→5s, sekme gizliyken duraklatmalı) ile izlenir; SSE canlı akışı isteğe bağlı iyileştirme olarak tutulur.
  2. Arayüz açık tema (light-first fintech SaaS) olarak başlar; tüm renkler CSS token'larıyla dark-mode'a hazır tanımlanır.
  3. Türkçe para gösterimi UI ve PDF genelinde tek standartta tutulur (önerilen: **`52.000,00 TL`** veya **`₺52.000,00`** — kullanıcı onayıyla Faz 1'de kilitlenecektir).

### ADR-012: KVKK Uyum Sınırı ve Hukuk Danışmanı Kapısı
- **Durum:** Önerildi (Onay Bekliyor)
- **Karar:** Tüm teknik KVKK kontrolleri (PII redaksiyon, ayrı `user_consents` kaydı, veri dışa aktarma, hesap/Storage silme, saklama TTL'leri) platformda uygulanır; ancak Türkiye'de gerçek kullanıcılara açılmadan önce yurt dışına veri aktarımı (Vercel `fra1`, Supabase `eu-central-1`, LLM sağlayıcıları) ve aydınlatma/açık rıza metinleri için uzman KVKK hukuk danışmanı onayı zorunlu çıkış kapısıdır.


### ADR-013: %100 Ücretsiz Eğitim Projesi Mimarisi (Sıfır Maliyet / Zero-Cost Mode)
- **Durum:** Onaylandı (Kullanıcı Direktifi — 26 Aralık 2026)
- **Bağlam:** Proje bir eğitim projesidir; kullanıcı hiçbir ücretli abonelik, ücretli API veya kredi kartı gerektiren servis kullanmak istememektedir.
- **Karar:**
  1. **Barındırma & Altyapı:** Yalnızca ücretsiz katmanlar hedeflenir: **Vercel Hobby (Ücretsiz)**, **Supabase Free Tier (Ücretsiz)**, **GitHub Free (Ücretsiz)**, **GitHub Actions (Ücretsiz)**.
  2. **Sıfır Kurulumla Lokal Çalışma (Local Free Mode):** `NEXT_PUBLIC_SUPABASE_URL` veya harici LLM anahtarı tanımlı olmasa bile uygulamanın tamamı lokalde (SQLite + yerel güvenli HS256 JWT Auth + yerel dosya depolama + `local_free` deterministik Türkçe NLP sağlayıcı) **%100 ücretsiz, hatasız ve uçtan uca çalışır**.
  3. **Ücretsiz Gerçek LLM Seçenekleri:** `LLMProvider` soyutlaması; (a) `local_free` (sıfır maliyet yerleşik Türkçe yapılandırılmış çıkarım/analiz), (b) **Ollama** (lokalde %100 ücretsiz açık kaynak modeller), (c) **Google Gemini Free Tier** (`google-genai`, Google AI Studio ücretsiz anahtar), (d) Opsiyonel OpenAI / Anthropic adaptörlerini destekler.
  4. **Supabase Hazırlığı:** Tüm 14 tabloluk PostgreSQL migration dosyaları, katı RLS politikaları, `seed.sql` ve pgTAP RLS testleri `supabase/` altında eksiksiz bulunur; kullanıcı ücretsiz Supabase projesinin anahtarlarını `.env.local` içine girdiğinde otomatik olarak Supabase moduna geçer.
  5. **Para Birimi Gösterimi:** Tüm UI ve PDF raporlarında `52.000,00 TL` standardı kullanılır.
