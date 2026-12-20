# -*- coding: utf-8 -*-
"""生成全国 4A 名录资产（N5）：build_cn/cache/n5/park/*.html → regions/cn/assets/4a_spots.json

用法：
    python build_cn/make_cn_4a.py

输入（cache 不入库）：
    build_cn/cache/n5/park/<code>.html      公园网 31 省 4A 分页（5,090 条，名称/地市/年份/部分自带坐标）
    regions/cn/spots.json                   既有站点（仅用于给缺坐标条目精确补坐标，排除 srcRegion=park4a 保证幂等）
    build_cn/cache/n5/roam_attractions.json 携程 roam 景点（level==4）精确/模糊补坐标（GCJ-02 → WGS84）
    build_cn/cache/n5/atlas_spots-4a.json   atlas 4A（GCJ-02 → WGS84）精确/模糊补坐标

输出：
    regions/cn/assets/4a_spots.json  {meta, spots:[有坐标], noCoord:[无坐标]}
        spots 供 build_cn/merge_cn_spots.py merge_4a 使用；noCoord 单列对账，不入地图。

口径：
    · 公园页全部坐标已是 WGS84（GCJ-02 源 roam/atlas 经 gcj2wgs 迭代反算）；
      注意公园页 nearby.html#lat,lng 第一个数是纬度、第二个是经度。
    · 坐标补齐顺序：公园页自带 → 既有站点（norm5 精确，同省）→ roam → atlas
      → 模糊匹配（sim5≥0.86 且唯一候选；同城 +0.12、既有站点 +0.04）。模糊结果 coordSrc 前缀 "fuzzy_"。
    · 城市派生：直辖市统一为省名（北京/天津/重庆/上海）；其余省按 h3 行政区名去民族名/后缀；
      省直管县市按地级市归并（见 CITY_FIX）；「其他」回退省简称。
    · 车程估算同 N4：sh/henan 沿用 N1 基准，其余各省以省会为基准，
      driveMin = max(5, round(haversine_km*1.25/70*60))；tier 由 merge_cn_spots.py 统一重算。
"""
import html as H
import io
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "build_cn", "cache", "n5")
PARK = os.path.join(SRC_DIR, "park")
OUT = os.path.join(ROOT, "regions", "cn", "assets", "4a_spots.json")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_cn_5a as M5  # noqa: E402

CAPITAL = M5.CAPITAL
FIXED_REF = M5.FIXED_REF
PROV_SHORT = M5.PROV_SHORT
ETHNIC_RE = M5.ETHNIC_RE

# 公园网省份代码 → 34 省代码表
CODES = {
    "ah": "anhui", "bj": "beijing", "cq": "chongqing", "fj": "fujian", "gd": "guangdong",
    "gs": "gansu", "gx": "guangxi", "gz": "guizhou", "ha": "henan", "hb": "hubei",
    "he": "hebei", "hi": "hainan", "hl": "heilongjiang", "hn": "hunan", "jl": "jilin",
    "js": "jiangsu", "jx": "jiangxi", "ln": "liaoning", "nm": "neimenggu", "nx": "ningxia",
    "qh": "qinghai", "sc": "sichuan", "sd": "shandong", "sh": "sh", "sn": "shaanxi",
    "sx": "shanxi", "tj": "tianjin", "xj": "xinjiang", "xz": "xizang", "yn": "yunnan",
    "zj": "zhejiang",
}
MUNI = {"beijing", "tianjin", "chongqing", "sh"}

# 城市名特例（按 h3 原始名）：非地级行政区、省直管县市归并到地级市；None 表示回退省简称
CITY_FIX = {
    "平潭综合实验区": "平潭",
    "贵安新区": "贵安",
    "雄安新区": "雄安",
    "神农架林区": "神农架",
    "沈抚改革创新示范区": "沈抚",
    "杨凌示范区": "杨凌",
    "长白山管委会": "长白山",
    "其他": None,
    # 河南 18 地市口径（济源单列）：省直管县市归并到所属地级市
    "巩义市": "郑州", "兰考县": "开封", "汝州市": "平顶山", "滑县": "安阳",
    "永城市": "商丘", "固始县": "信阳", "鹿邑县": "周口", "邓州市": "南阳",
}
CITY_SUFFIX = ["自治州", "地区", "林区", "新区", "示范区", "管委会", "盟", "州", "市", "县"]

_STRIP_WORDS = ["风景名胜区", "旅游景区", "旅游区", "风景区", "景区", "旅游", "文化旅游区", "文化", "生态",
                "世界文化遗产", "国家公园", "国家", "博物院", "博物馆", "度假区", "游览区", "公园", "古镇", "古城"]


def norm_name(n):
    return re.sub(r"[\s　·・,，。.、:：;；'\"“”‘’()（）\[\]【】\-—–•]", "", (n or "").strip().lower())


def norm5(n):
    s = re.sub(r"[（(].*?[)）]", "", n or "")
    s = re.sub(r"[\s·•\-—–、,，.。:：;；'\"/]", "", s)
    for w in _STRIP_WORDS:
        s = s.replace(w, "")
    return s


def sim5(a, b):
    import difflib
    if not a or not b:
        return 0.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    if a in b or b in a:
        r = max(r, 0.62 + 0.38 * min(len(a), len(b)) / max(len(a), len(b)))
    return r


def hav(lon1, lat1, lon2, lat2):
    return M5.haversine_km(lon1, lat1, lon2, lat2)


# ---- GCJ-02 -> WGS84（迭代反算） ----
A = 6378245.0
EE = 0.00669342162296594323


def _tlat(x, y):
    r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    r += (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return r


def _tlon(x, y):
    r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    r += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return r


def _delta(lon, lat):
    dlat = _tlat(lon - 105.0, lat - 35.0)
    dlon = _tlon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1 - EE * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A * (1 - EE)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (A / sqrtmagic * math.cos(radlat) * math.pi)
    return dlon, dlat


def gcj2wgs(lon, lat):
    wlon, wlat = lon, lat
    for _ in range(8):
        dlon, dlat = _delta(wlon, wlat)
        glon, glat = wlon + dlon, wlat + dlat
        elon, elat = glon - lon, glat - lat
        wlon -= elon
        wlat -= elat
        if abs(elon) < 1e-7 and abs(elat) < 1e-7:
            break
    return wlon, wlat


def parse_page(path):
    """解析公园网省页：<h3>地市</h3> 分段，<li id="B####"> 条目。"""
    raw = io.open(path, encoding="utf-8", errors="ignore").read()
    parts = re.split(r"<h3>(.*?)</h3>", raw)
    out = []
    for i in range(1, len(parts), 2):
        head = H.unescape(re.sub(r"<[^>]+>", "", parts[i]).strip())
        body = parts[i + 1] if i + 1 < len(parts) else ""
        for m in re.finditer(r'<li id="(B\d+)"[^>]*>(.*?)</li>', body, flags=re.S):
            bid, b = m.group(1), m.group(2)
            nm = re.search(r'<i class="a4m"[^>]*></i>(.*?)(?=<a class=|<div|<span class=|\Z)', b, flags=re.S)
            name = re.sub(r"<[^>]+>", "", nm.group(1)).strip() if nm else ""
            name = H.unescape(re.sub(r"\s+", " ", name)).strip()
            yr = re.search(r'<span class="m">(\d{4})</span>', b)
            co = re.search(r"nearby\.html#(-?\d+\.\d+),(-?\d+\.\d+)", b)
            # 公园页坐标顺序为 lat,lng（nearby.html#纬度,经度）
            out.append({
                "bid": bid, "name": name, "head": head,
                "year": yr.group(1) if yr else "",
                "lat": float(co.group(1)) if co else None,
                "lon": float(co.group(2)) if co else None,
            })
    return out


def derive_city(head, prov):
    if prov in MUNI:
        return PROV_SHORT[prov]
    h = re.sub(r"[（(].*$", "", head).strip()
    if h in CITY_FIX:
        v = CITY_FIX[h]
        return v if v else PROV_SHORT[prov]
    m = ETHNIC_RE.search(h)
    if m and m.start() > 0:
        h = h[: m.start()]
    for suf in CITY_SUFFIX:
        if h.endswith(suf) and len(h) - len(suf) >= 2:
            h = h[: -len(suf)]
            break
    return h or PROV_SHORT[prov]


def pv_code(v):
    if not v:
        return None
    if v in PROV_SHORT:
        return v
    for k, s in PROV_SHORT.items():
        if v == s or v == k or v.startswith(s):
            return k
    return None


def city_short(c):
    c = re.sub(r"[（(].*$", "", (c or "")).strip()
    for suf in ["自治州", "地区", "林区", "新区", "示范区", "盟", "州", "市", "县"]:
        if c.endswith(suf) and len(c) - len(suf) >= 2:
            c = c[: -len(suf)]
            break
    return c


def display_name(raw, prov, city):
    """复用 N4 5A 短名派生：去行政区前缀、通用后缀、城市重复前缀；括号主体回退。"""
    return M5.display_name(raw, prov, city, PROV_SHORT.get(prov, prov))


def main():
    t0 = time.time()
    items = []
    for code, prov in CODES.items():
        rows = parse_page(os.path.join(PARK, code + ".html"))
        for r in rows:
            r["prov"] = prov
            r["provName"] = PROV_SHORT[prov]
            r["city"] = derive_city(r["head"], prov)
            items.append(r)
    assert len(items) == 5090, "expected 5090, got %d" % len(items)
    assert all(x["name"] for x in items), "empty name found"

    # ---- 坐标补齐数据源 ----
    doc = json.load(io.open(os.path.join(ROOT, "regions", "cn", "spots.json"), encoding="utf-8"))
    spots = [s for s in doc["spots"] if s.get("srcRegion") != "park4a"]
    roam4 = [x for x in json.load(io.open(os.path.join(SRC_DIR, "roam_attractions.json"), encoding="utf-8"))["items"]
             if str(x.get("level")) == "4"]
    atlas = json.load(io.open(os.path.join(SRC_DIR, "atlas_spots-4a.json"), encoding="utf-8"))
    if isinstance(atlas, dict):
        atlas = atlas.get("spots") or []

    s_idx = defaultdict(list)
    for s in spots:
        s_idx[(s.get("prov"), norm5(s["name"]))].append(s)

    r_idx = defaultdict(list)
    for x in roam4:
        r_idx[(pv_code(x.get("province")), norm5(x.get("name")))].append(x)
    a_idx = defaultdict(list)
    for x in atlas:
        a_idx[(pv_code(x.get("province")), norm5(x.get("name")))].append(x)

    coord = {}
    cs = Counter()
    for i, x in enumerate(items):
        if x["lon"] is not None:
            coord[i] = ("park", x["lon"], x["lat"])
            cs["park"] += 1
            continue
        kn = norm5(x["name"])
        hit = None
        for s in s_idx.get((x["prov"], kn), []):
            hit = ("existing", float(s["lon"]), float(s["lat"]))
            break
        if not hit:
            for s in r_idx.get((x["prov"], kn), []):
                w = gcj2wgs(float(s.get("lng", s.get("lon"))), float(s["lat"]))
                hit = ("roam", round(w[0], 6), round(w[1], 6))
                break
        if not hit:
            for s in a_idx.get((x["prov"], kn), []):
                w = gcj2wgs(float(s.get("lng", s.get("lon"))), float(s["lat"]))
                hit = ("atlas", round(w[0], 6), round(w[1], 6))
                break
        if hit:
            coord[i] = hit
            cs[hit[0]] += 1

    # ---- 模糊补全（仅对仍无坐标者；sim5≥0.86 且唯一候选） ----
    src_spots = defaultdict(list)
    for s in spots:
        src_spots[s.get("prov")].append({"src": "existing", "name": s["name"], "lon": float(s["lon"]),
                                         "lat": float(s["lat"]), "city": city_short(s.get("city")), "gcj": False})
    for x in roam4:
        src_spots[pv_code(x.get("province"))].append({
            "src": "roam", "name": x["name"], "lon": float(x.get("lng", x.get("lon"))),
            "lat": float(x["lat"]), "city": city_short(x.get("city")), "gcj": True})
    for x in atlas:
        src_spots[pv_code(x.get("province"))].append({
            "src": "atlas", "name": x["name"], "lon": float(x.get("lng", x.get("lon"))),
            "lat": float(x["lat"]), "city": city_short(x.get("city")), "gcj": True})

    fuzzy_stat = Counter()
    for i, x in enumerate(items):
        if i in coord:
            continue
        xn = norm5(x["name"])
        cands = []
        for c in src_spots.get(x["prov"], []):
            sim = sim5(xn, norm5(c["name"]))
            if sim < 0.80:
                continue
            sc = sim + (0.12 if x["city"] == c["city"] else 0.0) + (0.04 if c["src"] == "existing" else 0.0)
            cands.append((sc, sim, c))
        cands.sort(key=lambda t: -t[0])
        if not cands:
            continue
        best = cands[0]
        if best[1] < 0.86:
            fuzzy_stat["low_sim"] += 1
            continue
        if len(cands) > 1 and abs(cands[1][0] - best[0]) < 0.03 and cands[1][2]["name"] != best[2]["name"]:
            fuzzy_stat["ambiguous"] += 1
            continue
        c = best[2]
        lon, lat = c["lon"], c["lat"]
        if c["gcj"]:
            lon, lat = gcj2wgs(lon, lat)
        coord[i] = ("fuzzy_" + c["src"], round(lon, 6), round(lat, 6))
        fuzzy_stat[c["src"]] += 1
        cs["fuzzy_" + c["src"]] += 1

    # ---- 组装 spots / noCoord ----
    spots_out, noc_out = [], []
    for i, x in enumerate(items):
        name = display_name(x["name"], x["prov"], x["city"])
        rec = {
            "id": "cn4a-%04d" % (i + 1),
            "name": name,
            "rawName": x["name"],
            "bid": x["bid"],
            "prov": x["prov"],
            "provName": x["provName"],
            "city": x["city"],
            "year": x["year"],
        }
        if i in coord:
            src, lon, lat = coord[i]
            ref_name, ref_lon, ref_lat = FIXED_REF.get(x["prov"]) or (
                "所在省省会（%s）" % CAPITAL[x["prov"]][0], CAPITAL[x["prov"]][1], CAPITAL[x["prov"]][2])
            km = hav(ref_lon, ref_lat, lon, lat)
            drive_min = max(5, int(round(km * 1.25 / 70.0 * 60.0)))
            rec.update({
                "lon": round(float(lon), 6), "lat": round(float(lat), 6),
                "coordSrc": src, "driveRef": ref_name, "driveMin": drive_min,
            })
            spots_out.append(rec)
        else:
            rec["coordSrc"] = ""
            noc_out.append(rec)

    # ---- 短名去重（先省份，再 城市·name；仍重名者用原始名，最后用 B 编号兜底） ----
    for k in range(4):
        dup = {n: v for n, v in Counter(s["name"] for s in spots_out).items() if v > 1}
        if not dup:
            break
        for s in spots_out:
            if s["name"] in dup:
                if k == 0:
                    s["name"] = "%s（%s）" % (s["name"], PROV_SHORT.get(s["prov"], s["prov"]))
                elif k == 1:
                    s["name"] = "%s·%s" % (s["city"], s["name"])
                elif k == 2:
                    s["name"] = s["rawName"].strip()
                else:
                    s["name"] = "%s·%s" % (s["name"], s["bid"])
    else:
        remain = {n: v for n, v in Counter(s["name"] for s in spots_out).items() if v > 1}
        if remain:
            raise SystemExit("duplicate display names remain: %s" % remain)

    assert len(spots_out) + len(noc_out) == len(items)

    meta = {
        "source": "公园网（gjgy.com）全国 4A 级旅游景区名录（31 省分页）",
        "sourceUrl": "https://www.gjgy.com/aaaa.html",
        "count": len(items),
        "placed": len(spots_out),
        "noCoord": len(noc_out),
        "generatedBy": "build_cn/make_cn_4a.py",
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "coordSources": dict(cs),
        "coordNote": "公园页自带坐标为 WGS84 直接采用；rest 按 既有站点（同省 norm5 精确）→ roam → atlas（后二者 GCJ-02 迭代反算为 WGS84）"
                     "→ 模糊匹配（sim5≥0.86 且唯一候选，前缀 fuzzy_）补齐；仍无坐标者列入 noCoord 不入地图。",
        "driveNote": "driveMin 为景点相对所属基准点的估算单程车程：sh/henan 沿用 N1 基准（人民广场/二七广场），其余各省以省会为基准，"
                     "直线距离 ×1.25 / 70km·h⁻¹ 估算；tier 由 merge_cn_spots.py 统一重算。",
    }
    out = {"meta": meta, "spots": spots_out, "noCoord": noc_out}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))

    print("[4a] total=%d placed=%d noCoord=%d bytes=%d" % (len(items), len(spots_out), len(noc_out), os.path.getsize(OUT)))
    print("[4a] coordSources=%s fuzzy=%s" % (dict(cs), dict(fuzzy_stat)))
    print("[4a] cities=%d sample=%s" % (len({s["city"] for s in spots_out}),
                                       [(s["id"], s["name"], s["city"], s["prov"], s["driveMin"]) for s in spots_out[:6]]))
    print("[4a] noCoordByProv=%s" % dict(Counter(x["prov"] for x in noc_out)))
    print("[4a] nameSample=%s" % [(s["rawName"], s["name"]) for s in spots_out[:12]])
    print("[4a] elapsed=%.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
