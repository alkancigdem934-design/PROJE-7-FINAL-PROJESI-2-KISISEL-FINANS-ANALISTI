import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function getSafeRedirectPath(nextPath: string | null | undefined): string {
  if (!nextPath) return "/dashboard";
  if (!nextPath.startsWith("/") || nextPath.startsWith("//") || nextPath.includes("://")) {
    return "/dashboard";
  }
  if (nextPath.startsWith("/api/")) {
    return "/dashboard";
  }
  return nextPath;
}

export function getCurrentMonthPeriod(): {
  month: string;
  start: string;
  end: string;
} {
  const now = new Date();
  const year = now.getFullYear();
  const monthIdx = now.getMonth();
  const monthStr = String(monthIdx + 1).padStart(2, "0");
  const lastDay = new Date(year, monthIdx + 1, 0).getDate();
  return {
    month: `${year}-${monthStr}`,
    start: `${year}-${monthStr}-01`,
    end: `${year}-${monthStr}-${String(lastDay).padStart(2, "0")}`,
  };
}

export function getMonthPeriod(monthKey: string): {
  month: string;
  start: string;
  end: string;
} {
  const match = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(monthKey);
  if (!match) {
    return getCurrentMonthPeriod();
  }
  const year = Number(match[1]);
  const monthNum = Number(match[2]);
  const lastDay = new Date(year, monthNum, 0).getDate();
  return {
    month: monthKey,
    start: `${monthKey}-01`,
    end: `${monthKey}-${String(lastDay).padStart(2, "0")}`,
  };
}

export function getTodayIsoDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function getRecentMonthOptions(count = 12): Array<{ value: string; label: string }> {
  const monthNames = [
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
  ];
  const now = new Date();
  const options: Array<{ value: string; label: string }> = [];
  for (let i = 0; i < count; i += 1) {
    const dt = new Date(now.getFullYear(), now.getMonth() - i, 1);
    const y = dt.getFullYear();
    const m = dt.getMonth();
    const key = `${y}-${String(m + 1).padStart(2, "0")}`;
    options.push({
      value: key,
      label: `${monthNames[m] ?? ""} ${y}`,
    });
  }
  return options;
}
