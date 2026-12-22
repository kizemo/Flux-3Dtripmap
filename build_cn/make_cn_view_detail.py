# -*- coding: utf-8 -*-
"""N22：省级视图高清水系 / 高清水系底图（z9 矢量瓦片重渲染，无路无字）。

背景：全国底图 atlas_clean 由 z6 瓦片渲染（3072×3072，约 2.2 km/px），
省视图推近后湖泊 / 河流 / 岸线发糊，小水库与小河缺失（「水系边界不准确」）。
本脚本为每个省级视图渲染一张 z9 局部底图（配色与 atlas_clean 完全一致：
LAND / WATER / LANDCOVER / LANDUSE / PARK，无道路无文字），bbox = 该视图
maskUnits 并集 bbox 外扩 7%，宽度 1024 px（高度按墨卡托比例，上限 2048）。
输出到 regions/cn/assets/vdetail/<code>.png + vdetail.json 清单，
由 shared/build.py 打成按视图懒加载分片 data/vdetail_<code>.js（window.__VDETAIL[code]）。

香港 / 澳门 / 台湾视图已有更高 zoom 的 detail（z14 / z11，见 make_cn_hk_detail.py），
全国视图（all）不生成。z9 瓦片缓存：build_cn/cache/mvt9/9_{x}_{y}.pbf（N19 抓取，OpenFreeMap / OSM ODbL）。

用法：
    python -X utf8 build_cn/make_cn_view_detail.py            # 全部省级视图
    python -X utf8 build_cn/make_cn_view_detail.py henan ...  # 指定视图代码
    python -X utf8 build_cn/make_cn_view_detail.py --check    # 只检查瓦片覆盖，不渲染
"""
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
VDIR = os.path.join(A, "vdetail")
CACHE9 = os.path.join(HERE, "cache", "mvt9")
sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402

Z9 = 9
N9 = 512
EXTENT = 4096
W_OUT = 1024
H_MAX = 2048
MARGIN = 0.07
SKIP = {"all", "xianggang", "aomen", "taiwan"}

LAND = (242, 239, 233)
WATER = (170, 211, 223)
LANDCOVER = {"wood": (200, 216, 171), "grass": (211, 226, 187), "sand": (241, 231, 193),
             "farmland": (224, 231, 201), "wetland": (214, 228, 210), "rock": (228, 224, 216)}
LANDUSE = {"residential": (226, 225, 224), "commercial": (242, 218, 217), "industrial": (235, 219, 232),
           "retail": (242, 218, 217), "military": (238, 224, 224), "cemetery": (221, 224, 208),
           "hospital": (244, 238, 238), "school": (244, 238, 238), "university": (244, 238, 238),
           "kindergarten": (244, 238, 238), "suburb": (228, 227, 226), "quarry": (233, 227, 215),
           "college": (244, 238, 238), "theme_park": (213, 232, 198), "park": (213, 232, 198)}
PARK = (213, 232, 198)
DRAW_ORDER = ["landcover", "landuse", "park", "water", "waterway"]


def log(*a):
    print(*a, flush=True)


def merc_y(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def tile_range(bbox):
    lo0, la0, lo1, la1 = bbox
    x0 = int((lo0 + 180) / 360 * N9)
    x1 = int((lo1 + 180) / 360 * N9)
    y0 = int((1 - math.log(math.tan(math.radians(la1)) + 1 / math.cos(math.radians(la1))) / math.pi) / 2 * N9)
    y1 = int((1 - math.log(math.tan(math.radians(la0)) + 1 / math.cos(math.radians(la0))) / math.pi) / 2 * N9)
    return x0, x1, y0, y1


def view_bbox(units, elev):
    bbs = [u["bbox"] for u in units]
    lo0 = min(b[0] for b in bbs); la0 = min(b[1] for b in bbs)
    lo1 = max(b[2] for b in bbs); la1 = max(b[3] for b in bbs)
    dx = (lo1 - lo0) * MARGIN; dy = (la1 - la0) * MARGIN
    lo0 = max(elev["lon_left"], lo0 - dx); lo1 = min(elev["lon_right"], lo1 + dx)
    la0 = max(elev["lat_bot"], la0 - dy); la1 = min(elev["lat_top"], la1 + dy)
    return [round(lo0, 5), round(la0, 5), round(lo1, 5), round(la1, 5)]


def out_size(bbox):
    lo0, la0, lo1, la1 = bbox
    W = W_OUT
    H = int(round(W * (merc_y(la1) - merc_y(la0)) / math.radians(lo1 - lo0)))
    if H > H_MAX:
        W = int(round(W * H_MAX / H))
        H = H_MAX
    H = max(H, 128)
    return W, H


def render_view(bbox, W, H):
    lo0, la0, lo1, la1 = bbox
    m_top, m_bot = merc_y(la1), merc_y(la0)
    x0, x1, y0, y1 = tile_range(bbox)
    img = np.empty((H, W, 3), np.uint8)
    img[:] = LAND
    pil = Image.fromarray(img)
    draw = ImageDraw.Draw(pil)
    missing = 0
    tiles = 0
    stat = {}
    # 每块瓦片只解码一次，块内按图层顺序绘制（要素已按瓦片裁剪，块间不重叠）
    for tx in range(x0, x1 + 1):
        for ty in range(y0, y1 + 1):
            p = os.path.join(CACHE9, "9_%d_%d.pbf" % (tx, ty))
            if not (os.path.exists(p) and os.path.getsize(p) > 0):
                missing += 1
                continue
            try:
                lay = mvt.decode_tile(open(p, "rb").read())
            except Exception:
                continue
            tiles += 1
            for name in DRAW_ORDER:
                L = lay.get(name)
                if not L:
                    continue
                ext = L.get("extent") or EXTENT
                for f in L["features"]:
                    cls = f["tags"].get("class") or ""
                    if name == "water":
                        if f["type"] != mvt.POLYGON:
                            continue
                        color = WATER
                    elif name == "waterway":
                        if f["type"] != mvt.LINESTRING:
                            continue
                        color = WATER
                    elif name == "park":
                        if f["type"] != mvt.POLYGON:
                            continue
                        color = PARK
                    elif name == "landcover":
                        if f["type"] != mvt.POLYGON or cls not in LANDCOVER:
                            continue
                        color = LANDCOVER[cls]
                    else:
                        if f["type"] != mvt.POLYGON or cls not in LANDUSE:
                            continue
                        color = LANDUSE[cls]
                    for part in f["parts"]:
                        need = 2 if name == "waterway" else 3
                        if len(part) < need:
                            continue
                        arr = np.asarray(part, np.float64)
                        gx = tx + arr[:, 0] / ext
                        gy = ty + arr[:, 1] / ext
                        lon = gx / N9 * 360.0 - 180.0
                        merc = math.pi * (1.0 - 2.0 * gy / N9)
                        xs = (lon - lo0) / (lo1 - lo0) * W
                        ys = (m_top - merc) / (m_top - m_bot) * H
                        pts = list(zip(xs.tolist(), ys.tolist()))
                        if name == "waterway":
                            draw.line(pts, fill=color, width=2)
                        else:
                            draw.polygon(pts, fill=color)
                        stat[name] = stat.get(name, 0) + 1
    return pil, W, H, tiles, missing, stat


def _worker(task):
    code, bbox, W, H = task
    t1 = time.time()
    pil, W, H, tiles, missing, stat = render_view(bbox, W, H)
    # 调色板 PNG（颜色数 < 64，无损且体积小）
    q = pil.quantize(colors=64, method=Image.MAXCOVERAGE, dither=Image.NONE)
    fn = "vdetail/%s.png" % code
    out_p = os.path.join(A, fn)
    q.save(out_p, optimize=True)
    msg = "  %-12s %dx%d  tiles=%d missing=%d  %s  %.0f KB  %.1fs" % (
        code, W, H, tiles, missing, {k: v for k, v in stat.items()},
        os.path.getsize(out_p) / 1024, time.time() - t1)
    return code, {"bbox": bbox, "width": W, "height": H, "file": fn, "fade": 0.05}, msg


def main():
    check = "--check" in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith("-")]
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    adm = json.load(open(os.path.join(A, "admin_region.json"), encoding="utf-8"))
    views = json.load(open(os.path.join(ROOT, "regions", "cn", "views.json"), encoding="utf-8"))
    by_code = {str(u["adcode"]): u for u in adm["units"]}

    jobs = []
    for v in views:
        code = v["code"]
        if code in SKIP or (only and code not in only):
            continue
        mu = v.get("maskUnits")
        if mu == "all" or not mu:
            continue
        units = [by_code[str(c)] for c in mu if str(c) in by_code]
        if not units:
            continue
        bbox = view_bbox(units, elev)
        W, H = out_size(bbox)
        x0, x1, y0, y1 = tile_range(bbox)
        miss = []
        for tx in range(x0, x1 + 1):
            for ty in range(y0, y1 + 1):
                p = os.path.join(CACHE9, "9_%d_%d.pbf" % (tx, ty))
                if not (os.path.exists(p) and os.path.getsize(p) > 0):
                    miss.append((tx, ty))
        jobs.append((code, bbox, W, H, (x1 - x0 + 1) * (y1 - y0 + 1), len(miss), miss))
    log("[vdetail] jobs=%d  total tiles=%d  missing=%d" % (
        len(jobs), sum(j[4] for j in jobs), sum(j[5] for j in jobs)))
    for j in jobs:
        if j[5]:
            log("  !! %s 缺 %d 块瓦片，例如 %s" % (j[0], j[5], j[6][:5]))
    if check:
        for j in jobs:
            log("  %-12s bbox=%s  %dx%d  tiles=%d missing=%d" % (j[0], j[1], j[2], j[3], j[4], j[5]))
        return

    os.makedirs(VDIR, exist_ok=True)
    man_p = os.path.join(A, "vdetail.json")
    man = json.load(open(man_p, encoding="utf-8")) if os.path.exists(man_p) else {"meta": {}, "views": {}}
    man["meta"] = {"built": "build_cn/make_cn_view_detail.py", "zoom": Z9,
                   "source": "OpenFreeMap MVT z9 (OpenMapTiles, © OpenStreetMap contributors, ODbL)",
                   "colors": "same as atlas_clean (no roads / no labels)",
                   "margin": MARGIN, "width": W_OUT, "hMax": H_MAX}
    t0 = time.time()
    tasks = [(j[0], j[1], j[2], j[3]) for j in jobs]
    nw = min(8, os.cpu_count() or 4, len(tasks))
    if nw > 1:
        from concurrent.futures import ProcessPoolExecutor, as_completed
        with ProcessPoolExecutor(max_workers=nw) as ex:
            futs = [ex.submit(_worker, t) for t in tasks]
            for f in as_completed(futs):
                code, entry, msg = f.result()
                man["views"][code] = entry
                log(msg)
    else:
        for t in tasks:
            code, entry, msg = _worker(t)
            man["views"][code] = entry
            log(msg)
    # 视图顺序按 views.json
    order = [v["code"] for v in views if v["code"] in man["views"]]
    man["views"] = {c: man["views"][c] for c in order}
    # 清理已不在清单内的旧图（例如视图被删）
    keep = {os.path.basename(v["file"]) for v in man["views"].values()}
    for fn in os.listdir(VDIR):
        if fn.endswith(".png") and fn not in keep:
            os.remove(os.path.join(VDIR, fn))
    with open(man_p, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, separators=(",", ":"))
    total = sum(os.path.getsize(os.path.join(A, v["file"])) for v in man["views"].values())
    log("[vdetail] saved %s  views=%d  total=%.2f MB  %.1fs" % (
        man_p, len(man["views"]), total / 1e6, time.time() - t0))


if __name__ == "__main__":
    main()
