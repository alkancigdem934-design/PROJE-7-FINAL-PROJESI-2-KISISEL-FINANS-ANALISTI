import { NextResponse, type NextRequest } from "next/server";
import {
  buildBackendHeaders,
  clearSessionCookie,
  getBackendBaseUrl,
  jsonError,
  verifySameOrigin,
} from "@/lib/backend";
import {
  createSupabaseServerClient,
  isSupabaseServerConfigured,
} from "@/lib/supabase/server";

export const runtime = "nodejs";

const SAFE_SEGMENT_REGEX = /^[a-zA-Z0-9._-]+$/;
const BLOCKED_AUTH_PATHS = new Set([
  "auth/login",
  "auth/register",
  "auth/logout",
  "auth/me",
]);

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const method = request.method.toUpperCase();
  if (method !== "GET" && method !== "HEAD" && !verifySameOrigin(request)) {
    return jsonError(403, "CSRF_ORIGIN_MISMATCH", "Geçersiz istek kaynağı.");
  }

  const { path } = await context.params;
  if (!path || path.length === 0) {
    return jsonError(400, "INVALID_PATH", "Eksik API yolu.");
  }

  for (const segment of path) {
    if (
      !segment ||
      segment === "." ||
      segment === ".." ||
      !SAFE_SEGMENT_REGEX.test(segment)
    ) {
      return jsonError(400, "INVALID_PATH", "Geçersiz API yolu parametresi.");
    }
  }

  const joinedPath = path.join("/");
  if (BLOCKED_AUTH_PATHS.has(joinedPath)) {
    return jsonError(404, "NOT_FOUND", "İstenen uç nokta bulunamadı.");
  }

  const targetUrl = new URL(`${getBackendBaseUrl()}/api/v1/${joinedPath}`);
  request.nextUrl.searchParams.forEach((value, key) => {
    targetUrl.searchParams.append(key, value);
  });

  const incomingContentType = request.headers.get("content-type") ?? "";
  const extraHeaders: Record<string, string> = {};
  if (incomingContentType) {
    extraHeaders["Content-Type"] = incomingContentType;
  }

  // Forward verified Supabase session access_token when Supabase mode is active
  const useSupabase = isSupabaseServerConfigured();
  const supabase = useSupabase ? await createSupabaseServerClient() : null;
  if (supabase) {
    try {
      const {
        data: { user },
      } = await supabase.auth.getUser();
      if (user) {
        const {
          data: { session },
        } = await supabase.auth.getSession();
        if (session?.access_token) {
          extraHeaders["Authorization"] = `Bearer ${session.access_token}`;
        }
      }
    } catch {
      // Unauthenticated request or transient error; FastAPI enforces auth strictly
    }
  }

  let body: ArrayBuffer | undefined;
  if (method !== "GET" && method !== "HEAD") {
    const rawBody = await request.arrayBuffer();
    if (rawBody.byteLength > 0) {
      body = rawBody;
    }
  }

  const forwardHeaders = buildBackendHeaders(request, extraHeaders);
  if (useSupabase && !extraHeaders["Authorization"]) {
    // In Supabase mode never forward stale local afa_session cookie as Bearer
    forwardHeaders.delete("Authorization");
  }

  let backendResponse: Response;
  try {
    backendResponse = await fetch(targetUrl.toString(), {
      method,
      headers: forwardHeaders,
      body,
      cache: "no-store",
    });
  } catch {
    return jsonError(
      503,
      "BACKEND_UNAVAILABLE",
      "Backend API servisine şu anda ulaşılamıyor. Lütfen servisin çalıştığını kontrol edin.",
    );
  }

  if (backendResponse.status === 204) {
    return new NextResponse(null, { status: 204 });
  }

  const respContentType = backendResponse.headers.get("content-type") ?? "";

  // Stream PDF or binary downloads safely
  if (
    respContentType.includes("application/pdf") ||
    respContentType.includes("application/octet-stream") ||
    respContentType.includes("application/zip") ||
    respContentType.includes("text/csv")
  ) {
    const responseHeaders = new Headers();
    responseHeaders.set("Content-Type", respContentType);
    responseHeaders.set("X-Content-Type-Options", "nosniff");
    responseHeaders.set("Cache-Control", "no-store");

    const disposition = backendResponse.headers.get("content-disposition");
    if (disposition) {
      responseHeaders.set("Content-Disposition", disposition);
    }

    return new NextResponse(backendResponse.body, {
      status: backendResponse.status,
      headers: responseHeaders,
    });
  }

  if (respContentType.includes("application/json")) {
    const payload: unknown = await backendResponse.json().catch(() => null);
    const response =
      payload !== null
        ? NextResponse.json(payload, { status: backendResponse.status })
        : jsonError(
            backendResponse.status,
            "INVALID_BACKEND_JSON",
            "Sunucu yanıtı okunamadı.",
          );

    const isAccountDeleted =
      method === "DELETE" &&
      backendResponse.ok &&
      (joinedPath === "privacy/account" ||
        joinedPath === "settings/account" ||
        joinedPath === "me");

    if (backendResponse.status === 401 || isAccountDeleted) {
      clearSessionCookie(response, request);
      if (supabase && isAccountDeleted) {
        await supabase.auth.signOut().catch(() => undefined);
      }
    }
    return response;
  }

  const textBody = await backendResponse.text().catch(() => "");
  return new NextResponse(textBody, {
    status: backendResponse.status,
    headers: {
      "Content-Type": respContentType || "text/plain; charset=utf-8",
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "no-store",
    },
  });
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(request, context);
}

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(request, context);
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(request, context);
}
