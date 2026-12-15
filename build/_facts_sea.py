# -*- coding: utf-8 -*-
"""海域场/底图水色判据的事实核对（只为决策，不改数据）。

1. elev.json 图幅范围
2. 沿经度取样：底图 RGB、着色器 wat 判据值、sea.png 的 R（海域标记）/G（浅蓝程度）
3. 长江南京段是否被算成「海域」（连通域是否把内陆河道带进来）
"""
import json
import os

import numpy as np
from PIL import Image

A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "assets")


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


def main():
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    print("elev bounds lon %.3f..%.3f  lat %.3f..%.3f" % (
        elev["lon_left"], elev["lon_right"], elev["lat_top"], elev["lat_bot"]))

    img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
    W, H = img.size
    a = np.asarray(img, dtype=np.uint8)
    print("atlas %dx%d" % (W, H))

    sea = Image.open(os.path.join(A, "sea.png")).convert("RGB")
    sw, sh = sea.size
    sd = np.asarray(sea, dtype=np.uint8)

    lon0, lon1 = elev["lon_left"], elev["lon_right"]
    lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
    u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
    v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
    v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)

    def at(lon, lat):
        u = ((lon + 180) / 360 - u0) / (u1 - u0)
        v = (0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0)
        ix = min(W - 1, max(0, int(u * W)))
        iy = min(H - 1, max(0, int(v * H)))
        r, g, b = [int(x) for x in a[iy, ix]]
        blue = (b - r) * 255
        wat = float(smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, b / 255.0))
        sx = min(sw - 1, max(0, int(u * sw)))
        sy = min(sh - 1, max(0, int(v * sh)))
        return r, g, b, round(wat, 3), int(sd[sy, sx, 0]), int(sd[sy, sx, 1])

    pts = []
    for lon in [120.9, 121.0, 121.1, 121.2, 121.3, 121.5, 122.0, 122.5, 123.0, 123.5, 124.0]:
        pts.append(("海 lat30.5", lon, 30.5))
    for lon in [121.6, 121.8, 122.0, 122.5, 123.0]:
        pts.append(("海 lat31.4", lon, 31.4))
    pts += [("长江南京段", 118.78, 32.06), ("长江南通段", 120.85, 32.0),
            ("太湖", 120.20, 31.22), ("内陆对照(南京城)", 118.80, 32.06)]

    print("\n%-14s %7s  %-16s %6s %5s %5s" % ("位置", "lon", "atlas RGB", "wat", "seaR", "seaG"))
    for tag, lon, lat in pts:
        r, g, b, wat, sr, sg = at(lon, lat)
        print("%-14s %7.2f  %-16s %6.3f %5d %5d" % (tag, lon, "%d,%d,%d" % (r, g, b), wat, sr, sg))

    # 底图海洋像素的总体判据：图幅最右侧 1/8 区域（水域为主）
    strip = a[:, int(W * 0.875):, :]
    sb = strip[:, :, 2].astype(np.int16) - strip[:, :, 0].astype(np.int16)
    wat_strip = smoothstep(6.0, 26.0, sb.astype(np.float32)) * smoothstep(
        0.50, 0.66, strip[:, :, 2].astype(np.float32) / 255.0)
    print("\n图幅最右 1/8 平均 RGB = %s   wat>0.5 占比 = %.3f" % (
        strip.reshape(-1, 3).mean(axis=0).round(1), float((wat_strip > 0.5).mean())))


if __name__ == "__main__":
    main()
