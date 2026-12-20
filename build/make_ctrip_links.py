# -*- coding: utf-8 -*-
"""构建「景点 → 携程景点详情页」链接库（2026-12-18，携程外链纠错）。

口径（用户实测确认）
    正确 = 景点详情页： https://you.ctrip.com/sight/{分区拼音}{分区id}/{businessId}.html
            例：安吉龙王山 → https://you.ctrip.com/sight/anji686/55798.html
    错误 = 城市景点列表页 + ?keyword=xxx（实际落到携程**搜索页**）
    ⇒ 本脚本产出的 URL **不带任何查询串**（不再有 ?poiType=3&scene=onlinesearch）。

离线优先：候选池全部来自本地已抓取的携程卡片，不联网
    · build/reports/ctrip_harvest.json     区域内卡片 3840 条（lon/lat 已转 WGS84）
    · build/cache/ctrip_harvest/<did>.json  163 个分区原始卡片（同一 WGS84 口径）
    · build/cache/ctrip_kw.json             关键词检索卡片（coordinate = BD09，需 bd2wgs）
                                           文件缺失时自动跳过并在报告中记录

可重跑： python build/make_ctrip_links.py
产出：
    regions/sh/assets/ctrip_poi.json   {spotId: {url,poiId,businessId,districtId,name,level,match,km,src,...}}
    build/reports/ctrip_links.json 结构化报告（含自查结果）
    build/reports/ctrip_links.txt  人类可读报告
"""
import collections
import glob
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from make_ctrip_poi import clean_name, name_score, hav_km, bd2wgs  # noqa: E402
from pypinyin import lazy_pinyin  # noqa: E402

ASSETS = os.path.join(ROOT, "regions", "sh", "assets")
CACHE = os.path.join(ROOT, "build", "cache")
REPORTS = os.path.join(ROOT, "build", "reports")
SPOTS = os.path.join(ROOT, "regions", "sh", "spots.json")
HARVEST_REPORT = os.path.join(REPORTS, "ctrip_harvest.json")
HARVEST_RAW_DIR = os.path.join(CACHE, "ctrip_harvest")
KW_CACHE = os.path.join(CACHE, "ctrip_kw.json")
CTRIP_CITY = os.path.join(ASSETS, "ctrip.json")
OUT_POI = os.path.join(ASSETS, "ctrip_poi.json")
OUT_TXT = os.path.join(REPORTS, "ctrip_links.txt")
OUT_JSON = os.path.join(REPORTS, "ctrip_links.json")

# ---- 匹配参数 ----
MIN_NAME_SCORE = 40      # 名称分低于此值不匹配（规格要求）
MAX_KM = 30.0            # 距离超过此值不匹配（规格要求）
DIST_PENALTY = 0.5       # 每公里扣分（距离为辅）
AREA_BONUS = 12.0        # 候选分区名与 spot.area 对上的加分
CITY_BONUS = 8.0         # 候选分区名与 spot.city 对上的加分

# ---- 拼音：多音字地名订正（pypinyin 默认读音与地名实际读音不一致）----
PINYIN_OVERRIDES = {
    "铅山": "qianshan",   # 铅 qiān（县名）；pypinyin 默认 yán
    "长丰": "changfeng",  # 长 cháng（县名）；pypinyin 默认 zhǎng
}

ADMIN_SUFFIXES = ("自治县", "自治市", "新区", "林区", "矿区", "县", "市", "区")


# --------------------------------------------------------------------------
# 分区 slug
# --------------------------------------------------------------------------
def strip_admin_suffix(name):
    """去掉行政区后缀（安吉县→安吉、黄山市→黄山、天台县→天台）；只余下不足 2 字时保留原名。"""
    s = (name or "").strip()
    for suf in ADMIN_SUFFIXES:
        if s.endswith(suf) and len(s) - len(suf) >= 2:
            return s[: -len(suf)]
    return s


def pinyin_of(name):
    """地名 → 携程 URL 用的拼音段（无声调、无分隔符）。"""
    base = strip_admin_suffix(name)
    if base in PINYIN_OVERRIDES:
        return PINYIN_OVERRIDES[base]
    return "".join(lazy_pinyin(base))


def load_known_slugs():
    """regions/sh/assets/ctrip.json → {分区id: 城市名} / {分区id: 已知拼音前缀}。"""
    city_of, prefix_of = {}, {}
    if not os.path.exists(CTRIP_CITY):
        return city_of, prefix_of
    for city, url in json.load(open(CTRIP_CITY, encoding="utf-8")).items():
        m = re.search(r"/sight/([A-Za-z]+)(\d+)\.html", url or "")
        if not m:
            continue
        prefix, did = m.group(1), m.group(2)
        city_of[did] = city
        prefix_of[did] = prefix
    return city_of, prefix_of


# --------------------------------------------------------------------------
# 候选池
# --------------------------------------------------------------------------
def norm_card(raw, src, bd09=False):
    """把不同来源的卡片归一成统一结构；返回 None 表示该卡片不可用。"""
    name = raw.get("name") or raw.get("poiName") or ""
    bid = raw.get("businessId")
    if not name or bid is None:
        return None
    lon = raw.get("lon")
    lat = raw.get("lat")
    if lon is None or lat is None:
        co = raw.get("coordinate") or {}
        lon, lat = co.get("longitude"), co.get("latitude")
        if lon is None or lat is None:
            return None
        lon, lat = float(lon), float(lat)
        if bd09 or (co.get("coordinateType") or "").upper() == "BD09":
            lon, lat = bd2wgs(lon, lat)
    else:
        lon, lat = float(lon), float(lat)
    did = raw.get("districtId")
    return {
        "name": name,
        "businessId": int(bid),
        "poiId": raw.get("poiId"),
        "districtId": str(did) if did is not None else "",
        "districtName": raw.get("districtName") or "",
        "level": raw.get("level") or raw.get("sightLevelStr"),
        "lon": lon,
        "lat": lat,
        "src": src,
    }


def load_pool():
    """→ (cards, pool_stats)。cards 按 businessId 去重，优先级 harvest > kw > harvest_raw。"""
    cards = {}
    stats = collections.OrderedDict()

    def add(raw, src, bd09=False):
        c = norm_card(raw, src, bd09)
        if not c:
            return
        key = c["businessId"]
        if key in cards:
            stats["dup"] = stats.get("dup", 0) + 1
            return
        cards[key] = c

    # 1) 区域内 harvest（权威主池）
    n = 0
    if os.path.exists(HARVEST_REPORT):
        rep = json.load(open(HARVEST_REPORT, encoding="utf-8"))
        for it in rep.get("items", []):
            add(it, "harvest")
            n += 1
    stats["harvest"] = n

    # 2) 关键词检索缓存（坐标 BD09）
    n = 0
    kw_present = os.path.exists(KW_CACHE)
    if kw_present:
        for key, lst in json.load(open(KW_CACHE, encoding="utf-8")).items():
            for c in lst or []:
                add(c, "kw", bd09=True)
                n += 1
    stats["kw"] = n
    stats["kw_present"] = kw_present

    # 3) 分区原始卡片（补齐区域边界外、但仍在 30 km 内的卡片）
    n = 0
    if os.path.isdir(HARVEST_RAW_DIR):
        for f in sorted(glob.glob(os.path.join(HARVEST_RAW_DIR, "*.json"))):
            try:
                lst = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            for c in lst or []:
                add(c, "harvest_raw")
                n += 1
    stats["harvest_raw"] = n

    stats["total_unique"] = len(cards)
    return list(cards.values()), stats


# --------------------------------------------------------------------------
# 匹配
# --------------------------------------------------------------------------
def area_norm(area):
    """area 归一：去掉括号说明与空白。"""
    s = area or ""
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    return re.sub(r"\s+", "", s)


def district_bonus(spot, card):
    """候选分区名与 spot.area / spot.city 的吻合加分。"""
    dn = (card["districtName"] or "").strip()
    base = strip_admin_suffix(dn)
    an = area_norm(spot.get("area"))
    city = (spot.get("city") or "").strip()
    if base and (base in an or (dn and dn in an)):
        return AREA_BONUS
    if base and city and base == strip_admin_suffix(city):
        return CITY_BONUS
    if dn and city and dn == city:
        return CITY_BONUS
    return 0.0


def common_bigrams(a, b):
    """两个清洗后名称的公共二元组集合（用于识别「只靠公共尾字」的弱匹配）。"""
    if len(a) < 2 or len(b) < 2:
        return set()
    ga = {a[i:i + 2] for i in range(len(a) - 1)}
    gb = {b[i:i + 2] for i in range(len(b) - 1)}
    return ga & gb


# 景区名里「到处都有」的两字组合（城市名 + 通用尾字）。弱匹配若只靠这些重叠，
# 基本都是跨景点的错配（实测：周恩来童年读书处→施耐庵著书处、上海国际时尚中心→
# 上海新国际博览中心）。通用重叠不计入「有效重叠」。
GENERIC_BIGRAMS = {
    # 城市 / 省份
    "上海", "江苏", "浙江", "安徽", "杭州", "苏州", "无锡", "南京", "杭州", "绍兴",
    "宁波", "南通", "嘉兴", "湖州", "台州", "金华", "衢州", "温州", "丽水", "黄山",
    "宣城", "池州", "芜湖", "铜陵", "镇江", "扬州", "泰州", "盐城", "淮安", "滁州",
    "常州", "连云港", "上饶", "宜兴", "天台", "安吉", "德清", "长兴", "桐庐", "建德",
    "绍兴", "义乌", "东阳", "乐清", "永嘉", "奉化", "嵊州", "慈溪", "余姚", "宁海",
    # 通用尾字 / 通用体
    "中心", "国际", "文化", "历史", "博物", "物馆", "遗产", "博物", "世界", "乐园",
    "故里", "公园", "景区", "街区", "广场", "度假", "遗址", "纪念", "国家", "中国",
    "旧址", "书处", "乡村", "农庄", "山庄", "温泉", "湿地", "生态", "基地", "会展",
    "海洋", "主题", "花园", "水乡", "商街", "展览", "博物", "剧院", "剧场", "学校",
}


# 景区「类型词」尾缀：清洗后名字以这些词结尾时，说明它只描述了景点**类别**，
# 携程卡名只要带同类尾词就容易被 endswith 分支钓上（实测：扬州仪征市博物馆被洗成
# 「博物馆」，于是匹配到 29.7 km 外的「汉广陵王墓博物馆」）。这类名字只认
# 「卡名长度相当 + 距离近」；而「外滩」这类专名不在此列，不受影响。
GENERIC_TYPE_TAILS = (
    "博物馆", "纪念馆", "展览馆", "美术馆", "体育馆", "科技馆", "文化馆", "图书馆",
    "植物园", "动物园", "海洋馆", "水族馆", "湿地公园", "国家公园", "主题公园",
    "古镇", "乐园", "度假区", "风景区", "旅游区", "遗址", "旧址", "故居", "陵园",
    "古村", "古街", "老街", "步行街", "商业街", "度假村", "山庄", "农庄", "农场",
    "基地", "营地", "渔港", "码头", "渡口",
)


def quality_ok(spot_clean, card_clean, ns, km, shared):
    """精度闸门：在规格的 name_score≥40 之上再挡掉两类系统性错配。

    1) 类型词退化：名字被 clean_name 洗成「博物馆」这类**类别词**时，endswith 分支
       会把任意「…博物馆」卡都算成命中（实测错配：扬州仪征市博物馆→汉广陵王墓博物馆，
       29.7 km；嵊泗县博物馆→海防博物馆，26.9 km）。
       → 卡名长度须与名字相当（≤ 名字长度 +4）且距离 ≤15 km。
    2) 弱分支（40≤ns<60）：name_score 这一档只由公共尾字支撑（小镇/故里/乐园/文化…），
       实测约 30 条是跨景点的错配。
       → 限定距离 ≤15 km，且公共二元组里至少 1 个不是通用组合。
    """
    if any(spot_clean.endswith(t) for t in GENERIC_TYPE_TAILS):
        return len(card_clean) <= len(spot_clean) + 4 and km <= 15
    if ns < 60:
        if km > 15:
            return False
        return len(shared - GENERIC_BIGRAMS) >= 1
    return True


def match_spots(spots, cards, city_of, prefix_of):
    """→ (assign, misses, stats, dropped)。assign: {spot_id: (card, score, name_score, km, bonus)}"""
    # 2-gram 索引（name_score>0 必然共享 ≥2 个连续字，命中集合与暴力一致）
    idx = collections.defaultdict(list)
    short_cards = []
    for i, c in enumerate(cards):
        cn = clean_name(c["name"])
        c["_clean"] = cn
        if len(cn) < 2:
            short_cards.append(i)
            continue
        grams = {cn[j:j + 2] for j in range(len(cn) - 1)}
        for g in grams:
            idx[g].append(i)

    assign = {}
    misses = []
    pairs = []
    dropped = []
    dropped_count = 0
    cand_counts = []
    for s in spots:
        ns = clean_name(s["name"])
        if len(ns) < 2:
            cand_idx = set(short_cards) | {i for g in {ns[i:i + 1] for i in range(len(ns))}
                                          for i in idx.get(g, [])}
        else:
            cand_idx = set()
            for j in range(len(ns) - 1):
                cand_idx.update(idx.get(ns[j:j + 2], []))
        cand_counts.append(len(cand_idx))
        best_local = []
        for ci in cand_idx:
            c = cards[ci]
            sc = name_score(ns, c["_clean"])
            if sc < MIN_NAME_SCORE:
                continue
            km = hav_km(s["lon"], s["lat"], c["lon"], c["lat"])
            if km > MAX_KM:
                continue
            bg = common_bigrams(ns, c["_clean"])
            if not quality_ok(ns, c["_clean"], sc, km, bg):
                dropped_count += 1
                if len(dropped) < 400:
                    dropped.append({"id": s["id"], "spotName": s["name"], "ctripName": c["name"],
                                    "nameScore": sc, "km": round(km, 2),
                                    "clean": [ns, c["_clean"]], "bigrams": sorted(bg)})
                continue
            total = sc + district_bonus(s, c) - min(km, MAX_KM) * DIST_PENALTY
            best_local.append((total, sc, km, ci))
        if not best_local:
            misses.append(s)
            continue
        best_local.sort(key=lambda x: -x[0])
        for total, sc, km, ci in best_local[:12]:
            pairs.append((total, sc, km, s["id"], ci))

    # 全局贪心：分数高者先占位，保证同一 businessId 不绑多个 spot
    pairs.sort(key=lambda x: -x[0])
    used_bid = set()
    taken = {}
    for total, sc, km, sid, ci in pairs:
        if sid in taken:
            continue
        c = cards[ci]
        if c["businessId"] in used_bid:
            continue
        bonus = total - sc + min(km, MAX_KM) * DIST_PENALTY
        taken[sid] = (c, total, sc, km, bonus)
        used_bid.add(c["businessId"])
    seen_miss = set()
    uniq_miss = []
    for s in misses:
        if s["id"] in seen_miss or s["id"] in taken:
            continue
        seen_miss.add(s["id"])
        uniq_miss.append(s)
    misses = uniq_miss

    stats = {
        "candidate_pairs": len(pairs),
        "avg_candidates_per_spot": round(sum(cand_counts) / max(1, len(cand_counts)), 1),
        "max_candidates_for_spot": max(cand_counts) if cand_counts else 0,
        "dropped_by_quality_gate": dropped_count,
    }
    return taken, misses, stats, dropped


# --------------------------------------------------------------------------
# URL
# --------------------------------------------------------------------------
def slug_prefix(did, district_name, prefix_of):
    """{分区拼音}{分区id} 的拼音段：已知 slug 优先，否则按分区名现算。"""
    if did in prefix_of:
        return prefix_of[did]
    return pinyin_of(district_name)


def build_url(card, prefix_of):
    did = card["districtId"]
    pre = slug_prefix(did, card["districtName"], prefix_of)
    if not pre or not did:
        return None
    return "https://you.ctrip.com/sight/%s%s/%s.html" % (pre, did, card["businessId"])


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def main():
    t0 = time.time()
    city_of, prefix_of = load_known_slugs()
    cards, pool_stats = load_pool()
    spots = json.load(open(SPOTS, encoding="utf-8"))["spots"]

    taken, misses, mstats, dropped = match_spots(spots, cards, city_of, prefix_of)

    poi = {}
    no_url = []
    for sid, (c, total, sc, km, bonus) in taken.items():
        url = build_url(c, prefix_of)
        if not url:
            no_url.append(sid)
            continue
        poi[sid] = {
            "url": url,
            "poiId": c["poiId"],
            "businessId": c["businessId"],
            "districtId": c["districtId"],
            "name": c["name"],
            "level": c["level"],
            # match：与旧口径同构（名称分 - 距离扣分，0–100）；score：综合排序分（含分区加分）
            "match": round(sc - min(km, MAX_KM) * DIST_PENALTY, 1),
            "score": round(total, 1),
            "nameScore": sc,
            "districtBonus": bonus,
            "km": round(km, 2),
            "src": c["src"],
            "districtName": c["districtName"],
        }

    # ---- 自查 ----
    checks = []

    def ck(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    target = poi.get("s30c86dbf")
    want = "https://you.ctrip.com/sight/anji686/55798.html"
    ck("安吉龙王山(s30c86dbf) URL 精确等于预期", target and target["url"] == want,
       (target or {}).get("url", "MISS"))

    pat = re.compile(r"^https://you\.ctrip\.com/sight/[a-z]+\d+/\d+\.html$")
    bad_shape = [(k, v["url"]) for k, v in poi.items() if not pat.match(v["url"])]
    ck("全部命中 URL 形如 /sight/{拼音}{分区id}/{businessId}.html", not bad_shape,
       "不匹配 %d 条 %s" % (len(bad_shape), bad_shape[:5]))

    with_qs = [(k, v["url"]) for k, v in poi.items() if "?" in v["url"]]
    ck("全部命中 URL 不含查询串", not with_qs, "含查询串 %d 条 %s" % (len(with_qs), with_qs[:5]))

    bid_pool = {c["businessId"] for c in cards}
    bad_bid = [(k, v["businessId"]) for k, v in poi.items() if v["businessId"] not in bid_pool]
    ck("全部 businessId 来自候选卡片", not bad_bid, "异常 %d 条 %s" % (len(bad_bid), bad_bid[:5]))

    # 旧口径基线：2026-12-18 覆盖前 regions/sh/assets/ctrip_poi.json 实测 876 条（首次运行读出，
    # 复跑时文件已被本脚本覆盖，故用常量锁定基线，prevFileEntries 仅作现场记录）。
    LEGACY_HITS = 876
    prev_path = OUT_POI
    prev_count = None
    try:
        prev = json.load(open(prev_path, encoding="utf-8"))
        prev_count = len(prev)
    except Exception:
        pass
    ck("命中条目数 ≥ 旧口径 876", len(poi) >= LEGACY_HITS,
       "新 %d / 旧基线 %d（运行前文件条数 %s）" % (len(poi), LEGACY_HITS, prev_count))

    # 36 条已知城市 slug 的拼音一致性核对
    slug_rows = []
    slug_bad = []
    for did, city in sorted(city_of.items(), key=lambda x: int(x[0])):
        known = prefix_of[did]
        calc = pinyin_of(city)
        ok = (known == calc)
        if not ok:
            slug_bad.append({"did": did, "city": city, "known": known, "computed": calc})
        slug_rows.append({"did": did, "city": city, "known": known, "computed": calc, "ok": ok})
    ck("36 条已知城市 slug 拼音一致", not slug_bad, "不一致 %d 条 %s" % (len(slug_bad), slug_bad))

    # 命中里用到的、但不在已知 slug 表中的分区（无法离线交叉校验）
    used_dids = {v["districtId"] for v in poi.values()}
    unknown_did = sorted([d for d in used_dids if d not in prefix_of], key=lambda x: int(x) if x.isdigit() else 0)
    big_did = sorted([d for d in used_dids if d.isdigit() and int(d) >= 100000],
                     key=lambda x: int(x))

    hit = len(poi)
    total_spots = len(spots)
    miss_list = sorted(misses, key=lambda s: (s.get("city") or "", s.get("name") or ""))

    # ---- 写产物 ----
    os.makedirs(ASSETS, exist_ok=True)
    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_POI, "w", encoding="utf-8") as f:
        json.dump(poi, f, ensure_ascii=False, indent=1)

    # 分层抽样：每个城市先取 1 条，凑满 10 条（覆盖不同分区形态）
    city_of_spot = {s["id"]: s.get("city") for s in spots}
    name_of_spot = {s["id"]: s.get("name") for s in spots}
    by_city = collections.OrderedDict()
    for sid, v in poi.items():
        by_city.setdefault(city_of_spot.get(sid) or "?", []).append(sid)
    sample_ids = []
    for cid, ids in by_city.items():
        sample_ids.append(ids[0])
        if len(sample_ids) >= 10:
            break
    for sid in poi:                      # 不足 10 个城市时补齐
        if len(sample_ids) >= 10:
            break
        if sid not in sample_ids:
            sample_ids.append(sid)
    sample = [{"id": k, "name": poi[k]["name"], "city": city_of_spot.get(k),
               "spotName": name_of_spot.get(k), "url": poi[k]["url"],
               "match": poi[k]["match"], "score": poi[k]["score"],
               "km": poi[k]["km"], "src": poi[k]["src"]} for k in sample_ids]

    src_dist = collections.Counter(v["src"] for v in poi.values())
    miss_by_city = collections.Counter(s.get("city") or "?" for s in miss_list)
    weak_hits = sorted(
        [{"id": k, "spotName": name_of_spot.get(k), "ctripName": v["name"],
          "nameScore": v["nameScore"], "km": v["km"], "url": v["url"]}
         for k, v in poi.items() if v["nameScore"] < 60],
        key=lambda r: (r["nameScore"], r["km"]))
    report = {
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "urlForm": "https://you.ctrip.com/sight/{pinyin}{districtId}/{businessId}.html",
        "totals": {
            "spots": total_spots,
            "hits": hit,
            "misses": total_spots - hit,
            "hitRate": round(hit / total_spots * 100, 2) if total_spots else 0,
            "legacyHits": LEGACY_HITS,
            "prevFileEntries": prev_count,
            "noUrlSkipped": len(no_url),
        },
        "pool": {
            "harvest": pool_stats.get("harvest", 0),
            "harvest_raw": pool_stats.get("harvest_raw", 0),
            "kw": pool_stats.get("kw", 0),
            "kwCachePresent": pool_stats.get("kw_present", False),
            "uniqueCards": pool_stats.get("total_unique", 0),
            "dupDropped": pool_stats.get("dup", 0),
        },
        "matchStats": mstats,
        "droppedByQualityGate": dropped[:60],
        "srcDistribution": dict(src_dist),
        "checks": checks,
        "slugConsistency": {"rows": slug_rows, "mismatches": slug_bad},
        "districtsUsedWithoutKnownSlug": unknown_did,
        "districtsUsedWithLargeId": big_did,
        "sampleHits": sample,
        "missByCity": dict(miss_by_city.most_common()),
        "weakHits": weak_hits[:80],
        "missSamples": [{"id": s["id"], "name": s["name"], "city": s.get("city"),
                         "area": s.get("area")} for s in miss_list[:30]],
        "missAll": [{"id": s["id"], "name": s["name"], "city": s.get("city")} for s in miss_list],
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

    # ---- 文本报告 ----
    L = []
    A = L.append
    A("=" * 72)
    A("携程外链纠错报告（景点详情页口径）  %s" % report["generatedAt"])
    A("=" * 72)
    A("")
    A("URL 形态： https://you.ctrip.com/sight/{分区拼音}{分区id}/{businessId}.html   （不带查询串）")
    A("")
    A("【总览】")
    A("  spot 总数        : %d" % total_spots)
    A("  命中             : %d" % hit)
    A("  未命中           : %d" % (total_spots - hit))
    A("  命中率           : %.2f%%  (%d / %d)" % (report["totals"]["hitRate"], hit, total_spots))
    A("  旧口径命中数     : %d（2026-12-18 覆盖前实测基线）" % LEGACY_HITS)
    A("  差值             : %+d" % (hit - LEGACY_HITS))
    A("  本次运行前文件条数: %s" % prev_count)
    A("")
    A("【候选池】")
    A("  harvest (reports/ctrip_harvest.json items) : %d" % pool_stats.get("harvest", 0))
    A("  harvest_raw (cache/ctrip_harvest/*.json)    : %d" % pool_stats.get("harvest_raw", 0))
    A("  kw (cache/ctrip_kw.json)                   : %d   [文件存在=%s]"
      % (pool_stats.get("kw", 0), pool_stats.get("kw_present")))
    A("  去重后候选卡片总数                          : %d" % pool_stats.get("total_unique", 0))
    A("  命中来源分布                                : %s" % dict(src_dist))
    A("  平均候选数/spot                            : %s" % mstats.get("avg_candidates_per_spot"))
    A("")
    A("【自查】")
    for c in checks:
        A("  [%s] %s" % ("PASS" if c["ok"] else "FAIL", c["name"]))
        A("         %s" % c["detail"])
    A("")
    A("【36 条已知城市 slug 拼音一致性核对】")
    for r in slug_rows:
        A("  %-6s did=%-7s known=%-12s computed=%-12s %s"
          % (r["city"], r["did"], r["known"], r["computed"], "OK" if r["ok"] else "*** MISMATCH"))
    A("  不一致数：%d" % len(slug_bad))
    A("")
    A("【命中里用到的、已知 slug 表中不存在的分区（无法离线交叉校验）】")
    A("  %s" % (unknown_did if unknown_did else "无"))
    A("【命中里用到的、分区 id ≥ 100000 的（携程 API 新分区 id，非城市 slug）】")
    A("  %s" % (big_did if big_did else "无"))
    A("")
    A("【抽样 10 条命中（按城市分层）】")
    for r in sample:
        A("  %-12s %-24s %-6s %s" % (r["id"], r["spotName"] or "", r["city"] or "", r["url"]))
        A("               携程卡名=%-22s match=%-6s score=%-6s km=%-6s src=%s"
          % (r["name"], r["match"], r["score"], r["km"], r["src"]))
    A("")
    A("【未命中按城市分布（前 15）】")
    for c, n in list(miss_by_city.most_common())[:15]:
        A("  %-8s %d" % (c, n))
    A("")
    A("【低置信命中（nameScore < 60，共 %d 条，前 25）——建议人工复核】" % len(weak_hits))
    for r in weak_hits[:25]:
        A("  %-12s %-22s -> %-24s ns=%-4s km=%-6s %s"
          % (r["id"], r["spotName"] or "", r["ctripName"], r["nameScore"], r["km"], r["url"]))
    A("")
    A("【被精度闸门剔除的候选（nameScore≥40 但判为错配，共 %d 条，前 20）】"
      % mstats.get("dropped_by_quality_gate", 0))
    for r in dropped[:20]:
        A("  %-12s %-22s -> %-24s ns=%-4s km=%-7s clean=%s/%s"
          % (r["id"], r["spotName"][:20], r["ctripName"][:22], r["nameScore"], r["km"],
             r["clean"][0][:14], r["clean"][1][:14]))
    A("")
    A("【未命中样例（前 30 条，共 %d 条）】" % (total_spots - hit))
    for r in report["missSamples"]:
        A("  %-12s %-26s %s" % (r["id"], r["name"], r["city"] or ""))
    A("")
    A("产物： %s / %s / %s" % (OUT_POI, OUT_TXT, OUT_JSON))
    A("耗时： %.1fs" % (time.time() - t0))
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    print("\n".join(L))
    return 0 if all(c["ok"] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
