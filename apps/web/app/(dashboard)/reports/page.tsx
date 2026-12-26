"use client";

import * as React from "react";
import { Download, FileBarChart2, Plus, Trash2 } from "lucide-react";
import { DisclaimerBanner } from "@/components/finance/Badges";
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
import { Modal } from "@/components/ui/modal";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, extractArray, getErrorMessage } from "@/lib/api";
import { CURRENCIES } from "@/lib/constants";
import { formatDateTimeTr, formatDateTr, type SupportedCurrency } from "@/lib/money";
import type { ReportItem } from "@/lib/types";
import { getCurrentMonthPeriod } from "@/lib/utils";

export default function ReportsPage() {
  const initialPeriod = React.useMemo(() => getCurrentMonthPeriod(), []);
  const [reports, setReports] = React.useState<ReportItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Create form
  const [title, setTitle] = React.useState("Aylık Finansal Farkındalık Raporu");
  const [periodStart, setPeriodStart] = React.useState(initialPeriod.start);
  const [periodEnd, setPeriodEnd] = React.useState(initialPeriod.end);
  const [currency, setCurrency] = React.useState<SupportedCurrency>("TRY");
  const [creating, setCreating] = React.useState(false);

  // Delete confirmation
  const [deleteTarget, setDeleteTarget] = React.useState<ReportItem | null>(null);
  const [deleting, setDeleting] = React.useState(false);

  const loadReports = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await apiFetch<unknown>("/api/v1/reports");
      setReports(extractArray<ReportItem>(payload, ["items", "reports", "data"]));
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    let active = true;
    apiFetch<unknown>("/api/v1/reports")
      .then((payload) => {
        if (!active) return;
        setReports(extractArray<ReportItem>(payload, ["items", "reports", "data"]));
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

  async function handleGenerate(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setCreating(true);
    try {
      await apiFetch("/api/v1/reports", {
        method: "POST",
        body: JSON.stringify({
          title_tr: title.trim() || "Finansal Özet Raporu",
          period_start: periodStart,
          period_end: periodEnd,
          currency,
        }),
      });
      setNotice("Yeni PDF raporu oluşturuldu.");
      await loadReports();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setCreating(false);
    }
  }

  async function handleDownload(report: ReportItem) {
    setError(null);
    try {
      const response = await fetch(`/api/v1/reports/${report.id}/download`, {
        credentials: "same-origin",
      });
      if (!response.ok) {
        throw new Error("Rapor dosyası indirilemedi.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ai-finance-rapor-${report.period_start}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/reports/${deleteTarget.id}`, { method: "DELETE" });
      setDeleteTarget(null);
      setNotice("Rapor silindi.");
      await loadReports();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">Raporlar</h1>
        <p className="mt-1 text-sm text-slate-600">
          Dönem bazlı deterministik Türkçe PDF finans raporları oluşturun ve indirin.
        </p>
      </div>

      {notice ? <Alert variant="success">{notice}</Alert> : null}
      {error ? <Alert variant="danger">{error}</Alert> : null}

      {/* Create PDF Form */}
      <Card>
        <CardHeader>
          <CardTitle>Yeni PDF Rapor Oluştur</CardTitle>
          <CardDescription>
            Seçtiğiniz dönemin onaylı işlemleri ve hesaplamaları PDF olarak derlenir.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleGenerate} className="grid grid-cols-1 gap-4 sm:grid-cols-12 items-end">
            <div className="space-y-1.5 sm:col-span-4">
              <label htmlFor="report-title" className="block text-sm font-medium text-slate-800">
                Rapor Başlığı
              </label>
              <Input
                id="report-title"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="report-start" className="block text-sm font-medium text-slate-800">
                Başlangıç
              </label>
              <Input
                id="report-start"
                type="date"
                required
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
              />
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="report-end" className="block text-sm font-medium text-slate-800">
                Bitiş
              </label>
              <Input
                id="report-end"
                type="date"
                required
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
              />
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="report-currency" className="block text-sm font-medium text-slate-800">
                Para Birimi
              </label>
              <Select
                id="report-currency"
                value={currency}
                onChange={(e) => setCurrency(e.target.value as SupportedCurrency)}
              >
                {CURRENCIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.value}
                  </option>
                ))}
              </Select>
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" className="w-full" loading={creating}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Oluştur
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Report List */}
      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-20 w-full rounded-xl" />
          ))}
        </div>
      ) : reports.length === 0 ? (
        <Card className="p-10 text-center">
          <FileBarChart2 className="mx-auto h-10 w-10 text-slate-400" aria-hidden="true" />
          <h2 className="mt-3 text-base font-semibold text-[#0F2342]">
            Henüz oluşturulmuş rapor bulunmuyor
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Yukarıdaki formdan dönem seçerek ilk PDF raporunuzu üretebilirsiniz.
          </p>
        </Card>
      ) : (
        <div className="space-y-3">
          {reports.map((report) => (
            <Card key={report.id}>
              <CardContent className="p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-semibold text-[#0F2342] truncate">
                      {report.title_tr}
                    </p>
                    <Badge variant="outline">{report.currency}</Badge>
                  </div>
                  <p className="text-xs text-slate-500 tabular-nums">
                    Dönem: {report.period_start ? formatDateTr(report.period_start) : "—"} –{" "}
                    {report.period_end ? formatDateTr(report.period_end) : "—"} · Oluşturuldu:{" "}
                    {formatDateTimeTr(report.created_at)}
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void handleDownload(report)}
                  >
                    <Download className="h-4 w-4" aria-hidden="true" />
                    PDF İndir
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`${report.title_tr} raporunu sil`}
                    onClick={() => setDeleteTarget(report)}
                  >
                    <Trash2 className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Raporu Sil"
      >
        <div className="space-y-4">
          <p className="text-sm text-slate-700">
            <strong>{deleteTarget?.title_tr}</strong> raporunu kalıcı olarak silmek
            istediğinize emin misiniz?
          </p>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Vazgeç
            </Button>
            <Button
              variant="danger"
              loading={deleting}
              onClick={() => void handleConfirmDelete()}
            >
              Evet, Sil
            </Button>
          </div>
        </div>
      </Modal>

      <DisclaimerBanner compact />
    </div>
  );
}
