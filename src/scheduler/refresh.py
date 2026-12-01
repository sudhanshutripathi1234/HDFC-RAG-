"""Re-ingest the allowlisted scheme corpus and report freshness.

Usage:
  python -m src.scheduler.refresh
  python -m src.scheduler.refresh --skip-fetch
  python -m src.scheduler.refresh --scheme hdfc-mid-cap
  python -m src.scheduler.refresh --ci          # GHA: fetch→parse→chunk, no Chroma
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import load_config, resolve_path
from src.ingest.cli import run_pipeline
from src.ingest.parse import FACT_FIELDS

CORE_FACT_TYPES = ("expense_ratio", "exit_load", "min_sip", "riskometer", "benchmark", "nav")


def chunks_fingerprint(chunks_path: Path) -> str:
    """Stable content hash so Railway reindexes after scheduled corpus refreshes."""
    return hashlib.sha256(chunks_path.read_bytes()).hexdigest()


def corpus_freshness(config: Optional[Dict[str, Any]] = None) -> dict:
    """Return last_updated dates from processed chunks + file mtimes."""
    cfg = config or load_config()
    chunks_path = resolve_path(cfg["paths"]["chunks_path"])
    chroma_dir = resolve_path(cfg["paths"]["chroma_dir"])

    dates: List[str] = []
    scheme_count = 0
    if chunks_path.exists():
        chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
        scheme_count = len({c.get("scheme_key") for c in chunks})
        dates = sorted({c.get("last_updated") for c in chunks if c.get("last_updated")})

    return {
        "schemes_in_chunks": scheme_count,
        "fact_last_updated_dates": dates,
        "chunks_mtime_utc": _mtime_iso(chunks_path),
        "chroma_mtime_utc": _mtime_iso(chroma_dir),
        "note": (
            "NAV and expense ratios are time-sensitive. Scheduled refresh runs "
            "daily at 10:30 IST via GitHub Actions; re-index locally after pull."
        ),
    }


def validate_corpus(config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Assert MVP corpus shape after refresh (5 schemes × 11 fact types)."""
    cfg = config or load_config()
    schemes = cfg["schemes"]
    processed_dir = resolve_path(cfg["paths"]["processed_dir"])
    chunks_path = resolve_path(cfg["paths"]["chunks_path"])
    errors: List[str] = []

    if not chunks_path.exists():
        errors.append(f"missing chunks file: {chunks_path}")
        return {"ok": False, "errors": errors, "chunk_count": 0}

    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    expected = len(schemes) * len(FACT_FIELDS)
    if len(chunks) != expected:
        errors.append(f"expected {expected} chunks, got {len(chunks)}")

    by_scheme = {s["key"]: 0 for s in schemes}
    for chunk in chunks:
        key = chunk.get("scheme_key")
        if key in by_scheme:
            by_scheme[key] += 1
        if not chunk.get("source_url"):
            errors.append(f"chunk {chunk.get('id')} missing source_url")
        if not chunk.get("last_updated"):
            errors.append(f"chunk {chunk.get('id')} missing last_updated")

    for key, count in by_scheme.items():
        if count != len(FACT_FIELDS):
            errors.append(f"{key}: expected {len(FACT_FIELDS)} chunks, got {count}")

        record_path = processed_dir / f"{key}.json"
        if not record_path.exists():
            errors.append(f"missing processed JSON: {record_path.name}")
            continue
        record = json.loads(record_path.read_text(encoding="utf-8"))
        fields = record.get("fields") or {}
        for fact_type in CORE_FACT_TYPES:
            if fact_type not in fields:
                errors.append(f"{key}: missing field {fact_type}")

    return {
        "ok": not errors,
        "errors": errors,
        "chunk_count": len(chunks),
        "schemes": sorted(by_scheme.keys()),
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def write_refresh_report(
    summary: Dict[str, Any],
    validation: Dict[str, Any],
    config: Optional[Dict[str, Any]] = None,
) -> Path:
    cfg = config or load_config()
    out = resolve_path(cfg["paths"]["processed_dir"]) / "refresh_report.json"
    payload = {
        "ran_at_utc": datetime.now(timezone.utc).isoformat(),
        "freshness": summary,
        "validation": validation,
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[scheduler] wrote {out}")
    return out


def _mtime_iso(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    stamp = path.stat().st_mtime
    return datetime.fromtimestamp(stamp, tz=timezone.utc).isoformat()


def refresh(
    skip_fetch: bool = False,
    skip_index: bool = False,
    scheme_key: Optional[str] = None,
    smoke: bool = True,
    ci: bool = False,
) -> dict:
    """Run the Phase 1 ingest pipeline, then print freshness summary."""
    if ci:
        # CI keeps the tracked processed corpus fresh; Chroma stays local/gitignored.
        skip_index = True
        smoke = False

    run_pipeline(
        skip_fetch=skip_fetch,
        skip_index=skip_index,
        scheme_key=scheme_key,
        smoke=smoke,
    )
    summary = corpus_freshness()
    validation = validate_corpus()
    print("=== Corpus freshness ===")
    print(json.dumps(summary, indent=2))
    print("=== Corpus validation ===")
    print(json.dumps(validation, indent=2))

    if ci or skip_index:
        write_refresh_report(summary, validation)

    if not validation["ok"]:
        raise SystemExit(
            "Corpus validation failed:\n- " + "\n- ".join(validation["errors"])
        )
    return {"freshness": summary, "validation": validation}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Refresh the mutual-fund facts corpus (re-ingest + freshness report)."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Reuse HTML under data/raw/ (parse → chunk → index only)",
    )
    parser.add_argument(
        "--skip-index",
        action="store_true",
        help="Stop after writing chunks.json (no embeddings / Chroma)",
    )
    parser.add_argument(
        "--scheme",
        dest="scheme_key",
        default=None,
        help="Refresh a single scheme key (e.g. hdfc-mid-cap)",
    )
    parser.add_argument(
        "--no-smoke",
        action="store_true",
        help="Skip post-index smoke query",
    )
    parser.add_argument(
        "--status-only",
        action="store_true",
        help="Print freshness summary without re-ingesting",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate existing processed corpus and exit",
    )
    parser.add_argument(
        "--ci",
        action="store_true",
        help="CI mode: fetch→parse→chunk, skip Chroma, write refresh_report.json",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    args = build_parser().parse_args(argv)
    if args.status_only:
        print(json.dumps(corpus_freshness(), indent=2))
        return
    if args.validate_only:
        validation = validate_corpus()
        print(json.dumps(validation, indent=2))
        if not validation["ok"]:
            raise SystemExit(1)
        return
    refresh(
        skip_fetch=args.skip_fetch,
        skip_index=args.skip_index,
        scheme_key=args.scheme_key,
        smoke=not args.no_smoke,
        ci=args.ci,
    )


if __name__ == "__main__":
    main(sys.argv[1:])
