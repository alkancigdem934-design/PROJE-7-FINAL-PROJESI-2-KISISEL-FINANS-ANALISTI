"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiFetch, getErrorMessage } from "@/lib/api";
import { getSafeRedirectPath } from "@/lib/utils";

const loginSchema = z.object({
  email: z.string().trim().email("Geçerli bir e-posta adresi girin."),
  password: z.string().min(6, "Şifre en az 6 karakter olmalıdır."),
});

type LoginFormValues = z.infer<typeof loginSchema>;

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [serverError, setServerError] = React.useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  async function onSubmit(values: LoginFormValues) {
    setServerError(null);
    try {
      await apiFetch("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(values),
      });
      const target = getSafeRedirectPath(searchParams.get("next"));
      router.push(target);
      router.refresh();
    } catch (err) {
      setServerError(getErrorMessage(err));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">Hesabınıza Giriş Yapın</CardTitle>
        <CardDescription>
          Finansal panelinize ve AI analiz geçmişinize erişmek için giriş yapın.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <Alert variant="info">
          Uygulama tamamen lokal ve ücretsiz modda çalışır. İlk kez kullanıyorsanız
          ücretsiz hesap oluşturabilirsiniz.
        </Alert>

        {serverError ? <Alert variant="danger">{serverError}</Alert> : null}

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

          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label htmlFor="password" className="block text-sm font-medium text-slate-800">
                Şifre
              </label>
              <Link
                href="/forgot-password"
                className="text-xs font-medium text-[#1D4ED8] hover:underline"
              >
                Şifremi unuttum
              </Link>
            </div>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              placeholder="••••••••"
              error={Boolean(errors.password)}
              {...register("password")}
            />
            {errors.password ? (
              <p className="text-xs font-medium text-[#B91C1C]">{errors.password.message}</p>
            ) : null}
          </div>

          <Button type="submit" className="w-full" size="lg" loading={isSubmitting}>
            Giriş Yap
          </Button>
        </form>

        <p className="text-center text-sm text-slate-600 pt-1">
          Hesabınız yok mu?{" "}
          <Link href="/register" className="font-semibold text-[#1D4ED8] hover:underline">
            Ücretsiz kayıt olun
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}

export default function LoginPage() {
  return (
    <React.Suspense
      fallback={
        <Card>
          <CardContent className="p-8 text-center text-sm text-slate-500">
            Yükleniyor...
          </CardContent>
        </Card>
      }
    >
      <LoginFormContent />
    </React.Suspense>
  );
}
