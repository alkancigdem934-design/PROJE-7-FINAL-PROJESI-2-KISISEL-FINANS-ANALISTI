import * as React from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Info,
} from "lucide-react";
import { cn } from "@/lib/utils";

export type AlertVariant = "info" | "success" | "warning" | "danger";

const alertStyles: Record<AlertVariant, { container: string; iconColor: string }> = {
  info: {
    container: "bg-blue-50 border-blue-200 text-slate-800",
    iconColor: "text-[#1D4ED8]",
  },
  success: {
    container: "bg-teal-50 border-teal-200 text-slate-800",
    iconColor: "text-[#0F766E]",
  },
  warning: {
    container: "bg-amber-50 border-amber-200 text-slate-800",
    iconColor: "text-[#B45309]",
  },
  danger: {
    container: "bg-red-50 border-red-200 text-red-950",
    iconColor: "text-[#B91C1C]",
  },
};

export interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: AlertVariant;
  title?: string;
}

export function Alert({
  className,
  variant = "info",
  title,
  children,
  ...props
}: AlertProps) {
  const styles = alertStyles[variant];
  const Icon =
    variant === "success"
      ? CheckCircle2
      : variant === "warning"
        ? AlertTriangle
        : variant === "danger"
          ? AlertCircle
          : Info;

  return (
    <div
      role={variant === "danger" ? "alert" : "status"}
      className={cn(
        "flex items-start gap-3 rounded-xl border px-4 py-3 text-sm leading-relaxed",
        styles.container,
        className,
      )}
      {...props}
    >
      <Icon
        className={cn("mt-0.5 h-4 w-4 shrink-0", styles.iconColor)}
        aria-hidden="true"
      />
      <div className="min-w-0 flex-1">
        {title ? <p className="font-semibold text-slate-900">{title}</p> : null}
        <div className={cn(title ? "mt-0.5" : "")}>{children}</div>
      </div>
    </div>
  );
}
