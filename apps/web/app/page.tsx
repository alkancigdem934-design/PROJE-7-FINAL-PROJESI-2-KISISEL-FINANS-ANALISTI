import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  Calculator,
  CheckCircle2,
  FileText,
  Lock,
  PiggyBank,
  ShieldCheck,
  Sparkles,
  Upload,
  UserCheck,
} from "lucide-react";
import {
  AiDisclosureBadge,
  DeterministicBadge,
  DisclaimerBanner,
} from "@/components/finance/Badges";
import { PIPELINE_STEPS } from "@/lib/constants";

const FEATURES = [
  {
    icon: Sparkles,
    title: "Doğal Dil Girişi & Çıkarım",
    description:
      "Gelir, gider, kredi taksidi ve tasarruf hedeflerinizi düz Türkçe yazın; sistem yapılandırılmış işlem taslaklarını ayıklasın.",
  },
  {
    icon: Calculator,
    title: "Deterministik Finans Motoru",
    description:
      "LLM hiçbir zaman toplama, çıkarma veya oran hesabı yapmaz. Tüm hesaplamalar tamsayı kuruş ve Decimal aritmetiğiyle doğrulanır.",
  },
  {
    icon: UserCheck,
    title: "İnsan-Döngüsü Onay Kapıları",
    description:
      "Eksik veya belirsiz tutarlarda sistem soru sorar; ayıklanan işlemler ve CSV satırları sizin onayınız olmadan kaydedilmez.",
  },
  {
    icon: Upload,
    title: "Güvenli CSV İçe Aktarma",
    description:
      "4 adımlı sihirbazla sütun eşleştirin, Türkçe/İngilizce sayı biçimlerini doğrulayın; formül enjeksiyonu ve mükerrer kayıtlar işaretlensin.",
  },
  {
    icon: BarChart3,
    title: "Erişilebilir Grafikler & Bütçe",
    description:
      "Gelir-gider zaman serisi, kategori dağılımı ve bütçe-gerçekleşen karşılaştırmalarını grafik veya erişilebilir tablo olarak inceleyin.",
  },
  {
    icon: FileText,
    title: "Türkçe PDF Raporlama",
    description:
      "Dönem bazlı finansal özet, risk değerlendirmesi ve tasarruf planını tek tıkla indirilebilir PDF raporuna dönüştürün.",
  },
];

const STEPS = [
  {
    number: "01",
    title: "Gelir & Giderlerinizi Aktarın",
    description:
      "Serbest Türkçe metin yazın, manuel işlem ekleyin veya banka ekstrenizi CSV sihirbazıyla güvenle önizleyip onaylayın.",
  },
  {
    number: "02",
    title: "Çok Ajanlı Analiz & Doğrulama",
    description:
      "Çıkarım, kategorileme, deterministik finans motoru, risk analizi, tasarruf koçu ve kalite kontrol adımları şeffaf biçimde çalışır.",
  },
  {
    number: "03",
    title: "Önerileri İnceleyin & Rapor Alın",
    description:
      "Kanıta dayalı içgörüleri değerlendirin, tasarruf önerilerini kabul edin veya erteleyin ve dönemsel PDF raporunuzu indirin.",
  },
];

const FAQS = [
  {
    q: "Bu platform gerçekten ücretsiz mi?",
    a: "Evet. Eğitim projesi olarak %100 ücretsiz çalışacak şekilde tasarlanmıştır. Harici API anahtarı veya ücretli abonelik olmadan lokal ücretsiz modda (yerel veritabanı + deterministik Türkçe NLP motoru) tüm özellikler kullanılabilir.",
  },
  {
    q: "Banka hesabıma bağlanıyor veya otomatik işlem yapıyor mu?",
    a: "Hayır. MVP kapsamında hiçbir banka bağlantısı kurulmaz, ödeme veya para transferi yapılmaz ve sizin adınıza finansal işlem gerçekleştirilmez.",
  },
  {
    q: "Matematiksel hesaplamaları yapay zekâ mı yapıyor?",
    a: "Hayır. Toplam gelir, gider, borç ödemesi, net nakit akışı, tasarruf oranı ve bütçe sapmaları yalnızca deterministik Python Finans Motoru tarafından kuruş (integer minor unit) ve Decimal ile hesaplanır.",
  },
  {
    q: "Çıktılar yatırım veya finansal danışmanlık yerine geçer mi?",
    a: "Hayır. Tüm analiz ve öneriler finansal farkındalık ve eğitim amaçlıdır; profesyonel finansal danışmanlık değildir.",
  },
  {
    q: "Verilerim ve gizliliğim nasıl korunuyor?",
    a: "Analiz öncesinde açık rıza alınır, TCKN/IBAN/kart numarası gibi kişisel veriler maskelenir, oturum anahtarları HttpOnly çerezlerde saklanır ve ayarlar sayfasından verilerinizi JSON olarak dışa aktarabilir veya hesabınızı kalıcı olarak silebilirsiniz.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Header */}
      <header className="sticky top-0 z-30 border-b border-[#E2E8F0] bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0F2342] text-xs font-bold text-white">
              AF
            </span>
            <span className="text-sm font-bold tracking-tight text-[#0F2342]">
              AI Finance Agent
            </span>
          </Link>

          <nav aria-label="Sayfa bölümleri" className="hidden md:flex items-center gap-6 text-sm text-slate-600">
            <a href="#nasil-calisir" className="hover:text-[#0F2342] transition-colors">
              Nasıl Çalışır
            </a>
            <a href="#ozellikler" className="hover:text-[#0F2342] transition-colors">
              Özellikler
            </a>
            <a href="#mimari" className="hover:text-[#0F2342] transition-colors">
              Mimari &amp; Güven
            </a>
            <a href="#sss" className="hover:text-[#0F2342] transition-colors">
              SSS
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <Link
              href="/login"
              className="inline-flex h-9 items-center rounded-lg border border-[#E2E8F0] bg-white px-3.5 text-sm font-medium text-slate-800 hover:bg-slate-50 transition-colors"
            >
              Giriş Yap
            </Link>
            <Link
              href="/register"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#0F2342] px-3.5 text-sm font-medium text-white hover:bg-[#17325C] transition-colors"
            >
              Ücretsiz Başla
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="relative overflow-hidden border-b border-[#E2E8F0] bg-white">
          <div className="mx-auto grid max-w-7xl grid-cols-1 gap-12 px-4 py-16 sm:px-6 lg:grid-cols-12 lg:items-center lg:px-8 lg:py-24">
            <div className="lg:col-span-7 space-y-6">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-xs font-medium text-[#0F766E]">
                  <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  %100 Ücretsiz Eğitim Projesi · Lokal &amp; Güvenli Mod
                </span>
              </div>

              <h1 className="text-3xl font-bold tracking-tight text-[#0F2342] sm:text-5xl sm:leading-[1.12]">
                Harcamalarınızı sadece kaydetmeyin;{" "}
                <span className="text-[#1D4ED8]">doğrulanmış matematikle</span>{" "}
                analiz edin.
              </h1>

              <p className="max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg">
                Doğal dilde yazdığınız gelir, gider, borç ve hedefleri çok ajanlı
                iş akışıyla ayrıştıran; tüm toplam ve oranları sıfır float hatasıyla
                deterministik kodda hesaplayan Türkçe kişisel finans farkındalık platformu.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link
                  href="/register"
                  className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#0F2342] px-6 text-sm font-semibold text-white hover:bg-[#17325C] shadow-sm transition-colors"
                >
                  Ücretsiz Başla
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link
                  href="/login"
                  className="inline-flex h-11 items-center gap-2 rounded-lg border border-[#CBD5E1] bg-white px-6 text-sm font-semibold text-[#0F2342] hover:bg-slate-50 transition-colors"
                >
                  Giriş Yap
                </Link>
              </div>

              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-2 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
                  Banka bağlantısı gerekmez
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
                  Kredi kartı veya ücretli API yok
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
                  KVKK odaklı veri minimizasyonu
                </span>
              </div>
            </div>

            {/* Synthetic Preview Card */}
            <div className="lg:col-span-5">
              <div className="rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-5 shadow-[0_12px_36px_rgba(15,35,66,0.08)]">
                <div className="flex items-center justify-between gap-2 pb-4 border-b border-[#E2E8F0]">
                  <div>
                    <p className="text-xs font-medium text-slate-500">
                      Örnek Analiz Özeti (Sentetik Veri)
                    </p>
                    <p className="text-sm font-semibold text-[#0F2342]">Aralık 2026</p>
                  </div>
                  <DeterministicBadge />
                </div>

                <div className="grid grid-cols-2 gap-3 py-4 tabular-nums">
                  <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
                    <p className="text-xs text-slate-500">Aylık Gelir</p>
                    <p className="mt-1 text-lg font-bold text-[#0F766E]">52.000,00 TL</p>
                  </div>
                  <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
                    <p className="text-xs text-slate-500">Toplam Çıkış</p>
                    <p className="mt-1 text-lg font-bold text-[#0F2342]">31.950,00 TL</p>
                  </div>
                  <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
                    <p className="text-xs text-slate-500">Net Nakit Akışı</p>
                    <p className="mt-1 text-lg font-bold text-[#1D4ED8]">20.050,00 TL</p>
                  </div>
                  <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
                    <p className="text-xs text-slate-500">Tasarruf Oranı</p>
                    <p className="mt-1 text-lg font-bold text-[#0F766E]">%38,56</p>
                  </div>
                </div>

                <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#0F2342]">
                      3 Aylık Hedef: 20.000,00 TL
                    </span>
                    <AiDisclosureBadge />
                  </div>
                  <p className="text-xs leading-relaxed text-slate-700">
                    Mevcut net akışla hedefiniz için gereken aylık 6.666,67 TL birikim
                    rahatlıkla karşılanabilir. Dışarıda yemek ve abonelik kalemleri
                    ekstra tasarruf alanı sunuyor.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section id="nasil-calisir" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-wider text-[#1D4ED8]">
              Nasıl Çalışır?
            </p>
            <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#0F2342] sm:text-3xl">
              Üç kontrollü adımda şeffaf finansal farkındalık
            </h2>
          </div>
          <div className="mt-10 grid grid-cols-1 gap-6 md:grid-cols-3">
            {STEPS.map((step) => (
              <div
                key={step.number}
                className="rounded-xl border border-[#E2E8F0] bg-white p-6 shadow-[0_1px_2px_rgba(15,35,66,0.04)]"
              >
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-[#0F2342] text-sm font-bold text-white tabular-nums">
                  {step.number}
                </span>
                <h3 className="mt-4 text-base font-semibold text-[#0F2342]">
                  {step.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">
                  {step.description}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* 6 Features */}
        <section id="ozellikler" className="border-y border-[#E2E8F0] bg-white">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
            <div className="max-w-2xl">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#1D4ED8]">
                Özellikler
              </p>
              <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#0F2342] sm:text-3xl">
                Bir chatbot değil; uçtan uca kişisel finans analiz sistemi
              </h2>
            </div>
            <div className="mt-10 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map((feature) => {
                const Icon = feature.icon;
                return (
                  <div
                    key={feature.title}
                    className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-6"
                  >
                    <div className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-[#1D4ED8] border border-blue-100">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <h3 className="mt-4 text-base font-semibold text-[#0F2342]">
                      {feature.title}
                    </h3>
                    <p className="mt-2 text-sm leading-relaxed text-slate-600">
                      {feature.description}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Multi-Agent & Deterministic Trust Section */}
        <section id="mimari" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="rounded-2xl bg-[#0F2342] px-6 py-12 text-white sm:px-10">
            <div className="max-w-3xl">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-teal-200">
                <PiggyBank className="h-3.5 w-3.5" aria-hidden="true" />
                Çok Ajanlı Mimari &amp; Deterministik Matematik
              </span>
              <h2 className="mt-4 text-2xl font-bold tracking-tight sm:text-3xl">
                Yapay zekâ metni anlar; finans motoru sayıları doğrular
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-slate-200 sm:text-base">
                Her analiz işi sekiz izlenebilir adımdan geçer. Kalite kontrol
                (Critic) adımı, üretilen yorumlardaki tutarların yalnızca deterministik
                hesaplama çıktılarına dayandığını denetler.
              </p>
            </div>

            <div className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {PIPELINE_STEPS.map((step, index) => (
                <div
                  key={step.key}
                  className="rounded-xl border border-white/12 bg-white/6 p-4"
                >
                  <p className="text-xs font-semibold text-teal-300 tabular-nums">
                    Adım {index + 1}
                  </p>
                  <p className="mt-1 text-sm font-semibold text-white">{step.label}</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-300">
                    {step.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Security & KVKK Summary */}
        <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-6">
              <Lock className="h-5 w-5 text-[#0F2342]" aria-hidden="true" />
              <h3 className="mt-3 text-base font-semibold text-[#0F2342]">
                Sıfır İstemci Sırrı &amp; HttpOnly Oturum
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                API anahtarları veya servis sırları tarayıcıya asla gönderilmez.
                Oturum belirteçleri güvenli HttpOnly çerezlerde ve sunucu BFF
                katmanında yönetilir.
              </p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-6">
              <ShieldCheck className="h-5 w-5 text-[#0F766E]" aria-hidden="true" />
              <h3 className="mt-3 text-base font-semibold text-[#0F2342]">
                KVKK Veri Minimizasyonu &amp; Açık Rıza
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                AI analizi öncesinde açık rıza alınır; TCKN, IBAN ve kart bilgileri
                gibi hassas alanların paylaşılmaması hatırlatılır ve maskeleme uygulanır.
              </p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-6">
              <UserCheck className="h-5 w-5 text-[#1D4ED8]" aria-hidden="true" />
              <h3 className="mt-3 text-base font-semibold text-[#0F2342]">
                Dışa Aktarma &amp; Kalıcı Silme Hakkı
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                Ayarlar ekranından tüm işlemlerinizi, bütçelerinizi ve analiz
                geçmişinizi JSON olarak indirebilir veya hesabınızı onaylayarak kalıcı
                silebilirsiniz.
              </p>
            </div>
          </div>
        </section>

        {/* FAQ */}
        <section id="sss" className="border-t border-[#E2E8F0] bg-white">
          <div className="mx-auto max-w-4xl px-4 py-16 sm:px-6 lg:px-8">
            <h2 className="text-center text-2xl font-bold tracking-tight text-[#0F2342] sm:text-3xl">
              Sıkça Sorulan Sorular
            </h2>
            <div className="mt-8 space-y-3">
              {FAQS.map((item) => (
                <details
                  key={item.q}
                  className="group rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-5"
                >
                  <summary className="cursor-pointer list-none font-semibold text-[#0F2342] flex items-center justify-between gap-4 text-sm sm:text-base">
                    <span>{item.q}</span>
                    <span className="text-slate-400 transition-transform group-open:rotate-45 text-lg leading-none">
                      +
                    </span>
                  </summary>
                  <p className="mt-3 text-sm leading-relaxed text-slate-600">{item.a}</p>
                </details>
              ))}
            </div>

            <div className="mt-10">
              <DisclaimerBanner />
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-[#E2E8F0] bg-[#0F2342] text-slate-300">
        <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 py-10 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <div>
            <p className="text-sm font-semibold text-white">AI Finance Agent</p>
            <p className="mt-1 text-xs text-slate-400">
              Finansal farkındalık ve eğitim amaçlı çok ajanlı analiz platformu.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <Link href="/login" className="hover:text-white transition-colors">
              Giriş Yap
            </Link>
            <Link
              href="/register"
              className="rounded-lg bg-[#1D4ED8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1E40AF] transition-colors"
            >
              Ücretsiz Hesap Oluştur
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
