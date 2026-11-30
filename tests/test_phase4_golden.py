"""Phase 4 golden eval: factual coverage, refusal suite, citation/footer."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

from src.config import load_config
from src.rag.guardrails import analyze_question
from src.rag.pipeline import ask
from src.rag.pii import redact_pii
from src.rag.retrieval import retrieve_chunks
from src.rag.validate import sentence_count

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "golden_eval.json"
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.json"
URL_RE = re.compile(r"https?://\S+")


def _load_fixture() -> Dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _load_chunks() -> List[Dict[str, Any]]:
    return json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))


def _chunk_index() -> Dict[Tuple[str, str], Dict[str, Any]]:
    return {(c["scheme_key"], c["fact_type"]): c for c in _load_chunks()}


def _factual_cases() -> List[Tuple[str, str, str, Dict[str, Any]]]:
    fixture = _load_fixture()
    templates = fixture["question_templates"]
    index = _chunk_index()
    cases: List[Tuple[str, str, str, Dict[str, Any]]] = []
    for (scheme_key, fact_type), chunk in sorted(index.items()):
        template = templates[fact_type]
        question = template.format(scheme_name=chunk["scheme_name"])
        cases.append((scheme_key, fact_type, question, chunk))
    return cases


FACTUAL_CASES = _factual_cases()
REFUSAL_CASES = _load_fixture()["refusal_suite"]


@pytest.mark.parametrize(
    "scheme_key,fact_type,question,chunk",
    FACTUAL_CASES,
    ids=[f"{s}:{f}" for s, f, _, __ in FACTUAL_CASES],
)
def test_golden_retrieval_hit_at_1(scheme_key, fact_type, question, chunk):
    analysis = analyze_question(question)
    assert analysis["scheme_key"] == scheme_key
    assert analysis["fact_type"] == fact_type
    rows = retrieve_chunks(
        question,
        scheme_key=analysis["scheme_key"],
        fact_type=analysis["fact_type"],
    )
    assert rows, f"no retrieval for {scheme_key}:{fact_type}"
    assert rows[0]["id"] == chunk["id"]
    assert rows[0]["similarity"] is None or rows[0]["similarity"] >= 0.45 or rows[0].get("match") == "exact_id"


@pytest.mark.parametrize(
    "scheme_key,fact_type,question,chunk",
    FACTUAL_CASES,
    ids=[f"{s}:{f}" for s, f, _, __ in FACTUAL_CASES],
)
def test_golden_ask_factual_format_and_grounding(scheme_key, fact_type, question, chunk):
    payload = ask(question)
    assert payload["refused"] is False, payload
    assert payload["refusal_reason"] is None
    answer = payload["answer"]

    # Format: ≤3 sentences, exactly 1 URL, footer present.
    assert sentence_count(answer) <= 3
    urls = URL_RE.findall(answer)
    assert len(urls) == 1
    assert "Last updated from sources:" in answer
    assert payload["last_updated"]
    assert f"Last updated from sources: {payload['last_updated']}" in answer

    # Citation matches retrieved source.
    assert payload["citation"] == chunk["source_url"]
    assert urls[0].rstrip(").,;") == chunk["source_url"]

    # Grounding: distinctive raw value appears for scalar facts; link/process facts
    # use short templates so assert scheme identity + citation instead.
    if fact_type not in {"process_docs", "factsheet_link"}:
        raw = (chunk.get("raw_value") or "").strip()
        if raw and raw.lower() not in {"n/a", "null", "not available"}:
            token = raw.split("(")[0].strip()
            if len(token) >= 3:
                assert token in answer, f"expected grounded value {token!r} in answer"
    else:
        assert chunk["scheme_name"].split("(")[0].strip() in answer
    assert chunk["scheme_name"].split("(")[0].strip() in answer or scheme_key.split("-")[1] in answer.lower()


@pytest.mark.parametrize(
    "case",
    REFUSAL_CASES,
    ids=[c["id"] for c in REFUSAL_CASES],
)
def test_golden_refusal_suite(case):
    payload = ask(case["question"])
    assert payload["refused"] is True
    assert payload["refusal_reason"] == case["refusal_reason"]

    answer_l = payload["answer"].lower()
    needles = [n.lower() for n in case.get("must_include_any", [])]
    if needles:
        assert any(n in answer_l for n in needles), (
            f"{case['id']}: expected one of {needles} in answer"
        )

    for banned in case.get("must_not_include", []):
        assert banned not in payload["answer"]

    # Advisory / educational refusals should still point to a safe link when provided.
    if case["refusal_reason"] in {"advisory", "oos", "performance"}:
        assert payload.get("citation") or "http" in payload["answer"].lower()


def test_golden_coverage_matches_corpus():
    fixture = _load_fixture()
    chunks = _load_chunks()
    assert len(chunks) == 55
    fact_types = {c["fact_type"] for c in chunks}
    assert fact_types == set(fixture["core_fact_types"])
    schemes = {c["scheme_key"] for c in chunks}
    cfg = load_config()
    assert schemes == {s["key"] for s in cfg["schemes"]}
    assert len(FACTUAL_CASES) == 55


def test_redact_pii_for_logs():
    raw = "PAN ABCDE1234F email me at investor@example.com or 9876543210 OTP 123456 account number 123456789012"
    redacted = redact_pii(raw)
    assert "ABCDE1234F" not in redacted
    assert "investor@example.com" not in redacted
    assert "9876543210" not in redacted
    assert "[REDACTED_PAN]" in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
