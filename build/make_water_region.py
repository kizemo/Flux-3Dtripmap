# -*- coding: utf-8 -*-
"""生成「水系标注 · 圈内代表点」表 —— regions/sh/assets/water_region.json。

背景
----
5 小时范围遮罩（regions/sh/assets/mask.png，灰度像素 >127 = 范围外）打开时，水系名称
必须与地名一样被遮罩。但 rank0（长江 / 太湖 这类地标）的锚点常常落在圈外 ——
长江锚点挂在安庆、鄱阳湖挂在九江、洪泽湖挂在洪泽 —— 而这些水体本身横跨 5h
范围（长江口在上海境内、太湖伸到苏州）。一刀切全遮会把地标级方位锚点也弄没。

做法
----
把标签挪到**同一水体在圈内的那部分**：离线解析本地矢量瓦片缓存
（build/cache/mvt/z10 全网格 + z12），为每个名字收集候选点，再用与 app.js 的
maskAt 完全一致的口径判定圈内 / 圈外：

  湖（kind 0）
    · water 图层：该名字对应水体多边形（OSM id 分组）的全部顶点。
      归属沿用 make_water_labels.py 的 assign_lakes：锚点落进多边形 → 该 id 组；
      落不进 → 2 km 内最近且延展达标的 id 组兜底。
    · water_name 图层：同名要素中**落在该水体多边形内或 2 km 内**的点。
  河（kind 1）
    · waterway 图层：同名水道线里与原锚点**连成同一水体**的那一簇的全部顶点
      （端点相接即同一水体；同名但不相连的是另一个水体，见下方「同名不同水体」）。
    · water_name 图层：class=river 的同名要素点，同样只取落在同一水体簇里的。

输出「**原锚点在圈外、但该水体在圈内存在代表点**」的条目：把水系名移到圈内最近的
那个候选点上（位移最小）。原锚点本就在圈内的名字不出现本文件里；原锚点在圈外且
该水体圈内找不到代表点的名字 ⇒ 整条隐藏（名单写进报告）。

完全离线：只读 build/cache/mvt 里已有的瓦片，缺瓦片就跳过，不联网、不下载。

用法：
  python make_water_region.py
"""
import io
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
from PIL import Image

B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
CACHE = os.path.join(B, "cache", "mvt")
REPORTS = os.path.join(B, "reports")

sys.path.insert(0, B)
import mvt  # noqa: E402

LAKE_CLASSES = ("lake", "pond", "reservoir", "water", "oxbow", "playa")
RIVER_CLASSES = ("river", "canal")

# 名称 → 水体多边形的归属口径（沿用 make_water_labels.py 的 assign_lakes）
FALLBACK_R_DEG = 0.02         # 兜底半径（度，约 2 km）
CAND_MIN_EXTENT = 0.8         # 可被归属的水体组的最小延展（km² 等效）

# 同名水道的「同一条河」判据：两条水道要素的最近顶点距离 ≤ 该值即视为相连。
# 瓦片切分 + 低 zoom 简化会让同一条河相邻段落的端点差几公里，所以给到 5 km；
# 而同名但实为两条河的「资福河」之间相隔 400+ km，5 km 足以分开。
RIVER_LINK_TOL_KM = 5.0

# 重点核对名字（报告里逐条给结论）
FOCUS = ("长江", "鄱阳湖", "洪泽湖", "太湖")


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------ 遮罩
def merc_y(lat):
    """Web Mercator 的 y（与 app.js 的 mercY 一致）。"""
    return math.log(math.tan(math.pi / 4 + lat * math.pi / 360))


class Mask:
    """5 小时范围遮罩判定 —— 口径与 build/app.js 的 maskAt 完全一致。

    u0=(lon_left+180)/360, u1=(lon_right+180)/360（来自 elev.json）
    v0=0.5-merc_y(lat_top)/2pi, v1=0.5-merc_y(lat_bot)/2pi
    像素：x=int(((lon+180)/360-u0)/(u1-u0)*N)，y=int((v-v0)/(v1-v0)*N)，N=4096
    灰度像素 >127 = 范围外；≤127 = 圈内；坐标不在图内 = 范围外。
    """

    def __init__(self):
        elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
        self.u0 = (elev["lon_left"] + 180) / 360.0
        self.u1 = (elev["lon_right"] + 180) / 360.0
        self.v0 = 0.5 - merc_y(elev["lat_top"]) / (2 * math.pi)
        self.v1 = 0.5 - merc_y(elev["lat_bot"]) / (2 * math.pi)
        img = Image.open(os.path.join(A, "mask.png")).convert("L")
        self.data = np.asarray(img)
        self.n = int(self.data.shape[0])

    def uv(self, lon, lat):
        u = ((lon + 180) / 360.0 - self.u0) / (self.u1 - self.u0)
        v = (0.5 - merc_y(lat) / (2 * math.pi) - self.v0) / (self.v1 - self.v0)
        return u, v

    def inside(self, lon, lat):
        u, v = self.uv(lon, lat)
        x = int(u * self.n)
        y = int(v * self.n)
        if not (0 <= x < self.n and 0 <= y < self.n):
            return False
        return bool(self.data[y, x] <= 127)


# ------------------------------------------------------------------ 小工具
def pick_name(tags):
    for k in ("name:zh", "name:zh-Hans", "name", "name_int"):
        v = (tags.get(k) or "").strip()
        if v:
            return v
    return None


def median_anchor(pts):
    xs = sorted(p[0] for p in pts)
    ys = sorted(p[1] for p in pts)
    return (xs[len(xs) // 2], ys[len(ys) // 2])


def haversine_km(a, b):
    r = 6371.0088
    la1, lo1, la2, lo2 = map(math.radians, (a[1], a[0], b[1], b[0]))
    dlat, dlon = la2 - la1, lo2 - lo1
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def bbox_dist_km(a, b):
    """两个经纬度包围盒之间的最短距离（km）。"""
    dx = max(0.0, max(a[0] - b[1], b[0] - a[1])) * 111.320 * math.cos(math.radians(
        (max(a[2], b[2]) + min(a[3], b[3])) / 2.0))
    dy = max(0.0, max(a[2] - b[3], b[2] - a[3])) * 110.574
    return math.hypot(dx, dy)


def bbox_of(pts):
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    return (min(lons), max(lons), min(lats), max(lats))


def signed_area_km2(pts):
    if len(pts) < 3:
        return 0.0
    lat0 = sum(p[1] for p in pts) / len(pts)
    kx = 111.320 * math.cos(math.radians(lat0))
    ky = 110.574
    xy = [(p[0] * kx, p[1] * ky) for p in pts]
    s = 0.0
    for i in range(len(xy)):
        x1, y1 = xy[i]
        x2, y2 = xy[(i + 1) % len(xy)]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def group_extent(polys):
    """一组碎块（同一 OSM id）的外接框等效面积（km²）—— 水体「规模」指标。"""
    lons, lats = [], []
    for g in polys:
        gs = g.geoms if hasattr(g, "geoms") else (g,)
        for p in gs:
            for c in p.exterior.coords:
                lons.append(c[0])
                lats.append(c[1])
    if not lons:
        return 0.0
    x0, x1 = min(lons), max(lons)
    y0, y1 = min(lats), max(lats)
    lat0 = (y0 + y1) / 2.0
    w = (x1 - x0) * 111.320 * math.cos(math.radians(lat0))
    h = (y1 - y0) * 110.574
    return math.sqrt(max(w, 0.0) * max(h, 0.0))


def cluster_features(feats, tol_km):
    """把同名水道要素按「最近顶点距离 ≤ tol_km」聚成连通簇（= 同一水体）。

    返回 [[要素下标, ...], ...]。同名不同河的要素天然分到不同簇。
    """
    n = len(feats)
    if n <= 1:
        return [list(range(n))]
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    boxes = [bbox_of(f) for f in feats]
    for i in range(n):
        for j in range(i + 1, n):
            if bbox_dist_km(boxes[i], boxes[j]) > tol_km:
                continue
            close = False
            for p in feats[i]:
                for q in feats[j]:
                    if haversine_km(p, q) <= tol_km:
                        close = True
                        break
                if close:
                    break
            if close:
                union(i, j)
    out = defaultdict(list)
    for i in range(n):
        out[find(i)].append(i)
    return list(out.values())


# ------------------------------------------------------------------ 瓦片扫描
class ZoomData:
    """单个 zoom 的解析结果。"""

    def __init__(self, z, tiles):
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        from shapely.strtree import STRtree

        self.z = z
        self.name_feats = defaultdict(list)    # (kind, name) -> [点序列, ...]
        self.way_feats = defaultdict(list)     # name -> [点序列, ...]
        self.polys, self.keys, self.verts = [], [], []
        self.cls_count = defaultdict(int)
        self.n_name = self.n_way = self.n_water = 0

        for (tx, ty) in tiles:
            p = os.path.join(CACHE, "z%d" % z, "%d_%d_%d.pbf" % (z, tx, ty))
            if not os.path.exists(p) or os.path.getsize(p) <= 200:
                continue
            with open(p, "rb") as f:
                lay = mvt.decode_tile(f.read())

            # ① 有名水体标注锚点（point / multipoint / linestring）
            L = lay.get("water_name")
            if L:
                ext = L["extent"]
                for feat in L["features"]:
                    t = feat["tags"]
                    nm = pick_name(t)
                    cls = (t.get("class") or "")
                    if not nm or cls not in LAKE_CLASSES + RIVER_CLASSES:
                        continue
                    self.cls_count[("water_name", cls)] += 1
                    kind = "lake" if cls in LAKE_CLASSES else "river"
                    for part in feat["parts"]:
                        pts = [mvt.tile_xy_to_lonlat(z, tx, ty, px, py, ext) for px, py in part]
                        if pts:
                            self.name_feats[(kind, nm)].append(pts)
                    self.n_name += 1

            # ② 有名水道线（河 / 运河）
            L = lay.get("waterway")
            if L:
                ext = L["extent"]
                for feat in L["features"]:
                    t = feat["tags"]
                    nm = pick_name(t)
                    if not nm or (t.get("class") or "") not in RIVER_CLASSES:
                        continue
                    self.cls_count[("waterway", t.get("class"))] += 1
                    for part in feat["parts"]:
                        if len(part) < 2:
                            continue
                        pts = [mvt.tile_xy_to_lonlat(z, tx, ty, px, py, ext) for px, py in part]
                        if pts:
                            self.way_feats[nm].append(pts)
                    self.n_way += 1

            # ③ 水体多边形
            L = lay.get("water")
            if L:
                ext = L["extent"]
                for feat in L["features"]:
                    if feat["type"] != mvt.POLYGON:
                        continue
                    t = feat["tags"]
                    cls = (t.get("class") or "")
                    if cls not in LAKE_CLASSES:
                        continue
                    self.cls_count[("water", cls)] += 1
                    osm_id = t.get("id")
                    rings = []
                    for part in feat["parts"]:
                        if len(part) < 3:
                            continue
                        pts = [mvt.tile_xy_to_lonlat(z, tx, ty, px, py, ext) for px, py in part]
                        rings.append((pts, signed_area_km2(pts)))
                    if not rings:
                        continue
                    exteriors = [r for r, s in rings if s > 0]
                    holes = [r for r, s in rings if s <= 0]
                    if not exteriors:
                        exteriors = [rings[0][0]]
                        holes = []
                    for ext_ring in exteriors:
                        if abs(signed_area_km2(ext_ring)) < 0.02:
                            continue
                        poly = Polygon(ext_ring)
                        if not poly.is_valid:
                            poly = poly.buffer(0)
                        if poly.is_empty:
                            continue
                        my_holes = [h for h in holes
                                    if poly.contains(Polygon(h).representative_point())]
                        if my_holes:
                            poly = poly.difference(unary_union([Polygon(h) for h in my_holes]))
                        if poly.is_empty:
                            continue
                        self.polys.append(poly)
                        self.verts.append(ext_ring)
                        self.keys.append(osm_id if osm_id is not None else ("anon", len(self.polys)))
                        self.n_water += 1

        self.tree = STRtree(self.polys) if self.polys else None
        self.g_extent = self._group_extents()
        self.g_idx = defaultdict(list)
        for i, k in enumerate(self.keys):
            self.g_idx[k].append(i)

    def _group_extents(self):
        groups = defaultdict(list)
        for i, k in enumerate(self.keys):
            groups[k].append(i)
        return {k: group_extent([self.polys[i] for i in idxs]) for k, idxs in groups.items()}

    def group_vertices(self, key):
        """某个 OSM id 分组的所有多边形顶点。"""
        out = []
        for i in self.g_idx.get(key, []):
            out.extend(self.verts[i])
        return out

    def group_polys(self, key):
        return [self.polys[i] for i in self.g_idx.get(key, [])]

    def assign_group(self, anchors):
        """名字 → 该名字所在水体多边形的 OSM id 分组键（None = 没找到）。

        归属规则（沿用 make_water_labels.py 的 assign_lakes）：
          ① 锚点落在某多边形内 → 该多边形所属 id 组；
          ② 锚点落不进任何多边形 → 2 km 内取离锚点最近且延展达标的 id 组兜底。
        多个组同时命中（距离 0）时取**延展最大**的那个（挡掉「湖中孤岛」抢走大湖）。
        """
        from shapely.geometry import Point

        if self.tree is None:
            return None
        cand = {}
        for (lon, lat) in anchors:
            pt = Point(lon, lat)
            for i in self.tree.query(pt):
                if self.polys[i].contains(pt):
                    cand[self.keys[i]] = 0.0
            for i in self.tree.query(pt.buffer(FALLBACK_R_DEG)):
                k = self.keys[i]
                if self.g_extent.get(k, 0.0) < CAND_MIN_EXTENT:
                    continue
                d = self.polys[i].distance(pt)
                if d > FALLBACK_R_DEG:
                    continue
                if k not in cand or d < cand[k]:
                    cand[k] = d
        if not cand:
            return None
        return min(cand.items(),
                   key=lambda kv: (round(kv[1], 7), -self.g_extent.get(kv[0], 0.0)))[0]


# ------------------------------------------------------------------ 候选点收集
def collect_candidates(kind, name, anchor, zooms, tol_km):
    """收集某条水系标注的候选点。

    返回 (cands, rejected)：
      cands    —— 属于「同一水体」的候选点 [(lon, lat, 来源), ...]
      rejected —— 同名但属于别的水体的候选点 [(lon, lat, 来源), ...]（仅供报告复核）
    """
    from shapely.geometry import Point

    kcls = "lake" if kind == 0 else "river"
    cands, rejected = [], []

    if kcls == "lake":
        for zd in zooms:
            feats = zd.name_feats.get((kcls, name), [])
            if not feats:
                continue
            key = zd.assign_group([median_anchor(p) for p in feats])
            if key is None:
                # 瓦片里没有该水体的面（低 zoom 丢了小湖几何）→ 只能靠锚点要素点
                for pts in feats:
                    cands.extend((p[0], p[1], "water_name") for p in pts)
                continue
            gpolys = zd.group_polys(key)
            for pts in zd.group_vertices(key):
                cands.append((pts[0], pts[1], "water_polygon"))
            for pts in feats:
                for p in pts:
                    pt = Point(p[0], p[1])
                    hit = any(g.contains(pt) or g.distance(pt) <= FALLBACK_R_DEG
                              for g in gpolys)
                    (cands if hit else rejected).append((p[0], p[1], "water_name"))
    else:
        # 河：把 z10 / z12 的同名水道要素放在一起聚类（跨 zoom 才能连上同一条河），
        # 再取「原锚点所在的那一簇」。
        feats = []
        for zd in zooms:
            for pts in zd.way_feats.get(name, []):
                feats.append(pts)
        if feats:
            clusters = cluster_features(feats, tol_km)
            # 原锚点所在的簇 = 含离锚点最近的那条要素的簇
            best_i, best_d = None, None
            for i, pts in enumerate(feats):
                d = min(haversine_km(p, anchor) for p in pts)
                if best_d is None or d < best_d:
                    best_i, best_d = i, d
            own = set()
            for cl in clusters:
                if best_i in cl:
                    own = set(cl)
                    break
            for i, pts in enumerate(feats):
                tgt = cands if i in own else rejected
                for p in pts:
                    tgt.append((p[0], p[1], "waterway"))
            # water_name 图层里 class=river 的同名要素点：只在与本簇相连时采纳
            own_pts = [p for i in own for p in feats[i]]
            for zd in zooms:
                for pts in zd.name_feats.get((kcls, name), []):
                    for p in pts:
                        if own_pts and min(haversine_km(p, q) for q in own_pts) <= tol_km:
                            cands.append((p[0], p[1], "water_name"))
                        else:
                            rejected.append((p[0], p[1], "water_name"))
    return cands, rejected


def analyse(labels, mask, zooms, tol_km):
    """逐条判定：保留 / 移位 / 隐藏。返回结果字典。"""
    region_items = []
    detail = {}
    hidden_list = []
    n_inside = n_moved = n_hidden = 0

    for (kind, lon, lat, name, rank) in labels:
        anchor = (lon, lat)
        in_anchor = mask.inside(lon, lat)
        cands, rejected = collect_candidates(kind, name, anchor, zooms, tol_km)
        in_cands = [c for c in cands if mask.inside(c[0], c[1])]
        in_rej = [c for c in rejected if mask.inside(c[0], c[1])]
        rec = {"kind": kind, "name": name, "rank": rank, "anchor": anchor,
               "anchor_inside": in_anchor,
               "n_cands": len(cands), "n_in_cands": len(in_cands),
               "n_rejected": len(rejected), "n_in_rejected": len(in_rej),
               "src": dict((s, sum(1 for c in cands if c[2] == s))
                           for s in set(c[2] for c in cands))}
        if in_anchor:
            n_inside += 1
            rec["action"] = "keep"
        elif in_cands:
            best = min(in_cands,
                       key=lambda c: (haversine_km((c[0], c[1]), anchor), c[0], c[1]))
            n_moved += 1
            rec["action"] = "move"
            rec["rep"] = (best[0], best[1])
            rec["rep_src"] = best[2]
            rec["move_km"] = haversine_km((best[0], best[1]), anchor)
            rec["n_in_rejected"] = len(in_rej)
            region_items.append([kind, name, round(best[0], 5), round(best[1], 5)])
        else:
            n_hidden += 1
            rec["action"] = "hide"
            rec["n_in_rejected"] = len(in_rej)
            hidden_list.append((kind, name, rank, len(cands), len(in_rej)))
        detail[(kind, name)] = rec

    assert n_inside + n_moved + n_hidden == len(labels), \
        (n_inside, n_moved, n_hidden, len(labels))
    return {"items": region_items, "detail": detail, "hidden": hidden_list,
            "n_inside": n_inside, "n_moved": n_moved, "n_hidden": n_hidden}


# ------------------------------------------------------------------ 主流程
def load_zooms():
    """离线扫描 z10 全网格 + z12 已有瓦片。"""
    at = json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))
    grid10 = [(x, y)
              for x in range(at["x_min"], at["x_max"] + 1)
              for y in range(at["y_min"], at["y_max"] + 1)]
    tiles10 = [t for t in grid10
               if os.path.exists(os.path.join(CACHE, "z10", "%d_%d_%d.pbf" % (10, t[0], t[1])))]
    z12dir = os.path.join(CACHE, "z12")
    tiles12 = []
    if os.path.isdir(z12dir):
        for fn in os.listdir(z12dir):
            if not fn.endswith(".pbf"):
                continue
            parts = fn[:-4].split("_")
            if len(parts) == 3 and parts[0] == "12":
                tiles12.append((int(parts[1]), int(parts[2])))
    tiles12.sort()
    log("离线瓦片：z10 %d/%d 块（atlas 网格 x %d..%d / y %d..%d），z12 %d 块"
        % (len(tiles10), len(grid10), at["x_min"], at["x_max"],
           at["y_min"], at["y_max"], len(tiles12)))
    zooms = []
    for z, tiles in ((10, tiles10), (12, tiles12)):
        if not tiles:
            continue
        zd = ZoomData(z, tiles)
        log("z%d：锚点要素 %d / 水道段 %d / 水体多边形 %d" % (z, zd.n_name, zd.n_way, zd.n_water))
        for k in sorted(zd.cls_count):
            log("    %s %s=%d" % (k[0], k[1], zd.cls_count[k]))
        zooms.append(zd)
    return zooms


def main():
    os.makedirs(REPORTS, exist_ok=True)
    mask = Mask()
    log("遮罩 %dx%d（灰度像素 >127 = 范围外）" % (mask.n, mask.n))

    labels = json.load(open(os.path.join(A, "water_labels.json"), encoding="utf-8"))["items"]
    n_lake = sum(1 for i in labels if i[0] == 0)
    n_river = sum(1 for i in labels if i[0] == 1)
    log("water_labels.json：%d 条（湖 %d / 河 %d）" % (len(labels), n_lake, n_river))

    zooms = load_zooms()
    tol = RIVER_LINK_TOL_KM
    for i, a in enumerate(sys.argv):
        if a == "--tol" and i + 1 < len(sys.argv):
            tol = float(sys.argv[i + 1])
    log("同名水道「同一条河」连接容差：%.1f km" % tol)

    res = analyse(labels, mask, zooms, tol)
    region_items = res["items"]
    detail = res["detail"]

    # --- 落盘
    out_path = os.path.join(A, "water_region.json")
    with io.open(out_path, "w", encoding="utf-8") as f:
        json.dump({"items": region_items}, f, ensure_ascii=False, separators=(",", ":"))
    log("\n已写 %s（%d 条）" % (out_path, len(region_items)))

    # --- 报告
    n_inside, n_moved, n_hidden = res["n_inside"], res["n_moved"], res["n_hidden"]
    lines = []
    ap = lines.append
    ap("=" * 78)
    ap("水系标注 · 5h 遮罩圈内代表点 —— 统计与自查")
    ap("生成脚本：build/make_water_region.py（完全离线，只读 build/cache/mvt）")
    ap("=" * 78)
    ap("")
    ap("【口径】")
    ap("  遮罩判定与 build/app.js 的 maskAt 一致：u=(lon+180)/360, v=0.5-merc_y(lat)/2pi,")
    ap("  按 elev.json 的图幅归一化到 mask.png 的 %d 像素；灰度像素 >127 = 范围外，" % mask.n)
    ap("  ≤127 = 圈内，坐标不在图内 = 范围外。")
    ap("  候选点只取「同一水体」的部分：")
    ap("    · 湖：water 图层里该名字对应水体多边形（OSM id 分组）的顶点 + 落在该多边形")
    ap("      内或 2 km 内的 water_name 要素点（归属沿用 assign_lakes：锚点入多边形 →")
    ap("      该 id 组；否则 2 km 内最近且延展达标者兜底）。")
    ap("    · 河：waterway 图层里与原锚点相连（最近顶点距离 ≤ %.0f km）的那一簇要素的顶点。" % tol)
    ap("      同名但不相连的是**另一条河**（例：赣西的「资福河」与苏中的「资福河」相距")
    ap("      400+ km），只记入「同名不同水体」复核清单，不作为代表点。")
    ap("")
    ap("【总览】")
    ap("  water_labels.json 总条数              ：%d（湖 %d / 河 %d）"
       % (len(labels), n_lake, n_river))
    ap("  ├ 原锚点本就在圈内（原样保留）      ：%d" % n_inside)
    ap("  ├ 原锚点在圈外、圈内找到代表点（移位）：%d" % n_moved)
    ap("  └ 原锚点在圈外、圈内无代表点（整条隐藏）：%d" % n_hidden)
    ap("  写出 regions/sh/assets/water_region.json    ：%d 条 [kind, name, inLon, inLat]" % len(region_items))
    ap("")
    ap("【自查 1】交叉核对不重不漏")
    ap("  圈内 %d + 有代表点 %d + 无代表点 %d = %d  （总条数 %d）→ %s"
       % (n_inside, n_moved, n_hidden, n_inside + n_moved + n_hidden, len(labels),
          "一致 ✓" if n_inside + n_moved + n_hidden == len(labels) else "不一致 ✗"))
    ap("  water_region.json 条数 %d == 有代表点条数 %d → %s"
       % (len(region_items), n_moved,
          "一致 ✓" if len(region_items) == n_moved else "不一致 ✗"))
    dup = {}
    for it in region_items:
        dup[(it[0], it[1])] = dup.get((it[0], it[1]), 0) + 1
    dups = [k for k, v in dup.items() if v > 1]
    ap("  同一 kind+name 重复条目：%d → %s" % (len(dups), "无 ✓" if not dups else str(dups)))
    bad = [nm for (k, nm), rec in detail.items()
           if rec["action"] == "move" and rec["anchor_inside"]]
    ap("  region 里原锚点仍在圈内的条目：%d → %s"
       % (len(bad), "无 ✓" if not bad else str(bad)))
    out_of = [nm for (k, nm), rec in detail.items()
              if rec["action"] == "move" and not mask.inside(rec["rep"][0], rec["rep"][1])]
    ap("  region 里代表点落在圈外的条目：%d → %s"
       % (len(out_of), "无 ✓" if not out_of else str(out_of)))
    ap("")
    ap("【自查 2】重点名字逐条结论")
    for nm in FOCUS:
        hits = [(k, n2, d) for (k, n2), d in detail.items() if n2 == nm]
        if not hits:
            ap("  %-6s —— 不在 water_labels.json 里" % nm)
            continue
        for kind, name, rec in hits:
            ap("  %-6s（%s rank%d）" % (nm, "湖" if kind == 0 else "河", rec["rank"]))
            ap("      原锚点 (%.5f, %.5f)：%s"
               % (rec["anchor"][0], rec["anchor"][1],
                  "圈内 ✓" if rec["anchor_inside"] else "圈外 ✗"))
            ap("      同一水体的候选点 %d 个（%s），其中圈内 %d 个"
               % (rec["n_cands"],
                  "、".join("%s %d" % (k, v) for k, v in sorted(rec["src"].items())) or "无",
                  rec["n_in_cands"]))
            if rec["action"] == "move":
                r = rec["rep"]
                ap("      → 代表点 (%.5f, %.5f)（来源 %s），位移 %.1f km"
                   % (r[0], r[1], rec["rep_src"], rec["move_km"]))
            elif rec["action"] == "hide":
                ap("      → 圈内无代表点 ⇒ 5h 遮罩开启时整条隐藏")
            else:
                ap("      → 原锚点已在圈内，不移位")
    ap("")
    ap("【自查 3】原锚点圈外且无圈内代表点 ⇒ 5h 遮罩开启时隐藏（共 %d 条）" % n_hidden)
    if res["hidden"]:
        for (kind, name, rank, nc, nr) in res["hidden"]:
            ap("  [%s] rank%-2d %-22s 原锚点圈外，同一水体候选点 %d 个但圈内 0 个 ⇒ 隐藏"
               % ("湖" if kind == 0 else "河", rank, name, nc))
    else:
        ap("  （无）")
    ap("")
    ap("【移位明细】（%d 条，按位移从小到大）" % n_moved)
    moves = [(d["move_km"], k, n2, d["anchor"], d["rep"], d["rep_src"])
             for (k, n2), d in detail.items() if d["action"] == "move"]
    moves.sort()
    for (km, kind, name, a, r, src) in moves:
        ap("  [%s] %-22s (%.5f, %.5f) → (%.5f, %.5f)  位移 %7.1f km  来源 %s"
           % ("湖" if kind == 0 else "河", name, a[0], a[1], r[0], r[1], km, src))
    ap("")
    ap("【附录】同名但属于别的水体的圈内候选点（仅供复核，未采用）")
    rej = [(k, n2, d) for (k, n2), d in detail.items() if d.get("n_in_rejected")]
    if rej:
        ap("  共 %d 条：水体的「圈外锚点」与「圈内同名另一水体」并存，按同一水体口径不移动。" % len(rej))
        for kind, name, d in sorted(rej, key=lambda t: -(t[2].get("move_km") or 0)):
            ap("    [%s] %-22s 同名另一水体的圈内点 %d 个"
               % ("湖" if kind == 0 else "河", name, d["n_in_rejected"]))
    else:
        ap("  （无）")

    rep_path = os.path.join(REPORTS, "water_region.txt")
    with io.open(rep_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    log("已写 %s" % rep_path)

    log("")
    log("总条数 %d = 圈内 %d + 有代表点 %d + 无代表点 %d"
        % (len(labels), n_inside, n_moved, n_hidden))


if __name__ == "__main__":
    main()
