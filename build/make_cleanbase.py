"""生成「无路、无字」的干净底图图集 regions/sh/assets/atlas_clean.jpg。

为什么不再用抹除方案（2026-12-13e）：
  旧做法是在 OSM 栅格底图上按公路矢量几何「抹掉」四级公路（atlas_noroads.jpg），
  抹除 = 掩膜 + 归一化卷积填充 ⇒ 关掉公路网后图上残留一条条模糊的抹痕；
  压在公路走廊上的地名也被抹得残缺不全；而栅格里烘焙的路名 / 地名放大后本身就糊。
  卫星模式同理（atlas_sat_noroads.jpg）。

现在改为：底图完全由矢量数据重新渲染，只画
    水体（water 面）/ 水道（waterway 线）/ 地表覆盖（landcover）/ 土地利用（landuse）/ 公园（park）
  **不画任何道路、不画任何文字、不画行政边界线**。
  公路 ⇒ 运行时矢量图层（屏幕空间等宽 ribbon，清晰可开关）；
  地名 / 路名 ⇒ Canvas 文本图层（可单独开关）。
  于是「关掉公路网」不再需要任何抹除，图上本来就没有路；也不会再有被抹残的地名。

数据源：build/cache/mvt/*.pbf（OpenFreeMap / OpenMapTiles schema，z10，与 atlas.json 同网格）。
用法：python build\\make_cleanbase.py
"""
import json
import os
import sys
import time
from collections import Counter

import cv2
import numpy as np
from PIL import Image

B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
CACHE_MVT = os.path.join(B, "cache", "mvt")

sys.path.insert(0, B)
import mvt  # noqa: E402

# ---------------------------------------------------------------- 配色（RGB）
# 全部取「OSM Carto 系的浅色」，亮度都高于 190：底图里不存在任何深色像素，
# 因此「底图不含文字 / 不含道路描边」可以用「最暗像素亮度」这条资产级判据直接断言。
LAND = (242, 239, 233)          # #f2efe9 陆地底色
WATER = (170, 211, 223)         # #aad3df 水体（与旧栅格一致，着色器的水面判定仍然成立）

LANDCOVER = {
    "wood": (200, 216, 171),    # #c8d8ab 林地
    "grass": (211, 226, 187),   # #d3e2bb 草地
    "sand": (241, 231, 193),    # #f1e7c1 沙地
    "farmland": (224, 231, 201),
    "wetland": (214, 228, 210),   # 湿地（崇明东滩 / 盐城等）
    "rock": (228, 224, 216),
}
LANDUSE = {
    "residential": (226, 225, 224),   # #e2e1e0 居住用地
    "commercial": (242, 218, 217),    # #f2dad9 商业
    "industrial": (235, 219, 232),    # #ebdbe8 工业
    "retail": (242, 218, 217),
    "military": (238, 224, 224),
    "cemetery": (221, 224, 208),
    "hospital": (244, 238, 238),
    "school": (244, 238, 238),
    "university": (244, 238, 238),
    "kindergarten": (244, 238, 238),
    "suburb": (228, 227, 226),
    "quarry": (233, 227, 215),
    "college": (244, 238, 238),
    "theme_park": (213, 232, 198),
    "park": (213, 232, 198),
}
PARK = (213, 232, 198)          # #d5e8c6 公园 / 自然保护地

# 绘制顺序（自下而上）：陆地底色 → 地表覆盖 → 土地利用 → 公园 → 水体 → 水道
DRAW_ORDER = ["landcover", "landuse", "park", "water", "waterway"]
WATERWAY_W = 2                  # 水道线宽（px，z10 ≈ 130 m/px）

# 只取用得到的图层，丢掉 place / transportation 等大图层，省内存
KEEP = set(DRAW_ORDER)


def log(*a):
    print(*a, flush=True)


def meta():
    return json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))


def load_tiles(m):
    """读缓存瓦片，只保留 KEEP 图层里需要的几何。

    返回 {(x, y): {layer: [(cls, [ring|line, ...]), ...]}}，坐标已换算成图集全局像素。
    """
    z, x0, y0 = m["z"], m["x_min"], m["y_min"]
    out = {}
    missing = 0
    cls_stat = {k: Counter() for k in DRAW_ORDER}
    for x in range(m["x_min"], m["x_max"] + 1):
        for y in range(m["y_min"], m["y_max"] + 1):
            p = os.path.join(CACHE_MVT, "%d_%d_%d.pbf" % (z, x, y))
            if not os.path.exists(p) or os.path.getsize(p) == 0:
                missing += 1
                continue
            lay = mvt.decode_tile(open(p, "rb").read())
            keep = {}
            for name in KEEP:
                L = lay.get(name)
                if not L:
                    continue
                ext = L.get("extent") or 4096
                feats = []
                for f in L["features"]:
                    cls = f["tags"].get("class") or ""
                    if name in ("landcover", "landuse"):
                        if cls not in (LANDCOVER if name == "landcover" else LANDUSE):
                            cls_stat[name][cls or "(空)"] += 1
                            continue
                    if name == "water":
                        if f["type"] != mvt.POLYGON:
                            continue
                    elif name == "waterway":
                        if f["type"] != mvt.LINESTRING:
                            continue
                    else:
                        if f["type"] != mvt.POLYGON:
                            continue
                    cls_stat[name][cls or "(空)"] += 1
                    parts = []
                    for part in f["parts"]:
                        if len(part) < (2 if name == "waterway" else 3):
                            continue
                        arr = np.array(part, np.float64)
                        gx = (x - x0) * 256.0 + arr[:, 0] / ext * 256.0
                        gy = (y - y0) * 256.0 + arr[:, 1] / ext * 256.0
                        parts.append(np.round(np.stack([gx, gy], 1)).astype(np.int32))
                    if parts:
                        feats.append((cls, parts))
                if feats:
                    keep[name] = feats
            out[(x, y)] = keep
    log("[cleanbase] 瓦片 %d 块，缺 %d 块" % (len(out), missing))
    for name in DRAW_ORDER:
        if cls_stat[name]:
            log("[cleanbase] %-10s 类分布 %s" % (name, dict(cls_stat[name].most_common(14))))
    return out


def render(m, tiles):
    W, H = m["width"], m["height"]
    img = np.empty((H, W, 3), np.uint8)
    img[:] = LAND
    counts = {}
    for name in DRAW_ORDER:
        n = 0
        for (x, y), keep in tiles.items():
            for cls, parts in keep.get(name, ()):
                if name == "water":
                    color = WATER
                elif name == "waterway":
                    color = WATER
                elif name == "park":
                    color = PARK
                elif name == "landcover":
                    color = LANDCOVER[cls]
                else:
                    color = LANDUSE[cls]
                if name == "waterway":
                    for line in parts:
                        cv2.polylines(img, [line], False, color, WATERWAY_W, cv2.LINE_AA)
                else:
                    # 同一个 feature 的所有环一起填：外环 + 洞，按 even-odd 规则正确挖洞
                    cv2.fillPoly(img, parts, color, cv2.LINE_AA)
                n += 1
        counts[name] = n
        log("[cleanbase] 画完 %-10s 要素 %d" % (name, n))
    return img, counts


def measure(img):
    """资产级自检：最暗像素亮度 + 「OSM 栅格公路色」像素数（都应为 0 / 很高）。"""
    f = img.astype(np.float32)
    lum = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    roadish = (r > 190) & (g > 110) & (g < 215) & (b < 175) & (r - b > 45)
    water = (b - r > 25) & (b > 110)
    return {
        "lum_min": float(lum.min()),
        "lum_p01": float(np.percentile(lum, 1)),
        "lum_mean": float(lum.mean()),
        "roadish_px": int(roadish.sum()),
        "water_frac": float(water.mean()),
        "dark_px(<150)": int((lum < 150).sum()),
    }


def main():
    t0 = time.time()
    m = meta()
    log("[cleanbase] 网格 %dx%d  z=%d  x=%d..%d y=%d..%d" % (
        m["width"], m["height"], m["z"], m["x_min"], m["x_max"], m["y_min"], m["y_max"]))
    tiles = load_tiles(m)
    img, counts = render(m, tiles)
    out = os.path.join(A, "atlas_clean.jpg")
    Image.fromarray(img).save(out, "JPEG", quality=82, optimize=True, progressive=True)
    log("[cleanbase] saved %s  %.2f MB  用时 %.1fs" % (out, os.path.getsize(out) / 1e6, time.time() - t0))
    ms = measure(img)
    for k, v in ms.items():
        log("[cleanbase] %-14s %s" % (k, ("%.4f" % v) if isinstance(v, float) else v))
    log("[cleanbase] 要素统计 %s" % counts)
    # 资产级硬判据：底图里不允许出现任何深色像素（文字 / 道路描边都是深色）
    if ms["lum_min"] < 150 or ms["roadish_px"] > 0:
        raise SystemExit("!! 干净底图自检失败：出现深色或公路色像素")
    log("DONE")


if __name__ == "__main__":
    main()
