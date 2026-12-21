# -*- coding: utf-8 -*-
"""N14：全国铁路名称标注资产 regions/cn/assets/rail_labels.json

数据源（离线、不联网）：
  - 高铁线路名 + 站点坐标：build_cn/cache/hsr/hsr_graph.json
    （CoMuNeLab 中国高铁网络，派生自 OSM，ODbL；191 条中文线路名 / 632 个中文站名）
  - 位置校验：regions/cn/assets/railways_hsr.json（N13，5,524 段高铁 / 12,296 段普速精细几何）

方法：
  1. 线路名：对每条有中文名的线路，取该线路所有边的端点站，选一个靠近线路几何中点的站作为锚点
     （保证锚点落在真实铁路线上）；去重同名线路，同一线路名的多个锚点按最小间距保留。
  2. 站名：632 个中文站名，作为 main 类标注（高铁站）。
  3. 用 N13 铁路几何做最近距离校验，丢弃离任何铁路段 > 3 km 的锚点。
  4. 空间去重：同类同名按 min_deg、不同名按 any_min_deg 抽稀（与 road_labels 同口径）。

输出格式与 road_labels.json 一致：
  {meta:{source,classes,spacing_deg,same_min_deg,any_min_deg,counts,unique_names}, items:[[clsIdx,lon,lat,text],...]}
  classes = ["hsr_line","hsr_station"]（线路名 / 车站名）

用法：python -X utf8 build_cn/make_cn_rail_labels.py
"""
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
HSR_CACHE = os.path.join(HERE, "cache", "hsr", "hsr_graph.json")
RAIL = os.path.join(A, "railways_hsr.json")
OUT = os.path.join(A, "rail_labels.json")
R_EARTH = 6371.0

CLASSES = ["hsr_line", "hsr_station"]
# 每类独立抽稀阈值（度）：线路名稀疏用大间距，车站名密集用小间距
SAME_MIN = {"hsr_line": 1.5, "hsr_station": 0.6}
ANY_MIN = {"hsr_line": 0.5, "hsr_station": 0.12}
SPACING = {"hsr_line": 1.2, "hsr_station": 0.45}


def log(*a):
    print(*a, flush=True)


def hav(lon1, lat1, lon2, lat2):
    la1, lo1 = math.radians(lat1), math.radians(lon1)
    la2, lo2 = math.radians(lat2), math.radians(lon2)
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(h))


def load_rail_points(path):
    """解码 N13 铁路几何，返回全部顶点（用于锚点最近距离校验）。"""
    import base64
    import struct
    d = json.load(open(path, encoding="utf-8"))
    q = d["meta"].get("quant", 10000)
    buf = base64.b64decode(d["data"])
    pts = []
    p = 0
    while p + 12 <= len(buf):
        ci, cnt = struct.unpack_from("<HH", buf, p)
        qx, qy = struct.unpack_from("<ii", buf, p + 4)
        p += 12
        pts.append((qx / q, qy / q))
        for _ in range(1, cnt):
            if p + 4 > len(buf):
                break
            dx, dy = struct.unpack_from("<hh", buf, p)
            p += 4
            qx += dx
            qy += dy
            pts.append((qx / q, qy / q))
    return pts


def build_point_grid(pts, cell=0.25):
    """经纬度网格索引（0.25°），用于快速最近点查询。"""
    grid = {}
    for lon, lat in pts:
        grid.setdefault((int(lon // cell), int(lat // cell)), []).append((lon, lat))
    return grid, cell


def nearest_km(lon, lat, grid, cell):
    gx, gy = int(lon // cell), int(lat // cell)
    best = 1e9
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for (px, py) in grid.get((gx + dx, gy + dy), ()):
                d = hav(lon, lat, px, py)
                if d < best:
                    best = d
    return best


def is_china(lon, lat):
    """粗筛：中国及周边合理范围（避免数据集里海外站点）。"""
    return 73 <= lon <= 135 and 18 <= lat <= 54


# 非旅行类线路名噪声：站台/股道/城市轨道交通/货运/疏解/动车段走行线/纯数字线号
LINE_NOISE = ("站台", "道", "轨道交通", "地铁", "货场", "货联", "走行线", "疏解线",
              "动车段", "动走", "折返线", "联络线", "专用线", "粮专", "直通线", "老线", "旧线")


def clean_line_name(name):
    """返回清洗后的线路名；噪声名返回空串。"""
    if not name or not any("\u4e00" <= ch <= "\u9fff" for ch in name):
        return ""
    if any(k in name for k in LINE_NOISE):
        return ""
    # 纯数字线号（如 "2号线"）
    if name.replace("号线", "").isdigit():
        return ""
    return name.strip()


def dedupe(cands):
    """按类独立抽稀（跨类不比较，线路名与站名可同处显示）：同名 same_min / 不同名 any_min。"""
    kept = []
    for ci, cls in enumerate(CLASSES):
        group = [c for c in cands if c[0] == ci]
        group.sort(key=lambda c: -len(c[3]))  # 长名优先
        reserved = []
        for c in group:
            lon, lat, text = c[1], c[2], c[3]
            ok = True
            for k in reserved:
                thr = SAME_MIN[cls] if k[3] == text else ANY_MIN[cls]
                if hav(lon, lat, k[1], k[2]) < thr * 111:
                    ok = False
                    break
            if ok:
                reserved.append(c)
                kept.append(c)
    return kept


def main():
    t0 = time.time()
    hsr = json.load(open(HSR_CACHE, encoding="utf-8"))
    nodes = hsr["nodes"]
    edges = hsr["edges"]
    log("nodes:", len(nodes), "edges:", len(edges))

    def node_of(eid):
        return nodes.get(str(eid)) or nodes.get(eid)

    # ---- 1. 线路名：按线路聚合端点站，取几何中点附近的站作为锚点 ----
    line_anchor = {}  # name -> (lon, lat)
    for e in edges:
        name = clean_line_name(e.get("name") or "")
        if not name:
            continue
        a, b = node_of(e["s"]), node_of(e["t"])
        if not a or not b:
            continue
        # 取两端站点的中点作为该边的代表点
        mid = ((a["lon"] + b["lon"]) / 2, (a["lat"] + b["lat"]) / 2)
        if name not in line_anchor:
            line_anchor[name] = mid
    log("line anchors (raw):", len(line_anchor))

    # 线路名锚点应贴近真实铁路：用中点不够可靠（站点连线中点可能偏离轨道），
    # 改用「该线路任一端点站」——站坐标必在轨道上。收集每条线路的所有端点站，
    # 选离线路中点最近的一个站作为锚点。
    line_stations = {}
    for e in edges:
        name = clean_line_name(e.get("name") or "")
        if not name:
            continue
        for eid in (e["s"], e["t"]):
            n = node_of(eid)
            if n:
                line_stations.setdefault(name, []).append((n["lon"], n["lat"]))
    for name, mid in list(line_anchor.items()):
        sts = line_stations.get(name, [])
        if sts:
            best = min(sts, key=lambda p: hav(p[0], p[1], mid[0], mid[1]))
            line_anchor[name] = best

    # ---- 2. 站名 ----
    station_cands = []
    for k, v in nodes.items():
        zh = (v.get("zh") or "").strip()
        if not zh or not is_china(v["lon"], v["lat"]):
            continue
        station_cands.append((v["lon"], v["lat"], zh))
    log("zh stations:", len(station_cands))

    # ---- 3. 铁路几何校验（丢弃离铁路 > 3km 的锚点）----
    rail_pts = load_rail_points(RAIL)
    grid, cell = build_point_grid(rail_pts)
    log("rail points:", len(rail_pts))

    cands = []
    for name, (lon, lat) in line_anchor.items():
        if not is_china(lon, lat):
            continue
        if nearest_km(lon, lat, grid, cell) <= 3.0:
            cands.append((CLASSES.index("hsr_line"), lon, lat, name))
    for lon, lat, zh in station_cands:
        if nearest_km(lon, lat, grid, cell) <= 3.0:
            cands.append((CLASSES.index("hsr_station"), lon, lat, zh))
    log("after rail-proximity:", len(cands),
        "line=", sum(1 for c in cands if c[0] == 0), "station=", sum(1 for c in cands if c[0] == 1))

    # ---- 4. 抽稀 ----
    kept = dedupe(cands)
    counts = {CLASSES[i]: sum(1 for c in kept if c[0] == i) for i in range(len(CLASSES))}
    uniq = len(set(c[3] for c in kept))
    log("after dedupe:", len(kept), "counts=", counts, "unique=", uniq)

    meta = {
        "source": "CoMuNeLab 中国高铁网络（派生自 OSM，ODbL），站点/线路名 + N13 铁路几何位置校验",
        "classes": CLASSES,
        "spacing_deg": SPACING,
        "same_min_deg": SAME_MIN,
        "any_min_deg": ANY_MIN,
        "counts": counts,
        "unique_names": uniq,
    }
    items = [[c[0], round(c[1], 4), round(c[2], 4), c[3]] for c in kept]
    json.dump({"meta": meta, "items": items}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    log("\nDONE:", OUT, os.path.getsize(OUT), "B  items=", len(items), "elapsed=%.0fs" % (time.time() - t0))
    log("sample lines:", [c[3] for c in kept if c[0] == 0][:15])
    log("sample stations:", [c[3] for c in kept if c[0] == 1][:15])


if __name__ == "__main__":
    main()
