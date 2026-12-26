import {
  parseEnglishMoneyToMinor,
  parseTurkishMoneyToMinor,
  type SupportedCurrency,
} from "@/lib/money";
import type { CsvImportPreviewRow, TransactionType } from "@/lib/types";

const FORMULA_PREFIXES = ["=", "+", "-", "@", "\t", "\r"];

export function sanitizeCsvCell(raw: string): { value: string; sanitized: boolean } {
  const trimmedStart = raw.replace(/^ +/, "");
  if (
    trimmedStart.length > 0 &&
    FORMULA_PREFIXES.some((prefix) => trimmedStart.startsWith(prefix))
  ) {
    return { value: `'${trimmedStart}`, sanitized: true };
  }
  return { value: raw.trim(), sanitized: false };
}

export function detectDelimiter(sampleText: string): "," | ";" {
  const firstLine = sampleText.split(/\r?\n/, 1)[0] ?? "";
  const semicolons = (firstLine.match(/;/g) ?? []).length;
  const commas = (firstLine.match(/,/g) ?? []).length;
  return semicolons >= commas ? ";" : ",";
}

export function parseCsvText(rawText: string): {
  headers: string[];
  rows: string[][];
  delimiter: "," | ";";
} {
  const normalized = rawText.replace(/^\uFEFF/, "");
  const delimiter = detectDelimiter(normalized);
  const parsedRows: string[][] = [];

  let currentRow: string[] = [];
  let currentField = "";
  let inQuotes = false;

  for (let i = 0; i < normalized.length; i += 1) {
    const ch = normalized[i];
    const next = normalized[i + 1];

    if (inQuotes) {
      if (ch === '"' && next === '"') {
        currentField += '"';
        i += 1;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        currentField += ch;
      }
      continue;
    }

    if (ch === '"') {
      inQuotes = true;
    } else if (ch === delimiter) {
      currentRow.push(currentField.trim());
      currentField = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && next === "\n") {
        i += 1;
      }
      currentRow.push(currentField.trim());
      if (currentRow.some((cell) => cell.length > 0)) {
        parsedRows.push(currentRow);
      }
      currentRow = [];
      currentField = "";
    } else {
      currentField += ch;
    }
  }

  if (currentField.length > 0 || currentRow.length > 0) {
    currentRow.push(currentField.trim());
    if (currentRow.some((cell) => cell.length > 0)) {
      parsedRows.push(currentRow);
    }
  }

  const headers = parsedRows[0] ?? [];
  const rows = parsedRows.slice(1);
  return { headers, rows, delimiter };
}

export interface CsvColumnMapping {
  dateIndex: number;
  descriptionIndex: number;
  amountIndex: number;
  currencyIndex: number; // -1 if unmapped
  typeIndex: number; // -1 if unmapped
}

function normalizeDateToIso(input: string): string | null {
  const trimmed = input.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    return trimmed;
  }
  const trDate = /^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/.exec(trimmed);
  if (trDate && trDate[1] && trDate[2] && trDate[3]) {
    const d = trDate[1].padStart(2, "0");
    const m = trDate[2].padStart(2, "0");
    const y = trDate[3];
    const dayNum = Number(d);
    const monthNum = Number(m);
    if (monthNum >= 1 && monthNum <= 12 && dayNum >= 1 && dayNum <= 31) {
      return `${y}-${m}-${d}`;
    }
  }
  return null;
}

function normalizeCurrency(input: string | undefined, fallback: SupportedCurrency): SupportedCurrency {
  if (!input) return fallback;
  const upper = input.trim().toUpperCase();
  if (upper === "TL" || upper === "TRY" || upper === "₺") return "TRY";
  if (upper === "USD" || upper === "$") return "USD";
  if (upper === "EUR" || upper === "€") return "EUR";
  return fallback;
}

function inferType(rawType: string | undefined, rawAmount: string, description: string): TransactionType {
  const t = (rawType ?? "").trim().toLowerCase();
  if (t.includes("gelir") || t === "income" || t === "alacak") return "income";
  if (t.includes("borç") || t.includes("borc") || t.includes("kredi") || t === "debt_payment") {
    return "debt_payment";
  }
  if (t.includes("tasarruf") || t.includes("birikim") || t === "saving") return "saving";
  if (t.includes("gider") || t === "expense" || t === "borçlu" || t === "harcama") return "expense";

  const trimmedAmount = rawAmount.trim();
  if (trimmedAmount.startsWith("-")) return "expense";
  if (trimmedAmount.startsWith("+")) return "income";

  const desc = description.toLowerCase();
  if (desc.includes("maaş") || desc.includes("maas") || desc.includes("prim")) return "income";
  if (desc.includes("kredi taksit") || desc.includes("borç ödeme")) return "debt_payment";
  if (desc.includes("birikim") || desc.includes("tasarruf")) return "saving";
  return "expense";
}

function inferCategorySlug(type: TransactionType, description: string): string {
  const d = description.toLowerCase();
  if (type === "income") {
    return d.includes("maaş") || d.includes("maas") ? "maas" : "ek-gelir";
  }
  if (type === "debt_payment") return "kredi-borc";
  if (type === "saving") return "tasarruf";

  if (d.includes("kira") || d.includes("aidat")) return "kira";
  if (d.includes("market") || d.includes("migros") || d.includes("a101") || d.includes("bim") || d.includes("şok")) {
    return "market";
  }
  if (d.includes("fatura") || d.includes("elektrik") || d.includes("su ") || d.includes("doğalgaz") || d.includes("internet")) {
    return "fatura";
  }
  if (d.includes("ulaşım") || d.includes("taksi") || d.includes("akaryakıt") || d.includes("istanbulkart")) {
    return "ulasim";
  }
  if (d.includes("restoran") || d.includes("kafe") || d.includes("yemek") || d.includes("kahve")) {
    return "disarida-yemek";
  }
  if (d.includes("netflix") || d.includes("spotify") || d.includes("abonelik") || d.includes("youtube")) {
    return "abonelik";
  }
  if (d.includes("eczane") || d.includes("hastane") || d.includes("sağlık")) return "saglik";
  if (d.includes("okul") || d.includes("kurs") || d.includes("kitap")) return "egitim";
  return "diger-gider";
}

export function buildCsvPreviewRows(
  rows: string[][],
  mapping: CsvColumnMapping,
  numberFormat: "tr" | "en",
  defaultCurrency: SupportedCurrency,
): CsvImportPreviewRow[] {
  const seenKeys = new Set<string>();

  return rows.map((row, idx) => {
    const issues: string[] = [];
    let formulaSanitized = false;

    const rawDate = row[mapping.dateIndex] ?? "";
    const rawDesc = row[mapping.descriptionIndex] ?? "";
    const rawAmount = row[mapping.amountIndex] ?? "";
    const rawCurrency = mapping.currencyIndex >= 0 ? row[mapping.currencyIndex] : undefined;
    const rawType = mapping.typeIndex >= 0 ? row[mapping.typeIndex] : undefined;

    const safeDesc = sanitizeCsvCell(rawDesc);
    if (safeDesc.sanitized) {
      formulaSanitized = true;
    }

    const safeDate = sanitizeCsvCell(rawDate);
    if (safeDate.sanitized) {
      formulaSanitized = true;
    }

    const isoDate = normalizeDateToIso(rawDate);
    if (!isoDate) {
      issues.push("Geçersiz tarih formatı (YYYY-AA-GG veya GG.AA.YYYY beklenir).");
    }

    if (!safeDesc.value) {
      issues.push("Açıklama boş olamaz.");
    }

    const currency = normalizeCurrency(rawCurrency, defaultCurrency);
    // Strip leading +/- solely for minor-unit magnitude parsing (type inference reads original rawAmount)
    const strippedSignAmount = rawAmount.trim().replace(/^[+-]/, "");
    const amountMinor =
      numberFormat === "tr"
        ? parseTurkishMoneyToMinor(strippedSignAmount, currency)
        : parseEnglishMoneyToMinor(strippedSignAmount, currency);

    if (amountMinor === null || amountMinor <= 0) {
      issues.push(
        numberFormat === "tr"
          ? "Tutar Türkçe formata uymuyor veya pozitif değil (örn. 1.250,50)."
          : "Tutar İngilizce formata uymuyor veya pozitif değil (örn. 1,250.50).",
      );
    }

    const txType = inferType(rawType, rawAmount, safeDesc.value);
    const categorySlug = inferCategorySlug(txType, safeDesc.value);

    let status: CsvImportPreviewRow["status"] = "valid";
    if (issues.length > 0) {
      status = "invalid";
    } else if (isoDate && amountMinor !== null) {
      const dedupKey = `${isoDate}|${amountMinor}|${currency}|${safeDesc.value.toLowerCase()}`;
      if (seenKeys.has(dedupKey)) {
        status = "duplicate";
        issues.push("Dosya içinde mükerrer kayıt tespit edildi.");
      } else {
        seenKeys.add(dedupKey);
      }
    }

    return {
      row_index: idx + 1,
      date: isoDate ?? rawDate,
      description: safeDesc.value,
      amount_raw: rawAmount,
      amount_minor: amountMinor,
      currency,
      type: txType,
      category_slug: categorySlug,
      status,
      formula_sanitized: formulaSanitized,
      issues,
    };
  });
}

export const SAMPLE_TURKISH_CSV = [
  "Tarih;Açıklama;Tutar;Para Birimi;Tür",
  "01.12.2026;Aylık Net Maaş;52.000,00;TRY;gelir",
  "02.12.2026;Ev Kirası;15.000,00;TRY;gider",
  "05.12.2026;Migros Market Alışverişi;3.450,75;TRY;gider",
  "08.12.2026;İstanbulkart ve Ulaşım;1.200,00;TRY;gider",
  "10.12.2026;Kredi Taksidi;5.000,00;TRY;borç",
  "12.12.2026;Dijital Abonelikler;450,00;TRY;gider",
  "14.12.2026;Dışarıda Yemek;1.850,50;TRY;gider",
  "14.12.2026;Dışarıda Yemek;1.850,50;TRY;gider",
  "15.12.2026;=SUM(A1:A2) Test Güvenlik Satırı;125,00;TRY;gider",
].join("\n");
