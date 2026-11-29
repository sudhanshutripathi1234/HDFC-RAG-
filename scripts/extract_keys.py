import json
import re
from pathlib import Path

html = Path(r"c:\Users\SUDHANSHU TRIPATHI\Desktop\RAG\_probe.html").read_text(encoding="utf-8")
m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
data = json.loads(m.group(1))
mf = data["props"]["pageProps"]["mfServerSideData"]
out = Path(r"c:\Users\SUDHANSHU TRIPATHI\Desktop\RAG\scripts\mf_keys.txt")
lines = []
lines.append("TOP KEYS:\n" + "\n".join(sorted(mf.keys())))

# Flatten shallow dict values of interest
needles = ("expense", "exit", "sip", "risk", "bench", "lock", "nav", "min_", "scheme", "fund", "category", "amc")
hits = []


def walk(obj, path="", depth=0):
    if depth > 6:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            kl = str(k).lower()
            if any(n in kl for n in needles):
                if isinstance(v, (dict, list)):
                    hits.append(f"{p} => {type(v).__name__}")
                else:
                    hits.append(f"{p} => {v!r}")
            walk(v, p, depth + 1)
    elif isinstance(obj, list) and obj:
        walk(obj[0], path + "[0]", depth + 1)


walk(mf)
lines.append("\nHITS:\n" + "\n".join(hits[:200]))
out.write_text("\n".join(lines), encoding="utf-8")
print("wrote", out, "hits", len(hits))
