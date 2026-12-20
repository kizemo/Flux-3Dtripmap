# -*- coding: utf-8 -*-
"""把 sh / henan 既有景点数据合并为全国图景点层（N1）。

用法：
    python build_cn/merge_cn_spots.py

产物：
    regions/cn/spots.json          全国景点数据 {meta, tiers, spots}
    reports/n1_merge_report.json   合并报告（去重明细 / 冲突 / 分档统计）

口径（与 docs/plan-national-map-2026-12-20.md §6 N1 对齐）：
    · 去重：同名 + 同城市 + 直线距离 < 25 km ⇒ 同一处，保留信息更全的一条；
            跨源同名 + 直线距离 < 15 km ⇒ 同一处。
    · province（prov）：景点所属省级行政区代码，取自 regions/catalog.json 的区域代码表；
      上海周边沿用历史特例代码 sh。
    · tier：全国统一分档，按各景点自身 driveMin（相对所属区域基准点的估算车程）
      统一重算：A ≤60 min，B ≤120 min，C ≤210 min，D >210 min。
      原始 tier 保留在 srcTier 字段，便于追溯。
    · driveMin / driveRef：车程与基准点来自各自源区域（上海 / 郑州），互不可直接比较。
"""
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
          "desc": "距所属区域基准点（上海 / 郑州）车程估算 ≤1 小时"},
    "B": {"name": "中程 · 1–2h", "color": "#2a9d8f", "height": 2.6,
          "desc": "车程估算 1–2 小时"},
    "C": {"name": "远程 · 2–3.5h", "color": "#4d8fce", "height": 2.0,
          "desc": "车程估算 2–3.5 小时"},
    "D": {"name": "极限 · >3.5h", "color": "#9a6fb8", "height": 1.5,
          "desc": "车程估算超过 3.5 小时"},
}


def haversine_km(a, b):
    r = math.pi / 180
    dlat = (b["lat"] - a["lat"]) * r
    dlon = (b["lon"] - a["lon"]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a["lat"] * r) * math.cos(b["lat"] * r) * math.sin(dlon / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def norm_name(n):
    return re.sub(r"[\s　·・,，。.、:：;；'\"“”‘’()（）\[\]【】-]", "", (n or "").strip().lower())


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


def main():
    t0 = time.time()
    sh_doc, sh_recs = load_source("sh", "上海市中心（人民广场）")
    hn_doc, hn_recs = load_source("henan", "郑州市中心（二七广场）")
    recs = sh_recs + hn_recs
    before = len(recs)

    unknown_city = sorted({(r.get("city") or "?") for r in recs if not r.get("prov")})
    kept, dropped = dedupe(recs)

    # 车程分档（全国统一）
    for r in kept:
        r["tier"] = tier_of(float(r.get("driveMin") or 0))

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
    for r in kept:
        o = {k: r[k] for k in ["id", "name", "en", "lat", "lon", "city", "level", "area",
                              "lvConf", "tier", "driveMin", "tag", "spot", "tips", "q"]
             if k in r}
        o["prov"] = r["prov"]
        o["srcRegion"] = r["srcRegion"]
        o["srcTier"] = r["srcTier"]
        o["driveRef"] = r["driveRef"]
        if "src" in r:
            o["src"] = r["src"]
        if "ctripBiz" in r:
            o["ctripBiz"] = r["ctripBiz"]
        out_spots.append(o)

    prov_order = sorted({o["prov"] for o in out_spots if o["prov"]})
    out_spots.sort(key=lambda o: (prov_order.index(o["prov"]) if o["prov"] else 99,
                                   o.get("city") or "", float(o.get("driveMin") or 0)))

    meta = {
        "origin": {"name": "多源合并（上海周边 / 河南）", "lat": None, "lon": None},
        "note": "driveMin 为各景点相对其所属区域基准点（上海 / 郑州）的估算单程车程，"
                "两套基准互不可直接比较；tier 已按全国统一分档重算。",
        "merge": {
            "generatedBy": "build_cn/merge_cn_spots.py",
            "sources": ["regions/sh/spots.json", "regions/henan/spots.json"],
            "inputTotal": before,
            "outputTotal": len(out_spots),
            "deduped": len(dropped),
            "dupRule": "同名 + 同城市 + <25km ⇒ 合并；跨源同名 + <15km ⇒ 合并",
            "tierBands": {"A": "<=60min", "B": "<=120min", "C": "<=210min", "D": ">210min"},
            "unknownCities": unknown_city,
            "idRenamed": id_renamed,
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
    }
    os.makedirs(REPORTS, exist_ok=True)
    rp = os.path.join(REPORTS, "n1_merge_report.json")
    with io.open(rp, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    print("[merge] total=%d (in=%d dedup=%d) prov=%s tier=%s level=%s" % (
        stats["total"], before, len(dropped), stats["byProvince"], stats["byTier"], stats["byLevel"]))
    print("[merge] tierChanged=%d cities=%d bytes=%d -> %s" % (
        stats["tierChanged"], stats["cities"], stats["bytes"], OUT))
    print("[merge] report -> %s" % rp)


if __name__ == "__main__":
    main()
