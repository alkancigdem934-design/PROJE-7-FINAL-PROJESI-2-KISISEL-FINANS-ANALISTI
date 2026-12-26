import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import { DisclaimerBanner } from "@/components/finance/Badges";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F8FAFC] px-4 py-10">
      <Link href="/" className="mb-6 flex items-center gap-2.5">
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#0F2342] text-sm font-bold text-white shadow-sm">
          AF
        </span>
        <div className="leading-tight">
          <p className="text-base font-bold tracking-tight text-[#0F2342]">
            AI Finance Agent
          </p>
          <p className="text-[11px] text-slate-500">Kişisel Finans Analisti</p>
        </div>
      </Link>

      <div className="w-full max-w-md">{children}</div>

      <div className="mt-6 w-full max-w-md space-y-3">
        <div className="flex items-center justify-center gap-1.5 text-xs text-[#0F766E]">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>%100 ücretsiz ve lokal olarak çalışır · Kredi kartı gerekmez</span>
        </div>
        <DisclaimerBanner compact />
      </div>
    </div>
  );
}
