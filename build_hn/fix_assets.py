# -*- coding: utf-8 -*-
"""用本地缓存瓦片重建底图图集与高程网格，修正三处缺陷。

原 fetch_tiles.py 的问题：
  A. build_elevation() 采样时 v = 1 - (j+0.5)/grid_h → 网格第 0 行是「最南」，
     而 app.js 的 elevAtU 明确按「v=0 为北」采样 → 整个高程场南北镜像
     （黄山读成 16 m、洪泽湖读成 1568 m）。
  B. 底图与高程不是同一批瓦片：底图 x 841..862 / y 405..427，
     高程的 meta 却按 y0=403、x0=841.44 记录 → 两者地理范围差最多 0.77°(≈85 km)，
     底图被拉伸错位。
  C. lon_right 取最后一块瓦片的「左边界」而非右边界 → 少算 0.35°(≈35 km)。

本脚本：底图与高程统一用缓存里的同一批瓦片 x 841..862 / y 405..427，
        共同范围 = 瓦片真实边界，高程行序改为第 0 行 = 最北（与底图、app.js 一致）。
"""
import json
import math
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "build", "cache")
ASSETS = os.path.join(ROOT, "build", "assets")
Z = 10
OUT_W = 5632          # = 22 块瓦片原始像素宽度，不再缩小（文字清晰度的关键）
GRID_W = 420


def cache_range(kind):
    d = os.path.join(CACHE, "%s_z%d" % (kind, Z))
    xs, ys = set(), set()
    for fn in os.listdir(d):
        if fn.endswith(".png"):
            _, x, y = fn[:-4].split("_")
            xs.add(int(x))
            ys.add(int(y))
    if not xs:
        raise SystemExit("缓存为空：%s" % d)
    return min(xs), max(xs), min(ys), max(ys)


def lat_of_tile_top(y, z):
    """瓦片行 y 的上边界纬度（y 越小越靠北）。"""
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2.0 * y / (2 ** z)))))


def build_atlas(x0, x1, y0, y1):
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    W, H = cols * 256, rows * 256
    print("[atlas] mosaic %dx%d" % (W, H), flush=True)
    mosaic = Image.new("RGB", (W, H), (238, 236, 228))
    missing = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, "basemap_z%d" % Z, "%d_%d_%d.png" % (Z, x0 + ix, y0 + iy))
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:
                missing += 1
    print("[atlas] missing tiles: %d" % missing, flush=True)
    scale = OUT_W / float(W)
    small = mosaic.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
    path = os.path.join(ASSETS, "atlas.jpg")
    small.save(path, "JPEG", quality=82, optimize=True, progressive=True)
    print("[atlas] saved %s %s %.2f MB" % (path, small.size, os.path.getsize(path) / 1e6), flush=True)
    return small.size


def build_elevation(x0, x1, y0, y1, extent):
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    W, H = cols * 256, rows * 256
    print("[elev] mosaic %dx%d" % (W, H), flush=True)
    mosaic = Image.new("RGB", (W, H), (0, 0, 0))
    miss = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, "elev_z%d" % Z, "%d_%d_%d.png" % (Z, x0 + ix, y0 + iy))
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:
                miss += 1
    print("[elev] missing tiles: %d" % miss, flush=True)

    lon_left, lon_right, lat_top, lat_bot = extent
    grid_h = max(64, int(round(GRID_W * (lat_top - lat_bot) / (lon_right - lon_left))))
    out = bytearray()
    px = mosaic.load()
    for j in range(grid_h):
        # 第 0 行 = 最北（与底图图集、与 app.js 的 elevAtU 约定一致）
        v = (j + 0.5) / grid_h
        my = v * H
        iy = int(my // 256)
        fy = my - iy * 256
        for i in range(GRID_W):
            u = (i + 0.5) / GRID_W
            mx = u * W
            ix = int(mx // 256)
            fx = mx - ix * 256
            x00 = int(fx)
            y00 = int(fy)
            x01 = min(x00 + 1, 255)
            y01 = min(y00 + 1, 255)
            r, g, b = px[ix * 256 + x00, iy * 256 + y00]
            h = r * 256 + g + b / 256.0 - 32768.0
            out.append(max(0, min(255, int(h / 16))))
    import base64
    b64 = base64.b64encode(bytes(out)).decode()
    meta = {"grid_w": GRID_W, "grid_h": grid_h, "scale": 16.0,
            "lat_top": lat_top, "lat_bot": lat_bot,
            "lon_left": lon_left, "lon_right": lon_right,
            "data": b64}
    path = os.path.join(ASSETS, "elev.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    print("[elev] saved %s grid=%dx%d %.2f MB" % (path, GRID_W, grid_h,
                                                 os.path.getsize(path) / 1e6), flush=True)
    return meta


def main():
    bx0, bx1, by0, by1 = cache_range("basemap")
    ex0, ex1, ey0, ey1 = cache_range("elev")
    print("basemap tiles x %d..%d y %d..%d" % (bx0, bx1, by0, by1), flush=True)
    print("elev    tiles x %d..%d y %d..%d" % (ex0, ex1, ey0, ey1), flush=True)
    x0, x1 = min(bx0, ex0), max(bx1, ex1)
    y0, y1 = min(by0, ey0), max(by1, ey1)
    n = 2 ** Z
    lon_left = x0 / float(n) * 360 - 180
    lon_right = (x1 + 1) / float(n) * 360 - 180
    lat_top = lat_of_tile_top(y0, Z)
    lat_bot = lat_of_tile_top(y1 + 1, Z)
    extent = (lon_left, lon_right, lat_top, lat_bot)
    print("common extent: lon %.4f..%.4f  lat %.4f..%.4f" % extent, flush=True)

    size = build_atlas(x0, x1, y0, y1)
    meta = build_elevation(x0, x1, y0, y1, extent)

    ameta = {"z": Z, "x_min": x0, "x_max": x1, "y_min": y0, "y_max": y1,
             "width": size[0], "height": size[1],
             "bbox": {"lon_min": lon_left, "lon_max": lon_right,
                      "lat_min": lat_bot, "lat_max": lat_top}}
    with open(os.path.join(ASSETS, "atlas.json"), "w", encoding="utf-8") as f:
        json.dump(ameta, f, ensure_ascii=False, indent=2)
    print("done. elev extent:", meta["lon_left"], meta["lon_right"], meta["lat_top"], meta["lat_bot"])


if __name__ == "__main__":
    main()
