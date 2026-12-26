"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  ShieldAlert,
  Upload,
} from "lucide-react";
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
import { Select } from "@/components/ui/select";
import { apiFetch, getErrorMessage } from "@/lib/api";
import { CURRENCIES, getCategoryLabel } from "@/lib/constants";
import { SAMPLE_TURKISH_CSV } from "@/lib/csv";
import { formatDateTr, formatMoneyMinor, type SupportedCurrency } from "@/lib/money";
import type { ImportPreviewResponse } from "@/lib/types";

const STEP_LABELS = [
  "1. Dosya Seç",
  "2. Biçim Doğrula",
  "3. Önizleme & Güvenlik",
  "4. Onay & Kayıt",
];

export default function CsvImportPage() {
  const [step, setStep] = React.useState<1 | 2 | 3 | 4>(1);
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [defaultCurrency, setDefaultCurrency] = React.useState<SupportedCurrency>("TRY");
  const [preview, setPreview] = React.useState<ImportPreviewResponse | null>(null);
  const [uploading, setUploading] = React.useState(false);
  const [confirmChecked, setConfirmChecked] = React.useState(false);
  const [committing, setCommitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [commitResult, setCommitResult] = React.useState<string | null>(null);

  function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
    setError(null);
    const file = event.target.files?.[0];
    if (!file) return;
    if (file.size > 4 * 1024 * 1024) {
      setError("Dosya boyutu en fazla 4 MB olabilir.");
      return;
    }
    setSelectedFile(file);
    setStep(2);
  }

  function handleUseSample() {
    setError(null);
    const sampleFile = new File(["\uFEFF" + SAMPLE_TURKISH_CSV], "ornek-finans-ekstre.csv", {
      type: "text/csv;charset=utf-8",
    });
    setSelectedFile(sampleFile);
    setStep(2);
  }

  function handleDownloadSample() {
    const blob = new Blob(["\uFEFF" + SAMPLE_TURKISH_CSV], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ornek-finans-ekstre.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async function handleRequestPreview() {
    if (!selectedFile) return;
    setUploading(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("currency", defaultCurrency);
      const res = await apiFetch<ImportPreviewResponse>("/api/v1/imports/preview", {
        method: "POST",
        body: formData,
      });
      setPreview(res);
      setConfirmChecked(false);
      setStep(3);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setUploading(false);
    }
  }

  async function handleCommit() {
    if (!preview || !confirmChecked) return;
    setCommitting(true);
    setError(null);
    try {
      const res = await apiFetch<{
        committed_transactions: number;
        skipped_duplicates: number;
      }>(`/api/v1/imports/${preview.id}/confirm`, {
        method: "POST",
      });
      setCommitResult(
        `${res.committed_transactions} geçerli işlem defterinize kaydedildi` +
          (res.skipped_duplicates > 0
            ? ` (${res.skipped_duplicates} mükerrer satır atlandı).`
            : "."),
      );
      setStep(4);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setCommitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <Link
          href="/transactions"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-[#0F2342]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          İşlemler listesine dön
        </Link>
        <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">
          CSV İçe Aktarma Sihirbazı
        </h1>
        <p className="text-sm text-slate-600">
          Banka veya bütçe dosyalarınız sunucu tarafında formül enjeksiyonu, Türkçe
          sayı biçimi ve mükerrer kayıtlara karşı doğrulanarak onayınızla kaydedilir.
        </p>
      </div>

      {/* Stepper */}
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {STEP_LABELS.map((label, idx) => {
          const stepNum = idx + 1;
          const active = step === stepNum;
          const done = step > stepNum;
          return (
            <li
              key={label}
              className={`rounded-lg border px-3 py-2.5 text-xs font-semibold text-center ${
                done
                  ? "border-teal-200 bg-teal-50 text-[#0F766E]"
                  : active
                    ? "border-[#1D4ED8] bg-blue-50 text-[#1D4ED8]"
                    : "border-[#E2E8F0] bg-white text-slate-500"
              }`}
            >
              {label}
            </li>
          );
        })}
      </ol>

      {error ? <Alert variant="danger">{error}</Alert> : null}

      {step === 1 ? (
        <Card>
          <CardHeader>
            <CardTitle>CSV Dosyası Seçin</CardTitle>
            <CardDescription>
              Noktalı virgül (;) veya virgül (,) ayraçlı UTF-8 CSV dosyaları desteklenir
              (maks. 4 MB).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <label
              htmlFor="csv-upload"
              className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#CBD5E1] bg-slate-50/70 px-6 py-12 text-center cursor-pointer hover:border-[#1D4ED8] hover:bg-blue-50/30 transition-colors"
            >
              <Upload className="h-8 w-8 text-[#1D4ED8]" aria-hidden="true" />
              <p className="mt-3 text-sm font-semibold text-[#0F2342]">
                CSV dosyası yüklemek için tıklayın
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Önerilen sütunlar: Tarih, Açıklama, Tutar, Para Birimi, Tür
              </p>
              <input
                id="csv-upload"
                type="file"
                accept=".csv,text/csv"
                className="sr-only"
                onChange={handleFileChange}
              />
            </label>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <Button variant="outline" size="sm" onClick={handleDownloadSample}>
                <Download className="h-4 w-4" aria-hidden="true" />
                Örnek Türkçe CSV İndir
              </Button>
              <Button variant="secondary" size="sm" onClick={handleUseSample}>
                <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
                Örnek Dosyayı Sihirbazda Aç
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {step === 2 && selectedFile ? (
        <Card>
          <CardHeader>
            <CardTitle>Dosya Ayarları ({selectedFile.name})</CardTitle>
            <CardDescription>
              Sunucu önizlemesi UTF-8 kodlamasını, ayırıcıyı (`,` / `;`) ve formül
              enjeksiyonlarını otomatik algılar ve temizler.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-slate-800">
                  Varsayılan Para Birimi
                </label>
                <Select
                  value={defaultCurrency}
                  onChange={(e) => setDefaultCurrency(e.target.value as SupportedCurrency)}
                >
                  {CURRENCIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] bg-slate-50 p-3 text-xs text-slate-600 leading-relaxed">
                <strong>Güvenlik kontrolü:</strong> Dosya boyutu{" "}
                {(selectedFile.size / 1024).toFixed(1)} KB. `=`, `+`, `-`, `@` ile
                başlayan hücreler otomatik etkisizleştirilir.
              </div>
            </div>

            <div className="flex justify-between pt-2">
              <Button variant="outline" onClick={() => setStep(1)}>
                <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                Geri
              </Button>
              <Button
                variant="accent"
                loading={uploading}
                onClick={() => void handleRequestPreview()}
              >
                Güvenli Önizleme Oluştur
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {step === 3 && preview ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card className="p-4">
              <p className="text-xs text-slate-500">Toplam Satır</p>
              <p className="text-xl font-bold text-[#0F2342] tabular-nums">
                {preview.total_rows}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Geçerli</p>
              <p className="text-xl font-bold text-[#0F766E] tabular-nums">
                {preview.valid_rows}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Hatalı</p>
              <p className="text-xl font-bold text-[#B91C1C] tabular-nums">
                {preview.error_rows}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Mükerrer</p>
              <p className="text-xl font-bold text-[#B45309] tabular-nums">
                {preview.duplicate_rows}
              </p>
            </Card>
          </div>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 border-b border-[#E2E8F0] text-xs uppercase text-slate-500">
                  <tr>
                    <th className="py-2.5 px-3 font-medium">#</th>
                    <th className="py-2.5 px-3 font-medium">Durum</th>
                    <th className="py-2.5 px-3 font-medium">Tarih</th>
                    <th className="py-2.5 px-3 font-medium">Açıklama</th>
                    <th className="py-2.5 px-3 font-medium">Kategori</th>
                    <th className="py-2.5 px-3 text-right font-medium">Tutar</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {preview.preview_rows.map((row, idx) => {
                    const status = (row.status ?? "valid").toLowerCase();
                    const rowCurrency = (row.currency ?? preview.currency).toUpperCase();
                    const dateVal = row.occurred_on ?? row.date ?? "";
                    const sanitized = Boolean(row.formula_sanitized || row.sanitized);
                    return (
                      <tr key={row.row_number ?? row.row_index ?? idx}>
                        <td className="py-2.5 px-3 text-xs text-slate-500 tabular-nums">
                          {row.row_number ?? row.row_index ?? idx + 1}
                        </td>
                        <td className="py-2.5 px-3">
                          <div className="flex flex-wrap gap-1">
                            {status === "valid" ? (
                              <Badge variant="positive">
                                <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                                Geçerli
                              </Badge>
                            ) : status === "duplicate" ? (
                              <Badge variant="warning">
                                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                                Mükerrer
                              </Badge>
                            ) : (
                              <Badge variant="danger">Hatalı</Badge>
                            )}
                            {sanitized ? (
                              <Badge variant="info">
                                <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                                Formül temizlendi
                              </Badge>
                            ) : null}
                          </div>
                        </td>
                        <td className="py-2.5 px-3 text-xs tabular-nums whitespace-nowrap">
                          {dateVal ? formatDateTr(dateVal) : "—"}
                        </td>
                        <td className="py-2.5 px-3">
                          <p className="font-medium text-slate-800">
                            {row.description ?? "—"}
                          </p>
                          {row.error ? (
                            <p className="text-xs text-[#B91C1C] mt-0.5">{row.error}</p>
                          ) : null}
                        </td>
                        <td className="py-2.5 px-3 text-xs text-slate-600">
                          {getCategoryLabel(row.category_slug)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-semibold tabular-nums whitespace-nowrap">
                          {typeof row.amount_minor === "number"
                            ? formatMoneyMinor(row.amount_minor, rowCurrency)
                            : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          <Card className="p-5 space-y-4">
            <label className="flex items-start gap-2.5 text-sm text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={confirmChecked}
                onChange={(e) => setConfirmChecked(e.target.checked)}
                className="mt-1 h-4 w-4 rounded border-slate-300 text-[#1D4ED8]"
              />
              <span>
                Önizlemedeki <strong>{preview.valid_rows} geçerli</strong> kaydın
                defterime eklenmesini onaylıyorum (hatalı ve mükerrer satırlar
                atlanacaktır).
              </span>
            </label>

            <div className="flex flex-wrap justify-between gap-2">
              <Button variant="outline" onClick={() => setStep(2)}>
                <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                Geri
              </Button>
              <Button
                variant="primary"
                loading={committing}
                disabled={!confirmChecked || preview.valid_rows === 0}
                onClick={() => void handleCommit()}
              >
                Onayla ve {preview.valid_rows} İşlemi Kaydet
              </Button>
            </div>
          </Card>
        </div>
      ) : null}

      {step === 4 ? (
        <Card className="p-10 text-center space-y-4">
          <CheckCircle2
            className="mx-auto h-12 w-12 text-[#0F766E]"
            aria-hidden="true"
          />
          <h2 className="text-lg font-semibold text-[#0F2342]">
            İçe Aktarma Tamamlandı
          </h2>
          <p className="text-sm text-slate-600">{commitResult}</p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Link
              href="/transactions"
              className="inline-flex h-10 items-center rounded-lg bg-[#0F2342] px-5 text-sm font-medium text-white hover:bg-[#17325C]"
            >
              İşlemleri Görüntüle
            </Link>
            <Button
              variant="outline"
              onClick={() => {
                setStep(1);
                setSelectedFile(null);
                setPreview(null);
                setCommitResult(null);
              }}
            >
              Yeni Dosya Yükle
            </Button>
          </div>
        </Card>
      ) : null}

      <DisclaimerBanner compact />
    </div>
  );
}
