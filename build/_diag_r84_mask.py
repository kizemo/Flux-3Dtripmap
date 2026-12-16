# -*- coding: utf-8 -*-
"""诊断：把 mask.png 与行政区划边界叠画，裁出上饶片区 / 温州片区两块放大图。

用途：2026-12-16 用户三条意见中的 1、2 条（边界缺口 / 温州南界太平直）。
输出 build/_shots/r84_mask_shangrao.png / r84_mask_wenzhou.png
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
CACHE = os.path.join(ROOT, "build", "cache", "admin")
OUT = os.path.join(ROOT, "build", "_shots")
os.makedirs(OUT, exist_ok=True)

elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
lon0, lon1 = elev["lon_left"], elev["lon_right"]
lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + np.asarray(lat, dtype=np.float64) * np.pi / 360))


v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)

mask = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L"))
N = mask.shape[0]
print("mask", mask.shape, "outside frac %.4f" % float((mask == 255).mean()))


def to_px(lon, lat):
    x = ((np.asarray(lon, dtype=np.float64) + 180) / 360 - u0) / (u1 - u0) * N
    y = (0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0) * N
    return x, y


def crop(lon_a, lon_b, lat_a, lat_b, scale, city_adcode, out_name):
    x0, y0 = to_px(lon_a, lat_b)
    x1, y1 = to_px(lon_b, lat_a)
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    sub = mask[y0:y1, x0:x1]
    # 范围内 = 浅灰；范围外 = 深蓝
    rgb = np.zeros((sub.shape[0], sub.shape[1], 3), dtype=np.uint8)
    inside = sub <= 127
    rgb[inside] = (226, 224, 214)
    rgb[~inside] = (18, 48, 71)
    img = Image.fromarray(rgb, "RGB").resize(
        (int(sub.shape[1] * scale), int(sub.shape[0] * scale)), Image.NEAREST)
    dr = ImageDraw.Draw(img)
    full = json.load(open(os.path.join(CACHE, city_adcode + "_full.json"), encoding="utf-8"))
    names = []
    for ft in full["features"]:
        pr = ft.get("properties") or {}
        nm = pr.get("name", "?")
        geom = ft["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        cx, cy = [], []
        for poly in polys:
            ring = poly[0]
            lons = [p[0] for p in ring]
            lats = [p[1] for p in ring]
            xs, ys = to_px(lons, lats)
            pts = [((x - x0) * scale, (y - y0) * scale) for x, y in zip(xs, ys)]
            if len(pts) >= 3:
                dr.line(pts + [pts[0]], fill=(200, 30, 30), width=2)
                cx.extend(lons)
                cy.extend(lats)
        if cx:
            tx, ty = to_px(sum(cx) / len(cx), sum(cy) / len(cy))
            names.append((nm, (tx - x0) * scale, (ty - y0) * scale))
    for nm, tx, ty in names:
        dr.text((tx - 20, ty - 6), nm, fill=(0, 0, 0))
    p = os.path.join(OUT, out_name)
    img.save(p)
    print("saved", p, img.size, "mask px", (x1 - x0, y1 - y0))
    return names


print("上饶 counties:", sorted(crop(117.0, 119.3, 27.7, 29.8, 3.0, "361100", "r84_mask_shangrao.png")))
print("温州 counties:", sorted(crop(119.6, 121.4, 27.4, 28.9, 3.0, "330300", "r84_mask_wenzhou.png")))
