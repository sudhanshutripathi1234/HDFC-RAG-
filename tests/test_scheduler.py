"""Scheduler validation helpers used by local refresh and GitHub Actions."""

from __future__ import annotations

from pathlib import Path

from src.config import load_config, resolve_path
from src.scheduler.refresh import chunks_fingerprint, corpus_freshness, validate_corpus


def test_validate_corpus_passes_on_current_processed():
    result = validate_corpus()
    assert result["ok"] is True, result.get("errors")
    assert result["chunk_count"] == 55
    assert len(result["schemes"]) == 5


def test_corpus_freshness_reports_schemes():
    summary = corpus_freshness()
    assert summary["schemes_in_chunks"] == 5
    assert summary["fact_last_updated_dates"]
    assert summary["chunks_mtime_utc"]


def test_chunks_fingerprint_is_stable():
    chunks_path = resolve_path(load_config()["paths"]["chunks_path"])
    assert chunks_path.exists()
    first = chunks_fingerprint(chunks_path)
    second = chunks_fingerprint(Path(chunks_path))
    assert first == second
    assert len(first) == 64
