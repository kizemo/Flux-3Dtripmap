# -*- coding: utf-8 -*-
"""N17/N18：局部高细节底图（全国图内 detail-map 叠加资产：香港 / 澳门 / 台湾）。

为香港 / 澳门（z14）与台湾（z11）视图生成高 zoom 矢量渲染底图（无路无字，与 atlas_clean 同配色），
覆盖各自 bbox。运行时切到该视图时作为 detail 纹理叠加到全局底图上，
解决「全国概览底图 3072×2304，港澳仅占约 25×20 px，推近发糊」的问题。

数据源：build_cn/cache/hkmo_tw/*.pbf（N16/N17 抓取的 z14 港澳瓦片 + N18 抓取的 z11 台湾瓦片，
© OSM/ODbL，不入库）。生成前先跑 fetch_hkmo_detail_tiles.py 补齐缺失瓦片。
输出：
  regions/cn/assets/hk_detail.json / mo_detail.json / tw_detail.json
  {bbox:[lon_min,lat_min,lon_max,lat_max], width, height, png:dataURL}
  由 build.py 注入 __DETAILS，运行时按视图 bbox 的 UV 范围采样。

N18 修正：ll2pixel 的 y 改用墨卡托（mercY）线性插值，与运行时 uDetailRect / vUv 的墨卡托口径
严格一致（旧版按线性纬度，0.42° 的港澳误差亚像素，但台湾 3.5° 纬度跨度会产生数像素偏移）。

用法：python -X utf8 build_cn/make_cn_hk_detail.py [hk|mo|tw ...]
"""
import base64
import io
import json
import math
import os
import sys
from collections import Counter

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "hkmo_tw")
sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402

# 与 make_cleanbase.py 完全一致的配色
LAND = (242, 239, 233)
WATER = (170, 211, 223)
LANDCOVER = {"wood": (200, 216, 171), "grass": (211, 226, 187), "sand": (241, 231, 193),
             "farmland": (224, 231, 201), "wetland": (214, 228, 210), "rock": (228, 224, 216)}
LANDUSE = {"residential": (226, 225, 224), "commercial": (242, 218, 217), "industrial": (235, 219, 232),
           "retail": (242, 218, 217), "park": (213, 232, 198), "theme_park": (213, 232, 198)}
PARK = (213, 232, 198)
DRAW_ORDER = ["landcover", "landuse", "park", "water", "waterway"]
EXTENT = 4096

# 目标 bbox（留一点余量，覆盖视图范围）；分辨率按 bbox 宽高比定
AREAS = {
    "hk": {"bbox": [113.80, 22.11, 114.48, 22.60], "width": 1024, "z": 14},
    "mo": {"bbox": [113.52, 22.10, 113.62, 22.23], "width": 640, "z": 14},
    # N18：台湾（含澎湖）bbox 2.75°×3.5°，z11 原生 0.000686°/px 细于 2048 px 输出（0.00134°/px）
    "tw": {"bbox": [119.35, 21.85, 122.10, 25.35], "width": 2048, "z": 11},
}


def log(*a):
    print(*a, flush=True)


def tile_xy(lon, lat, z):
    n = 2.0 ** z
    x = int((lon + 180) / 360 * n)
    lr = math.radians(lat)
    y = int((1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n)
    return x, y


def mercY(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def ll2pixel(lon, lat, bbox, W, H):
    """经纬度 → 图集像素（x 向右，y 向下）。y 用墨卡托，与运行时 vUv 同口径（N18 修正）。"""
    lo0, la0, lo1, la1 = bbox
    x = (lon - lo0) / (lo1 - lo0) * W
    y = (mercY(la1) - mercY(lat)) / (mercY(la1) - mercY(la0)) * H
    return x, y


def render_area(cfg):
    bbox = cfg["bbox"]
    W = cfg["width"]
    lo0, la0, lo1, la1 = bbox
    # 按墨卡托高度定 H
    H = int(round(W * (mercY(la1) - mercY(la0)) / math.radians(lo1 - lo0)))
    H = max(H, 64)
    img = np.empty((H, W, 3), np.uint8)
    img[:] = LAND

    z = cfg.get("z", 14)
    x0, y0 = tile_xy(lo0, la1, z)
    x1, y1 = tile_xy(lo1, la0, z)
    tiles = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    log("  z%d tiles:" % z, len(tiles), "W×H:", W, H)

    from PIL import ImageDraw
    pil = Image.fromarray(img)
    draw = ImageDraw.Draw(pil)
    stat = Counter()
    missing = 0
    for tx, ty in tiles:
        p = os.path.join(CACHE, "z%d_%d_%d.pbf" % (z, tx, ty))
        if not os.path.exists(p):
            missing += 1
            continue
        try:
            layers = mvt.decode_tile(open(p, "rb").read())
        except Exception:
            continue
        for name in DRAW_ORDER:
            L = layers.get(name)
            if not L: continue
            ext = L.get("extent") or EXTENT
            for f in L["features"]:
                cls = f["tags"].get("class") or ""
                if name == "water": color = WATER
                elif name == "waterway": color = WATER
                elif name == "park": color = PARK
                elif name == "landcover":
                    if cls not in LANDCOVER: continue
                    color = LANDCOVER[cls]
                else:
                    if cls not in LANDUSE: continue
                    color = LANDUSE[cls]
                for part in f["parts"]:
                    if name == "waterway":
                        if len(part) < 2: continue
                        pts = [ll2pixel((tx + px/ext)/2**z*360-180,
                                        math.degrees(math.atan(math.sinh(math.pi*(1-2*(ty+py/ext)/2**z)))),
                                        bbox, W, H) for px, py in part]
                        draw.line(pts, fill=color, width=2)
                    else:
                        if len(part) < 3: continue
                        pts = [ll2pixel((tx + px/ext)/2**z*360-180,
                                        math.degrees(math.atan(math.sinh(math.pi*(1-2*(ty+py/ext)/2**z)))),
                                        bbox, W, H) for px, py in part]
                        draw.polygon(pts, fill=color)
                    stat[name] += 1
    log("  draw stat:", dict(stat), "missing tiles:", missing)
    if missing:
        log("  !! 缺 %d 块瓦片：先跑 build_cn/fetch_hkmo_detail_tiles.py 补齐再生成" % missing)
    return pil, W, H


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("-")]
    for key, cfg in AREAS.items():
        if only and key not in only:
            continue
        log("rendering", key, "bbox", cfg["bbox"], "z", cfg.get("z", 14))
        pil, W, H = render_area(cfg)
        buf = io.BytesIO()
        pil.save(buf, format="PNG", optimize=True)
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        out = {"bbox": cfg["bbox"], "width": W, "height": H,
               "png": "data:image/png;base64," + data}
        path = os.path.join(A, "%s_detail.json" % key)
        json.dump(out, open(path, "w", encoding="utf-8"), separators=(",", ":"))
        log("  DONE", path, os.path.getsize(path), "B")


if __name__ == "__main__":
    main()
