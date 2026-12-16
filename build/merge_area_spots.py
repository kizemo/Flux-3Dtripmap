# -*- coding: utf-8 -*-
"""上饶片区（婺源 / 三清山 及周边）景点补齐 + 全图遗漏检查 + 携程详情页数据库重建。

2026-12-16 需求 1（延伸 5h 区域覆盖婺源县 / 三清山及附近景区）
           需求 7（再次检查景点是否有遗漏）
           需求 8（携程链接必须指向景点详情页）

用法：python build/merge_area_spots.py

产出：
  data/spots.json                       追加上饶片区新景点（先写 .bak-merge2 备份）
  build/assets/ctrip_poi.json           重建：spotId → 携程景点详情页 URL
  build/cache/ctrip_area_kw.json        上饶片区 / 遗漏检查的关键词缓存
  build/reports/ctrip_area_candidates.json  上饶片区候选全表（含是否已覆盖）
  build/reports/ctrip_missing.json      全图遗漏检查报告
"""
import hashlib
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
A = os.path.join(B, "assets")
CACHE = os.path.join(B, "cache")
REPORTS = os.path.join(B, "reports")
sys.path.insert(0, B)
import make_ctrip_poi as M  # noqa: E402  复用携程请求 / 坐标换算 / 名称归一

ORIGIN = (121.4737, 31.2304)  # 上海市中心（人民广场）
DRIVE_A, DRIVE_B = 46.366, 0.6665
AREA_MAX_MIN = 330.0          # 上饶片区按用户要求纳入；车程模型估计略超 5h 的保留

# 上饶片区：携程分区 id（did → 该片区的检索中心）
AREA_DIDS = [547, 446, 1013, 1558, 2389, 2406]
AREA_KEYWORDS = ["景区", "风景区", "山", "古镇", "村", "湖", "寺", "公园", "度假区", "瀑布", "塔", "水"]
# 携程 districtName → 本项目 county 键
COUNTY_BY_DISTRICT = {
    "上饶": "上饶", "婺源": "婺源", "玉山": "玉山", "德兴": "德兴",
    "铅山": "铅山", "弋阳": "弋阳", "广丰": "广丰", "三清山": "三清山",
}
# county 键 →（本项目 city 字段, area 字段）
CITY_AREA = {
    "上饶": ("上饶", "上饶市"), "婺源": ("婺源", "婺源县"), "玉山": ("玉山", "玉山县"),
    "德兴": ("德兴", "德兴市"), "铅山": ("铅山", "铅山县"),
    "弋阳": ("上饶", "弋阳县"), "广丰": ("上饶", "广丰区"), "三清山": ("玉山", "三清山"),
}
GRADED = {"5A", "4A", "3A", "2A", "1A"}

_lock = threading.Lock()


def drive_min(lon, lat):
    return DRIVE_A + DRIVE_B * M.hav_km(ORIGIN[0], ORIGIN[1], lon, lat)


def tier_of(mins):
    if mins <= 90:
        return "A"
    if mins <= 180:
        return "B"
    if mins <= 270:
        return "C"
    return "D"


def spot_id(name, lon, lat):
    return "s" + hashlib.md5((name + "%.4f%.4f" % (lon, lat)).encode("utf-8")).hexdigest()[:8]


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, obj, indent=1):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def fetch_cards(did, kw, count=20, index=1):
    body = {"scene": "onlinesearch", "districtId": int(did), "index": index, "sortType": 1,
            "count": count, "filter": {"filterItems": ["0"]}, "keyword": kw,
            "returnModuleType": "all"}
    return M.cards_of(M.post(body))


def bulk_fetch(tasks, cache, cache_path, workers=5):
    """tasks: [(did, kw, count, index)] → {key: cards}，命中缓存则不发请求。"""
    todo = []
    for did, kw, count, index in tasks:
        key = "%s|%s|%s|%s" % (did, kw, count, index)
        if key in cache:
            continue
        todo.append((key, did, kw, count, index))
    if todo:
        print("  发请求 %d 个（缓存命中 %d）" % (len(todo), len(cache)), flush=True)

        def work(item):
            key, did, kw, count, index = item
            cards = fetch_cards(did, kw, count, index)
            with _lock:
                cache[key] = cards
                if len(cache) % 20 == 0:
                    save_json(cache_path, cache)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(work, todo))
        save_json(cache_path, cache)
    return cache


def card_row(c):
    g = M.card_geo(c)
    return {
        "name": c.get("poiName"), "businessId": c.get("businessId"), "poiId": c.get("poiId"),
        "districtId": c.get("districtId"), "districtName": c.get("districtName"),
        "level": c.get("sightLevelStr"), "lon": round(g[0], 5) if g else None,
        "lat": round(g[1], 5) if g else None, "tags": (c.get("tagNameList") or [])[:4],
        "feat": (c.get("shortFeatures") or [])[:3],
    }


def covered_by(spots, name, lon, lat):
    """该候选是否已被本项目覆盖（名称相同 或 距离很近且名称相似）。"""
    cn = M.clean_name(name)
    for s in spots:
        if M.clean_name(s["name"]) == cn:
            return s["id"]
        if lon is None or s.get("lon") is None:
            continue
        if M.name_score(cn, M.clean_name(s["name"])) >= 55 and \
                M.hav_km(lon, lat, s["lon"], s["lat"]) < 12:
            return s["id"]
    return None


def main():
    os.makedirs(REPORTS, exist_ok=True)
    spots_doc = load_json(os.path.join(ROOT, "data", "spots.json"), {"spots": [], "tiers": {}, "meta": {}})
    spots = spots_doc["spots"]
    city_did, did_prefix = M.load_slugs()
    ctrip_map = load_json(os.path.join(A, "ctrip.json"), {})

    def group_of(city, card=None):
        """URL 分组：优先本项目 city 对应的携程城市 slug（已实测可解析）。"""
        url = ctrip_map.get(city)
        if url:
            m = re.search(r"/sight/([A-Za-z]+\d+)\.html", url)
            if m:
                return m.group(1)
        if card is not None:
            did = str(card.get("districtId") or "")
            pre = did_prefix.get(did)
            if pre:
                return pre + did
        return None

    # ---------------- 阶段 1：上饶片区候选枚举 ----------------
    print("[1] 上饶片区枚举 …", flush=True)
    area_cache_path = os.path.join(CACHE, "ctrip_area_kw.json")
    area_cache = load_json(area_cache_path, {})
    tasks = []
    for did in AREA_DIDS:
        for kw in AREA_KEYWORDS:
            tasks.append((did, kw, 20, 1))
            tasks.append((did, kw, 20, 2))
    bulk_fetch(tasks, area_cache, area_cache_path)

    cands = {}
    for key, cards in area_cache.items():
        for c in cards:
            row = card_row(c)
            dn = row["districtName"]
            if dn not in COUNTY_BY_DISTRICT or row["level"] not in GRADED:
                continue
            if row["lon"] is None:
                continue
            bid = row["businessId"] or row["poiId"]
            if bid in cands:
                continue
            row["county"] = COUNTY_BY_DISTRICT[dn]
            cands[bid] = row
    print("  片区候选（分级景点）%d 个" % len(cands), flush=True)

    new_spots = []
    covered = []
    for bid, row in sorted(cands.items(), key=lambda kv: (-{"5A": 5, "4A": 4, "3A": 3}.get(kv[1]["level"], 0),
                                                          kv[1]["name"] or "")):
        cov = covered_by(spots + new_spots, row["name"], row["lon"], row["lat"])
        if cov:
            covered.append({"name": row["name"], "businessId": bid, "level": row["level"],
                             "coveredBy": cov, "lon": row["lon"], "lat": row["lat"]})
            continue
        city, area = CITY_AREA[row["county"]]
        mins = drive_min(row["lon"], row["lat"])
        if mins > AREA_MAX_MIN:
            continue
        name = row["name"]
        sid = spot_id(name, row["lon"], row["lat"])
        if any(s["id"] == sid for s in spots + new_spots):
            continue
        lv = row["level"]
        rec = {
            "id": sid, "name": name, "en": "",
            "lat": row["lat"], "lon": row["lon"], "city": city, "level": lv, "area": area,
            "lvConf": "high", "tier": tier_of(mins), "driveMin": round(mins, 1),
            "tag": "%s 级景区" % lv,
            "spot": "%s位于%s%s，是 %s 级旅游景区。" % (name, city.replace("市", ""), area, lv),
            "tips": "开放时间、门票与交通以景区官方公告为准；出行前可在详情页的携程「攻略·景点」链接查看最新攻略。",
            "q": [name, "%s%s" % (area.replace("县", "").replace("市", ""), name), "%s 门票" % name],
            "src": "ctrip_area",
            "ctripBiz": bid,
        }
        new_spots.append(rec)
    print("  新增景点 %d 个（已被覆盖 %d 个）" % (len(new_spots), len(covered)), flush=True)

    save_json(os.path.join(REPORTS, "ctrip_area_candidates.json"),
              {"candidates": list(cands.values()), "new": [s["name"] for s in new_spots],
               "covered": covered})

    if new_spots:
        bak = os.path.join(ROOT, "data", "spots.backup-merge2.json")
        with open(os.path.join(ROOT, "data", "spots.json"), "r", encoding="utf-8") as f:
            raw = f.read()
        with open(bak, "w", encoding="utf-8") as f:
            f.write(raw)
        spots_doc["spots"] = spots + new_spots
        mm = spots_doc.setdefault("meta", {}).setdefault("merge", {})
        mm["total"] = len(spots_doc["spots"])
        mm["addedArea20261216"] = len(new_spots)
        mm["note"] = (mm.get("note", "") +
                      " 2026-12-16 追加上饶片区（婺源 / 三清山及周边）%d 个景点，"
                      "坐标与等级来自携程景点库，照片未采集，spot/tips 为模板文案。" % len(new_spots))
        save_json(os.path.join(ROOT, "data", "spots.json"), spots_doc, indent=1)
        print("  → data/spots.json（备份 %s）" % os.path.basename(bak), flush=True)
    spots = spots_doc["spots"]

    # ---------------- 阶段 2：全图遗漏检查 ----------------
    print("[2] 全图遗漏检查 …", flush=True)
    miss_cache_path = os.path.join(CACHE, "ctrip_miss_kw.json")
    miss_cache = load_json(miss_cache_path, {})
    mtasks = []
    for city, url in ctrip_map.items():
        m = re.search(r"/sight/[A-Za-z]+(\d+)\.html", url)
        if not m:
            continue
        did = m.group(1)
        for kw in ("景区", "风景区"):
            mtasks.append((did, kw, 20, 1))
            mtasks.append((did, kw, 20, 2))
    bulk_fetch(mtasks, miss_cache, miss_cache_path)

    allc = {}
    for cards in list(miss_cache.values()) + list(area_cache.values()):
        for c in cards:
            row = card_row(c)
            if row["level"] not in ("5A", "4A", "3A") or row["lon"] is None:
                continue
            bid = row["businessId"] or row["poiId"]
            if bid not in allc:
                allc[bid] = row
    missing = []
    for bid, row in allc.items():
        cov = covered_by(spots, row["name"], row["lon"], row["lat"])
        if cov:
            continue
        mins = drive_min(row["lon"], row["lat"])
        if mins > 300:
            continue
        missing.append({"name": row["name"], "businessId": bid, "level": row["level"],
                        "districtName": row["districtName"], "lon": row["lon"], "lat": row["lat"],
                        "driveMin": round(mins, 1)})
    missing.sort(key=lambda r: (-{"5A": 5, "4A": 4, "3A": 3}.get(r["level"], 0), r["driveMin"]))
    save_json(os.path.join(REPORTS, "ctrip_missing.json"),
              {"total": len(missing), "items": missing})
    print("  携程分级景点 %d 个，其中本项目未覆盖且 5h 内 %d 个 → build/reports/ctrip_missing.json"
          % (len(allc), len(missing)), flush=True)

    # ---------------- 阶段 3：重建携程详情页数据库 ----------------
    print("[3] 重建携程详情页数据库 …", flush=True)
    kw_cache_path = os.path.join(CACHE, "ctrip_kw.json")
    kw_cache = load_json(kw_cache_path, {})
    area_by_name = {M.clean_name(r["name"]): r for r in allc.values()}
    area_by_name.update({M.clean_name(r["name"]): r for r in cands.values()})

    # 未命中景点补查关键词（去后缀名 / 去后缀名+景区）
    retry = []
    for s in spots:
        cn = M.clean_name(s["name"])
        if cn in area_by_name:
            continue
        did = city_did.get(s.get("city"), "14")
        done = False
        for kw in M.keywords(s["name"]):
            if kw_cache.get("%s|%s" % (did, kw)):
                done = True
                break
        if done:
            continue
        for kw in {cn, cn + "景区"}:
            if kw and "%s|%s" % (did, kw) not in kw_cache:
                retry.append((did, kw))
    if retry:
        print("  补查关键词 %d 个" % len(retry), flush=True)
        rc_path = os.path.join(CACHE, "ctrip_retry_kw.json")
        rc = load_json(rc_path, {})
        bulk_fetch([(d, k, 8, 1) for d, k in retry], rc, rc_path)
        for key, cards in rc.items():
            kw_cache[key] = cards
        save_json(kw_cache_path, kw_cache)

    poi = {}
    miss = []
    for s in spots:
        cn = M.clean_name(s["name"])
        did = city_did.get(s.get("city"), "14")
        cands_cards = []
        for kw in M.keywords(s["name"]):
            cands_cards.extend(kw_cache.get("%s|%s" % (did, kw)) or [])
        if cn in area_by_name:
            cands_cards.append({"poiName": area_by_name[cn]["name"],
                                 "businessId": area_by_name[cn]["businessId"],
                                 "poiId": area_by_name[cn]["poiId"],
                                 "districtId": area_by_name[cn]["districtId"],
                                 "districtName": area_by_name[cn]["districtName"],
                                 "sightLevelStr": area_by_name[cn]["level"],
                                 "coordinate": {"longitude": 0, "latitude": 0,
                                                "coordinateType": "BD09"}})
        best = None
        for c in cands_cards:
            if c.get("businessId") is None and c.get("poiId") is None:
                continue
            nc = M.clean_name(c.get("poiName") or "")
            sc = M.name_score(cn, nc)
            if sc < 25:
                continue
            g = M.card_geo(c)
            if g is None:
                continue
            d = M.hav_km(s["lon"], s["lat"], g[0], g[1])
            if d > 35 and sc < 80:
                continue
            sc2 = sc - min(d, 30) * 0.5
            if best is None or sc2 > best[0]:
                best = (sc2, c, d, g)
        if best is None:
            miss.append(s["name"])
            continue
        sc2, c, d, g = best
        grp = group_of(s.get("city"), c)
        bid = c.get("businessId") or c.get("poiId")
        if not grp or not bid:
            miss.append(s["name"])
            continue
        poi[s["id"]] = {
            "url": "https://you.ctrip.com/sight/%s/%s.html?poiType=3&scene=onlinesearch" % (grp, bid),
            "poiId": c.get("poiId"), "businessId": bid, "districtId": c.get("districtId"),
            "name": c.get("poiName"), "level": c.get("sightLevelStr"),
            "match": round(sc2, 1), "km": round(d, 1),
        }
    save_json(os.path.join(A, "ctrip_poi.json"), poi, indent=1)
    print("  携程详情页命中 %d / %d（未命中 %d）→ build/assets/ctrip_poi.json"
          % (len(poi), len(spots), len(miss)), flush=True)
    save_json(os.path.join(REPORTS, "ctrip_poi_miss.json"), {"count": len(miss), "names": miss})

    # ---------------- 阶段 4：景点总数台账回写 ----------------
    print("[4] 汇总", flush=True)
    print("  景点总数 %d（新增 %d）｜携程命中 %d｜遗漏候选 %d"
          % (len(spots), len(new_spots), len(poi), len(missing)), flush=True)


if __name__ == "__main__":
    main()
