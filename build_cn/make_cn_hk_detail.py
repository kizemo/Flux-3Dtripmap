# -*- coding: utf-8 -*-
"""N17：港澳局部高细节底图（全国图内 detail-map 叠加资产）。

为香港 / 澳门视图生成高 zoom（z14）矢量渲染底图（无路无字，与 atlas_clean 同配色），
覆盖各自 bbox。运行时切到该视图时作为 detail 纹理叠加到全局底图上，
解决「全国概览底图 3072×2304，港澳仅占约 25×20 px，推近发糊」的问题。

数据源：build_cn/cache/hkmo_tw/*.pbf（N16 抓取的 z14 瓦片，© OSM/ODbL，不入库）。
输出：
  regions/cn/assets/hk_detail.json / mo_detail.json
  {bbox:[lon_min,lat_min,lon_max,lat_max], width, height, png:dataURL}
  由 build.py 注入 __DETAILS，运行时按视图 bbox 的 UV 范围采样。

用法：python -X utf8 build_cn/make_cn_hk_detail.py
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
    "hk": {"bbox": [113.80, 22.16, 114.44, 22.58], "width": 1024},
    "mo": {"bbox": [113.52, 22.10, 113.62, 22.23], "width": 640},
}


def log(*a):
    print(*a, flush=True)


def tile_xy(lon, lat, z):
    n = 2.0 ** z
    x = int((lon + 180) / 360 * n)
    lr = math.radians(lat)
    y = int((1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n)
    return x, y


def ll2pixel(lon, lat, bbox, W, H):
    """经纬度 → 图集像素（x 向右，y 向下）。"""
    lo0, la0, lo1, la1 = bbox
    x = (lon - lo0) / (lo1 - lo0) * W
    y = (la1 - lat) / (la1 - la0) * H
    return x, y


def render_area(cfg):
    bbox = cfg["bbox"]
    W = cfg["width"]
    lo0, la0, lo1, la1 = bbox
    # 按墨卡托高度定 H
    def mercY(lat):
        return math.log(math.tan(math.pi/4 + math.radians(lat)/2))
    H = int(round(W * (mercY(la1) - mercY(la0)) / math.radians(lo1 - lo0)))
    H = max(H, 64)
    img = np.empty((H, W, 3), np.uint8)
    img[:] = LAND

    z = 14
    x0, y0 = tile_xy(lo0, la1, z)
    x1, y1 = tile_xy(lo1, la0, z)
    tiles = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    log("  z14 tiles:", len(tiles), "W×H:", W, H)

    from PIL import ImageDraw
    pil = Image.fromarray(img)
    draw = ImageDraw.Draw(pil)
    stat = Counter()
    for tx, ty in tiles:
        p = os.path.join(CACHE, "z%d_%d_%d.pbf" % (z, tx, ty))
        if not os.path.exists(p):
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
    log("  draw stat:", dict(stat))
    return pil, W, H


def main():
    for key, cfg in AREAS.items():
        log("rendering", key, "bbox", cfg["bbox"])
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
