import {
  AlertCircle,
  AlertTriangle,
  Calculator,
  CheckCircle2,
  Clock,
  Info,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { FINANCIAL_DISCLAIMER } from "@/lib/constants";
import type { AnalysisStatus, RiskSeverity } from "@/lib/types";
import { cn } from "@/lib/utils";

export function AiDisclosureBadge({ className }: { className?: string }) {
  return (
    <Badge variant="info" className={cn("font-medium", className)}>
      <Sparkles className="h-3 w-3 shrink-0" aria-hidden="true" />
      AI tarafından oluşturuldu
    </Badge>
  );
}

export function DeterministicBadge({ className }: { className?: string }) {
  return (
    <Badge variant="positive" className={cn("font-medium", className)}>
      <Calculator className="h-3 w-3 shrink-0" aria-hidden="true" />
      Doğrulanmış hesaplama
    </Badge>
  );
}

export function RiskBadge({
  severity,
  className,
}: {
  severity: RiskSeverity;
  className?: string;
}) {
  if (severity === "high") {
    return (
      <Badge variant="danger" className={className}>
        <ShieldAlert className="h-3 w-3 shrink-0" aria-hidden="true" />
        Yüksek risk
      </Badge>
    );
  }
  if (severity === "medium") {
    return (
      <Badge variant="warning" className={className}>
        <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
        Orta risk
      </Badge>
    );
  }
  if (severity === "low") {
    return (
      <Badge variant="positive" className={className}>
        <AlertCircle className="h-3 w-3 shrink-0" aria-hidden="true" />
        Düşük risk
      </Badge>
    );
  }
  return (
    <Badge variant="info" className={className}>
      <Info className="h-3 w-3 shrink-0" aria-hidden="true" />
      Bilgi
    </Badge>
  );
}

export function AnalysisStatusBadge({ status }: { status: AnalysisStatus }) {
  switch (status) {
    case "completed":
      return (
        <Badge variant="positive">
          <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
          Tamamlandı
        </Badge>
      );
    case "needs_review":
      return (
        <Badge variant="warning">
          <AlertTriangle className="h-3 w-3" aria-hidden="true" />
          İnceleme gerekli
        </Badge>
      );
    case "needs_input":
      return (
        <Badge variant="info">
          <Info className="h-3 w-3" aria-hidden="true" />
          Bilgi bekleniyor
        </Badge>
      );
    case "queued":
    case "running":
      return (
        <Badge variant="navy">
          <Clock className="h-3 w-3" aria-hidden="true" />
          {status === "queued" ? "Sırada" : "Analiz ediliyor"}
        </Badge>
      );
    case "cancelled":
      return (
        <Badge variant="neutral">
          <XCircle className="h-3 w-3" aria-hidden="true" />
          İptal edildi
        </Badge>
      );
    case "failed":
    default:
      return (
        <Badge variant="danger">
          <XCircle className="h-3 w-3" aria-hidden="true" />
          Başarısız
        </Badge>
      );
  }
}

export function DisclaimerBanner({
  text = FINANCIAL_DISCLAIMER,
  compact = false,
  className,
}: {
  text?: string;
  compact?: boolean;
  className?: string;
}) {
  return (
    <div
      role="note"
      className={cn(
        "flex items-start gap-2.5 rounded-xl border border-[#CBD5E1] bg-slate-50 text-slate-700",
        compact ? "px-3.5 py-2.5 text-xs" : "px-4 py-3 text-sm",
        className,
      )}
    >
      <Info
        className={cn(
          "shrink-0 text-[#0F2342]",
          compact ? "mt-0.5 h-3.5 w-3.5" : "mt-0.5 h-4 w-4",
        )}
        aria-hidden="true"
      />
      <p className="leading-relaxed">
        <span className="font-semibold text-[#0F2342]">Yasal Uyarı: </span>
        {text}
      </p>
    </div>
  );
}
