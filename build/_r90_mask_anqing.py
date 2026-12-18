# -*- coding: utf-8 -*-
"""r90 需求 3：定位「地图左侧 · 安庆市范围内」那块被遮罩的飞地。

做法：
  1. 读 build/assets/mask.png（255 = 范围外）。
  2. 对 255（圈外）与 0（圈内）各做连通域标注。
  3. 列出安庆一带（lon 116.0–117.8, lat 29.8–31.6）内的小块，给出面积 / bbox / 中心经纬度。
  4. 导出安庆区域裁剪图（mask + hole + rescue 三张）供肉眼确认形状。

输出：build/_r90_mask_anqing.txt、build/assets/_r90_crop_anqing.png
"""
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
OUT = os.path.join(ROOT, "build")

elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
lon0, lon1 = elev["lon_left"], elev["lon_right"]
lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
N = 4096


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)


def uv2ll(x, y):
    """像素坐标 → 经纬度（与 make_sea.py 同口径：u 随 lon 线性，v 随 mercator 线性）。"""
    u = x / (N - 1)
    v = y / (N - 1)
    lon = lon0 + u * (lon1 - lon0)
    vg = v0 + v * (v1 - v0)                 # 回到全局 mercator v
    lat = (np.arctan(np.exp((0.5 - vg) * 2 * np.pi)) - np.pi / 4) * 360 / np.pi
    return lon, lat


def ll2px(lon, lat):
    u = (lon - lon0) / (lon1 - lon0)
    vv = 0.5 - merc_y(lat) / (2 * np.pi)
    v = (vv - v0) / (v1 - v0)
    return int(round(u * (N - 1))), int(round(v * (N - 1)))


mask = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L"), dtype=np.uint8)
outside = mask > 127
inside = ~outside
lines = []
lines.append("mask %dx%d  outside frac %.4f" % (N, N, outside.mean()))

# ---------------- 圈外连通域 ----------------
lab, n = ndimage.label(outside)
sizes = np.bincount(lab.ravel())
print("outside comps %d" % n)
lines.append("outside comps %d" % n)
objs = ndimage.find_objects(lab)
order = np.argsort(-sizes[1:]) + 1
for k in order[:12]:
    sl = objs[k - 1]
    ys, xs = sl
    area = int(sizes[k])
    lon_a, lat_a = uv2ll(xs.start, ys.start)
    lon_b, lat_b = uv2ll(xs.stop - 1, ys.stop - 1)
    lines.append("  OUT#%d area=%d px (%.1f km2) bbox lon %.3f..%.3f lat %.3f..%.3f"
                 % (k, area, area * 0.19 * 0.19, lon_a, lon_b, lat_b, lat_a))

# 安庆一带的小块（圈外）
AX0, AX1, AY0, AY1 = 115.8, 118.0, 29.6, 31.8
lines.append("")
lines.append("=== 圈外（255）连通块：安庆一带 lon %.1f..%.1f lat %.1f..%.1f ===" % (AX0, AX1, AY0, AY1))
for k in order:
    area = int(sizes[k])
    if area > 20000:
        continue
    sl = objs[k - 1]
    ys, xs = sl
    lon_a, lat_a = uv2ll(xs.start, ys.start)
    lon_b, lat_b = uv2ll(xs.stop - 1, ys.stop - 1)
    if lon_b < AX0 or lon_a > AX1 or lat_b < AY0 or lat_a > AY1:
        continue
    cy, cx = ndimage.center_of_mass(outside, lab, k)
    clon, clat = uv2ll(cx, cy)
    lines.append("  OUT#%d area=%d px (%.1f km2) bbox lon %.3f..%.3f lat %.3f..%.3f center %.4f,%.4f"
                 % (k, area, area * 0.19 * 0.19, lon_a, lon_b, lat_b, lat_a, clon, clat))
del lab

# ---------------- 圈内连通域 ----------------
lab2, n2 = ndimage.label(inside)
sizes2 = np.bincount(lab2.ravel())
objs2 = ndimage.find_objects(lab2)
order2 = np.argsort(-sizes2[1:]) + 1
lines.append("")
lines.append("inside comps %d" % n2)
for k in order2[:8]:
    sl = objs2[k - 1]
    ys, xs = sl
    area = int(sizes2[k])
    lon_a, lat_a = uv2ll(xs.start, ys.start)
    lon_b, lat_b = uv2ll(xs.stop - 1, ys.stop - 1)
    lines.append("  IN#%d area=%d px (%.1f km2) bbox lon %.3f..%.3f lat %.3f..%.3f"
                 % (k, area, area * 0.19 * 0.19, lon_a, lon_b, lat_b, lat_a))

lines.append("")
lines.append("=== 圈内（0）孤立小块：安庆一带 ===")
for k in order2:
    area = int(sizes2[k])
    if area > 20000:
        continue
    sl = objs2[k - 1]
    ys, xs = sl
    lon_a, lat_a = uv2ll(xs.start, ys.start)
    lon_b, lat_b = uv2ll(xs.stop - 1, ys.stop - 1)
    if lon_b < AX0 or lon_a > AX1 or lat_b < AY0 or lat_a > AY1:
        continue
    cy, cx = ndimage.center_of_mass(inside, lab2, k)
    clon, clat = uv2ll(cx, cy)
    lines.append("  IN#%d area=%d px (%.1f km2) bbox lon %.3f..%.3f lat %.3f..%.3f center %.4f,%.4f"
                 % (k, area, area * 0.19 * 0.19, lon_a, lon_b, lat_b, lat_a, clon, clat))

# ---------------- 裁剪图 ----------------
x0, y0 = ll2px(max(115.7, lon0), 31.9)
x1, y1 = ll2px(118.2, 29.4)
x0 = max(0, x0); y0 = max(0, y0); x1 = min(N - 1, x1); y1 = min(N - 1, y1)
cw, ch = x1 - x0, y1 - y0
rgb = np.zeros((ch, cw, 3), dtype=np.uint8)
rgb[..., 0] = np.where(outside[y0:y1, x0:x1], 70, 235)
rgb[..., 1] = np.where(outside[y0:y1, x0:x1], 70, 235)
rgb[..., 2] = np.where(outside[y0:y1, x0:x1], 70, 235)
# 叠加 hole / rescue（存在才画）
for fn, col in (("hole.png", (255, 60, 60)), ("rescue.png", (60, 255, 120))):
    p = os.path.join(A, fn)
    if os.path.exists(p):
        h = np.asarray(Image.open(p).convert("L").resize((N, N), Image.BILINEAR), dtype=np.uint8) > 127
        sub = h[y0:y1, x0:x1]
        for ci in range(3):
            rgb[..., ci] = np.where(sub, col[ci], rgb[..., ci])
        lines.append("overlay %s px %d" % (fn, int(sub.sum())))
Image.fromarray(rgb, "RGB").resize((cw // 3, ch // 3), Image.LANCZOS).save(
    os.path.join(A, "_r90_crop_anqing.png"))
lines.append("crop saved: %s  (lon %.2f..%.2f lat %.2f..%.2f, %dx%d)"
             % (os.path.join(A, "_r90_crop_anqing.png"), 115.6, 118.2, 29.4, 31.9, cw // 3, ch // 3))

# 安庆放大图（全分辨率源）
zx0, zy0 = ll2px(116.4, 31.3)
zx1, zy1 = ll2px(117.9, 30.0)
zx0 = max(0, zx0); zy0 = max(0, zy0); zx1 = min(N - 1, zx1); zy1 = min(N - 1, zy1)
zw, zh = zx1 - zx0, zy1 - zy0
zrgb = np.zeros((zh, zw, 3), dtype=np.uint8)
zi = inside[zy0:zy1, zx0:zx1]
zrgb[zi] = (235, 235, 235)
zrgb[~zi] = (70, 70, 70)
hp = os.path.join(A, "hole.png")
if os.path.exists(hp):
    hh = np.asarray(Image.open(hp).convert("L").resize((N, N), Image.BILINEAR), dtype=np.uint8) > 127
    zrgb[hh[zy0:zy1, zx0:zx1]] = (255, 40, 40)
Image.fromarray(zrgb, "RGB").save(os.path.join(A, "_r90_crop_anqing_zoom.png"))
lines.append("zoom saved: %s (lon %.2f..%.2f lat %.2f..%.2f, %dx%d)"
             % (os.path.join(A, "_r90_crop_anqing_zoom.png"), 116.4, 117.9, 30.0, 31.3, zw, zh))

# region.json 里安庆一带的行政区单元及其每块多边形 bbox
try:
    reg = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))
    lines.append("")
    lines.append("=== region.json 安庆一带单元 ===")
    for u in reg.get("units", []):
        nm = u.get("name", "")
        polys = u.get("polygons", [])
        hit = False
        for ring in polys:
            if not ring:
                continue
            xs_ = [p[0] for p in ring]; ys_ = [p[1] for p in ring]
            if min(xs_) < 118.2 and max(xs_) > 116.2 and min(ys_) < 31.6 and max(ys_) > 29.6:
                hit = True
        if not hit:
            continue
        lines.append("  unit %s  polys=%d" % (nm, len(polys)))
        for ring in polys:
            if not ring:
                continue
            xs_ = [p[0] for p in ring]; ys_ = [p[1] for p in ring]
            if min(xs_) < 118.2 and max(xs_) > 116.2 and min(ys_) < 31.6 and max(ys_) > 29.6:
                lines.append("     poly bbox lon %.3f..%.3f lat %.3f..%.3f  pts=%d"
                             % (min(xs_), max(xs_), min(ys_), max(ys_), len(ring)))
except Exception as e:
    lines.append("region.json read fail: %r" % (e,))

with open(os.path.join(OUT, "_r90_mask_anqing.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("\n".join(lines))
