"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Lock,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { DisclaimerBanner } from "@/components/finance/Badges";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiFetch, getErrorMessage } from "@/lib/api";
import { CURRENCIES, EXAMPLE_SCENARIOS, PIPELINE_STEPS } from "@/lib/constants";
import type { SupportedCurrency } from "@/lib/money";
import { getCurrentMonthPeriod } from "@/lib/utils";

const MAX_CHARS = 10000;

export default function AssistantPage() {
  const router = useRouter();
  const initialPeriod = React.useMemo(() => getCurrentMonthPeriod(), []);

  const [text, setText] = React.useState("");
  const [periodStart, setPeriodStart] = React.useState(initialPeriod.start);
  const [periodEnd, setPeriodEnd] = React.useState(initialPeriod.end);
  const [currency, setCurrency] = React.useState<SupportedCurrency>("TRY");
  const [consentChecked, setConsentChecked] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const charCount = text.length;
  const isOverLimit = charCount > MAX_CHARS;
  const canSubmit =
    text.trim().length >= 10 &&
    !isOverLimit &&
    consentChecked &&
    Boolean(periodStart) &&
    Boolean(periodEnd) &&
    periodStart <= periodEnd;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    if (text.trim().length < 10) {
      setError("Lütfen analiz için en az 10 karakterlik bir finansal açıklama girin.");
      return;
    }
    if (isOverLimit) {
      setError(`Metin en fazla ${MAX_CHARS.toLocaleString("tr-TR")} karakter olabilir.`);
      return;
    }
    if (periodStart > periodEnd) {
      setError("Dönem başlangıç tarihi bitiş tarihinden büyük olamaz.");
      return;
    }
    if (!consentChecked) {
      setError("Analizi başlatmak için veri işleme ve gizlilik onay kutusunu işaretleyin.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await apiFetch<{ job_id: string }>("/api/v1/analysis", {
        method: "POST",
        body: JSON.stringify({
          input_text: text.trim(),
          input_mode: "combined",
          period_start: periodStart,
          period_end: periodEnd,
          currency,
          include_existing_transactions: true,
        }),
      });
      if (!response.job_id) {
        throw new Error("Analiz iş kimliği alınamadı.");
      }
      router.push(`/analysis/${response.job_id}`);
    } catch (err) {
      setError(getErrorMessage(err));
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">
          AI Finans Asistanı
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Gelir, gider, kredi ödemesi ve tasarruf hedeflerinizi doğal Türkçe yazın;
          çok ajanlı sistem deterministik matematikle analiz etsin.
        </p>
      </div>

      {/* Example Scenarios */}
      <section aria-label="Örnek senaryolar" className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {EXAMPLE_SCENARIOS.map((scenario) => (
          <button
            key={scenario.id}
            type="button"
            onClick={() => {
              setText(scenario.text);
              setError(null);
            }}
            className="text-left rounded-xl border border-[#E2E8F0] bg-white p-4 hover:border-[#1D4ED8] hover:bg-blue-50/40 transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-[#1D4ED8]">
                Örnek Senaryo
              </span>
              <Sparkles className="h-3.5 w-3.5 text-[#1D4ED8]" aria-hidden="true" />
            </div>
            <p className="mt-1 text-sm font-semibold text-[#0F2342]">
              {scenario.title}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">{scenario.subtitle}</p>
          </button>
        ))}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Form Card */}
        <Card className="lg:col-span-8">
          <CardHeader>
            <CardTitle>Doğal Dil Finansal Metin Girişi</CardTitle>
            <CardDescription>
              Ayıklanan işlemler onayınız olmadan defterinize kaydedilmez.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-5" noValidate>
              {error ? <Alert variant="danger">{error}</Alert> : null}

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <label
                    htmlFor="analysis-text"
                    className="block text-sm font-medium text-slate-800"
                  >
                    Gelir, gider ve hedefleriniz
                  </label>
                  <span
                    className={`text-xs tabular-nums ${
                      isOverLimit ? "font-semibold text-[#B91C1C]" : "text-slate-500"
                    }`}
                  >
                    {charCount.toLocaleString("tr-TR")} /{" "}
                    {MAX_CHARS.toLocaleString("tr-TR")}
                  </span>
                </div>
                <Textarea
                  id="analysis-text"
                  rows={8}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  error={isOverLimit}
                  placeholder="Örn: Aylık net gelirim 52.000 TL. Kiraya 15.000 TL, markete 6.500 TL, ulaşıma 2.000 TL harcadım. 3 ayda 20.000 TL biriktirmek istiyorum."
                  className="min-h-[180px] leading-relaxed"
                />
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <label
                    htmlFor="period-start"
                    className="block text-sm font-medium text-slate-800"
                  >
                    Dönem Başlangıcı
                  </label>
                  <Input
                    id="period-start"
                    type="date"
                    value={periodStart}
                    onChange={(e) => setPeriodStart(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="period-end"
                    className="block text-sm font-medium text-slate-800"
                  >
                    Dönem Bitişi
                  </label>
                  <Input
                    id="period-end"
                    type="date"
                    value={periodEnd}
                    onChange={(e) => setPeriodEnd(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="currency"
                    className="block text-sm font-medium text-slate-800"
                  >
                    Para Birimi
                  </label>
                  <Select
                    id="currency"
                    value={currency}
                    onChange={(e) => setCurrency(e.target.value as SupportedCurrency)}
                  >
                    {CURRENCIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>

              {/* KVKK Reminder & Explicit Consent */}
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 space-y-3">
                <div className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-700">
                  <Lock
                    className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]"
                    aria-hidden="true"
                  />
                  <div>
                    <p className="font-semibold text-slate-900">
                      KVKK Veri Minimizasyonu Hatırlatması
                    </p>
                    <p className="mt-0.5">
                      Metninizde TCKN, IBAN, kart/hesap numarası, şifre veya tam adres
                      gibi hassas kişisel veriler paylaşmayın. İşlem öncesinde otomatik
                      kişisel veri maskeleme uygulanır.
                    </p>
                  </div>
                </div>

                <label className="flex items-start gap-2.5 text-xs font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={consentChecked}
                    onChange={(e) => setConsentChecked(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#1D4ED8] focus:ring-[#1D4ED8]"
                  />
                  <span>
                    Girdiğim finansal metnin yalnızca bu analiz iş akışında işlenmesine
                    açık rıza veriyorum.
                  </span>
                </label>
              </div>

              <div className="flex items-center justify-end gap-3">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setText("")}
                  disabled={!text || submitting}
                >
                  Temizle
                </Button>
                <Button
                  type="submit"
                  variant="accent"
                  size="lg"
                  loading={submitting}
                  disabled={!canSubmit && !submitting}
                >
                  Analizi Başlat
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Pipeline Overview */}
        <Card className="lg:col-span-4 h-fit">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
              Analiz İş Akışı
            </CardTitle>
            <CardDescription>
              Her istek bu 8 doğrulanmış adımdan geçer.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ol className="space-y-3">
              {PIPELINE_STEPS.map((step, index) => (
                <li key={step.key} className="flex items-start gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#0F2342] text-[11px] font-semibold text-white tabular-nums">
                    {index + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-[#0F2342]">{step.label}</p>
                    <p className="text-xs leading-relaxed text-slate-500">
                      {step.description}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      </div>

      <DisclaimerBanner compact />
    </div>
  );
}
