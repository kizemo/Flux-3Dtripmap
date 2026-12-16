# -*- coding: utf-8 -*-
"""2026-12-16 开工诊断：
1) 全分辨率水域连通域：哪些大水体与图幅边缘连通（= 海域候选），太湖 / 巢湖是否被连进来；
2) 现行 2048 遮罩（行政区并集）在海岸带漏掉多少陆地 / 公路（决定「海岸带救援半径」）。
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")

elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
region = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))
lon0, lon1 = elev["lon_left"], elev["lon_right"]
lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)

img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
W, H = img.size
a = np.asarray(img, dtype=np.float32)
r, b = a[:, :, 0], a[:, :, 2]
blue = b - r


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


wat = sstep(6.0, 26.0, blue) * sstep(0.50, 0.66, b / 255.0)
water = wat > 0.5
print("atlas %dx%d water frac %.4f" % (W, H, water.mean()))


def px(lon, lat):
    return (int(((lon + 180) / 360 - u0) / (u1 - u0) * W),
            int((0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0) * H))


lab, n = ndimage.label(water)
print("components", n)
edge = np.unique(np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]]))
edge = edge[edge > 0]
sea_ids = set(edge.tolist())
print("edge-touching components", len(sea_ids))
sizes = ndimage.sum(water, lab, index=np.arange(1, n + 1))
order = np.argsort(-sizes)[:12]
for i in order:
    cid = i + 1
    ys, xs = np.where(lab == cid)
    print("  comp %6d area %9d px  bbox x[%5d..%5d] y[%5d..%5d]  edge=%s"
          % (cid, sizes[i], xs.min(), xs.max(), ys.min(), ys.max(), cid in sea_ids))

probes = [("太湖", 120.2, 31.2), ("巢湖", 117.55, 31.55), ("长江南京段", 118.75, 32.08),
          ("长江口", 121.9, 31.35), ("西湖", 120.14, 30.24), ("黄海", 121.5, 34.0),
          ("舟山外海", 122.9, 30.3), ("鄱阳湖", 116.3, 29.1), ("洪泽湖", 118.6, 33.3)]
for name, lon, lat in probes:
    x, y = px(lon, lat)
    x = min(max(x, 0), W - 1); y = min(max(y, 0), H - 1)
    cid = int(lab[y, x])
    print("  probe %-10s px=(%5d,%5d) comp=%d edge=%s rgb=%s" % (
        name, x, y, cid, cid in sea_ids, tuple(int(v) for v in a[y, x])))

# ---------------- 遮罩诊断 ----------------
MW = 2048
m = Image.new("L", (MW, MW), 0)
dr = ImageDraw.Draw(m)
for u in region["units"]:
    for ring in u.get("polygons", []):
        pts = [(((p[0] + 180) / 360 - u0) / (u1 - u0) * MW,
                (0.5 - merc_y(p[1]) / (2 * np.pi) - v0) / (v1 - v0) * MW) for p in ring]
        if len(pts) >= 3:
            dr.polygon(pts, fill=255)
inside = np.asarray(m, dtype=np.uint8) > 127
# 与 JS fillEnclosedHoles 同口径：被范围完全围住的圈外块算圈内
out = ~inside
olab, on = ndimage.label(out)
oborder = np.unique(np.concatenate([olab[0, :], olab[-1, :], olab[:, 0], olab[:, -1]]))
oborder = oborder[oborder > 0]
enclosed = (olab > 0) & ~np.isin(olab, oborder)
inside2 = inside | enclosed
print("mask: inside frac %.4f -> after hole fill %.4f (filled %d px)" % (
    inside.mean(), inside2.mean(), int(enclosed.sum())))

# 陆地（1/4 降采样的水占比 → 陆占比）
h4, w4 = H // 4, W // 4
wf = water.reshape(h4, 4, w4, 4).mean(axis=(1, 3))
# 遮罩 2048² 与 atlas 1/4 网格尺寸不同：atlas 5632x6656 -> 1408x1664
ins_m = np.asarray(Image.fromarray((inside2 * 255).astype(np.uint8)).resize((w4, h4), Image.BILINEAR)) > 127
land = wf <= 0.5
km_px = (lon1 - lon0) * 111.32 * np.cos(np.radians((lat_top + lat_bot) / 2)) / w4
km_py = (lat_top - lat_bot) * 111.32 / h4
print("1/4 grid %dx%d  km/px %.4f %.4f" % (w4, h4, km_px, km_py))
d_in = ndimage.distance_transform_edt(~ins_m, sampling=(km_py, km_px))   # 到圈内最近距离
# 海岸带：离海（与边缘连通的水域）多近
sea4 = np.isin(lab.reshape(h4, 4, w4, 4)[:, 0, :, 0], list(sea_ids)) if False else None
sea_full = np.isin(lab, list(sea_ids))
sea_f = sea_full.reshape(h4, 4, w4, 4).mean(axis=(1, 3)) > 0.5
d_sea = ndimage.distance_transform_edt(~sea_f, sampling=(km_py, km_px))
for R in (2, 5, 10, 15, 25, 40):
    res = land & (~ins_m) & (d_in <= R)
    res_coast = res & (d_sea <= 15)
    print("  R=%2d km: 圈外陆地 %9d px (%.4f of map) ; 其中离海<=15km %9d px" % (
        R, int(res.sum()), res.mean(), int(res_coast.sum())))
tot_land_out = land & (~ins_m)
print("圈外陆地总计 %d px (%.4f)" % (int(tot_land_out.sum()), tot_land_out.mean()))
# 公路抽样点落在圈外陆地上的比例
rp = os.path.join(A, "roads.json")
if os.path.exists(rp):
    roads = json.load(open(rp, encoding="utf-8"))
    print("roads.json keys", list(roads.keys())[:8] if isinstance(roads, dict) else type(roads))
