"""End-to-end ask() pipeline for Phase 2."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.config import load_config
from src.rag.generate import (
    advisory_refusal,
    compose_factual_answer,
    footer,
    insufficient_evidence_refusal,
    oos_refusal,
    performance_redirect,
    pii_refusal,
)
from src.rag.guardrails import analyze_question
from src.rag.llm import complete, resolve_llm
from src.rag.retrieval import retrieve_chunks
from src.rag.validate import validate_answer

# Compact system brief — keep prompt tokens low for Groq free-tier TPM/TPD.
_SYSTEM_BRIEF = (
    "Facts-only MF FAQ. Use CONTEXT only. Max 3 short sentences. "
    "Cite exactly once as 'Source: {url}'. End with '{footer_line}'. "
    "No markdown/brackets. No advice, rankings, or return math. No invented numbers."
)


def _context_chunks(config: Dict[str, Any]) -> int:
    return max(1, int((config.get("generation") or {}).get("context_chunks", 1)))


def _context_block(rows: List[Dict[str, Any]], limit: int) -> str:
    """Pass only the top grounded fact(s); corpus chunks are already atomic."""
    lines = []
    for row in rows[:limit]:
        meta = row["metadata"]
        lines.append(
            f"{row['document']} | source_url={meta['source_url']} | "
            f"last_updated={meta['last_updated']}"
        )
    return "\n".join(lines)


def _should_skip_llm(rows: List[Dict[str, Any]], config: Dict[str, Any]) -> bool:
    """Exact atomic hits need no model rewrite — saves Groq RPM/TPM entirely."""
    generation = config.get("generation") or {}
    if not generation.get("skip_llm_on_exact_match", True):
        return False
    if not rows:
        return False
    top = rows[0]
    if top.get("match") != "exact_id":
        return False
    return (top.get("metadata") or {}).get("confidence", "low") == "high"


def _llm_factual_answer(
    question: str,
    rows: List[Dict[str, Any]],
    config: Dict[str, Any],
    repair_error: Optional[str] = None,
) -> Dict[str, Any]:
    top = rows[0]["metadata"]
    citation = top["source_url"]
    last_updated = top["last_updated"]
    n_ctx = _context_chunks(config)
    # Cap question text so adversarial long inputs cannot burn the TPM budget.
    q = (question or "").strip()
    max_q = int((config.get("generation") or {}).get("max_question_chars", 240))
    if len(q) > max_q:
        q = q[:max_q].rstrip() + "…"

    system = _SYSTEM_BRIEF.format(url=citation, footer_line=footer(last_updated))
    user = f"Q: {q}\nCTX:\n{_context_block(rows, n_ctx)}"
    if repair_error:
        # Keep repair short — one extra call only when validation fails.
        user += f"\nFix: {repair_error[:160]}"

    text = complete(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        config,
    )
    return {
        "answer": text,
        "citation": citation,
        "last_updated": last_updated,
        "refused": False,
        "refusal_reason": None,
    }


def _answer_from_rows(
    question: str,
    rows: List[Dict[str, Any]],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    texts = [row["document"] for row in rows]
    # Local template: 0 LLM tokens (best fit for 30 RPM / 8K TPM / 200K TPD).
    if _should_skip_llm(rows, config) or not resolve_llm(config):
        return validate_answer(compose_factual_answer(rows[0]), texts)

    try:
        draft = _llm_factual_answer(question, rows, config)
        return validate_answer(draft, texts)
    except ValueError as exc:
        repaired = _llm_factual_answer(question, rows, config, repair_error=str(exc))
        try:
            return validate_answer(repaired, texts)
        except ValueError:
            return validate_answer(compose_factual_answer(rows[0]), texts)


def ask(question: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = config or load_config()
    links = cfg.get("education_links", {})
    analysis = analyze_question(question, cfg)
    intent = analysis["intent"]

    if intent == "pii":
        return pii_refusal()
    if intent == "advisory":
        return advisory_refusal(links["amfi"])
    if intent == "oos":
        return oos_refusal(links["sebi"])

    fact_type = analysis.get("fact_type")
    if intent == "performance":
        fact_type = "factsheet_link"

    rows = retrieve_chunks(
        question=question,
        scheme_key=analysis.get("scheme_key"),
        fact_type=fact_type,
        config=cfg,
    )
    if not rows:
        return insufficient_evidence_refusal()

    if intent == "performance":
        factsheet = next((row for row in rows if row["metadata"].get("official_url")), rows[0])
        return performance_redirect(factsheet)

    return _answer_from_rows(question, rows, cfg)
