# -*- coding: utf-8 -*-
"""本轮（2026-12-16）开工前的事实核查：底图海面颜色 / 景点字段 / 名称后缀分布。"""
import json
import os
import re
from collections import Counter

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")

elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
lon0, lon1 = elev["lon_left"], elev["lon_right"]
lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
print("extent lon %.3f..%.3f lat %.3f..%.3f" % (lon0, lon1, lat_bot, lat_top))


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)


def px(lon, lat, W, H):
    return int(((lon + 180) / 360 - u0) / (u1 - u0) * W), int((0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0) * H)


img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
W, H = img.size
a = np.asarray(img, dtype=np.int16)
print("atlas %dx%d" % (W, H))
pts = [("上海近岸", 122.0, 30.9), ("舟山外海", 122.9, 30.3), ("东海远海", 123.2, 29.5),
       ("长江口", 121.9, 31.3), ("太湖", 120.2, 31.2), ("巢湖", 117.5, 31.6),
       ("内陆", 118.8, 31.0), ("黄海", 121.5, 34.0)]
for name, lon, lat in pts:
    x, y = px(lon, lat, W, H)
    x = min(max(x, 0), W - 1); y = min(max(y, 0), H - 1)
    c = a[y, x]
    print("  %-8s (%7.2f,%6.2f) px=(%5d,%5d) rgb=%s blue=%d" % (name, lon, lat, x, y, tuple(int(v) for v in c), int(c[2] - c[0])))

r = a[:, :, 0].astype(np.float32); b = a[:, :, 2].astype(np.float32)
blue = b - r


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


wat = sstep(6.0, 26.0, blue) * sstep(0.50, 0.66, b / 255.0)
for th in (0.5, 0.25, 0.10, 0.05):
    print("  wat>%.2f frac %.4f" % (th, float((wat > th).mean())))
# 远海是否整片有水色：取最东 200 列
east = wat[:, -200:]
print("  最东 200 列 wat>0.5 占比 %.4f ; wat 均值 %.3f" % (float((east > 0.5).mean()), float(east.mean())))

# ---- spots 字段与名称 ----
d = json.load(open(os.path.join(ROOT, "data", "spots.json"), encoding="utf-8"))
spots = d["spots"]
print("spots", len(spots), "keys", sorted(spots[0].keys()))
print("sample", json.dumps(spots[0], ensure_ascii=False)[:600])
suf = Counter()
for s in spots:
    n = s.get("name", "")
    for pat in ("省", "市", "区", "县", "旅游度假区", "风景旅游区", "风景名胜区", "风景区", "景区", "度假区", "国家森林公园", "森林公园"):
        if pat in n:
            suf[pat] += 1
print("名称含后缀计数:", dict(suf))
print("含行政区前缀样例:")
k = 0
for s in spots:
    n = s.get("name", "")
    if re.search(r"[省市区县]", n):
        print("   ", n, "|", s.get("province", ""), s.get("city", ""), s.get("district", ""))
        k += 1
        if k >= 25:
            break
lv = Counter(s.get("level", "") for s in spots)
print("level 分布", dict(lv))
