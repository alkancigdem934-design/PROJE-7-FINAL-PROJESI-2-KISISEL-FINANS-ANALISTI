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
  token_type?: string;
  expires_in?: number;
  user?: Record<string, unknown>;
  message?: string;
  error?: { code?: string; message?: string; request_id?: string; details?: unknown[] };
  detail?: string;
}

interface LoginBody {
  email?: unknown;
  password?: unknown;
}

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request)) {
    return jsonError(403, "CSRF_ORIGIN_MISMATCH", "Geçersiz istek kaynağı.");
  }

  let body: LoginBody;
  try {
    body = (await request.json()) as LoginBody;
  } catch {
    return jsonError(400, "INVALID_JSON", "Geçersiz JSON gövdesi.");
  }

  if (isSupabaseServerConfigured()) {
    const email = typeof body?.email === "string" ? body.email.trim().toLowerCase() : "";
    const password = typeof body?.password === "string" ? body.password : "";
    if (!email || !password) {
      return jsonError(400, "INVALID_CREDENTIALS", "E-posta ve şifre gereklidir.");
    }

    const supabase = await createSupabaseServerClient();
    if (!supabase) {
      return jsonError(503, "SUPABASE_UNAVAILABLE", "Kimlik doğrulama servisi yapılandırılmamış.");
    }

    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error || !data.user || !data.session) {
      return jsonError(401, "AUTH_FAILED", "E-posta veya şifre hatalı.");
    }

    const meta = (data.user.user_metadata ?? {}) as Record<string, unknown>;
    const displayName =
      (typeof meta.display_name === "string" && meta.display_name.trim()) ||
      (typeof meta.full_name === "string" && meta.full_name.trim()) ||
      "Kullanıcı";

    return NextResponse.json(
      {
        user: {
          id: data.user.id,
          email: data.user.email ?? null,
          display_name: displayName,
          preferred_currency: "TRY",
          locale: "tr-TR",
          monthly_income_target_minor: null,
          onboarding_completed: false,
          created_at: data.user.created_at,
          updated_at: data.user.updated_at ?? data.user.created_at,
        },
        message: "Giriş başarılı.",
      },
      { status: 200 },
    );
  }

  // Zero-cost local SQLite + HS256 JWT fallback mode
  const backendUrl = `${getBackendBaseUrl()}/api/v1/auth/login`;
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
      "Kimlik doğrulama servisine ulaşılamıyor. Lütfen backend servisinin çalıştığından emin olun.",
    );
  }

  const payload = (await backendResponse.json().catch(() => null)) as BackendAuthPayload | null;

  if (!backendResponse.ok) {
    if (payload?.error?.message) {
      return NextResponse.json({ error: payload.error }, { status: backendResponse.status });
    }
    return jsonError(
      backendResponse.status,
      "AUTH_FAILED",
      payload?.detail || "E-posta veya şifre hatalı.",
    );
  }

  if (!payload?.access_token) {
    return jsonError(502, "INVALID_AUTH_RESPONSE", "Sunucudan geçerli oturum anahtarı alınamadı.");
  }

  const maxAge =
    typeof payload.expires_in === "number" && payload.expires_in > 0
      ? payload.expires_in
      : 60 * 60 * 24 * 7;

  const response = NextResponse.json(
    {
      user: payload.user ?? null,
      message: payload.message ?? "Giriş başarılı.",
    },
    { status: 200 },
  );

  setSessionCookie(response, request, payload.access_token, maxAge);
  return response;
}
