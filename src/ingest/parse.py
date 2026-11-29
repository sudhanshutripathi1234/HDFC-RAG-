"""Parse Groww scheme HTML into structured fact fields."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

from src.config import load_config, resolve_path
from src.ingest.fetch import latest_html_path

FACT_FIELDS = [
    "expense_ratio",
    "exit_load",
    "min_sip",
    "lock_in",
    "riskometer",
    "benchmark",
    "category",
    "sub_category",
    "nav",
    "process_docs",
    "factsheet_link",
]

NEXT_DATA_RE = re.compile(
    r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
    re.DOTALL,
)


def _processed_dir(config: Dict[str, Any]) -> Path:
    path = resolve_path(config["paths"]["processed_dir"])
    path.mkdir(parents=True, exist_ok=True)
    return path


def extract_next_data(html: str) -> Optional[Dict[str, Any]]:
    match = NEXT_DATA_RE.search(html)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def _as_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, dict):
        # Common Groww shapes: {"period": ..., "value": ...} or nested lock-in info
        for key in ("text", "value", "description", "period", "lock_in_period"):
            if key in value and value[key] not in (None, "", []):
                return _as_text(value[key])
        # Compact JSON for unexpected dicts
        compact = {k: v for k, v in value.items() if v not in (None, "", [], {})}
        return json.dumps(compact, ensure_ascii=True) if compact else None
    if isinstance(value, list):
        parts = [_as_text(v) for v in value]
        parts = [p for p in parts if p]
        return "; ".join(parts) if parts else None
    return str(value)


def _risk_from_mf(mf: Dict[str, Any]) -> Optional[str]:
    stats = mf.get("return_stats")
    if isinstance(stats, list) and stats and isinstance(stats[0], dict):
        risk = stats[0].get("risk")
        if risk:
            return _as_text(risk)
    for key in ("risk", "nfo_risk"):
        if mf.get(key):
            return _as_text(mf.get(key))
    return None


def _format_lock_in_dict(lock: Any) -> Optional[str]:
    if not isinstance(lock, dict):
        return _as_text(lock)
    years, months, days = lock.get("years"), lock.get("months"), lock.get("days")
    if years is None and months is None and days is None:
        return None
    parts = []
    if years:
        parts.append(f"{years} year(s)")
    if months:
        parts.append(f"{months} month(s)")
    if days:
        parts.append(f"{days} day(s)")
    return ", ".join(parts) if parts else None


def _lock_in_from_mf(mf: Dict[str, Any], category: Optional[str], sub_category: Optional[str]) -> Optional[str]:
    lock = _format_lock_in_dict(mf.get("lock_in"))
    if lock:
        return lock
    # Non-ELSS equity schemes typically have no lock-in
    blob = f"{category or ''} {sub_category or ''}".lower()
    if "elss" in blob or "tax" in blob:
        return "Lock-in details not listed on source page (ELSS funds typically have a 3-year lock-in)."
    return "Not applicable (scheme is not an ELSS / tax-saver fund)."


def _factsheet_from_mf(mf: Dict[str, Any]) -> Optional[str]:
    for key in ("sid_url", "brochure_link", "scheme_info_link"):
        url = mf.get(key)
        if isinstance(url, str) and url.startswith("http"):
            return url
    amc_url = mf.get("amc_page_url")
    if isinstance(amc_url, str) and amc_url.startswith("http"):
        return amc_url
    return "https://www.hdfcfund.com"


def _label_fallback(html: str, labels: List[str]) -> Optional[str]:
    """Best-effort HTML label → neighboring text fallback."""
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text("\n", strip=True)
    lower = text.lower()
    for label in labels:
        idx = lower.find(label.lower())
        if idx < 0:
            continue
        snippet = text[idx : idx + 240]
        lines = [ln.strip() for ln in snippet.splitlines() if ln.strip()]
        if len(lines) >= 2:
            return lines[1]
        # same-line "Label value"
        remainder = snippet[len(label) :].strip(" :-\n\t")
        if remainder:
            return remainder.split("\n", 1)[0].strip()
    return None


def parse_html_to_fields(
    html: str,
    scheme: Dict[str, str],
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cfg = config or load_config()
    retrieved_at = datetime.now(timezone.utc).isoformat()
    last_updated = datetime.now(timezone.utc).date().isoformat()

    next_data = extract_next_data(html)
    mf: Dict[str, Any] = {}
    if next_data:
        mf = (
            next_data.get("props", {})
            .get("pageProps", {})
            .get("mfServerSideData", {})
            or {}
        )

    scheme_name = scheme.get("name") or _as_text(mf.get("scheme_name")) or scheme["key"]
    nav_date = _as_text(mf.get("nav_date"))
    if nav_date:
        # Groww uses DD-Mon-YYYY
        try:
            last_updated = datetime.strptime(nav_date, "%d-%b-%Y").date().isoformat()
        except ValueError:
            last_updated = nav_date

    expense = _as_text(mf.get("expense_ratio"))
    if expense and not expense.endswith("%"):
        expense = f"{expense}%"
    # Attach as-of date so expense_ratio chunks are self-contained citations
    if expense:
        expense = f"{expense} (as of {last_updated})"

    exit_load = _as_text(mf.get("exit_load"))
    min_sip = _as_text(mf.get("min_sip_investment"))
    if min_sip and not min_sip.lower().startswith("inr") and not min_sip.startswith("₹"):
        min_sip = f"₹{min_sip}"

    category = _as_text(mf.get("category"))
    sub_category = _as_text(mf.get("sub_category"))
    lock_in = _lock_in_from_mf(mf, category, sub_category)
    riskometer = _risk_from_mf(mf)
    benchmark = _as_text(mf.get("benchmark_name")) or _as_text(mf.get("benchmark"))
    factsheet_link = _factsheet_from_mf(mf)

    nav_raw = _as_text(mf.get("nav"))
    nav = None
    if nav_raw:
        nav_display = nav_raw if nav_raw.startswith("₹") else f"₹{nav_raw}"
        nav = f"{nav_display} (as of {last_updated})"

    process_cfg = cfg.get("process_docs", {})
    process_docs = process_cfg.get("default_text")
    process_url = process_cfg.get("default_url")

    # HTML label fallbacks when JSON fields are missing
    if not expense:
        expense_fb = _label_fallback(html, ["Expense ratio", "Expense Ratio"])
        if expense_fb:
            expense = (
                expense_fb
                if "as of" in expense_fb.lower()
                else f"{expense_fb} (as of {last_updated})"
            )
    if not exit_load:
        exit_load = _label_fallback(html, ["Exit load", "Exit Load"])
    if not min_sip:
        min_sip = _label_fallback(html, ["Min. SIP", "Minimum SIP", "Min SIP"])
    if not riskometer:
        riskometer = _label_fallback(html, ["Risk", "Riskometer"])
    if not benchmark:
        benchmark = _label_fallback(html, ["Fund benchmark", "Benchmark"])
    if not category:
        category = _label_fallback(html, ["Category"])
    if not sub_category:
        sub_category = _label_fallback(html, ["Sub category", "Sub-category", "Sub Category"])
    if not nav:
        nav_fb = _label_fallback(html, ["NAV", "Latest NAV"])
        if nav_fb:
            nav = nav_fb if "as of" in nav_fb.lower() else f"{nav_fb} (as of {last_updated})"

    fields = {
        "expense_ratio": expense,
        "exit_load": exit_load,
        "min_sip": min_sip,
        "lock_in": lock_in,
        "riskometer": riskometer,
        "benchmark": benchmark,
        "category": category,
        "sub_category": sub_category,
        "nav": nav,
        "process_docs": process_docs,
        "factsheet_link": factsheet_link,
    }

    # Normalize empties to null
    normalized = {k: (v if v not in (None, "", "null") else None) for k, v in fields.items()}

    return {
        "scheme_key": scheme["key"],
        "scheme_name": scheme_name,
        "amc": cfg.get("amc", "HDFC"),
        "source_url": scheme["url"],
        "last_updated": last_updated,
        "retrieved_at": retrieved_at,
        "category": category,
        "sub_category": sub_category,
        "process_docs_url": process_url,
        "fields": normalized,
        "parser": {
            "used_next_data": bool(mf),
            "fund_name": _as_text(mf.get("fund_name")),
            "nav": nav_raw,
            "nav_date": nav_date,
        },
    }


def parse_scheme(
    scheme: Dict[str, str],
    config: Optional[Dict[str, Any]] = None,
    html_path: Optional[Path] = None,
) -> Dict[str, Any]:
    cfg = config or load_config()
    path = html_path or latest_html_path(scheme["key"], cfg)
    html = path.read_text(encoding="utf-8")
    record = parse_html_to_fields(html, scheme, cfg)
    out_path = _processed_dir(cfg) / f"{scheme['key']}.json"
    out_path.write_text(json.dumps(record, indent=2, ensure_ascii=True), encoding="utf-8")
    return record


def parse_all(
    schemes: Optional[List[Dict[str, str]]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    cfg = config or load_config()
    selected = schemes if schemes is not None else cfg["schemes"]
    results: List[Dict[str, Any]] = []
    for scheme in selected:
        print(f"[parse] {scheme['key']}")
        results.append(parse_scheme(scheme, cfg))
    return results
