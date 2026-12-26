import { NextResponse, type NextRequest } from "next/server";
import {
  clearSessionCookie,
  jsonError,
  verifySameOrigin,
} from "@/lib/backend";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request)) {
    return jsonError(403, "CSRF_ORIGIN_MISMATCH", "Geçersiz istek kaynağı.");
  }

  const response = NextResponse.json(
    { message: "Oturum güvenli şekilde sonlandırıldı." },
    { status: 200 },
  );
  clearSessionCookie(response, request);
  return response;
}
