import { NextResponse, type NextRequest } from "next/server";
import {
  buildBackendHeaders,
  clearSessionCookie,
  getBackendBaseUrl,
  jsonError,
  SESSION_COOKIE_NAME,
} from "@/lib/backend";

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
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
