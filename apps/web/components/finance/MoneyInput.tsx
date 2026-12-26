"use client";

import * as React from "react";
import { Input } from "@/components/ui/input";
import {
  formatMoneyMinor,
  parseTurkishMoneyToMinor,
  type SupportedCurrency,
} from "@/lib/money";

export interface MoneyInputProps {
  id?: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  currency?: SupportedCurrency;
  placeholder?: string;
  error?: string;
  required?: boolean;
  disabled?: boolean;
  helperText?: string;
}

export function MoneyInput({
  id,
  label,
  value,
  onChange,
  currency = "TRY",
  placeholder = "Örn. 1.250,50",
  error,
  required,
  disabled,
  helperText,
}: MoneyInputProps) {
  const generatedId = React.useId();
  const inputId = id ?? generatedId;
  const parsedMinor = value.trim()
    ? parseTurkishMoneyToMinor(value, currency)
    : null;
  const hasInvalidPreview = value.trim().length > 0 && parsedMinor === null;

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={inputId}
        className="block text-sm font-medium text-slate-800"
      >
        {label}
        {required ? <span className="ml-0.5 text-[#B91C1C]">*</span> : null}
      </label>
      <div className="relative">
        <Input
          id={inputId}
          type="text"
          inputMode="decimal"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          error={Boolean(error || hasInvalidPreview)}
          disabled={disabled}
          className="pr-14 tabular-nums"
          aria-describedby={`${inputId}-hint`}
        />
        <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs font-semibold text-slate-500">
          {currency === "TRY" ? "TL" : currency}
        </span>
      </div>
      <div id={`${inputId}-hint`} className="text-xs">
        {error ? (
          <p className="font-medium text-[#B91C1C]">{error}</p>
        ) : hasInvalidPreview ? (
          <p className="font-medium text-[#B91C1C]">
            Geçerli bir Türkçe tutar girin (örn. 1.250,50 veya 52.000).
          </p>
        ) : parsedMinor !== null ? (
          <p className="text-[#0F766E] font-medium tabular-nums">
            Algılanan tutar: {formatMoneyMinor(parsedMinor, currency)}
          </p>
        ) : helperText ? (
          <p className="text-slate-500">{helperText}</p>
        ) : (
          <p className="text-slate-400">
            Ondalık ayırıcı olarak virgül kullanın (örn. 1.250,50).
          </p>
        )}
      </div>
    </div>
  );
}
