"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiFetch, getErrorMessage } from "@/lib/api";

const registerSchema = z
  .object({
    full_name: z
      .string()
      .trim()
      .min(2, "Ad soyad en az 2 karakter olmalıdır.")
      .max(80, "Ad soyad en fazla 80 karakter olabilir."),
    email: z.string().trim().email("Geçerli bir e-posta adresi girin."),
    password: z
      .string()
      .min(8, "Şifre en az 8 karakter olmalıdır.")
      .max(128, "Şifre çok uzun."),
    password_confirm: z.string(),
    kvkk_accept: z.boolean().refine((val) => val === true, {
      message: "Devam etmek için bilgilendirme metnini onaylayın.",
    }),
  })
  .refine((data) => data.password === data.password_confirm, {
    message: "Şifreler eşleşmiyor.",
    path: ["password_confirm"],
  });

type RegisterFormValues = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const router = useRouter();
  const [serverError, setServerError] = React.useState<string | null>(null);
  const [successMsg, setSuccessMsg] = React.useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: "",
      email: "",
      password: "",
      password_confirm: "",
      kvkk_accept: false,
    },
  });

  async function onSubmit(values: RegisterFormValues) {
    setServerError(null);
    setSuccessMsg(null);
    try {
      const res = await apiFetch<{
        user: unknown;
        message?: string;
        requires_email_confirmation?: boolean;
      }>(
        "/api/v1/auth/register",
        {
          method: "POST",
          body: JSON.stringify({
            display_name: values.full_name,
            email: values.email,
            password: values.password,
            kvkk_accepted: values.kvkk_accept,
          }),
        },
      );
      setSuccessMsg(res.message || "Hesabınız oluşturuldu, panele yönlendiriliyorsunuz...");
      if (!res.requires_email_confirmation) {
        router.push("/dashboard");
        router.refresh();
      }
    } catch (err) {
      setServerError(getErrorMessage(err));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">Ücretsiz Hesap Oluşturun</CardTitle>
        <CardDescription>
          Lokal ücretsiz modda kişisel finans analizinize hemen başlayın.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {serverError ? <Alert variant="danger">{serverError}</Alert> : null}
        {successMsg ? <Alert variant="success">{successMsg}</Alert> : null}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <label htmlFor="full_name" className="block text-sm font-medium text-slate-800">
              Ad Soyad
            </label>
            <Input
              id="full_name"
              autoComplete="name"
              placeholder="Örn. Ayşe Yılmaz"
              error={Boolean(errors.full_name)}
              {...register("full_name")}
            />
            {errors.full_name ? (
              <p className="text-xs font-medium text-[#B91C1C]">{errors.full_name.message}</p>
            ) : null}
          </div>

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
            <label htmlFor="password" className="block text-sm font-medium text-slate-800">
              Şifre
            </label>
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              placeholder="En az 8 karakter"
              error={Boolean(errors.password)}
              {...register("password")}
            />
            {errors.password ? (
              <p className="text-xs font-medium text-[#B91C1C]">{errors.password.message}</p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="password_confirm"
              className="block text-sm font-medium text-slate-800"
            >
              Şifre Tekrar
            </label>
            <Input
              id="password_confirm"
              type="password"
              autoComplete="new-password"
              placeholder="Şifrenizi tekrar girin"
              error={Boolean(errors.password_confirm)}
              {...register("password_confirm")}
            />
            {errors.password_confirm ? (
              <p className="text-xs font-medium text-[#B91C1C]">
                {errors.password_confirm.message}
              </p>
            ) : null}
          </div>

          <div className="space-y-1">
            <label className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-600 cursor-pointer">
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#1D4ED8] focus:ring-[#1D4ED8]"
                {...register("kvkk_accept")}
              />
              <span>
                Uygulamanın eğitim amaçlı olduğunu, girdiğim verilerin yalnızca
                finansal analiz amacıyla işleneceğini ve dilediğimde silebileceğimi
                onaylıyorum (KVKK aydınlatma).
              </span>
            </label>
            {errors.kvkk_accept ? (
              <p className="text-xs font-medium text-[#B91C1C]">
                {errors.kvkk_accept.message}
              </p>
            ) : null}
          </div>

          <Button type="submit" className="w-full" size="lg" loading={isSubmitting}>
            Ücretsiz Hesap Oluştur
          </Button>
        </form>

        <p className="text-center text-sm text-slate-600 pt-1">
          Zaten hesabınız var mı?{" "}
          <Link href="/login" className="font-semibold text-[#1D4ED8] hover:underline">
            Giriş yapın
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}
