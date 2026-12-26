import { NextResponse, type NextRequest } from "next/server";
import {
  buildBackendHeaders,
  clearSessionCookie,
  getBackendBaseUrl,
  jsonError,
  SESSION_COOKIE_NAME,
} from "@/lib/backend";
import {
  createSupabaseServerClient,
  isSupabaseServerConfigured,
} from "@/lib/supabase/server";

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  if (isSupabaseServerConfigured()) {
    const supabase = await createSupabaseServerClient();
    if (!supabase) {
      return jsonError(503, "SUPABASE_UNAVAILABLE", "Kimlik doğrulama servisi yapılandırılmamış.");
    }

    // Always verify session authenticity with getUser() first (never trust getSession alone)
    const {
      data: { user },
      error,
    } = await supabase.auth.getUser();
    if (error || !user) {
      return jsonError(401, "UNAUTHORIZED", "Aktif oturum bulunamadı.");
    }

    const {
      data: { session },
    } = await supabase.auth.getSession();

    const meta = (user.user_metadata ?? {}) as Record<string, unknown>;
    const fallbackProfile = {
      id: user.id,
      email: user.email ?? null,
      display_name:
        (typeof meta.display_name === "string" && meta.display_name.trim()) ||
        (typeof meta.full_name === "string" && meta.full_name.trim()) ||
        "Kullanıcı",
      preferred_currency: "TRY",
      locale: "tr-TR",
      monthly_income_target_minor: null,
      onboarding_completed: false,
      created_at: user.created_at,
      updated_at: user.updated_at ?? user.created_at,
    };

    if (!session?.access_token) {
      return NextResponse.json(fallbackProfile, { status: 200 });
    }

    try {
      const backendResponse = await fetch(`${getBackendBaseUrl()}/api/v1/auth/me`, {
        method: "GET",
        headers: buildBackendHeaders(request, {
          Authorization: `Bearer ${session.access_token}`,
        }),
        cache: "no-store",
      });
      const data: unknown = await backendResponse.json().catch(() => null);
      if (backendResponse.ok && data) {
        return NextResponse.json(data, { status: 200 });
      }
      if (backendResponse.status === 404) {
        return NextResponse.json(fallbackProfile, { status: 200 });
      }
      if (backendResponse.status === 401) {
        return jsonError(401, "UNAUTHORIZED", "Oturum doğrulanamadı.");
      }
      return NextResponse.json(fallbackProfile, { status: 200 });
    } catch {
      return NextResponse.json(fallbackProfile, { status: 200 });
    }
  }

  // Zero-cost local SQLite + HS256 JWT fallback mode
  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!token) {
    return jsonError(401, "UNAUTHORIZED", "Aktif oturum bulunamadı.");
  }

  const backendUrl = `${getBackendBaseUrl()}/api/v1/auth/me`;
  let backendResponse: Response;
  try {
    backendResponse = await fetch(backendUrl, {
      method: "GET",
      headers: buildBackendHeaders(request),
      cache: "no-store",
    });
  } catch {
    return jsonError(
      503,
      "BACKEND_UNAVAILABLE",
      "Kullanıcı bilgisi servisine şu anda ulaşılamıyor.",
    );
  }

  const data: unknown = await backendResponse.json().catch(() => null);
  if (!backendResponse.ok) {
    const response =
      data && typeof data === "object" && "error" in data
        ? NextResponse.json(data, { status: backendResponse.status })
        : jsonError(backendResponse.status, "AUTH_ERROR", "Oturum doğrulanamadı.");

    if (backendResponse.status === 401) {
      clearSessionCookie(response, request);
    }
    return response;
  }

  return NextResponse.json(data, { status: 200 });
}
