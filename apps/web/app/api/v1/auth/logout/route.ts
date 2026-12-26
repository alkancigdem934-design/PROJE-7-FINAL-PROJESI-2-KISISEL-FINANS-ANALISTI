import { NextResponse, type NextRequest } from "next/server";
import {
  clearSessionCookie,
  jsonError,
  verifySameOrigin,
} from "@/lib/backend";
import {
  createSupabaseServerClient,
  isSupabaseServerConfigured,
} from "@/lib/supabase/server";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request)) {
    return jsonError(403, "CSRF_ORIGIN_MISMATCH", "Geçersiz istek kaynağı.");
  }

  if (isSupabaseServerConfigured()) {
    const supabase = await createSupabaseServerClient();
    if (supabase) {
      await supabase.auth.signOut().catch(() => undefined);
    }
  }

  const response = NextResponse.json(
    { message: "Oturum güvenli şekilde sonlandırıldı." },
    { status: 200 },
  );
  clearSessionCookie(response, request);
  return response;
}
