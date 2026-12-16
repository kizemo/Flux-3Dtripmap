# -*- coding: utf-8 -*-
"""盘上回读权威数字（交接文档只认这里的结果，不认摘要）。"""
import json, os, hashlib

ROOT = r"G:\SH_tripmap"
A = os.path.join(ROOT, "build", "assets")

def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def sha(p, n=16):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()[:n]

region = jload(os.path.join(A, "region.json"))
units = region.get("units", [])
rings = sum(len(u.get("polygons", []) or []) for u in units)
print("region units=%d rings=%d bytes=%d sha=%s" % (
    len(units), rings, os.path.getsize(os.path.join(A, "region.json")),
    sha(os.path.join(A, "region.json"))))
names = [u.get("name") for u in units]
print("unit names:", " | ".join(names))

poi = jload(os.path.join(A, "ctrip_poi.json"))
print("ctrip_poi type=%s len=%d" % (type(poi).__name__, len(poi)))

ph = jload(os.path.join(A, "photos.json"))
print("photos type=%s len=%d" % (type(ph).__name__, len(ph)))

sp = jload(os.path.join(ROOT, "data", "spots.json"))
spots = sp["spots"] if isinstance(sp, dict) else sp
print("spots=%d" % len(spots))
from collections import Counter
print("tier:", dict(Counter(s.get("tier") for s in spots)))
print("with level:", sum(1 for s in spots if s.get("level")))
print("with photo:", sum(1 for s in spots if s.get("photo")))

for f in ("mask.json", "sea.json", "roadmask.json"):
    d = jload(os.path.join(A, f))
    keep = {k: v for k, v in d.items() if not isinstance(v, list)}
    print(f, json.dumps(keep, ensure_ascii=False))

for f in ("mask.png", "sea.png", "roadmask.png", "region.json", "atlas_clean.jpg"):
    p = os.path.join(A, f)
    print("%s bytes=%d sha=%s" % (f, os.path.getsize(p), sha(p)))

h = os.path.join(ROOT, "SH_tripmap.html")
print("HTML bytes=%d mtime=%s" % (os.path.getsize(h),
      __import__("datetime").datetime.fromtimestamp(os.path.getmtime(h)).isoformat(timespec="seconds")))

miss = jload(os.path.join(ROOT, "build", "reports", "ctrip_poi_miss.json"))
print("ctrip_poi_miss type=%s len=%d" % (type(miss).__name__, len(miss)))
