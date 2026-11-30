"""PII detection and redaction for privacy-safe handling / logs."""

from __future__ import annotations

import re
from typing import List, Tuple

# (pattern, replacement). Order matters for overlapping shapes.
_REDACT_RULES: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE), "[REDACTED_PAN]"),
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "[REDACTED_AADHAAR]"),
    (re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b"), "[REDACTED_PHONE]"),
    (re.compile(r"\b(?:otp|one[\s-]?time[\s-]?password)\b", re.IGNORECASE), "[REDACTED_OTP]"),
    (
        re.compile(
            r"\b(?:account(?:\s+number)?|a/?c)\s*[:=#]?\s*\d{6,}\b",
            re.IGNORECASE,
        ),
        "[REDACTED_ACCOUNT]",
    ),
]

# Detection patterns kept in sync with redaction (also used by guardrails).
PII_PATTERNS = [
    r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",  # PAN
    r"\b\d{4}\s?\d{4}\s?\d{4}\b",  # Aadhaar-like
    r"\b(?:otp|one time password)\b",
    r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b",
    r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b",  # Indian phone
    r"\baccount(?: number)?\b",
]


def detect_pii(text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in PII_PATTERNS)


def redact_pii(text: str) -> str:
    """Replace PAN / Aadhaar / email / phone / OTP / account numbers before logging."""
    if not text:
        return text
    out = text
    for pattern, replacement in _REDACT_RULES:
        out = pattern.sub(replacement, out)
    # Soften bare "account number" mentions without digits (still avoid echoing KYC intent).
    out = re.sub(r"\baccount(?:\s+number)?\b", "[REDACTED_ACCOUNT_REF]", out, flags=re.IGNORECASE)
    return out
