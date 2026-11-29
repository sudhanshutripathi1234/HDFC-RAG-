import json
import re
from pathlib import Path

root = Path(r"c:\Users\SUDHANSHU TRIPATHI\Desktop\RAG")
html = (root / "_probe.html").read_text(encoding="utf-8")
m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
mf = json.loads(m.group(1))["props"]["pageProps"]["mfServerSideData"]
payload = {
    "lock_in": mf.get("lock_in"),
    "sid_url": mf.get("sid_url"),
    "brochure_link": mf.get("brochure_link"),
    "return_stats0": (mf.get("return_stats") or [None])[0],
}
(root / "scripts" / "sample_fields.json").write_text(
    json.dumps(payload, indent=2, default=str), encoding="utf-8"
)
print("ok")
