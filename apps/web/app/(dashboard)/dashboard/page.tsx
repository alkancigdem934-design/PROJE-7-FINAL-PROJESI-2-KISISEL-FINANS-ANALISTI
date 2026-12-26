"use client";

import * as React from "react";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Database,
  PiggyBank,
  RefreshCw,
  Sparkles,
  Target,
  TrendingUp,
  Wallet,
} from "lucide-react";
import {
  BudgetComparisonChart,
  CategoryBreakdownChart,
  IncomeExpenseBarChart,
} from "@/components/charts/DashboardCharts";
import {
  AiDisclosureBadge,
  DeterministicBadge,
  DisclaimerBanner,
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
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, getErrorMessage } from "@/lib/api";
import { getCategoryLabel, TRANSACTION_TYPE_LABELS } from "@/lib/constants";
import { formatDateTr, formatMoneyMinor, formatPercent } from "@/lib/money";
import type { DashboardSummary, MonthlySeriesPoint } from "@/lib/types";
import { getCurrentMonthPeriod, getMonthPeriod, getRecentMonthOptions } from "@/lib/utils";

function KpiCard({
  title,
  value,
  sublabel,
  icon: Icon,
  tone = "navy",
}: {
  title: string;
  value: string;
  sublabel: string;
  icon: LucideIcon;
  tone?: "navy" | "positive" | "warning" | "danger" | "info";
}) {
  const valueToneClass =
    tone === "positive"
      ? "text-[#0F766E]"
      : tone === "danger"
        ? "text-[#B91C1C]"
        : tone === "warning"
          ? "text-[#B45309]"
          : tone === "info"
            ? "text-[#1D4ED8]"
            : "text-[#0F2342]";

  return (
    <Card className="p-5 flex flex-col justify-between gap-3">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          {title}
        </p>
        <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-[#0F2342] shrink-0">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </span>
      </div>
      <div>
        <p className={`text-2xl font-bold tracking-tight tabular-nums ${valueToneClass}`}>
          {value}
        </p>
        <p className="mt-1 text-xs text-slate-500">{sublabel}</p>
      </div>
      <div>
        <DeterministicBadge />
      </div>
    </Card>
  );
}

export default function DashboardPage() {
  const monthOptions = React.useMemo(() => getRecentMonthOptions(12), []);
  const [selectedMonth, setSelectedMonth] = React.useState(
    () => getCurrentMonthPeriod().month,
  );
  const [summary, setSummary] = React.useState<DashboardSummary | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [seeding, setSeeding] = React.useState(false);
  const [seedMessage, setSeedMessage] = React.useState<string | null>(null);

  const loadSummary = React.useCallback(async (monthKey: string) => {
    setLoading(true);
    setError(null);
    const period = getMonthPeriod(monthKey);
    try {
      const qs = new URLSearchParams({
        period_start: period.start,
        period_end: period.end,
      });
      const data = await apiFetch<DashboardSummary>(
        `/api/v1/dashboard/summary?${qs.toString()}`,
      );
      setSummary(data);
    } catch (err) {
      setError(getErrorMessage(err));
      setSummary(null);
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    let active = true;
    const period = getMonthPeriod(selectedMonth);
    const qs = new URLSearchParams({
      period_start: period.start,
      period_end: period.end,
    });
    apiFetch<DashboardSummary>(`/api/v1/dashboard/summary?${qs.toString()}`)
      .then((data) => {
        if (!active) return;
        setSummary(data);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(getErrorMessage(err));
        setSummary(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedMonth]);

  async function handleSeedDemo() {
    setSeeding(true);
    setSeedMessage(null);
    setError(null);
    try {
      await apiFetch("/api/v1/demo/seed", { method: "POST" });
      setSeedMessage("Örnek sentetik veriler başarıyla yüklendi.");
      await loadSummary(selectedMonth);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSeeding(false);
    }
  }

  const currency = summary?.currency ?? "TRY";
  const isEmpty =
    summary !== null &&
    summary.transaction_count === 0 &&
    summary.total_income_minor === 0 &&
    summary.total_outflow_minor === 0 &&
    summary.recent_transactions.length === 0;

  // Compute aggregate goal progress ratio strictly with integer math
  const goalProgressRatio = React.useMemo(() => {
    const goals = summary?.goal_projections ?? [];
    if (goals.length === 0) return null;
    const totalTarget = goals.reduce((acc, g) => acc + g.target_minor, 0);
    const totalCurrent = goals.reduce((acc, g) => acc + g.current_minor, 0);
    if (totalTarget <= 0) return null;
    const bps = Math.trunc((totalCurrent * 10000) / totalTarget);
    const whole = Math.trunc(bps / 100);
    const frac = String(bps % 100).padStart(2, "0");
    return `${whole}.${frac}`;
  }, [summary]);

  // Build chart series cleanly from backend summary (current period)
  const monthlySeries: MonthlySeriesPoint[] = React.useMemo(() => {
    if (!summary || isEmpty) return [];
    const selectedOpt = monthOptions.find((o) => o.value === selectedMonth);
    return [
      {
        month: selectedMonth,
        label: selectedOpt?.label ?? selectedMonth,
        income_minor: summary.total_income_minor,
        expense_minor: summary.total_expense_minor,
        debt_payment_minor: summary.total_debt_payment_minor,
        saving_minor: summary.total_saving_minor,
        net_cashflow_minor: summary.net_cashflow_minor,
      },
    ];
  }, [summary, isEmpty, selectedMonth, monthOptions]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">
            Finansal Panel
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Deterministik hesaplamalarla aylık nakit akışı, bütçe ve hedefleriniz.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="w-44">
            <label htmlFor="period-select" className="sr-only">
              Dönem seçimi
            </label>
            <Select
              id="period-select"
              value={selectedMonth}
              onChange={(e) => setSelectedMonth(e.target.value)}
            >
              {monthOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </Select>
          </div>

          <Button
            variant="outline"
            onClick={() => void handleSeedDemo()}
            loading={seeding}
          >
            <Database className="h-4 w-4" aria-hidden="true" />
            Örnek Sentetik Veri Yükle
          </Button>

          <Link
            href="/assistant"
            className="inline-flex h-10 items-center gap-2 rounded-lg bg-[#1D4ED8] px-4 text-sm font-medium text-white hover:bg-[#1E40AF] shadow-sm transition-colors"
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            AI Analiz Başlat
          </Link>
        </div>
      </div>

      {seedMessage ? <Alert variant="success">{seedMessage}</Alert> : null}

      {error ? (
        <Alert variant="danger" title="Panel verileri yüklenemedi">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadSummary(selectedMonth)}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Tekrar Dene
            </Button>
          </div>
        </Alert>
      ) : null}

      {loading ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Card key={i} className="p-5 space-y-3">
                <Skeleton className="h-4 w-28" />
                <Skeleton className="h-8 w-40" />
                <Skeleton className="h-4 w-24" />
              </Card>
            ))}
          </div>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Skeleton className="h-80 w-full rounded-xl" />
            <Skeleton className="h-80 w-full rounded-xl" />
          </div>
        </div>
      ) : isEmpty ? (
        <Card className="p-8 sm:p-12 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-blue-50 text-[#1D4ED8]">
            <Wallet className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="mt-4 text-lg font-semibold text-[#0F2342]">
            Bu dönem için henüz finansal veri yok
          </h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
            Hemen denemek için örnek sentetik verileri yükleyebilir, AI Finans Asistanına
            gelir-giderlerinizi yazabilir veya CSV ekstrenizi içe aktarabilirsiniz.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Button onClick={() => void handleSeedDemo()} loading={seeding}>
              <Database className="h-4 w-4" aria-hidden="true" />
              Örnek Sentetik Veri Yükle
            </Button>
            <Link
              href="/assistant"
              className="inline-flex h-10 items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-4 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              AI Asistanla Başla
            </Link>
            <Link
              href="/transactions/import"
              className="inline-flex h-10 items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-4 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              CSV İçe Aktar
            </Link>
          </div>
        </Card>
      ) : summary ? (
        <>
          {/* 6 KPI Cards */}
          <section
            aria-label="Temel finansal göstergeler"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3"
          >
            <KpiCard
              title="Bu Ay Gelir"
              value={formatMoneyMinor(summary.total_income_minor, currency)}
              sublabel="Onaylı gelir kayıtları toplamı"
              icon={ArrowUpRight}
              tone="positive"
            />
            <KpiCard
              title="Bu Ay Gider"
              value={formatMoneyMinor(summary.total_outflow_minor, currency)}
              sublabel="Giderler ve borç/kredi ödemeleri"
              icon={ArrowDownRight}
              tone="navy"
            />
            <KpiCard
              title="Net Nakit Akışı"
              value={formatMoneyMinor(summary.net_cashflow_minor, currency)}
              sublabel="Gelir − (Gider + Borç Ödemesi)"
              icon={Wallet}
              tone={summary.net_cashflow_minor >= 0 ? "positive" : "danger"}
            />
            <KpiCard
              title="Tasarruf Oranı"
              value={formatPercent(summary.savings_rate, "ratio")}
              sublabel="Net akışın gelire oranı"
              icon={TrendingUp}
              tone="info"
            />
            <KpiCard
              title="Bütçe Kullanımı"
              value={formatPercent(summary.budget_utilization_ratio, "ratio")}
              sublabel="Dönemlik tanımlı limitlere göre"
              icon={PiggyBank}
              tone={
                summary.budget_utilization_ratio &&
                Number(summary.budget_utilization_ratio) > 0.9
                  ? "warning"
                  : "navy"
              }
            />
            <KpiCard
              title="Hedef İlerlemesi"
              value={formatPercent(goalProgressRatio, "percent")}
              sublabel={`${summary.goal_projections.length} aktif tasarruf hedefi`}
              icon={Target}
              tone="positive"
            />
          </section>

          {/* Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <IncomeExpenseBarChart data={monthlySeries} currency={currency} />
            <CategoryBreakdownChart
              data={summary.category_breakdowns ?? []}
              currency={currency}
            />
          </div>

          <BudgetComparisonChart
            data={summary.budget_variances ?? []}
            currency={currency}
          />

          {/* Recent Transactions + Quick AI Panel */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <Card className="xl:col-span-7">
              <CardHeader className="flex-row items-center justify-between gap-2">
                <div>
                  <CardTitle>Son İşlemler</CardTitle>
                  <CardDescription>En güncel onaylı kayıtlarınız.</CardDescription>
                </div>
                <Link
                  href="/transactions"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#1D4ED8] hover:underline"
                >
                  Tümünü gör
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </CardHeader>
              <CardContent>
                {summary.recent_transactions.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-500">
                    Kayıtlı işlem bulunmuyor.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="border-b border-[#E2E8F0] text-xs uppercase text-slate-500">
                          <th className="py-2 pr-3 font-medium">Tarih</th>
                          <th className="py-2 px-3 font-medium">Açıklama</th>
                          <th className="py-2 px-3 font-medium">Kategori</th>
                          <th className="py-2 pl-3 text-right font-medium">Tutar</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E2E8F0]">
                        {summary.recent_transactions.slice(0, 8).map((tx) => {
                          const isIncome = tx.type === "income";
                          return (
                            <tr key={tx.id}>
                              <td className="py-2.5 pr-3 whitespace-nowrap text-xs text-slate-500 tabular-nums">
                                {formatDateTr(tx.occurred_on)}
                              </td>
                              <td className="py-2.5 px-3 font-medium text-slate-800 max-w-[200px] truncate">
                                {tx.description}
                              </td>
                              <td className="py-2.5 px-3">
                                <Badge variant="neutral">
                                  {tx.category_name_tr || getCategoryLabel(tx.category_slug)}
                                </Badge>
                              </td>
                              <td
                                className={`py-2.5 pl-3 text-right whitespace-nowrap font-semibold tabular-nums ${
                                  isIncome ? "text-[#0F766E]" : "text-slate-900"
                                }`}
                                title={TRANSACTION_TYPE_LABELS[tx.type]}
                              >
                                {isIncome ? "+" : "-"}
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

            <Card className="xl:col-span-5">
              <CardHeader className="flex-row items-start justify-between gap-2">
                <div>
                  <CardTitle>Borç &amp; AI Analiz Özeti</CardTitle>
                  <CardDescription>
                    Deterministik borç yükü oranı ve çok ajanlı analiz kısayolu.
                  </CardDescription>
                </div>
                <AiDisclosureBadge />
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 space-y-1">
                  <p className="text-xs font-medium text-slate-500">Borç Yükü Oranı</p>
                  <p className="text-lg font-bold text-[#0F2342] tabular-nums">
                    {formatPercent(summary.debt_burden_ratio, "ratio")}
                  </p>
                  <p className="text-xs text-slate-600">
                    Durum:{" "}
                    <strong>
                      {summary.debt_burden_severity === "low"
                        ? "Düşük"
                        : summary.debt_burden_severity === "medium"
                          ? "Orta"
                          : summary.debt_burden_severity === "high"
                            ? "Yüksek"
                            : summary.debt_burden_severity === "critical"
                              ? "Kritik"
                              : summary.debt_burden_severity === "none"
                                ? "Borç Yok"
                                : summary.debt_burden_severity}
                    </strong>
                  </p>
                </div>

                <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-4 space-y-2.5">
                  <p className="text-sm font-semibold text-[#0F2342]">
                    Kişiselleştirilmiş Tasarruf &amp; Risk Analizi
                  </p>
                  <p className="text-xs leading-relaxed text-slate-700">
                    Dönem verileriniz ve doğal dil notlarınız üzerinden 8 adımlı çok
                    ajanlı analiz başlatarak risk bulguları ve tasarruf önerileri
                    alabilirsiniz.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <Link
                      href="/assistant"
                      className="inline-flex h-8 items-center gap-1 rounded-lg bg-[#1D4ED8] px-3 text-xs font-semibold text-white hover:bg-[#1E40AF]"
                    >
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                      Analiz Başlat
                    </Link>
                    <Link
                      href="/analysis"
                      className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0F2342] hover:bg-slate-50"
                    >
                      Analiz Geçmişi
                    </Link>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}

      <DisclaimerBanner compact />
    </div>
  );
}
