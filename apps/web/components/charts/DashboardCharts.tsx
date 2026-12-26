"use client";

import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, Table2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CHART_COLORS, getCategoryLabel } from "@/lib/constants";
import { formatMoneyMinor, formatPercent, type SupportedCurrency } from "@/lib/money";
import type {
  BudgetComparisonItem,
  CategoryBreakdownItem,
  MonthlySeriesPoint,
} from "@/lib/types";

const emptySubscribe = () => () => {};

function useHasMounted(): boolean {
  return React.useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
}

function ViewToggle({
  view,
  onChange,
  label,
}: {
  view: "chart" | "table";
  onChange: (next: "chart" | "table") => void;
  label: string;
}) {
  return (
    <div
      role="group"
      aria-label={`${label} görünüm seçimi`}
      className="inline-flex rounded-lg border border-[#E2E8F0] bg-slate-50 p-0.5 shrink-0"
    >
      <button
        type="button"
        onClick={() => onChange("chart")}
        aria-pressed={view === "chart"}
        className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer transition-colors ${
          view === "chart"
            ? "bg-white text-[#0F2342] shadow-xs"
            : "text-slate-600 hover:text-slate-900"
        }`}
      >
        <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
        Grafik
      </button>
      <button
        type="button"
        onClick={() => onChange("table")}
        aria-pressed={view === "table"}
        className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer transition-colors ${
          view === "table"
            ? "bg-white text-[#0F2342] shadow-xs"
            : "text-slate-600 hover:text-slate-900"
        }`}
      >
        <Table2 className="h-3.5 w-3.5" aria-hidden="true" />
        Tablo
      </button>
    </div>
  );
}

function formatAxisCompact(minorValue: number): string {
  const units = Math.trunc(minorValue / 100);
  if (Math.abs(units) >= 1000) {
    return `${Math.round(units / 1000)}B`;
  }
  return String(units);
}

export function IncomeExpenseBarChart({
  data,
  currency,
}: {
  data: MonthlySeriesPoint[];
  currency: SupportedCurrency;
}) {
  const mounted = useHasMounted();
  const [view, setView] = React.useState<"chart" | "table">("chart");

  const chartData = data.map((point) => ({
    name: point.label || point.month,
    gelir: point.income_minor,
    gider: point.expense_minor + (point.debt_payment_minor ?? 0),
    net: point.net_cashflow_minor,
  }));

  return (
    <Card className="h-full">
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div>
          <CardTitle>Gelir ve Gider Zaman Serisi</CardTitle>
          <CardDescription>
            Aylık gelir ve toplam çıkış (gider + borç ödemesi) karşılaştırması.
          </CardDescription>
        </div>
        <ViewToggle view={view} onChange={setView} label="Gelir-gider" />
      </CardHeader>
      <CardContent>
        {chartData.length === 0 ? (
          <div className="flex h-[260px] items-center justify-center rounded-lg border border-dashed border-[#CBD5E1] bg-slate-50/70 text-sm text-slate-500">
            Gösterilecek aylık zaman serisi verisi bulunmuyor.
          </div>
        ) : view === "table" ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-xs uppercase text-slate-500">
                  <th className="py-2 pr-3 font-medium">Dönem</th>
                  <th className="py-2 px-3 text-right font-medium">Gelir</th>
                  <th className="py-2 px-3 text-right font-medium">Toplam Çıkış</th>
                  <th className="py-2 pl-3 text-right font-medium">Net Akış</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] tabular-nums">
                {chartData.map((row) => (
                  <tr key={row.name}>
                    <td className="py-2.5 pr-3 font-medium text-slate-800">{row.name}</td>
                    <td className="py-2.5 px-3 text-right text-[#0F766E]">
                      {formatMoneyMinor(row.gelir, currency)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-[#B91C1C]">
                      {formatMoneyMinor(row.gider, currency)}
                    </td>
                    <td className="py-2.5 pl-3 text-right font-semibold text-[#0F2342]">
                      {formatMoneyMinor(row.net, currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="h-[280px] min-h-[280px] w-full">
            {mounted ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: "#475569", fontSize: 12 }}
                    axisLine={{ stroke: "#CBD5E1" }}
                    tickLine={false}
                  />
                  <YAxis
                    tickFormatter={formatAxisCompact}
                    tick={{ fill: "#475569", fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                    width={48}
                  />
                  <Tooltip
                    formatter={(value: number | string, name: string) => [
                      formatMoneyMinor(Number(value), currency),
                      name === "gelir" ? "Gelir" : "Toplam Çıkış",
                    ]}
                    contentStyle={{
                      borderRadius: "10px",
                      border: "1px solid #E2E8F0",
                      boxShadow: "0 4px 12px rgba(15,35,66,0.08)",
                      fontSize: "12px",
                    }}
                  />
                  <Legend
                    formatter={(value: string) =>
                      value === "gelir" ? "Gelir" : "Toplam Çıkış"
                    }
                    wrapperStyle={{ fontSize: "12px" }}
                  />
                  <Bar
                    dataKey="gelir"
                    name="gelir"
                    fill="#0F766E"
                    radius={[6, 6, 0, 0]}
                    maxBarSize={38}
                  />
                  <Bar
                    dataKey="gider"
                    name="gider"
                    fill="#0F2342"
                    radius={[6, 6, 0, 0]}
                    maxBarSize={38}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full w-full animate-pulse rounded-lg bg-slate-100" />
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function CategoryBreakdownChart({
  data,
  currency,
  title = "Kategori Dağılımı",
  description = "Harcamaların kategori bazlı tutar ve pay dağılımı.",
}: {
  data: CategoryBreakdownItem[];
  currency: SupportedCurrency;
  title?: string;
  description?: string;
}) {
  const mounted = useHasMounted();
  const [view, setView] = React.useState<"chart" | "table">("chart");

  const normalized = data
    .map((item, idx) => {
      const minorVal = item.amount_minor ?? item.total_minor ?? 0;
      return {
        name:
          item.category_name_tr ||
          item.category_name ||
          getCategoryLabel(item.category_slug),
        value: minorVal,
        shareRatio:
          item.share_of_outflow ??
          item.share_of_expense ??
          item.share_ratio ??
          null,
        color: CHART_COLORS[idx % CHART_COLORS.length] ?? "#0F2342",
      };
    })
    .filter((item) => item.value > 0);

  const grandTotal = normalized.reduce((sum, item) => sum + item.value, 0);

  return (
    <Card className="h-full">
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </div>
        <ViewToggle view={view} onChange={setView} label={title} />
      </CardHeader>
      <CardContent>
        {normalized.length === 0 ? (
          <div className="flex h-[260px] items-center justify-center rounded-lg border border-dashed border-[#CBD5E1] bg-slate-50/70 text-sm text-slate-500">
            Seçili dönem için kategori harcaması bulunmuyor.
          </div>
        ) : view === "table" ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-xs uppercase text-slate-500">
                  <th className="py-2 pr-3 font-medium">Kategori</th>
                  <th className="py-2 px-3 text-right font-medium">Tutar</th>
                  <th className="py-2 pl-3 text-right font-medium">Pay</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] tabular-nums">
                {normalized.map((item) => {
                  const computedPercent =
                    grandTotal > 0
                      ? `${Math.floor((item.value * 10000) / grandTotal) / 100}`.replace(".", ".")
                      : "0";
                  return (
                    <tr key={item.name}>
                      <td className="py-2.5 pr-3 font-medium text-slate-800">
                        <span className="inline-flex items-center gap-2">
                          <span
                            className="h-2.5 w-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: item.color }}
                            aria-hidden="true"
                          />
                          {item.name}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right font-medium text-slate-900">
                        {formatMoneyMinor(item.value, currency)}
                      </td>
                      <td className="py-2.5 pl-3 text-right text-slate-600">
                        {item.shareRatio
                          ? formatPercent(item.shareRatio, "ratio")
                          : formatPercent(computedPercent, "percent")}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 items-center">
            <div className="h-[240px] min-h-[240px] w-full">
              {mounted ? (
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={normalized}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={56}
                      outerRadius={88}
                      paddingAngle={2}
                    >
                      {normalized.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(value: number | string) =>
                        formatMoneyMinor(Number(value), currency)
                      }
                      contentStyle={{
                        borderRadius: "10px",
                        border: "1px solid #E2E8F0",
                        fontSize: "12px",
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full w-full animate-pulse rounded-lg bg-slate-100" />
              )}
            </div>
            <ul className="space-y-2.5 text-sm">
              {normalized.slice(0, 7).map((item) => {
                const bps = grandTotal > 0 ? Math.trunc((item.value * 10000) / grandTotal) : 0;
                const pctStr = `${Math.trunc(bps / 100)}.${String(bps % 100).padStart(2, "0")}`;
                return (
                  <li key={item.name} className="flex items-center justify-between gap-2">
                    <span className="inline-flex min-w-0 items-center gap-2 text-slate-700">
                      <span
                        className="h-2.5 w-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: item.color }}
                        aria-hidden="true"
                      />
                      <span className="truncate">{item.name}</span>
                    </span>
                    <span className="shrink-0 tabular-nums text-xs font-medium text-slate-900">
                      {formatMoneyMinor(item.value, currency)}{" "}
                      <span className="text-slate-500">
                        (
                        {item.shareRatio
                          ? formatPercent(item.shareRatio, "ratio")
                          : formatPercent(pctStr, "percent")}
                        )
                      </span>
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function BudgetComparisonChart({
  data,
  currency,
}: {
  data: BudgetComparisonItem[];
  currency: SupportedCurrency;
}) {
  const mounted = useHasMounted();
  const [view, setView] = React.useState<"chart" | "table">("chart");

  const rows = data.map((b) => ({
    name:
      b.category_name_tr || b.category_name || getCategoryLabel(b.category_slug),
    limit: b.limit_minor,
    spent: b.spent_minor,
    usageRatio: b.utilization_ratio ?? b.usage_ratio ?? null,
  }));

  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div>
          <CardTitle>Bütçe ve Gerçekleşen Karşılaştırması</CardTitle>
          <CardDescription>
            Tanımladığınız kategori limitleri ile dönem içi harcamalarınız.
          </CardDescription>
        </div>
        <ViewToggle view={view} onChange={setView} label="Bütçe karşılaştırma" />
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <div className="flex h-[220px] items-center justify-center rounded-lg border border-dashed border-[#CBD5E1] bg-slate-50/70 text-sm text-slate-500">
            Henüz bütçe limiti tanımlanmadı. &quot;Bütçe &amp; Hedefler&quot; sayfasından limit ekleyebilirsiniz.
          </div>
        ) : view === "table" ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-xs uppercase text-slate-500">
                  <th className="py-2 pr-3 font-medium">Kategori</th>
                  <th className="py-2 px-3 text-right font-medium">Limit</th>
                  <th className="py-2 px-3 text-right font-medium">Gerçekleşen</th>
                  <th className="py-2 pl-3 text-right font-medium">Kullanım</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] tabular-nums">
                {rows.map((r) => {
                  const bps = r.limit > 0 ? Math.trunc((r.spent * 10000) / r.limit) : 0;
                  const pctStr = `${Math.trunc(bps / 100)}.${String(bps % 100).padStart(2, "0")}`;
                  return (
                    <tr key={r.name}>
                      <td className="py-2.5 pr-3 font-medium text-slate-800">{r.name}</td>
                      <td className="py-2.5 px-3 text-right text-slate-700">
                        {formatMoneyMinor(r.limit, currency)}
                      </td>
                      <td className="py-2.5 px-3 text-right font-medium text-slate-900">
                        {formatMoneyMinor(r.spent, currency)}
                      </td>
                      <td
                        className={`py-2.5 pl-3 text-right font-semibold ${
                          r.spent > r.limit ? "text-[#B91C1C]" : "text-[#0F766E]"
                        }`}
                      >
                        {r.usageRatio
                          ? formatPercent(r.usageRatio, "ratio")
                          : formatPercent(pctStr, "percent")}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="h-[260px] min-h-[260px] w-full">
            {mounted ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: "#475569", fontSize: 12 }}
                    axisLine={{ stroke: "#CBD5E1" }}
                    tickLine={false}
                  />
                  <YAxis
                    tickFormatter={formatAxisCompact}
                    tick={{ fill: "#475569", fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                    width={48}
                  />
                  <Tooltip
                    formatter={(value: number | string, name: string) => [
                      formatMoneyMinor(Number(value), currency),
                      name === "limit" ? "Bütçe Limiti" : "Gerçekleşen",
                    ]}
                    contentStyle={{
                      borderRadius: "10px",
                      border: "1px solid #E2E8F0",
                      fontSize: "12px",
                    }}
                  />
                  <Legend
                    formatter={(value: string) =>
                      value === "limit" ? "Bütçe Limiti" : "Gerçekleşen"
                    }
                    wrapperStyle={{ fontSize: "12px" }}
                  />
                  <Bar
                    dataKey="limit"
                    name="limit"
                    fill="#CBD5E1"
                    radius={[6, 6, 0, 0]}
                    maxBarSize={36}
                  />
                  <Bar
                    dataKey="spent"
                    name="spent"
                    fill="#1D4ED8"
                    radius={[6, 6, 0, 0]}
                    maxBarSize={36}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full w-full animate-pulse rounded-lg bg-slate-100" />
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
