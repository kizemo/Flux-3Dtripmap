# -*- coding: utf-8 -*-
"""N27：全国地市边界 + 地市视图数据 -> regions/cn/assets/city_region.json

背景：全国统一图的「省级视图」此前只画省级遮罩（省界即遮罩边缘），省内没有地级市边界、
也没有地市悬停 / 点击进入。本脚本把 DataV 省级 `_full.json` 中的地级单元（普通省份 = 地级市 /
自治州 / 盟 / 地区；直辖市与港澳 = 区 / 堂区）抽出来，生成运行时可用的地市图层与地市视图预设。

数据来源（全部读本地缓存，不联网）：
  build_cn/cache/admin/<provAdcode>_full.json   DataV GeoAtlas areas_v3/bound（N25 已缓存 33 省，台湾 710000 无下级暂缺）

处理口径：
  - 几何：只取外环（与 admin_region.json 同口径），Douglas-Peucker 简化 tol=0.003°，面积 < 1e-5 deg² 的小岛剔除
  - 视图：按 UI 可见区 x[330,1584] × y[56,886] 完整拟合城市 bbox 并补偿侧栏（与 N24 fit_view_visible 同口径），
          全景即完整居中且尽量放大；距离下限 14 km（与运行时 DIST_MIN 一致）
  - 代码：<省级视图代码>-<拼音>，例如 henan-luoyang / shanghai-huangpu / xianggang-zhongxi（全小写，≤26 字符）
  - 景点归属（spotCity）：spot.city 别名（去掉 市 / 地区 / 盟 / 林区 / 自治州 + 民族名）优先；
          否则按点在多边形内（同省地市）归属；再否则最近地市中心。直辖市 / 港澳（spot.city=省名）
          与省直辖县级市 / 自治州别名变体走几何归属。

输出：{"meta": {...}, "cities": [{adcode,name,short,disp,prov,parent,provName,level,code,py,center,bbox,view,polygons}], "spotCity": {spotId: adcode}}
用法：py -3 -X utf8 build_cn/make_cn_cities.py
"""
import json
import math
import os
import re
import sys
import time

from pypinyin import lazy_pinyin

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "admin")
sys.path.insert(0, HERE)
import make_cn_assets as M  # noqa: E402  （simplify_ring / ring_area_deg / geom_rings）

TOL = 0.0012           # 边界简化容差（度）：约 0.13 km。DataV 原始几何本身较粗（地级单元约 1 km 点距），
                       # 0.003° 会把上海各区压到每区 ~60 点、地市视图 14 km 下边界明显折线化；0.0012° 保留 ~85% 原始点
MIN_AREA = 1e-5        # deg²，约 0.12 km²
VIEW_W, VIEW_H = 1600.0, 950.0
UI_PAD_L, UI_PAD_R, UI_PAD_T, UI_PAD_B = 330.0, 16.0, 56.0, 64.0
ASPECT = VIEW_W / VIEW_H
CITY_MARGIN = 1.10
CITY_DIST_MIN = 14.0
TOP_PITCH = math.pi / 2
EARTH_CIRC = 40030.173
R_EARTH = 6371.0
SKIP_PROV = {"710000"}   # 台湾：DataV 710000 无下级要素（见 meta.skipped）

# 民族名（自治州去后缀用；长名优先）
ETHNIC = sorted(set([
    "维吾尔", "柯尔克孜", "乌孜别克", "俄罗斯", "鄂温克", "鄂伦春", "塔吉克", "塔塔尔", "达斡尔",
    "撒拉", "毛南", "仡佬", "仫佬", "锡伯", "阿昌", "普米", "德昂", "保安", "裕固", "独龙", "赫哲",
    "门巴", "珞巴", "基诺", "土家", "哈尼", "傈僳", "拉祜", "景颇", "纳西", "布朗", "布依", "朝鲜",
    "蒙古", "哈萨克", "东乡", "高山", "京", "回", "藏", "苗", "彝", "壮", "满", "侗", "瑶", "白",
    "傣", "黎", "佤", "畲", "水", "土", "羌", "怒",
]), key=len, reverse=True)


def log(*a):
    print(*a, flush=True)


def lat_to_v(lat):
    return 0.5 - math.log(math.tan(math.pi / 4 + lat * math.pi / 360)) / (2 * math.pi)


def v_to_lat(v):
    m = (0.5 - v) * 2 * math.pi
    return (2 * math.atan(math.exp(m)) - math.pi / 2) * 180 / math.pi


def short_of(name):
    """地市简称：郑州 / 恩施（自治州去民族名）/ 大兴安岭 / 锡林郭勒 / 神农架；区县与堂区保留全名。"""
    if name.endswith("市"):
        return name[:-1]
    if name.endswith("地区"):
        return name[:-2]
    if name.endswith("盟"):
        return name[:-1]
    if name.endswith("林区"):
        return name[:-2]
    if name.endswith("自治县"):
        return strip_ethnic(name[:-3]) or name
    if name.endswith("县"):
        return name[:-1]
    if name.endswith("自治州"):
        return strip_ethnic(name[:-3]) or name
    return name


def strip_ethnic(base):
    """去掉末尾连续的民族名：恩施土家族苗族 -> 恩施；海南藏族 -> 海南。
    单字民族名（水 / 土 / 回 / 藏…）必须带「族」才剥离，避免把「彭水」「陵水」的地名尾字剥掉。"""
    changed = True
    while changed and base:
        changed = False
        for e in ETHNIC:
            sufs = (e + "族", e) if len(e) >= 2 else (e + "族",)
            for suf in sufs:
                if base.endswith(suf) and len(base) > len(suf):
                    base = base[:-len(suf)]
                    changed = True
                    break
            if changed:
                break
    return base


def disp_of(name, short, level):
    if level == "district":
        return name            # 直辖市辖区 / 港澳区级：保留全名（东城区 / 中西区）
    if name.endswith("自治州"):
        return short + "州"    # 恩施州 / 海南州（避免与海南省同名）
    return short


# 多音字地名手工校正（pypinyin 默认读音与地名读音不一致的少数条目）
PY_FIX = {
    "漯河": "luohe", "锡林郭勒": "xilinguole", "克孜勒苏": "kezilesu",
    "阿勒泰": "aletai", "六安": "luan", "台州": "taizhou",
}


def py_of(text, level):
    """拼音（小写无分隔）；区县 / 堂区去掉末尾 区/县/旗/市 再取音。"""
    s = text
    if level != "city":
        s = re.sub(r"[区县旗市]$", "", s) or text
    if s in PY_FIX:
        return PY_FIX[s]
    out = "".join(x for x in lazy_pinyin(s) if x.isalnum()).lower()
    return out or "x"


def fit_city_view(bbox, elev):
    LON0, LON1 = elev["lon_left"], elev["lon_right"]
    LAT_TOP, LAT_BOT = elev["lat_top"], elev["lat_bot"]
    U0, U1 = (LON0 + 180) / 360, (LON1 + 180) / 360
    V0, V1 = lat_to_v(LAT_TOP), lat_to_v(LAT_BOT)
    MW = (LON1 - LON0) / 360 * EARTH_CIRC
    MH = (math.log(math.tan(math.pi / 4 + LAT_TOP * math.pi / 360)) -
          math.log(math.tan(math.pi / 4 + LAT_BOT * math.pi / 360))) * R_EARTH
    lon_min, lat_min, lon_max, lat_max = bbox
    ua, ub = (lon_min + 180) / 360, (lon_max + 180) / 360
    va, vb = lat_to_v(lat_max), lat_to_v(lat_min)
    w = (ub - ua) / (U1 - U0) * MW
    h = (vb - va) / (V1 - V0) * MH
    eff_w = VIEW_W - UI_PAD_L - UI_PAD_R
    eff_h = VIEW_H - UI_PAD_T - UI_PAD_B
    dist = max(w / (0.828 * ASPECT * eff_w / VIEW_W), h / (0.828 * eff_h / VIEW_H)) * CITY_MARGIN
    dist = max(CITY_DIST_MIN, round(dist))
    km_per_px = 0.828 * dist / VIEW_H
    dx = (UI_PAD_L + eff_w / 2) - VIEW_W / 2
    dy = (UI_PAD_T + eff_h / 2) - VIEW_H / 2
    lon_center = (lon_min + lon_max) / 2
    lat_center = v_to_lat((va + vb) / 2)
    lon = round(lon_center - dx * km_per_px / (EARTH_CIRC / 360), 4)
    lat = round(lat_center + dy * km_per_px / 111.32, 4)
    return {"lon": lon, "lat": lat, "dist": dist, "pitch": TOP_PITCH}


def point_in_ring(lon, lat, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def main():
    t0 = time.time()
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    views = json.load(open(os.path.join(ROOT, "regions", "cn", "views.json"), encoding="utf-8"))
    spots = json.load(open(os.path.join(ROOT, "regions", "cn", "spots.json"), encoding="utf-8"))["spots"]

    # 省级视图 → 省级单元：viewCode / provCode（spots.prov 口径）/ adcode / 省名
    provs = []
    for v in views:
        if v["code"] in ("all", "sh"):
            continue
        mu = v.get("maskUnits") or []
        f = v.get("filter") or {}
        pcs = f.get("provinces") or []
        if len(mu) == 1 and len(pcs) == 1:
            provs.append({"viewCode": v["code"], "prov": pcs[0], "adcode": int(mu[0]), "name": v["name"]})
    log("[cities] 省级视图 %d 个" % len(provs))

    cities = []
    skipped = []
    for pv in provs:
        ad = pv["adcode"]
        fp = os.path.join(CACHE, "%d_full.json" % ad)
        if str(ad) in SKIP_PROV or not os.path.exists(fp):
            skipped.append({"adcode": ad, "view": pv["viewCode"], "reason": "DataV 无下级要素"})
            continue
        fc = json.load(open(fp, encoding="utf-8"))
        feats = fc.get("features") or []
        used_codes = set()
        for f in feats:
            pr = f.get("properties") or {}
            name = pr.get("name") or ""
            adcode = pr.get("adcode")
            if not name or not adcode:
                continue
            polys = []
            xs, ys = [], []
            for ring in M.geom_rings(f.get("geometry")):
                if len(ring) < 4:
                    continue
                if abs(M.ring_area_deg(ring)) < MIN_AREA:
                    continue
                s = M.simplify_ring(ring, TOL)
                if len(s) >= 4:
                    s = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in s]
                    polys.append(s)
                    for p in s:
                        xs.append(p[0])
                        ys.append(p[1])
            if not polys:
                continue
            bbox = [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]
            level = pr.get("level") or "city"
            short = short_of(name)
            disp = disp_of(name, short, level)
            py = py_of(short, level)
            code = "%s-%s" % (pv["viewCode"], py)
            if code in used_codes:
                code = "%s-%s-%d" % (pv["viewCode"], py, adcode)
            used_codes.add(code)
            c = pr.get("centroid") or pr.get("center") or [round((bbox[0] + bbox[2]) / 2, 4), round((bbox[1] + bbox[3]) / 2, 4)]
            cities.append({
                "adcode": int(adcode), "name": name, "short": short, "disp": disp,
                "prov": pv["prov"], "parent": pv["viewCode"], "provName": pv["name"],
                "level": level, "code": code, "py": py,
                "center": [round(float(c[0]), 4), round(float(c[1]), 4)],
                "bbox": bbox,
                "view": fit_city_view(bbox, elev),
                "polygons": polys,
            })
        log("[cities] %-12s %-10s +%d" % (pv["viewCode"], pv["name"], len(used_codes)))

    # 代码规范校验：小写 ASCII、≤26（地市级 `<省代码>-<拼音>` 最长 heilongjiang-shuangyashan=25）、全表唯一
    seen = {}
    for c in cities:
        code = c["code"]
        if not re.match(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$", code) or len(code) > 26:
            raise SystemExit("!! 非法地市代码: %s (%s)" % (code, c["name"]))
        if code in seen:
            raise SystemExit("!! 地市代码重复: %s %s / %s" % (code, c["name"], seen[code]))
        seen[code] = c["name"]

    by_prov = {}
    by_ad = {}
    for c in cities:
        by_prov.setdefault(c["prov"], []).append(c)
        by_ad[c["adcode"]] = c

    # 景点归属：别名优先 → 几何 → 最近中心
    alias = {}
    for c in cities:
        for a in {c["name"], c["short"]}:
            alias.setdefault(c["prov"], {}).setdefault(a, set()).add(c["adcode"])
    dup_alias = []
    for pc, m in alias.items():
        for a, s in m.items():
            if len(s) > 1:
                dup_alias.append((pc, a, sorted(s)))
    spot_city = {}
    stat = {"alias": 0, "geom": 0, "nearest": 0, "noProvince": 0}
    nearest_far = []
    for s in spots:
        pc = s.get("prov")
        cs = by_prov.get(pc)
        if not cs:
            stat["noProvince"] += 1
            continue
        a = (alias.get(pc) or {}).get(s.get("city"))
        if a and len(a) == 1:
            spot_city[s["id"]] = next(iter(a))
            stat["alias"] += 1
            continue
        lon, lat = s["lon"], s["lat"]
        hit = None
        for c in cs:
            b = c["bbox"]
            if lon < b[0] or lon > b[2] or lat < b[1] or lat > b[3]:
                continue
            if any(point_in_ring(lon, lat, r) for r in c["polygons"]):
                hit = c
                break
        if hit:
            spot_city[s["id"]] = hit["adcode"]
            stat["geom"] += 1
            continue
        best = min(cs, key=lambda c: (c["center"][0] - lon) ** 2 + (c["center"][1] - lat) ** 2)
        spot_city[s["id"]] = best["adcode"]
        stat["nearest"] += 1
        d = math.hypot(best["center"][0] - lon, best["center"][1] - lat)
        if d > 1.0:
            nearest_far.append((s["id"], s.get("city"), s["name"], round(d, 2), best["name"]))

    counts = {}
    for sid, ad in spot_city.items():
        counts[ad] = counts.get(ad, 0) + 1
    zero = [c["name"] for c in cities if counts.get(c["adcode"], 0) == 0]
    meta = {
        "source": "阿里云 DataV GeoAtlas 行政区划边界（areas_v3/bound/<prov>_full.json，地级单元要素）",
        "method": "地级要素外环 Douglas-Peucker 简化；直辖市 / 港澳取区级要素；台湾暂缺（DataV 无下级）；景点归属 = 别名优先 + 点面归属 + 最近中心",
        "simplifyTolDeg": TOL, "minAreaDeg2": MIN_AREA,
        "built": "build_cn/make_cn_cities.py",
        "count": len(cities), "provinces": len({c["parent"] for c in cities}),
        "skipped": skipped, "dupAliases": dup_alias,
        "viewMargin": CITY_MARGIN, "distMin": CITY_DIST_MIN,
        "spotAssign": stat, "spotsAssigned": len(spot_city),
        "citiesWithoutSpots": len(zero),
        "levels": {lv: sum(1 for c in cities if c["level"] == lv) for lv in sorted({c["level"] for c in cities})},
    }
    out = {"meta": meta, "cities": cities, "spotCity": spot_city}
    path = os.path.join(A, "city_region.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    pts = sum(len(r) for c in cities for r in c["polygons"])
    log("[cities] cities=%d levels=%s points=%d spotAssign=%s zeroSpotCities=%d dupAlias=%s" % (
        len(cities), meta["levels"], pts, stat, len(zero), dup_alias))
    log("[cities] skipped=%s nearest_far=%s" % (skipped, nearest_far[:10]))
    log("[cities] sample codes: %s" % ", ".join("%s=%s" % (c["name"], c["code"]) for c in cities[:6]))
    log("[cities] saved %s %.2f MB  %.1fs" % (path, os.path.getsize(path) / 1e6, time.time() - t0))


if __name__ == "__main__":
    main()
