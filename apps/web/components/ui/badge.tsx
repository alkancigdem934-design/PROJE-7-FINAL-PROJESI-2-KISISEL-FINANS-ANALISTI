import * as React from "react";
import { cn } from "@/lib/utils";

export type BadgeVariant =
  | "neutral"
  | "navy"
  | "info"
  | "positive"
  | "warning"
  | "danger"
  | "outline";

const badgeVariants: Record<BadgeVariant, string> = {
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
  navy: "bg-[#0F2342] text-white border-[#0F2342]",
  info: "bg-blue-50 text-[#1D4ED8] border-blue-200",
  positive: "bg-teal-50 text-[#0F766E] border-teal-200",
  warning: "bg-amber-50 text-[#B45309] border-amber-200",
  danger: "bg-red-50 text-[#B91C1C] border-red-200",
  outline: "bg-white text-slate-700 border-[#E2E8F0]",
};

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

export function Badge({
  className,
  variant = "neutral",
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
        badgeVariants[variant],
        className,
      )}
      {...props}
    />
  );
}
