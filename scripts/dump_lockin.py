import json
import re
from pathlib import Path

html = Path(r"c:\Users\SUDHANSHU TRIPATHI\Desktop\RAG\_probe.html").read_text(encoding="utf-8")
m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
mf = json.loads(m.group(1))["props"]["pageProps"]["mfServerSideData"]
for k in ["lock_in", "sid_url", "brochure_link", "additional_details", "stats", "return_stats"]:
    Path(rf"c:\Users\SUDHANSHU TRIPATHI\Desktop\RAG\scripts\{k}.json").write_text(
        json.dumps(mf.get(k), indent=2, default=str)[:8000], encoding="utf-8"
    )
    print(k, type(mf.get(k)).__name__)
