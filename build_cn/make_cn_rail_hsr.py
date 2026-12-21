# -*- coding: utf-8 -*-
"""N13：全国铁路高铁/普速细分资产 regions/cn/assets/railways_hsr.json

数据源：
  - 基础铁路几何：regions/cn/assets/railways.json（N11，OpenFreeMap z8 瓦片，17,820 段精细轨道）
  - 高铁走廊掩膜：CoMuNeLab 中国高铁网络（networks.skewed.de railway_delays/china，
    721 站 / 2,404 边，OSM highspeed=yes 标签 + 线路名），本地缓存 build_cn/cache/hsr/hsr_graph.json
    上游：https://github.com/CoMuNeLab/adaptsys_chinese_train_delays（数据派生自 OSM，ODbL）

方法：把 highspeed=yes 边的站点连线（直线）作为高铁走廊，用空间网格索引对每条 z8
铁路段做最近距离判定；段内多数顶点落在走廊阈值内 → 标记 hsr（高铁），其余 rail（普速）。
保留 N11 原始精细几何，只给每段重新分配 class 索引；编码格式与 railways.json 一致，
classes 由 ["rail"] 扩为 ["rail","hsr"]，由 shared/build.py 自动打成 rail.js 分片。

用法：python -X utf8 build_cn/make_cn_rail_hsr.py [--buffer-km 6] [--min-frac 0.5]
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
HSR_CACHE = os.path.join(HERE, "cache", "hsr", "hsr_graph.json")
OUT = os.path.join(A, "railways_hsr.json")
Q = 10000
R_EARTH = 6371.0


def log(*a):
    print(*a, flush=True)


def hav(lon1, lat1, lon2, lat2):
    la1, lo1 = math.radians(lat1), math.radians(lon1)
    la2, lo2 = math.radians(lat2), math.radians(lon2)
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(h))


def decode_rail(path):
    rail = json.load(open(path, encoding="utf-8"))
    q = rail["meta"].get("quant", 10000)
    classes = rail["meta"]["classes"]
    buf = base64.b64decode(rail["data"])
    p, segs = 0, []
    while p + 12 <= len(buf):
        ci, cnt = struct.unpack_from("<HH", buf, p)
        qx, qy = struct.unpack_from("<ii", buf, p + 4)
        p += 12
        pts = [(qx / q, qy / q)]
        for _ in range(1, cnt):
            if p + 4 > len(buf):
                break
            dx, dy = struct.unpack_from("<hh", buf, p)
            p += 4
            qx += dx
            qy += dy
            pts.append((qx / q, qy / q))
        segs.append((classes[ci] if ci < len(classes) else "rail", pts))
    return rail, segs


def build_corridor(hsr, buffer_km):
    """返回 (grid, segs)：网格索引 dict[(gx,gy)] -> [(lon1,lat1,lon2,lat2,pad_deg)]。"""
    nodes = hsr["nodes"]
    edges = hsr["edges"]
    grid = {}
    segs = []
    cell = 1.0  # 1° 网格
    pad = buffer_km / 111.0
    for e in edges:
        if e.get("hs") != "yes":
            continue
        a, b = nodes.get(str(e["s"])), nodes.get(str(e["t"]))
        if not a or not b:
            a, b = nodes.get(e["s"]), nodes.get(e["t"])
        if not a or not b:
            continue
        s = (a["lon"], a["lat"], b["lon"], b["lat"], pad)
        segs.append(s)
        gx0, gx1 = int(math.floor(min(s[0], s[2]))) , int(math.floor(max(s[0], s[2])))
        gy0, gy1 = int(math.floor(min(s[1], s[3]))), int(math.floor(max(s[1], s[3])))
        for gx in range(gx0 - 1, gx1 + 2):
            for gy in range(gy0 - 1, gy1 + 2):
                grid.setdefault((gx, gy), []).append(s)
    return grid, segs


def pt_seg_km(lon, lat, s):
    """点到线段（经纬近似，等距圆柱）距离，km。"""
    x1, y1, x2, y2, _ = s
    dx, dy = x2 - x1, (y2 - y1) * math.cos(math.radians(lat))
    px, py = lon - x1, (lat - y1) * math.cos(math.radians(lat))
    L2 = dx * dx + dy * dy
    if L2 == 0:
        t = 0.0
    else:
        t = max(0.0, min(1.0, (px * dx + py * dy) / L2))
    cx, cy = x1 + t * (x2 - x1), y1 + t * (y2 - y1)
    return hav(lon, lat, cx, cy)


def near_corridor(lon, lat, grid, buffer_km):
    gx, gy = int(math.floor(lon)), int(math.floor(lat))
    best = 1e9
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for s in grid.get((gx + dx, gy + dy), ()):
                d = pt_seg_km(lon, lat, s)
                if d < best:
                    best = d
                    if best < buffer_km * 0.3:
                        return best
    return best


def encode_into(buf, ci, pts):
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


def main():
    args = sys.argv[1:]
    buffer_km = 6.0
    min_frac = 0.5
    if "--buffer-km" in args:
        buffer_km = float(args[args.index("--buffer-km") + 1])
    if "--min-frac" in args:
        min_frac = float(args[args.index("--min-frac") + 1])

    t0 = time.time()
    rail, segs = decode_rail(os.path.join(A, "railways.json"))
    log("rail segs:", len(segs))
    hsr = json.load(open(HSR_CACHE, encoding="utf-8"))
    grid, corridor = build_corridor(hsr, buffer_km)
    log("corridor segs:", len(corridor), "grid cells:", len(grid), "buffer_km:", buffer_km)

    classes = ["rail", "hsr"]
    buf = bytearray()
    counts = {"rail": 0, "hsr": 0}
    hsr_km = 0.0
    rail_km = 0.0
    for i, (cls, pts) in enumerate(segs):
        near = 0
        for lon, lat in pts:
            d = near_corridor(lon, lat, grid, buffer_km)
            if d <= buffer_km:
                near += 1
        frac = near / len(pts) if pts else 0
        new_cls = "hsr" if frac >= min_frac else "rail"
        counts[new_cls] += 1
        km = sum(hav(pts[j][0], pts[j][1], pts[j+1][0], pts[j+1][1]) for j in range(len(pts)-1))
        if new_cls == "hsr":
            hsr_km += km
        else:
            rail_km += km
        encode_into(buf, classes.index(new_cls), pts)
        if (i + 1) % 3000 == 0:
            log("  seg %d/%d  hsr=%d  %.0fs" % (i + 1, len(segs), counts["hsr"], time.time() - t0))

    meta = dict(rail["meta"])
    meta["classes"] = classes
    meta["labels"] = {"rail": "普速铁路", "hsr": "高速铁路"}
    meta["counts"] = counts
    meta["source"] = "OpenFreeMap/OSM 瓦片（ODbL）+ 高铁掩膜 CoMuNeLab/中国高铁网络（派生自 OSM，ODbL）"
    meta["hsr_method"] = "highspeed=yes 站点连线走廊，buffer_km=%s min_frac=%s" % (buffer_km, min_frac)
    out = {
        "meta": meta,
        "bbox": rail["bbox"],
        "data": base64.b64encode(bytes(buf)).decode("ascii"),
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), separators=(",", ":"))
    log("\nDONE: %s %d B  counts=%s  hsr_km=%.0f rail_km=%.0f  elapsed=%.0fs" % (
        OUT, os.path.getsize(OUT), counts, hsr_km, rail_km, time.time() - t0))


if __name__ == "__main__":
    main()
