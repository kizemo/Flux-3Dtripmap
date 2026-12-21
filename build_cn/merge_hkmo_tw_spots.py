# -*- coding: utf-8 -*-
"""N16：把港澳台景点资产并入全国 spots.json（追加式，不重跑全量 merge）。

幂等：先移除所有 prov in (xianggang,aomen,taiwan) 的既有条目，再追加本资产，
重复运行不会叠加。同时更新 meta.merge.sources 与计数。

用法：python -X utf8 build_cn/merge_hkmo_tw_spots.py
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
SPOTS = os.path.join(ROOT, "regions", "cn", "spots.json")
SRC = os.path.join(A, "hkmo_tw_spots.json")
PROVS = ("xianggang", "aomen", "taiwan")

# 非景点噪声（店铺/设施/停车场等）
NOISE = ("停车场", "洗手间", "便利店", "加油站", "公司", "银行", "酒店", "賓館", "旅馆",
         "餐厅", "餐厅", "酒樓", "快餐", "商店", "_super", "巴士站", "公交站")


def hav(lon1, lat1, lon2, lat2):
    la1, lo1 = math.radians(lat1), math.radians(lon1)
    la2, lo2 = math.radians(lat2), math.radians(lon2)
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def main():
    d = json.load(open(SPOTS, encoding="utf-8"))
    src = json.load(open(SRC, encoding="utf-8"))
    before = len(d["spots"])
    kept = [s for s in d["spots"] if s.get("prov") not in PROVS]
    removed = before - len(kept)

    # 过滤噪声 + 同区域坐标近邻去重（≤0.6km 视为同一处，保留先出现的）
    added = []
    for s in src["spots"]:
        if any(k in s["name"] for k in NOISE):
            continue
        dup = False
        for a in added:
            if a["prov"] == s["prov"] and hav(a["lon"], a["lat"], s["lon"], s["lat"]) < 0.6:
                dup = True
                break
        if not dup:
            added.append(s)

    d["spots"] = kept + added

    # 更新 meta
    m = d.get("meta", {})
    mg = m.setdefault("merge", {})
    srcs = mg.setdefault("sources", [])
    tag = "regions/cn/assets/hkmo_tw_spots.json（N16 港澳台补充）"
    if tag not in srcs:
        srcs.append(tag)
    m["hkmoTw"] = {
        "total": len(added),
        "counts": {p: sum(1 for s in added if s["prov"] == p) for p in PROVS},
        "note": "港澳台不采用大陆 A 级评级，level 留空、lvConf=low；来源 OSM/ODbL + 香港官方主要景点 CSV + 公开资料。",
    }
    m["note"] = m.get("note", "") + " N16 港澳台景点补充 %d 条（非 A 级口径）。" % len(added)

    json.dump(d, open(SPOTS, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("DONE: spots %d -> %d (removed %d hkmo/tw, added %d)" % (before, len(d["spots"]), removed, len(added)))
    print("counts:", m["hkmoTw"]["counts"], "size:", os.path.getsize(SPOTS))


if __name__ == "__main__":
    main()
