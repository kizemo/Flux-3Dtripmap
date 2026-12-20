# -*- coding: utf-8 -*-
"""生成「5 小时范围」边界：取 76 个景点所覆盖的设区市行政区划边界并集。

背景：早期版本用「方位角加权回归外推」得到一条光滑的 5 小时半径曲线，
观感上太规则、也丑。真实可达范围本来就不规则，因此改用**行政区划边界**：
凡是景点数据里出现过的城市，就把它整个设区市的行政边界纳入范围，
范围 = 这些设区市边界的并集（不画边界线，范围外统一渲染为深蓝色）。

数据源：阿里云 DataV GeoAtlas 行政区划边界（`areas_v3/bound`），
  - 直辖市 / 省：`{adcode}_full.json`（含下辖地级市要素）
  - 上海市单独取 `310000.json`（全市轮廓）
县级市（如宜兴）已被其所属设区市（无锡）覆盖，不重复纳入。

输出 regions/sh/assets/region.json：
  {"meta": {...}, "units": [{"name","adcode","polygons":[[[lon,lat],...]]}]}
由 build_html.py 注入为 window.__REGION，app.js 用它生成遮罩纹理。
"""
import json
import math
import os
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOTS = os.path.join(ROOT, "regions", "sh", "spots.json")
ELEV = os.path.join(ROOT, "regions", "sh", "assets", "elev.json")
CACHE = os.path.join(ROOT, "build", "cache", "admin")
OUT = os.path.join(ROOT, "regions", "sh", "assets", "admin_region.json")
BASE = "https://geo.datav.aliyun.com/areas_v3/bound/"

PROVINCE = {"江苏": "320000", "浙江": "330000", "安徽": "340000"}
CITY_PROV = {
    "苏州": "江苏", "无锡": "江苏", "常州": "江苏", "南京": "江苏", "扬州": "江苏",
    "镇江": "江苏", "泰州": "江苏", "南通": "江苏", "连云港": "江苏", "盐城": "江苏",
    "宜兴": "江苏",
    "杭州": "浙江", "湖州": "浙江", "宁波": "浙江", "嘉兴": "浙江", "绍兴": "浙江",
    "舟山": "浙江", "台州": "浙江", "衢州": "浙江",
    "黄山": "安徽", "池州": "安徽", "宣城": "安徽", "滁州": "安徽", "芜湖": "安徽", "合肥": "安徽",
}
# 县级市：已包含在其所属设区市边界内，跳过
COUNTY_CITY = {"宜兴": "无锡"}

# 2026-12-13d 外扩（用户拍板）：没有景点、但按「上海直线距离 → 车程」模型预测 ≤ 5 小时可达的设区市
# 一并纳入范围 —— 金华 244 / 丽水 275 / 淮安 279 / 铜陵 280 分钟。
EXTRA_CITIES = ["金华", "丽水", "淮安", "铜陵"]
CITY_PROV.update({"金华": "浙江", "丽水": "浙江", "淮安": "江苏", "铜陵": "安徽"})

# 2026-12-15（用户拍板）：温州市不整体纳入，但永嘉县与乐清市在 5 小时车程内，
# 按**县级**行政区划单独纳入范围（DataV 的 areas_v3/bound/{adcode}.json 为单要素县级边界）。
EXTRA_COUNTIES = {"永嘉县": "330324", "乐清市": "330382"}

# 2026-12-16 需求 1（用户拍板）：延伸 5 小时区域到**婺源县、三清山及附近景区**。
# 做法与永嘉县 / 乐清市一致：按**县级**纳入，不整体纳入上饶市（鄱阳湖等无关区域不要）。
#   婺源县（篁岭）、玉山县 + 德兴市（三清山）、铅山县（葛仙山）、弋阳县（灵山）、广丰区（望仙谷）
# adcode 不写死：从 DataV 的 {city}_full.json 里按**行政区名**反查（避免手抄错码）。
COUNTY_GROUPS = {"上饶": ["婺源县", "玉山县", "德兴市", "铅山县", "弋阳县", "广丰区",
                          "信州区", "横峰县", "广信区"],
                 "温州": ["鹿城区", "瓯海区", "龙湾区", "瑞安市", "洞头区"]}
CITY_FULL_ADCODE = {"上饶": "361100", "温州": "330300"}
# 这些「城市」其实是县级单元，按 COUNTY_GROUPS 单独纳入 ⇒ 不作为设区市整体纳入
SKIP_CITY_NAMES = {"上饶", "婺源", "玉山", "德兴", "铅山", "温州"}

TOL_DEG = 0.012          # 道格拉斯-普克简化容差（度），约 1.2 km


def fetch(name):
    """取边界文件（带本地缓存，离线可重跑）。"""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    req = urllib.request.Request(BASE + name, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    with open(path, "wb") as f:
        f.write(raw)
    return json.loads(raw.decode("utf-8"))


def rings_of(geom):
    """返回 (外环列表, 内环列表)。"""
    t, c = geom["type"], geom["coordinates"]
    if t == "Polygon":
        return [c[0]], list(c[1:])
    if t == "MultiPolygon":
        outer, holes = [], []
        for poly in c:
            outer.append(poly[0])
            holes.extend(poly[1:])
        return outer, holes
    raise ValueError("unsupported geometry: %s" % t)


def simplify(pts, tol):
    """道格拉斯-普克（迭代版，避免深递归）。"""
    n = len(pts)
    if n < 4:
        return pts
    keep = [False] * n
    keep[0] = keep[n - 1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        ax, ay = pts[a][0], pts[a][1]
        bx, by = pts[b][0], pts[b][1]
        dx, dy = bx - ax, by - ay
        den = math.hypot(dx, dy)
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i][0], pts[i][1]
            if den < 1e-12:
                d = math.hypot(px - ax, py - ay)
            else:
                d = abs(dy * px - dx * py + bx * ay - by * ax) / den
            if d > best:
                best, bi = d, i
        if best > tol:
            keep[bi] = True
            stack.append((a, bi))
            stack.append((bi, b))
    return [pts[i] for i in range(n) if keep[i]]


def ring_area_deg(ring):
    s = 0.0
    for i in range(len(ring) - 1):
        s += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    return abs(s) / 2.0


def pip(lon, lat, ring):
    """射线法：点是否在环内。"""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat):
            if lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                inside = not inside
        j = i
    return inside


# 2026-12-18 需求 3（用户指出「地图左侧 · 安庆市范围内有一块遮罩后的飞地，请去除」）：
#   铜陵市在**安庆市潜山县境内**有一块行政飞地（≈8.8 km²，lon 116.922..116.977 / lat 30.629..30.657）。
#   它落在 5h 圈外，却因行政上属于铜陵市（范围内的城市）被并进范围 ⇒ 暗区里留下一块 245 px 的孤立亮斑。
#   处置：把这一块环从边界里剔除（铜陵市主体不受影响）。
#   判据写成「单元 + 经纬窗口」，不写死环序号 ⇒ 重跑 DataV 数据也不会错位。
DROP_RING_WINDOWS = {
    "铜陵市": [(116.90, 116.99, 30.60, 30.68)],
}


def is_dropped_ring(unit, ring):
    """该环是否落在「要剔除的行政飞地窗口」内。"""
    for lon0, lon1, lat0, lat1 in DROP_RING_WINDOWS.get(unit, []):
        lons = [p[0] for p in ring]
        lats = [p[1] for p in ring]
        if min(lons) >= lon0 and max(lons) <= lon1 and min(lats) >= lat0 and max(lats) <= lat1:
            return True
    return False


def main():
    data = json.load(open(SPOTS, encoding="utf-8"))
    spots = data["spots"]
    cities = sorted({s["city"] for s in spots})
    elev = json.load(open(ELEV, encoding="utf-8"))

    # ---- 收集行政区划要素 ----
    want = [c for c in cities if c not in COUNTY_CITY and c not in SKIP_CITY_NAMES]
    want += [c for c in EXTRA_CITIES if c not in want]      # 2026-12-13d：5 小时内可达但无景点的设区市
    prov_files = {}
    for prov, ad in PROVINCE.items():
        prov_files[prov] = fetch(ad + "_full.json")
    sh = fetch("310000.json")

    units = []
    # 上海市：整市轮廓（单要素）
    for ft in sh["features"]:
        outer, holes = rings_of(ft["geometry"])
        units.append({
            "name": "上海市", "adcode": "310000",
            "polys": outer, "holes": holes,
        })
        break
    # 各省：按要素名匹配设区市
    for city in want:
        prov = CITY_PROV.get(city)
        if not prov:
            print("!! 未映射省份，跳过:", city)
            continue
        feats = prov_files[prov]["features"]
        hit = None
        for ft in feats:
            nm = (ft.get("properties") or {}).get("name", "")
            if nm == city or nm == city + "市":
                hit = ft
                break
        if not hit:
            print("!! 未找到要素:", city, prov)
            continue
        outer, holes = rings_of(hit["geometry"])
        units.append({
            "name": (hit.get("properties") or {}).get("name", city),
            "adcode": str((hit.get("properties") or {}).get("adcode", "")),
            "polys": outer, "holes": holes,
        })

    # 县级单元（永嘉县 / 乐清市）：单要素文件，直接取全部要素的外环
    for cname, ad in EXTRA_COUNTIES.items():
        try:
            cf = fetch(ad + ".json")
        except Exception as e:
            print("!! 县级边界下载失败:", cname, ad, repr(e)[:120])
            continue
        got = 0
        for ft in cf.get("features", []):
            outer, holes = rings_of(ft["geometry"])
            units.append({
                "name": (ft.get("properties") or {}).get("name", cname),
                "adcode": ad,
                "polys": outer, "holes": holes,
            })
            got += 1
        print("县级单元:", cname, ad, "features =", got)

    # 2026-12-16 需求 1：上饶片区的县级单元（按**行政区名**反查 adcode，避免手抄错码）
    for cty, cnames in COUNTY_GROUPS.items():
        full = fetch(CITY_FULL_ADCODE[cty] + "_full.json")
        name2ad = {}
        for ft in full.get("features", []):
            pr = ft.get("properties") or {}
            nm, ad = pr.get("name", ""), str(pr.get("adcode", ""))
            if nm and ad:
                name2ad[nm] = ad
        for cname in cnames:
            ad = name2ad.get(cname)
            if not ad:
                print("!! 县级行政区名未命中:", cty, cname, "| 可用:", sorted(name2ad))
                continue
            try:
                cf = fetch(ad + ".json")
            except Exception as e:
                print("!! 县级边界下载失败:", cname, ad, repr(e)[:120])
                continue
            got = 0
            for ft in cf.get("features", []):
                outer, holes = rings_of(ft["geometry"])
                units.append({
                    "name": (ft.get("properties") or {}).get("name", cname),
                    "adcode": ad,
                    "polys": outer, "holes": holes,
                })
                got += 1
            print("县级单元:", cname, ad, "features =", got)

    # ---- 简化 + 统计 ----
    out_units = []
    raw_pts = simp_pts = 0
    hole_cnt = 0
    dropped_rings = []
    for u in units:
        polys = []
        for ring in u["polys"]:
            raw_pts += len(ring)
            if ring_area_deg(ring) < 1e-5:        # 丢掉极小岛屿（<~0.1 km²）
                continue
            if is_dropped_ring(u["name"], ring):  # 2026-12-18 需求 3：剔除行政飞地（安庆一带的铜陵飞地）
                lons = [p[0] for p in ring]
                lats = [p[1] for p in ring]
                dropped_rings.append({"unit": u["name"],
                                      "bbox": [round(min(lons), 4), round(min(lats), 4),
                                               round(max(lons), 4), round(max(lats), 4)]})
                print("剔除行政飞地环：%s  lon %.3f..%.3f lat %.3f..%.3f"
                      % (u["name"], min(lons), max(lons), min(lats), max(lats)))
                continue
            s = simplify([[round(p[0], 5), round(p[1], 5)] for p in ring], TOL_DEG)
            if len(s) >= 4:
                polys.append(s)
                simp_pts += len(s)
        hole_cnt += len(u["holes"])
        out_units.append({"name": u["name"], "adcode": u["adcode"], "polygons": polys})

    # ---- 景点覆盖校验 ----
    all_rings = [r for u in out_units for r in u["polygons"]]
    outside = []
    for s in spots:
        if not any(pip(s["lon"], s["lat"], r) for r in all_rings):
            outside.append(s)
    print("units: %d  rings: %d  raw points: %d  simplified: %d  holes(ignored): %d"
          % (len(out_units), len(all_rings), raw_pts, simp_pts, hole_cnt))
    print("spots inside region: %d / %d" % (len(spots) - len(outside), len(spots)))
    for s in outside:
        print("   !! outside:", s["id"], s["name"], s["city"], s["lon"], s["lat"])
    print("map extent: lon %.3f..%.3f  lat %.3f..%.3f"
          % (elev["lon_left"], elev["lon_right"], elev["lat_bot"], elev["lat_top"]))
    lons = [p[0] for r in all_rings for p in r]
    lats = [p[1] for r in all_rings for p in r]
    print("region bbox: lon %.3f..%.3f  lat %.3f..%.3f" % (min(lons), max(lons), min(lats), max(lats)))

    # ---- 边界数据精度补偿：仍落在界外的景点（多为海岛，DataV 边界较粗），周围加约 4 km 小八边形 ----
    if outside:
        buf = []
        for s in outside:
            cl = math.cos(math.radians(s["lat"]))
            buf.append([[round(s["lon"] + 0.036 * math.cos(2 * math.pi * k / 8) / cl, 5),
                         round(s["lat"] + 0.036 * math.sin(2 * math.pi * k / 8), 5)] for k in range(9)])
        out_units.append({"name": "景点邻域缓冲", "adcode": "", "polygons": buf})
        all_rings = [r for u in out_units for r in u["polygons"]]
        outside = [s for s in spots if not any(pip(s["lon"], s["lat"], r) for r in all_rings)]
        print("after buffer: spots outside =", len(outside), [s["id"] for s in outside])

    out = {
        "meta": {
            "source": "阿里云 DataV GeoAtlas 行政区划边界（areas_v3/bound）",
            "method": "景点覆盖的设区市 + 5 小时内可达的设区市行政区划边界并集（不画边界线，范围外统一深蓝）",
            "units": [u["name"] for u in out_units],
            "countyCitySkipped": COUNTY_CITY,
            "extraCities": EXTRA_CITIES,
            "extraCounties": EXTRA_COUNTIES,
            "countyGroups": COUNTY_GROUPS,
            "skipCityNames": sorted(SKIP_CITY_NAMES),
            "droppedRings": dropped_rings,
            "simplifyTolDeg": TOL_DEG,
            "spotsInside": len(spots) - len(outside),
            "spotsTotal": len(spots),
            "built": "make_region.py",
        },
        "units": out_units,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("written:", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
