import type { SupportedCurrency } from "@/lib/money";
import type { TransactionType } from "@/lib/types";

export const FINANCIAL_DISCLAIMER =
  "Bu çıktı finansal farkındalık ve eğitim amaçlıdır; profesyonel finansal danışmanlık değildir.";

export const CURRENCIES: Array<{ value: SupportedCurrency; label: string }> = [
  { value: "TRY", label: "TRY — Türk Lirası (TL)" },
  { value: "USD", label: "USD — Amerikan Doları" },
  { value: "EUR", label: "EUR — Euro" },
];

export const TRANSACTION_TYPE_LABELS: Record<TransactionType, string> = {
  income: "Gelir",
  expense: "Gider",
  debt_payment: "Borç / Kredi Ödemesi",
  saving: "Tasarruf / Birikim",
};

export const DEFAULT_CATEGORIES: Array<{
  slug: string;
  name: string;
  kind: "income" | "expense" | "debt_payment" | "saving";
}> = [
  { slug: "maas", name: "Maaş", kind: "income" },
  { slug: "ek_gelir", name: "Ek Gelir / Serbest", kind: "income" },
  { slug: "konut_kira", name: "Konut / Kira", kind: "expense" },
  { slug: "faturalar", name: "Faturalar", kind: "expense" },
  { slug: "market_gida", name: "Market / Gıda", kind: "expense" },
  { slug: "restoran_yemek", name: "Restoran / Dışarıda Yemek", kind: "expense" },
  { slug: "ulasim", name: "Ulaşım", kind: "expense" },
  { slug: "saglik", name: "Sağlık", kind: "expense" },
  { slug: "egitim", name: "Eğitim", kind: "expense" },
  { slug: "cocuk_aile", name: "Çocuk / Aile", kind: "expense" },
  { slug: "giyim_bakim", name: "Giyim & Bakım", kind: "expense" },
  { slug: "eglence", name: "Eğlence & Hobi", kind: "expense" },
  { slug: "abonelikler", name: "Abonelikler", kind: "expense" },
  { slug: "vergi_resmi", name: "Vergi / Resmi Ödemeler", kind: "expense" },
  { slug: "borc_kredi", name: "Borç / Kredi Ödemesi", kind: "debt_payment" },
  { slug: "tasarruf", name: "Tasarruf / Birikim", kind: "saving" },
  { slug: "diger", name: "Diğer", kind: "expense" },
];

export function getCategoryLabel(slug: string | null | undefined): string {
  if (!slug) return "Kategorisiz";
  const found = DEFAULT_CATEGORIES.find((c) => c.slug === slug);
  return found ? found.name : slug;
}

export const PIPELINE_STEPS: Array<{ key: string; label: string; description: string }> = [
  {
    key: "extraction",
    label: "Çıkarım",
    description: "Metindeki gelir, gider, borç ve hedefler ayıklanır.",
  },
  {
    key: "categorization",
    label: "Kategorileme",
    description: "İşlemler 15 standart kategoriye sınıflandırılır.",
  },
  {
    key: "finance_engine",
    label: "Finans Motoru",
    description: "Toplamlar ve oranlar deterministik kuruş matematiğiyle hesaplanır.",
  },
  {
    key: "analysis",
    label: "Analiz",
    description: "Nakit akışı ve bütçe dağılımı yorumlanır.",
  },
  {
    key: "risk",
    label: "Risk Kontrolü",
    description: "Yüksek yoğunlaşma ve anomali kalemleri işaretlenir.",
  },
  {
    key: "savings",
    label: "Tasarruf Koçu",
    description: "Hedef odaklı ve ölçülebilir tasarruf senaryoları üretilir.",
  },
  {
    key: "critic",
    label: "Kalite Kontrol",
    description: "Sayısal tutarlılık ve kanıt bağları doğrulanır.",
  },
  {
    key: "report",
    label: "Rapor",
    description: "Yönetici özeti ve PDF rapor çıktısı hazırlanır.",
  },
];

export const EXAMPLE_SCENARIOS: Array<{
  id: string;
  title: string;
  subtitle: string;
  text: string;
}> = [
  {
    id: "standard",
    title: "Standart Aylık Bütçe & Hedef",
    subtitle: "Gelir, kira, market, kredi ve 3 aylık hedef",
    text: "Aylık net gelirim 52.000 TL. Kiraya 15.000 TL, markete 6.500 TL, ulaşıma 2.000 TL, dışarıda yemeğe 3.000 TL harcadım. Kredi taksidim 5.000 TL. İki aboneliğe toplam 450 TL ödüyorum. Önümüzdeki üç ay içinde 20.000 TL biriktirmek istiyorum.",
  },
  {
    id: "clarification",
    title: "Belirsiz / Eksik Tutar Senaryosu",
    subtitle: "İnsan-döngüsü netleştirme sorusunu test et",
    text: "Bu ay maaşım yattı ama ek gelirimle birlikte ne kadar kaldığını bilmiyorum. Kirayı ve faturaları ödedim, markete epey harcadım. Dışarıda yemeğe 4.200 TL gitti. 15.000 TL tatil fonu yapmak istiyorum.",
  },
  {
    id: "overspend",
    title: "Bütçe Aşımı & Abonelik Analizi",
    subtitle: "Yüksek dışarıda yemek ve çoklu abonelik",
    text: "Aylık gelirim 40.000 TL. Ev kirası 18.500 TL, faturalar 2.400 TL, market 7.800 TL, dışarıda yemek 6.200 TL, taksi ve ulaşım 3.100 TL. Streaming ve uygulama aboneliklerime toplam 1.650 TL ödüyorum. Kredi kartı asgari ödemem 4.500 TL.",
  },
];

export const TIMEZONES: Array<{ value: string; label: string }> = [
  { value: "Europe/Istanbul", label: "İstanbul (TRT / UTC+3)" },
  { value: "Europe/Berlin", label: "Berlin (CET / UTC+1)" },
  { value: "Europe/London", label: "Londra (GMT / UTC+0)" },
  { value: "UTC", label: "UTC" },
];

export const CHART_COLORS = [
  "#0F2342",
  "#1D4ED8",
  "#0F766E",
  "#B45309",
  "#475569",
  "#2563EB",
  "#0D9488",
  "#B91C1C",
];
