"""Phase 1 golden coverage: parse → chunk → index across all schemes."""

from __future__ import annotations

import json
from pathlib import Path

from src.config import load_config
from src.ingest.chunk import record_to_chunks
from src.ingest.parse import FACT_FIELDS, parse_html_to_fields

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"


def _schemes():
    return load_config()["schemes"]


def test_config_loads_five_schemes():
    cfg = load_config()
    assert len(cfg["schemes"]) == 5
    keys = {s["key"] for s in cfg["schemes"]}
    assert keys == {
        "hdfc-mid-cap",
        "hdfc-small-cap",
        "hdfc-large-cap",
        "hdfc-silver-fof",
        "hdfc-multi-cap",
    }
    assert cfg["education_links"]["amfi"]
    assert cfg["education_links"]["sebi"]


def test_raw_html_exists_for_all_schemes():
    for scheme in _schemes():
        path = RAW / scheme["key"] / "latest.html"
        assert path.exists(), f"missing raw HTML for {scheme['key']}"
        assert path.stat().st_size > 1000


def test_parse_all_schemes_core_fields():
    cfg = load_config()
    for scheme in cfg["schemes"]:
        html = (RAW / scheme["key"] / "latest.html").read_text(encoding="utf-8")
        record = parse_html_to_fields(html, scheme, cfg)

        assert record["scheme_key"] == scheme["key"]
        assert record["source_url"].startswith("https://")
        assert record["last_updated"]

        fields = record["fields"]
        for fact_type in FACT_FIELDS:
            assert fact_type in fields, f"{scheme['key']} missing {fact_type}"

        # Core FAQ facts must be present (not null) for current Groww pages
        for required in (
            "expense_ratio",
            "exit_load",
            "min_sip",
            "benchmark",
            "category",
            "sub_category",
            "nav",
            "riskometer",
        ):
            assert fields[required], f"{scheme['key']}.{required} empty"

        assert "as of" in fields["expense_ratio"].lower()
        assert "as of" in fields["nav"].lower()
        assert fields["expense_ratio"].startswith(tuple("0123456789")) or "%" in fields["expense_ratio"]


def test_chunk_all_schemes_stable_ids_and_metadata():
    cfg = load_config()
    expected_ids = set()
    all_chunks = []

    for scheme in cfg["schemes"]:
        html = (RAW / scheme["key"] / "latest.html").read_text(encoding="utf-8")
        record = parse_html_to_fields(html, scheme, cfg)
        chunks = record_to_chunks(record)
        assert len(chunks) == len(FACT_FIELDS)

        for chunk in chunks:
            expected_ids.add(f"{scheme['key']}:{chunk['fact_type']}:v1")
            assert chunk["id"] == f"{scheme['key']}:{chunk['fact_type']}:v1"
            assert chunk["scheme_key"] == scheme["key"]
            assert chunk["scheme_name"]
            assert chunk["source_url"]
            assert chunk["last_updated"]
            assert chunk["text"]
            assert not chunk["text"].endswith("..")
            assert chunk["confidence"] in {"high", "low"}
            assert len(chunk["text"].split()) <= 60
            all_chunks.append(chunk)

    assert len(all_chunks) == 5 * len(FACT_FIELDS)
    assert {c["id"] for c in all_chunks} == expected_ids

    # New FAQ types must be chunked
    fact_types = {c["fact_type"] for c in all_chunks}
    assert {"category", "sub_category", "nav"}.issubset(fact_types)


def test_missing_field_emits_low_confidence_chunk():
    record = {
        "scheme_key": "hdfc-mid-cap",
        "scheme_name": "HDFC Mid Cap Fund (Direct Growth)",
        "amc": "HDFC",
        "source_url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
        "last_updated": "2026-11-27",
        "retrieved_at": "2026-11-29T00:00:00+00:00",
        "fields": {ft: None for ft in FACT_FIELDS},
        "process_docs_url": None,
    }
    chunks = record_to_chunks(record)
    assert len(chunks) == len(FACT_FIELDS)
    for chunk in chunks:
        assert chunk["confidence"] == "low"
        assert "not available" in chunk["text"].lower()
        assert chunk["raw_value"] is None


def test_processed_artifacts_match_fact_fields_when_present():
    """If pipeline already wrote processed files, they must include new fields."""
    mid = PROCESSED / "hdfc-mid-cap.json"
    chunks_path = PROCESSED / "chunks.json"
    if not mid.exists() or not chunks_path.exists():
        return

    record = json.loads(mid.read_text(encoding="utf-8"))
    for fact_type in FACT_FIELDS:
        assert fact_type in record["fields"]

    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    assert len(chunks) == 5 * len(FACT_FIELDS)
    ids = {c["id"] for c in chunks}
    assert "hdfc-mid-cap:category:v1" in ids
    assert "hdfc-mid-cap:nav:v1" in ids
    expense = next(c for c in chunks if c["id"] == "hdfc-mid-cap:expense_ratio:v1")
    assert "as of" in expense["text"].lower()


def test_embed_text_prefixes_fact_type_and_scheme():
    from src.ingest.index import build_embed_text

    chunk = {
        "fact_type": "expense_ratio",
        "scheme_name": "HDFC Mid Cap Fund (Direct Growth)",
        "scheme_key": "hdfc-mid-cap",
        "text": "The expense ratio for HDFC Mid Cap Fund (Direct Growth) is 0.73% (as of 2026-11-27).",
    }
    embed_text = build_embed_text(chunk)
    assert embed_text.startswith("fact_type: expense_ratio | scheme: HDFC Mid Cap Fund (Direct Growth) |")
    assert "0.73%" in embed_text


def test_process_docs_chunk_includes_scheme_name():
    cfg = load_config()
    scheme = next(s for s in cfg["schemes"] if s["key"] == "hdfc-mid-cap")
    html = (RAW / scheme["key"] / "latest.html").read_text(encoding="utf-8")
    record = parse_html_to_fields(html, scheme, cfg)
    chunks = {c["fact_type"]: c for c in record_to_chunks(record)}
    assert scheme["name"] in chunks["process_docs"]["text"]


def test_chroma_index_count_when_available():
    """Index smoke: collection should hold one chunk per scheme × fact type."""
    chroma_dir = ROOT / "data" / "chroma"
    if not chroma_dir.exists():
        return
    try:
        from src.ingest.index import get_collection
    except Exception:
        return

    _, collection = get_collection()
    assert collection.count() == 5 * len(FACT_FIELDS)
