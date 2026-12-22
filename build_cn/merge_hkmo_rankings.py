# -*- coding: utf-8 -*-
"""N20：把港澳必打卡榜单景点并入全国 spots.json（追加式，不重跑全量 merge）。

输入：regions/cn/assets/hkmo_rankings.json（make_cn_hkmo_rankings.py 产出）
幂等：先移除所有 srcRegion=="hkmo_rank" 的既有条目，再追加本资产；
      与精选条目同址（≤0.1km）的旧 OSM 条目（如 hk-056 凌霄閣觀景點 = 太平山顶、
      mo-001 上海珍珍 = 官也街旁店铺）视为被替代，移除并记入 meta.hkmoRank.superseded。

用法：python -X utf8 build_cn/merge_hkmo_rankings.py
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
SPOTS = os.path.join(ROOT, "regions", "cn", "spots.json")
SRC = os.path.join(A, "hkmo_rankings.json")
PROVS = ("xianggang", "aomen")
SRC_REGION = "hkmo_rank"
SUPERSEDE_KM = 0.1


def hav(lon1, lat1, lon2, lat2):
    la1, lo1, la2, lo2 = map(math.radians, [lat1, lon1, lat2, lon2])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def dedupe_note(note):
    """按句号去重（历史脚本重复追加会留下重复句）。"""
    out, seen = [], set()
    for seg in note.replace("。", "。\n").split("\n"):
        seg = seg.strip()
        if not seg:
            continue
        if seg in seen:
            continue
        seen.add(seg)
        out.append(seg if seg.endswith("。") else seg + "。")
    return " ".join(out)


def main():
    d = json.load(open(SPOTS, encoding="utf-8"))
    src = json.load(open(SRC, encoding="utf-8"))
    before = len(d["spots"])
    prev_sup = list(d.get("meta", {}).get("hkmoRank", {}).get("superseded", []))

    kept = [s for s in d["spots"] if s.get("srcRegion") != SRC_REGION]
    removed_old = before - len(kept)

    curated = src["spots"]
    # 被精选条目同址替代的旧条目（仅港澳、非本资产）
    superseded, survivors = [], []
    for s in kept:
        hit = None
        if s.get("prov") in PROVS:
            for c in curated:
                if c["prov"] == s["prov"]:
                    km = hav(s["lon"], s["lat"], c["lon"], c["lat"])
                    if km <= SUPERSEDE_KM:
                        hit = (c, km)
                        break
        if hit:
            superseded.append({
                "id": s["id"], "name": s["name"], "prov": s["prov"],
                "replacedBy": hit[0]["id"], "replacedByName": hit[0]["name"],
                "distKm": round(hit[1], 3), "srcRegion": s.get("srcRegion"),
            })
        else:
            survivors.append(s)

    if not superseded and removed_old and prev_sup:
        # 重复运行：被替代条目已移除，沿用上次记录，保持幂等
        superseded = prev_sup

    # id 冲突保护：追加的 id 不得与既有条目重复
    ids = {s["id"] for s in survivors}
    for c in curated:
        assert c["id"] not in ids, "id conflict: %s" % c["id"]
    # 榜单引用的景点必须都能在合并结果中找到
    final_ids = ids | {c["id"] for c in curated}
    for r in src["rankings"]:
        missing = [x for x in r["spots"] if x not in final_ids]
        assert not missing, "ranking %s refs missing: %s" % (r["id"], missing)

    d["spots"] = survivors + curated

    m = d.get("meta", {})
    mg = m.setdefault("merge", {})
    srcs = mg.setdefault("sources", [])
    tag = "regions/cn/assets/hkmo_rankings.json（N20 港澳必打卡榜单景点）"
    if tag not in srcs:
        srcs.append(tag)
    counts = {p: sum(1 for s in curated if s["prov"] == p) for p in PROVS}
    m["hkmoRank"] = {
        "total": len(curated),
        "counts": counts,
        "rankings": [{"id": r["id"], "prov": r["prov"], "name": r["name"], "count": len(r["spots"])}
                     for r in src["rankings"]],
        "superseded": superseded,
        "note": "N20 港澳必打卡榜单景点：参考携程「香港必打卡景点榜」等公开榜单口径人工整理，"
                "坐标经 OSM 校核；level 留空、lvConf=low（与 N16 港澳台口径一致）。",
    }
    frag = "N20 港澳必打卡榜单景点补充 %d 条（香港 %d / 澳门 %d）。" % (
        len(curated), counts["xianggang"], counts["aomen"])
    m["note"] = dedupe_note((m.get("note", "") + " " + frag).strip())

    json.dump(d, open(SPOTS, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("DONE: spots %d -> %d (removed old hkmo_rank %d, superseded %d, added %d)" % (
        before, len(d["spots"]), removed_old, len(superseded), len(curated)))
    print("counts:", counts, "| superseded:", [(x["id"], x["name"], "->", x["replacedBy"]) for x in superseded])
    print("size:", os.path.getsize(SPOTS))


if __name__ == "__main__":
    main()
