"""Context-only answer composition for factual answers and refusals."""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from src.rag.validate import sentence_count

URL_RE = re.compile(r"https?://\S+")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def footer(last_updated: str) -> str:
    return f"Last updated from sources: {last_updated}"


def _strip_urls(text: str) -> str:
    cleaned = URL_RE.sub("", text)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned)
    return cleaned.strip(" .") + ("." if cleaned.strip() else "")


def _limit_sentences(text: str, max_sentences: int = 2) -> str:
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(text.strip()) if p.strip()]
    if len(parts) <= max_sentences:
        body = " ".join(parts)
    else:
        body = " ".join(parts[:max_sentences])
    return body if body.endswith((".", "!", "?")) else body + "."


def compose_factual_answer(row: Dict[str, Any]) -> Dict[str, Any]:
    metadata = row["metadata"]
    fact_type = metadata.get("fact_type")
    # Factsheet answers cite the AMC page; other facts use the chunk source_url.
    if fact_type == "factsheet_link" and metadata.get("official_url"):
        citation = metadata["official_url"]
    else:
        citation = metadata["source_url"]
    last_updated = metadata["last_updated"]

    # Body must not embed extra URLs; leave exactly one citation via Source:.
    body = _limit_sentences(_strip_urls(row["document"]), max_sentences=2)
    answer = f"{body} Source: {citation} {footer(last_updated)}"
    # Safety: composed answers must stay within the product sentence budget.
    if sentence_count(answer) > 3:
        body = _limit_sentences(body, max_sentences=1)
        answer = f"{body} Source: {citation} {footer(last_updated)}"

    return {
        "answer": answer,
        "citation": citation,
        "last_updated": last_updated,
        "refused": False,
        "refusal_reason": None,
    }


def compose_refusal(
    reason: str,
    answer: str,
    citation: Optional[str] = None,
    last_updated: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "answer": answer,
        "citation": citation,
        "last_updated": last_updated,
        "refused": True,
        "refusal_reason": reason,
    }


def advisory_refusal(amfi_url: str) -> Dict[str, Any]:
    return compose_refusal(
        reason="advisory",
        answer=(
            "I can only help with factual scheme information and cannot recommend or compare investments. "
            f"For investor education, see {amfi_url}."
        ),
        citation=amfi_url,
    )


def pii_refusal() -> Dict[str, Any]:
    return compose_refusal(
        reason="pii",
        answer="I cannot process personal or sensitive financial details. Please remove identifiers and ask a facts-only scheme question.",
    )


def oos_refusal(sebi_url: str) -> Dict[str, Any]:
    return compose_refusal(
        reason="oos",
        answer=(
            "I only cover the curated HDFC mutual fund corpus in this MVP. "
            f"For broader investor resources, see {sebi_url}."
        ),
        citation=sebi_url,
    )


def insufficient_evidence_refusal() -> Dict[str, Any]:
    return compose_refusal(
        reason="insufficient_evidence",
        answer="I do not have enough grounded evidence in the current corpus to answer that fact reliably.",
    )


def performance_redirect(row: Dict[str, Any]) -> Dict[str, Any]:
    metadata = row["metadata"]
    citation = metadata.get("official_url") or metadata["source_url"]
    last_updated = metadata["last_updated"]
    answer = (
        "I cannot calculate or comment on returns or performance. "
        f"Please use the official scheme factsheet instead: {citation} {footer(last_updated)}"
    )
    return compose_refusal(
        reason="performance",
        answer=answer,
        citation=citation,
        last_updated=last_updated,
    )
