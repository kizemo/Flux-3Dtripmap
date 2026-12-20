# -*- coding: utf-8 -*-
"""携程景点全量采集（2026-12-17 r89）：找「区域内的 3A/2A 与未评级景区」。

上一轮遗漏检查的两个缺口，本脚本补掉：
  ① 只扫了 34 个城市分区的前 40 条、且只保留 5A/4A/3A ⇒ 2A 与未评级从未进过候选；
  ② 未下钻到县级分区 ⇒ 县级 3A/2A 大量缺失。

做法：空关键词 + 翻页（每查询上限 300 条）拉「分区全量景点」，
      再从卡片自带的 districtId 下钻出县级分区，迭代扩展。
注意：携程 sightLevelStr 实际只给 4A/5A（无 3A/2A），
      因此本脚本的主要产出是「未评级景区」与「4A/5A 补漏」；3A/2A 另由官方名录补。

产出：
  build/cache/ctrip_harvest/<did>.json   每个分区的原始卡片（断点续跑）
  build/reports/ctrip_harvest.json       去重后的候选全表
"""
import collections
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
CACHE = os.path.join(B, "cache", "ctrip_harvest")
sys.path.insert(0, B)
import make_ctrip_poi as M  # noqa: E402
import merge_spots as MS  # noqa: E402  in_region / norm_name 在这里

ORIGIN = (121.4737, 31.2304)
MAXPAGE = 15          # 携程单查询上限 300 条（15 页 × 20）
COUNT = 20            # count>20 返回空（实测）
MAX_DISTRIES = 320
WORKERS = 6
_lock = threading.Lock()
_stats = {"req": 0, "block": 0, "fail": 0, "cards": 0}


def fetch_page(did, index, count=COUNT, keyword=""):
    body = {"scene": "onlinesearch", "districtId": int(did), "index": index, "sortType": 1,
            "count": count, "filter": {"filterItems": ["0"]}, "keyword": keyword,
            "returnModuleType": "all"}
    for attempt in range(3):
        j = M.post(body)
        if j:
            with _lock:
                _stats["req"] += 1
            return M.cards_of(j)
        with _lock:
            _stats["block"] += 1
        time.sleep(1.0 + attempt)
    with _lock:
        _stats["fail"] += 1
    return []


def scan_district(did):
    """拉一个分区的全量卡片（空关键词 × MAXPAGE 页），落盘缓存。"""
    p = os.path.join(CACHE, "%s.json" % did)
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding="utf-8"))
        except Exception:
            pass
    cards = []
    for idx in range(1, MAXPAGE + 1):
        got = fetch_page(did, idx)
        if not got:
            break
        cards.extend(got)
        with _lock:
            _stats["cards"] += len(got)
    rows = []
    for c in cards:
        g = M.card_geo(c)
        rows.append({
            "name": c.get("poiName"), "businessId": c.get("businessId"), "poiId": c.get("poiId"),
            "districtId": str(c.get("districtId") or ""), "districtName": c.get("districtName"),
            "zoneName": c.get("zoneName"), "level": c.get("sightLevelStr"),
            "poiType": c.get("poiType"), "tags": (c.get("tagNameList") or [])[:6],
            "commentCount": c.get("commentCount"), "coverImageUrl": c.get("coverImageUrl"),
            "detailUrl": c.get("detailUrl"),
            "lon": round(g[0], 5) if g else None, "lat": round(g[1], 5) if g else None,
        })
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    os.replace(tmp, p)
    return rows


def main():
    os.makedirs(CACHE, exist_ok=True)
    os.makedirs(os.path.join(B, "reports"), exist_ok=True)

    ctrip_map = json.load(open(os.path.join(A, "ctrip.json"), encoding="utf-8"))
    seed = {}
    for city, url in ctrip_map.items():
        import re
        m = re.search(r"/sight/([A-Za-z]+)(\d+)\.html", url)
        if m:
            seed[m.group(2)] = {"name": city, "slug": m.group(1), "hop": 0}
    for did, slug in M.EXTRA_SLUGS.items():
        seed.setdefault(did, {"name": slug, "slug": slug, "hop": 0})
    print("[1] 种子分区 %d 个（34 城市 + 上饶片区县）" % len(seed), flush=True)

    todo = dict(seed)
    done = set()
    hop = 0
    while todo and len(done) < MAX_DISTRIES:
        batch = list(todo.items())[:48]
        for did, _ in batch:
            todo.pop(did, None)
        print("[hop %d] 扫描 %d 个分区（累计 %d / 上限 %d）" % (hop, len(batch), len(done), MAX_DISTRIES), flush=True)
        newd = collections.Counter()
        geo_of = {}
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            for did, rows in ex.map(lambda kv: (kv[0], scan_district(kv[0])), batch):
                done.add(did)
                for r in rows:
                    d = r.get("districtId")
                    if r.get("lon"):
                        geo_of.setdefault(d, (r["lon"], r["lat"]))
                    if d and d not in seed and d not in todo and d.isdigit():
                        newd[(d, r.get("districtName"))] += 1
        print("   本轮新发现分区候选 %d 个" % len(newd), flush=True)
        for (d, dn), n in newd.most_common(120):
            if len(seed) + len(todo) >= MAX_DISTRIES:
                break
            if d in seed or d in todo:
                continue
            # 「就近」判定用发现它的卡片坐标（该分区尚未扫描过，不能读它的缓存）
            g = geo_of.get(d)
            if not g or M.hav_km(ORIGIN[0], ORIGIN[1], g[0], g[1]) > 480:
                continue
            seed[d] = {"name": dn or d, "slug": None, "hop": hop + 1}
            todo[d] = seed[d]
        hop += 1
        if hop > 6:
            break

    print("[2] 汇总（分区 %d 个）" % len(done), flush=True)
    allrows = {}
    for did in sorted(done):
        p = os.path.join(CACHE, "%s.json" % did)
        if not os.path.exists(p):
            continue
        for r in json.load(open(p, encoding="utf-8")):
            k = r.get("businessId") or r.get("poiId")
            if k is None:
                continue
            if k not in allrows:
                allrows[k] = r
    print("   去重后卡片 %d 个" % len(allrows), flush=True)

    graded = collections.Counter(str(r.get("level") or "-") for r in allrows.values())
    print("   等级分布（全量，含区域外）: %s" % dict(graded), flush=True)

    inreg = {}
    for k, r in allrows.items():
        if not r.get("lon"):
            continue
        if not MS.in_region(r["lon"], r["lat"]):
            continue
        if M.hav_km(ORIGIN[0], ORIGIN[1], r["lon"], r["lat"]) > 430:
            continue
        inreg[k] = r
    print("   落在区域内: %d 个" % len(inreg), flush=True)
    print("   区域内等级分布: %s" % dict(collections.Counter(str(r.get("level") or "-") for r in inreg.values())), flush=True)

    out = os.path.join(B, "reports", "ctrip_harvest.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"districts": len(done), "total": len(allrows),
                   "inRegion": len(inreg), "items": list(inreg.values())}, f, ensure_ascii=False, indent=1)
    print("   → build/reports/ctrip_harvest.json", flush=True)
    print("   stats:", _stats, flush=True)


if __name__ == "__main__":
    main()
