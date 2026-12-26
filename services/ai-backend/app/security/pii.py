"""Deterministic PII and secret redaction utilities (KVKK data minimization)."""

from __future__ import annotations

import re

# API keys & provider secrets (scrub first so inner digits aren't partially matched)
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsb_secret_[A-Za-z0-9_\-]{8,}\b"), "[REDACTED_SECRET]"),
    (re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{12,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{16,}\b"), "[REDACTED_API_KEY]"),
)

# Turkish IBAN: TR followed by 24 digits (with optional spaces/dashes between groups)
_TR_IBAN_PATTERN = re.compile(r"(?i)\bTR\d{2}(?:[\s-]?\d{4}){5}[\s-]?\d{2}\b|\bTR\d{24}\b")

# Email addresses
_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

# Credit card PAN candidates (13 to 19 digits, optionally grouped by space/hyphen)
_PAN_PATTERN = re.compile(r"\b(?:\d[ \-]?){13,18}\d\b")

# Turkish National ID (TCKN): 11 digits starting with 1-9
_TCKN_PATTERN = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")


def _luhn_valid(digits: str) -> bool:
    if len(digits) < 13 or len(digits) > 19 or not digits.isdigit():
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        num = ord(ch) - 48
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def _replace_pan(match: re.Match[str]) -> str:
    raw = match.group(0)
    digits = re.sub(r"\D", "", raw)
    if 13 <= len(digits) <= 19 and (_luhn_valid(digits) or len(digits) == 16):
        return "[REDACTED_CARD]"
    return raw


def redact_pii(text: str) -> str:
    """Scrub API keys, IBANs, email addresses, credit card PANs, and TCKN from text."""
    if not text:
        return text
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    result = _TR_IBAN_PATTERN.sub("[REDACTED_IBAN]", result)
    result = _EMAIL_PATTERN.sub("[REDACTED_EMAIL]", result)
    result = _PAN_PATTERN.sub(_replace_pan, result)
    result = _TCKN_PATTERN.sub("[REDACTED_TCKN]", result)
    return result


def contains_pii(text: str) -> bool:
    """Return True if deterministic PII or secret redaction modifies the input."""
    return redact_pii(text) != text
