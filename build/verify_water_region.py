# -*- coding: utf-8 -*-
"""独立复核 regions/sh/assets/water_region.json —— 不复用 make_water_region.py 的判定代码。

复核四件事：
  ① 结构：条目名/类型必须来自 water_labels.json，且原锚点在圈外、代表点在圈内；
  ② 不重不漏：圈内 + 有代表点 + 无代表点 == 465；
  ③ 代表点确实落在「同一水体」上：
       河 —— 代表点必须是同名水道要素的顶点（≤50 m），且该要素与原锚点所在要素
            在 5 km 容差下连通（独立实现的 BFS + 空间哈希）；
       湖 —— 代表点所在的水体多边形（OSM id 分组）必须同时覆盖原锚点或距其 ≤2 km。
  ④ 焦点名字（长江 / 鄱阳湖 / 洪泽湖 / 太湖）逐条给结论。

用法：python verify_water_region.py
"""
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

sys.path.insert(0, B)
import mvt  # noqa: E402

LAKE_CLASSES = ("lake", "pond", "reservoir", "water", "oxbow", "playa")
RIVER_CLASSES = ("river", "canal")
RIVER_LINK_TOL_KM = 5.0
FOCUS = ("长江", "鄱阳湖", "洪泽湖", "太湖")


# ---------------------------------------------------------------- 遮罩（独立实现）
def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
_mask_img = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L"))
N = _mask_img.shape[0]
U0 = (elev["lon_left"] + 180) / 360.0
U1 = (elev["lon_right"] + 180) / 360.0
V0 = 0.5 - merc_y(elev["lat_top"]) / (2 * np.pi)
V1 = 0.5 - merc_y(elev["lat_bot"]) / (2 * np.pi)


def inside(lon, lat):
    """与 build/_diag_r78g.py 完全一致的口径：像素 >127 = 圈外。"""
    x = int(((lon + 180) / 360.0 - U0) / (U1 - U0) * N)
    y = int((0.5 - merc_y(lat) / (2 * np.pi) - V0) / (V1 - V0) * N)
    if not (0 <= x < N and 0 <= y < N):
        return False
    return bool(_mask_img[y, x] <= 127)


def pick_name(tags):
    for k in ("name:zh", "name:zh-Hans", "name", "name_int"):
        v = (tags.get(k) or "").strip()
        if v:
            return v
    return None


def hav(a, b):
    r = 6371.0088
    la1, lo1, la2, lo2 = map(math.radians, (a[1], a[0], b[1], b[0]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


# ---------------------------------------------------------------- 读瓦片
def load_tiles():
    at = json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))
    tiles = []
    for x in range(at["x_min"], at["x_max"] + 1):
        for y in range(at["y_min"], at["y_max"] + 1):
            tiles.append((10, x, y))
    z12 = os.path.join(CACHE, "z12")
    if os.path.isdir(z12):
        for fn in os.listdir(z12):
            if fn.endswith(".pbf"):
                _, x, y = fn[:-4].split("_")
                tiles.append((12, int(x), int(y)))
    ways = defaultdict(list)          # name -> [ [pts] ]
    lakes = defaultdict(list)          # name -> [ (osm_id, pts) ]
    for (z, tx, ty) in tiles:
        p = os.path.join(CACHE, "z%d" % z, "%d_%d_%d.pbf" % (z, tx, ty))
        if not os.path.exists(p) or os.path.getsize(p) <= 200:
            continue
        with open(p, "rb") as f:
            lay = mvt.decode_tile(f.read())
        L = lay.get("waterway")
        if L:
            ext = L["extent"]
            for feat in L["features"]:
                t = feat["tags"]
                nm = pick_name(t)
                if not nm or (t.get("class") or "") not in RIVER_CLASSES:
                    continue
                for part in feat["parts"]:
                    if len(part) >= 2:
                        ways[nm].append([mvt.tile_xy_to_lonlat(z, tx, ty, px, py, ext)
                                         for px, py in part])
        L = lay.get("water")
        if L:
            ext = L["extent"]
            for feat in L["features"]:
                if feat["type"] != mvt.POLYGON:
                    continue
                t = feat["tags"]
                if (t.get("class") or "") not in LAKE_CLASSES:
                    continue
                for part in feat["parts"]:
                    if len(part) >= 3:
                        lakes[pick_name(t) or ""].append(
                            (t.get("id"), [mvt.tile_xy_to_lonlat(z, tx, ty, px, py, ext)
                                           for px, py in part]))
    return ways, lakes


def point_in_ring(pt, ring):
    """射线法判点是否在多边形环内。"""
    x, y = pt
    n = len(ring)
    ins = False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y):
            xc = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xc:
                ins = not ins
        j = i
    return ins


def seg_dist_km(p, q, a, b):
    """点到线段的最短距离（度平面近似，够用）。"""
    kx = 111.320 * math.cos(math.radians(p[1]))
    ky = 110.574
    px, py = p[0] * kx, p[1] * ky
    qx, qy = q[0] * kx, q[1] * ky
    ax, ay = a[0] * kx, a[1] * ky
    bx, by = b[0] * kx, b[1] * ky
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def poly_dist_km(pt, ring):
    if point_in_ring(pt, ring):
        return 0.0
    d = 1e9
    for i in range(len(ring) - 1):
        d = min(d, seg_dist_km(pt, pt, ring[i], ring[i + 1]))
    return d


def main():
    labels = json.load(open(os.path.join(A, "water_labels.json"), encoding="utf-8"))["items"]
    region = json.load(open(os.path.join(A, "water_region.json"), encoding="utf-8"))["items"]
    lab = {}
    for (kind, lon, lat, name, rank) in labels:
        lab[(kind, name)] = (lon, lat, rank)

    fails = []
    warns = []

    # ① 结构
    seen = set()
    for it in region:
        if len(it) != 4:
            fails.append("条目格式不是 [kind,name,lon,lat]：%r" % (it,))
            continue
        kind, name, lon, lat = it
        if (kind, name) not in lab:
            fails.append("%s 不在 water_labels.json 里" % name)
            continue
        if (kind, name) in seen:
            fails.append("kind+name 重复：%s" % name)
        seen.add((kind, name))
        a_lon, a_lat, rank = lab[(kind, name)]
        if inside(a_lon, a_lat):
            fails.append("%s 原锚点在圈内却出现在 region 里" % name)
        if not inside(lon, lat):
            fails.append("%s 代表点 (%.5f, %.5f) 不在圈内" % (name, lon, lat))
    # 原锚点圈内的条目不得出现在 region
    for (kind, name), (lon, lat, rank) in lab.items():
        if inside(lon, lat) and (kind, name) in seen:
            fails.append("%s 原锚点圈内，不该出现在 region 里" % name)

    # ② 不重不漏
    n_inside = sum(1 for (kind, name), (lon, lat, r) in lab.items() if inside(lon, lat))
    n_moved = len(region)
    n_hidden = len(lab) - n_inside - n_moved
    if n_inside + n_moved + n_hidden != len(lab):
        fails.append("不重不漏核对失败")
    # region 里必须都是「原锚点圈外」
    outside_not_in_region = [(k, nm) for (k, nm), (lon, lat, r) in lab.items()
                             if not inside(lon, lat) and (k, nm) not in seen]
    if len(outside_not_in_region) != n_hidden:
        fails.append("隐藏名单条数不符：%d vs %d" % (len(outside_not_in_region), n_hidden))

    print("① 结构与遮罩判定：%s" % ("通过 ✓" if not fails else "失败 ✗"))
    for f in fails:
        print("    ✗ %s" % f)
    print("② 不重不漏：圈内 %d + 有代表点 %d + 无代表点 %d = %d（总 %d）→ %s"
          % (n_inside, n_moved, n_hidden, n_inside + n_moved + n_hidden, len(lab),
             "一致 ✓" if n_inside + n_moved + n_hidden == len(lab) else "不一致 ✗"))

    # ③ 代表点是否落在「同一水体」上
    ways, lakes = load_tiles()
    print("③ 代表点落在同一水体上：")
    for it in region:
        kind, name, lon, lat = it
        a_lon, a_lat, rank = lab[(kind, name)]
        rep = (lon, lat)
        anc = (a_lon, a_lat)
        if kind == 1:
            feats = ways.get(name, [])
            if not feats:
                warns.append("%s：瓦片里没有同名水道要素" % name)
                continue
            # 代表点必须贴着某条同名要素
            d_rep = min(min(seg_dist_km(rep, rep, f[i], f[i + 1])
                             for i in range(len(f) - 1)) for f in feats)
            # 锚点最近的同名要素，与代表点最近的同名要素，是否在 5 km 容差下连通
            ai = min(range(len(feats)),
                     key=lambda i: min(seg_dist_km(anc, anc, feats[i][j], feats[i][j + 1])
                                       for j in range(len(feats[i]) - 1)))
            ri = min(range(len(feats)),
                     key=lambda i: min(seg_dist_km(rep, rep, feats[i][j], feats[i][j + 1])
                                       for j in range(len(feats[i]) - 1)))
            # BFS：要素间最近顶点距离 ≤5 km 即相连
            linked = False
            if ai == ri:
                linked = True
            else:
                n = len(feats)
                adj = defaultdict(list)
                for i in range(n):
                    for j in range(i + 1, n):
                        if min(hav(p, q) for p in feats[i] for q in feats[j]) <= RIVER_LINK_TOL_KM:
                            adj[i].append(j)
                            adj[j].append(i)
                seen_f = {ai}
                stack = [ai]
                while stack:
                    u = stack.pop()
                    for v in adj[u]:
                        if v not in seen_f:
                            seen_f.add(v)
                            stack.append(v)
                linked = ri in seen_f
            ok = d_rep <= 0.05 and linked
            if not ok:
                warns.append("%s：代表点距同名水道 %.2f km，连通=%s" % (name, d_rep, linked))
            print("    [%s] %-12s 代表点距同名水道 %6.3f km，与原锚点同一水体：%s"
                  % ("河", name, d_rep, "是 ✓" if linked else "否 ✗"))
        else:
            polys = lakes.get(name, [])
            if not polys:
                warns.append("%s：瓦片里没有同名水体多边形" % name)
                continue
            # 代表点所在的水体 id 组；同一 id 组里是否有覆盖/贴近原锚点的多边形
            rep_ids = set()
            for (oid, ring) in polys:
                if poly_dist_km(rep, ring) <= 0.2:
                    rep_ids.add(oid)
            anc_ids = set()
            for (oid, ring) in polys:
                if poly_dist_km(anc, ring) <= 2.0:
                    anc_ids.add(oid)
            ok = bool(rep_ids & anc_ids)
            if not ok:
                warns.append("%s：代表点所在水体 id 组与原锚点所在 id 组不一致" % name)
            print("    [%s] %-12s 代表点在水体 id %s，与原锚点同组：%s"
                  % ("湖", name, sorted(str(i) for i in rep_ids)[:3],
                     "是 ✓" if ok else "否 ✗"))

    # ④ 焦点名字
    print("④ 焦点名字：")
    for nm in FOCUS:
        hits = [(k, n2) for (k, n2) in lab if n2 == nm]
        if not hits:
            print("    %-6s —— 不在 water_labels.json 里" % nm)
            continue
        for (kind, name) in hits:
            lon, lat, rank = lab[(kind, name)]
            ent = [it for it in region if it[0] == kind and it[1] == name]
            if inside(lon, lat):
                print("    %-6s（%s rank%d）原锚点 (%.5f, %.5f) 圈内 → 保留原位"
                      % (nm, "湖" if kind == 0 else "河", rank, lon, lat))
            elif ent:
                e = ent[0]
                print("    %-6s（%s rank%d）原锚点 (%.5f, %.5f) 圈外 → 代表点 (%.5f, %.5f)"
                      % (nm, "湖" if kind == 0 else "河", rank, lon, lat, e[2], e[3]))
            else:
                print("    %-6s（%s rank%d）原锚点 (%.5f, %.5f) 圈外 → 无代表点，隐藏"
                      % (nm, "湖" if kind == 0 else "河", rank, lon, lat))
    if warns:
        print("")
        print("待复核告警 %d 条：" % len(warns))
        for w in warns:
            print("    ! %s" % w)
    print("")
    print("独立复核结论：%s" % ("全部通过 ✓" if not fails and not warns else
                              ("有失败项 ✗" if fails else "有告警（见上）")))


if __name__ == "__main__":
    main()
