"""Rule-based guardrails for the facts-only assistant."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from src.config import load_config
from src.rag.pii import detect_pii  # re-exported for callers / tests

ADVISORY_PATTERNS = [
    r"\bshould i\b",
    r"\bwhich (fund|scheme) is better\b",
    r"\bbetter for me\b",
    r"\bwhich .* better\b",
    r"\brecommend\b",
    r"\bsuggest\b",
    r"\bbest (fund|scheme|option)\b",
    r"\bgood investment\b",
    r"\bworth investing\b",
    r"\bbetter than\b",
    r"\bcompare\b",
]

PERFORMANCE_PATTERNS = [
    r"\breturn(s)?\b",
    r"\bperformance\b",
    r"\bcagr\b",
    r"\bxirr\b",
    r"\bnav growth\b",
    r"\b1[- ]year\b",
    r"\b3[- ]year\b",
    r"\b5[- ]year\b",
    r"\bprofit\b",
]

# Longer / more specific phrases win (see detect_fact_type). Avoid bare
# substrings like "ter" which falsely match inside "riskometer".
FACT_TYPE_HINTS = {
    "expense_ratio": ["expense ratio", "total expense", "ter"],
    "exit_load": ["exit load", "redemption load", "redeem"],
    "min_sip": ["minimum sip", "min sip", "sip amount", "sip"],
    "lock_in": ["lock-in", "lock in", "lockin", "elss"],
    "riskometer": ["riskometer", "risk classification", "risk category", "risk rating"],
    "benchmark": ["benchmark", "benchmark index"],
    "category": ["fund category", "scheme category", "category"],
    "sub_category": ["sub-category", "sub category", "subcategory"],
    "nav": ["net asset value", "latest nav", "nav"],
    "process_docs": [
        "capital gains report",
        "download statement",
        "download report",
        "capital gains",
        "mutual fund statement",
    ],
    "factsheet_link": ["factsheet", "scheme information document", "scheme document", "sid"],
}

# Distinctive scheme tokens used when the full scheme name is absent.
SCHEME_ALIASES = {
    "hdfc-silver-fof": ["silver etf fof", "silver fof", "silver etf", "silver"],
    "hdfc-mid-cap": ["mid-cap", "mid cap", "midcap"],
    "hdfc-small-cap": ["small-cap", "small cap", "smallcap"],
    "hdfc-large-cap": ["large-cap", "large cap", "largecap"],
    "hdfc-multi-cap": ["multi-cap", "multi cap", "multicap"],
}

OUT_OF_SCOPE_PATTERNS = [
    r"\bcrypto\b",
    r"\binsurance\b",
    r"\bstock(s)?\b",
    r"\bfixed deposit\b",
    r"\bppf\b",
    r"\bsbi mutual fund\b",
    r"\baxis mutual fund\b",
    r"\bicici\b",
]


def _contains_any(text: str, patterns: List[str]) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def classify_intent(question: str) -> str:
    text = question.strip().lower()
    if detect_pii(text):
        return "pii"
    if _contains_any(text, ADVISORY_PATTERNS):
        return "advisory"
    if _contains_any(text, PERFORMANCE_PATTERNS):
        return "performance"
    if _contains_any(text, OUT_OF_SCOPE_PATTERNS):
        return "oos"
    return "factual"


def detect_scheme_key(question: str, config: Optional[Dict[str, Any]] = None) -> Optional[str]:
    cfg = config or load_config()
    text = question.lower()

    # Prefer longest alias / full-name hits so "mid cap" does not steal "multi cap".
    ranked: List[Tuple[int, str]] = []
    for scheme in cfg["schemes"]:
        key = scheme["key"]
        name = scheme["name"].lower()
        candidates = [name, key.replace("-", " ")]
        candidates.extend(SCHEME_ALIASES.get(key, []))
        best = 0
        for candidate in candidates:
            if candidate and candidate in text:
                best = max(best, len(candidate))
        if best:
            ranked.append((best, key))

    if ranked:
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return ranked[0][1]
    return None


def _hint_matches(text: str, hint: str) -> bool:
    """Substring match with word-ish boundaries for short tokens (e.g. ter, nav, sip)."""
    hint = hint.lower().strip()
    if not hint:
        return False
    if " " in hint or "-" in hint:
        return hint in text
    return re.search(rf"(?<![a-z0-9]){re.escape(hint)}(?![a-z0-9])", text) is not None


def detect_fact_type(question: str) -> Optional[str]:
    text = question.lower()
    best_type: Optional[str] = None
    best_len = -1
    for fact_type, hints in FACT_TYPE_HINTS.items():
        for hint in hints:
            if _hint_matches(text, hint) and len(hint) > best_len:
                best_type = fact_type
                best_len = len(hint)
    return best_type


def analyze_question(question: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    intent = classify_intent(question)
    return {
        "intent": intent,
        "scheme_key": detect_scheme_key(question, config),
        "fact_type": detect_fact_type(question),
    }
