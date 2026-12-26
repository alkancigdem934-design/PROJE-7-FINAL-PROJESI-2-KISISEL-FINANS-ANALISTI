# AI Finance Agent — FastAPI Backend (`services/ai-backend`)

%100 ücretsiz eğitim projesi modunda sıfır kurulumla çalışan deterministik finans motoru, güvenli SQLite/Supabase veri katmanı, CSV içe aktarma, Türkçe PDF raporlama ve çok ajanlı analiz API'si.

## Gereksinimler
- Python `3.13`
- `uv` paket yöneticisi

## Kurulum & Çalıştırma
```bash
cd services/ai-backend
uv sync --all-extras
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Varsayılan mod `APP_STORAGE_MODE=local` ve `DEFAULT_LLM_PROVIDER=local_free` olarak gelir. Harici API anahtarı veya Supabase projesi olmadan tüm uç noktalar `data/finance.db` üzerinde çalışır.

## Kalite Kontrolleri
```bash
uv run ruff check app tests
uv run mypy app
uv run pytest -v
```
