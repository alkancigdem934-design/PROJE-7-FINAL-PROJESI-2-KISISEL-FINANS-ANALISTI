# SECURITY.md — Güvenlik, Gizlilik ve KVKK Teknik Dokümantasyonu

> **Sürüm:** 1.0 · **Tarih:** 26 Aralık 2026  
> **Not:** Bu proje bir eğitim/karar destek platformudur; lisanslı finansal danışmanlık, yatırım tavsiyesi, vergi veya hukuki danışmanlık sağlamaz.

## 1. Gizli Anahtar ve Ortam Değişkeni Yönetişimi
- Tüm LLM API anahtarları (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`), `SUPABASE_SECRET_KEY`, `LOCAL_JWT_SECRET` ve `API_INTERNAL_SECRET` **yalnızca sunucu ortamında** tutulur.
- Frontend (`apps/web`) içerisinde `NEXT_PUBLIC_` ön ekiyle hiçbir gizli anahtar tanımlanmaz ve LLM sağlayıcılarına tarayıcıdan doğrudan istek atılmaz.
- `.env` ve `.env.local` dosyaları `.gitignore` ile engellenir; CI pipeline'ı `NEXT_PUBLIC_` sızıntı kontrolü ve `.gitleaks.toml` kurallarıyla gizli bilgi taraması yapar.
- **Anahtar Rotasyon Prosedürü:** `API_INTERNAL_SECRET` ve `API_INTERNAL_SECRET_PREVIOUS` çift anahtar penceresiyle kesintisiz rotasyon desteklenir; sızıntı şüphesinde anahtar derhâl iptal edilir ve `audit_events` tablosuna anahtar içeriği olmadan kayıt düşülür.

## 2. Kimlik Doğrulama, Yetkilendirme ve RLS
- İstemciden gelen `user_id` hiçbir zaman otorite olarak kabul edilmez (`extra="forbid"` Pydantic şemaları ile reddedilir).
- Tüm korumalı API uç noktaları `Authorization: Bearer <jwt>` doğrular; çapraz kullanıcı kaynak erişimleri (IDOR) `404 RESOURCE_NOT_FOUND` döndürür (UUID keşfi engellenir).
- Supabase PostgreSQL'deki 14 kullanıcı tablosunun tamamında `ENABLE` ve `FORCE ROW LEVEL SECURITY` etkindir; `analysis_results`, `agent_runs` ve `recommendations` alt tablolarında bileşik yabancı anahtar `(job_id, user_id)` ile çapraz kiracı yazma DB seviyesinde engellenir.

## 3. Prompt Injection, CSV ve PDF Güvenliği
- Kullanıcı serbest metni `<untrusted_user_input>` sınırlarıyla sarılır, LLM çağrısı öncesinde TCKN, IBAN, kredi kartı numarası ve e-posta kalıpları deterministik `app/security/pii.py` filtresiyle maskelenir.
- Tüm finansal toplam, oran ve bütçe sapmaları LLM yerine deterministik `Finance Engine` tarafından `int` minor unit (kuruş) ve `Decimal` ile hesaplanır.
- CSV içe aktarmada dosya boyutu, satır sayısı, magic-byte/metin doğrulaması ve `=`, `+`, `-`, `@`, `\t`, `\r` ile başlayan formül hücrelerinin nötralizasyonu uygulanır. Kullanıcı açık onayı olmadan hiçbir CSV satırı veritabanına yazılmaz.
- PDF raporları private depolamada saklanır, yalnızca sahiplik doğrulaması geçen kullanıcıya kısa ömürlü indirme token'ı / imzalı URL ile sunulur ve zorunlu finansal uyarı metnini içerir.

## 4. KVKK (6698 Sayılı Kanun) Teknik Hazırlığı
- **Açık Rıza ve Aydınlatma:** `user_consents` tablosunda aydınlatma ve AI işleme onayları sürümlü ve geri çekilebilir şekilde saklanır.
- **Veri Minimizasyonu:** Extraction tamamlandığında ham `raw_text` durumdan temizlenir; loglarda ve hata yanıtlarında kişisel veri, stack trace veya gizli anahtar bulunmaz.
- **Veri Dışa Aktarma ve Silme Hakkı:** Kullanıcı Ayarlar ekranından tüm verilerini JSON/CSV olarak dışa aktarabilir (`/api/v1/privacy/export`) veya hesabını ve tüm ilişkili kayıt/rapor dosyalarını kalıcı olarak silebilir (`/api/v1/privacy/account`).
- **Hukuki Uyarı:** Platform Türkiye'de gerçek kullanıcılara açılmadan önce yurt dışına veri aktarımı ve aydınlatma/rıza metinleri için uzman KVKK hukuk danışmanı incelemesi yapılmalıdır.
