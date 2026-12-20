"""核对 roads.json / places.json 的结构与 patch_2026_12_12c.py 的读取约定是否一致。"""
import base64
import json
import os
import struct

A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")

r = json.load(open(os.path.join(A, "roads.json"), encoding="utf-8"))
print("roads keys:", sorted(r.keys()))
print("roads meta:", json.dumps(r.get("meta", {}), ensure_ascii=False)[:600])
data = r.get("data") or ""
print("data b64 len:", len(data))

raw = base64.b64decode(data)
n = len(raw)
p = 0
lines = 0
tot_pts = 0
first = None
bad = 0
while p + 12 <= n:
    ci, cnt = struct.unpack_from("<HH", raw, p)
    qx, qy = struct.unpack_from("<ii", raw, p + 8 - 4)
    p += 12
    if first is None:
        first = (ci, cnt, qx, qy)
    for i in range(1, cnt):
        if p + 4 > n:
            bad += 1
            break
        dx, dy = struct.unpack_from("<hh", raw, p)
        p += 4
        qx += dx
        qy += dy
    lines += 1
    tot_pts += cnt
print("lines:", lines, "points:", tot_pts, "consumed:", p, "/", n, "bad:", bad)
print("first header (cls, cnt, qx, qy):", first)
q = (r.get("meta") or {}).get("quant", 10000)
print("first lon/lat:", first[2] / q, first[3] / q)

pl = json.load(open(os.path.join(A, "places.json"), encoding="utf-8"))
print("places keys:", sorted(pl.keys()))
items = pl.get("items") or []
print("places meta:", json.dumps(pl.get("meta", {}), ensure_ascii=False)[:400])
print("items:", len(items))
for lv in (1, 2, 3, 4):
    s = [it for it in items if it[0] == lv]
    print("  lv%d n=%d  e.g. %s" % (lv, len(s), s[:3]))
