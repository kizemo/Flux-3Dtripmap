# -*- coding: utf-8 -*-
"""N19：港澳局部详细矢量路网资产 regions/cn/assets/roads_hkmo.json

背景：全国概览路网（高速 z6 / 国道 z6 / 省道 z7 / 县道 z9）在港澳只有稀疏几条干道，
且运行时公路 LOD 按视图默认距离缩放（香港 dist=120 ⇒ secondary 淡入阈值 52），
港澳视图默认只能看到高速；N17 的 z14 局部底图本身无路无字，导致港澳看起来「没有路网」。

数据源：build_cn/cache/hkmo_tw/z14_*.pbf（N17 已缓存的港澳 z14 瓦片，© OSM/ODbL，不入库），
只取 transportation 层 class ∈ {motorway, trunk, primary, secondary, tertiary, minor}，
排除 service（停车场/巷道）、path（步道）、track、construction、ferry、rail 等。
输出格式与 roads_secondary.json 完全一致（[class, x0, y0, n, dx, dy...] int16 差分 + base64），
quant=100000（≈1 m 精度，z14 原始分辨率约 0.6 m）；classes 按固定顺序，产物由 shared/build.py
打成独立懒加载分片 dist/cn/data/roads_hkmo.js（window.__ROADS_HKMO），只在 xianggang / aomen
视图启用，不占全国首屏与 roads.js 体积。

用法：python -X utf8 build_cn/make_cn_hkmo_roads.py
"""
import base64
import json
import math
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "hkmo_tw")
Z = 14
Q = 100000
ROAD_CLASSES = ["motorway", "trunk", "primary", "secondary", "tertiary", "minor"]
ROAD_LABEL = {"motorway": "高速", "trunk": "快速路", "primary": "主干道",
              "secondary": "次干道", "tertiary": "支路", "minor": "街巷"}
CLS_IDX = {c: i for i, c in enumerate(ROAD_CLASSES)}
AREAS = {
    "xianggang": [113.80, 22.16, 114.44, 22.58],
    "aomen": [113.52, 22.10, 113.62, 22.23],
}
# 原始 blob 预算（base64 后约 ×1.34，仍远低于 8 MB 单分片预算）
BLOB_BUDGET = 5000000
TOL_STEPS = [0.00008, 0.00012, 0.00016, 0.00024, 0.00032, 0.00048]

sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402


def log(*a):
    print(*a, flush=True)


def tile_xy(lon, lat, z):
    n = 2.0 ** z
    x = int((lon + 180) / 360 * n)
    lr = math.radians(lat)
    y = int((1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n)
    return x, y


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


def area_tiles(bbox):
    x0, y0 = tile_xy(bbox[0], bbox[3], Z)
    x1, y1 = tile_xy(bbox[2], bbox[1], Z)
    out = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            p = os.path.join(CACHE, "z%d_%d_%d.pbf" % (Z, x, y))
            if os.path.exists(p) and os.path.getsize(p) > 0:
                out.append((x, y, p))
    return out


def build_area(name, bbox, tol):
    files = area_tiles(bbox)
    buf = bytearray()
    nsegs = 0
    npts = 0
    counts = {c: 0 for c in ROAD_CLASSES}
    for x, y, p in files:
        with open(p, "rb") as f:
            lay = mvt.decode_tile(f.read())
        tr = lay.get("transportation")
        if not tr:
            continue
        ext = tr["extent"]
        for feat in tr["features"]:
            if feat["type"] != mvt.LINESTRING:
                continue
            cls = feat["tags"].get("class")
            if cls not in CLS_IDX:
                continue
            ci = CLS_IDX[cls]
            for part in feat["parts"]:
                if len(part) < 2:
                    continue
                ll = [mvt.tile_xy_to_lonlat(Z, x, y, px, py, ext) for px, py in part]
                for run in clip_runs(ll, bbox):
                    s = simplify(run, tol)
                    if len(s) >= 2:
                        npts += encode_into(buf, ci, s)
                        nsegs += 1
                        counts[cls] += 1
    return bytes(buf), nsegs, npts, counts, len(files)


def main():
    # 瓦片完整性：缺失瓦片会被静默跳过，先核验
    miss = 0
    for name, bbox in AREAS.items():
        x0, y0 = tile_xy(bbox[0], bbox[3], Z)
        x1, y1 = tile_xy(bbox[2], bbox[1], Z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                p = os.path.join(CACHE, "z%d_%d_%d.pbf" % (Z, x, y))
                if not (os.path.exists(p) and os.path.getsize(p) > 0):
                    miss += 1
    if miss:
        log("FAIL 缺 %d 块 z14 港澳瓦片：先跑 build_cn/fetch_hkmo_detail_tiles.py" % miss)
        sys.exit(2)

    lons = [b[0] for b in AREAS.values()] + [b[2] for b in AREAS.values()]
    lats = [b[1] for b in AREAS.values()] + [b[3] for b in AREAS.values()]
    bbox_all = [min(lons), min(lats), max(lons), max(lats)]

    blob, nsegs, npts, counts, tol_used = b"", 0, 0, {}, None
    area_counts = {}
    for tol in TOL_STEPS:
        blob = bytearray()
        nsegs = npts = 0
        counts = {c: 0 for c in ROAD_CLASSES}
        area_counts = {}
        t0 = time.time()
        for name, bbox in AREAS.items():
            b, ns, np_, c, nt = build_area(name, bbox, tol)
            blob += b
            nsegs += ns
            npts += np_
            for k in ROAD_CLASSES:
                counts[k] += c[k]
            area_counts[name] = {"tiles": nt, "segments": ns, "points": np_, "counts": c}
            log("    %s: tiles=%d seg=%d pts=%d" % (name, nt, ns, np_))
        tol_used = tol
        log("  容差 %.5f° -> %d 段 / %d 顶点 / %.2f MB raw（%.1fs）" % (
            tol, nsegs, npts, len(blob) / 1e6, time.time() - t0))
        if len(blob) <= BLOB_BUDGET:
            break

    out = {
        "meta": {
            "source": "OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层，z14 港澳局部详细路网，© OSM/ODbL）",
            "classes": ROAD_CLASSES,
            "labels": ROAD_LABEL,
            "quant": Q,
            "tol": tol_used,
            "segments": nsegs,
            "points": npts,
            "counts": counts,
            "areas": area_counts,
        },
        "bbox": bbox_all,
        "data": base64.b64encode(bytes(blob)).decode(),
    }
    p = os.path.join(A, "roads_hkmo.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    log("roads_hkmo.json %.2f MB  segments=%d points=%d tol=%.5f blob=%.2f MB counts=%s" % (
        os.path.getsize(p) / 1e6, nsegs, npts, tol_used, len(blob) / 1e6, counts))


if __name__ == "__main__":
    main()
