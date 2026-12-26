import { cn } from "@/lib/utils";

export interface ProgressProps {
  value: number; // 0..100+
  label?: string;
  tone?: "default" | "positive" | "warning" | "danger";
  className?: string;
}

const toneClasses: Record<NonNullable<ProgressProps["tone"]>, string> = {
  default: "bg-[#1D4ED8]",
  positive: "bg-[#0F766E]",
  warning: "bg-[#B45309]",
  danger: "bg-[#B91C1C]",
};

export function Progress({
  value,
  label,
  tone = "default",
  className,
}: ProgressProps) {
  const safeValue = Number.isFinite(value) ? Math.max(0, value) : 0;
  const clampedWidth = Math.min(100, safeValue);

  return (
    <div
      className={cn("h-2.5 w-full overflow-hidden rounded-full bg-slate-100", className)}
      role="progressbar"
      aria-label={label ?? "İlerleme"}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clampedWidth)}
    >
      <div
        className={cn(
          "h-full rounded-full transition-all duration-300",
          toneClasses[tone],
        )}
        style={{ width: `${clampedWidth}%` }}
      />
    </div>
  );
}
