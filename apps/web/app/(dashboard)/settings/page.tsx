"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Download, Save, ShieldCheck, Trash2 } from "lucide-react";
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
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, extractArray, getErrorMessage } from "@/lib/api";
import { CURRENCIES } from "@/lib/constants";
import type { SupportedCurrency } from "@/lib/money";
import type { PrivacyConsentItem, UserProfile } from "@/lib/types";

export default function SettingsPage() {
  const router = useRouter();
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const [email, setEmail] = React.useState("");
  const [displayName, setDisplayName] = React.useState("");
  const [preferredCurrency, setPreferredCurrency] = React.useState<SupportedCurrency>("TRY");
  const [locale, setLocale] = React.useState("tr-TR");
  const [aiConsent, setAiConsent] = React.useState(false);
  const [kvkkConsent, setKvkkConsent] = React.useState(false);
  const [saving, setSaving] = React.useState(false);

  // Export & Delete
  const [exporting, setExporting] = React.useState(false);
  const [deleteConfirmChecked, setDeleteConfirmChecked] = React.useState(false);
  const [deleting, setDeleting] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<UserProfile | { user: UserProfile }>("/api/v1/auth/me"),
      apiFetch<unknown>("/api/v1/privacy/consents").catch(() => []),
    ])
      .then(([profileRes, consentsRes]) => {
        if (!active) return;
        const p =
          "user" in profileRes && profileRes.user
            ? profileRes.user
            : (profileRes as UserProfile);
        setEmail(p.email ?? "");
        setDisplayName(p.display_name ?? "");
        setPreferredCurrency(p.preferred_currency ?? "TRY");
        setLocale(p.locale ?? "tr-TR");

        const consents = extractArray<PrivacyConsentItem>(consentsRes);
        const kvkk = consents.find((c) => c.consent_type === "kvkk_notice");
        const ai = consents.find((c) => c.consent_type === "ai_processing");
        if (kvkk) setKvkkConsent(kvkk.granted);
        if (ai) setAiConsent(ai.granted);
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

  async function handleSaveProfile(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await Promise.all([
        apiFetch("/api/v1/auth/profile", {
          method: "PATCH",
          body: JSON.stringify({
            display_name: displayName.trim() || "Kullanıcı",
            preferred_currency: preferredCurrency,
            locale,
          }),
        }),
        apiFetch("/api/v1/privacy/consents", {
          method: "POST",
          body: JSON.stringify({
            consent_type: "kvkk_notice",
            version: "1.0",
            granted: kvkkConsent,
          }),
        }),
        apiFetch("/api/v1/privacy/consents", {
          method: "POST",
          body: JSON.stringify({
            consent_type: "ai_processing",
            version: "1.0",
            granted: aiConsent,
          }),
        }),
      ]);
      setNotice("Profil ve gizlilik tercihleriniz güncellendi.");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleExportJson() {
    setExporting(true);
    setError(null);
    setNotice(null);
    try {
      const data = await apiFetch<unknown>("/api/v1/privacy/export", {
        method: "POST",
      });
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: "application/json;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ai-finance-veri-disa-aktarim.json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setNotice("Tüm verileriniz JSON dosyası olarak indirildi.");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setExporting(false);
    }
  }

  async function handleDeleteAccount() {
    if (!deleteConfirmChecked) return;
    setDeleting(true);
    setError(null);
    try {
      await apiFetch("/api/v1/privacy/account", { method: "DELETE" });
      await apiFetch("/api/v1/auth/logout", { method: "POST" }).catch(() => undefined);
      router.push("/");
      router.refresh();
    } catch (err) {
      setError(getErrorMessage(err));
      setDeleting(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#0F2342]">Ayarlar</h1>
        <p className="mt-1 text-sm text-slate-600">
          Profil tercihlerinizi, KVKK / AI veri işleme rızalarınızı ve veri haklarınızı
          yönetin.
        </p>
      </div>

      {notice ? <Alert variant="success">{notice}</Alert> : null}
      {error ? <Alert variant="danger">{error}</Alert> : null}

      {/* Profile & Consent */}
      <Card>
        <CardHeader>
          <CardTitle>Profil ve AI Veri İşleme Tercihleri</CardTitle>
          <CardDescription>
            Varsayılan para birimi ve yerel biçim tercihleriniz yeni işlemlerde ve
            raporlarda kullanılır.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveProfile} className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="s-email" className="block text-sm font-medium text-slate-800">
                  E-posta
                </label>
                <Input id="s-email" value={email} disabled />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="s-name" className="block text-sm font-medium text-slate-800">
                  Ad Soyad
                </label>
                <Input
                  id="s-name"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="s-currency" className="block text-sm font-medium text-slate-800">
                  Varsayılan Para Birimi
                </label>
                <Select
                  id="s-currency"
                  value={preferredCurrency}
                  onChange={(e) =>
                    setPreferredCurrency(e.target.value as SupportedCurrency)
                  }
                >
                  {CURRENCIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="s-locale" className="block text-sm font-medium text-slate-800">
                  Dil &amp; Bölge
                </label>
                <Select
                  id="s-locale"
                  value={locale}
                  onChange={(e) => setLocale(e.target.value)}
                >
                  <option value="tr-TR">Türkçe (Türkiye — Europe/Istanbul)</option>
                  <option value="en-US">English (US)</option>
                </Select>
              </div>
            </div>

            <div className="rounded-xl border border-[#E2E8F0] bg-slate-50 p-4 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-[#0F2342]">
                <ShieldCheck className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
                KVKK &amp; Yapay Zekâ Açık Rıza Yönetimi
              </div>

              <label className="flex items-start gap-2.5 text-sm text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={kvkkConsent}
                  onChange={(e) => setKvkkConsent(e.target.checked)}
                  className="mt-1 h-4 w-4 rounded border-slate-300 text-[#1D4ED8]"
                />
                <span>
                  KVKK aydınlatma metni kapsamında kişisel finans kayıtlarımın
                  platformda saklanmasını onaylıyorum.
                </span>
              </label>

              <label className="flex items-start gap-2.5 text-sm text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={aiConsent}
                  onChange={(e) => setAiConsent(e.target.checked)}
                  className="mt-1 h-4 w-4 rounded border-slate-300 text-[#1D4ED8]"
                />
                <span>
                  PII maskelemesi uygulandıktan sonra finansal metinlerin çok ajanlı
                  AI iş akışında analiz edilmesine açık rıza veriyorum.
                </span>
              </label>
            </div>

            <div className="flex justify-end">
              <Button type="submit" loading={saving}>
                <Save className="h-4 w-4" aria-hidden="true" />
                Değişiklikleri Kaydet
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Data Export */}
      <Card>
        <CardHeader>
          <CardTitle>Veri Dışa Aktarma (JSON)</CardTitle>
          <CardDescription>
            KVKK Madde 11 kapsamında tüm işlemlerinizi, bütçelerinizi, hedeflerinizi
            ve analiz sonuçlarınızı JSON formatında indirin.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button
            variant="outline"
            loading={exporting}
            onClick={() => void handleExportJson()}
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Tüm Verilerimi JSON Olarak İndir
          </Button>
        </CardContent>
      </Card>

      {/* Account Deletion */}
      <Card className="border-red-200">
        <CardHeader>
          <CardTitle className="text-[#B91C1C]">Hesap ve Verileri Kalıcı Sil</CardTitle>
          <CardDescription>
            Bu işlem geri alınamaz. Tüm işlemleriniz, bütçeleriniz, hedefleriniz,
            analiz geçmişiniz ve oluşturulan raporlarınız kalıcı olarak silinir.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <label className="flex items-start gap-2.5 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={deleteConfirmChecked}
              onChange={(e) => setDeleteConfirmChecked(e.target.checked)}
              className="mt-1 h-4 w-4 rounded border-red-300 text-[#B91C1C]"
            />
            <span>
              Hesabımın ve tüm ilişkili finansal verilerimin geri döndürülemez şekilde
              silineceğini anlıyor ve onaylıyorum.
            </span>
          </label>
          <Button
            variant="danger"
            disabled={!deleteConfirmChecked}
            loading={deleting}
            onClick={() => void handleDeleteAccount()}
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Hesabımı Kalıcı Olarak Sil
          </Button>
        </CardContent>
      </Card>

      <DisclaimerBanner compact />
    </div>
  );
}
