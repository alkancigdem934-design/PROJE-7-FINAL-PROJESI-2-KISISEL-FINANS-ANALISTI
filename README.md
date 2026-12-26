# AI Finance Agent — Çok Ajanlı Yapay Zekâ Destekli Kişisel Finans Platformu

> **%100 Ücretsiz Eğitim Projesi · Full-Stack Multi-Agent AI Platform**  
> **Canlı Production Web URL:** https://ai-finance-agent-web-eight.vercel.app  
> **Canlı Production API URL:** https://ai-finance-agent-api-eta.vercel.app/api/v1/health  
> **GitHub Repository:** https://github.com/alkancigdem934-design/PROJE-7-FINAL-PROJESI-2-KISISEL-FINANS-ANALISTI  
> **Teknoloji Yığını:** Next.js 16.5 (App Router) · React 19 · TypeScript Strict · Tailwind CSS v4 · Recharts · Python 3.13 · FastAPI · LangGraph · Pydantic v2 · Supabase PostgreSQL/RLS · SQLite Lokal Mod · `fpdf2` Türkçe PDF

---

## 1. Proje Özeti

**AI Finance Agent**, kullanıcıların doğal dilde (Türkçe) yazdığı gelir, gider, borç, abonelik ve tasarruf hedefi metinlerini kontrollü bir çok ajanlı iş akışıyla analiz eden, tüm matematiksel hesapları LLM yerine deterministik Python `Finance Engine` (`int` kuruş + `Decimal`) ile gerçekleştiren, görsel paneller ve Türkçe PDF raporlar sunan modern bir web platformudur.

### Temel Mimari Özellikler
- **%100 Ücretsiz Çalışma (Sıfır Maliyet):** Hiçbir ücretli abonelik veya kredi kartı gerektirmez. Varsayılan `local_free` modu (yerel SQLite + güvenli yerel JWT + yerleşik Türkçe NLP sağlayıcı) ile API anahtarı olmadan anında uçtan uca çalışır. İsterseniz ücretsiz **Ollama**, **Google AI Studio (Gemini Free Tier)** veya **Supabase Free Tier + Vercel Hobby** ile buluta taşıyabilirsiniz.
- **8 Düğümlü LangGraph Çok Ajanlı İş Akışı:**
  1. `validate_input` (PII maskeleme — TCKN, IBAN, kart no, e-posta temizlenir)
  2. **Extraction Agent** (Doğal dil Türkçe gelir/gider/borç/hedef çıkarımı + yaklaşık tutar & belirsizlik tespiti)
  3. **İnsan-Döngüsü Netleştirme (HITL):** Eksik tutar/para birimi varsa `needs_input` ile durur, kullanıcı yanıtıyla devam eder
  4. **Categorization Agent** (15 standart Türkçe finans kategorisi + düşük güvende kullanıcı incelemesi)
  5. **Deterministik Finance Engine** (Sıfır `float`, sıfır LLM aritmetiği — `int` kuruş & `Decimal`)
  6. **Financial Analysis Agent** (Yalnızca doğrulanmış `metric_id` referanslı gözlem/yorum; önceki dönem yoksa trend uydurmaz)
  7. **Risk & Anomaly Agent** (Kanıta dayalı `info`/`low`/`medium`/`high` risk tespiti)
  8. **Savings Coach Agent + Deterministik Pre-Critic + Critic QA + Report Narrative** (Zorunlu giderleri koruyan, yatırım/kredi tavsiyesi sınırına uyan, gerçekçi öneriler)
- **Güvenlik ve KVKK:** `HttpOnly` çerezli BFF proxy, istemcide sıfır API anahtarı, tüm 14 Supabase tablosunda `ENABLE + FORCE RLS`, IDOR koruması (`404`), CSV formül enjeksiyon koruması, JSON veri dışa aktarma ve atomik hesap/rapor silme.

```mermaid
flowchart TD
    U["Kullanıcı (Tarayıcı)"] --> WEB["Next.js 16 App Router (http://localhost:3000)"]
    WEB --> BFF["Next.js BFF Route Handlers (/api/v1/*)"]
    BFF --> API["FastAPI Backend (http://127.0.0.1:8000)"]
    API --> LG["LangGraph 7-Agent Pipeline"]
    LG --> FE["Deterministic Finance Engine (kuruş + Decimal)"]
    LG --> LLM["LLMProvider (local_free / Ollama / Gemini / OpenAI / Anthropic)"]
    API --> DB[("SQLite Lokal veya Supabase PostgreSQL + RLS")]
    API --> PDF["fpdf2 Türkçe UTF-8 PDF Motoru"]
```

---

## 2. Hızlı Başlangıç (%100 Ücretsiz Lokal Kurulum)

### Gereksinimler
- **Node.js** `>= 22` (Test edilen: `v26.15.1`) ve **pnpm** (`npm i -g pnpm`)
- **Python** `3.13` (Test edilen: `3.13.15`) ve **uv** (`pip install uv`)

### Tek Komutla Çalıştırma (Windows PowerShell)
Proje kök dizininde:
```powershell
.\start-local.ps1
```
Bu script hem FastAPI backend'i (`http://127.0.0.1:8000`) hem Next.js web uygulamasını (`http://localhost:3000`) başlatır.

### Manuel Adımlar
1. **Backend (Terminal 1):**
   ```powershell
   cd services/ai-backend
   uv sync --extra dev
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Frontend (Terminal 2):**
   ```powershell
   pnpm install
   pnpm --filter @ai-finance/web dev
   ```
3. Tarayıcıda **`http://localhost:3000`** adresini açın, ücretsiz bir hesap oluşturun ve Panel'de **"Örnek Sentetik Veri Yükle"** butonuna tıklayın veya **AI Finans Asistanı**'nda tek tık örnek analiz çalıştırın.

---

## 3. Ücretsiz Harici LLM veya Supabase Bağlama (Opsiyonel)

Kök dizinde `.env.example` dosyasını `.env.local` olarak kopyalayıp istediğiniz ücretsiz servisi açabilirsiniz:
- **Ollama (Lokal %100 Ücretsiz Açık Kaynak LLM):** `DEFAULT_LLM_PROVIDER=ollama`, `OLLAMA_MODEL_DEFAULT=qwen2.5:7b`
- **Google Gemini (Google AI Studio Ücretsiz Katman):** `DEFAULT_LLM_PROVIDER=gemini`, `GOOGLE_API_KEY=...` (`uv sync --extra llm` ile `google-genai` kurulur)
- **Supabase Free Tier:** `supabase/migrations/20261226000001_initial_schema.sql` ve `supabase/seed.sql` dosyalarını Supabase projenize uygulayın, `APP_STORAGE_MODE=supabase`, `NEXT_PUBLIC_SUPABASE_URL` ve `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` değerlerini girin.
- **Vercel Hobby (Ücretsiz Dağıtım):** GitHub reponuzu Vercel'e bağlayın; kök dizindeki `vercel.json` Next.js (`apps/web`) ve FastAPI (`services/ai-backend`) servislerini `fra1` (Frankfurt) bölgesinde tek projede yapılandırır.

---

## 4. Test ve Kalite Komutları

### Backend (139 Test: Unit + Entegrasyon + Güvenlik + 56 Vakalık Türkçe Eval)
```powershell
cd services/ai-backend
uv run --extra dev ruff check app tests
uv run --extra dev mypy app
uv run --extra dev pytest -v
```

### Frontend (TypeScript Strict + ESLint + Vitest + Production Build)
```powershell
cd apps/web
pnpm run typecheck
pnpm run lint
pnpm run test
pnpm run build
```

---

## 5. Proje Dokümanları
- [PROJECT_ARCHITECTURE.md](./PROJECT_ARCHITECTURE.md) — GitHub + Vercel + Supabase + 8-Ajan Sistem Mimarisi
- [DEPLOYMENT_GUIDE.md](./DEPLOYMENT_GUIDE.md) — Vercel Hobby + GitHub + Supabase Free Dağıtım Rehberi
- [SUPABASE_SETUP.md](./SUPABASE_SETUP.md) — Supabase Kurulum, Migration, Auth & Storage Rehberi
- [DATABASE_SCHEMA.md](./DATABASE_SCHEMA.md) — 20 Tabloluk PostgreSQL ER Diyagramı ve RLS Matrisi
- [SECURITY_AUDIT.md](./SECURITY_AUDIT.md) — Güvenlik, RLS/IDOR ve KVKK Denetim Raporu
- [AGENT_WORK_LOG.md](./AGENT_WORK_LOG.md) — Çoklu Ajan (Orchestrator + Agent 1–3) Çalışma Kaydı
- [PROJECT_PLAN.md](./PROJECT_PLAN.md) — Ana teknik şartname
- [packages/shared-contracts/openapi.json](./packages/shared-contracts/openapi.json) — 30 uç noktalı OpenAPI v3 sözleşmesi

---

## 6. Sorumluluk Reddi (Disclaimer)
> Bu uygulama **eğitim ve finansal farkındalık amaçlı** bir karar destek platformudur. Lisanslı finansal danışmanlık, yatırım tavsiyesi, vergi veya hukuki danışmanlık sağlamaz; banka hesaplarına bağlanmaz veya kullanıcı adına ödeme/transfer gerçekleştirmez.
