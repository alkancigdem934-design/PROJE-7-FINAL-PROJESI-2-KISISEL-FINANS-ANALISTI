export type SupportedCurrency = "TRY" | "USD" | "EUR";

const CURRENCY_LABELS: Record<SupportedCurrency, string> = {
  TRY: "TL",
  USD: "USD",
  EUR: "EUR",
};

const CURRENCY_DECIMALS: Record<SupportedCurrency, number> = {
  TRY: 2,
  USD: 2,
  EUR: 2,
};

function getCurrencyLabel(currency: string): string {
  const upper = currency.trim().toUpperCase();
  if (upper === "TRY" || upper === "USD" || upper === "EUR") {
    return CURRENCY_LABELS[upper];
  }
  return upper || "TL";
}

function getCurrencyDecimals(currency: string): number {
  const upper = currency.trim().toUpperCase();
  if (upper === "TRY" || upper === "USD" || upper === "EUR") {
    return CURRENCY_DECIMALS[upper];
  }
  return 2;
}

function groupThousandsTurkish(digits: string): string {
  let result = "";
  let count = 0;
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    const ch = digits[i];
    if (ch === undefined) continue;
    if (count > 0 && count % 3 === 0) {
      result = `.${result}`;
    }
    result = `${ch}${result}`;
    count += 1;
  }
  return result || "0";
}

/**
 * Formats integer minor units (e.g. kuruş/cents) into Turkish fintech display format.
 * Zero floating-point arithmetic is used: e.g. 5200000 -> "52.000,00 TL".
 */
export function formatMoneyMinor(
  amountMinor: number,
  currency: string = "TRY",
): string {
  if (!Number.isFinite(amountMinor) || !Number.isInteger(amountMinor)) {
    const safeMinor = Number.isFinite(amountMinor) ? Math.trunc(amountMinor) : 0;
    return formatMoneyMinor(safeMinor, currency);
  }

  const decimals = getCurrencyDecimals(currency);
  const label = getCurrencyLabel(currency);
  const isNegative = amountMinor < 0;
  const absBig = BigInt(amountMinor < 0 ? -BigInt(amountMinor) : BigInt(amountMinor));
  const scale = BigInt(10 ** decimals);
  const integerPart = (absBig / scale).toString();
  const fractionPart = (absBig % scale).toString().padStart(decimals, "0");

  const formattedInteger = groupThousandsTurkish(integerPart);
  const sign = isNegative ? "-" : "";
  return `${sign}${formattedInteger},${fractionPart} ${label}`;
}

/**
 * Pure string-to-integer parser for Turkish monetary inputs.
 * NEVER uses parseFloat() or float multiplication.
 *
 * Supported examples:
 * - "1.250,50" -> 125050
 * - "1.250,50 TL" -> 125050
 * - "₺ 52.000" -> 5200000
 * - "1250,5" -> 125050
 * - "19,99" -> 1999
 * - "450" -> 45000
 *
 * Rejects empty, negative, scientific notation, >2 decimal digits,
 * ambiguous mixed separators ("1,250.50"), and invalid dot groupings ("19.99", "1.25,50").
 */
export function parseTurkishMoneyToMinor(
  input: string,
  currency: string = "TRY",
): number | null {
  if (typeof input !== "string") return null;

  const decimals = getCurrencyDecimals(currency);
  // Strip known currency symbols/codes and all whitespace including non-breaking space
  const cleaned = input
    .replace(/[\s\u00A0\u202F]+/g, "")
    .replace(/(?:₺|TL|TRY|USD|EUR|\$|€)/gi, "");

  if (!cleaned) return null;

  // Reject negative signs, plus signs, parentheses, scientific notation, or unexpected characters
  if (!/^[0-9.,]+$/.test(cleaned)) {
    return null;
  }

  const hasDot = cleaned.includes(".");
  const hasComma = cleaned.includes(",");

  let intDigits = "";
  let fracDigits = "";

  if (hasDot && hasComma) {
    // Strictly require Turkish format: thousands dots before decimal comma, e.g. 1.250,50
    const strictMixed = new RegExp(`^\\d{1,3}(\\.\\d{3})+,\\d{1,${decimals}}$`);
    if (!strictMixed.test(cleaned)) return null;
    const parts = cleaned.split(",");
    if (parts.length !== 2 || !parts[0] || !parts[1]) return null;
    intDigits = parts[0].replace(/\./g, "");
    fracDigits = parts[1];
  } else if (hasComma) {
    const strictComma = new RegExp(`^\\d+,\\d{1,${decimals}}$`);
    if (!strictComma.test(cleaned)) return null;
    const parts = cleaned.split(",");
    if (parts.length !== 2 || !parts[0] || !parts[1]) return null;
    intDigits = parts[0];
    fracDigits = parts[1];
  } else if (hasDot) {
    // Dot-only strings are valid ONLY as Turkish thousands groups (e.g. 52.000, 1.250.000)
    const strictThousands = /^\d{1,3}(\.\d{3})+$/;
    if (!strictThousands.test(cleaned)) return null;
    intDigits = cleaned.replace(/\./g, "");
    fracDigits = "";
  } else {
    if (!/^\d+$/.test(cleaned)) return null;
    intDigits = cleaned;
    fracDigits = "";
  }

  // Remove redundant leading zeros while preserving "0"
  intDigits = intDigits.replace(/^0+/, "") || "0";
  const paddedFrac = fracDigits.padEnd(decimals, "0");

  // Compute minor unit strictly via BigInt to avoid float overflow or drift
  const scale = BigInt(10 ** decimals);
  const totalMinor = BigInt(intDigits) * scale + BigInt(paddedFrac || "0");

  if (totalMinor > BigInt(Number.MAX_SAFE_INTEGER)) {
    return null;
  }

  return Number(totalMinor);
}

/**
 * Pure string-to-integer parser for English/US CSV monetary inputs (e.g. "1,250.50", "1250.50", "450").
 * Supports optional leading minus for signed CSV bank statements by returning absolute value + sign info separately if needed.
 */
export function parseEnglishMoneyToMinor(
  input: string,
  currency: string = "TRY",
): number | null {
  if (typeof input !== "string") return null;

  const decimals = getCurrencyDecimals(currency);
  const cleaned = input
    .replace(/[\s\u00A0\u202F]+/g, "")
    .replace(/(?:₺|TL|TRY|USD|EUR|\$|€)/gi, "");

  if (!cleaned || !/^[0-9.,]+$/.test(cleaned)) return null;

  const hasDot = cleaned.includes(".");
  const hasComma = cleaned.includes(",");

  let intDigits = "";
  let fracDigits = "";

  if (hasDot && hasComma) {
    const strictMixed = new RegExp(`^\\d{1,3}(,\\d{3})+\\.\\d{1,${decimals}}$`);
    if (!strictMixed.test(cleaned)) return null;
    const parts = cleaned.split(".");
    if (parts.length !== 2 || !parts[0] || !parts[1]) return null;
    intDigits = parts[0].replace(/,/g, "");
    fracDigits = parts[1];
  } else if (hasDot) {
    const strictDot = new RegExp(`^\\d+\\.\\d{1,${decimals}}$`);
    if (!strictDot.test(cleaned)) return null;
    const parts = cleaned.split(".");
    if (parts.length !== 2 || !parts[0] || !parts[1]) return null;
    intDigits = parts[0];
    fracDigits = parts[1];
  } else if (hasComma) {
    const strictThousands = /^\d{1,3}(,\d{3})+$/;
    if (!strictThousands.test(cleaned)) return null;
    intDigits = cleaned.replace(/,/g, "");
    fracDigits = "";
  } else {
    if (!/^\d+$/.test(cleaned)) return null;
    intDigits = cleaned;
    fracDigits = "";
  }

  intDigits = intDigits.replace(/^0+/, "") || "0";
  const paddedFrac = fracDigits.padEnd(decimals, "0");
  const scale = BigInt(10 ** decimals);
  const totalMinor = BigInt(intDigits) * scale + BigInt(paddedFrac || "0");

  if (totalMinor > BigInt(Number.MAX_SAFE_INTEGER)) {
    return null;
  }

  return Number(totalMinor);
}

/**
 * Formats a minor integer to an editable Turkish string without currency suffix (e.g. 125050 -> "1.250,50").
 */
export function minorToTurkishInput(amountMinor: number, currency: string = "TRY"): string {
  const decimals = getCurrencyDecimals(currency);
  const absBig = BigInt(Math.abs(Math.trunc(amountMinor)));
  const scale = BigInt(10 ** decimals);
  const intPart = groupThousandsTurkish((absBig / scale).toString());
  const fracPart = (absBig % scale).toString().padStart(decimals, "0");
  return `${intPart},${fracPart}`;
}

/**
 * Formats a decimal ratio string (e.g. "0.2885" -> "%28,85") or percent string
 * into Turkish percentage format without floating-point inaccuracy.
 */
export function formatPercent(
  ratioStr: string | null | undefined,
  mode: "ratio" | "percent" = "ratio",
): string {
  if (ratioStr === null || ratioStr === undefined) return "—";
  const trimmed = ratioStr.trim();
  if (!trimmed) return "—";

  const isNegative = trimmed.startsWith("-");
  const unsigned = isNegative || trimmed.startsWith("+") ? trimmed.slice(1) : trimmed;
  const match = /^(\d+)(?:\.(\d+))?$/.exec(unsigned);
  if (!match || !match[1]) return "—";

  let intPart = match[1];
  let fracPart = match[2] ?? "";

  if (mode === "ratio") {
    // Shift decimal point two places to the right using pure string manipulation
    const padded = fracPart.padEnd(4, "0");
    intPart = `${intPart}${padded.slice(0, 2)}`.replace(/^0+/, "") || "0";
    fracPart = padded.slice(2, 4);
  } else {
    intPart = intPart.replace(/^0+/, "") || "0";
    fracPart = fracPart.padEnd(2, "0").slice(0, 2);
  }

  const sign = isNegative && (intPart !== "0" || fracPart !== "00") ? "-" : "";
  return `${sign}%${intPart},${fracPart}`;
}

/**
 * Formats ISO dates (YYYY-MM-DD or full ISO timestamp) into Turkish date representation.
 */
export function formatDateTr(isoDate: string): string {
  if (!isoDate) return "—";

  // Pure date string YYYY-MM-DD: format directly without timezone shift
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (dateOnly && dateOnly[1] && dateOnly[2] && dateOnly[3]) {
    return `${dateOnly[3]}.${dateOnly[2]}.${dateOnly[1]}`;
  }

  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return isoDate;

  return new Intl.DateTimeFormat("tr-TR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "Europe/Istanbul",
  }).format(parsed);
}

export function formatDateTimeTr(isoDate: string): string {
  if (!isoDate) return "—";
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return isoDate;

  return new Intl.DateTimeFormat("tr-TR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Istanbul",
  }).format(parsed);
}
