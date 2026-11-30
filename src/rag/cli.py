"""Simple CLI for the Phase 2 ask() pipeline."""

from __future__ import annotations

import argparse
import json
import sys

from src.rag.pipeline import ask


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask a facts-only mutual fund question.")
    parser.add_argument("question", help="User question")
    args = parser.parse_args(argv)
    print(json.dumps(ask(args.question), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main(sys.argv[1:])
