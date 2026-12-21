# -*- coding: utf-8 -*-
"""N17：补齐港澳 detail 底图所需的 z14 瓦片（OpenFreeMap / OSM ODbL）。

只下载缺失瓦片；已有缓存直接复用。用于 make_cn_hk_detail.py 生成完整底图，
避免 bbox 内大量瓦片缺失导致底图只剩默认陆地色。

用法：python -X utf8 build_cn/fetch_hkmo_detail_tiles.py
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
Z = 14
AREAS = {
    "hk": [113.80, 22.16, 114.44, 22.58],
    "mo": [113.52, 22.10, 113.62, 22.23],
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
            with open(p, "wb") as f:
                f.write(raw)
            return "ok"
        except Exception as e:
            if k == 3:
                log("  FAIL", tx, ty, e)
                return "fail"
            time.sleep(0.4 * (k + 1))
    return "fail"


def main():
    try:
        tpl = json.loads(urllib.request.urlopen(
            urllib.request.Request(TILEJSON, headers={"User-Agent": UA}), timeout=30).read())["tiles"][0]
        log("tile template:", tpl)
    except Exception as e:
        log("tilejson fail:", e)
        sys.exit(2)

    want = set()
    for name, bbox in AREAS.items():
        ts = tiles_for(bbox, Z)
        log(name, "z14 tiles:", len(ts))
        want.update(ts)
    missing = [(x, y) for x, y in want
               if not (os.path.exists(os.path.join(CACHE, "z%d_%d_%d.pbf" % (Z, x, y)))
                       and os.path.getsize(os.path.join(CACHE, "z%d_%d_%d.pbf" % (Z, x, y))) > 0)]
    log("total", len(want), "cached", len(want) - len(missing), "missing", len(missing))
    if not missing:
        log("nothing to download")
        return

    stat = {"ok": 0, "cached": 0, "fail": 0}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(fetch, tpl, x, y, Z): (x, y) for x, y in missing}
        for i, f in enumerate(as_completed(futs), 1):
            stat[f.result()] += 1
            if i % 100 == 0:
                log("  %d/%d ok=%d fail=%d %.1fs" % (i, len(missing), stat["ok"], stat["fail"], time.time() - t0))
    log("DONE", stat, "%.1fs" % (time.time() - t0))
    if stat["fail"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
