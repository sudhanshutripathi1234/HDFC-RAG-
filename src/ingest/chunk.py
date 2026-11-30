"""Turn parsed scheme JSON into atomic fact chunks."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.config import load_config, resolve_path
from src.ingest.parse import FACT_FIELDS

SENTENCE_TEMPLATES = {
    "expense_ratio": (
        "The expense ratio for {scheme_name} is {value}."
    ),
    "exit_load": (
        "Exit load for {scheme_name}: {value}."
    ),
    "min_sip": (
        "The minimum SIP amount for {scheme_name} is {value}."
    ),
    "lock_in": (
        "Lock-in for {scheme_name}: {value}."
    ),
    "riskometer": (
        "The riskometer / risk classification for {scheme_name} is {value}."
    ),
    "benchmark": (
        "The benchmark index for {scheme_name} is {value}."
    ),
    "category": (
        "The category for {scheme_name} is {value}."
    ),
    "sub_category": (
        "The sub-category for {scheme_name} is {value}."
    ),
    "nav": (
        "The latest NAV for {scheme_name} is {value}."
    ),
    "process_docs": (
        "For {scheme_name}, statements and capital gains reports can be downloaded "
        "from your distributor or AMC investor portal (Groww users: Profile → Reports)."
    ),
    "factsheet_link": (
        "Official scheme documents and performance factsheets for {scheme_name} "
        "are published on the AMC website."
    ),
}

MISSING_TEMPLATE = (
    "The {fact_label} for {scheme_name} is not available in the curated corpus. "
    "Check the scheme page for the latest figure: {source_url}."
)

FACT_LABELS = {
    "expense_ratio": "expense ratio",
    "exit_load": "exit load",
    "min_sip": "minimum SIP amount",
    "lock_in": "lock-in period",
    "riskometer": "riskometer classification",
    "benchmark": "benchmark index",
    "category": "category",
    "sub_category": "sub-category",
    "nav": "latest NAV",
    "process_docs": "statement / capital gains download process",
    "factsheet_link": "official factsheet link",
}


def _chunk_text(fact_type: str, scheme_name: str, value: Optional[str], source_url: str) -> str:
    if value:
        template = SENTENCE_TEMPLATES[fact_type]
        # process_docs / factsheet_link use fixed short templates (no embedded URLs)
        # so composed answers can keep exactly 1 citation and ≤3 sentences.
        if fact_type in {"process_docs", "factsheet_link"}:
            text = template.format(scheme_name=scheme_name)
        else:
            cleaned = value.rstrip().rstrip(".")
            text = template.format(scheme_name=scheme_name, value=cleaned)
        return text if text.endswith(".") else text + "."
    return MISSING_TEMPLATE.format(
        fact_label=FACT_LABELS[fact_type],
        scheme_name=scheme_name,
        source_url=source_url,
    )


def record_to_chunks(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    scheme_key = record["scheme_key"]
    scheme_name = record["scheme_name"]
    source_url = record["source_url"]
    last_updated = record["last_updated"]
    retrieved_at = record.get("retrieved_at") or datetime.now(timezone.utc).isoformat()
    amc = record.get("amc", "HDFC")
    fields = record.get("fields") or {}
    official_url = fields.get("factsheet_link")
    process_url = record.get("process_docs_url")

    chunks: List[Dict[str, Any]] = []
    for fact_type in FACT_FIELDS:
        value = fields.get(fact_type)
        confidence = "high" if value else "low"
        text = _chunk_text(fact_type, scheme_name, value, source_url)
        # Prefer process help URL / AMC factsheet as the citable link for those facts.
        cite_url = source_url
        if fact_type == "process_docs" and process_url:
            cite_url = process_url
        elif fact_type == "factsheet_link" and (official_url or value):
            cite_url = official_url or value

        chunk = {
            "id": f"{scheme_key}:{fact_type}:v1",
            "scheme_key": scheme_key,
            "scheme_name": scheme_name,
            "amc": amc,
            "fact_type": fact_type,
            "text": text,
            "source_url": cite_url,
            "official_url": official_url,
            "last_updated": last_updated,
            "retrieved_at": retrieved_at,
            "confidence": confidence,
            "raw_value": value,
        }
        chunks.append(chunk)
    return chunks


def load_processed_record(scheme_key: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = config or load_config()
    path = resolve_path(cfg["paths"]["processed_dir"]) / f"{scheme_key}.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing processed JSON for {scheme_key}: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def chunk_scheme(scheme_key: str, config: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    cfg = config or load_config()
    record = load_processed_record(scheme_key, cfg)
    return record_to_chunks(record)


def chunk_all(
    schemes: Optional[List[Dict[str, str]]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    cfg = config or load_config()
    selected = schemes if schemes is not None else cfg["schemes"]
    all_chunks: List[Dict[str, Any]] = []
    for scheme in selected:
        print(f"[chunk] {scheme['key']}")
        all_chunks.extend(chunk_scheme(scheme["key"], cfg))

    out_path = resolve_path(cfg["paths"]["chunks_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(all_chunks, indent=2, ensure_ascii=True), encoding="utf-8")
    print(f"[chunk] wrote {len(all_chunks)} chunks -> {out_path}")
    return all_chunks
