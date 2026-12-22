# -*- coding: utf-8 -*-
"""N17/N18：补齐局部高细节底图所需的矢量瓦片（OpenFreeMap / OSM ODbL）。

只下载缺失瓦片；已有缓存直接复用。用于 make_cn_hk_detail.py 生成完整底图，
避免 bbox 内大量瓦片缺失导致底图只剩默认陆地色。

N17：香港 / 澳门 z14 瓦片（build_cn/cache/hkmo_tw/z14_{x}_{y}.pbf）
N18：台湾 z11 瓦片（build_cn/cache/hkmo_tw/z11_{x}_{y}.pbf；bbox 2.75°×3.5°，
     若用 z14 需 1.6 万块，z11 原生分辨率 0.000686°/px 已细于 2048 px 输出，391 块即可）

用法：python -X utf8 build_cn/fetch_hkmo_detail_tiles.py [hk|mo|tw ...]
"""
import json
import math
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "hkmo_tw")
os.makedirs(CACHE, exist_ok=True)
TILEJSON = "https://tiles.openfreemap.org/planet"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"
AREAS = {
    "hk": {"bbox": [113.80, 22.16, 114.44, 22.58], "z": 14},
    "mo": {"bbox": [113.52, 22.10, 113.62, 22.23], "z": 14},
    "tw": {"bbox": [119.35, 21.85, 122.10, 25.35], "z": 11},
}


def log(*a):
    print(*a, flush=True)


def tile_xy(lon, lat, z):
    n = 2.0 ** z
    x = int((lon + 180) / 360 * n)
    lr = math.radians(lat)
    y = int((1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n)
    return x, y


def tiles_for(bbox, z):
    lo0, la0, lo1, la1 = bbox
    x0, y0 = tile_xy(lo0, la1, z)
    x1, y1 = tile_xy(lo1, la0, z)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def fetch(tpl, tx, ty, z):
    p = os.path.join(CACHE, "z%d_%d_%d.pbf" % (z, tx, ty))
    if os.path.exists(p) and os.path.getsize(p) > 0:
        return "cached"
    url = tpl.replace("{z}", str(z)).replace("{x}", str(tx)).replace("{y}", str(ty))
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=45).read()
            if len(raw) < 10:
                raise ValueError("tiny tile")
            tmp = p + ".part"
            with open(tmp, "wb") as f:
                f.write(raw)
            os.replace(tmp, p)
            return "ok"
        except Exception as e:
            if k == 3:
                log("  FAIL", tx, ty, e)
                return "fail"
            time.sleep(0.4 * (k + 1))
    return "fail"


def main():
    want = {}  # (z, x, y) -> area
    only = [a for a in sys.argv[1:] if not a.startswith("-")]
    for name, cfg in AREAS.items():
        if only and name not in only:
            continue
        z = cfg["z"]
        ts = tiles_for(cfg["bbox"], z)
        log(name, "z%d tiles:" % z, len(ts))
        for x, y in ts:
            want.setdefault((z, x, y), name)
    missing = [(z, x, y) for (z, x, y) in want
               if not (os.path.exists(os.path.join(CACHE, "z%d_%d_%d.pbf" % (z, x, y)))
                       and os.path.getsize(os.path.join(CACHE, "z%d_%d_%d.pbf" % (z, x, y))) > 0)]
    log("total", len(want), "cached", len(want) - len(missing), "missing", len(missing))
    if not missing:
        log("nothing to download")
        return

    try:
        tpl = json.loads(urllib.request.urlopen(
            urllib.request.Request(TILEJSON, headers={"User-Agent": UA}), timeout=30).read())["tiles"][0]
        log("tile template:", tpl)
    except Exception as e:
        log("tilejson fail:", e)
        sys.exit(2)

    stat = {"ok": 0, "cached": 0, "fail": 0}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(fetch, tpl, x, y, z): (z, x, y) for (z, x, y) in missing}
        for i, f in enumerate(as_completed(futs), 1):
            stat[f.result()] += 1
            if i % 100 == 0:
                log("  %d/%d ok=%d fail=%d %.1fs" % (i, len(missing), stat["ok"], stat["fail"], time.time() - t0))
    log("DONE", stat, "%.1fs" % (time.time() - t0))
    if stat["fail"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
