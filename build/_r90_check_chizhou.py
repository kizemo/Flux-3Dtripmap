# -*- coding: utf-8 -*-
"""r90 复核：① 新旧 region.json 的「池州市」环是否逐点一致（判断圈外采样点是不是本轮改坏的）
            ② 换一组严格落在池州市陆地内的参考采样点，打印其在 mask.png 上的像素值。
"""
import json
import os
import subprocess

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")

old = json.loads(subprocess.run(
    ["git", "-C", ROOT, "show", "HEAD:build/assets/region.json"],
    capture_output=True).stdout.decode("utf-8"))
new = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))


def polys(d, name):
    for u in d.get("units", []):
        if u.get("name") == name:
            return u.get("polygons") or []
    return []


for nm in ("池州市", "铜陵市", "安庆市"):
    po, pn = polys(old, nm), polys(new, nm)
    print("%s old rings=%d new rings=%d identical=%s" % (nm, len(po), len(pn), po == pn))

elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
N = 4096
lon0, lon1 = elev["lon_left"], elev["lon_right"]


def my(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


v0 = 0.5 - my(elev["lat_top"]) / (2 * np.pi)
v1 = 0.5 - my(elev["lat_bot"]) / (2 * np.pi)
mask = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L"))


def val(lon, lat):
    x = int(round((lon - lon0) / (lon1 - lon0) * (N - 1)))
    vv = 0.5 - my(lat) / (2 * np.pi)
    y = int(round(((vv - v0) / (v1 - v0)) * (N - 1)))
    return int(mask[y, x])


print("--- 新参考网格 lon 117.34..117.58 lat 30.49..30.61 (n=4) ---")
bad = []
for j in range(4):
    lat = 30.49 + (30.61 - 30.49) * (j + 0.5) / 4
    for i in range(4):
        lon = 117.34 + (117.58 - 117.34) * (i + 0.5) / 4
        v = val(lon, lat)
        if v > 127:
            bad.append((round(lon, 4), round(lat, 4), v))
print("样本点 16 个，圈外点数 =", len(bad), bad)
print("--- 旧网格（探针原用）---")
print("117.24 30.54 ->", val(117.24, 30.54), "（255 = 池州/安庆市界线上，本来就在范围外）")
print("铜陵主体 117.40,30.85 ->", val(117.40, 30.85), " 117.70,31.05 ->", val(117.70, 31.05))
