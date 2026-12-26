"use client";

import * as React from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowLeft } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

const forgotSchema = z.object({
  email: z.string().trim().email("Geçerli bir e-posta adresi girin."),
});

type ForgotValues = z.infer<typeof forgotSchema>;

export default function ForgotPasswordPage() {
  const [submitted, setSubmitted] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);
  const [isLocalMode, setIsLocalMode] = React.useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotValues>({
    resolver: zodResolver(forgotSchema),
    defaultValues: { email: "" },
  });

  async function onSubmit(values: ForgotValues) {
    setErrorMsg(null);
    setSubmitted(false);
    const supabase = createSupabaseBrowserClient();

    if (!supabase) {
      setIsLocalMode(true);
      setSubmitted(true);
      return;
    }

    const redirectTo =
      typeof window !== "undefined" ? `${window.location.origin}/login` : undefined;
    const { error } = await supabase.auth.resetPasswordForEmail(values.email, {
      redirectTo,
    });
    if (error) {
      setErrorMsg("Şifre sıfırlama bağlantısı gönderilemedi. Lütfen tekrar deneyin.");
      return;
    }
    setSubmitted(true);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">Şifre Sıfırlama</CardTitle>
        <CardDescription>
          Kayıtlı e-posta adresinizi girin; şifre yenileme adımlarını paylaşalım.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {errorMsg ? <Alert variant="danger">{errorMsg}</Alert> : null}

        {submitted ? (
          isLocalMode ? (
            <Alert variant="info" title="Lokal Ücretsiz Mod Bilgisi">
              Bu kurulum harici e-posta sunucusu gerektirmeyen lokal ücretsiz modda
              çalışıyor. Şifre sıfırlama e-postaları ücretsiz Supabase Auth bağlantısı
              yapılandırıldığında aktif olur; lokal test için yeni bir hesap
              oluşturabilirsiniz.
            </Alert>
          ) : (
            <Alert variant="success" title="Bağlantı Gönderildi">
              E-posta adresiniz sistemde kayıtlıysa şifre sıfırlama bağlantısı birkaç
              dakika içinde gelen kutunuza ulaşacaktır.
            </Alert>
          )
        ) : (
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="email" className="block text-sm font-medium text-slate-800">
                E-posta
              </label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="ornek@eposta.com"
                error={Boolean(errors.email)}
                {...register("email")}
              />
              {errors.email ? (
                <p className="text-xs font-medium text-[#B91C1C]">{errors.email.message}</p>
              ) : null}
            </div>

            <Button type="submit" className="w-full" size="lg" loading={isSubmitting}>
              Sıfırlama Bağlantısı Gönder
            </Button>
          </form>
        )}

        <Link
          href="/login"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[#1D4ED8] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Giriş sayfasına dön
        </Link>
      </CardContent>
    </Card>
  );
}
