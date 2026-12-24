# -*- coding: utf-8 -*-
"""N29：把开封古迹景点资产并入全国 spots.json（追加式，不重跑全量 merge）。

输入：regions/cn/assets/kaifeng_heritage.json（make_cn_kf_heritage.py 产出）
幂等：先移除所有 srcRegion=="kf_heritage" 的既有条目，再追加本资产；
      与既有条目同址（≤0.2km，同名）视为重复则跳过，避免把繁塔/朱仙镇追加两次。
      写入字段与 merge_cn_spots.py 输出保持一致（prov/srcRegion/srcTier/driveRef/tier 等），
      并按 TIER_BANDS 重算 tier。

用法：py -3 -X utf8 build_cn/merge_kf_heritage.py
"""
import io
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
SPOTS = os.path.join(ROOT, "regions", "cn", "spots.json")
SRC = os.path.join(A, "kaifeng_heritage.json")
SRC_REGION = "kf_heritage"
PROV = "henan"
REF = "郑州市中心（二七广场）"
TIER_BANDS = [("A", 60.0), ("B", 120.0), ("C", 210.0)]
DUP_KM = 0.2


def hav(lon1, lat1, lon2, lat2):
    la1, lo1, la2, lo2 = map(math.radians, [lat1, lon1, lat2, lon2])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def tier_of(dm):
    for k, lim in TIER_BANDS:
        if dm <= lim:
            return k
    return "D"


def main():
    d = json.load(open(SPOTS, encoding="utf-8"))
    src = json.load(open(SRC, encoding="utf-8"))
    before = len(d["spots"])
    kept = [s for s in d["spots"] if s.get("srcRegion") != SRC_REGION]
    removed_old = before - len(kept)

    added, skipped = [], []
    for s in src["spots"]:
        dup = None
        for k in kept:
            if k.get("prov") == PROV and k.get("name") == s["name"] and \
                    hav(k["lon"], k["lat"], s["lon"], s["lat"]) <= DUP_KM:
                dup = k
                break
        if dup:
            skipped.append({"id": s["id"], "name": s["name"], "dupOf": dup["id"]})
            continue
        dm = float(s.get("driveMin") or 0)
        rec = {
            "id": s["id"], "name": s["name"], "en": s.get("en") or s["name"],
            "lat": s["lat"], "lon": s["lon"], "city": s.get("city") or "开封",
            "level": s.get("level", ""), "area": s.get("area") or "开封",
            "lvConf": s.get("lvConf") or "medium", "tier": tier_of(dm),
            "driveMin": int(dm), "tag": s.get("tag") or "人文古迹",
            "spot": s.get("spot") or "", "tips": s.get("tips") or "",
            "q": s.get("q") or [s["name"]],
            "prov": PROV, "srcRegion": SRC_REGION,
            "srcTier": s.get("tier") or tier_of(dm), "driveRef": REF,
        }
        added.append(rec)

    # 保持既有条目顺序不动（与 merge_hkmo_* 追加式脚本一致），新条目插入到
    # henan 省份段末尾（即最后一个 prov=="henan" 条目之后），不重排旧条目。
    insert_at = len(kept)
    for i in range(len(kept) - 1, -1, -1):
        if kept[i].get("prov") == PROV:
            insert_at = i + 1
            break
    merged = kept[:insert_at] + added + kept[insert_at:]
    d["spots"] = merged

    m = d.setdefault("meta", {})
    mg = m.setdefault("merge", {})
    srcs = mg.setdefault("sources", [])
    tag = "regions/cn/assets/kaifeng_heritage.json（N29 开封古迹补充）"
    if tag not in srcs:
        srcs.append(tag)
    mg["outputTotal"] = len(merged)
    mg["kfHeritage"] = {"total": len(added), "skipped": skipped, "source": src["meta"]["source"],
                        "note": src["meta"]["note"]}
    note = m.get("note") or ""
    add_note = "N29 开封古迹补充 %d 条（繁塔、朱仙镇、朱仙镇岳飞庙等，非 A 级名录口径，level 留空、lvConf=medium）。" % len(added)
    if "N29 开封古迹补充" not in note:
        m["note"] = (note.rstrip() + " " + add_note).strip()

    with io.open(SPOTS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    print("[kf_heritage] before=%d removed_old=%d added=%d skipped=%s total=%d" % (
        before, removed_old, len(added), skipped, len(merged)))


if __name__ == "__main__":
    main()
