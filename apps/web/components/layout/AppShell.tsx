"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { LucideIcon } from "lucide-react";
import {
  ArrowLeftRight,
  FileBarChart2,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PiggyBank,
  Settings,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { UserProfile } from "@/lib/types";
import { cn } from "@/lib/utils";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  matchExact?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Panel", icon: LayoutDashboard, matchExact: true },
  { href: "/assistant", label: "AI Finans Asistanı", icon: Sparkles },
  { href: "/analysis", label: "Analiz Geçmişi", icon: History },
  { href: "/transactions", label: "İşlemler", icon: ArrowLeftRight, matchExact: true },
  { href: "/transactions/import", label: "CSV İçe Aktar", icon: Upload },
  { href: "/budgets", label: "Bütçe & Hedefler", icon: PiggyBank },
  { href: "/reports", label: "Raporlar", icon: FileBarChart2 },
  { href: "/settings", label: "Ayarlar", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [user, setUser] = React.useState<UserProfile | null>(null);
  const [loggingOut, setLoggingOut] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    apiFetch<UserProfile | { user: UserProfile }>("/api/v1/auth/me")
      .then((res) => {
        if (!active) return;
        const profile = "user" in res && res.user ? res.user : (res as UserProfile);
        setUser(profile);
      })
      .catch(() => {
        // Handled silently; proxy redirects if unauthenticated
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } finally {
      router.push("/login");
      router.refresh();
    }
  }

  function isActive(item: NavItem): boolean {
    if (item.matchExact) {
      return pathname === item.href;
    }
    return pathname === item.href || pathname.startsWith(`${item.href}/`);
  }

  const displayName = user?.display_name || user?.email?.split("@")[0] || "Kullanıcı";

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#0F2342] text-slate-100">
      <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
        <Link href="/dashboard" className="flex items-center gap-2.5 group">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#1D4ED8] text-white font-bold text-sm shadow-sm">
            AF
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold tracking-tight text-white">
              AI Finance Agent
            </p>
            <p className="text-[11px] text-slate-300">Kişisel Finans Analisti</p>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white lg:hidden cursor-pointer"
          aria-label="Menüyü kapat"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <nav aria-label="Ana menü" className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = isActive(item);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                active
                  ? "bg-[#1D4ED8] text-white shadow-xs"
                  : "text-slate-200/90 hover:bg-white/10 hover:text-white",
              )}
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-white/10 p-4 space-y-3">
        <div className="rounded-lg bg-white/8 px-3 py-2.5 text-xs text-slate-200">
          <div className="flex items-center gap-1.5 font-semibold text-white">
            <ShieldCheck className="h-3.5 w-3.5 text-teal-300" aria-hidden="true" />
            Güvenli Eğitim Modu
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-slate-300">
            Deterministik hesaplama · Banka bağlantısı veya otomatik işlem yapılmaz.
          </p>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          disabled={loggingOut}
          className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-200 hover:bg-white/10 hover:text-white cursor-pointer transition-colors disabled:opacity-60"
        >
          <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{loggingOut ? "Çıkış yapılıyor..." : "Güvenli Çıkış"}</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F8FAFC]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:flex lg:w-64 lg:flex-col z-30">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Gezinme menüsü">
          <div
            className="fixed inset-0 bg-[#0F2342]/50 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="fixed inset-y-0 left-0 w-72 max-w-[85vw] shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      ) : null}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-[#E2E8F0] bg-white/95 px-4 backdrop-blur-sm sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-[#E2E8F0] p-2 text-slate-700 hover:bg-slate-50 lg:hidden cursor-pointer"
              aria-label="Menüyü aç"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <span className="truncate text-sm font-semibold text-[#0F2342]">
              {NAV_ITEMS.find((i) => isActive(i))?.label ?? "AI Finance Agent"}
            </span>
            <span className="hidden sm:inline-flex items-center rounded-full border border-teal-200 bg-teal-50 px-2.5 py-0.5 text-[11px] font-medium text-[#0F766E]">
              Ücretsiz Eğitim Modu
            </span>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/settings"
              className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm hover:bg-slate-50 transition-colors"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#0F2342] text-xs font-semibold text-white">
                {displayName.slice(0, 1).toUpperCase()}
              </span>
              <div className="hidden sm:block text-left leading-tight">
                <p className="text-xs font-semibold text-slate-900 max-w-[160px] truncate">
                  {displayName}
                </p>
                <p className="text-[11px] text-slate-500 max-w-[160px] truncate">
                  {user?.email ?? ""}
                </p>
              </div>
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              disabled={loggingOut}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer disabled:opacity-60"
              aria-label="Çıkış yap"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Çıkış</span>
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
