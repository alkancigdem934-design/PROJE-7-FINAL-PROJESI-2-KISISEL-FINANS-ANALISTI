import { NextResponse, type NextRequest } from "next/server";
import {
  buildBackendHeaders,
  getBackendBaseUrl,
  jsonError,
  setSessionCookie,
  verifySameOrigin,
} from "@/lib/backend";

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

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request)) {
    return jsonError(403, "CSRF_ORIGIN_MISMATCH", "Geçersiz istek kaynağı.");
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return jsonError(400, "INVALID_JSON", "Geçersiz JSON gövdesi.");
  }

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
