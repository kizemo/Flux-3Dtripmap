# -*- coding: utf-8 -*-
"""2026-12-16 诊断：有没有景区图钉落在「5 小时范围」遮罩之外（mask.png 255 = 范围外）。
口径与 make_sea.py / app.js 的 maskAt 完全一致：u=(lon+180)/360，v=0.5-merc_y(lat)/2pi，
再按 elev.json 的图幅归一化到 mask.png 的 4096 像素。"""
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")

elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
spots = json.load(open(os.path.join(ROOT, "data", "spots.json"), encoding="utf-8"))["spots"]
mask = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L"))
N = mask.shape[0]


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


lon0, lon1 = elev["lon_left"], elev["lon_right"]
lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)

bad = []
for s in spots:
    x = int(((s["lon"] + 180) / 360 - u0) / (u1 - u0) * N)
    y = int((0.5 - merc_y(s["lat"]) / (2 * np.pi) - v0) / (v1 - v0) * N)
    if not (0 <= x < N and 0 <= y < N):
        bad.append((s, "OUT_OF_IMAGE", -1))
        continue
    v = int(mask[y, x])
    if v > 127:
        bad.append((s, "OUTSIDE", v))

print("spots %d  落在范围外 %d" % (len(spots), len(bad)))
for s, why, v in bad[:40]:
    print("  %-10s %-22s city=%-8s lon=%.3f lat=%.3f mask=%d %s"
          % (s["id"], s["name"], s.get("city", ""), s["lon"], s["lat"], v, why))

# 目标点附近 0.2 度内有哪些景区
tgt = (116.914, 30.662)
near = [s for s in spots if abs(s["lon"] - tgt[0]) < 0.2 and abs(s["lat"] - tgt[1]) < 0.2]
print("\n目标点 (116.914, 30.662) 0.2 度内景区 %d 个：" % len(near))
for s in near:
    print("  %-10s %-22s city=%-8s lon=%.3f lat=%.3f" % (s["id"], s["name"], s.get("city", ""), s["lon"], s["lat"]))
