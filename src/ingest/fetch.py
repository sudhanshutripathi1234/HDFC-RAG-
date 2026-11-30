"""Download allowlisted mutual-fund scheme pages."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from src.config import load_config, resolve_path

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}

DEFAULT_FETCH_RETRIES = 3
DEFAULT_FETCH_BACKOFF_SEC = 2.0


def _raw_dir(config: Dict[str, Any]) -> Path:
    return resolve_path(config["paths"]["raw_dir"])


def scheme_raw_dir(scheme_key: str, config: Optional[Dict[str, Any]] = None) -> Path:
    cfg = config or load_config()
    path = _raw_dir(cfg) / scheme_key
    path.mkdir(parents=True, exist_ok=True)
    return path


def fetch_scheme(scheme: Dict[str, str], config: Optional[Dict[str, Any]] = None) -> Path:
    """Fetch one scheme page and save HTML under data/raw/{scheme_key}/."""
    cfg = config or load_config()
    out_dir = scheme_raw_dir(scheme["key"], cfg)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"{stamp}.html"
    latest_path = out_dir / "latest.html"

    scheduler = cfg.get("scheduler") or {}
    retries = int(scheduler.get("fetch_retries", DEFAULT_FETCH_RETRIES))
    backoff = float(scheduler.get("fetch_backoff_sec", DEFAULT_FETCH_BACKOFF_SEC))

    last_error: Optional[Exception] = None
    html = ""
    with httpx.Client(headers=DEFAULT_HEADERS, follow_redirects=True, timeout=45.0) as client:
        for attempt in range(1, max(1, retries) + 1):
            try:
                response = client.get(scheme["url"])
                response.raise_for_status()
                html = response.text
                if len(html) < 1000:
                    raise ValueError(f"HTML too short ({len(html)} chars) for {scheme['key']}")
                last_error = None
                break
            except Exception as exc:  # network / HTTP / short body
                last_error = exc
                print(f"[fetch] retry {attempt}/{retries} {scheme['key']}: {exc}")
                if attempt < retries:
                    time.sleep(backoff * attempt)
    if last_error is not None:
        raise RuntimeError(f"Failed to fetch {scheme['key']}: {last_error}") from last_error

    out_path.write_text(html, encoding="utf-8")
    latest_path.write_text(html, encoding="utf-8")
    return latest_path


def fetch_all(
    schemes: Optional[List[Dict[str, str]]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> List[Path]:
    cfg = config or load_config()
    selected = schemes if schemes is not None else cfg["schemes"]
    paths: List[Path] = []
    for scheme in selected:
        print(f"[fetch] {scheme['key']} <- {scheme['url']}")
        paths.append(fetch_scheme(scheme, cfg))
    return paths


def latest_html_path(scheme_key: str, config: Optional[Dict[str, Any]] = None) -> Path:
    cfg = config or load_config()
    path = scheme_raw_dir(scheme_key, cfg) / "latest.html"
    if not path.exists():
        raise FileNotFoundError(f"No fetched HTML for {scheme_key}: {path}")
    return path
