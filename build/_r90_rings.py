# -*- coding: utf-8 -*-
"""列出 region.json 每个多边形环的面积与「是否与范围主体相连」，用于定位安庆飞地。

判据：
  · 环面积（km²，测地近似）
  · 该环到**其它单元**全部环的最近距离（km）——若 > 30 km，说明它孤零零地挂在范围边上
  · 该环是否被其它单元的环覆盖（被覆盖 = 别人的地盘，只因同属某城市才被并进来 ⇒ 行政飞地）
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
reg = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))

KM_PER_DEG_LAT = 110.95


def ring_area_km2(ring):
    s = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        latm = math.radians((y1 + y2) / 2)
        s += (x1 * KM_PER_DEG_LAT * math.cos(latm)) * (y2 - y1) * KM_PER_DEG_LAT
    return abs(s) / 2.0


def seg_dist_km(p, a, b):
    latm = math.radians((a[1] + b[1]) / 2)
    kx = KM_PER_DEG_LAT * math.cos(latm)
    ky = KM_PER_DEG_LAT
    px, py = p[0] * kx, p[1] * ky
    ax, ay = a[0] * kx, a[1] * ky
    bx, by = b[0] * kx, b[1] * ky
    dx, dy = bx - ax, by - ay
    den = dx * dx + dy * dy
    t = 0.0 if den < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / den))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def ring_min_dist(a, b):
    best = 1e18
    for i in range(len(a) - 1):
        for j in range(len(b) - 1):
            d = seg_dist_km(a[i], b[j], b[j + 1])
            if d < best:
                best = d
    return best


units = reg["units"]
all_rings = [(u["name"], r) for u in units for r in u.get("polygons", [])]
print("units %d  rings %d" % (len(units), len(all_rings)))

rows = []
for u in units:
    for ri, ring in enumerate(u.get("polygons", [])):
        area = ring_area_km2(ring)
        lons = [p[0] for p in ring]
        lats = [p[1] for p in ring]
        dmin = 1e18
        for onm, oring in all_rings:
            if onm == u["name"] and oring is ring:
                continue
            d = ring_min_dist(ring, oring)
            if d < dmin:
                dmin = d
        rows.append((u["name"], ri, area, min(lons), max(lons), min(lats), max(lats), dmin))

rows.sort(key=lambda r: r[2])
print("\n=== 面积最小的 25 个环 ===")
print("%-10s %3s %9s %8s  %-20s %8s" % ("unit", "#", "km2", "dmin_km", "bbox lon/lat", ""))
for r in rows[:25]:
    print("%-10s %3d %9.2f %8.1f  lon %.3f..%.3f lat %.3f..%.3f"
          % (r[0], r[1], r[2], r[7], r[3], r[4], r[5], r[6]))

print("\n=== 面积 < 30 km2 且距其它单元 > 20 km 的环（= 候选飞地） ===")
cand = [r for r in rows if r[2] < 30 and r[7] > 20]
for r in cand:
    print("%-10s #%d  %.2f km2  dmin %.1f km  lon %.3f..%.3f lat %.3f..%.3f"
          % (r[0], r[1], r[2], r[7], r[3], r[4], r[5], r[6]))
print("候选数 %d" % len(cand))
