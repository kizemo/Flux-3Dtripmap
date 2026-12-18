# -*- coding: utf-8 -*-
"""r90 收口：把要写进交接文档的数字**全部从盘上产物回读**，输出到 build/_r90_numbers.txt。

用法：python build\\_r90_numbers.py
（必须在本轮重建 + 门禁链跑完之后执行，否则读到的会是上一版产物。）
"""
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
B = os.path.join(ROOT, "build")
out = []


def w(s=""):
    out.append(str(s))


# ---------------- 交付物 ----------------
html = os.path.join(ROOT, "SH_tripmap.html")
b = os.path.getsize(html)
h = hashlib.sha256(open(html, "rb").read()).hexdigest()
w("== 交付物 ==")
w("SH_tripmap.html bytes=%d" % b)
w("SH_tripmap.html sha256=%s" % h)

# ---------------- 区域 / 遮罩 ----------------
reg = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))
units = reg.get("units", [])
rings = sum(len(u.get("polygons", []) or []) for u in units)
meta = reg.get("meta", {})
w("")
w("== region.json ==")
w("units=%d rings=%d" % (len(units), rings))
w("meta.droppedRings=%s" % json.dumps(meta.get("droppedRings"), ensure_ascii=False))
w("meta.spotsInside=%s meta.spotsTotal=%s" % (meta.get("spotsInside"), meta.get("spotsTotal")))

mj = json.load(open(os.path.join(A, "mask.json"), encoding="utf-8"))
w("")
w("== mask.json ==")
w(json.dumps(mj, ensure_ascii=False, indent=1))

# ---------------- 数据 ----------------
spots = json.load(open(os.path.join(ROOT, "data", "spots.json"), encoding="utf-8"))
sp = spots.get("spots", spots if isinstance(spots, list) else [])
w("")
w("== data/spots.json ==")
w("spots=%d" % len(sp))

for fn in ("water_labels.json", "water_region.json"):
    p = os.path.join(A, fn)
    if os.path.exists(p):
        d = json.load(open(p, encoding="utf-8"))
        if fn == "water_labels.json":
            items = d.get("items", []) if isinstance(d, dict) else d
            lakes = sum(1 for it in items if it and it[0] == 0)
            w("water labels total=%d lake=%d river=%d" % (len(items), lakes, len(items) - lakes))
        else:
            w("%s keys=%s" % (fn, list(d.keys()) if isinstance(d, dict) else type(d).__name__))

# ---------------- 门禁链 ----------------
sumf = os.path.join(B, "_gates_r90_summary.txt")
w("")
w("== 门禁链 ==")
if os.path.exists(sumf):
    txt = open(sumf, encoding="utf-8-sig").read()
    w("summary 行数=%d  ALLDONE=%s" % (len(txt.splitlines()), "ALLDONE" in txt))
    for line in txt.splitlines():
        if line.startswith("run started") or line.startswith("ALLDONE"):
            w("  " + line)
        elif "EXIT=" in line:
            name = line.split(" EXIT=")[0].strip()
            code = line.split(" EXIT=")[1].split(" ::")[0].strip()
            w("  step=%s exit=%s" % (name, code))
else:
    w("summary 缺失")

logdir = os.path.join(B, "logs", "gates_r90")
if os.path.isdir(logdir):
    w("")
    w("-- 各步日志的判据计数 --")
    for fn in sorted(os.listdir(logdir)):
        if not fn.lower().endswith(".log"):
            continue
        p = os.path.join(logdir, fn)
        txt = open(p, encoding="utf-8-sig", errors="replace").read()
        n_pass = len(re.findall(r"(?m)^\s*PASS\b", txt))
        n_fail = len(re.findall(r"(?m)^\s*FAIL\b", txt))
        w("  %-32s bytes=%-8d PASS=%-4d FAIL=%d" % (fn, os.path.getsize(p), n_pass, n_fail))

with open(os.path.join(B, "_r90_numbers.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print("\n".join(out))
