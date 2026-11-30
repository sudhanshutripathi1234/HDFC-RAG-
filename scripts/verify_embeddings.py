"""
Basic embedding sanity check.

Shows:
1) a few stored chunk embeddings (preview + shape)
2) sample questions → top retrieved chunks (pass/fail vs expected IDs)

Usage (from project root):
  .venv\\Scripts\\python.exe scripts\\verify_embeddings.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_config, resolve_path
from src.ingest.index import _embedding_function, build_embed_text, get_collection

# (question, expected top chunk id)
PROBE_QUESTIONS: List[Tuple[str, str]] = [
    (
        "What is the expense ratio of HDFC Mid Cap Fund Direct Growth?",
        "hdfc-mid-cap:expense_ratio:v1",
    ),
    (
        "What is the minimum SIP for HDFC Silver ETF FoF?",
        "hdfc-silver-fof:min_sip:v1",
    ),
    (
        "What is the benchmark of HDFC Small Cap Fund?",
        "hdfc-small-cap:benchmark:v1",
    ),
    (
        "What is the exit load of HDFC Multi Cap Fund?",
        "hdfc-multi-cap:exit_load:v1",
    ),
    (
        "What is the latest NAV of HDFC Large Cap Fund?",
        "hdfc-large-cap:nav:v1",
    ),
]


def _l2_norm(vec: List[float]) -> float:
    return math.sqrt(sum(x * x for x in vec))


def _preview(vec: List[float], n: int = 8) -> str:
    head = ", ".join(f"{x:.4f}" for x in vec[:n])
    return f"[{head}, ...]"


def show_sample_embeddings(limit: int = 3) -> None:
    cfg = load_config()
    chunks_path = resolve_path(cfg["paths"]["chunks_path"])
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    sample = chunks[:limit]

    embed_fn = _embedding_function(cfg)
    embed_texts = [build_embed_text(c) for c in sample]
    vectors = embed_fn(embed_texts)

    print("=" * 72)
    print("1) SAMPLE EMBEDDINGS")
    print("=" * 72)
    print(f"model: {cfg['embeddings']['model_name']}")
    print(f"chunks file: {chunks_path}")
    print(f"showing {len(sample)} of {len(chunks)} chunks\n")

    for chunk, text, vec in zip(sample, embed_texts, vectors):
        print(f"id:        {chunk['id']}")
        print(f"display:   {chunk['text'][:110]}{'...' if len(chunk['text']) > 110 else ''}")
        print(f"embedded:  {text[:140]}{'...' if len(text) > 140 else ''}")
        print(f"dims:      {len(vec)}")
        print(f"l2_norm:   {_l2_norm(vec):.4f}")
        print(f"preview:   {_preview(vec)}")
        print("-" * 72)


def run_match_checks(top_k: int = 3) -> int:
    from src.rag.guardrails import analyze_question
    from src.rag.retrieval import build_query_text, retrieve_chunks

    cfg = load_config()
    _, collection = get_collection(cfg)
    count = collection.count()

    print("=" * 72)
    print("2) QUESTION → RETRIEVAL MATCH CHECKS")
    print("=" * 72)
    print(f"collection: {cfg['embeddings']['collection_name']} ({count} vectors)")
    print(f"top_k: {top_k}\n")

    failures = 0
    for question, expected_id in PROBE_QUESTIONS:
        analysis = analyze_question(question, cfg)
        rows = retrieve_chunks(
            question,
            scheme_key=analysis.get("scheme_key"),
            fact_type=analysis.get("fact_type"),
            config=cfg,
        )
        top = rows[0] if rows else None
        top_id = top["id"] if top else None
        ok = top_id == expected_id
        if not ok:
            failures += 1

        status = "PASS" if ok else "FAIL"
        print(f"[{status}] Q: {question}")
        print(f"  expected: {expected_id}")
        print(
            f"  hints: scheme={analysis.get('scheme_key')} fact={analysis.get('fact_type')}"
        )
        print(
            "  query: "
            + build_query_text(
                question,
                scheme_key=analysis.get("scheme_key"),
                fact_type=analysis.get("fact_type"),
                config=cfg,
            )[:110]
        )
        for rank, row in enumerate(rows[:top_k], start=1):
            sim = row.get("similarity")
            dist = row.get("distance")
            mark = "<- top" if rank == 1 else ""
            sim_s = f"{sim:.4f}" if sim is not None else "n/a"
            dist_s = f"{dist:.4f}" if dist is not None else "n/a"
            print(
                f"  #{rank} {row['id']}  distance={dist_s}  similarity={sim_s}  "
                f"match={row.get('match')} {mark}"
            )
            doc = row.get("document") or ""
            print(f"      {doc[:100]}{'...' if len(doc) > 100 else ''}")
        print()

    print("=" * 72)
    passed = len(PROBE_QUESTIONS) - failures
    print(f"SUMMARY: {passed}/{len(PROBE_QUESTIONS)} top-1 matches correct")
    print("=" * 72)
    return failures


def main() -> int:
    show_sample_embeddings(limit=3)
    print()
    failures = run_match_checks(top_k=3)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
