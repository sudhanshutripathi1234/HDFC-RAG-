"""CLI: fetch → parse → chunk → index."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from src.config import get_schemes, load_config
from src.ingest.chunk import chunk_all
from src.ingest.fetch import fetch_all
from src.ingest.index import index_chunks, smoke_query
from src.ingest.parse import parse_all


def _select_schemes(scheme_key: Optional[str]):
    schemes = get_schemes()
    if not scheme_key:
        return schemes
    selected = [s for s in schemes if s["key"] == scheme_key]
    if not selected:
        raise SystemExit(f"Unknown scheme key: {scheme_key}. Valid: {[s['key'] for s in schemes]}")
    return selected


def run_pipeline(
    skip_fetch: bool = False,
    skip_index: bool = False,
    scheme_key: Optional[str] = None,
    smoke: bool = True,
) -> None:
    config = load_config()
    schemes = _select_schemes(scheme_key)

    print(f"=== Phase 1 ingest ({len(schemes)} scheme(s)) ===")

    if not skip_fetch:
        fetch_all(schemes, config)
    else:
        print("[fetch] skipped (--skip-fetch)")

    parse_all(schemes, config)
    chunks = chunk_all(schemes, config)

    if not skip_index:
        index_chunks(chunks, config)
        if smoke:
            print("[smoke] expense ratio mid-cap query:")
            for row in smoke_query(
                "What is the expense ratio of HDFC Mid Cap Fund Direct Growth?",
                n_results=3,
                config=config,
            ):
                print(f"  - {row['id']}: {row['document'][:120]}...")
    else:
        print("[index] skipped (--skip-index)")

    print("=== Done ===")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build the mutual-fund facts corpus (fetch → parse → chunk → index)."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Reuse HTML already saved under data/raw/",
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
        help="Process a single scheme key (e.g. hdfc-mid-cap)",
    )
    parser.add_argument(
        "--no-smoke",
        action="store_true",
        help="Skip post-index smoke query",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    args = build_parser().parse_args(argv)
    # Ensure project root is importable when run as module
    run_pipeline(
        skip_fetch=args.skip_fetch,
        skip_index=args.skip_index,
        scheme_key=args.scheme_key,
        smoke=not args.no_smoke,
    )


if __name__ == "__main__":
    main(sys.argv[1:])
