"""Embed atomic fact chunks and upsert into a local Chroma collection."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from src.config import load_config, resolve_path


def _load_chunks(config: Dict[str, Any], chunks: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    if chunks is not None:
        return chunks
    path = resolve_path(config["paths"]["chunks_path"])
    if not path.exists():
        raise FileNotFoundError(f"Missing chunks file: {path}. Run chunking first.")
    return json.loads(path.read_text(encoding="utf-8"))


def build_embed_text(chunk: Dict[str, Any]) -> str:
    """
    Text actually vectorized.

    Corpus is ~55 short, often near-duplicate atomic facts (same SIP / lock-in /
    riskometer / process_docs across schemes). Prefixing fact_type + scheme_name
    makes neighbors separable without changing the display `text` returned to RAG.
    """
    fact_type = chunk.get("fact_type") or "unknown"
    scheme_name = chunk.get("scheme_name") or chunk.get("scheme_key") or ""
    body = (chunk.get("text") or "").strip()
    return f"fact_type: {fact_type} | scheme: {scheme_name} | {body}"


def _embedding_function(config: Dict[str, Any]):
    from chromadb.utils import embedding_functions

    # Force CPU — avoids torch meta-tensor / CUDA probe issues on Railway & Windows.
    return embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=config["embeddings"]["model_name"],
        device="cpu",
    )


def get_collection(config: Optional[Dict[str, Any]] = None):
    import chromadb

    cfg = config or load_config()
    persist_dir = str(resolve_path(cfg["paths"]["chroma_dir"]))
    collection_name = cfg["embeddings"]["collection_name"]
    embed_fn = _embedding_function(cfg)

    client = chromadb.PersistentClient(path=persist_dir)
    collection = client.get_or_create_collection(
        name=collection_name,
        embedding_function=embed_fn,
        metadata={"hnsw:space": "cosine"},
    )
    return client, collection


def _prepare_upsert_rows(
    docs: List[Dict[str, Any]],
) -> Tuple[List[str], List[str], List[str], List[Dict[str, Any]]]:
    ids: List[str] = []
    documents: List[str] = []
    embed_texts: List[str] = []
    metadatas: List[Dict[str, Any]] = []

    for d in docs:
        ids.append(d["id"])
        documents.append(d["text"])  # display / generation context
        embed_texts.append(build_embed_text(d))
        meta = {
            "scheme_key": d["scheme_key"],
            "scheme_name": d["scheme_name"],
            "amc": d.get("amc") or "HDFC",
            "fact_type": d["fact_type"],
            "source_url": d["source_url"],
            "last_updated": d["last_updated"],
            "confidence": d.get("confidence") or "low",
        }
        if d.get("official_url"):
            meta["official_url"] = d["official_url"]
        if d.get("raw_value") is not None:
            meta["raw_value"] = str(d["raw_value"])[:500]
        metadatas.append(meta)

    return ids, documents, embed_texts, metadatas


def index_chunks(
    chunks: Optional[List[Dict[str, Any]]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> int:
    cfg = config or load_config()
    docs = _load_chunks(cfg, chunks)
    if not docs:
        print("[index] no chunks to index")
        return 0

    _, collection = get_collection(cfg)
    embed_fn = _embedding_function(cfg)

    ids, documents, embed_texts, metadatas = _prepare_upsert_rows(docs)

    # Embed prefixed strings; store original chunk text as the Chroma document
    batch_size = 32
    for i in range(0, len(ids), batch_size):
        sl = slice(i, i + batch_size)
        vectors = embed_fn(embed_texts[sl])
        collection.upsert(
            ids=ids[sl],
            documents=documents[sl],
            embeddings=vectors,
            metadatas=metadatas[sl],
        )

    print(f"[index] upserted {len(ids)} chunks into '{cfg['embeddings']['collection_name']}'")
    print(f"[index] embed model: {cfg['embeddings']['model_name']} (cosine)")
    print("[index] embed text = fact_type + scheme prefix + chunk text")
    print(f"[index] chroma path: {resolve_path(cfg['paths']['chroma_dir'])}")
    return len(ids)


def smoke_query(query: str, n_results: int = 3, config: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Simple retrieval smoke test used after indexing."""
    cfg = config or load_config()
    _, collection = get_collection(cfg)
    result = collection.query(query_texts=[query], n_results=n_results)
    rows: List[Dict[str, Any]] = []
    for i, doc_id in enumerate(result["ids"][0]):
        rows.append(
            {
                "id": doc_id,
                "document": result["documents"][0][i],
                "metadata": result["metadatas"][0][i],
                "distance": result["distances"][0][i] if result.get("distances") else None,
            }
        )
    return rows
