"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, History, RefreshCw, Sparkles } from "lucide-react";
import { AnalysisStatusBadge, DisclaimerBanner } from "@/components/finance/Badges";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, extractArray, getErrorMessage } from "@/lib/api";
import { formatDateTimeTr, formatDateTr, formatMoneyMinor } from "@/lib/money";
import type { AnalysisJobDetail } from "@/lib/types";

function getNumberMetric(metrics: Record<string, unknown> | undefined, key: string): number | null {
  if (!metrics) return null;
  const val = metrics[key];
  return typeof val === "number" && Number.isFinite(val) ? val : null;
}

export default function AnalysisHistoryPage() {
  const [jobs, setJobs] = React.useState<AnalysisJobDetail[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const loadJobs = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await apiFetch<unknown>("/api/v1/analysis");
      setJobs(extractArray<AnalysisJobDetail>(payload, ["items", "jobs", "data"]));
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    let active = true;
    apiFetch<unknown>("/api/v1/analysis")
      .then((payload) => {
        if (!active) return;
        setJobs(extractArray<AnalysisJobDetail>(payload, ["items", "jobs", "data"]));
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
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">
            Analiz Geçmişi
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Başlattığınız tüm çok ajanlı analiz işleri ve durumları.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void loadJobs()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Yenile
          </Button>
          <Link
            href="/assistant"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#1D4ED8] px-3.5 text-sm font-medium text-white hover:bg-[#1E40AF]"
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            Yeni Analiz
          </Link>
        </div>
      </div>

      {error ? <Alert variant="danger">{error}</Alert> : null}

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-xl" />
          ))}
        </div>
      ) : jobs.length === 0 ? (
        <Card className="p-10 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-slate-100 text-[#0F2342]">
            <History className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="mt-4 text-base font-semibold text-[#0F2342]">
            Henüz bir analiz kaydı bulunmuyor
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            AI Finans Asistanı üzerinden ilk doğal dil analizinizi başlatın.
          </p>
          <Link
            href="/assistant"
            className="mt-5 inline-flex h-10 items-center gap-2 rounded-lg bg-[#0F2342] px-5 text-sm font-medium text-white hover:bg-[#17325C]"
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            Analiz Başlat
          </Link>
        </Card>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => {
            const metrics = job.result?.metrics_json;
            const income = getNumberMetric(metrics, "total_income_minor");
            const outflow = getNumberMetric(metrics, "total_outflow_minor");
            const net = getNumberMetric(metrics, "net_cashflow_minor");
            return (
              <Card key={job.id} className="hover:border-[#CBD5E1] transition-colors">
                <CardContent className="p-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <AnalysisStatusBadge status={job.status} />
                      <span className="text-xs text-slate-500 tabular-nums">
                        {formatDateTimeTr(job.created_at)}
                      </span>
                      {job.period_start && job.period_end ? (
                        <span className="text-xs font-medium text-slate-600 tabular-nums">
                          Dönem: {formatDateTr(job.period_start)} –{" "}
                          {formatDateTr(job.period_end)}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-sm font-semibold text-[#0F2342] truncate">
                      {job.result?.summary_tr || `Analiz #${job.id.slice(0, 8)}`}
                    </p>
                    {income !== null && net !== null ? (
                      <div className="flex flex-wrap gap-4 text-xs tabular-nums text-slate-600">
                        <span>
                          Gelir:{" "}
                          <strong className="text-[#0F766E]">
                            {formatMoneyMinor(income, job.currency)}
                          </strong>
                        </span>
                        {outflow !== null ? (
                          <span>
                            Çıkış:{" "}
                            <strong className="text-slate-900">
                              {formatMoneyMinor(outflow, job.currency)}
                            </strong>
                          </span>
                        ) : null}
                        <span>
                          Net:{" "}
                          <strong className="text-[#1D4ED8]">
                            {formatMoneyMinor(net, job.currency)}
                          </strong>
                        </span>
                      </div>
                    ) : null}
                  </div>

                  <Link
                    href={`/analysis/${job.id}`}
                    className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-4 text-xs font-semibold text-[#0F2342] hover:bg-slate-50"
                  >
                    {job.status === "needs_input" ? "Yanıtla" : "Detayı Gör"}
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <DisclaimerBanner compact />
    </div>
  );
}
