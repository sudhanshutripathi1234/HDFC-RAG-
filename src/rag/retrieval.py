"""Vector retrieval aligned to the prefixed MiniLM embedding space.

Index contract (see ``src.ingest.index.build_embed_text``):
  embedded: ``fact_type: {fact_type} | scheme: {scheme_name} | {display_text}``
  stored document: original display ``text``
  metadata: scheme_key, fact_type, confidence, source_url, ...

Because many atomic facts collide across schemes (same SIP / lock-in /
riskometer), vectors alone are ambiguous. Retrieval therefore:

1. Exact ID lookup when both scheme_key + fact_type are known
2. Prefixed query text matching the embed convention
3. Tight → loose metadata filters (never dump unfiltered first)
4. Metadata/confidence rerank before min_score + top_k cut
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.config import load_config
from src.ingest.index import get_collection


def _scheme_name(scheme_key: Optional[str], config: Dict[str, Any]) -> Optional[str]:
    if not scheme_key:
        return None
    for scheme in config.get("schemes", []):
        if scheme["key"] == scheme_key:
            return scheme["name"]
    return scheme_key


def build_query_text(
    question: str,
    scheme_key: Optional[str] = None,
    fact_type: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
) -> str:
    """Mirror document prefixes so query vectors sit in the same space."""
    cfg = config or load_config()
    body = (question or "").strip()
    parts: List[str] = []
    if fact_type:
        parts.append(f"fact_type: {fact_type}")
    scheme_name = _scheme_name(scheme_key, cfg)
    if scheme_name:
        parts.append(f"scheme: {scheme_name}")
    if not parts:
        return body
    return " | ".join(parts + [body])


def _chunk_id(scheme_key: str, fact_type: str) -> str:
    return f"{scheme_key}:{fact_type}:v1"


def _similarity(distance: Optional[float]) -> Optional[float]:
    if distance is None:
        return None
    return max(0.0, 1.0 - float(distance))


def _query_collection(
    query_text: str,
    n_results: int,
    where: Optional[Dict[str, Any]],
    config: Dict[str, Any],
) -> List[Dict[str, Any]]:
    _, collection = get_collection(config)
    kwargs: Dict[str, Any] = {
        "query_texts": [query_text],
        "n_results": max(1, n_results),
    }
    if where:
        kwargs["where"] = where
    result = collection.query(**kwargs)
    rows: List[Dict[str, Any]] = []
    if not result.get("ids") or not result["ids"][0]:
        return rows
    for i, doc_id in enumerate(result["ids"][0]):
        distance = result["distances"][0][i] if result.get("distances") else None
        rows.append(
            {
                "id": doc_id,
                "document": result["documents"][0][i],
                "metadata": result["metadatas"][0][i],
                "distance": distance,
                "similarity": _similarity(distance),
            }
        )
    return rows


def _exact_lookup(
    scheme_key: str,
    fact_type: str,
    config: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Deterministic hit for the 55-chunk atomic corpus."""
    _, collection = get_collection(config)
    doc_id = _chunk_id(scheme_key, fact_type)
    try:
        got = collection.get(ids=[doc_id], include=["documents", "metadatas"])
    except Exception:
        return None
    if not got.get("ids"):
        return None
    return {
        "id": got["ids"][0],
        "document": got["documents"][0],
        "metadata": got["metadatas"][0],
        "distance": 0.0,
        "similarity": 1.0,
        "match": "exact_id",
    }


def _filter_attempts(
    scheme_key: Optional[str],
    fact_type: Optional[str],
) -> List[Optional[Dict[str, Any]]]:
    """Tightest metadata first; unfiltered last as a last resort."""
    attempts: List[Optional[Dict[str, Any]]] = []
    if scheme_key and fact_type:
        attempts.append({"$and": [{"scheme_key": scheme_key}, {"fact_type": fact_type}]})
        attempts.append({"scheme_key": scheme_key})
        attempts.append({"fact_type": fact_type})
    elif scheme_key:
        attempts.append({"scheme_key": scheme_key})
    elif fact_type:
        attempts.append({"fact_type": fact_type})
    attempts.append(None)
    # Deduplicate while preserving order
    seen = set()
    ordered: List[Optional[Dict[str, Any]]] = []
    for where in attempts:
        key = repr(where)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(where)
    return ordered


def _rerank_score(
    row: Dict[str, Any],
    scheme_key: Optional[str],
    fact_type: Optional[str],
) -> float:
    """Combine vector similarity with metadata agreement for near-duplicates."""
    base = float(row.get("similarity") or 0.0)
    meta = row.get("metadata") or {}
    boost = 0.0
    if scheme_key and meta.get("scheme_key") == scheme_key:
        boost += 0.12
    if fact_type and meta.get("fact_type") == fact_type:
        boost += 0.12
    if meta.get("confidence") == "high":
        boost += 0.03
    if row.get("match") == "exact_id":
        boost += 0.25
    return base + boost


def retrieve_chunks(
    question: str,
    scheme_key: Optional[str] = None,
    fact_type: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    cfg = config or load_config()
    retrieval_cfg = cfg.get("retrieval", {})
    top_k = int(retrieval_cfg.get("top_k", 4))
    min_score = float(retrieval_cfg.get("min_score", 0.45))
    candidate_k = int(retrieval_cfg.get("candidate_k", max(top_k * 3, 8)))

    rows: List[Dict[str, Any]] = []
    seen_ids = set()

    # 1) Exact atomic fact when both filters are known
    if scheme_key and fact_type:
        exact = _exact_lookup(scheme_key, fact_type, cfg)
        if exact:
            rows.append(exact)
            seen_ids.add(exact["id"])

    # 2) Prefixed semantic search with cascading filters
    query_text = build_query_text(question, scheme_key=scheme_key, fact_type=fact_type, config=cfg)
    for where in _filter_attempts(scheme_key, fact_type):
        for row in _query_collection(query_text, candidate_k, where, cfg):
            if row["id"] in seen_ids:
                continue
            seen_ids.add(row["id"])
            row["match"] = "vector"
            rows.append(row)
        # Stop early once we have enough in-scheme / in-fact hits
        if scheme_key or fact_type:
            aligned = [
                r
                for r in rows
                if (not scheme_key or r["metadata"].get("scheme_key") == scheme_key)
                and (not fact_type or r["metadata"].get("fact_type") == fact_type)
            ]
            if len(aligned) >= top_k:
                break

    ranked = sorted(
        rows,
        key=lambda row: _rerank_score(row, scheme_key, fact_type),
        reverse=True,
    )
    filtered = [
        row
        for row in ranked
        if (row.get("similarity") or 0.0) >= min_score or row.get("match") == "exact_id"
    ]
    return filtered[:top_k]
