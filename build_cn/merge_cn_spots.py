# -*- coding: utf-8 -*-
"""把 sh / henan 既有景点数据与全国 5A 名录合并为全国图景点层（N1 + N4）。

用法：
    python build_cn/merge_cn_spots.py

产物：
    regions/cn/spots.json          全国景点数据 {meta, tiers, spots}
    reports/n1_merge_report.json   合并报告（去重明细 / 冲突 / 分档统计 / N4 5A 对账）

口径（与 docs/plan-national-map-2026-12-20.md §6 N1 / N4 对齐）：
    · 去重：同名 + 同城市 + 直线距离 < 25 km ⇒ 同一处，保留信息更全的一条；
            跨源同名 + 直线距离 < 15 km ⇒ 同一处。
    · province（prov）：景点所属省级行政区代码，取自 regions/catalog.json 的区域代码表；
      上海周边沿用历史特例代码 sh。
    · tier：全国统一分档，按各景点自身 driveMin（相对所属区域基准点的估算车程）
      统一重算：A ≤60 min，B ≤120 min，C ≤210 min，D >210 min。
      原始 tier 保留在 srcTier 字段，便于追溯。
    · driveMin / driveRef：上海周边与河南沿用 N1 基准（人民广场 / 二七广场）；
      其余省份新 5A 以所在省省会为基准（见 regions/cn/assets/5a_spots.json）。
    · N4 5A 名录（文旅部，截止 2025-03-11，359 条）：
        1 条官方名录 ⇔ 盘上 1 条 level=="5A"。
        优先复用既有站点作为官方代表（不新增重复图钉）：
          · 既有 5A 站点匹配上官方条目 ⇒ 保留并补 mctName / mctYear；
          · 既有低等级（4A 等）站点匹配上 ⇒ 升级为 5A（原等级存 srcLevel）；
          · 未匹配上 ⇒ 以 5a_spots.json 新建（srcRegion="mct5a"，id=cn5a-###）。
        未被官方名录认领的既有 5A 条目（同景区拆分/子景点重复计数）⇒ 降级为非 5A：
          level 置空，原等级存 srcLevel="5A"，n4Dedup 记录原因，不删站点。
"""
import difflib
import io
import json
import math
import os
import re
import time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.join(ROOT, "reports")
OUT = os.path.join(ROOT, "regions", "cn", "spots.json")
ASSET_5A = os.path.join(ROOT, "regions", "cn", "assets", "5a_spots.json")
ASSET_4A = os.path.join(ROOT, "regions", "cn", "assets", "4a_spots.json")
ASSET_123 = os.path.join(ROOT, "regions", "cn", "assets", "123a_spots.json")
LV_RANK = {"": 0, "1A": 1, "2A": 2, "3A": 3, "4A": 4, "5A": 5}

# ---- 源区域 → 城市 → 省级代码（上海周边历史特例代码 sh） ----
CITY_PROV = {}
for c in ["上海"]:
    CITY_PROV[c] = "sh"
for c in ["南京", "南通", "常州", "扬州", "无锡", "泰州", "盐城", "淮安", "连云港", "苏州", "镇江"]:
    CITY_PROV[c] = "jiangsu"
for c in ["杭州", "宁波", "温州", "嘉兴", "湖州", "绍兴", "舟山", "金华", "衢州", "台州", "丽水"]:
    CITY_PROV[c] = "zhejiang"
for c in ["合肥", "芜湖", "铜陵", "宣城", "池州", "滁州", "黄山"]:
    CITY_PROV[c] = "anhui"
CITY_PROV["上饶"] = "jiangxi"
HENAN_CITIES = ["三门峡", "信阳", "南阳", "周口", "商丘", "安阳", "平顶山", "开封", "新乡", "洛阳",
                "济源", "漯河", "濮阳", "焦作", "许昌", "郑州", "驻马店", "鹤壁"]
for c in HENAN_CITIES:
    CITY_PROV[c] = "henan"

TIER_BANDS = [("A", 60.0), ("B", 120.0), ("C", 210.0)]   # ≤ 界限（分钟）；其后为 D
DUP_KM_SAME_CITY = 25.0
DUP_KM_CROSS = 15.0

TIERS = {
    "A": {"name": "近程 · ≤1h", "color": "#f4a261", "height": 3.4,
          "desc": "距所属基准点（见 driveRef）车程估算 ≤1 小时"},
    "B": {"name": "中程 · 1–2h", "color": "#2a9d8f", "height": 2.6,
          "desc": "车程估算 1–2 小时"},
    "C": {"name": "远程 · 2–3.5h", "color": "#4d8fce", "height": 2.0,
          "desc": "车程估算 2–3.5 小时"},
    "D": {"name": "极限 · >3.5h", "color": "#9a6fb8", "height": 1.5,
          "desc": "车程估算超过 3.5 小时"},
}

STOP = ["风景名胜区", "旅游景区", "旅游区", "风景区", "景区", "旅游", "文化旅游区", "文化", "生态",
        "世界文化遗产", "国家公园", "国家", "博物院", "博物馆", "度假区", "游览区", "公园", "古镇", "古城"]


def haversine_km(a, b):
    r = math.pi / 180
    dlat = (b["lat"] - a["lat"]) * r
    dlon = (b["lon"] - a["lon"]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a["lat"] * r) * math.cos(b["lat"] * r) * math.sin(dlon / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def norm_name(n):
    return re.sub(r"[\s　·・,，。.、:：;；'\"“”‘’()（）\[\]【】-]", "", (n or "").strip().lower())


def norm5(n):
    s = re.sub(r"[（(].*?[)）]", "", n or "")
    s = re.sub(r"[\s·•\-—–、,，.。:：;；'\"/]", "", s)
    for w in STOP:
        s = s.replace(w, "")
    return s


def sim5(a, b):
    if not a or not b:
        return 0.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    if a in b or b in a:
        r = max(r, 0.62 + 0.38 * min(len(a), len(b)) / max(len(a), len(b)))
    return r


def tier_of(drive_min):
    for k, lim in TIER_BANDS:
        if drive_min <= lim:
            return k
    return "D"


def load_source(code, ref):
    p = os.path.join(ROOT, "regions", code, "spots.json")
    with io.open(p, encoding="utf-8") as f:
        d = json.load(f)
    out = []
    for s in d["spots"]:
        city = s.get("city") or ""
        prov = CITY_PROV.get(city)
        r = dict(s)
        r["prov"] = prov
        r["srcRegion"] = code
        r["driveRef"] = ref
        r["srcTier"] = s.get("tier")
        out.append(r)
    return d, out


def score(r):
    """信息完整度打分：等级 > 介绍 > 提示 > 关键词 > 配图字段"""
    return (2 if r.get("level") else 0) + (1 if r.get("spot") else 0) + (1 if r.get("tips") else 0) + \
           (1 if r.get("q") else 0) + (1 if r.get("area") else 0)


def dedupe(recs):
    by_name = defaultdict(list)
    for r in recs:
        by_name[norm_name(r["name"])].append(r)
    dropped, kept = [], []
    for key, group in by_name.items():
        group = sorted(group, key=lambda r: (-score(r), r["id"]))
        survivors = []
        for r in group:
            merged = False
            for k in survivors:
                same_city = (r.get("city") or "") == (k.get("city") or "")
                limit = DUP_KM_SAME_CITY if same_city else DUP_KM_CROSS
                d = haversine_km(r, k)
                if d <= limit:
                    dropped.append({
                        "dropId": r["id"], "dropName": r["name"], "dropCity": r.get("city"),
                        "keepId": k["id"], "keepName": k["name"], "keepCity": k.get("city"),
                        "distanceKm": round(d, 2), "sameCity": same_city,
                        "dropSrc": r["srcRegion"], "keepSrc": k["srcRegion"],
                        "dropLevel": r.get("level"), "keepLevel": k.get("level"),
                    })
                    merged = True
                    break
            if not merged:
                survivors.append(r)
        kept.extend(survivors)
    return kept, dropped


def new_spot_from_5a(a):
    yr = a.get("year") or ""
    return {
        "id": a["id"],
        "name": a["name"],
        "en": "",
        "lat": a["lat"],
        "lon": a["lon"],
        "city": a["city"],
        "level": "5A",
        "area": a["mctName"],
        "lvConf": "high",
        "driveMin": a["driveMin"],
        "tag": "国家5A级旅游景区",
        "spot": "国家5A级旅游景区（文旅部全国5A名录，评定年份 %s；N4 全国名录入库，暂无详细图文介绍）。" % (yr or "见名录"),
        "tips": "名录收录信息，暂无详细游玩攻略；出行前请查询景区官方开放与预约信息。",
        "q": [a["name"], a["mctName"], a["city"] + a["name"]],
        "prov": a["prov"],
        "srcRegion": "mct5a",
        "srcTier": None,
        "driveRef": a["driveRef"],
        "src": "mct5a:2025-03-11",
        "mctName": a["mctName"],
        "mctYear": yr,
    }


def new_spot_from_4a(a):
    yr = a.get("year") or ""
    raw = a.get("rawName") or a["name"]
    return {
        "id": a["id"],
        "name": a["name"],
        "en": "",
        "lat": a["lat"],
        "lon": a["lon"],
        "city": a["city"],
        "level": "4A",
        "area": raw,
        "lvConf": "high",
        "driveMin": a["driveMin"],
        "tag": "国家4A级旅游景区",
        "spot": "国家4A级旅游景区（全国4A名录，评定年份 %s；N5 全国名录入库，暂无详细图文介绍）。" % (yr or "见名录"),
        "tips": "名录收录信息，暂无详细游玩攻略；出行前请查询景区官方开放与预约信息。",
        "q": [a["name"], raw, a["city"] + a["name"]],
        "prov": a["prov"],
        "srcRegion": "park4a",
        "srcTier": None,
        "driveRef": a["driveRef"],
        "src": "park4a:gjgy.com",
        "n5AssetId": a["id"],
        "n5RawName": raw,
        "n5Year": yr,
    }


def merge_4a(recs, assets_doc):
    """N5：把公园网全国 4A 名录并入站点集合（口径见 docs/handoff-2026-12-20-n5-4a.md）。
      · 5A 优先：同省 5A 近同名同址（sim5≥0.92 且 ≤5km）⇒ 4A 条目跳过不另建（保留 5A），记 skipped5A；
      · 既有 4A：同省 ≤40km，sim5≥0.72 或（sim5≥0.55 且 ≤8km）⇒ 认领既有站（一对一贪心，得分 +0.25 加权）；
      · 其它等级（含空等级）：仅 sim5≥0.85 且 ≤10km 才升级为 4A（原等级存 srcLevel）；
      · 未匹配 ⇒ 新建 cn4a-####（srcRegion="park4a"）；
      · 既有 4A 未被认领 ⇒ 不删站，降级 level=""，srcLevel="4A"，n5Dedup 溯源；
      · 断言：level=="4A" 条数 == 有坐标名录条数 − skipped5A。"""
    spots4 = assets_doc.get("spots") or []
    noc4 = assets_doc.get("noCoord") or []
    assert len(spots4) + len(noc4) == assets_doc["meta"]["count"], "4A asset count mismatch"

    by_prov = defaultdict(list)
    for r in recs:
        by_prov[r.get("prov")].append(r)
    five_by_prov = defaultdict(list)
    for r in recs:
        if r.get("level") == "5A":
            five_by_prov[r.get("prov")].append(r)

    info = {"skipped5A": [], "matchedExisting4A": [], "upgradedExisting": [], "addedNew": [],
            "downgradedExisting4A": []}

    active = []
    for a in spots4:
        an = norm5(a["name"])
        hit = None
        for s in five_by_prov.get(a["prov"], []):
            d = haversine_km(s, a)
            if d <= 5.0 and sim5(an, norm5(s["name"])) >= 0.92:
                hit = (s, d)
                break
        if hit:
            s, d = hit
            info["skipped5A"].append({
                "assetId": a["id"], "name": a["name"], "rawName": a.get("rawName"), "prov": a["prov"],
                "fiveId": s["id"], "fiveName": s["name"],
                "sim": round(sim5(an, norm5(s["name"])), 2), "km": round(d, 1),
            })
        else:
            active.append(a)

    existed4 = [r for r in recs if r.get("level") == "4A"]

    pairs = []
    for ai, a in enumerate(active):
        an = norm5(a["name"])
        for r in by_prov.get(a["prov"], []):
            if r.get("level") == "5A":
                continue
            d = haversine_km(r, a)
            if d > 40:
                continue
            rn = norm5(r.get("name"))
            ra = norm5(r.get("area") or "")
            ns = max(sim5(an, rn), sim5(an, ra) if ra else 0.0)
            if r.get("level") == "4A":
                if not (ns >= 0.72 or (ns >= 0.55 and d <= 8)):
                    continue
                sc = ns + max(0.0, 1.0 - d / 40.0) * 0.25 + 0.25
            else:
                if ns < 0.85 or d > 10:
                    continue
                sc = ns + max(0.0, 1.0 - d / 40.0) * 0.25
            pairs.append((sc, ns, d, ai, r))
    pairs.sort(key=lambda x: -x[0])
    used_a, used_r = {}, {}
    for sc, ns, d, ai, r in pairs:
        if ai in used_a or r["id"] in used_r:
            continue
        used_a[ai] = (sc, ns, d, r)
        used_r[r["id"]] = ai

    for ai, a in enumerate(active):
        if ai in used_a:
            sc, ns, d, r = used_a[ai]
            prev = r.get("level") or ""
            base = {
                "assetId": a["id"], "name": a["name"], "rawName": a.get("rawName"),
                "spotId": r["id"], "spotName": r["name"], "prov": a["prov"],
                "sim": round(ns, 2), "km": round(d, 1),
            }
            if prev == "4A":
                info["matchedExisting4A"].append(base)
            else:
                r["level"] = "4A"
                r["lvConf"] = "high"
                r["srcLevel"] = prev
                r["n5Upgraded"] = True
                base["prevLevel"] = prev
                info["upgradedExisting"].append(base)
            r["n5AssetId"] = a["id"]
            r["n5RawName"] = a.get("rawName") or a["name"]
            if a.get("year"):
                r["n5Year"] = a["year"]
            if not r.get("area"):
                r["area"] = a.get("rawName") or a["name"]
        else:
            nr = new_spot_from_4a(a)
            recs.append(nr)
            info["addedNew"].append({
                "assetId": a["id"], "name": a["name"], "rawName": a.get("rawName"),
                "prov": a["prov"], "city": a["city"],
            })

    for r in existed4:
        if r["id"] not in used_r:
            r["srcLevel"] = "4A"
            r["level"] = ""
            r["n5Dedup"] = "原文旅4A条目，N5 并入全国4A名录（未单列）"
            info["downgradedExisting4A"].append({
                "id": r["id"], "name": r["name"], "prov": r.get("prov"), "city": r.get("city"),
                "area": r.get("area"),
            })

    four = [r for r in recs if r.get("level") == "4A"]
    assert len(four) == len(active), "4A count mismatch: %d vs active %d" % (len(four), len(active))
    return recs, info, len(active)


def new_spot_from_123(a):
    lv = a["level"]
    raw = a.get("rawName") or a["name"]
    yr = a.get("year") or ""
    return {
        "id": a["id"],
        "name": a["name"],
        "en": "",
        "lat": a["lat"],
        "lon": a["lon"],
        "city": a["city"],
        "level": lv,
        "area": raw,
        "lvConf": "high",
        "driveMin": a["driveMin"],
        "tag": "国家%s级旅游景区" % lv,
        "spot": "国家%s级旅游景区（公开名录%s；N6 低等级名录入库，暂无详细图文介绍）。" % (
            lv, "，发布年份 %s" % yr if yr else ""),
        "tips": "名录收录信息，暂无详细游玩攻略；出行前请查询景区官方开放与预约信息。",
        "q": [a["name"], raw, a["city"] + a["name"]],
        "prov": a["prov"],
        "srcRegion": "roam123a",
        "srcTier": None,
        "driveRef": a["driveRef"],
        "src": "roam123a:official",
        "n6AssetId": a["id"],
        "n6RawName": raw,
    }


def merge_low(recs, assets_doc):
    """N6：把 roam 公开名录的 3A/2A/1A 并入站点集合（增量口径，不降级既有低等级站）。
      · 既有更高等级（rank > asset）：同省 ≤5km 且 sim5≥0.92 ⇒ 该名录条跳过（skippedHigh），不另建；
      · 既有同级：同省 ≤40km，sim5≥0.72 或（sim5≥0.55 且 ≤8km）⇒ 认领既有站（一对一贪心，得分 +0.25）；
      · 既有更低等级（含空等级）：同省 ≤10km 且 sim5≥0.85 ⇒ 升级为该等级（原等级存 srcLevel）；
      · 未匹配 ⇒ 新建 cn3a-*/cn2a-*/cn1a-*（srcRegion="roam123a"，id 取自资产）；
      · 既有低等级站未被认领 ⇒ 保留不动（公开名录为部分省份口径，非全量权威名录，不做降级）；
      · 处理顺序 3A → 2A → 1A（高等级优先占位）；按等级断言对账。"""
    assets = assets_doc.get("spots") or []
    assert len(assets) == assets_doc["meta"]["count"], "123a asset count mismatch"

    order = {"3A": 0, "2A": 1, "1A": 2}
    assets_sorted = sorted(assets, key=lambda a: order.get(a["level"], 9))
    by_prov = defaultdict(list)
    for r in recs:
        by_prov[r.get("prov")].append(r)

    before_lv = Counter((r.get("level") or "") for r in recs)
    existed_low = [r for r in recs if (r.get("level") or "") in ("3A", "2A", "1A")]

    info = {"skippedHigh": [], "matchedExisting": [], "upgradedExisting": [], "addedNew": [],
            "keptExistingUnclaimed": []}
    active = []
    for a in assets_sorted:
        an = norm5(a["name"])
        ar = LV_RANK.get(a["level"], 0)
        hit = None
        for s in by_prov.get(a["prov"], []):
            sr = LV_RANK.get(s.get("level") or "", 0)
            if sr <= ar:
                continue
            d = haversine_km(s, a)
            if d <= 5.0 and sim5(an, norm5(s["name"])) >= 0.92:
                hit = (s, d)
                break
        if hit:
            s, d = hit
            info["skippedHigh"].append({
                "assetId": a["id"], "name": a["name"], "rawName": a.get("rawName"), "level": a["level"],
                "prov": a["prov"], "highId": s["id"], "highName": s["name"], "highLevel": s.get("level"),
                "sim": round(sim5(an, norm5(s["name"])), 2), "km": round(d, 1),
            })
        else:
            active.append(a)

    pairs = []
    for ai, a in enumerate(active):
        an = norm5(a["name"])
        ar = LV_RANK.get(a["level"], 0)
        for r in by_prov.get(a["prov"], []):
            sr = LV_RANK.get(r.get("level") or "", 0)
            d = haversine_km(r, a)
            if d > 40:
                continue
            rn = norm5(r.get("name"))
            ra = norm5(r.get("area") or "")
            ns = max(sim5(an, rn), sim5(an, ra) if ra else 0.0)
            if sr == ar:
                if not (ns >= 0.72 or (ns >= 0.55 and d <= 8)):
                    continue
                sc = ns + max(0.0, 1.0 - d / 40.0) * 0.25 + 0.25
            elif sr < ar:
                if ns < 0.85 or d > 10:
                    continue
                sc = ns + max(0.0, 1.0 - d / 40.0) * 0.25
            else:
                continue
            pairs.append((sc, ns, d, ai, r))
    pairs.sort(key=lambda x: -x[0])
    used_a, used_r = {}, {}
    for sc, ns, d, ai, r in pairs:
        if ai in used_a or r["id"] in used_r:
            continue
        used_a[ai] = (sc, ns, d, r)
        used_r[r["id"]] = ai

    for ai, a in enumerate(active):
        if ai in used_a:
            sc, ns, d, r = used_a[ai]
            prev = r.get("level") or ""
            base = {"assetId": a["id"], "name": a["name"], "rawName": a.get("rawName"), "level": a["level"],
                    "spotId": r["id"], "spotName": r["name"], "prov": a["prov"],
                    "sim": round(ns, 2), "km": round(d, 1)}
            if prev == a["level"]:
                info["matchedExisting"].append(base)
            else:
                r["level"] = a["level"]
                r["lvConf"] = "high"
                r["srcLevel"] = prev
                r["n6Upgraded"] = True
                base["prevLevel"] = prev
                info["upgradedExisting"].append(base)
                if not r.get("tag"):
                    r["tag"] = "国家%s级旅游景区" % a["level"]
            r["n6AssetId"] = a["id"]
            r["n6RawName"] = a.get("rawName") or a["name"]
            if not r.get("area"):
                r["area"] = a.get("rawName") or a["name"]
        else:
            nr = new_spot_from_123(a)
            recs.append(nr)
            info["addedNew"].append({
                "assetId": a["id"], "name": a["name"], "rawName": a.get("rawName"),
                "level": a["level"], "prov": a["prov"], "city": a["city"],
            })

    for r in existed_low:
        if r["id"] not in used_r:
            info["keptExistingUnclaimed"].append({
                "id": r["id"], "name": r["name"], "level": r.get("level"),
                "prov": r.get("prov"), "city": r.get("city"),
            })

    # ---- 对账断言 ----
    after_lv = Counter((r.get("level") or "") for r in recs)
    for lv in ("3A", "2A", "1A"):
        n_asset = sum(1 for a in assets if a["level"] == lv)
        n_skip = sum(1 for x in info["skippedHigh"] if x["level"] == lv)
        n_match = sum(1 for x in info["matchedExisting"] if x["level"] == lv)
        n_up = sum(1 for x in info["upgradedExisting"] if x["level"] == lv)
        n_new = sum(1 for x in info["addedNew"] if x["level"] == lv)
        assert n_asset == n_skip + n_match + n_up + n_new, (
            "%s asset reconcile mismatch: %d vs %d" % (lv, n_asset, n_skip + n_match + n_up + n_new))
        up_in = n_up
        up_out = sum(1 for x in info["upgradedExisting"] if x.get("prevLevel") == lv)
        assert after_lv[lv] == before_lv[lv] + n_new + up_in - up_out, (
            "%s level count mismatch: %d vs %d" % (lv, after_lv[lv], before_lv[lv] + n_new + up_in - up_out))
    return recs, info


def merge_5a(recs, assets):
    """把 359 条官方 5A 名录并入站点集合，保证 level=='5A' 恰为名录条数。
    返回 (recs, info)；info 含对账明细。"""
    by_prov = defaultdict(list)
    for r in recs:
        by_prov[r.get("prov")].append(r)

    # ---- 淘汰赛：为每条官方名录找最合适的既有站点（一对一） ----
    pairs = []
    for ai, a in enumerate(assets):
        an = norm5(a["name"])
        am = norm5(a["mctName"])
        for r in by_prov.get(a["prov"], []):
            d = haversine_km(r, a)
            if d > 40:
                continue
            rn = norm5(r.get("name"))
            ra = norm5(r.get("area") or "")
            ns = max(sim5(an, rn), sim5(am, rn), sim5(an, ra) if ra else 0.0)
            if ns < 0.30 or (ns < 0.72 and d > 35):
                continue
            # 既有低等级站点仅在「近同名且同址」时才升级为 5A；否则新建 5A 站点（避免把湖泊/索道等误升）
            if r.get("level") != "5A" and (ns < 0.85 or d > 10):
                continue
            sc = ns + max(0.0, 1.0 - d / 40.0) * 0.25 + (0.40 if r.get("level") == "5A" else 0.0)
            pairs.append((sc, ns, d, ai, r))
    pairs.sort(key=lambda x: -x[0])
    used_a, used_r = {}, {}
    for sc, ns, d, ai, r in pairs:
        if ai in used_a or r["id"] in used_r:
            continue
        used_a[ai] = (sc, ns, d, r)
        used_r[r["id"]] = ai

    info = {"matchedExisting5A": [], "upgradedExisting": [], "addedNew": [], "downgradedExisting5A": []}
    existed = list(recs)
    matched_existing = {}
    for ai, a in enumerate(assets):
        if ai in used_a:
            sc, ns, d, r = used_a[ai]
            matched_existing[ai] = r
            if r.get("level") == "5A":
                info["matchedExisting5A"].append({
                    "assetId": a["id"], "mctName": a["mctName"], "spotId": r["id"],
                    "spotName": r["name"], "prov": a["prov"], "sim": round(ns, 2), "km": round(d, 1),
                })
            else:
                prev = r.get("level") or ""
                r["level"] = "5A"
                r["lvConf"] = "high"
                if not r.get("area"):
                    r["area"] = a["mctName"]
                r["srcLevel"] = prev
                r["n4Upgraded"] = True
                info["upgradedExisting"].append({
                    "assetId": a["id"], "mctName": a["mctName"], "spotId": r["id"],
                    "spotName": r["name"], "prov": a["prov"], "prevLevel": prev,
                    "sim": round(ns, 2), "km": round(d, 1),
                })
            r["mctName"] = a["mctName"]
            r["mctYear"] = a.get("year") or ""
            if r.get("level") == "5A":
                r["level"] = "5A"
        else:
            nr = new_spot_from_5a(a)
            recs.append(nr)
            info["addedNew"].append({"assetId": a["id"], "mctName": a["mctName"], "name": a["name"],
                                     "prov": a["prov"], "city": a["city"]})

    # ---- 未被官方名录认领的既有 5A ⇒ 降级为普通站点（保留、不删） ----
    for r in existed:
        if r.get("level") == "5A" and r["id"] not in used_r:
            r["srcLevel"] = "5A"
            r["level"] = ""
            r["n4Dedup"] = "原文旅5A条目，N4 并入文旅部全国5A名录（未单列）"
            info["downgradedExisting5A"].append({
                "id": r["id"], "name": r["name"], "prov": r.get("prov"), "city": r.get("city"),
                "area": r.get("area"),
            })

    # 保持 <= 1:1：校验
    five = [r for r in recs if r.get("level") == "5A"]
    assert len(five) == len(assets), "5A count mismatch: %d vs asset %d" % (len(five), len(assets))
    return recs, info


def main():
    t0 = time.time()
    sh_doc, sh_recs = load_source("sh", "上海市中心（人民广场）")
    hn_doc, hn_recs = load_source("henan", "郑州市中心（二七广场）")
    recs = sh_recs + hn_recs
    before = len(recs)

    unknown_city = sorted({(r.get("city") or "?") for r in recs if not r.get("prov")})
    kept, dropped = dedupe(recs)

    # ---- N4：并入文旅部全国 5A 名录（359 条） ----
    with io.open(ASSET_5A, encoding="utf-8") as f:
        a5doc = json.load(f)
    assets = a5doc["spots"]
    kept, info5 = merge_5a(kept, assets)
    after_n4 = len(kept)

    # ---- N5：并入公园网全国 4A 名录（有坐标 4,235 条） ----
    with io.open(ASSET_4A, encoding="utf-8") as f:
        a4doc = json.load(f)
    kept, info4, active4 = merge_4a(kept, a4doc)
    after_n5 = len(kept)

    # ---- N6：并入 roam 公开名录 3A / 2A / 1A（有坐标 917 条） ----
    with io.open(ASSET_123, encoding="utf-8") as f:
        a123doc = json.load(f)
    kept, info6 = merge_low(kept, a123doc)
    after_n6 = len(kept)

    # 车程分档（全国统一）
    for r in kept:
        dm = float(r.get("driveMin") or 0)
        r["tier"] = tier_of(dm)

    # id 唯一性（不同源前缀已不同，仍做兜底）
    seen = {}
    id_renamed = []
    for r in kept:
        base = r["id"]
        if base in seen:
            nid = "%s-%s" % (r["srcRegion"], base)
            while nid in seen:
                nid += "x"
            id_renamed.append({"old": base, "new": nid})
            r["id"] = nid
        seen[r["id"]] = r

    # 输出字段（保持与既有 spots.json 结构兼容 + 全国新增字段）
    out_spots = []
    keep_ext = ["mctName", "mctYear", "srcLevel", "n4Upgraded", "n4Dedup",
                "n5AssetId", "n5RawName", "n5Year", "n5Upgraded", "n5Dedup",
                "n6AssetId", "n6RawName", "n6Upgraded"]
    for r in kept:
        o = {k: r[k] for k in ["id", "name", "en", "lat", "lon", "city", "level", "area",
                              "lvConf", "tier", "driveMin", "tag", "spot", "tips", "q"]
             if k in r}
        o["prov"] = r["prov"]
        o["srcRegion"] = r["srcRegion"]
        o["srcTier"] = r["srcTier"]
        o["driveRef"] = r["driveRef"]
        for k in keep_ext:
            if k in r and r[k] is not None and r[k] != "":
                o[k] = r[k]
        if "src" in r:
            o["src"] = r["src"]
        if "ctripBiz" in r:
            o["ctripBiz"] = r["ctripBiz"]
        out_spots.append(o)

    prov_order = sorted({o["prov"] for o in out_spots if o["prov"]})
    out_spots.sort(key=lambda o: (prov_order.index(o["prov"]) if o["prov"] else 99,
                                   o.get("city") or "", float(o.get("driveMin") or 0)))

    five_spots = [o for o in out_spots if o.get("level") == "5A"]
    four_spots = [o for o in out_spots if o.get("level") == "4A"]
    three_spots = [o for o in out_spots if o.get("level") == "3A"]
    two_spots = [o for o in out_spots if o.get("level") == "2A"]
    one_spots = [o for o in out_spots if o.get("level") == "1A"]
    meta = {
        "origin": {"name": "多源合并（上海周边 / 河南 / 文旅部全国5A名录 / 公园网全国4A名录 / roam公开名录3A-2A-1A）", "lat": None, "lon": None},
        "note": "driveMin 为各景点相对其所属基准点的估算单程车程：上海周边与河南沿用 N1 基准（人民广场 / 二七广场），"
                "其余省份新 5A / 4A / 3A / 2A / 1A 以所在省省会为基准（详见各站 driveRef），不同基准互不可直接比较；tier 已按全国统一分档重算。",
        "merge": {
            "generatedBy": "build_cn/merge_cn_spots.py",
            "sources": ["regions/sh/spots.json", "regions/henan/spots.json", "regions/cn/assets/5a_spots.json",
                        "regions/cn/assets/4a_spots.json", "regions/cn/assets/123a_spots.json"],
            "inputTotal": before,
            "outputTotal": len(out_spots),
            "deduped": len(dropped),
            "dupRule": "同名 + 同城市 + <25km ⇒ 合并；跨源同名 + <15km ⇒ 合并",
            "tierBands": {"A": "<=60min", "B": "<=120min", "C": "<=210min", "D": ">210min"},
            "unknownCities": unknown_city,
            "idRenamed": id_renamed,
            "n4": {
                "asset": "regions/cn/assets/5a_spots.json",
                "assetCount": len(assets),
                "dataAsOf": a5doc.get("meta", {}).get("dataAsOf"),
                "matchedExisting5A": len(info5["matchedExisting5A"]),
                "upgradedExisting": len(info5["upgradedExisting"]),
                "addedNew": len(info5["addedNew"]),
                "downgradedExisting5A": len(info5["downgradedExisting5A"]),
                "level5AAfter": len(five_spots),
            },
            "n5": {
                "asset": "regions/cn/assets/4a_spots.json",
                "directoryCount": a4doc["meta"]["count"],
                "placed": len(a4doc["spots"]),
                "noCoord": len(a4doc["noCoord"]),
                "skipped5A": len(info4["skipped5A"]),
                "matchedExisting4A": len(info4["matchedExisting4A"]),
                "upgradedExisting": len(info4["upgradedExisting"]),
                "addedNew": len(info4["addedNew"]),
                "downgradedExisting4A": len(info4["downgradedExisting4A"]),
                "level4AAfter": len(four_spots),
            },
            "n6": {
                "asset": "regions/cn/assets/123a_spots.json",
                "directoryCount": a123doc["meta"]["count"],
                "levels": a123doc["meta"].get("levels"),
                "skippedHigh": len(info6["skippedHigh"]),
                "matchedExisting": len(info6["matchedExisting"]),
                "upgradedExisting": len(info6["upgradedExisting"]),
                "addedNew": len(info6["addedNew"]),
                "keptExistingUnclaimed": len(info6["keptExistingUnclaimed"]),
                "level3AAfter": len(three_spots),
                "level2AAfter": len(two_spots),
                "level1AAfter": len(one_spots),
            },
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
    }
    doc = {"meta": meta, "tiers": TIERS, "spots": out_spots}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))

    stats = {
        "total": len(out_spots),
        "byProvince": dict(Counter(o["prov"] for o in out_spots)),
        "byLevel": dict(Counter((o.get("level") or "无") for o in out_spots)),
        "byTier": dict(Counter(o["tier"] for o in out_spots)),
        "bySrcRegion": dict(Counter(o["srcRegion"] for o in out_spots)),
        "cities": len({o.get("city") for o in out_spots}),
        "deduped": len(dropped),
        "dupDetail": dropped,
        "unknownCities": unknown_city,
        "idRenamed": id_renamed,
        "tierChanged": sum(1 for o in out_spots if o["tier"] != o["srcTier"]),
        "bytes": os.path.getsize(OUT),
        "elapsed": round(time.time() - t0, 1),
        "n4": {
            "assetCount": len(assets),
            "afterN4Total": after_n4,
            "level5AAfter": len(five_spots),
            "fiveAByProv": dict(Counter(o["prov"] for o in five_spots)),
            "matchedExisting5A": info5["matchedExisting5A"],
            "upgradedExisting": info5["upgradedExisting"],
            "addedNew": info5["addedNew"],
            "downgradedExisting5A": info5["downgradedExisting5A"],
        },
        "n6": {
            "directoryCount": a123doc["meta"]["count"],
            "levels": a123doc["meta"].get("levels"),
            "afterN6Total": after_n6,
            "level3AAfter": len(three_spots),
            "level2AAfter": len(two_spots),
            "level1AAfter": len(one_spots),
            "threeAByProv": dict(Counter(o["prov"] for o in three_spots)),
            "twoAByProv": dict(Counter(o["prov"] for o in two_spots)),
            "oneAByProv": dict(Counter(o["prov"] for o in one_spots)),
            "skippedHigh": info6["skippedHigh"],
            "matchedExisting": info6["matchedExisting"],
            "upgradedExisting": info6["upgradedExisting"],
            "addedNew": info6["addedNew"],
            "keptExistingUnclaimed": info6["keptExistingUnclaimed"],
        },
        "n5": {
            "directoryCount": a4doc["meta"]["count"],
            "placed": len(a4doc["spots"]),
            "noCoord": len(a4doc["noCoord"]),
            "coordSources": a4doc["meta"].get("coordSources"),
            "afterN5Total": after_n5,
            "level4AAfter": len(four_spots),
            "fourAByProv": dict(Counter(o["prov"] for o in four_spots)),
            "active4": active4,
            "skipped5A": info4["skipped5A"],
            "matchedExisting4A": info4["matchedExisting4A"],
            "upgradedExisting": info4["upgradedExisting"],
            "addedNew": info4["addedNew"],
            "downgradedExisting4A": info4["downgradedExisting4A"],
        },
    }
    os.makedirs(REPORTS, exist_ok=True)
    rp = os.path.join(REPORTS, "n1_merge_report.json")
    with io.open(rp, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    print("[merge] total=%d (in=%d dedup=%d) prov=%s tier=%s level=%s" % (
        stats["total"], before, len(dropped), stats["byProvince"], stats["byTier"], stats["byLevel"]))
    print("[merge] N4 5A=%d (matched5A=%d upgraded=%d new=%d downgradedOld=%d) cities=%d bytes=%d" % (
        len(five_spots), len(info5["matchedExisting5A"]), len(info5["upgradedExisting"]),
        len(info5["addedNew"]), len(info5["downgradedExisting5A"]), stats["cities"], stats["bytes"]))
    print("[merge] N5 4A=%d (active=%d skipped5A=%d matched4A=%d upgraded=%d new=%d downgradedOld=%d) total=%d" % (
        len(four_spots), active4, len(info4["skipped5A"]), len(info4["matchedExisting4A"]),
        len(info4["upgradedExisting"]), len(info4["addedNew"]), len(info4["downgradedExisting4A"]),
        len(out_spots)))
    print("[merge] N5 skipped5A=%s" % [(x["name"], x["fiveName"], x["sim"], x["km"]) for x in info4["skipped5A"]])
    print("[merge] N6 low=%d (assets=%s skippedHigh=%d matchedExisting=%d upgraded=%d new=%d keptUnclaimed=%d) 3A=%d 2A=%d 1A=%d total=%d" % (
        len(a123doc["spots"]), a123doc["meta"].get("levels"), len(info6["skippedHigh"]),
        len(info6["matchedExisting"]), len(info6["upgradedExisting"]), len(info6["addedNew"]),
        len(info6["keptExistingUnclaimed"]), len(three_spots), len(two_spots), len(one_spots), len(out_spots)))
    print("[merge] N6 skippedHigh=%s" % [(x["name"], x["level"], x["highName"], x["highLevel"], x["sim"], x["km"]) for x in info6["skippedHigh"]])
    print("[merge] N6 upgraded=%s" % [(x["name"], x["level"], x["spotName"], x["prevLevel"], x["sim"], x["km"]) for x in info6["upgradedExisting"]])
    print("[merge] report -> %s" % rp)


if __name__ == "__main__":
    main()
