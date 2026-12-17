# -*- coding: utf-8 -*-
"""门禁 r86：遮罩区里只允许「海岛」与「海岛 ↔ 大陆 / 海岛 ↔ 海岛的跨海公路」。

独立于 make_sea.py 重新从资产推导，不复用它的中间变量：
  vis      = mask.png <= 127          底图可见
  roadvis  = roadmask.png <= 127      道路层可见
  rescue   = rescue.png > 127         圈外被救援出来的陆地（唯一合法的圈外可见陆地来源）

判据：
  ① 救援带里没有大陆延伸：任何 rescue 像素都不属于「全分辨率陆地的最大连通块」。
  ② 道路救援段两端都接可见陆地、且不碰被遮罩陆地。
  ③ 温州南部（lon 120.0–121.0 / lat 27.30–27.95）遮罩区内：救援道路 0 px、大陆延伸 0 px。
运行：python build/_gate_r86_south.py
"""
import base64
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")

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
N = mask.shape[0]
vis = mask <= 127
roadvis = roadmask <= 127

img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
W, H = img.size
a = np.asarray(img, dtype=np.uint8)
r = a[:, :, 0].astype(np.int16)
b = a[:, :, 2].astype(np.int16)
blue = (b - r).astype(np.float32)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


water = (smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)) > 0.5
del a, r, b, blue
land_n = np.asarray(Image.fromarray(((~water) * 255).astype(np.uint8))
                    .resize((N, N), Image.BILINEAR)) > 127

# ---- ① 大陆 = 全分辨率陆地上「桥接窄水道后」的最大连通块（与 make_sea.py 同口径，独立重算）----
BRIDGE_PX, MAIN_MIN_PX = 10, 150000
land_full = ~water
bridge = land_full | (ndimage.distance_transform_edt(water) <= BRIDGE_PX)
lab_l, n_l = ndimage.label(bridge)
main_mask = np.zeros(n_l + 1, dtype=bool)
if n_l > 0:
    sizes_l = np.bincount(lab_l.ravel())[1:]
    main_mask[1:] = sizes_l > MAIN_MIN_PX
    main_mask[1 + int(np.argmax(sizes_l))] = True
main_full = land_full & main_mask[lab_l]
del lab_l, bridge, main_mask, land_full
main_up = np.asarray(Image.fromarray((main_full * 255).astype(np.uint8))
                     .resize((N, N), Image.BILINEAR)) > 127
mainland_rescue = rescue & main_up
del main_full

# ---- 道路栅格 ----
rj = json.load(open(os.path.join(A, "roads.json"), encoding="utf-8"))
raw = base64.b64decode(rj["data"])
q = float(rj["meta"].get("quant", 10000))
rimg = Image.new("L", (N, N), 0)
dr = ImageDraw.Draw(rimg)
p, nb = 0, len(raw)
while p + 12 <= nb:
    ci, cnt = struct.unpack_from("<HH", raw, p)
    qx, qy = struct.unpack_from("<ii", raw, p + 4)
    p += 12
    lons, lats = [qx / q], [qy / q]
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
    xs = np.clip(((np.asarray(lons) + 180.0) / 360.0 - u0) / (u1 - u0) * N, 0, N - 1)
    ys = np.clip((0.5 - merc_y(np.asarray(lats)) / (2 * np.pi) - v0) / (v1 - v0) * N, 0, N - 1)
    dr.line(list(zip(xs.tolist(), ys.tolist())), fill=255, width=1)
roadpx = np.asarray(rimg, dtype=np.uint8) > 127
rescued = roadpx & roadvis & ~vis

# ---- ② 道路救援段逐段复核 ----
vis_land = vis & land_n
hid_land = (~vis) & land_n
st3 = np.ones((3, 3), dtype=bool)
lab_r, n_r = ndimage.label(rescued, structure=st3)
bad_hidden, bad_single, ok = [], [], 0
for i, sl in enumerate(ndimage.find_objects(lab_r), start=1):
    if sl is None:
        continue
    ys, xs = sl
    y0, y1 = max(0, ys.start - 3), min(N, ys.stop + 3)
    x0, x1 = max(0, xs.start - 3), min(N, xs.stop + 3)
    m = lab_r[y0:y1, x0:x1] == i
    ring = ndimage.binary_dilation(m, structure=st3, iterations=2) & ~m
    box = (round(float((x0 / N * (u1 - u0) + u0) * 360 - 180), 3),
           round(float((x1 / N * (u1 - u0) + u0) * 360 - 180), 3))
    if (ring & hid_land[y0:y1, x0:x1]).any():
        bad_hidden.append(box)
        continue
    _, nv = ndimage.label(ring & vis_land[y0:y1, x0:x1], structure=st3)
    if nv >= 2:
        ok += 1
    else:
        bad_single.append(box)
del lab_r

# ---- ③ 温州南部 ----
def lon2px(lon):
    return int(round(((lon + 180) / 360 - u0) / (u1 - u0) * N))


def lat2px(lat):
    return int(round((0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0) * N))


wx0, wx1 = lon2px(120.0), lon2px(121.0)
wy0, wy1 = lat2px(27.95), min(N, lat2px(27.30))
south_rescued = int(rescued[wy0:wy1, wx0:wx1].sum())
south_mainland = int(mainland_rescue[wy0:wy1, wx0:wx1].sum())

# ---- ④ 独立判据：救援带里的可见陆地组件，外圈一圈不得碰到被遮罩陆地 ----
# （不依赖任何「大陆」定义；只要有一块被救援出来的陆地贴着被遮罩的陆地，它就是飞地。）
lab_e, n_e = ndimage.label(rescue & land_n, structure=st3)
bad_encl = []
touch_hidden_island = 0
hid_main = hid_land & main_up
for i, sl in enumerate(ndimage.find_objects(lab_e), start=1):
    if sl is None:
        continue
    ys, xs = sl
    y0, y1 = max(0, ys.start - 3), min(N, ys.stop + 3)
    x0, x1 = max(0, xs.start - 3), min(N, xs.stop + 3)
    m = lab_e[y0:y1, x0:x1] == i
    cnt = int(m.sum())
    if cnt < 200:
        continue
    ring = ndimage.binary_dilation(m, structure=st3, iterations=3) & ~m
    if (ring & hid_main[y0:y1, x0:x1]).any():
        bad_encl.append((cnt,
                         round(float((x0 / N * (u1 - u0) + u0) * 360 - 180), 3),
                         round(float((x1 / N * (u1 - u0) + u0) * 360 - 180), 3)))
    elif (ring & hid_land[y0:y1, x0:x1]).any():
        touch_hidden_island += 1
del lab_e
bad_encl.sort(reverse=True)

checks = [
    ("① 救援带里没有大陆延伸（圈外可见陆地全是海岛）",
     int(mainland_rescue.sum()) == 0,
     "rescue px %d  其中属大陆连通块 %d" % (int(rescue.sum()), int(mainland_rescue.sum()))),
    ("② 道路救援段两端都接可见陆地、且不碰被遮罩陆地",
     not bad_hidden and not bad_single,
     "段数 %d  合规 %d  通向被遮陆地 %d %s  单端/悬空 %d %s"
     % (n_r, ok, len(bad_hidden), bad_hidden[:5], len(bad_single), bad_single[:5])),
    ("③ 温州南部遮罩区：救援道路 0 px、大陆延伸 0 px",
     south_rescued == 0 and south_mainland == 0,
     "救援道路 %d px  大陆延伸 %d px" % (south_rescued, south_mainland)),
    ("④ 救援带陆地组件外圈不碰被遮罩的大陆（独立判据，不依赖 make_sea 的中间量）",
     not bad_encl,
     "救援带陆地组件(>=200px) %d  贴被遮大陆的飞地 %d %s  （贴被遮海岛、不算飞地 %d）"
     % (n_e, len(bad_encl), bad_encl[:5], touch_hidden_island)),
]

fails = 0
lines = ["=== _gate_r86_south ===",
         "extent lon %.3f..%.3f lat %.3f..%.3f" % (lon0, lon1, lat_bot, lat_top),
         "rescue px %d  road rescued px %d" % (int(rescue.sum()), int(rescued.sum()))]
for name, okk, info in checks:
    lines.append("%s: %s :: %s" % ("PASS" if okk else "FAIL", name, info))
    fails += 0 if okk else 1
lines.append("CHECKS=%d FAILS=%d" % (len(checks), fails))
txt = "\n".join(lines)
os.makedirs(os.path.join(ROOT, "build", "logs"), exist_ok=True)
open(os.path.join(ROOT, "build", "logs", "gate_r86_south.log"), "w", encoding="utf-8").write(txt + "\n")
print(txt)
sys.exit(1 if fails else 0)
