import { NextResponse, type NextRequest } from "next/server";

export const SESSION_COOKIE_NAME = "afa_session";

export function getBackendBaseUrl(): string {
  const raw =
    process.env.BACKEND_INTERNAL_URL ||
    process.env.BACKEND_BASE_URL ||
    "http://127.0.0.1:8000";
  return raw.replace(/\/+$/, "");
}

export function buildBackendHeaders(
  request: NextRequest,
  extra: Record<string, string> = {},
): Headers {
  const headers = new Headers();
  const internalSecret = process.env.API_INTERNAL_SECRET;
  if (internalSecret) {
    headers.set("X-Internal-Secret", internalSecret);
  }

  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const requestId = request.headers.get("x-request-id");
  if (requestId) {
    headers.set("X-Request-Id", requestId);
  }

  for (const [k, v] of Object.entries(extra)) {
    headers.set(k, v);
  }

  return headers;
}

export function setSessionCookie(
  response: NextResponse,
  request: NextRequest,
  accessToken: string,
  maxAgeSeconds = 60 * 60 * 24 * 7,
): void {
  const forwardedProto = request.headers.get("x-forwarded-proto");
  const isHttps =
    forwardedProto === "https" || request.url.startsWith("https://");

  response.cookies.set(SESSION_COOKIE_NAME, accessToken, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: isHttps,
    maxAge: maxAgeSeconds,
  });
}

export function clearSessionCookie(
  response: NextResponse,
  request: NextRequest,
): void {
  const forwardedProto = request.headers.get("x-forwarded-proto");
  const isHttps =
    forwardedProto === "https" || request.url.startsWith("https://");

  response.cookies.set(SESSION_COOKIE_NAME, "", {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: isHttps,
    maxAge: 0,
  });
}

export function verifySameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true;

  const host = request.headers.get("x-forwarded-host") || request.headers.get("host");
  try {
    const originUrl = new URL(origin);
    if (host && originUrl.host === host) {
      return true;
    }
    const configuredAppUrl = process.env.NEXT_PUBLIC_APP_URL;
    if (configuredAppUrl) {
      const appUrl = new URL(configuredAppUrl);
      if (originUrl.host === appUrl.host) {
        return true;
      }
    }
    return false;
  } catch {
    return false;
  }
}

export function jsonError(
  status: number,
  code: string,
  message: string,
): NextResponse {
  return NextResponse.json(
    {
      error: {
        code,
        message,
        request_id: crypto.randomUUID(),
        details: [],
      },
    },
    { status },
  );
}
