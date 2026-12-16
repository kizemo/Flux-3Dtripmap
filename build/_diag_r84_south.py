# -*- coding: utf-8 -*-
"""诊断 2：温州片区可见区的南界到底在哪（是图幅底边、海岸救援带外沿，还是县域边界）。"""
import json
import os

import numpy as np
from PIL import Image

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
rescue = np.asarray(Image.open(os.path.join(A, "rescue.png")).convert("L"))
N = mask.shape[0]
inside = mask <= 127
print("mask N", N, "rescue px", int((rescue > 127).sum()))

# 逐列找「最南的可见像素」纬度
def px2lon(x):
    return (x / N * (u1 - u0) + u0) * 360 - 180


def px2lat(y):
    v = y / N * (v1 - v0) + v0
    return (np.pi / 4 - np.arctan(np.exp(v * 2 * np.pi))) * 360 / np.pi


def lon2px(lon):
    return int(round(((lon + 180) / 360 - u0) / (u1 - u0) * N))


print("\n== 温州片区：各经度上可见区最南纬度 ==")
for lon in np.arange(119.6, 121.3, 0.1):
    x = lon2px(lon)
    col = inside[:, x]
    ys = np.nonzero(col)[0]
    if len(ys) == 0:
        print("lon %.2f  无可见像素" % lon)
        continue
    y_south = ys.max()
    rcol = rescue[:, x] > 127
    print("lon %.2f  最南可见 lat %.4f  (行 %d / %d)  该列最南像素是否救援带: %s"
          % (lon, px2lat(y_south), y_south, N - 1, bool(rcol[y_south])))

print("\n图幅底边 lat_bot = %.4f  遮罩最后一行可见像素数 = %d" % (lat_bot, int(inside[-1, :].sum())))
for row in (N - 1, N - 17, N - 40, N - 100, N - 200, N - 400):
    print("  row %5d (lat %.4f) 可见像素 %d" % (row, px2lat(row), int(inside[row, :].sum())))

print("\n== 上饶片区：缺口内可见性 ==")
for nm, lon, lat in (("信州区", 117.97, 28.43), ("横峰县", 117.60, 28.41),
                     ("广信区", 117.94, 28.30), ("铅山县", 117.71, 28.16),
                     ("广丰区", 118.19, 28.44), ("弋阳县", 117.43, 28.40),
                     ("玉山县", 118.24, 28.68), ("德兴市", 117.58, 28.94),
                     ("婺源县", 117.86, 29.25)):
    x = lon2px(lon)
    y = int(round((0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0) * N))
    print("%-6s lon %.2f lat %.2f  inside=%s  rescue=%s"
          % (nm, lon, lat, bool(inside[y, x]), bool(rescue[y, x] > 127)))
