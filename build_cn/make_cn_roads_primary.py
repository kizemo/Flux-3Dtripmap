# -*- coding: utf-8 -*-
"""N9：全国省道概览资产 regions/cn/assets/roads_primary.json

数据源：OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层），z6 全国范围，只取 class=primary。
输出格式与 build/make_layers.py 的 roads.json 完全一致（[class, x0, y0, n, dx, dy...] int16 差分 + base64），
classes 只有 ["trunk"]，构建期由 shared/build.py 与 roads_motorway.json / roads_primary.json 合并进单一 roads 对象。

瓦片缓存：build_cn/cache/mvt6/{z}_{x}_{y}.pbf
用法：python -X utf8 build_cn\\make_cn_roads_primary.py [--offline]   # z7 瓦片缓存于 build_cn/cache/mvt7，缺失时联网补齐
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
CACHE = os.path.join(HERE, "cache", "mvt7")
UA = {"User-Agent": "CN_tripmap-build/1.0 (N9 primary overview)"}
TILEJSON = "https://tiles.openfreemap.org/planet"
Z = 7
ROAD_CLASSES = ["primary"]
ROAD_LABEL = {"primary": "省道"}
Q = 10000
POINT_BUDGET = 520000
TOL_STEPS = [0.004, 0.006, 0.008, 0.010, 0.016, 0.024, 0.036]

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


def get_tile(tpl, z, x, y, offline):
    p = os.path.join(CACHE, "%d_%d_%d.pbf" % (z, x, y))
    if os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, "rb") as f:
            return f.read()
    if offline:
        return None
    raw = http_get(tpl.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y)))
    os.makedirs(CACHE, exist_ok=True)
    with open(p, "wb") as f:
        f.write(raw)
    return raw


def fetch_all(tpl, z, jobs, offline):
    out = {}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(get_tile, tpl, z, x, y, offline): (x, y) for x, y in jobs}
        for i, (fu, key) in enumerate(futs.items()):
            try:
                raw = fu.result()
                if raw:
                    out[key] = raw
            except Exception as e:                  # noqa: BLE001
                log("  !! 瓦片失败", key, e)
            if (i + 1) % 50 == 0:
                log("  瓦片 %d/%d  %.0fs" % (i + 1, len(jobs), time.time() - t0))
    return out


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
        cls = f["tags"].get("class")
        if cls != "primary":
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


def encode_roads(lines):
    buf = bytearray()
    npts = 0
    for ci, pts in lines:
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
        for k in range(0, len(q), 65000):
            seg = q[k:k + 65000]
            if len(seg) < 2:
                continue
            buf += struct.pack("<HHii", ci, len(seg), seg[0][0], seg[0][1])
            for i in range(1, len(seg)):
                buf += struct.pack("<hh", seg[i][0] - seg[i - 1][0], seg[i][1] - seg[i - 1][1])
            npts += len(seg)
    return bytes(buf), npts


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
    # 过滤极端海外 bbox（三沙等）不现实：直接按 admin_region 总包络
    lon0, lon1 = min(lons), max(lons)
    lat0, lat1 = min(lats), max(lats)
    bbox = (lon0, lat0, lon1, lat1)
    x0, y1 = lonlat_to_tile(lon0, lat0, Z)
    x1, y0 = lonlat_to_tile(lon1, lat1, Z)
    jobs = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    log("bbox=%s  z=%d x=%d..%d y=%d..%d (%d 块) offline=%s" % (
        tuple(round(v, 2) for v in bbox), Z, x0, x1, y0, y1, len(jobs), offline))
    tpl = None
    if not offline:
        try:
            tpl = tile_template()
        except Exception as e:                      # noqa: BLE001
            log("TileJSON 获取失败：%s" % e)
            tpl = None
    tiles = fetch_all(tpl, Z, jobs, offline)
    if not tiles:
        log("FAIL 无可用瓦片（缓存为空且网络不可用）")
        sys.exit(2)
    decoded = {k: mvt.decode_tile(v) for k, v in tiles.items()}
    log("已解码瓦片 %d 块" % len(decoded))

    roads, tol_used, npts, blob = None, None, 0, b""
    for tol in TOL_STEPS:
        lines = []
        for (x, y), lay in decoded.items():
            lines.extend(tile_roads(lay, Z, x, y, bbox, tol))
        blob, npts = encode_roads(lines)
        tol_used, roads = tol, lines
        log("  容差 %.4f° -> %d 段 / %d 顶点 / %.2f MB" % (tol, len(lines), npts, len(blob) / 1e6))
        if npts <= POINT_BUDGET:
            break
    cnt = {"primary": len(roads)}
    out = {
        "meta": {
            "source": "OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层，z%d，仅 primary 概览级）" % Z,
            "classes": ROAD_CLASSES,
            "labels": ROAD_LABEL,
            "quant": Q,
            "tol": tol_used,
            "segments": len(roads),
            "points": npts,
            "counts": cnt,
        },
        "bbox": list(bbox),
        "data": base64.b64encode(blob).decode(),
    }
    p = os.path.join(A, "roads_primary.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    log("roads_primary.json %.2f MB  segments=%d points=%d tol=%.4f" % (
        os.path.getsize(p) / 1e6, len(roads), npts, tol_used))


if __name__ == "__main__":
    main()
