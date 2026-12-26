"use client";

import * as React from "react";
import { PiggyBank, Plus, Target, Trash2 } from "lucide-react";
import { DeterministicBadge, DisclaimerBanner } from "@/components/finance/Badges";
import { MoneyInput } from "@/components/finance/MoneyInput";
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
import { Modal } from "@/components/ui/modal";
import { Progress } from "@/components/ui/progress";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, extractArray, getErrorMessage } from "@/lib/api";
import { CURRENCIES, DEFAULT_CATEGORIES, getCategoryLabel } from "@/lib/constants";
import {
  formatDateTr,
  formatMoneyMinor,
  parseTurkishMoneyToMinor,
  type SupportedCurrency,
} from "@/lib/money";
import type { BudgetItem, SavingsGoalItem } from "@/lib/types";
import { getCurrentMonthPeriod } from "@/lib/utils";

function computeMonthsRemaining(targetDate: string): number {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(targetDate);
  if (!match) return 1;
  const now = new Date();
  const y = Number(match[1]);
  const m = Number(match[2]) - 1;
  const diffMonths = (y - now.getFullYear()) * 12 + (m - now.getMonth());
  return Math.max(1, diffMonths);
}

export default function BudgetsPage() {
  const [budgets, setBudgets] = React.useState<BudgetItem[]>([]);
  const [goals, setGoals] = React.useState<SavingsGoalItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Budget Modal
  const [budgetModalOpen, setBudgetModalOpen] = React.useState(false);
  const [budgetMonth, setBudgetMonth] = React.useState(() => getCurrentMonthPeriod().month);
  const [budgetCategory, setBudgetCategory] = React.useState("market_gida");
  const [budgetCurrency, setBudgetCurrency] = React.useState<SupportedCurrency>("TRY");
  const [budgetLimitText, setBudgetLimitText] = React.useState("");
  const [savingBudget, setSavingBudget] = React.useState(false);

  // Goal Modal
  const [goalModalOpen, setGoalModalOpen] = React.useState(false);
  const [goalName, setGoalName] = React.useState("");
  const [goalCurrency, setGoalCurrency] = React.useState<SupportedCurrency>("TRY");
  const [goalTargetText, setGoalTargetText] = React.useState("");
  const [goalCurrentText, setGoalCurrentText] = React.useState("0");
  const [goalDate, setGoalDate] = React.useState("2027-03-31");
  const [savingGoal, setSavingGoal] = React.useState(false);

  const loadAll = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [budgetRes, goalRes] = await Promise.all([
        apiFetch<unknown>("/api/v1/budgets"),
        apiFetch<unknown>("/api/v1/goals"),
      ]);
      setBudgets(extractArray<BudgetItem>(budgetRes, ["items", "budgets", "data"]));
      setGoals(extractArray<SavingsGoalItem>(goalRes, ["items", "goals", "data"]));
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<unknown>("/api/v1/budgets"),
      apiFetch<unknown>("/api/v1/goals"),
    ])
      .then(([budgetRes, goalRes]) => {
        if (!active) return;
        setBudgets(extractArray<BudgetItem>(budgetRes, ["items", "budgets", "data"]));
        setGoals(extractArray<SavingsGoalItem>(goalRes, ["items", "goals", "data"]));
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

  async function handleSaveBudget(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const limitMinor = parseTurkishMoneyToMinor(budgetLimitText, budgetCurrency);
    if (limitMinor === null || limitMinor <= 0) {
      setError("Geçerli ve pozitif bir bütçe limiti girin.");
      return;
    }
    setSavingBudget(true);
    try {
      await apiFetch("/api/v1/budgets", {
        method: "POST",
        body: JSON.stringify({
          period_month: budgetMonth.length === 7 ? `${budgetMonth}-01` : budgetMonth,
          category_slug: budgetCategory,
          limit_minor: limitMinor,
          currency: budgetCurrency,
        }),
      });
      setBudgetModalOpen(false);
      setBudgetLimitText("");
      setNotice("Bütçe limiti kaydedildi.");
      await loadAll();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSavingBudget(false);
    }
  }

  async function handleDeleteBudget(id: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/budgets/${id}`, { method: "DELETE" });
      setNotice("Bütçe silindi.");
      await loadAll();
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }

  async function handleSaveGoal(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const targetMinor = parseTurkishMoneyToMinor(goalTargetText, goalCurrency);
    const currentMinor = parseTurkishMoneyToMinor(goalCurrentText || "0", goalCurrency);
    if (!goalName.trim()) {
      setError("Hedef adı boş olamaz.");
      return;
    }
    if (targetMinor === null || targetMinor <= 0) {
      setError("Geçerli ve pozitif bir hedef tutarı girin.");
      return;
    }
    if (currentMinor === null || currentMinor < 0) {
      setError("Mevcut birikim tutarı geçersiz.");
      return;
    }
    setSavingGoal(true);
    try {
      await apiFetch("/api/v1/goals", {
        method: "POST",
        body: JSON.stringify({
          name: goalName.trim(),
          target_minor: targetMinor,
          current_minor: currentMinor,
          currency: goalCurrency,
          target_date: goalDate,
        }),
      });
      setGoalModalOpen(false);
      setGoalName("");
      setGoalTargetText("");
      setGoalCurrentText("0");
      setNotice("Tasarruf hedefi oluşturuldu.");
      await loadAll();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSavingGoal(false);
    }
  }

  async function handleDeleteGoal(id: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/goals/${id}`, { method: "DELETE" });
      setNotice("Tasarruf hedefi silindi.");
      await loadAll();
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }

  const expenseCategories = DEFAULT_CATEGORIES.filter((c) => c.kind !== "income");

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">
            Bütçe &amp; Hedefler
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Kategori harcama limitlerinizi ve tasarruf hedeflerinizi takip edin.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setBudgetModalOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Bütçe Limiti Ekle
          </Button>
          <Button variant="primary" onClick={() => setGoalModalOpen(true)}>
            <Target className="h-4 w-4" aria-hidden="true" />
            Tasarruf Hedefi Ekle
          </Button>
        </div>
      </div>

      {notice ? <Alert variant="success">{notice}</Alert> : null}
      {error ? <Alert variant="danger">{error}</Alert> : null}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-36 w-full rounded-xl" />
          ))}
        </div>
      ) : (
        <>
          {/* Budgets Section */}
          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-[#0F2342] flex items-center gap-2">
                <PiggyBank className="h-5 w-5 text-[#1D4ED8]" aria-hidden="true" />
                Kategori Bütçeleri
              </h2>
              <DeterministicBadge />
            </div>

            {budgets.length === 0 ? (
              <Card className="p-8 text-center text-sm text-slate-500">
                Henüz aylık bütçe limiti tanımlamadınız. &quot;Bütçe Limiti Ekle&quot;
                butonuyla başlayabilirsiniz.
              </Card>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {budgets.map((b) => {
                  const spent = b.spent_minor ?? 0;
                  const pct =
                    b.limit_minor > 0 ? Math.trunc((spent * 100) / b.limit_minor) : 0;
                  const tone =
                    pct > 100 ? "danger" : pct >= 85 ? "warning" : "positive";
                  return (
                    <Card key={b.id}>
                      <CardHeader className="flex-row items-start justify-between gap-2 pb-2">
                        <div>
                          <CardTitle>
                            {b.category_name_tr || getCategoryLabel(b.category_slug)}
                          </CardTitle>
                          <CardDescription>Dönem: {b.period_month.slice(0, 7)}</CardDescription>
                        </div>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`${getCategoryLabel(b.category_slug)} bütçesini sil`}
                          onClick={() => void handleDeleteBudget(b.id)}
                        >
                          <Trash2 className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
                        </Button>
                      </CardHeader>
                      <CardContent className="space-y-3">
                        <div className="flex items-baseline justify-between gap-2 text-sm tabular-nums">
                          <span className="font-semibold text-[#0F2342]">
                            {formatMoneyMinor(spent, b.currency)}
                          </span>
                          <span className="text-slate-500">
                            Limit: {formatMoneyMinor(b.limit_minor, b.currency)}
                          </span>
                        </div>
                        <Progress
                          value={pct}
                          tone={tone}
                          label={`${getCategoryLabel(b.category_slug)} bütçe kullanımı`}
                        />
                        <div className="flex items-center justify-between text-xs tabular-nums">
                          <span
                            className={`font-semibold ${
                              pct > 100 ? "text-[#B91C1C]" : "text-slate-600"
                            }`}
                          >
                            %{pct} kullanım
                          </span>
                          <span className="text-slate-500">
                            {spent > b.limit_minor
                              ? `${formatMoneyMinor(spent - b.limit_minor, b.currency)} aşım`
                              : `${formatMoneyMinor(b.limit_minor - spent, b.currency)} kaldı`}
                          </span>
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            )}
          </section>

          {/* Savings Goals Section */}
          <section className="space-y-4">
            <h2 className="text-lg font-semibold text-[#0F2342] flex items-center gap-2">
              <Target className="h-5 w-5 text-[#0F766E]" aria-hidden="true" />
              Tasarruf Hedefleri
            </h2>

            {goals.length === 0 ? (
              <Card className="p-8 text-center text-sm text-slate-500">
                Henüz bir tasarruf hedefi eklemediniz. Örn. 3 ay içinde 20.000,00 TL.
              </Card>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {goals.map((g) => {
                  const remaining =
                    g.remaining_minor ?? Math.max(0, g.target_minor - g.current_minor);
                  const monthsLeft = g.target_date
                    ? computeMonthsRemaining(g.target_date)
                    : (g.estimated_months_to_goal ?? 1);
                  // Pure integer ceiling division for required monthly saving
                  const reqMonthly =
                    g.monthly_contribution_minor ??
                    (remaining > 0
                      ? Math.trunc((remaining + monthsLeft - 1) / monthsLeft)
                      : 0);
                  const pct =
                    g.target_minor > 0
                      ? Math.trunc((g.current_minor * 100) / g.target_minor)
                      : 0;

                  return (
                    <Card key={g.id}>
                      <CardHeader className="flex-row items-start justify-between gap-2 pb-2">
                        <div>
                          <CardTitle>{g.name}</CardTitle>
                          <CardDescription>
                            Hedef tarihi: {g.target_date ? formatDateTr(g.target_date) : "Belirtilmedi"}
                          </CardDescription>
                        </div>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`${g.name} hedefini sil`}
                          onClick={() => void handleDeleteGoal(g.id)}
                        >
                          <Trash2 className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
                        </Button>
                      </CardHeader>
                      <CardContent className="space-y-3">
                        <div className="flex items-baseline justify-between gap-2 text-sm tabular-nums">
                          <span className="font-semibold text-[#0F766E]">
                            {formatMoneyMinor(g.current_minor, g.currency)}
                          </span>
                          <span className="text-slate-500">
                            Hedef: {formatMoneyMinor(g.target_minor, g.currency)}
                          </span>
                        </div>
                        <Progress
                          value={pct}
                          tone={pct >= 100 ? "positive" : "default"}
                          label={`${g.name} hedef ilerlemesi`}
                        />
                        <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3 text-xs tabular-nums">
                          <div>
                            <p className="text-slate-500">Kalan Tutar</p>
                            <p className="mt-0.5 font-semibold text-[#0F2342]">
                              {formatMoneyMinor(remaining, g.currency)}
                            </p>
                          </div>
                          <div>
                            <p className="text-slate-500">Gereken Aylık Birikim</p>
                            <p className="mt-0.5 font-semibold text-[#1D4ED8]">
                              {formatMoneyMinor(reqMonthly, g.currency)}
                            </p>
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            )}
          </section>
        </>
      )}

      {/* Budget Modal */}
      <Modal
        open={budgetModalOpen}
        onClose={() => setBudgetModalOpen(false)}
        title="Yeni Kategori Bütçesi"
      >
        <form onSubmit={handleSaveBudget} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="budget-month" className="block text-sm font-medium text-slate-800">
                Ay (YYYY-AA)
              </label>
              <Input
                id="budget-month"
                type="month"
                required
                value={budgetMonth}
                onChange={(e) => setBudgetMonth(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="budget-currency" className="block text-sm font-medium text-slate-800">
                Para Birimi
              </label>
              <Select
                id="budget-currency"
                value={budgetCurrency}
                onChange={(e) => setBudgetCurrency(e.target.value as SupportedCurrency)}
              >
                {CURRENCIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="budget-cat" className="block text-sm font-medium text-slate-800">
              Kategori
            </label>
            <Select
              id="budget-cat"
              value={budgetCategory}
              onChange={(e) => setBudgetCategory(e.target.value)}
            >
              {expenseCategories.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>

          <MoneyInput
            id="budget-limit"
            label="Aylık Limit"
            required
            value={budgetLimitText}
            onChange={setBudgetLimitText}
            currency={budgetCurrency}
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setBudgetModalOpen(false)}>
              Vazgeç
            </Button>
            <Button type="submit" loading={savingBudget}>
              Kaydet
            </Button>
          </div>
        </form>
      </Modal>

      {/* Goal Modal */}
      <Modal
        open={goalModalOpen}
        onClose={() => setGoalModalOpen(false)}
        title="Yeni Tasarruf Hedefi"
      >
        <form onSubmit={handleSaveGoal} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="goal-name" className="block text-sm font-medium text-slate-800">
              Hedef Adı
            </label>
            <Input
              id="goal-name"
              required
              placeholder="Örn. Acil Durum Fonu"
              value={goalName}
              onChange={(e) => setGoalName(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="goal-currency" className="block text-sm font-medium text-slate-800">
                Para Birimi
              </label>
              <Select
                id="goal-currency"
                value={goalCurrency}
                onChange={(e) => setGoalCurrency(e.target.value as SupportedCurrency)}
              >
                {CURRENCIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="goal-date" className="block text-sm font-medium text-slate-800">
                Hedef Tarihi
              </label>
              <Input
                id="goal-date"
                type="date"
                required
                value={goalDate}
                onChange={(e) => setGoalDate(e.target.value)}
              />
            </div>
          </div>

          <MoneyInput
            id="goal-target"
            label="Hedef Tutar"
            required
            value={goalTargetText}
            onChange={setGoalTargetText}
            currency={goalCurrency}
          />

          <MoneyInput
            id="goal-current"
            label="Mevcut Birikim"
            value={goalCurrentText}
            onChange={setGoalCurrentText}
            currency={goalCurrency}
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setGoalModalOpen(false)}>
              Vazgeç
            </Button>
            <Button type="submit" loading={savingGoal}>
              Oluştur
            </Button>
          </div>
        </form>
      </Modal>

      <DisclaimerBanner compact />
    </div>
  );
}
