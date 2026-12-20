# -*- coding: utf-8 -*-
"""补齐「全图遗漏检查」发现的缺失景点（2026-12-16 需求 7）。

输入：build/reports/ctrip_missing.json（merge_area_spots.py 产出，携程 5A/4A/3A 名单）
规则：
  · 黑名单（游乐 / 馆藏 / 商业类不收录）：乐园|欢乐|海洋世界|野生动物世界|温泉|影视基地|
    博物院|博物馆|府署|温室花园|皮革城|嘉乐比|奇幻|游乐|童话|购物|商贸|市场
  · 其余 4A/5A 一律补入（含「瑶琳仙境 / 桃花潭 / 古徽州文化旅游区」等名字里没有
    「景区」二字的真景区）
  · 近重复清理：同名前 2 字相同且距离 < 0.8 km ⇒ 只留名字短的那个
产出：
  regions/sh/spots.json（备份 spots.backup-merge3.json）
  regions/sh/assets/ctrip_poi.json（新增景点的携程详情页 URL）
  build/reports/ctrip_missing.json（补记 added / skipped）
用法：python build/add_missing_spots.py
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
sys.path.insert(0, B)
import make_ctrip_poi as M  # noqa: E402

ORIGIN = (121.4737, 31.2304)
DRIVE_A, DRIVE_B = 46.366, 0.6665
BLACK = ("乐园", "欢乐", "海洋世界", "野生动物世界", "温泉", "影视基地", "博物院",
         "博物馆", "府署", "温室花园", "花园", "皮革城", "嘉乐比", "奇幻", "游乐",
         "童话", "购物", "商贸", "市场", "酒店", "度假酒店")
DUP_KM = 0.8


def drive_min(lon, lat):
    return DRIVE_A + DRIVE_B * M.hav_km(ORIGIN[0], ORIGIN[1], lon, lat)


def tier_of(m):
    return "A" if m <= 90 else ("B" if m <= 180 else ("C" if m <= 270 else "D"))


def spot_id(name, lon, lat):
    return "s" + hashlib.md5((name + "%.4f%.4f" % (lon, lat)).encode("utf-8")).hexdigest()[:8]


def main():
    rep_p = os.path.join(B, "reports", "ctrip_missing.json")
    rep = json.load(open(rep_p, encoding="utf-8"))
    items = rep["items"]
    doc = json.load(open(os.path.join(ROOT, "regions", "sh", "spots.json"), encoding="utf-8"))
    spots = doc["spots"]
    ctrip_map = json.load(open(os.path.join(A, "ctrip.json"), encoding="utf-8"))
    poi_p = os.path.join(A, "ctrip_poi.json")
    poi = json.load(open(poi_p, encoding="utf-8")) if os.path.exists(poi_p) else {}

    def nearest_city(lon, lat):
        best, bd = None, 1e9
        for s in spots:
            if s.get("lon") is None or s.get("city") not in ctrip_map:
                continue
            d = M.hav_km(lon, lat, s["lon"], s["lat"])
            if d < bd:
                bd, best = d, s["city"]
        return best

    def group_of(city):
        m = re.search(r"/sight/([A-Za-z]+\d+)\.html", ctrip_map.get(city, ""))
        return m.group(1) if m else None

    added, skipped = [], []
    for it in sorted(items, key=lambda r: ({"5A": 5, "4A": 4, "3A": 3}.get(r["level"], 0), len(r["name"]))):
        name = it["name"]
        if any(k in name for k in BLACK):
            skipped.append(name)
            continue
        city = nearest_city(it["lon"], it["lat"])
        if not city:
            skipped.append(name)
            continue
        mins = drive_min(it["lon"], it["lat"])
        sid = spot_id(name, it["lon"], it["lat"])
        if any(s["id"] == sid for s in spots):
            skipped.append(name)
            continue
        lv = it["level"]
        rec = {
            "id": sid, "name": name, "en": "",
            "lat": it["lat"], "lon": it["lon"], "city": city, "level": lv,
            "area": it.get("districtName") or city, "lvConf": "high",
            "tier": tier_of(mins), "driveMin": round(mins, 1),
            "tag": "%s 级景区" % lv,
            "spot": "%s位于%s%s，是 %s 级旅游景区。" % (name, city, it.get("districtName") or "", lv),
            "tips": "开放时间、门票与交通以景区官方公告为准；出行前可在详情页的携程「攻略·景点」链接查看最新攻略。",
            "q": [name, "%s%s" % (it.get("districtName") or city, name), "%s 门票" % name],
            "src": "ctrip_missing",
        }
        spots.append(rec)
        grp = group_of(city)
        if grp and it.get("businessId"):
            poi[sid] = {
                "url": "https://you.ctrip.com/sight/%s/%s.html?poiType=3&scene=onlinesearch" % (grp, it["businessId"]),
                "poiId": None, "businessId": it["businessId"], "districtId": None,
                "name": name, "level": lv, "match": 100.0, "km": 0.0,
            }
        added.append({"name": name, "level": lv, "city": city, "id": sid,
                      "driveMin": round(mins, 1)})

    # ---- 近重复清理：同名前 2 字 + 距离 < 0.8 km ⇒ 只留名字短的 ----
    dup_removed = []
    auto = [s for s in spots if s.get("src") in ("ctrip_missing", "ctrip_area")]
    auto.sort(key=lambda s: (len(s["name"]), s["name"]))
    keep = []
    for s in auto:
        hit = None
        for k in keep:
            if k["name"][:2] == s["name"][:2] and \
                    M.hav_km(s["lon"], s["lat"], k["lon"], k["lat"]) < DUP_KM:
                hit = k
                break
        if hit is None:
            keep.append(s)
        else:
            dup_removed.append({"removed": s["name"], "kept": hit["name"],
                                 "id": s["id"], "km": round(M.hav_km(s["lon"], s["lat"], hit["lon"], hit["lat"]), 3)})
    if dup_removed:
        drop = {d["id"] for d in dup_removed}
        spots = [s for s in spots if s["id"] not in drop]
        for d in dup_removed:
            poi.pop(d["id"], None)

    if added or dup_removed:
        with open(os.path.join(ROOT, "regions", "sh", "spots.json"), "r", encoding="utf-8") as f:
            raw = f.read()
        with open(os.path.join(ROOT, "data", "spots.backup-merge3.json"), "w", encoding="utf-8") as f:
            f.write(raw)
        doc["spots"] = spots
        mm = doc.setdefault("meta", {}).setdefault("merge", {})
        mm["total"] = len(spots)
        mm["addedMissing20261216"] = mm.get("addedMissing20261216", 0) + len(added)
        mm["dupRemoved20261216"] = len(dup_removed)
        mm["note"] = (mm.get("note", "") +
                      " 2026-12-16 遗漏检查补入携程 4A/5A 景点（游乐/馆藏/商业类未收录），"
                      "并清理近重复点位 %d 个。" % len(dup_removed))
        with open(os.path.join(ROOT, "regions", "sh", "spots.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        with open(poi_p, "w", encoding="utf-8") as f:
            json.dump(poi, f, ensure_ascii=False, indent=1)

    rep["added"] = added
    rep["skipped"] = skipped
    rep["dupRemoved"] = dup_removed
    rep["totalAfter"] = len(spots)
    with open(rep_p, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)

    print("本轮补入 %d 个 / 跳过 %d 个 / 清理近重复 %d 个 / 景点总数 %d / 携程命中 %d"
          % (len(added), len(skipped), len(dup_removed), len(spots), len(poi)), flush=True)
    if dup_removed:
        for d in dup_removed:
            print("  重复：%s ⇢ 保留 %s（%.3f km）" % (d["removed"], d["kept"], d["km"]), flush=True)
    if skipped:
        print("未自动加入：" + "、".join(skipped), flush=True)


if __name__ == "__main__":
    main()
