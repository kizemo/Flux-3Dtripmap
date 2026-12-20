"""生成「公路网」与「地名」两个图层的资产（一次抓取，两个产物）。

  regions/sh/assets/roads.json   ← OpenFreeMap 矢量瓦片（z10）transportation 层
  regions/sh/assets/places.json  ← 省/市/县：阿里云 DataV GeoAtlas；镇：同一批瓦片 place 层

缓存：build/cache/mvt/{z}_{x}_{y}.pbf、build/cache/admin/*_full.json
用法：python build\\make_layers.py            # 全量
      python build\\make_layers.py --stat     # 只读缓存并打印统计
"""
import base64
import json
import os
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
CACHE_MVT = os.path.join(B, "cache", "mvt")
CACHE_ADM = os.path.join(B, "cache", "admin")
UA = {"User-Agent": "SH_tripmap-build/1.0"}
TILEJSON = "https://tiles.openfreemap.org/planet"
DATAV = "https://geo.datav.aliyun.com/areas_v3/bound/%s_full.json"

# 公路等级（顺序 = 绘制顺序，越靠后越上层）
ROAD_CLASSES = ["secondary", "primary", "trunk", "motorway"]
ROAD_LABEL = {"motorway": "高速", "trunk": "国道/快速路", "primary": "省道/主干道", "secondary": "县道"}
Q = 10000                      # 量化：1e-4 度（≈11 m）
POINT_BUDGET = 480000          # 公路顶点预算，超出则放大简化容差（2026-12-13g：解码修正后真实路网更全，放宽以保住 0.0006°；
                               # 2026-12-13h：南界下推 3 行后 0.0006° 需要 467,286 顶点，再放宽以免静默掉到 0.0010°）
TOL_STEPS = [0.0006, 0.0010, 0.0016, 0.0024, 0.0034]
MUNICIPAL = {"110000", "120000", "310000", "500000"}   # 直辖市：自身即「市」

sys.path.insert(0, B)
import mvt  # noqa: E402


def log(*a):
    print(*a, flush=True)


def http_get(url, timeout=60, tries=3):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:                      # noqa: BLE001
            last = e
            time.sleep(1.5 * (k + 1))
    raise last


# ---------------------------------------------------------------- 瓦片
def tile_template():
    j = json.loads(http_get(TILEJSON))
    return j["tiles"][0]


def get_tile(tpl, z, x, y):
    p = os.path.join(CACHE_MVT, "%d_%d_%d.pbf" % (z, x, y))
    if os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, "rb") as f:
            return f.read()
    raw = http_get(tpl.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y)))
    os.makedirs(CACHE_MVT, exist_ok=True)
    with open(p, "wb") as f:
        f.write(raw)
    return raw


def fetch_all(tpl, z, xs, ys):
    jobs = [(x, y) for x in xs for y in ys]
    out = {}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(get_tile, tpl, z, x, y): (x, y) for x, y in jobs}
        for i, (fu, key) in enumerate(futs.items()):
            try:
                out[key] = fu.result()
            except Exception as e:                  # noqa: BLE001
                log("  !! 瓦片失败", key, e)
            if (i + 1) % 100 == 0:
                log("  瓦片 %d/%d  %.0fs" % (i + 1, len(jobs), time.time() - t0))
    return out


# ---------------------------------------------------------------- 几何
def simplify(pts, tol):
    """Douglas-Peucker（迭代版，避免超长折线递归爆栈）。"""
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
    """按 bbox 把折线切成若干段（只保留落在框内的连续点）。"""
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
        if cls not in ROAD_CLASSES:
            continue
        ci = ROAD_CLASSES.index(cls)
        for part in f["parts"]:
            if len(part) < 2:
                continue
            ll = [mvt.tile_xy_to_lonlat(z, x, y, px, py, ext) for px, py in part]
            for run in clip_runs(ll, bbox):
                s = simplify(run, tol)
                if len(s) >= 2:
                    out.append((ci, s))
    return out


def tile_towns(lay, z, x, y, bbox):
    pl = lay.get("place")
    if not pl:
        return []
    ext = pl["extent"]
    out = []
    for f in pl["features"]:
        t = f["tags"]
        if t.get("class") != "town" or not f["parts"]:
            continue
        name = t.get("name:zh") or t.get("name")
        if not name:
            continue
        px, py = f["parts"][0][0]
        lon, lat = mvt.tile_xy_to_lonlat(z, x, y, px, py, ext)
        if not (bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]):
            continue
        out.append([4, round(lon, 4), round(lat, 4), name, int(t.get("rank") or 20)])
    return out


# ---------------------------------------------------------------- 编码
def encode_roads(lines):
    """[class, x0, y0, n, dx, dy, ...] 二进制（int16 差分）+ base64。"""
    buf = bytearray()
    npts = 0
    for ci, pts in lines:
        q = [(int(round(lon * Q)), int(round(lat * Q))) for lon, lat in pts]
        q2 = [q[0]]
        for i in range(1, len(q)):
            px, py = q2[-1]
            nx, ny = q[i]
            while abs(nx - px) > 32000 or abs(ny - py) > 32000:   # int16 差分不溢出
                px, py = (px + nx) // 2, (py + ny) // 2
                q2.append((px, py))
            q2.append((nx, ny))
        q = q2
        for k in range(0, len(q), 65000):                        # 单段顶点数上限
            seg = q[k:k + 65000]
            if len(seg) < 2:
                continue
            buf += struct.pack("<HHii", ci, len(seg), seg[0][0], seg[0][1])
            for i in range(1, len(seg)):
                buf += struct.pack("<hh", seg[i][0] - seg[i - 1][0], seg[i][1] - seg[i - 1][1])
            npts += len(seg)
    return bytes(buf), npts


# ---------------------------------------------------------------- DataV 行政区划
def datav(adcode):
    p = os.path.join(CACHE_ADM, "%s_full.json" % adcode)
    if not os.path.exists(p) or os.path.getsize(p) == 0:
        raw = http_get(DATAV % adcode)
        os.makedirs(CACHE_ADM, exist_ok=True)
        with open(p, "wb") as f:
            f.write(raw)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def center_of(feat):
    pr = feat.get("properties", {})
    c = pr.get("center") or pr.get("centroid")
    return (float(c[0]), float(c[1])) if c else None


def geom_bbox(feat):
    xs, ys = [], []
    g = feat.get("geometry") or {}
    if g.get("type") == "Polygon":
        polys = [g["coordinates"]]
    elif g.get("type") == "MultiPolygon":
        polys = g["coordinates"]
    else:
        return None
    for poly in polys:
        for ring in poly:
            for pt in ring:
                xs.append(pt[0])
                ys.append(pt[1])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def build_places(bbox, towns):
    lon0, lat0, lon1, lat1 = bbox
    items = []
    prov = datav("100000")
    ncity = ncounty = 0
    for f in prov["features"]:
        pr = f["properties"]
        code = str(pr.get("adcode"))
        gb = geom_bbox(f)
        if not gb or gb[2] < lon0 or gb[0] > lon1 or gb[3] < lat0 or gb[1] > lat1:
            continue
        c = center_of(f)
        if not c:
            continue
        items.append([1, round(c[0], 4), round(c[1], 4), pr["name"], 0])
        try:
            sub = datav(code)
        except Exception as e:                                  # noqa: BLE001
            log("  !! 省级下辖取失败", code, e)
            continue
        if code in MUNICIPAL:
            for cf in sub["features"]:
                cc = center_of(cf)
                if cc and lon0 <= cc[0] <= lon1 and lat0 <= cc[1] <= lat1:
                    items.append([3, round(cc[0], 4), round(cc[1], 4), cf["properties"]["name"], 0])
                    ncounty += 1
            continue
        for cf in sub["features"]:
            cpr = cf["properties"]
            cc = center_of(cf)
            if not cc or not (lon0 <= cc[0] <= lon1 and lat0 <= cc[1] <= lat1):
                continue
            items.append([2, round(cc[0], 4), round(cc[1], 4), cpr["name"], 0])
            ncity += 1
            try:
                csub = datav(str(cpr.get("adcode")))
            except Exception as e:                              # noqa: BLE001
                log("  !! 地级下辖取失败", cpr.get("adcode"), e)
                continue
            for kf in csub["features"]:
                kc = center_of(kf)
                if kc and lon0 <= kc[0] <= lon1 and lat0 <= kc[1] <= lat1:
                    items.append([3, round(kc[0], 4), round(kc[1], 4), kf["properties"]["name"], 0])
                    ncounty += 1
    items.extend(towns)
    seen, uniq = set(), []
    for it in sorted(items, key=lambda r: (r[0], r[4], r[3])):
        key = (it[0], it[3], round(it[1], 2), round(it[2], 2))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)
    log("  地名：省 %d / 市 %d / 县 %d / 镇 %d（去重后 %d）" % (
        sum(1 for i in uniq if i[0] == 1), sum(1 for i in uniq if i[0] == 2),
        sum(1 for i in uniq if i[0] == 3), sum(1 for i in uniq if i[0] == 4), len(uniq)))
    return {"meta": {"source": "省/市/县：阿里云 DataV GeoAtlas；镇：OpenFreeMap 矢量瓦片 place=town",
                     "levels": ["省", "市", "县", "镇"]}, "items": uniq}


# ---------------------------------------------------------------- 主流程
def main():
    stat_only = "--stat" in sys.argv
    offline = "--offline" in sys.argv          # 只用本地缓存瓦片重建，不联网（2026-12-13g）
    atlas = json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))
    z = atlas["z"]
    xs = range(atlas["x_min"], atlas["x_max"] + 1)
    ys = range(atlas["y_min"], atlas["y_max"] + 1)
    bb = atlas["bbox"]
    bbox = (bb["lon_min"], bb["lat_min"], bb["lon_max"], bb["lat_max"])
    log("瓦片范围 z=%d x=%d..%d y=%d..%d (%d 块)" % (z, atlas["x_min"], atlas["x_max"],
                                                     atlas["y_min"], atlas["y_max"],
                                                     len(xs) * len(ys)))
    tpl = None if (stat_only or offline) else tile_template()
    tiles = {}
    if stat_only or offline:
        for x in xs:
            for y in ys:
                p = os.path.join(CACHE_MVT, "%d_%d_%d.pbf" % (z, x, y))
                if os.path.exists(p):
                    with open(p, "rb") as f:
                        tiles[(x, y)] = f.read()
        log("缓存命中 %d 块" % len(tiles))
    else:
        tiles = fetch_all(tpl, z, xs, ys)
        log("已取瓦片 %d 块" % len(tiles))

    decoded = {k: mvt.decode_tile(v) for k, v in tiles.items()}

    towns = []
    for (x, y), lay in decoded.items():
        towns.extend(tile_towns(lay, z, x, y, bbox))
    log("镇级候选 %d" % len(towns))

    roads, tol_used, npts, blob = None, None, 0, b""
    for tol in TOL_STEPS:
        lines = []
        for (x, y), lay in decoded.items():
            lines.extend(tile_roads(lay, z, x, y, bbox, tol))
        blob, npts = encode_roads(lines)
        tol_used = tol
        roads = lines
        log("  容差 %.4f° → %d 段 / %d 顶点 / %.2f MB" % (tol, len(lines), npts, len(blob) / 1e6))
        if npts <= POINT_BUDGET:
            break

    cnt = {}
    for ci, pts in roads:
        cnt[ROAD_CLASSES[ci]] = cnt.get(ROAD_CLASSES[ci], 0) + 1
    out_roads = {
        "meta": {
            "source": "OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层，z%d）" % z,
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
    with open(os.path.join(A, "roads.json"), "w", encoding="utf-8") as f:
        json.dump(out_roads, f, ensure_ascii=False, separators=(",", ":"))
    log("roads.json  %.2f MB  %s" % (os.path.getsize(os.path.join(A, "roads.json")) / 1e6, cnt))

    try:
        places = build_places(bbox, towns)
    except Exception as e:                      # noqa: BLE001
        if not offline:
            raise
        log("  !! 离线模式：跳过 places.json 重建（保留原文件）：%s" % e)
        return
    with open(os.path.join(A, "places.json"), "w", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, separators=(",", ":"))
    log("places.json %.2f MB  共 %d 条" % (os.path.getsize(os.path.join(A, "places.json")) / 1e6,
                                           len(places["items"])))


if __name__ == "__main__":
    main()
