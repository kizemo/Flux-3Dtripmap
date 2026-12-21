# -*- coding: utf-8 -*-
"""N10：全国县道概览资产 regions/cn/assets/roads_secondary.json

数据源：OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层），z9 全国范围，只取 class=secondary
（z8 及以下瓦片没有 secondary，z9 起才出现；全国 bbox 共 7,654 块瓦片，流式逐块解码，不整批驻留内存）。
输出格式与 roads_primary.json 一致（[class, x0, y0, n, dx, dy...] int16 差分 + base64），
classes 只有 ["secondary"]；构建期由 shared/build.py 合并进完整 roads 元数据后拆成独立分片
dist/cn/data/roads_low.js（window.__ROADS_LOW，懒加载），高速/国道/省道仍走 roads.js。

瓦片缓存：build_cn/cache/mvt9/{z}_{x}_{y}.pbf
用法：python -X utf8 build_cn\\make_cn_roads_secondary.py [--offline]
"""
import base64
import json
import math
import os
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "mvt9")
UA = {"User-Agent": "CN_tripmap-build/1.0 (N10 secondary overview)"}
TILEJSON = "https://tiles.openfreemap.org/planet"
Z = 9
ROAD_CLASSES = ["secondary"]
ROAD_LABEL = {"secondary": "县道"}
Q = 10000
WORKERS = 24
# N10：县道单独成一个懒加载分片（roads_low.js，预算 ≤ 8 MB ⇒ 原始 blob base64 后 ≤ 8 MB）。
# 段头 12 B/段 + 4 B/点：z9 全国 260,839 段仅段头就 3.13 MB，即使 tol 放到 0.048 也装不进
# 单一 roads.js 的剩余 ~4 MB 余量，因此按等级拆片；这里按分片预算选最小可用容差（0.004° 即达标）。
BLOB_BUDGET = 5600000
TOL_STEPS = [0.004, 0.006, 0.008, 0.010, 0.012, 0.016, 0.020, 0.024, 0.032, 0.040, 0.048]

sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402


def log(*a):
    print(*a, flush=True)


def http_get(url, timeout=45, tries=3):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:                      # noqa: BLE001
            last = e
            time.sleep(1.2 * (k + 1))
    raise last


def tile_template():
    j = json.loads(http_get(TILEJSON))
    return j["tiles"][0]


def lonlat_to_tile(lon, lat, z):
    n = 2.0 ** z
    x = int((lon + 180.0) / 360.0 * n)
    lr = math.radians(lat)
    y = int((1.0 - math.log(math.tan(lr) + 1.0 / math.cos(lr)) / math.pi) / 2.0 * n)
    return max(0, min(int(n) - 1, x)), max(0, min(int(n) - 1, y))


def tile_path(x, y):
    return os.path.join(CACHE, "%d_%d_%d.pbf" % (Z, x, y))


def fetch_one(tpl, x, y):
    p = tile_path(x, y)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        return "hit"
    raw = http_get(tpl.replace("{z}", str(Z)).replace("{x}", str(x)).replace("{y}", str(y)))
    os.makedirs(CACHE, exist_ok=True)
    tmp = p + ".part"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, p)
    return "new"


def ensure_tiles(jobs, offline):
    if offline:
        miss = sum(1 for x, y in jobs if not (os.path.exists(tile_path(x, y)) and os.path.getsize(tile_path(x, y)) > 0))
        log("offline：已有 %d / %d 块（缺 %d）" % (len(jobs) - miss, len(jobs), miss))
        return
    tpl = tile_template()
    t0 = time.time()
    n_new = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(fetch_one, tpl, x, y) for x, y in jobs]
        for i, fu in enumerate(futs):
            try:
                if fu.result() == "new":
                    n_new += 1
            except Exception as e:                  # noqa: BLE001
                log("  !! 瓦片失败", jobs[i], e)
            if (i + 1) % 500 == 0:
                log("  瓦片 %d/%d  新增 %d  %.0fs" % (i + 1, len(jobs), n_new, time.time() - t0))
    log("瓦片就绪：%d 块（新增 %d，%.0fs）" % (len(jobs), n_new, time.time() - t0))


def simplify(pts, tol):
    n = len(pts)
    if n < 3:
        return pts
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    t2 = tol * tol
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            if L2 == 0.0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = ((px - ax) * dx + (py - ay) * dy) / L2
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                d = (px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2
            if d > best:
                best, bi = d, i
        if best > t2:
            keep[bi] = True
            stack.append((a, bi))
            stack.append((bi, b))
    return [p for p, k in zip(pts, keep) if k]


def clip_runs(pts, bbox):
    lon0, lat0, lon1, lat1 = bbox
    runs, cur = [], []
    for p in pts:
        if lon0 <= p[0] <= lon1 and lat0 <= p[1] <= lat1:
            cur.append(p)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def tile_roads(lay, z, x, y, bbox, tol):
    tr = lay.get("transportation")
    if not tr:
        return []
    ext = tr["extent"]
    out = []
    for f in tr["features"]:
        if f["type"] != mvt.LINESTRING:
            continue
        if f["tags"].get("class") != "secondary":
            continue
        for part in f["parts"]:
            if len(part) < 2:
                continue
            ll = [mvt.tile_xy_to_lonlat(z, x, y, px, py, ext) for px, py in part]
            for run in clip_runs(ll, bbox):
                s = simplify(run, tol)
                if len(s) >= 2:
                    out.append((0, s))
    return out


def encode_into(buf, ci, pts):
    """把一段折线追加编码进 buf（返回实际顶点数，含超长差分插入的中点）。"""
    q = [(int(round(lon * Q)), int(round(lat * Q))) for lon, lat in pts]
    q2 = [q[0]]
    for i in range(1, len(q)):
        px, py = q2[-1]
        nx, ny = q[i]
        while abs(nx - px) > 32000 or abs(ny - py) > 32000:
            px, py = (px + nx) // 2, (py + ny) // 2
            q2.append((px, py))
        q2.append((nx, ny))
    q = q2
    n = 0
    for k in range(0, len(q), 65000):
        seg = q[k:k + 65000]
        if len(seg) < 2:
            continue
        buf += struct.pack("<HHii", ci, len(seg), seg[0][0], seg[0][1])
        for i in range(1, len(seg)):
            buf += struct.pack("<hh", seg[i][0] - seg[i - 1][0], seg[i][1] - seg[i - 1][1])
        n += len(seg)
    return n


def build_pass(files, bbox, tol):
    buf = bytearray()
    npts = 0
    nsegs = 0
    t0 = time.time()
    for i, fn in enumerate(files):
        _, xs, ys = fn[:-4].split("_")
        x, y = int(xs), int(ys)
        with open(os.path.join(CACHE, fn), "rb") as f:
            lay = mvt.decode_tile(f.read())
        for ci, pts in tile_roads(lay, Z, x, y, bbox, tol):
            npts += encode_into(buf, ci, pts)
            nsegs += 1
        if (i + 1) % 1500 == 0:
            log("    pass tol=%.4f 瓦片 %d/%d  段 %d 点 %d %.0fs" % (tol, i + 1, len(files), nsegs, npts, time.time() - t0))
    return bytes(buf), nsegs, npts


def main():
    offline = "--offline" in sys.argv
    adm = json.load(open(os.path.join(A, "admin_region.json"), encoding="utf-8"))
    units = adm.get("units") if isinstance(adm, dict) else adm
    lons, lats = [], []
    for u in units:
        b = u.get("bbox")
        if b and len(b) == 4:
            lons += [b[0], b[2]]
            lats += [b[1], b[3]]
    lon0, lon1 = min(lons), max(lons)
    lat0, lat1 = min(lats), max(lats)
    bbox = (lon0, lat0, lon1, lat1)
    x0, y1 = lonlat_to_tile(lon0, lat0, Z)
    x1, y0 = lonlat_to_tile(lon1, lat1, Z)
    jobs = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    log("bbox=%s  z=%d x=%d..%d y=%d..%d (%d 块) offline=%s" % (
        tuple(round(v, 2) for v in bbox), Z, x0, x1, y0, y1, len(jobs), offline))
    ensure_tiles(jobs, offline)
    files = sorted("%d_%d_%d.pbf" % (Z, x, y) for x, y in jobs if os.path.exists(tile_path(x, y)))
    if not files:
        log("FAIL 无可用瓦片（缓存为空且网络不可用）")
        sys.exit(2)
    log("缓存瓦片 %d 块" % len(files))

    blob, nsegs, npts, tol_used = b"", 0, 0, None
    for tol in TOL_STEPS:
        blob, nsegs, npts = build_pass(files, bbox, tol)
        tol_used = tol
        log("  容差 %.4f° -> %d 段 / %d 顶点 / %.2f MB" % (tol, nsegs, npts, len(blob) / 1e6))
        if len(blob) <= BLOB_BUDGET:
            break
    out = {
        "meta": {
            "source": "OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层，z%d，仅 secondary 概览级）" % Z,
            "classes": ROAD_CLASSES,
            "labels": ROAD_LABEL,
            "quant": Q,
            "tol": tol_used,
            "segments": nsegs,
            "points": npts,
            "counts": {"secondary": nsegs},
        },
        "bbox": list(bbox),
        "data": base64.b64encode(blob).decode(),
    }
    p = os.path.join(A, "roads_secondary.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    log("roads_secondary.json %.2f MB  segments=%d points=%d tol=%.4f blob=%.2f MB" % (
        os.path.getsize(p) / 1e6, nsegs, npts, tol_used, len(blob) / 1e6))


if __name__ == "__main__":
    main()
