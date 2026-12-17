# -*- coding: utf-8 -*-
"""诊断 r86：温州南部遮罩区里的「飞地」与「公路」到底由哪一段逻辑放出来。

输出：
  build/_shots/r86_south.png   放大图（底图 + 遮罩 + 道路可见性）
  build/_shots/r86_south.json  组件清单（道路救援段 / 圈外可见陆地）

口径：
  vis      = mask.png <= 127            底图可见（范围内 ∪ 救援带 ∪ 界内飞地）
  roadvis  = roadmask.png <= 127        道路层可见
  道路救援段 = 道路栅格 ∧ roadvis ∧ ¬vis  —— 只被 roadmask 放出来的那部分
  圈外可见陆地 = vis ∧ ¬行政区并集（用 rescue.png / hole.png 近似）
"""
import base64
import json
import os
import struct

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
OUT = os.path.join(ROOT, "build", "_shots")
os.makedirs(OUT, exist_ok=True)

elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
lon0, lon1 = elev["lon_left"], elev["lon_right"]
lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + np.asarray(lat, dtype=np.float64) * np.pi / 360))


u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)

mask = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L"))
roadmask = np.asarray(Image.open(os.path.join(A, "roadmask.png")).convert("L"))
rescue = np.asarray(Image.open(os.path.join(A, "rescue.png")).convert("L")) > 127
hole = np.asarray(Image.open(os.path.join(A, "hole.png")).convert("L")) > 127
N = mask.shape[0]
vis = mask <= 127
roadvis = roadmask <= 127
print("mask %s  vis frac %.4f  roadvis frac %.4f" % (mask.shape, vis.mean(), roadvis.mean()))

# 全分辨率水面判据（与 make_sea.py 一致）
img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
W, H = img.size
a = np.asarray(img, dtype=np.uint8)
r = a[:, :, 0].astype(np.int16)
b = a[:, :, 2].astype(np.int16)
blue = (b - r).astype(np.float32)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


wat = smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)
water = wat > 0.5
land_up = np.asarray(Image.fromarray(((~water) * 255).astype(np.uint8))
                     .resize((N, N), Image.BILINEAR)) > 127
del a, r, b, blue, wat

# 道路栅格（与 make_sea.py 的解析完全一致）
rj = json.load(open(os.path.join(A, "roads.json"), encoding="utf-8"))
raw = base64.b64decode(rj["data"])
q = float(rj["meta"].get("quant", 10000))
rimg = Image.new("L", (N, N), 0)
dr = ImageDraw.Draw(rimg)
p = 0
nb = len(raw)
n_poly = 0
while p + 12 <= nb:
    ci, cnt = struct.unpack_from("<HH", raw, p)
    qx, qy = struct.unpack_from("<ii", raw, p + 4)
    p += 12
    lons = [qx / q]
    lats = [qy / q]
    for _ in range(1, cnt):
        if p + 4 > nb:
            break
        dx, dy = struct.unpack_from("<hh", raw, p)
        p += 4
        qx += dx
        qy += dy
        lons.append(qx / q)
        lats.append(qy / q)
    if len(lons) < 2:
        continue
    xs = ((np.asarray(lons) + 180.0) / 360.0 - u0) / (u1 - u0) * N
    ys = (0.5 - merc_y(np.asarray(lats)) / (2 * np.pi) - v0) / (v1 - v0) * N
    xs = np.clip(xs, 0, N - 1)
    ys = np.clip(ys, 0, N - 1)
    dr.line(list(zip(xs.tolist(), ys.tolist())), fill=255, width=1)
    n_poly += 1
roadpx = np.asarray(rimg, dtype=np.uint8) > 127
print("roads polylines %d  raster px %d" % (n_poly, int(roadpx.sum())))

road_rescued = roadpx & roadvis & ~vis
road_cut = roadpx & vis & ~roadvis
print("road px: visible-in-mask %d  rescued-by-roadmask %d  cut-by-roadmask %d"
      % (int((roadpx & vis & roadvis).sum()), int(road_rescued.sum()), int(road_cut.sum())))


def px2lon(x):
    return (x / N * (u1 - u0) + u0) * 360 - 180


def px2lat(y):
    v = y / N * (v1 - v0) + v0
    merc = (0.5 - v) * 2 * np.pi
    return (2 * np.arctan(np.exp(merc)) - np.pi / 2) * 180 / np.pi


def lon2px(lon):
    return int(round(((lon + 180) / 360 - u0) / (u1 - u0) * N))


def lat2px(lat):
    return int(round((0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0) * N))


# ---------- 组件：道路救援段 ----------
def components(binary, min_px=1):
    lab, n = ndimage.label(binary, structure=np.ones((3, 3), dtype=np.int32))
    out = []
    for i in range(1, n + 1):
        m = lab == i
        cnt = int(m.sum())
        if cnt < min_px:
            continue
        ys, xs = np.nonzero(m)
        out.append({
            "px": cnt,
            "lon": [round(float(px2lon(xs.min())), 3), round(float(px2lon(xs.max())), 3)],
            "lat": [round(float(px2lat(ys.max())), 3), round(float(px2lat(ys.min())), 3)],
            "mask": m,
        })
    out.sort(key=lambda c: -c["px"])
    return out


comps = components(road_rescued, min_px=20)
print("\n== 道路救援段（只被 roadmask 放出来）组件 %d ==" % len(comps))
rep = []
for c in comps:
    m = c["mask"]
    grow = ndimage.binary_dilation(m, iterations=3)
    ring = grow & ~m
    # 端点接触的陆地是否可见
    touch_vis_land = int((ring & vis & land_up).sum())
    touch_hidden_land = int((ring & ~vis & land_up).sum())
    touch_water = int((ring & ~land_up).sum())
    rep.append({"px": c["px"], "lon": c["lon"], "lat": c["lat"],
                "touchVisLand": touch_vis_land, "touchHiddenLand": touch_hidden_land,
                "touchWater": touch_water})
    print("  px %5d  lon %s  lat %s  接可见陆地 %d  接被遮陆地 %d  接水面 %d"
          % (c["px"], c["lon"], c["lat"], touch_vis_land, touch_hidden_land, touch_water))

# ---------- 组件：圈外可见陆地（救援带 / 界内飞地） ----------
encl = vis & (rescue | hole) & land_up
ec = components(encl, min_px=200)
print("\n== 圈外可见陆地组件 %d（救援带 %d px / 界内飞地 %d px）=="
      % (len(ec), int((rescue & land_up).sum()), int((hole & land_up).sum())))
erep = []
for c in ec[:60]:
    m = c["mask"]
    grow = ndimage.binary_dilation(m, iterations=3)
    ring = grow & ~m
    hidden_land = int((ring & ~vis & land_up).sum())      # 与被遮罩的陆地相连 ⇒ 大陆延伸，不是海岛
    water_ring = int((ring & ~land_up).sum())
    inrange = int((ring & vis & ~rescue & ~hole).sum())
    kind = "大陆延伸(飞地)" if hidden_land > 0 else ("海岛" if water_ring > 0 else "其他")
    erep.append({"px": c["px"], "lon": c["lon"], "lat": c["lat"],
                 "hiddenLand": hidden_land, "water": water_ring, "inRange": inrange, "kind": kind})
    print("  px %6d  lon %s  lat %s  接被遮陆地 %5d  接水面 %5d  接范围内 %5d  → %s"
          % (c["px"], c["lon"], c["lat"], hidden_land, water_ring, inrange, kind))

# ---------- 出图：温州南部 ----------
LON_A, LON_B, LAT_A, LAT_B = 119.9, 121.9, 26.9, 28.6
x0, x1 = max(0, lon2px(LON_A)), min(N, lon2px(LON_B))
y0, y1 = max(0, lat2px(LAT_B)), min(N, lat2px(LAT_A))
print("extent lon %.3f..%.3f  lat %.3f..%.3f ; crop x %d..%d  y %d..%d"
      % (lon0, lon1, lat_bot, lat_top, x0, x1, y0, y1))
sub = (slice(y0, y1), slice(x0, x1))
scale = 3
rgb = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.uint8)
base = np.asarray(Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
                  .resize((N, N), Image.BILINEAR))
rgb[:, :] = base[sub]
rgb[~vis[sub]] = (18, 48, 71)
rgb[(rescue[sub]) & land_up[sub]] = (245, 190, 90)
rgb[(hole[sub]) & land_up[sub]] = (200, 120, 220)
rgb[roadpx[sub] & vis[sub] & roadvis[sub]] = (220, 30, 30)
rgb[road_rescued[sub]] = (255, 0, 255)
rgb[road_cut[sub]] = (60, 60, 60)
im = Image.fromarray(rgb, "RGB").resize(((x1 - x0) * scale, (y1 - y0) * scale), Image.NEAREST)
im.save(os.path.join(OUT, "r86_south.png"))
print("\nsaved", os.path.join(OUT, "r86_south.png"), im.size)

json.dump({"roadRescued": rep, "enclaves": erep},
          open(os.path.join(OUT, "r86_south.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("saved", os.path.join(OUT, "r86_south.json"))
