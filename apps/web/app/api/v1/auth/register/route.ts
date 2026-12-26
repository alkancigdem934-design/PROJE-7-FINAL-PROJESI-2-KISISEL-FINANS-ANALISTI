import { NextResponse, type NextRequest } from "next/server";
import {
  buildBackendHeaders,
  getBackendBaseUrl,
  jsonError,
  setSessionCookie,
  verifySameOrigin,
} from "@/lib/backend";
import {
  createSupabaseServerClient,
  isSupabaseServerConfigured,
} from "@/lib/supabase/server";

export const runtime = "nodejs";

interface BackendAuthPayload {
  access_token?: string;
  expires_in?: number;
  user?: Record<string, unknown>;
  message?: string;
  error?: { code?: string; message?: string; request_id?: string; details?: unknown[] };
  detail?: string;
}

interface RegisterBody {
  email?: unknown;
  password?: unknown;
  display_name?: unknown;
  full_name?: unknown;
  kvkk_accepted?: unknown;
}

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request)) {
    return jsonError(403, "CSRF_ORIGIN_MISMATCH", "Geçersiz istek kaynağı.");
  }

  let body: RegisterBody;
  try {
    body = (await request.json()) as RegisterBody;
  } catch {
    return jsonError(400, "INVALID_JSON", "Geçersiz JSON gövdesi.");
  }

  if (isSupabaseServerConfigured()) {
    const email = typeof body?.email === "string" ? body.email.trim().toLowerCase() : "";
    const password = typeof body?.password === "string" ? body.password : "";
    const rawName =
      typeof body?.display_name === "string"
        ? body.display_name
        : typeof body?.full_name === "string"
          ? body.full_name
          : "Kullanıcı";
    const displayName = rawName.trim().slice(0, 120) || "Kullanıcı";
    const kvkkAccepted = Boolean(body?.kvkk_accepted);

    if (!email || password.length < 8) {
      return jsonError(
        400,
        "VALIDATION_ERROR",
        "Geçerli bir e-posta ve en az 8 karakterli şifre girin.",
      );
    }

    const supabase = await createSupabaseServerClient();
    if (!supabase) {
      return jsonError(503, "SUPABASE_UNAVAILABLE", "Kayıt servisi yapılandırılmamış.");
    }

    const appOrigin = (
      process.env.NEXT_PUBLIC_APP_URL || new URL(request.url).origin
    ).replace(/\/+$/, "");

    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: {
        emailRedirectTo: `${appOrigin}/auth/callback`,
        data: {
          display_name: displayName,
          full_name: displayName,
          kvkk_accepted: kvkkAccepted,
        },
      },
    });

    if (error) {
      const msg = error.message.toLowerCase();
      if (msg.includes("already registered") || msg.includes("already exists")) {
        return jsonError(409, "EMAIL_ALREADY_EXISTS", "Bu e-posta adresi zaten kayıtlı.");
      }
      return jsonError(400, "REGISTER_FAILED", "Kayıt işlemi tamamlanamadı.");
    }

    // Best-effort KVKK consent persistence if an instant session was issued
    if (data.session?.access_token && kvkkAccepted) {
      try {
        await fetch(`${getBackendBaseUrl()}/api/v1/privacy/consents`, {
          method: "POST",
          headers: buildBackendHeaders(request, {
            "Content-Type": "application/json",
            Authorization: `Bearer ${data.session.access_token}`,
          }),
          body: JSON.stringify({
            consent_type: "kvkk_notice",
            version: "1.0",
            granted: true,
          }),
          cache: "no-store",
        });
      } catch {
        // Non-fatal: user can also manage consents from /settings
      }
    }

    return NextResponse.json(
      {
        user: data.user
          ? {
              id: data.user.id,
              email: data.user.email ?? email,
              display_name: displayName,
              preferred_currency: "TRY",
              locale: "tr-TR",
              monthly_income_target_minor: null,
              onboarding_completed: false,
              created_at: data.user.created_at,
              updated_at: data.user.updated_at ?? data.user.created_at,
            }
          : null,
        requires_email_confirmation: !data.session,
        message: data.session
          ? "Hesabınız başarıyla oluşturuldu."
          : "Hesabınız oluşturuldu. Lütfen e-posta doğrulama bağlantısını kontrol edin.",
      },
      { status: 201 },
    );
  }

  // Zero-cost local SQLite + HS256 JWT fallback mode
  const backendUrl = `${getBackendBaseUrl()}/api/v1/auth/register`;
  let backendResponse: Response;
  try {
    backendResponse = await fetch(backendUrl, {
      method: "POST",
      headers: buildBackendHeaders(request, {
        "Content-Type": "application/json",
      }),
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return jsonError(
      503,
      "BACKEND_UNAVAILABLE",
      "Kayıt servisine ulaşılamıyor. Lütfen backend servisinin çalıştığından emin olun.",
    );
  }

  const payload = (await backendResponse.json().catch(() => null)) as BackendAuthPayload | null;

  if (!backendResponse.ok) {
    if (payload?.error?.message) {
      return NextResponse.json({ error: payload.error }, { status: backendResponse.status });
    }
    return jsonError(
      backendResponse.status,
      "REGISTER_FAILED",
      payload?.detail || "Kayıt işlemi tamamlanamadı.",
    );
  }

  const response = NextResponse.json(
    {
      user: payload?.user ?? null,
      message: payload?.message ?? "Hesabınız başarıyla oluşturuldu.",
    },
    { status: backendResponse.status === 201 ? 201 : 200 },
  );

  if (payload?.access_token) {
    const maxAge =
      typeof payload.expires_in === "number" && payload.expires_in > 0
        ? payload.expires_in
        : 60 * 60 * 24 * 7;
    setSessionCookie(response, request, payload.access_token, maxAge);
  }

  return response;
}
