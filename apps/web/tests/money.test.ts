import { describe, expect, it } from "vitest";
import {
  formatDateTr,
  formatMoneyMinor,
  formatPercent,
  minorToTurkishInput,
  parseEnglishMoneyToMinor,
  parseTurkishMoneyToMinor,
} from "@/lib/money";

describe("formatMoneyMinor", () => {
  it("formats TRY minor units with Turkish grouping and TL suffix", () => {
    expect(formatMoneyMinor(5200000, "TRY")).toBe("52.000,00 TL");
    expect(formatMoneyMinor(125050)).toBe("1.250,50 TL");
    expect(formatMoneyMinor(1999, "TRY")).toBe("19,99 TL");
    expect(formatMoneyMinor(5, "TRY")).toBe("0,05 TL");
    expect(formatMoneyMinor(0, "TRY")).toBe("0,00 TL");
  });

  it("formats negative minor units cleanly", () => {
    expect(formatMoneyMinor(-450000, "TRY")).toBe("-4.500,00 TL");
    expect(formatMoneyMinor(-5, "TRY")).toBe("-0,05 TL");
  });

  it("formats USD and EUR cleanly", () => {
    expect(formatMoneyMinor(125050, "USD")).toBe("1.250,50 USD");
    expect(formatMoneyMinor(999900, "EUR")).toBe("9.999,00 EUR");
  });
});

describe("parseTurkishMoneyToMinor", () => {
  it("parses valid Turkish monetary formats without float drift", () => {
    expect(parseTurkishMoneyToMinor("1.250,50 TL")).toBe(125050);
    expect(parseTurkishMoneyToMinor("1.250,50")).toBe(125050);
    expect(parseTurkishMoneyToMinor("₺ 52.000")).toBe(5200000);
    expect(parseTurkishMoneyToMinor("52.000")).toBe(5200000);
    expect(parseTurkishMoneyToMinor("1.000.000,99")).toBe(100000099);
    expect(parseTurkishMoneyToMinor("1250,50")).toBe(125050);
    expect(parseTurkishMoneyToMinor("1250,5")).toBe(125050);
    expect(parseTurkishMoneyToMinor("19,99")).toBe(1999);
    expect(parseTurkishMoneyToMinor("450")).toBe(45000);
    expect(parseTurkishMoneyToMinor("0")).toBe(0);
    expect(parseTurkishMoneyToMinor("0,10")).toBe(10);
    expect(parseTurkishMoneyToMinor("0,20")).toBe(20);
  });

  it("avoids classic binary float drift (19.99 * 100 and 1.15 * 100)", () => {
    expect(parseTurkishMoneyToMinor("19,99")).toBe(1999);
    expect(parseTurkishMoneyToMinor("1,15")).toBe(115);
    expect(parseTurkishMoneyToMinor("1,14")).toBe(114);
    expect(parseTurkishMoneyToMinor("2,30")).toBe(230);
    const sum = (parseTurkishMoneyToMinor("0,10") ?? 0) + (parseTurkishMoneyToMinor("0,20") ?? 0);
    expect(sum).toBe(30);
    expect(formatMoneyMinor(sum)).toBe("0,30 TL");
  });

  it("rejects negative, invalid, scientific, and ambiguous mixed strings", () => {
    expect(parseTurkishMoneyToMinor("")).toBeNull();
    expect(parseTurkishMoneyToMinor("   ")).toBeNull();
    expect(parseTurkishMoneyToMinor("-100")).toBeNull();
    expect(parseTurkishMoneyToMinor("-1.250,50")).toBeNull();
    expect(parseTurkishMoneyToMinor("(500)")).toBeNull();
    expect(parseTurkishMoneyToMinor("1,250.50")).toBeNull(); // US mixed in TR parser
    expect(parseTurkishMoneyToMinor("19.99")).toBeNull(); // ambiguous dot decimal in TR parser
    expect(parseTurkishMoneyToMinor("1.25,50")).toBeNull(); // broken grouping
    expect(parseTurkishMoneyToMinor("19,999")).toBeNull(); // >2 decimal digits
    expect(parseTurkishMoneyToMinor("1e5")).toBeNull(); // scientific notation
    expect(parseTurkishMoneyToMinor("1,2,3")).toBeNull();
    expect(parseTurkishMoneyToMinor("abc")).toBeNull();
  });
});

describe("parseEnglishMoneyToMinor", () => {
  it("parses valid US/EN CSV number formats", () => {
    expect(parseEnglishMoneyToMinor("1,250.50")).toBe(125050);
    expect(parseEnglishMoneyToMinor("1250.50")).toBe(125050);
    expect(parseEnglishMoneyToMinor("1,000")).toBe(100000);
    expect(parseEnglishMoneyToMinor("450")).toBe(45000);
  });

  it("rejects Turkish mixed format in EN parser", () => {
    expect(parseEnglishMoneyToMinor("1.250,50")).toBeNull();
    expect(parseEnglishMoneyToMinor("-50.00")).toBeNull();
  });
});

describe("minorToTurkishInput", () => {
  it("formats editable Turkish money strings cleanly", () => {
    expect(minorToTurkishInput(125050)).toBe("1.250,50");
    expect(minorToTurkishInput(5200000)).toBe("52.000,00");
  });
});

describe("formatPercent", () => {
  it("formats ratio strings into Turkish percentage strings", () => {
    expect(formatPercent("0.2885")).toBe("%28,85");
    expect(formatPercent("0.3856")).toBe("%38,56");
    expect(formatPercent("1.0")).toBe("%100,00");
    expect(formatPercent("0")).toBe("%0,00");
    expect(formatPercent("-0.05")).toBe("-%5,00");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
  });

  it("supports explicit percent mode", () => {
    expect(formatPercent("38.46", "percent")).toBe("%38,46");
    expect(formatPercent("100", "percent")).toBe("%100,00");
  });
});

describe("formatDateTr", () => {
  it("formats YYYY-MM-DD without timezone drift", () => {
    expect(formatDateTr("2026-12-01")).toBe("01.12.2026");
    expect(formatDateTr("2026-01-15")).toBe("15.01.2026");
    expect(formatDateTr("")).toBe("—");
  });
});
