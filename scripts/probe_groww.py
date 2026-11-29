"""One-off probe of Groww __NEXT_DATA__ structure."""
import json
import re
from pathlib import Path

html = Path("_probe.html").read_text(encoding="utf-8")
m = re.search(
    r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
    html,
    re.S,
)
if not m:
    raise SystemExit("NEXT_DATA not found")

data = json.loads(m.group(1))
props = data.get("props", {}).get("pageProps", {})
print("pageProps keys:", list(props.keys()))

mf = props.get("mfServerSideData") or {}
print("mfServerSideData keys:", list(mf.keys())[:80])


def find_keys(obj, needle, path="", hits=None, depth=0):
    if hits is None:
        hits = []
    if depth > 10:
        return hits
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if needle in str(k).lower():
                preview = v if not isinstance(v, (dict, list)) else type(v).__name__
                hits.append((p, type(v).__name__, str(preview)[:200]))
            find_keys(v, needle, p, hits, depth + 1)
    elif isinstance(obj, list) and depth < 7:
        for i, item in enumerate(obj[:3]):
            find_keys(item, needle, f"{path}[{i}]", hits, depth + 1)
    return hits


for n in ["expense", "exit", "sip", "risk", "benchmark", "lock", "category", "nav", "scheme", "fund_name", "min_"]:
    hits = find_keys(mf, n)
    print("---", n, "hits", len(hits))
    for h in hits[:15]:
        print(" ", h)

# Write interesting subset if present
interesting = {}
for key in [
    "scheme_name",
    "fund_name",
    "search_id",
    "category",
    "sub_category",
    "risk",
    "riskometer",
    "expense_ratio",
    "exit_load",
    "min_investment",
    "min_sip_investment",
    "benchmark",
    "lock_in",
    "nav",
]:
    if key in mf:
        interesting[key] = mf[key]

# Also dump top-level scalar-ish fields
scalars = {}
for k, v in mf.items():
    if isinstance(v, (str, int, float, bool)) or v is None:
        scalars[k] = v
Path("scripts/mf_scalars.json").write_text(json.dumps(scalars, indent=2, default=str)[:20000], encoding="utf-8")
print("Wrote scripts/mf_scalars.json with", len(scalars), "scalar fields")
print("Sample scalars:", list(scalars.items())[:30])
