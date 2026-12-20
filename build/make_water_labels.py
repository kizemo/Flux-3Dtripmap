"""生成「水系名称标注」图层（湖泊 / 河流名称）—— regions/sh/assets/water_labels.json。

数据源：OpenFreeMap 矢量瓦片（OpenMapTiles schema），与本项目 roads/places/road_labels
同源（z10 全网格 + z12 定向补采）：

  water_name  图层 —— 有名水体的**标注锚点**（point / multipoint / linestring）。
                 OSM 只给够大、能上图的湖/河挂名 ⇒ 天然就是「主要水体」。
  water       图层 —— 水体**多边形**，带 OSM `id`（同一水体的跨瓦片分片 id 相同）。
  waterway    图层 —— 有名**水道线**（长江 / 钱塘江 / 京杭大运河 …）。

为什么要有 z12 补采：
  z10 标签层只收录 198 个湖名 / 约 2000 个河名，知名水系里 **京杭大运河、秦淮河、
  阳澄湖、奎湖、外龙窝湖** 等在 z10 拿不到名字（几何在、名字没挂）。对 30 个重点
  位置补抓 z12 的 3×3 邻域瓦片，把名字补齐。

面积口径：
  · 多边形按 OSM `id` 在同一 zoom 内跨瓦片聚合 —— 同 id 分片求和即该水体总面积。
  · 水体 → 名称的归属用「**所有锚点投票**」：逐个锚点找包含它的多边形，命中次数
    最多的 id 胜出（找不到容器才退化为最近邻，标记为估算）。
    早期版本用「多边形质心 → 最近锚点」归属，会把淀山湖的水算到白蚬湖头上、
    把阳澄湖算到蠡湖头上，已废弃。

长度口径：waterway 图层同名线要素长度求和（同一水系跨瓦片分段累加）。

用法：
  python make_water_labels.py            # 写 regions/sh/assets/water_labels.json
  python make_water_labels.py --report   # 只打印候选分布，不写文件
"""
import io
import json
import math
import os
import sys
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
LOGS = os.path.join(B, "logs")
CACHE = os.path.join(B, "cache", "mvt")

sys.path.insert(0, B)
import mvt  # noqa: E402

TILEJSON = "https://tiles.openfreemap.org/planet"
UA = {"User-Agent": "SH-tripmap-build/1.0 (personal 3D travel map build)"}

# 湖泊规模用「延展 extent」而不是面积：低 zoom 瓦片把大湖简化成细碎多边形，
# 太湖 22 块碎片加起来只有 251 km²（真实约 2513 km²），按面积排会把太湖压到中游。
# extent = 相邻碎块聚类后的外接框等效面积（km²），与真实规模同序且稳定。
MIN_EXTENT = 1.0               # 延展下限（km² 等效），滤掉小水塘
MIN_LEN = 18.0                 # km，同名河流总长度下限
EXTENT_RANK = (40.0, 12.0)     # 延展：≥40 → rank0，≥12 → rank1
LEN_RANK = (120.0, 45.0)       # km： ≥120 → rank0，≥45  → rank1
MAX_NAMES = 260                # 每类最多多少条
NEAR_R = 0.20                  # 旧口径遗留（相邻聚类），保留占位
FALLBACK_R_DEG = 0.02         # 名称归属兜底半径（度，约 2 km）
CAND_MIN_EXTENT = 0.8         # 可被归属的水体组的最小延展（挡掉湖中孤岛）

LAKE_CLASSES = ("lake", "pond", "reservoir", "water", "oxbow", "playa")
RIVER_CLASSES = ("river", "canal")

# z12 补采点位：z10 拿不到名字的知名水系 / 重要水道（lon, lat）
Z12_POINTS = [
    (116.90, 30.85), (116.95, 30.70), (118.48, 31.52), (118.55, 31.20),
    (118.42, 31.28), (117.70, 31.05), (120.78, 31.43), (118.60, 33.30),
    (117.45, 31.60), (116.30, 30.03), (119.02, 29.62), (120.96, 31.12),
    (119.35, 32.86), (118.18, 34.14), (120.37, 31.09), (116.25, 29.14),
    (118.79, 32.04), (120.56, 31.31), (120.35, 31.85), (120.30, 32.40),
    (120.28, 31.60), (120.45, 31.15), (120.25, 30.55), (121.50, 31.22),
    (121.40, 29.62), (118.60, 32.30), (117.84, 29.75), (119.90, 33.20),
    (120.40, 30.31), (118.97, 27.82),
]


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------ 瓦片
def atlas_grid():
    at = json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))
    return at["z"], at["x_min"], at["x_max"], at["y_min"], at["y_max"], at["bbox"]


def tile_template():
    p = os.path.join(CACHE, "_tilejson.json")
    if os.path.exists(p) and os.path.getsize(p) > 50:
        try:
            return json.load(open(p, encoding="utf-8"))["tiles"][0]
        except Exception:                                          # noqa: BLE001
            pass
    os.makedirs(CACHE, exist_ok=True)
    req = urllib.request.Request(TILEJSON, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        tj = json.loads(r.read().decode("utf-8"))
    with open(p, "w", encoding="utf-8") as f:
        json.dump(tj, f, ensure_ascii=False)
    return tj["tiles"][0]


def fetch_tile(tpl, z, x, y):
    """返回 (path | None, kind)：kind ∈ {'ok','empty','error'}。

    'empty' = HTTP 200 但响应体 ≤200 字节 —— 该瓦片无要素（多为纯海面），不是错误。
    """
    sub = os.path.join(CACHE, "z%d" % z)
    p = os.path.join(sub, "%d_%d_%d.pbf" % (z, x, y))
    if os.path.exists(p) and os.path.getsize(p) > 200:
        return p, "ok"
    em = p + ".empty"          # 空瓦片标记：避免每轮重复下载同一批海面瓦片
    if os.path.exists(em):
        return None, "empty"
    url = tpl.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y))
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
            if len(raw) > 200:
                os.makedirs(sub, exist_ok=True)
                with open(p, "wb") as f:
                    f.write(raw)
                return p, "ok"
            os.makedirs(sub, exist_ok=True)
            with open(em, "wb") as f:
                f.write(b"1")
            return None, "empty"
        except Exception as e:                                    # noqa: BLE001
            log("  ! %d/%d/%d %s" % (z, x, y, str(e)[:70]))
            time.sleep(2.0 * (k + 1))
    return None, "error"


def deg2tile(z, lon, lat):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(math.radians(lat)) + 1.0 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def ensure_tiles(z, x0, x1, y0, y1, tpl):
    todo = [(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    have = sum(1 for (z_, x, y) in todo
               if os.path.exists(os.path.join(CACHE, "z%d" % z, "%d_%d_%d.pbf" % (z_, x, y)))
               and os.path.getsize(os.path.join(CACHE, "z%d" % z, "%d_%d_%d.pbf" % (z_, x, y))) > 200)
    log("z%d 瓦片 %d 块，已有 %d 块，需下载 %d 块" % (z, len(todo), have, len(todo) - have))
    if have < len(todo):
        res = []

        def job(t):
            res.append((t, fetch_tile(tpl, *t)[1]))

        with ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(job, todo))
        empty = sorted(t for t, k in res if k == "empty")
        error = sorted(t for t, k in res if k == "error")
        os.makedirs(LOGS, exist_ok=True)
        with io.open(os.path.join(LOGS, "water_tile_empty_z%d.txt" % z), "w", encoding="utf-8") as f:
            for t in empty:
                f.write("%d %d %d\n" % t)
        with io.open(os.path.join(LOGS, "water_tile_fail_z%d.txt" % z), "w", encoding="utf-8") as f:
            for t in error:
                f.write("%d %d %d\n" % t)
        log("z%d 下载完成：空瓦片 %d 块（无要素，多为海面）、真正失败 %d 块"
            % (z, len(empty), len(error)))
    return todo


# ------------------------------------------------------------------ 几何
def signed_area_km2(pts):
    """有符号面积（km²）。逆时针为正（lon/lat 平面）。"""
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


def haversine_km(a, b):
    r = 6371.0088
    la1, lo1, la2, lo2 = map(math.radians, (a[1], a[0], b[1], b[0]))
    dlat, dlon = la2 - la1, lo2 - lo1
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def path_len_km(pts):
    return sum(haversine_km(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def mid_of(pts):
    if len(pts) < 2:
        return pts[0] if pts else (0.0, 0.0)
    total = path_len_km(pts)
    acc = 0.0
    for i in range(len(pts) - 1):
        seg = haversine_km(pts[i], pts[i + 1])
        if acc + seg >= total / 2.0:
            t = (total / 2.0 - acc) / seg if seg > 0 else 0.0
            t = min(max(t, 0.0), 1.0)
            return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
                    pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
        acc += seg
    return pts[-1]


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


# ------------------------------------------------------------------ 采集
def parse_tiles(z, tiles):
    """解析一组瓦片 → (anchors, ways, pieces, id_area, stats)。"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    anchors = defaultdict(list)
    anchors_river = defaultdict(list)
    ways = {}
    pieces = []
    keys = []
    id_area = defaultdict(float)
    n_water = n_name = n_way = 0

    for (tx, ty) in tiles:
        p = os.path.join(CACHE, "z%d" % z, "%d_%d_%d.pbf" % (z, tx, ty))
        if not os.path.exists(p) or os.path.getsize(p) <= 200:
            continue
        with open(p, "rb") as f:
            lay = mvt.decode_tile(f.read())

        # ① 有名水体锚点
        L = lay.get("water_name")
        if L:
            ext = L["extent"]
            for feat in L["features"]:
                t = feat["tags"]
                nm = pick_name(t)
                cls = (t.get("class") or "")
                if not nm or cls not in LAKE_CLASSES + RIVER_CLASSES:
                    continue
                pts = []
                for part in feat["parts"]:
                    pts.extend(mvt.tile_xy_to_lonlat(z, tx, ty, px, py, ext) for px, py in part)
                if not pts:
                    continue
                # 该要素可能是 POINT / MultiPoint / LINESTRING（OSM 标注锚点），
                # 取所有点的经纬度中位数作为锚点 —— 比取首点更接近水体中心。
                if cls in LAKE_CLASSES:
                    anchors[nm].append(median_anchor(pts))
                else:
                    anchors_river[nm].append(median_anchor(pts))
                n_name += 1

        # ② 水体多边形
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
                    # 绕向与预期相反（极少见）：全部当外环，洞不扣。
                    exteriors = [rings[0][0]]
                    holes = []
                for ext_ring in exteriors:
                    area_km2 = abs(signed_area_km2(ext_ring))
                    if area_km2 < 0.02:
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
                    pieces.append(poly)
                    key = osm_id if osm_id is not None else ("anon", len(pieces))
                    keys.append(key)
                    id_area[key] += area_km2
                    n_water += 1

        # ③ 有名水道
        L = lay.get("waterway")
        if L:
            ext = L["extent"]
            for feat in L["features"]:
                t = feat["tags"]
                nm = pick_name(t)
                if not nm or (t.get("class") or "") not in RIVER_CLASSES:
                    continue
                for part in feat["parts"]:
                    if len(part) < 2:
                        continue
                    pts = [mvt.tile_xy_to_lonlat(z, tx, ty, px, py, ext) for px, py in part]
                    ln = path_len_km(pts)
                    if ln <= 0:
                        continue
                    rec = ways.setdefault(nm, {"len": 0.0, "longest": 0.0, "anchor": None})
                    rec["len"] += ln
                    if ln > rec["longest"]:
                        rec["longest"] = ln
                        rec["anchor"] = mid_of(pts)
                    n_way += 1

    stats = (n_name, n_water, n_way)
    return anchors, anchors_river, ways, pieces, id_area, stats, keys


def _group_extent(polys):
    """一组碎块（同一 OSM id）的外接框等效面积（km²）—— 作为水体「规模」指标。"""
    lons = []
    lats = []
    for g in polys:
        gs = g.geoms if hasattr(g, "geoms") else (g,)   # buffer(0) 可能吐出 MultiPolygon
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


def assign_lakes(anchors, pieces, keys, id_area):
    """名称 → OSM id 碎块组 → 规模延展（extent）+ 参考面积（area）。

    规模口径
      低 zoom 瓦片把大湖简化成细碎多边形：太湖 id=2253066 共 22 块，碎片面积之和
      只有真实面积的 ~1/10（251 vs 2513 km²），但**碎片铺满整个湖**
      （该 id 外接框延展 62.4 km²，与真实外接框一致）⇒ 规模用「同 id 碎块组的
      外接框等效面积」，不用碎片面积之和。

    名称归属
      ① 锚点落在某多边形内 → 该多边形所属 id 组；
      ② 锚点落不进任何多边形（湖心空隙 / 锚点落在湖中小岛上）→ 在 15 km 内取
         **离锚点最近**且延展达标的 id 组兜底，标 [估]。
      ③ 湖中孤岛这类延展不足 3 km² 的小组会被排除，免得把太湖的锚点判给 0.4 km² 的小岛。
    """
    from shapely.geometry import Point
    from shapely.strtree import STRtree

    if not pieces:
        return {}, 0
    tree = STRtree(pieces)

    groups = defaultdict(list)
    for i, k in enumerate(keys):
        groups[k].append(i)
    g_extent = {}
    for k, idxs in groups.items():
        g_extent[k] = _group_extent([pieces[i] for i in idxs])

    out = {}
    est = 0
    for nm, pts in anchors.items():
        if not pts:
            continue
        anc = median_anchor(pts)

        inside = set()
        cand = {}
        for (lon, lat) in pts:
            pt = Point(lon, lat)
            for i in tree.query(pt):
                if pieces[i].contains(pt):
                    inside.add(keys[i])
            for i in tree.query(pt.buffer(FALLBACK_R_DEG)):
                k = keys[i]
                if g_extent.get(k, 0.0) < CAND_MIN_EXTENT:
                    continue
                d = pieces[i].distance(pt)
                if d > FALLBACK_R_DEG:
                    continue
                if k not in cand or d < cand[k]:
                    cand[k] = d
        if cand:
            best = min(cand.items(), key=lambda kv: (round(kv[1], 7), -g_extent.get(kv[0], 0.0)))[0]
            estimated = best not in inside
            ext = g_extent.get(best, 0.0)
            area = id_area.get(best, 0.0)
        else:
            # OSM 挂名但瓦片里没有对应水面几何（小湖在低 zoom 被丢掉几何）：
            # 规模未知 ⇒ extent=0，仍按真实锚点标注，但降为最低优先级，
            # 绝不冒用邻近大湖的规模（v2 就是栽在这里）。
            best = None
            estimated = True
            ext = 0.0
            area = 0.0
        out[nm] = {"name": nm, "area": area, "extent": ext,
                   "anchor": anc, "estimated": estimated}
        if estimated:
            est += 1
    return out, est


def collect():
    z, x0, x1, y0, y1, bb = atlas_grid()
    log("bbox = %s  z10 网格 x %d..%d y %d..%d" % (bb, x0, x1, y0, y1))
    tpl = tile_template()

    tiles10 = [(x, y) for (_z, x, y) in ensure_tiles(z, x0, x1, y0, y1, tpl)]
    anchors10, anchors_r10, ways10, pieces10, id_area10, st10, keys10 = parse_tiles(z, tiles10)
    log("z10：锚点 %d / 水体要素 %d / 有名水道段 %d / 多边形 %d"
        % (st10[0], st10[1], st10[2], len(pieces10)))

    # --- z10：湖归属（keys 与 pieces 在 parse_tiles 里同步追加，严格同序）
    assert len(keys10) == len(pieces10), (len(keys10), len(pieces10))
    lakes10, est10 = assign_lakes(anchors10, pieces10, keys10, id_area10)
    log("z10 湖候选 %d（估算 %d）" % (len(lakes10), est10))

    # z12 定向补采（每个点位抓 3×3 邻域）
    # 自举：z10 里「锚点没落进自己水面几何」的湖名（规模靠猜的），再补采一轮 z12
    # 精确几何 —— 否则小湖会冒用邻近大湖的规模（蠡湖 → 太湖、内青岚湖 → 鄱阳湖）。
    z12 = 12
    extra = []
    for nm, rec in sorted(lakes10.items(), key=lambda kv: -kv[1]["extent"]):
        if rec["estimated"] and len(extra) < 60:
            extra.append(rec["anchor"])
    log("z10 估算湖名 %d 个 → 追加 z12 补采点位 %d 个"
        % (sum(1 for r in lakes10.values() if r["estimated"]), len(extra)))
    pts12 = set()
    for (lon, lat) in list(Z12_POINTS) + extra:
        bx, by = deg2tile(z12, lon, lat)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                pts12.add((bx + dx, by + dy))
    tiles12 = sorted(pts12)
    have12 = sum(1 for (tx, ty) in tiles12
                 if os.path.exists(os.path.join(CACHE, "z%d" % z12, "%d_%d_%d.pbf" % (z12, tx, ty)))
                 and os.path.getsize(os.path.join(CACHE, "z%d" % z12, "%d_%d_%d.pbf" % (z12, tx, ty))) > 200)
    log("z12 补采瓦片 %d 块，已有 %d 块" % (len(tiles12), have12))
    if have12 < len(tiles12):
        res = []

        def job(t):
            res.append((t, fetch_tile(tpl, z12, t[0], t[1])[1]))

        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(job, tiles12))
        err = [t for t, k in res if k == "error"]
        log("z12 补采完成：真正失败 %d 块" % len(err))
    anchors12, anchors_r12, ways12, pieces12, id_area12, st12, keys12 = parse_tiles(z12, tiles12)
    log("z12：锚点 %d / 水体要素 %d / 有名水道段 %d / 多边形 %d"
        % (st12[0], st12[1], st12[2], len(pieces12)))

    assert len(keys12) == len(pieces12), (len(keys12), len(pieces12))
    lakes12, est12 = assign_lakes(anchors12, pieces12, keys12, id_area12)
    log("z12 湖候选 %d（估算 %d）" % (len(lakes12), est12))

    lakes = {}
    for src in (lakes10, lakes12):
        for nm, rec in src.items():
            if nm not in lakes or rec["extent"] > lakes[nm]["extent"]:
                lakes[nm] = rec

    # --- 河：长度 z10 优先，z12 补缺
    rivers = {}
    for nm, rec in ways10.items():
        rivers[nm] = dict(rec)
    for nm, rec in ways12.items():
        if nm not in rivers or rec["len"] > rivers[nm]["len"]:
            rivers[nm] = dict(rec)
    return list(lakes.values()), rivers


def main():
    report_only = "--report" in sys.argv
    lakes, rivers = collect()

    la = sorted(lakes, key=lambda r: -r["extent"])
    rv = sorted(rivers.items(), key=lambda kv: -kv[1]["len"])
    log("\n=== 湖泊候选（前 70，按延展 km² 等效） ===")
    for r in la[:70]:
        log("  ext %8.1f  area %9.2f  %-16s (%.4f, %.4f)%s"
            % (r["extent"], r["area"], r["name"], r["anchor"][0], r["anchor"][1],
               "  [估]" if r["estimated"] else ""))
    log("\n=== 河流候选（前 70，按同名总长 km） ===")
    for nm, r in rv[:70]:
        log("  %9.2f  %-16s (%.4f, %.4f)"
            % (r["len"], nm, r["anchor"][0], r["anchor"][1]))

    os.makedirs(LOGS, exist_ok=True)
    with io.open(os.path.join(LOGS, "water_candidates.tsv"), "w", encoding="utf-8") as f:
        f.write("kind\textent\tarea\tname\tlon\tlat\testimated\n")
        for r in la:
            f.write("lake\t%.3f\t%.3f\t%s\t%.5f\t%.5f\t%d\n"
                    % (r["extent"], r["area"], r["name"], r["anchor"][0], r["anchor"][1],
                       1 if r["estimated"] else 0))
        for nm, r in rv:
            a = r["anchor"] or (0.0, 0.0)
            f.write("river\t%.3f\t%.3f\t%s\t%.5f\t%.5f\t0\n"
                    % (r["len"], r["len"], nm, a[0], a[1]))

    def rank_lake(e):
        return 0 if e >= EXTENT_RANK[0] else (1 if e >= EXTENT_RANK[1] else 2)

    def rank_river(L):
        return 0 if L >= LEN_RANK[0] else (1 if L >= LEN_RANK[1] else 2)

    items = []
    nl = nr = 0
    for r in la:
        if (r["extent"] > 0 and r["extent"] < MIN_EXTENT) or nl >= MAX_NAMES:
            continue
        items.append([0, round(r["anchor"][0], 5), round(r["anchor"][1], 5), r["name"], rank_lake(r["extent"])])
        nl += 1
    for nm, r in rv:
        if r["len"] < MIN_LEN or nr >= MAX_NAMES or not r["anchor"]:
            continue
        items.append([1, round(r["anchor"][0], 5), round(r["anchor"][1], 5), nm, rank_river(r["len"])])
        nr += 1

    cnt = {}
    for it in items:
        k = "%s_r%d" % ("lake" if it[0] == 0 else "river", it[4])
        cnt[k] = cnt.get(k, 0) + 1
    out = {"source": "openfreemap-vector-tiles", "items": items}
    if report_only:
        log("\n[report 模式] 湖泊 %d / 河流 %d；分级 %s" % (nl, nr, cnt))
        log("[report 模式] 不写 %s" % os.path.join(A, "water_labels.json"))
        return
    os.makedirs(A, exist_ok=True)
    with io.open(os.path.join(A, "water_labels.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    log("\n已写 %s（湖泊 %d / 河流 %d；分级 %s）"
        % (os.path.join(A, "water_labels.json"), nl, nr, cnt))


if __name__ == "__main__":
    main()
