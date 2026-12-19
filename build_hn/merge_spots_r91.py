# -*- coding: utf-8 -*-
"""build/merge_spots_r91.py —— 边缘县市（丽水 / 台州 / 瑞安 / 上饶各县 / 合肥 / 滁州西北）
景点缺口补齐，产出**候选新增清单**与报告。

本脚本**不写 data/spots.json**，只产出两个新文件：
  build/_r91_newspots.json     候选新增景点（与 data/spots.json 条目同构的 JSON 数组）
  build/_r91_merge_report.txt  合并报告

口径全部复用现有合并脚本（不另起炉灶）：
  · GCJ-02→WGS84          build/merge_spots.py: gcj2wgs()
  · 范围判定              build/merge_spots.py: in_region()（build/assets/region.json）
  · 车程模型              driveMin = a + b × 直线距离(km)，在现有景点上重新拟合（同 merge_expanded.py）
  · 名称归一 / 等级映射    build/merge_spots.py: norm_name() / level_of() / city_of()
  · 城市归一 / 来源优先级   build/merge_expanded.py: fix_city() / SRC_RANK / LV_RANK
  · 去重                  名（norm_name 或产品口径 clean_name）相同且距离 ≤15km 视为同一个
  · 记录模板              16 字段，与 merge_spots.py 生成新条目时完全一致
  · r89 双口径审计        build/dedupe_spots_pass2.py: clean_name()，同名且 ≤0.30km 的对必须为 0

三条补数通道：
  A) 名录补坐标   rosters_v3.json 的 no_coord（341 条：官方名录有等级但没坐标）
                   → 按名称在 roam / 携程本地缓存 / unrated_candidates 三个坐标池里 1:1 匹配
  B1) 江西补录   roam_attractions.json 里江西（adcode 36）的条目（此前被 PROV_OK 排除）
  B2) 缺口等级   roam 里 PROV_OK 四省的 3A/2A/1A 条目（此前只覆盖 5A/4A 的等级缺口）

用法：python build/merge_spots_r91.py
"""
import collections
import csv
import glob
import hashlib
import json
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
sys.path.insert(0, B)

import merge_spots as MS          # noqa: E402  GCJ-02→WGS84 / in_region / norm_name / level_of / city_of
import merge_expanded as ME       # noqa: E402  fix_city / PROV_OF / SRC_RANK / LV_RANK
import dedupe_spots_pass2 as P2   # noqa: E402  产品口径 clean_name（r89 审计用）

SPOTS = os.path.join(ROOT, "data", "spots.json")
OUT_JSON = os.path.join(B, "_r91_newspots.json")
OUT_TXT = os.path.join(B, "_r91_merge_report.txt")

CACHE = os.path.join(B, "cache")
ROAM_P = os.path.join(CACHE, "attractions", "roam_attractions.json")
UNRATED_P = os.path.join(CACHE, "rosters", "unrated_candidates.json")
HARVEST_P = os.path.join(B, "reports", "ctrip_harvest.json")
CTRIP_RAW_DIR = os.path.join(CACHE, "ctrip_harvest")
ROSTERS_P = os.path.join(CACHE, "rosters", "rosters_v3.json")
AREAS_CSV = os.path.join(CACHE, "rosters", "_modood_areas.csv")
CITIES_CSV = os.path.join(CACHE, "rosters", "_modood_cities.csv")

DUP_KM = 15.0        # 同名去重半径（km）
R89_LE = 0.30        # r89 双口径：同名且 ≤0.30km 的对必须为 0
SAME_PLACE_KM = 1.0  # 同名同市、彼此 ≤1km 的多个 POI 卡片视为同一处，按固定序择一
SUB_MAX_DIFF = 4     # T5 前缀包含匹配允许的额外字符数
SUB_MIN_LEN = 3      # T5 参与匹配的最短主体名长度

# 通用 5 小时口径是 MS.MAX_MIN=300；但仓库里已有的上饶片区景点（merge_area_spots.py 的
# AREA_MAX_MIN=330）实测到 328.7 分钟（婺源/玉山一带），用户点名要补的铅山/玉山/横峰/婺源
# 正好都在这一片。这里沿用 330 以免与既有地图自相矛盾；超出 300 的部分在报告里单列。
DRIVE_CAP = 330

# ---------------------------------------------------------------- 目标区域
# kind=pref  : 地级市整体；kind=county : 县/县级市
TARGETS = [
    {"name": "丽水市", "pref": "丽水", "kind": "pref"},
    {"name": "景宁畲族自治县", "pref": "丽水", "kind": "county", "bare": "景宁"},
    {"name": "龙泉市", "pref": "丽水", "kind": "county", "bare": "龙泉"},
    {"name": "庆元县", "pref": "丽水", "kind": "county", "bare": "庆元"},
    {"name": "瑞安市", "pref": "温州", "kind": "county", "bare": "瑞安"},
    {"name": "台州市", "pref": "台州", "kind": "pref"},
    {"name": "温岭市", "pref": "台州", "kind": "county", "bare": "温岭"},
    {"name": "玉环市", "pref": "台州", "kind": "county", "bare": "玉环"},
    {"name": "铅山县", "pref": "上饶", "kind": "county", "bare": "铅山"},
    {"name": "玉山县", "pref": "上饶", "kind": "county", "bare": "玉山"},
    {"name": "横峰县", "pref": "上饶", "kind": "county", "bare": "横峰"},
    {"name": "婺源县", "pref": "上饶", "kind": "county", "bare": "婺源"},
    {"name": "合肥市", "pref": "合肥", "kind": "pref"},
    {"name": "庐江县", "pref": "合肥", "kind": "county", "bare": "庐江"},
    {"name": "定远县", "pref": "滁州", "kind": "county", "bare": "定远"},
    {"name": "凤阳县", "pref": "滁州", "kind": "county", "bare": "凤阳"},
    {"name": "盱眙县", "pref": "滁州", "kind": "county", "bare": "盱眙"},
]

# modood 数据把盱眙县挂在淮安市（实际属滁州市），按事实覆写
PREF_OVERRIDE = {"盱眙县": "滁州", "景宁畲族自治县": "丽水"}

PROV_OF = ME.PROV_OF
LV_RANK = ME.LV_RANK
SRC_RANK = {"prov_上海": 0, "prov_江苏": 0, "prov_浙江": 0, "prov_安徽": 0,
            "roam": 1, "atlas": 2, "ctrip_unrated": 3}
COORD_SRC_LABEL = {"roam": "roam_attractions", "unrated": "unrated_candidates", "ctrip": "ctrip_harvest"}

MOUNTAIN_ENDINGS = ("山", "峰", "岭", "岗", "崖", "尖", "嶂", "崮", "岫")

LOG = []


def P(*a):
    s = " ".join(str(x) for x in a)
    LOG.append(s)
    print(s)


# ================================================================ 名称工具
PUNCT_RE = re.compile(r"[\s·・\-—()（）《》\"'“”‘’、，,。.．/\\]+")
EXTRA_SUFFIX = ("国家级旅游度假区", "国家森林公园", "国家湿地公园", "国家地质公园", "国家矿山公园",
                "国家水利风景区", "国家考古遗址公园", "国家生态旅游示范区", "风景旅游区", "风景名胜区",
                "森林公园", "湿地公园", "地质公园", "矿山公园", "考古遗址公园", "水利风景区", "自然风景区", "生态旅游区",
                "文化产业园", "度假村", "风景区", "旅游区", "景区", "度假区", "文化园")
ALL_SUFFIX = tuple(sorted(set(MS.SUFFIX) | set(EXTRA_SUFFIX), key=len, reverse=True))


def key_exact(s):
    """T1：与 merge_spots.py 的 norm_name 完全一致（去标点空白 + 去一个通用后缀）。"""
    return MS.norm_name(s)


def _strip_one_suffix(s):
    for suf in ALL_SUFFIX:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            return s[: -len(suf)]
    return s


def key_core(s):
    """T2：反复去掉通用后缀。"""
    s = PUNCT_RE.sub("", s or "")
    for _ in range(4):
        t = _strip_one_suffix(s)
        if t == s:
            break
        s = t
    return s


def key_nfkc(s):
    """T3：全角/半角归一 + 去所有空白。"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", key_core(s)))


# ================================================================ 行政区表
def load_county_table():
    """返回 {县全名: {"bare": 短名, "pref": 地级市}}，数据源 build/cache/rosters/_modood_*.csv。"""
    city_name = {}
    with open(CITIES_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            city_name[row["code"]] = row["name"]
    table = {}
    with open(AREAS_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                pc = int(row["provinceCode"])
            except Exception:
                continue
            if pc not in (31, 32, 33, 34, 36):
                continue
            nm = row["name"]
            if "市辖区" in nm:
                continue
            pref = city_name.get(row["cityCode"], "")
            bare = re.sub(r"(畲族自治县|自治县|自治旗|县级市|县|市|区)$", "", nm)
            if len(bare) < 2:
                continue
            table[nm] = {"bare": bare, "pref": pref, "prov": pc}
    for nm, pref in PREF_OVERRIDE.items():
        if nm in table:
            table[nm]["pref"] = pref
    return table


COUNTY_TABLE = load_county_table()
BARE2FULL = {}
for _nm, _meta in COUNTY_TABLE.items():
    BARE2FULL.setdefault(_meta["bare"], []).append(_nm)
for _b in BARE2FULL:
    BARE2FULL[_b].sort(key=lambda x: -len(x))

PREF_NAMES = sorted({m["pref"] for m in COUNTY_TABLE.values() if m["pref"]} |
                     {MS.city_of(m["pref"]) for m in COUNTY_TABLE.values() if m["pref"]},
                     key=len, reverse=True)


def norm_pref(p):
    """地级市名归一：去掉尾部「市」，让「台州市」与「台州」可比。

    modood 的 cityCode→name 给出的是「台州市」，而 ME.fix_city 给出的是「台州」，
    两者直接比较会把同市条目判成 wrong_city（实测 25 条名录被误杀）。
    """
    p = (p or "").strip()
    p = re.sub(r"(市辖区|特别行政区)$", "", p)
    if p.endswith("市") and len(p) > 2:
        p = p[:-1]
    return p
PROV_NAMES = ("浙江省", "江苏省", "安徽省", "上海市", "江西省", "山东省", "河南省", "湖北省",
              "福建省", "湖南省", "河北省", "山西省", "陕西省", "四川省", "广东省", "辽宁省")


def strip_admin(s):
    """去掉名前的行政区前缀（省 / 市 / 县 / 区县），用于 T4/T5 匹配键。"""
    s = PUNCT_RE.sub("", s or "")
    for _ in range(4):
        hit = None
        for p in PROV_NAMES:
            if len(s) > len(p) and s.startswith(p):
                hit = p
                break
        if hit is None:
            for p in PREF_NAMES:
                if len(s) > len(p) and s.startswith(p):
                    hit = p
                    break
        if hit is None:
            for bare in BARE2FULL:
                for full in BARE2FULL[bare]:
                    if len(s) > len(full) and s.startswith(full):
                        hit = full
                        break
                if hit:
                    break
                if len(s) > len(bare) and s.startswith(bare):
                    hit = bare
                    break
        if hit is None:
            break
        s = s[len(hit):]
        s = s.lstrip("县市区")
    return s


def key_admin(s):
    """T4：去行政区前缀后再去通用后缀。"""
    return _strip_one_suffix(strip_admin(s))


TIER_KEY = {1: key_exact, 2: key_core, 3: key_nfkc, 4: key_admin}


# ================================================================ 坐标池
def county_pref_of(district_name):
    """县级名 → (地级市, 短名)。地级市名统一去掉尾部「市」。"""
    dn = (district_name or "").strip()
    meta = COUNTY_TABLE.get(dn)
    if meta:
        return norm_pref(meta["pref"]), meta["bare"]
    bare = re.sub(r"(畲族自治县|自治县|县级市|县|市|区)$", "", dn)
    if bare in BARE2FULL:
        full = BARE2FULL[bare][0]
        return norm_pref(COUNTY_TABLE[full]["pref"]), bare
    if dn in PREF_NAMES or MS.city_of(dn) in PREF_NAMES:
        return norm_pref(dn if dn in PREF_NAMES else MS.city_of(dn)), ""
    return "", ""


def load_roam():
    """roam_attractions.json：文旅部官方 A 级景区名录，坐标是 GCJ-02 → 转 WGS84。"""
    raw = json.load(open(ROAM_P, encoding="utf-8"))
    rows = raw if isinstance(raw, list) else (raw.get("items") or raw.get("data") or [])
    pool = []
    for r in rows:
        if r.get("lng") is None or r.get("lat") is None:
            continue
        prov = str(r.get("province") or "")
        city = r.get("city")
        dist = r.get("district")
        if "上海" in prov:                      # roam 把上海各区写在 city 字段里（照抄 merge_spots.py）
            dist = dist or city
            city = "上海"
        lon, lat = MS.gcj2wgs(float(r["lng"]), float(r["lat"]))
        pref, _ = county_pref_of(dist or "")
        pool.append({
            "name": str(r.get("name") or "").strip(),
            "lon": lon, "lat": lat,
            "city": MS.city_of(city or ""),
            "county": (dist or "").strip(),
            "pref": pref or MS.city_of(city or ""),
            "level": MS.level_of(r.get("level")),
            "src": "roam",
        })
    return pool


def ctrip_rows():
    """携程 POI 全量：reports/ctrip_harvest.json 汇总 + cache/ctrip_harvest/*.json 原始分区缓存。"""
    rows = []
    seen = set()
    raw = json.load(open(HARVEST_P, encoding="utf-8"))
    agg = raw if isinstance(raw, list) else (raw.get("items") or raw.get("data") or [])
    for r in agg:
        rows.append(r)
    n_agg = len(rows)
    for fp in sorted(glob.glob(os.path.join(CTRIP_RAW_DIR, "*.json"))):
        try:
            d = json.load(open(fp, encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, list):
            continue
        for r in d:
            key = (r.get("name"), r.get("lon"), r.get("lat"))
            if key in seen:
                continue
            seen.add(key)
            rows.append(r)
    return rows, n_agg


def load_ctrip(rows):
    """携程 POI：坐标已是 WGS84（make_ctrip_links / merge_area_spots 都按 WGS84 用）。"""
    pool = []
    for r in rows:
        if r.get("lon") is None or r.get("lat") is None:
            continue
        dn = (r.get("districtName") or "").strip()
        pref, _ = county_pref_of(dn)
        pool.append({
            "name": str(r.get("name") or "").strip(),
            "lon": float(r["lon"]), "lat": float(r["lat"]),
            "city": pref, "county": dn, "pref": pref,
            "level": MS.level_of(r.get("level")),
            "src": "ctrip",
        })
    return pool


def load_unrated():
    """unrated_candidates.json：携程未评级池，坐标已是 WGS84。"""
    raw = json.load(open(UNRATED_P, encoding="utf-8"))
    rows = raw if isinstance(raw, list) else (raw.get("items") or raw.get("data") or [])
    pool = []
    for r in rows:
        if r.get("lon") is None or r.get("lat") is None:
            continue
        dn = (r.get("districtName") or "").strip()
        pref, _ = county_pref_of(dn)
        pool.append({
            "name": str(r.get("name") or "").strip(),
            "lon": float(r["lon"]), "lat": float(r["lat"]),
            "city": pref, "county": dn, "pref": pref,
            "level": MS.level_of(r.get("level")),
            "src": "unrated",
        })
    return pool


def build_index(pool):
    idx = {t: collections.defaultdict(list) for t in TIER_KEY}
    by_pref = collections.defaultdict(list)
    for e in pool:
        for t, fn in TIER_KEY.items():
            k = fn(e["name"])
            if k:
                idx[t][k].append(e)
        by_pref[e.get("pref") or ""].append(e)
    return idx, by_pref


# ================================================================ 名称匹配
def compat(entry, pref, county_bare):
    """城市/区县相容性：任一侧未知则不约束。"""
    if county_bare and entry.get("county"):
        eb = re.sub(r"(畲族自治县|自治县|县级市|县|市|区)$", "", entry["county"])
        if eb and eb != county_bare:
            return False
    if pref and entry.get("pref"):
        a, b = norm_pref(entry["pref"]), norm_pref(pref)
        if a != b and not a.startswith(b) and not b.startswith(a):
            return False
    return True


def pick_unique(ok, used):
    """同一市里多个同名：彼此 ≤1km 视为同一处，按 (来源优先级, 名称) 定序择一。"""
    if len(ok) == 1:
        e = ok[0]
        if e["_key"] in used:
            return None, "coord_conflict"
        return e, None
    near = [e for e in ok if all(
        MS.hav_km(e["lon"], e["lat"], o["lon"], o["lat"]) <= SAME_PLACE_KM
        for o in ok if o is not e)]
    if len(near) == len(ok):
        pick = sorted(ok, key=lambda e: (SRC_RANK.get(e["src"], 9), e["name"]))[0]
        if pick["_key"] in used:
            return None, "coord_conflict"
        return pick, None
    return None, "ambiguous"


def match_coord(idx, by_pref, name, pref, county_bare, used):
    """T1→T4 精确匹配，T5 前缀包含匹配。命中必须 1:1 唯一。返回 (entry, tier) 或 (None, 原因)。"""
    for tier in (1, 2, 3, 4):
        k = TIER_KEY[tier](name)
        if not k:
            continue
        bucket = idx[tier].get(k) or []
        if not bucket:
            continue
        ok = [e for e in bucket if compat(e, pref, county_bare)]
        if not ok:
            return None, "wrong_city"          # 同名但不在同一市县 → 不再往下退
        e, why = pick_unique(ok, used)
        if e is None:
            return None, why
        return e, tier
    # T5：主体名互为前缀（"江南长城" ↔ "江南长城-雄镇东南"），同城且唯一
    k = key_admin(name)
    if k and len(k) >= SUB_MIN_LEN:
        ok = []
        for e in by_pref.get(pref or "", []):
            ek = key_admin(e["name"])
            if not ek or len(ek) < SUB_MIN_LEN:
                continue
            if (ek.startswith(k) and len(ek) - len(k) <= SUB_MAX_DIFF) or \
               (k.startswith(ek) and len(k) - len(ek) <= SUB_MAX_DIFF):
                ok.append(e)
        if len(ok) > 1:
            e, why = pick_unique(ok, used)
            if e is None:
                return None, why
            return e, 5
        if len(ok) == 1:
            e = ok[0]
            if e["_key"] in used:
                return None, "coord_conflict"
            return e, 5
    return None, "no_match"


# ================================================================ 主流程
def main():
    data = json.load(open(SPOTS, encoding="utf-8"))
    old = data["spots"]
    P("现有 spots:", len(old))

    # ---- 车程模型（同 merge_expanded.py：在现有景点上重新拟合）----
    xs = [MS.hav_km(MS.ORIGIN[0], MS.ORIGIN[1], s["lon"], s["lat"]) for s in old]
    ys = [s["driveMin"] for s in old]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    a = my - b * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    r2 = 1 - ss_res / ss_tot
    P(f"车程模型: driveMin = {a:.3f} + {b:.4f} * km   R²={r2:.4f}  (n={n})")
    P(f"车程上限: 通用 {MS.MAX_MIN} 分钟；本轮用 {DRIVE_CAP}（仓库既有的上饶片区口径 merge_area_spots.py）")
    P(f"现有景点 driveMin 最大值: {max(ys):.1f}")

    def drive_min(lon, lat):
        return int(round(a + b * MS.hav_km(MS.ORIGIN[0], MS.ORIGIN[1], lon, lat)))

    # ---- 坐标池 ----
    roam_pool = load_roam()
    ct_rows, n_agg = ctrip_rows()
    ctrip_pool = load_ctrip(ct_rows)
    unrated_pool = load_unrated()
    P(f"坐标池: roam={len(roam_pool)}  携程={len(ctrip_pool)}（汇总 {n_agg} + 分区缓存去重后）"
      f"  unrated_candidates={len(unrated_pool)}")

    coord_pool = roam_pool + ctrip_pool + unrated_pool
    for i, e in enumerate(coord_pool):
        e["_key"] = (e["src"], e["name"], round(e["lon"], 5), round(e["lat"], 5), i)
    idx, by_pref = build_index(coord_pool)

    cand = []      # 候选
    rejected = []  # (通道, 名称, 城市, 原因, 详情)

    # =============== 通道 A：名录 no_coord 补坐标 ===============
    rz = json.load(open(ROSTERS_P, encoding="utf-8"))
    no_coord = rz.get("no_coord") or []
    used = set()
    matched_by_src = collections.Counter()
    tier_used = collections.Counter()
    a_cand = 0
    for r in no_coord:
        name = (r.get("name") or "").strip()
        city_raw = r.get("city") or ""
        pref_city, _ = ME.fix_city(city_raw)
        dist_raw = (r.get("district") or "").strip()
        # 区县校验以名录名里自带的县名为准；名录的 district 字段有脏数据
        # （实测「玉环县大鹿岛景区」district 写的是「杭州市」），只有与名录同市才采信。
        county_bare = ""
        for _full, _meta in COUNTY_TABLE.items():
            if norm_pref(_meta["pref"]) == pref_city and name.startswith(_meta["bare"]):
                county_bare = _meta["bare"]
                break
        if not county_bare and dist_raw:
            _meta = COUNTY_TABLE.get(dist_raw)
            if _meta and norm_pref(_meta["pref"]) == pref_city:
                county_bare = _meta["bare"]
        entry, tier = match_coord(idx, by_pref, name, pref_city, county_bare, used)
        if entry is None:
            rejected.append(("A_名录补坐标", name, city_raw, tier, ""))
            continue
        used.add(entry["_key"])
        matched_by_src[entry["src"]] += 1
        tier_used[tier] += 1
        prov = PROV_OF.get(city_raw, "")
        if not prov:
            # 名录 city 偶尔不是标准地级市名，退回按地级市反查省份
            for _full, _meta in COUNTY_TABLE.items():
                if norm_pref(_meta["pref"]) == pref_city:
                    prov = {31: "上海", 32: "江苏", 33: "浙江",
                            34: "安徽", 36: "江西"}.get(_meta["prov"], "")
                    if prov:
                        break
        if not prov:
            rejected.append(("A_名录补坐标", name, city_raw, "no_prov", ""))
            continue
        # 区县：优先用名录自带的县名（同市才采信），否则用坐标池给的县级名
        dist = ""
        _dn = dist_raw
        if _dn and pref_city and _dn.startswith(pref_city):
            _dn = _dn[len(pref_city):].lstrip("市")
        _dm = COUNTY_TABLE.get(_dn or "")
        if _dm and norm_pref(_dm["pref"]) == norm_pref(pref_city):
            dist = _dn
        else:
            ecounty = re.sub(r"(畲族自治县|自治县|县级市|县|市|区)$", "", entry.get("county") or "")
            if ecounty and len(ecounty) >= 2 and norm_pref(entry.get("pref")) == norm_pref(pref_city):
                dist = entry["county"]
            elif dist_raw:
                dist = dist_raw
                if dist and pref_city and dist.startswith(pref_city):
                    dist = dist[len(pref_city):].lstrip("市县区")
        cand.append({
            "name": name, "level": MS.level_of(r.get("level")), "city": pref_city,
            "district": dist, "lon": entry["lon"], "lat": entry["lat"],
            "src": "prov_%s+%s" % (prov, COORD_SRC_LABEL[entry["src"]]),
            "conf": "high", "ch": "A_名录补坐标",
            "coord_src": entry["src"], "coord_ref": entry["name"], "tier_used": tier,
            "roster_src": r.get("src") or "",
        })
        a_cand += 1
    P(f"通道A 名录 no_coord: {len(no_coord)} 条 → 匹配到坐标 {a_cand} 条"
      f"（命中层级 {json.dumps(dict(tier_used), ensure_ascii=False)}）")

    # =============== 通道 B：江西（adcode 36）+ PROV_OK 的 3A/2A/1A ===============
    roam_raw = json.load(open(ROAM_P, encoding="utf-8"))
    roam_rows = roam_raw if isinstance(roam_raw, list) else (roam_raw.get("items") or roam_raw.get("data") or [])
    b1 = b2 = 0
    for r in roam_rows:
        prov = str(r.get("province") or "")
        ad = str(r.get("adcode") or "")
        lv = MS.level_of(r.get("level"))
        is_jx = prov.startswith("江西") or ad.startswith("36")
        in_prov_ok = any(p in prov for p in ("上海", "江苏", "浙江", "安徽"))
        if is_jx:
            ch = "B1_江西"
        elif in_prov_ok and lv in ("3A", "2A", "1A"):
            ch = "B2_缺口等级"
        else:
            continue
        if r.get("lng") is None or r.get("lat") is None:
            rejected.append((ch, r.get("name") or "", prov, "no_coord", ""))
            continue
        lon, lat = MS.gcj2wgs(float(r["lng"]), float(r["lat"]))
        city = r.get("city")
        dist = r.get("district")
        if "上海" in prov:
            dist = dist or city
            city = "上海"
        pref, _ = county_pref_of(dist or "")
        cand.append({
            "name": str(r.get("name") or "").strip(), "level": lv,
            "city": MS.city_of(city or ""), "district": (dist or "").strip(),
            "lon": lon, "lat": lat, "src": "roam", "conf": "medium", "ch": ch,
            "coord_src": "roam", "coord_ref": r.get("id") or r.get("name"), "tier_used": 0,
            "roster_src": r.get("levelSource") or "",
        })
        if ch == "B1_江西":
            b1 += 1
        else:
            b2 += 1
    P(f"通道B roam 江西 {b1} 条 + roam 3A/2A/1A 缺口 {b2} 条")

    # =============== 车程 / 范围：先算标记，便于出「候选→去重→in_region→新增」漏斗 ===============
    chans = ("A_名录补坐标", "B1_江西", "B2_缺口等级")
    stat = {ch: collections.Counter() for ch in chans}
    for c in cand:
        c["in_region"] = bool(MS.in_region(c["lon"], c["lat"]))
        c["driveMin"] = drive_min(c["lon"], c["lat"])
        c["in_cap"] = c["driveMin"] <= DRIVE_CAP
        stat[c["ch"]]["候选"] += 1

    # =============== 去重：与已有景点 ===============
    old_norm = collections.defaultdict(list)
    old_clean = collections.defaultdict(list)
    for s in old:
        old_norm[MS.norm_name(s["name"])].append(s)
        old_clean[P2.clean_name(s)].append(s)

    def src_key(x):
        return x["src"].split("+")[0]

    def better(x, y):
        return (SRC_RANK.get(src_key(x), 9), LV_RANK.get(x["level"], 5)) < \
               (SRC_RANK.get(src_key(y), 9), LV_RANK.get(y["level"], 5))

    dup_old = collections.Counter()
    stage1 = []
    for c in cand:
        key = MS.norm_name(c["name"])
        ckey = P2.clean_name(c)
        olds = list(old_norm.get(key) or []) + list(old_clean.get(ckey) or [])
        near = [s for s in olds if MS.hav_km(c["lon"], c["lat"], s["lon"], s["lat"]) <= DUP_KM]
        if near:
            dup_old[c["ch"]] += 1
            rejected.append((c["ch"], c["name"], c["city"], "dup_existing", near[0]["name"]))
            continue
        stage1.append(c)
    P("与已有景点重复:", json.dumps(dict(dup_old), ensure_ascii=False))

    # =============== 去重：候选之间（同组内在范围内、来源等级更优的优先保留） ===============
    buckets = collections.defaultdict(list)
    for c in stage1:
        buckets[MS.norm_name(c["name"]) + "|" + P2.clean_name(c)].append(c)
    merged = []
    dup_new = collections.Counter()
    for key, arr in buckets.items():
        groups = []
        for c in sorted(arr, key=lambda z: (0 if (z["in_region"] and z["in_cap"]) else 1,
                                            SRC_RANK.get(src_key(z), 9),
                                            LV_RANK.get(z["level"], 5), z["name"])):
            hit = None
            for g in groups:
                if MS.hav_km(c["lon"], c["lat"], g[0]["lon"], g[0]["lat"]) <= DUP_KM:
                    hit = g
                    break
            if hit:
                dup_new[c["ch"]] += 1
                rejected.append((c["ch"], c["name"], c["city"], "dup_candidate", hit[0]["name"]))
            else:
                groups.append([c])
        merged.extend(g[0] for g in groups)
    P("候选内部重复:", json.dumps(dict(dup_new), ensure_ascii=False))

    # =============== 范围 / 车程过滤（漏斗第三步） ===============
    keep = []
    for c in merged:
        st = stat[c["ch"]]
        if not c["in_region"]:
            st["出区"] += 1
            rejected.append((c["ch"], c["name"], c["city"], "out_of_region", ""))
            continue
        if not c["in_cap"]:
            st["超车程"] += 1
            rejected.append((c["ch"], c["name"], c["city"], "too_far", "driveMin=%d" % c["driveMin"]))
            continue
        st["过范围与车程"] += 1
        keep.append(c)
    for ch in chans:
        P(f"  {ch}: {json.dumps(dict(stat[ch]), ensure_ascii=False)}")

    # =============== r89 双口径闸门：同名且 ≤0.30km 的对必须为 0 ===============
    def r89_pairs(spots_list):
        by = collections.defaultdict(list)
        for i, s in enumerate(spots_list):
            by[P2.clean_name(s)].append(i)
        pairs = []
        for cn, ids in by.items():
            for a in range(len(ids)):
                for b in range(a + 1, len(ids)):
                    x, y = spots_list[ids[a]], spots_list[ids[b]]
                    d = MS.hav_km(x["lon"], x["lat"], y["lon"], y["lat"])
                    if d <= R89_LE:
                        pairs.append((d, x.get("name"), y.get("name"), cn, ids[a], ids[b]))
        return pairs

    base_pairs = r89_pairs(old)
    P(f"r89 基线（现有 {len(old)} 条内）同名 ≤0.30km 对: {len(base_pairs)}")

    new_ids = {s["id"] for s in old}

    def mk_id(name, lon, lat):
        base = "s" + hashlib.md5((name + "%.4f%.4f" % (lon, lat)).encode("utf-8")).hexdigest()[:8]
        sid, k = base, 1
        while sid in new_ids:
            sid = base + str(k)
            k += 1
        new_ids.add(sid)
        return sid

    TIER = lambda m: "A" if m <= 90 else "B" if m <= 180 else "C" if m <= 270 else "D"
    r89_drop = collections.Counter()
    final = []
    for c in merged:
        ckey = P2.clean_name(c)
        clash = None
        for s in old:
            if P2.clean_name(s) == ckey and MS.hav_km(c["lon"], c["lat"], s["lon"], s["lat"]) <= R89_LE:
                clash = s
                break
        if clash:
            r89_drop[c["ch"]] += 1
            rejected.append((c["ch"], c["name"], c["city"], "r89_dup", clash["name"]))
            continue
        final.append(c)

    # 生成记录（16 字段，与 merge_spots.py 一致）
    new_spots = []
    new_ch = {}
    for c in sorted(final, key=lambda z: (LV_RANK.get(z["level"], 5), z["driveMin"], z["name"])):
        lv = c["level"]
        where = "".join(x for x in [c["city"], c["district"]] if x)
        c["tier"] = TIER(c["driveMin"])
        rec = {
            "id": mk_id(c["name"], c["lon"], c["lat"]),
            "name": c["name"], "en": "",
            "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
            "city": c["city"] or "未知", "level": lv, "area": where,
            "lvConf": c["conf"] if c["conf"] in ("high", "medium", "low") else "medium",
            "tier": c["tier"], "driveMin": c["driveMin"],
            "tag": (lv + " 级景区") if lv else "未评级景区",
            "spot": f"{c['name']}位于{where or c['city']}" +
                    (f"，为 {lv} 级旅游景区。" if lv else "，暂未列入 A 级景区名录。"),
            "tips": "开放时间、门票与交通以景区官方公告为准；出行前可在详情页的携程「攻略·景点」链接查看最新攻略。",
            "q": [c["name"]], "src": c["src"],
        }
        new_spots.append(rec)
        new_ch[(rec["name"], rec["lon"], rec["lat"])] = c["ch"]
    after_pairs = r89_pairs(old + new_spots)
    introduced = [p for p in after_pairs if p[4] >= len(old) or p[5] >= len(old)]
    P(f"r89 合并后同名 ≤0.30km 对: {len(after_pairs)}（其中本轮引入 {len(introduced)}）")
    if introduced:
        bad = set()
        for d, n1, n2, cn, i, j in introduced:
            if i >= len(old):
                bad.add(i)
            if j >= len(old):
                bad.add(j)
        new_spots = [s for i, s in enumerate(new_spots) if i not in bad]
        P(f"  !! 剔除 {len(bad)} 条以清零 r89 冲突")

    # =============== 写候选 JSON ===============
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(new_spots, f, ensure_ascii=False, indent=2)
    P("写出候选:", os.path.relpath(OUT_JSON, ROOT), len(new_spots))

    # =============== 统计 / 报告 ===============
    added_keys = {(s["name"], s["lon"], s["lat"]) for s in new_spots}

    def county_of(s):
        area = s.get("area") or ""
        name = s.get("name") or ""
        best = None
        for full, meta in COUNTY_TABLE.items():
            b = meta["bare"]
            if len(b) < 2:
                continue
            if b in area:
                if best is None or len(b) > len(COUNTY_TABLE[best]["bare"]):
                    best = full
        if best is None:
            for full, meta in COUNTY_TABLE.items():
                b = meta["bare"]
                if len(b) < 2:
                    continue
                if name.startswith(b):
                    if best is None or len(b) > len(COUNTY_TABLE[best]["bare"]):
                        best = full
        return best

    def is_mountain(name):
        return bool(name) and name[-1] in MOUNTAIN_ENDINGS

    merged_all = old + new_spots
    cty_cache = {id(s): county_of(s) for s in merged_all}

    def in_target(s, t):
        if t["kind"] == "pref":
            pref = t["pref"]
            c = cty_cache.get(id(s))
            if c and COUNTY_TABLE.get(c, {}).get("pref") == pref:
                return True
            return (s.get("area") or "").startswith(pref) or (s.get("city") or "") == pref
        c = cty_cache.get(id(s))
        return bool(c) and COUNTY_TABLE.get(c, {}).get("bare") == t["bare"]

    P("")
    P("=== 目标县（市）合并后统计 ===")
    P("%-12s %6s %6s %8s %8s" % ("目标", "总景点", "山名", "本轮新增", "新增山名"))
    for t in TARGETS:
        sub = [s for s in merged_all if in_target(s, t)]
        mnt = [s for s in sub if is_mountain(s.get("name"))]
        add = [s for s in sub if (s.get("name"), s.get("lon"), s.get("lat")) in added_keys]
        addm = [s for s in add if is_mountain(s.get("name"))]
        t["_total"], t["_mtn"], t["_add"], t["_addm"] = len(sub), len(mnt), len(add), len(addm)
        P("%-12s %6d %6d %8d %8d" % (t["name"], len(sub), len(mnt), len(add), len(addm)))

    P("")
    P("=== 拒绝原因分布 ===")
    rj = collections.Counter(r[3] for r in rejected)
    for k, v in rj.most_common():
        P("   %-16s %4d" % (k, v))
    P("   合计            %4d" % len(rejected))

    P("")
    P("=== 边界存疑条目（名字含目标县关键词，但落在 region 外 / 超车程）===")
    uncertain = []
    for ch, nm, cty, why, det in rejected:
        if why not in ("out_of_region", "too_far"):
            continue
        if any(t.get("bare") and t["bare"] in nm for t in TARGETS) or \
           any(t["kind"] == "pref" and t["pref"] in nm for t in TARGETS):
            uncertain.append((ch, nm, cty, why, det))
    for u in uncertain:
        P("   %-14s | %-6s | %-40s | %s" % (u[0], u[2], u[1], u[3] + (" " + u[4] if u[4] else "")))
    P("   共 %d 条" % len(uncertain))

    P("")
    P("=== 坐标来源命中统计（通道 A）===")
    for k, v in matched_by_src.most_common():
        P("   %-22s %3d" % (COORD_SRC_LABEL[k], v))
    P("")
    P("=== 新增按等级 / 来源 / 城市 ===")
    P("等级:", json.dumps(collections.Counter(s.get("level") or "无" for s in new_spots).most_common(), ensure_ascii=False))
    P("来源:", json.dumps(collections.Counter(s.get("src") for s in new_spots).most_common(), ensure_ascii=False))
    P("城市:", json.dumps(collections.Counter(s.get("city") for s in new_spots).most_common(), ensure_ascii=False))
    P("")
    P("=== r89 ===")
    P(f"BASELINE_PAIRS_LE_030={len(base_pairs)}")
    P(f"AFTER_MERGE_PAIRS_LE_030={len(after_pairs)}")
    P(f"INTRODUCED_PAIRS_LE_030={len(introduced)}")
    for d, n1, n2, cn, i, j in base_pairs:
        P(f"   基线对: {d:.3f}km | {n1} | {n2} | cn={cn}")
    P("")
    P(f"NEW_SPOTS_TOTAL={len(new_spots)}")

    P("")
    P("=== 候选明细（通道 / 城市 / 区县 / 名称 / 等级 / driveMin / tier / 坐标来源）===")
    for c in sorted(final, key=lambda z: (z["ch"], z["city"], z["name"])):
        if (c["name"], round(c["lon"], 5), round(c["lat"], 5)) not in added_keys:
            continue
        P("   %-14s | %-6s | %-10s | %-38s | %-4s | %4d | %s | %s:%s" % (
            c["ch"], c["city"], c["district"], c["name"], c["level"] or "无",
            c["driveMin"], c.get("tier", ""), COORD_SRC_LABEL[c["coord_src"]], str(c["coord_ref"])[:36]))

    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")
    print("写出报告:", os.path.relpath(OUT_TXT, ROOT))


if __name__ == "__main__":
    main()
