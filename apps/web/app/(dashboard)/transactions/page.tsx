"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowLeftRight,
  Pencil,
  Plus,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { DisclaimerBanner } from "@/components/finance/Badges";
import { MoneyInput } from "@/components/finance/MoneyInput";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, extractArray, getErrorMessage } from "@/lib/api";
import {
  CURRENCIES,
  DEFAULT_CATEGORIES,
  getCategoryLabel,
  TRANSACTION_TYPE_LABELS,
} from "@/lib/constants";
import {
  formatDateTr,
  formatMoneyMinor,
  minorToTurkishInput,
  parseTurkishMoneyToMinor,
  type SupportedCurrency,
} from "@/lib/money";
import type { TransactionItem, TransactionType } from "@/lib/types";
import { getTodayIsoDate } from "@/lib/utils";

interface TxFormState {
  type: TransactionType;
  amountText: string;
  currency: SupportedCurrency;
  category_slug: string;
  description: string;
  occurred_on: string;
}

const emptyForm: TxFormState = {
  type: "expense",
  amountText: "",
  currency: "TRY",
  category_slug: "market_gida",
  description: "",
  occurred_on: getTodayIsoDate(),
};

export default function TransactionsPage() {
  const [items, setItems] = React.useState<TransactionItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = React.useState("");
  const [typeFilter, setTypeFilter] = React.useState<string>("all");
  const [categoryFilter, setCategoryFilter] = React.useState<string>("all");

  // Modal state
  const [modalOpen, setModalOpen] = React.useState(false);
  const [editingItem, setEditingItem] = React.useState<TransactionItem | null>(null);
  const [form, setForm] = React.useState<TxFormState>(emptyForm);
  const [formError, setFormError] = React.useState<string | null>(null);
  const [saving, setSaving] = React.useState(false);

  // Delete confirmation modal
  const [deleteTarget, setDeleteTarget] = React.useState<TransactionItem | null>(null);
  const [deleting, setDeleting] = React.useState(false);

  const loadTransactions = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await apiFetch<unknown>("/api/v1/transactions");
      setItems(extractArray<TransactionItem>(payload, ["items", "transactions", "data"]));
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    let active = true;
    apiFetch<unknown>("/api/v1/transactions")
      .then((payload) => {
        if (!active) return;
        setItems(extractArray<TransactionItem>(payload, ["items", "transactions", "data"]));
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

  const filteredItems = React.useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (typeFilter !== "all" && item.type !== typeFilter) return false;
      if (categoryFilter !== "all" && item.category_slug !== categoryFilter) return false;
      if (q) {
        const catName = (
          item.category_name_tr || getCategoryLabel(item.category_slug)
        ).toLowerCase();
        if (
          !item.description.toLowerCase().includes(q) &&
          !catName.includes(q)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [items, searchQuery, typeFilter, categoryFilter]);

  function openCreateModal() {
    setEditingItem(null);
    setForm({ ...emptyForm, occurred_on: getTodayIsoDate() });
    setFormError(null);
    setModalOpen(true);
  }

  function openEditModal(item: TransactionItem) {
    setEditingItem(item);
    setForm({
      type: item.type,
      amountText: minorToTurkishInput(item.amount_minor, item.currency),
      currency: item.currency,
      category_slug: item.category_slug,
      description: item.description,
      occurred_on: item.occurred_on.slice(0, 10),
    });
    setFormError(null);
    setModalOpen(true);
  }

  async function handleSave(event: React.FormEvent) {
    event.preventDefault();
    setFormError(null);
    setNotice(null);

    const minor = parseTurkishMoneyToMinor(form.amountText, form.currency);
    if (minor === null || minor <= 0) {
      setFormError("Lütfen pozitif ve geçerli bir Türkçe tutar girin (örn. 1.250,50).");
      return;
    }
    if (form.description.trim().length < 2) {
      setFormError("Açıklama en az 2 karakter olmalıdır.");
      return;
    }
    if (!form.occurred_on) {
      setFormError("Lütfen geçerli bir tarih seçin.");
      return;
    }

    setSaving(true);
    try {
      const payload = {
        type: form.type,
        amount_minor: minor,
        currency: form.currency,
        category_slug: form.category_slug,
        description: form.description.trim(),
        occurred_on: form.occurred_on,
      };
      if (editingItem) {
        await apiFetch(`/api/v1/transactions/${editingItem.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        setNotice("İşlem güncellendi.");
      } else {
        await apiFetch("/api/v1/transactions", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setNotice("Yeni işlem kaydedildi.");
      }
      setModalOpen(false);
      await loadTransactions();
    } catch (err) {
      setFormError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/transactions/${deleteTarget.id}`, {
        method: "DELETE",
      });
      setDeleteTarget(null);
      setNotice("İşlem silindi.");
      await loadTransactions();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setDeleting(false);
    }
  }

  function typeBadgeVariant(type: TransactionType) {
    if (type === "income") return "positive" as const;
    if (type === "debt_payment") return "warning" as const;
    if (type === "saving") return "info" as const;
    return "neutral" as const;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">İşlemler</h1>
          <p className="mt-1 text-sm text-slate-600">
            Gelir, gider, borç ödemesi ve tasarruf kayıtlarınızı yönetin.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/transactions/import"
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-4 text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            <Upload className="h-4 w-4" aria-hidden="true" />
            CSV İçe Aktar
          </Link>
          <Button variant="primary" onClick={openCreateModal}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Yeni İşlem Ekle
          </Button>
        </div>
      </div>

      {notice ? <Alert variant="success">{notice}</Alert> : null}
      {error ? <Alert variant="danger">{error}</Alert> : null}

      {/* Filter Bar */}
      <Card>
        <CardContent className="p-4 grid grid-cols-1 gap-3 sm:grid-cols-12">
          <div className="relative sm:col-span-6">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <Input
              aria-label="İşlem ara"
              placeholder="Açıklama veya kategori ara..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-9"
            />
          </div>
          <div className="sm:col-span-3">
            <Select
              aria-label="İşlem türü filtresi"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
            >
              <option value="all">Tüm Türler</option>
              <option value="income">Gelir</option>
              <option value="expense">Gider</option>
              <option value="debt_payment">Borç / Kredi</option>
              <option value="saving">Tasarruf</option>
            </Select>
          </div>
          <div className="sm:col-span-3">
            <Select
              aria-label="Kategori filtresi"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="all">Tüm Kategoriler</option>
              {DEFAULT_CATEGORIES.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>
        </CardContent>
      </Card>

      {loading ? (
        <div className="space-y-2.5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-14 w-full rounded-xl" />
          ))}
        </div>
      ) : filteredItems.length === 0 ? (
        <Card className="p-10 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-slate-100 text-[#0F2342]">
            <ArrowLeftRight className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="mt-4 text-base font-semibold text-[#0F2342]">
            Kayıtlı işlem bulunamadı
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Manuel işlem ekleyebilir, CSV yükleyebilir veya AI analiz çıktısından
            işlemleri onaylayarak aktarabilirsiniz.
          </p>
          <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
            <Button onClick={openCreateModal}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              İlk İşlemi Ekle
            </Button>
          </div>
        </Card>
      ) : (
        <>
          {/* Desktop Table */}
          <Card className="hidden md:block overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 border-b border-[#E2E8F0] text-xs uppercase text-slate-500">
                  <tr>
                    <th className="py-3 px-4 font-medium">Tarih</th>
                    <th className="py-3 px-4 font-medium">Açıklama</th>
                    <th className="py-3 px-4 font-medium">Tür</th>
                    <th className="py-3 px-4 font-medium">Kategori</th>
                    <th className="py-3 px-4 text-right font-medium">Tutar</th>
                    <th className="py-3 px-4 text-right font-medium">İşlemler</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {filteredItems.map((tx) => {
                    const isIncome = tx.type === "income";
                    return (
                      <tr key={tx.id} className="hover:bg-slate-50/70">
                        <td className="py-3 px-4 text-xs text-slate-500 tabular-nums whitespace-nowrap">
                          {formatDateTr(tx.occurred_on)}
                        </td>
                        <td className="py-3 px-4 font-medium text-slate-900">
                          {tx.description}
                        </td>
                        <td className="py-3 px-4">
                          <Badge variant={typeBadgeVariant(tx.type)}>
                            {TRANSACTION_TYPE_LABELS[tx.type]}
                          </Badge>
                        </td>
                        <td className="py-3 px-4 text-slate-600">
                          {tx.category_name_tr || getCategoryLabel(tx.category_slug)}
                        </td>
                        <td
                          className={`py-3 px-4 text-right font-semibold tabular-nums whitespace-nowrap ${
                            isIncome ? "text-[#0F766E]" : "text-[#0F2342]"
                          }`}
                        >
                          {isIncome ? "+" : "-"}
                          {formatMoneyMinor(tx.amount_minor, tx.currency)}
                        </td>
                        <td className="py-3 px-4 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`${tx.description} düzenle`}
                              onClick={() => openEditModal(tx)}
                            >
                              <Pencil className="h-4 w-4 text-slate-600" aria-hidden="true" />
                            </Button>
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`${tx.description} sil`}
                              onClick={() => setDeleteTarget(tx)}
                            >
                              <Trash2 className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Mobile Card List */}
          <div className="space-y-3 md:hidden">
            {filteredItems.map((tx) => {
              const isIncome = tx.type === "income";
              return (
                <Card key={tx.id} className="p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900 truncate">
                        {tx.description}
                      </p>
                      <p className="text-xs text-slate-500 tabular-nums">
                        {formatDateTr(tx.occurred_on)} ·{" "}
                        {tx.category_name_tr || getCategoryLabel(tx.category_slug)}
                      </p>
                    </div>
                    <p
                      className={`text-sm font-bold tabular-nums shrink-0 ${
                        isIncome ? "text-[#0F766E]" : "text-[#0F2342]"
                      }`}
                    >
                      {isIncome ? "+" : "-"}
                      {formatMoneyMinor(tx.amount_minor, tx.currency)}
                    </p>
                  </div>
                  <div className="flex items-center justify-between pt-1 border-t border-[#E2E8F0]">
                    <Badge variant={typeBadgeVariant(tx.type)}>
                      {TRANSACTION_TYPE_LABELS[tx.type]}
                    </Badge>
                    <div className="flex items-center gap-1">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => openEditModal(tx)}
                      >
                        <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        Düzenle
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-[#B91C1C]"
                        onClick={() => setDeleteTarget(tx)}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Sil
                      </Button>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>
        </>
      )}

      {/* Create / Edit Modal */}
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingItem ? "İşlemi Düzenle" : "Yeni Manuel İşlem"}
        description="Tutarlar kuruş hassasiyetiyle tamsayı olarak saklanır."
      >
        <form onSubmit={handleSave} className="space-y-4">
          {formError ? <Alert variant="danger">{formError}</Alert> : null}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="tx-type" className="block text-sm font-medium text-slate-800">
                İşlem Türü
              </label>
              <Select
                id="tx-type"
                value={form.type}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, type: e.target.value as TransactionType }))
                }
              >
                <option value="income">Gelir</option>
                <option value="expense">Gider</option>
                <option value="debt_payment">Borç / Kredi Ödemesi</option>
                <option value="saving">Tasarruf / Birikim</option>
              </Select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="tx-currency"
                className="block text-sm font-medium text-slate-800"
              >
                Para Birimi
              </label>
              <Select
                id="tx-currency"
                value={form.currency}
                onChange={(e) =>
                  setForm((prev) => ({
                    ...prev,
                    currency: e.target.value as SupportedCurrency,
                  }))
                }
              >
                {CURRENCIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <MoneyInput
            id="tx-amount"
            label="Tutar"
            required
            value={form.amountText}
            onChange={(val) => setForm((prev) => ({ ...prev, amountText: val }))}
            currency={form.currency}
          />

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label
                htmlFor="tx-category"
                className="block text-sm font-medium text-slate-800"
              >
                Kategori
              </label>
              <Select
                id="tx-category"
                value={form.category_slug}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, category_slug: e.target.value }))
                }
              >
                {DEFAULT_CATEGORIES.map((c) => (
                  <option key={c.slug} value={c.slug}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="tx-date" className="block text-sm font-medium text-slate-800">
                Tarih
              </label>
              <Input
                id="tx-date"
                type="date"
                required
                value={form.occurred_on}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, occurred_on: e.target.value }))
                }
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="tx-desc" className="block text-sm font-medium text-slate-800">
              Açıklama
            </label>
            <Input
              id="tx-desc"
              required
              placeholder="Örn. Aylık market alışverişi"
              value={form.description}
              onChange={(e) =>
                setForm((prev) => ({ ...prev, description: e.target.value }))
              }
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setModalOpen(false)}>
              Vazgeç
            </Button>
            <Button type="submit" variant="primary" loading={saving}>
              {editingItem ? "Güncelle" : "Kaydet"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="İşlemi Silmeyi Onayla"
        description="Bu işlem kalıcı olarak silinecektir."
      >
        <div className="space-y-4">
          {deleteTarget ? (
            <p className="text-sm text-slate-700">
              <strong>{deleteTarget.description}</strong> (
              {formatMoneyMinor(deleteTarget.amount_minor, deleteTarget.currency)})
              kaydını silmek istediğinize emin misiniz?
            </p>
          ) : null}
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
