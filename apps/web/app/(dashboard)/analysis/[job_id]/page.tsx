"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Clock,
  Download,
  Loader2,
  Save,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { CategoryBreakdownChart } from "@/components/charts/DashboardCharts";
import {
  AiDisclosureBadge,
  AnalysisStatusBadge,
  DeterministicBadge,
  DisclaimerBanner,
  RiskBadge,
} from "@/components/finance/Badges";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, getErrorMessage } from "@/lib/api";
import {
  FINANCIAL_DISCLAIMER,
  getCategoryLabel,
  PIPELINE_STEPS,
  TRANSACTION_TYPE_LABELS,
} from "@/lib/constants";
import {
  formatDateTr,
  formatMoneyMinor,
  formatPercent,
  type SupportedCurrency,
} from "@/lib/money";
import type {
  AnalysisJobDetail,
  CategoryBreakdownItem,
  ClarificationQuestion,
  ExtractedTransactionDraft,
  RecommendationStatus,
  RiskFinding,
  RiskSeverity,
  TransactionType,
} from "@/lib/types";
import { getTodayIsoDate } from "@/lib/utils";

function normalizeQuestions(raw: Array<Record<string, unknown>>): ClarificationQuestion[] {
  return raw.map((q, idx) => ({
    id: String(q.id ?? q.field ?? `q_${idx + 1}`),
    field: typeof q.field === "string" ? q.field : undefined,
    question: String(q.question ?? q.question_tr ?? q.prompt ?? "Ek bilgi girin:"),
    hint: typeof q.hint === "string" ? q.hint : null,
    required: q.required !== false,
  }));
}

function normalizeExtractions(
  raw: Array<Record<string, unknown>>,
  fallbackCurrency: SupportedCurrency,
): ExtractedTransactionDraft[] {
  const today = getTodayIsoDate();
  const validTypes = new Set<TransactionType>(["income", "expense", "debt_payment", "saving"]);
  return raw
    .map((item, idx) => {
      const amt = item.amount_minor;
      const t = String(item.type ?? "expense");
      const txType: TransactionType = validTypes.has(t as TransactionType)
        ? (t as TransactionType)
        : "expense";
      const curr = String(item.currency ?? fallbackCurrency).toUpperCase();
      const safeCurr: SupportedCurrency =
        curr === "USD" || curr === "EUR" ? curr : "TRY";
      return {
        id: typeof item.id === "string" ? item.id : undefined,
        temp_id: `ext-${idx}`,
        type: txType,
        amount_minor: typeof amt === "number" && Number.isInteger(amt) ? amt : 0,
        currency: safeCurr,
        category_slug: String(item.category_slug ?? "diger"),
        description: String(item.description ?? "AI Çıkarımlı İşlem"),
        occurred_on: String(item.occurred_on ?? item.occurred_date ?? today).slice(0, 10),
        needs_review: Boolean(item.needs_review ?? item.ambiguous),
      };
    })
    .filter((item) => item.amount_minor > 0);
}

function normalizeRisks(raw: unknown[] | undefined): RiskFinding[] {
  if (!raw) return [];
  return raw.map((entry, idx) => {
    const obj = (typeof entry === "object" && entry !== null
      ? entry
      : { title: "Dikkat", description: String(entry) }) as Record<string, unknown>;
    const sev = String(obj.severity ?? "info").toLowerCase();
    const safeSev: RiskSeverity =
      sev === "high" || sev === "medium" || sev === "low" ? sev : "info";
    return {
      id: typeof obj.id === "string" ? obj.id : `risk-${idx}`,
      title: String(obj.title ?? obj.title_tr ?? "Dikkat Noktası"),
      description: String(obj.description ?? obj.description_tr ?? obj.detail_tr ?? ""),
      severity: safeSev,
      evidence:
        typeof obj.evidence === "string"
          ? obj.evidence
          : typeof obj.evidence_tr === "string"
            ? obj.evidence_tr
            : null,
      metric_id: typeof obj.metric_id === "string" ? obj.metric_id : null,
    };
  });
}

function getNum(obj: Record<string, unknown> | undefined, key: string): number {
  const val = obj?.[key];
  return typeof val === "number" && Number.isFinite(val) ? val : 0;
}

export default function AnalysisDetailPage() {
  const params = useParams<{ job_id: string }>();
  const jobId = params.job_id;

  const [job, setJob] = React.useState<AnalysisJobDetail | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [answers, setAnswers] = React.useState<Record<string, string>>({});
  const [submittingClarification, setSubmittingClarification] = React.useState(false);

  const [selectedTxKeys, setSelectedTxKeys] = React.useState<Set<string>>(new Set());
  const [committing, setCommitting] = React.useState(false);
  const [committedSuccess, setCommittedSuccess] = React.useState(false);

  const [updatingRecId, setUpdatingRecId] = React.useState<string | null>(null);
  const [generatingPdf, setGeneratingPdf] = React.useState(false);
  const [cancelling, setCancelling] = React.useState(false);

  const pollAttemptRef = React.useRef(0);

  const fetchJob = React.useCallback(async () => {
    try {
      const data = await apiFetch<AnalysisJobDetail>(`/api/v1/analysis/${jobId}`);
      setJob(data);
      setError(null);
      return data;
    } catch (err) {
      setError(getErrorMessage(err));
      return null;
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  React.useEffect(() => {
    let active = true;
    apiFetch<AnalysisJobDetail>(`/api/v1/analysis/${jobId}`)
      .then((data) => {
        if (!active) return;
        setJob(data);
        setError(null);
        const drafts = normalizeExtractions(data.pending_extractions ?? [], data.currency);
        if (drafts.length > 0) {
          setSelectedTxKeys(new Set(drafts.map((tx) => tx.id || tx.temp_id || "")));
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(getErrorMessage(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [jobId]);

  // Bounded backoff polling (1.5s -> 5s, paused when tab hidden)
  React.useEffect(() => {
    if (!job || (job.status !== "queued" && job.status !== "running")) {
      pollAttemptRef.current = 0;
      return;
    }

    let timer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    const schedule = () => {
      const delay = Math.min(5000, 1500 + pollAttemptRef.current * 700);
      timer = setTimeout(async () => {
        if (cancelled) return;
        if (document.visibilityState === "hidden") {
          schedule();
          return;
        }
        pollAttemptRef.current += 1;
        const latest = await fetchJob();
        if (!cancelled && latest && (latest.status === "queued" || latest.status === "running")) {
          schedule();
        }
      }, delay);
    };

    schedule();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [job, fetchJob]);

  async function handleClarificationSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!job) return;
    setError(null);
    setNotice(null);
    setSubmittingClarification(true);
    try {
      await apiFetch(`/api/v1/analysis/${job.id}/clarifications`, {
        method: "POST",
        body: JSON.stringify({ answers }),
      });
      setAnswers({});
      setNotice("Yanıtlarınız işlendi; analiz güncelleniyor.");
      await fetchJob();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSubmittingClarification(false);
    }
  }

  async function handleCancelJob() {
    if (!job) return;
    setCancelling(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/analysis/${job.id}/cancel`, { method: "POST" });
      setNotice("Analiz iptal edildi.");
      await fetchJob();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setCancelling(false);
    }
  }

  async function handleCommitTransactions(drafts: ExtractedTransactionDraft[]) {
    if (!job) return;
    const selected = drafts.filter((tx) =>
      selectedTxKeys.has(tx.id || tx.temp_id || ""),
    );
    if (selected.length === 0) {
      setError("Kaydetmek için en az bir işlem seçmelisiniz.");
      return;
    }

    setCommitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/v1/analysis/${job.id}/commit`, {
        method: "POST",
        body: JSON.stringify({
          items: selected.map((tx) => ({
            type: tx.type,
            amount_minor: tx.amount_minor,
            currency: tx.currency,
            occurred_on: tx.occurred_on,
            description: tx.description,
            category_slug: tx.category_slug,
          })),
          approve_all_pending: false,
        }),
      });
      setCommittedSuccess(true);
      setNotice(`${selected.length} işlem onayınızla defterinize kaydedildi.`);
      await fetchJob();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setCommitting(false);
    }
  }

  async function handleRecommendationAction(
    recId: string,
    nextStatus: RecommendationStatus,
  ) {
    if (!job) return;
    setUpdatingRecId(recId);
    setError(null);
    try {
      await apiFetch(`/api/v1/analysis/${job.id}/recommendations/${recId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      setJob((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          recommendations: prev.recommendations.map((rec) =>
            rec.id === recId ? { ...rec, status: nextStatus } : rec,
          ),
        };
      });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setUpdatingRecId(null);
    }
  }

  async function handleGenerateAndDownloadPdf() {
    if (!job) return;
    setGeneratingPdf(true);
    setError(null);
    try {
      const report = await apiFetch<{ id: string }>("/api/v1/reports", {
        method: "POST",
        body: JSON.stringify({
          job_id: job.id,
          period_start: job.period_start ?? undefined,
          period_end: job.period_end ?? undefined,
          currency: job.currency,
          title_tr: `Finans Analiz Raporu (${job.period_start ?? "Dönem"})`,
        }),
      });
      const response = await fetch(`/api/v1/reports/${report.id}/download`, {
        credentials: "same-origin",
      });
      if (!response.ok) {
        throw new Error("PDF dosyası indirilemedi.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `ai-finance-rapor-${report.id.slice(0, 8)}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setNotice("PDF raporu oluşturuldu ve indirildi.");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setGeneratingPdf(false);
    }
  }

  function toggleTxKey(key: string) {
    setSelectedTxKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-24 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  if (!job) {
    return (
      <div className="space-y-4">
        <Link
          href="/analysis"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[#1D4ED8] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Analiz geçmişine dön
        </Link>
        <Alert variant="danger" title="Analiz bulunamadı">
          {error || "İstenen analiz kaydına ulaşılamadı."}
        </Alert>
      </div>
    );
  }

  const currency = job.currency ?? "TRY";
  const isFinished = job.status === "completed" || job.status === "needs_review";
  const completedAgents = new Set(
    job.agent_runs
      .filter((r) => r.status === "completed")
      .map((r) => r.agent_name.toLowerCase()),
  );
  const metrics = job.result?.metrics_json;
  const totalIncome = getNum(metrics, "total_income_minor");
  const totalOutflow = getNum(metrics, "total_outflow_minor");
  const netCashflow = getNum(metrics, "net_cashflow_minor");
  const savingsRate =
    typeof metrics?.savings_rate === "string" ? metrics.savings_rate : null;
  const categories = (
    Array.isArray(metrics?.category_breakdowns) ? metrics.category_breakdowns : []
  ) as CategoryBreakdownItem[];

  const drafts = normalizeExtractions(job.pending_extractions ?? [], currency);
  const questions = normalizeQuestions(job.clarification_questions ?? []);
  const risks = normalizeRisks(job.result?.risks_json);
  const criticStatus = job.result?.critic_status ?? "approved";
  const criticNotes = job.result?.critic_notes_json ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <Link
            href="/analysis"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-[#0F2342]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Analiz Geçmişi
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">
              Analiz Sonucu
            </h1>
            <AnalysisStatusBadge status={job.status} />
          </div>
          <p className="text-xs text-slate-500 tabular-nums">
            İş ID: {job.id}
            {job.period_start && job.period_end
              ? ` · Dönem: ${formatDateTr(job.period_start)} – ${formatDateTr(job.period_end)}`
              : ""}
            {job.provider_used ? ` · Sağlayıcı: ${job.provider_used}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {job.status === "queued" ||
          job.status === "running" ||
          job.status === "needs_input" ? (
            <Button
              variant="outline"
              size="sm"
              loading={cancelling}
              onClick={() => void handleCancelJob()}
            >
              <XCircle className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
              Analizi İptal Et
            </Button>
          ) : null}

          {isFinished ? (
            <Button
              variant="primary"
              loading={generatingPdf}
              onClick={() => void handleGenerateAndDownloadPdf()}
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              PDF Rapor Oluştur &amp; İndir
            </Button>
          ) : null}
        </div>
      </div>

      {error ? <Alert variant="danger">{error}</Alert> : null}
      {notice ? <Alert variant="success">{notice}</Alert> : null}

      {/* Visible 8-Step Pipeline Indicator */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Çok Ajanlı İşlem Adımları</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-8">
            {PIPELINE_STEPS.map((step, idx) => {
              const isDone =
                isFinished ||
                Array.from(completedAgents).some((name) => name.includes(step.key));
              const isCurrent =
                !isFinished &&
                (job.status === "needs_input" ? idx === 0 : job.status === "running" && idx === 0);

              return (
                <li
                  key={step.key}
                  className={`rounded-lg border px-2.5 py-2 text-center transition-colors ${
                    isDone
                      ? "border-teal-200 bg-teal-50 text-[#0F766E]"
                      : isCurrent
                        ? "border-blue-300 bg-blue-50 text-[#1D4ED8]"
                        : "border-[#E2E8F0] bg-slate-50 text-slate-500"
                  }`}
                >
                  <div className="flex items-center justify-center">
                    {isDone ? (
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    ) : isCurrent ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <Clock className="h-4 w-4" aria-hidden="true" />
                    )}
                  </div>
                  <p className="mt-1 text-[11px] font-semibold leading-tight">
                    {step.label}
                  </p>
                </li>
              );
            })}
          </ol>
        </CardContent>
      </Card>

      {job.status === "queued" || job.status === "running" ? (
        <Card className="p-8 text-center space-y-3">
          <Loader2
            className="mx-auto h-8 w-8 animate-spin text-[#1D4ED8]"
            aria-hidden="true"
          />
          <h2 className="text-base font-semibold text-[#0F2342]">
            {job.status === "queued"
              ? "Analiz sıraya alındı..."
              : "Ajanlar finansal verilerinizi analiz ediyor..."}
          </h2>
          <p className="text-sm text-slate-500">
            Bu sayfa otomatik olarak güncellenir; sekmeyi açık tutabilirsiniz.
          </p>
        </Card>
      ) : null}

      {job.status === "failed" ? (
        <Alert variant="danger" title="Analiz tamamlanamadı">
          {job.error_message || "Beklenmeyen bir hata oluştu."}
        </Alert>
      ) : null}

      {job.status === "cancelled" ? (
        <Alert variant="warning" title="Analiz iptal edildi">
          Bu analiz isteğiniz üzerine sonlandırıldı.
        </Alert>
      ) : null}

      {job.status === "needs_input" ? (
        <Card className="border-blue-300">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Ek Bilgi Gerekiyor (Netleştirme)</CardTitle>
              <Badge variant="info">Tur {job.clarification_round + 1} / 2</Badge>
            </div>
            <CardDescription>
              Metinde eksik veya belirsiz alanlar tespit edildi. Doğru hesaplama için
              aşağıdaki soruları yanıtlayın.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleClarificationSubmit} className="space-y-4">
              {questions.map((q) => (
                <div key={q.id} className="space-y-1.5">
                  <label
                    htmlFor={`clarify-${q.id}`}
                    className="block text-sm font-medium text-[#0F2342]"
                  >
                    {q.question}
                    {q.required ? <span className="ml-0.5 text-[#B91C1C]">*</span> : null}
                  </label>
                  <Input
                    id={`clarify-${q.id}`}
                    required={q.required}
                    value={answers[q.id] ?? ""}
                    onChange={(e) =>
                      setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                    }
                    placeholder={q.hint || "Yanıtınızı yazın (örn. 52.000 TL)"}
                  />
                  {q.hint ? <p className="text-xs text-slate-500">{q.hint}</p> : null}
                </div>
              ))}

              <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  loading={cancelling}
                  onClick={() => void handleCancelJob()}
                >
                  Analizi İptal Et
                </Button>
                <Button
                  type="submit"
                  variant="accent"
                  loading={submittingClarification}
                >
                  Yanıtları Gönder ve Devam Et
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {isFinished ? (
        <>
          <Card>
            <CardHeader className="flex-row items-start justify-between gap-3">
              <div>
                <CardTitle>Yönetici Özeti</CardTitle>
                <CardDescription>
                  Dönem içi nakit akışı ve harcama yapısının genel değerlendirmesi.
                </CardDescription>
              </div>
              <AiDisclosureBadge />
            </CardHeader>
            <CardContent>
              <p className="text-sm leading-relaxed text-slate-700 whitespace-pre-line">
                {job.result?.report_narrative_tr ||
                  job.result?.summary_tr ||
                  "Analiz tamamlandı. Aşağıda doğrulanmış finansal metrikler, ayıklanan işlemler ve öneriler yer almaktadır."}
              </p>
            </CardContent>
          </Card>

          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4 space-y-2">
              <p className="text-xs font-medium text-slate-500">Toplam Gelir</p>
              <p className="text-xl font-bold text-[#0F766E] tabular-nums">
                {formatMoneyMinor(totalIncome, currency)}
              </p>
              <DeterministicBadge />
            </Card>
            <Card className="p-4 space-y-2">
              <p className="text-xs font-medium text-slate-500">Toplam Çıkış</p>
              <p className="text-xl font-bold text-[#0F2342] tabular-nums">
                {formatMoneyMinor(totalOutflow, currency)}
              </p>
              <DeterministicBadge />
            </Card>
            <Card className="p-4 space-y-2">
              <p className="text-xs font-medium text-slate-500">Net Nakit Akışı</p>
              <p
                className={`text-xl font-bold tabular-nums ${
                  netCashflow >= 0 ? "text-[#1D4ED8]" : "text-[#B91C1C]"
                }`}
              >
                {formatMoneyMinor(netCashflow, currency)}
              </p>
              <DeterministicBadge />
            </Card>
            <Card className="p-4 space-y-2">
              <p className="text-xs font-medium text-slate-500">Tasarruf Oranı</p>
              <p className="text-xl font-bold text-[#0F766E] tabular-nums">
                {formatPercent(savingsRate, "ratio")}
              </p>
              <DeterministicBadge />
            </Card>
          </section>

          <Card>
            <CardHeader className="flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Ayıklanan İşlemler</CardTitle>
                <CardDescription>
                  İşlemler onayınız olmadan defterinize kaydedilmez. Kaydetmek
                  istediklerinizi seçin.
                </CardDescription>
              </div>
              {committedSuccess ? (
                <Badge variant="positive">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Deftere kaydedildi
                </Badge>
              ) : drafts.length > 0 ? (
                <Button
                  variant="accent"
                  size="sm"
                  loading={committing}
                  onClick={() => void handleCommitTransactions(drafts)}
                >
                  <Save className="h-4 w-4" aria-hidden="true" />
                  Seçili İşlemleri Defterime Kaydet ({selectedTxKeys.size})
                </Button>
              ) : null}
            </CardHeader>
            <CardContent>
              {drafts.length === 0 ? (
                <p className="py-4 text-sm text-slate-500">
                  Onay bekleyen yeni işlem taslağı bulunmuyor.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-[#E2E8F0] text-xs uppercase text-slate-500">
                        <th className="py-2 pr-2 w-10">
                          <span className="sr-only">Seç</span>
                        </th>
                        <th className="py-2 px-3 font-medium">Tarih</th>
                        <th className="py-2 px-3 font-medium">Açıklama</th>
                        <th className="py-2 px-3 font-medium">Tür</th>
                        <th className="py-2 px-3 font-medium">Kategori</th>
                        <th className="py-2 pl-3 text-right font-medium">Tutar</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0]">
                      {drafts.map((tx) => {
                        const key = tx.id || tx.temp_id || "";
                        const checked = selectedTxKeys.has(key);
                        return (
                          <tr key={key} className="hover:bg-slate-50/60">
                            <td className="py-2.5 pr-2">
                              <input
                                type="checkbox"
                                checked={checked}
                                disabled={committedSuccess}
                                onChange={() => toggleTxKey(key)}
                                aria-label={`${tx.description} işlemini seç`}
                                className="h-4 w-4 rounded border-slate-300 text-[#1D4ED8]"
                              />
                            </td>
                            <td className="py-2.5 px-3 text-xs text-slate-500 tabular-nums whitespace-nowrap">
                              {formatDateTr(tx.occurred_on)}
                            </td>
                            <td className="py-2.5 px-3 font-medium text-slate-800">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span>{tx.description}</span>
                                {tx.needs_review ? (
                                  <Badge variant="warning">Kontrol et</Badge>
                                ) : null}
                              </div>
                            </td>
                            <td className="py-2.5 px-3 text-xs text-slate-600">
                              {TRANSACTION_TYPE_LABELS[tx.type]}
                            </td>
                            <td className="py-2.5 px-3">
                              <Badge variant="neutral">
                                {getCategoryLabel(tx.category_slug)}
                              </Badge>
                            </td>
                            <td className="py-2.5 pl-3 text-right font-semibold tabular-nums whitespace-nowrap text-[#0F2342]">
                              {formatMoneyMinor(tx.amount_minor, tx.currency)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <CategoryBreakdownChart
              data={categories}
              currency={currency}
              title="Analiz Kategori Dağılımı"
              description="Harcamaların kategori payları."
            />

            <Card className="h-full">
              <CardHeader className="flex-row items-start justify-between gap-2">
                <div>
                  <CardTitle>Risk &amp; Dikkat Noktaları</CardTitle>
                  <CardDescription>
                    Yüksek yoğunlaşma veya dikkat gerektiren kalemler.
                  </CardDescription>
                </div>
                <AiDisclosureBadge />
              </CardHeader>
              <CardContent className="space-y-3">
                {risks.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-500">
                    Belirgin bir risk veya anomali işaretlenmedi.
                  </p>
                ) : (
                  risks.map((risk) => (
                    <div
                      key={risk.id}
                      className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 space-y-1.5"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm font-semibold text-[#0F2342]">
                          {risk.title}
                        </p>
                        <RiskBadge severity={risk.severity} />
                      </div>
                      <p className="text-xs leading-relaxed text-slate-600">
                        {risk.description}
                      </p>
                      {risk.evidence || risk.metric_id ? (
                        <p className="text-[11px] text-slate-500">
                          <span className="font-semibold">Kanıt: </span>
                          {risk.evidence || risk.metric_id}
                        </p>
                      ) : null}
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex-row items-start justify-between gap-2">
              <div>
                <CardTitle>Tasarruf Önerileri</CardTitle>
                <CardDescription>
                  Her öneriyi kabul edebilir, reddedebilir veya beklemeye alabilirsiniz.
                </CardDescription>
              </div>
              <AiDisclosureBadge />
            </CardHeader>
            <CardContent className="space-y-3">
              {job.recommendations.length === 0 ? (
                <p className="py-4 text-sm text-slate-500">
                  Bu analiz için tasarruf önerisi oluşturulmadı.
                </p>
              ) : (
                job.recommendations.map((rec) => {
                  const busy = updatingRecId === rec.id;
                  return (
                    <div
                      key={rec.id}
                      className="rounded-xl border border-[#E2E8F0] bg-white p-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between"
                    >
                      <div className="space-y-1.5 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-sm font-semibold text-[#0F2342]">
                            {rec.title_tr}
                          </p>
                          {rec.status === "accepted" ? (
                            <Badge variant="positive">Kabul edildi</Badge>
                          ) : rec.status === "rejected" ? (
                            <Badge variant="neutral">Reddedildi</Badge>
                          ) : rec.status === "completed" ? (
                            <Badge variant="positive">Uygulandı</Badge>
                          ) : (
                            <Badge variant="info">Değerlendirme bekliyor</Badge>
                          )}
                        </div>
                        <p className="text-xs leading-relaxed text-slate-600">
                          {rec.description_tr}
                        </p>
                        {typeof rec.estimated_monthly_saving_minor === "number" &&
                        rec.estimated_monthly_saving_minor > 0 ? (
                          <p className="text-xs font-semibold text-[#0F766E] tabular-nums">
                            Tahmini aylık etki:{" "}
                            {formatMoneyMinor(
                              rec.estimated_monthly_saving_minor,
                              rec.currency ?? currency,
                            )}
                          </p>
                        ) : null}
                      </div>

                      <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                        <Button
                          size="sm"
                          variant={rec.status === "accepted" ? "primary" : "outline"}
                          disabled={busy}
                          onClick={() => void handleRecommendationAction(rec.id, "accepted")}
                        >
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          Kabul Et
                        </Button>
                        <Button
                          size="sm"
                          variant={rec.status === "proposed" ? "secondary" : "outline"}
                          disabled={busy}
                          onClick={() => void handleRecommendationAction(rec.id, "proposed")}
                        >
                          <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                          Ertele
                        </Button>
                        <Button
                          size="sm"
                          variant={rec.status === "rejected" ? "danger" : "outline"}
                          disabled={busy}
                          onClick={() => void handleRecommendationAction(rec.id, "rejected")}
                        >
                          <X className="h-3.5 w-3.5" aria-hidden="true" />
                          Reddet
                        </Button>
                      </div>
                    </div>
                  );
                })
              )}
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                {criticStatus === "approved" ? (
                  <ShieldCheck
                    className="mt-0.5 h-5 w-5 text-[#0F766E] shrink-0"
                    aria-hidden="true"
                  />
                ) : (
                  <AlertTriangle
                    className="mt-0.5 h-5 w-5 text-[#B45309] shrink-0"
                    aria-hidden="true"
                  />
                )}
                <div>
                  <p className="text-sm font-semibold text-[#0F2342]">
                    Critic Kalite Kontrol Durumu
                  </p>
                  <p className="text-xs text-slate-600 mt-0.5">
                    {criticStatus === "approved"
                      ? "Tüm sayısal tutarlar deterministik hesaplamalarla eşleşti ve kanıt bağları doğrulandı."
                      : "Bazı ifadeler insan incelemesi için işaretlendi. Karar öncesinde değerleri kontrol edin."}
                  </p>
                  {criticNotes.length > 0 ? (
                    <ul className="mt-2 list-disc list-inside text-xs text-slate-600 space-y-0.5">
                      {criticNotes.map((n, i) => (
                        <li key={i}>{String(n)}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              </div>
              <Badge variant={criticStatus === "approved" ? "positive" : "warning"}>
                {criticStatus === "approved" ? "Onaylandı" : "İnceleme önerilir"}
              </Badge>
            </CardContent>
          </Card>
        </>
      ) : null}

      <DisclaimerBanner text={FINANCIAL_DISCLAIMER} />
    </div>
  );
}
