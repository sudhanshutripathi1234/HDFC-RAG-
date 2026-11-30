"""Post-generation validators for answer format compliance."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List

URL_RE = re.compile(r"https?://\S+")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
BANNED_PHRASES = [
    "you should invest",
    "best fund",
    "i recommend",
    "better fund",
]


def sentence_count(text: str) -> int:
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(text.strip()) if p.strip()]
    return len(parts)


def extract_numbers(text: str) -> List[str]:
    return re.findall(r"\d+(?:\.\d+)?%?", text)


def validate_answer(payload: Dict[str, Any], context_texts: Iterable[str]) -> Dict[str, Any]:
    answer = payload["answer"]
    links = URL_RE.findall(answer)
    if payload["refused"]:
        return payload
    if sentence_count(answer) > 3:
        raise ValueError("Answer exceeds 3 sentences")
    if len(links) != 1:
        raise ValueError("Answer must include exactly one URL")
    if "Last updated from sources:" not in answer:
        raise ValueError("Missing footer")
    lowered = answer.lower()
    if any(phrase in lowered for phrase in BANNED_PHRASES):
        raise ValueError("Answer contains advisory language")

    context_blob = " ".join(context_texts)
    answer_numbers = [
        token
        for token in extract_numbers(answer)
        if token not in extract_numbers(payload.get("last_updated") or "")
    ]
    for token in answer_numbers:
        if token not in context_blob:
            raise ValueError(f"Number {token} not grounded in context")
    return payload
