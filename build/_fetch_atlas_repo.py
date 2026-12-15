# -*- coding: utf-8 -*-
"""拉取 china-scenic-atlas 的 public/data/*.json 并打印结构。"""
import base64
import json
import os
import urllib.request

H = {"User-Agent": "Mozilla/5.0"}
REPO = "AlexanderJ-Carter/china-scenic-atlas"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "cache", "attractions")
os.makedirs(OUT, exist_ok=True)


def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=120))


t = get("https://api.github.com/repos/%s/git/trees/HEAD?recursive=1" % REPO)
files = [x for x in t["tree"] if x["path"].startswith("public/data/") and x["path"].endswith(".json")]
for x in files:
    print(x.get("size"), x["path"])

for x in files:
    name = os.path.basename(x["path"])
    dst = os.path.join(OUT, "atlas_" + name)
    if os.path.exists(dst):
        continue
    try:
        b = get("https://api.github.com/repos/%s/git/blobs/%s" % (REPO, x["sha"]))
        raw = base64.b64decode(b["content"])
        open(dst, "wb").write(raw)
    except Exception as e:
        print("FAIL", name, repr(e)[:120])
        continue
    try:
        d = json.loads(raw.decode("utf-8"))
    except Exception as e:
        print("BADJSON", name, repr(e)[:120])
        continue
    items = d if isinstance(d, list) else (d.get("items") or d.get("data") or d.get("spots") or [])
    print("---", name, type(d).__name__, "items=", len(items))
    if items:
        print("    sample:", json.dumps(items[0], ensure_ascii=False)[:400])
