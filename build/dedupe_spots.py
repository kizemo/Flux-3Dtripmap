# -*- coding: utf-8 -*-
"""build/dedupe_spots.py —— 景区重复条目清理（独立、可重复执行）。

为什么需要
----------
data/spots.json 由 build/merge_spots.py 与 build/merge_expanded.py 增量合并而成：
  · merge_spots.py 只在「历史条目 old」与「新候选」之间去重，old 自身的重复没清；
  · id = "s" + md5(name+lon+lat)，撞号后追加数字后缀，于是 s0f18392e 与 s0f18392e1
    两条内容几乎相同却各自入库（齐云山即为此例）。
本脚本做一次全量去重：读 data/spots.json → 归一化名分组 → 合并重复 → 写回，
并同步 build/assets/photos.json 的照片键与 build/assets/levels.json 的等级键
（两者共用同一套 76 个人工策划 id 命名空间，键名随代表 id 一并迁移）。

去重规则（题面口径）
--------------------
a. 归一化名：直接 import 复用 build/merge_spots.py 的 norm_name，避免两套规则漂移。
b. 同一处判定：同归一化名分组内，距离 <15km 判同；city 相同也判同；
   跨 city 且 >=15km 的同名条目保持独立。
c. 代表记录：src 以 prov_ 开头的官方名录 > 等级更高(5A>4A>3A>2A>1A>无) > 描述文本更长；
   代表记录保留 id / name / city / area / level / lvConf / tier / driveMin / src。
d. 字段合并：spot / tips 取更长者；tag 取更有个性的更长者；q 取并集去重；
   其余字段代表记录为空时由组内非空值补齐 —— 任何原本非空的字段都不丢失。
e. 只删除「同一处」的重复条目；跨市 / 远距的同名景点一律保留。

补充规则（题面允许补充，理由见下）
------------------------------------
S1 坐标仲裁（lon/lat 单独仲裁，代表记录其余字段仍按 c 保留）
    1) 代表记录的坐标若被组内另一条记录印证（<=15km）→ 直接保留（齐云山官方坐标即走这条）；
    2) 否则用「同 area 邻域证据」仲裁：某条记录的坐标若落在同 area 其它景点的邻域内
       （最近同 area 记录 <=15km，且 area 细到区县级），说明它在本区县的合理位置；
    3) 仍无证据则用「组内带照片条目」仲裁：photos.json 只覆盖人工策划的 76 个条目，
       它们的坐标是人工核定的锚点；
    4) 都没有 → 保留代表记录坐标，并在报告中标记「坐标存疑」。
    理由：官方名录里存在 coordSrc=search 的坐标回填，实测偏差 16~340km
    （上海香朵开心农场被填到福建），而同 area 邻域与人工照片条目能给出反证。
S2 tag 择取：合并 tag 时若一方是模板化等级标签（"4A 级景区" / "未评级景区"）、
    另一方是手写看点标签（如 "丹霞名山"），保留手写标签。
    理由：模板标签会覆盖掉人工策划的看点标签。

用法
----
    python build/dedupe_spots.py            # 去重并写回（含备份与报告）
    python build/dedupe_spots.py --dry-run   # 只算不写
"""
import collections
import hashlib
import json
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
if BUILD not in sys.path:
    sys.path.insert(0, BUILD)
import merge_spots as MS  # noqa: E402  (norm_name / hav_km)

SPOTS = os.path.join(ROOT, "data", "spots.json")
BACKUP = os.path.join(ROOT, "data", "spots.backup-dedupe.json")
PHOTOS = os.path.join(ROOT, "build", "assets", "photos.json")
LEVELS = os.path.join(ROOT, "build", "assets", "levels.json")
REPORT_JSON = os.path.join(ROOT, "build", "reports", "dedupe_report.json")
REPORT_TXT = os.path.join(ROOT, "build", "logs", "dedupe_report.txt")

DUP_KM = 15.0             # 同名近距阈值（沿用 merge_spots.py 的 15km 口径）
AREA_EVIDENCE_KM = 15.0   # 同 area 邻域证据阈值
RESIDUAL_KM = 1.0         # 残余近距重复（归一化名不同但坐标重合）的排查阈值
LV_RANK = {"5A": 0, "4A": 1, "3A": 2, "2A": 3, "1A": 4, None: 5}

LOG = []


def P(msg=""):
    LOG.append(msg)
    print(msg)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lv_rank(v):
    return LV_RANK.get(v, 5)


def src_rank(s):
    """0 = 官方名录（src 以 prov_ 开头），1 = 其它来源。"""
    return 0 if str(s.get("src") or "").startswith("prov_") else 1


def rep_key(item):
    """代表记录排序键：官方名录 > 等级更高 > 描述更长 > 原顺序稳定。"""
    idx, s = item
    return (src_rank(s), lv_rank(s.get("level")), -len(s.get("spot") or ""), idx)


def is_generic_tag(tag, level):
    if not tag:
        return True
    if tag == "未评级景区":
        return True
    return bool(level) and tag == "%s 级景区" % level


def district_level(s):
    """area 是否细到区县级（比 city 更具体），城市级 area 不作为邻域证据。"""
    area = (s.get("area") or "").strip()
    city = (s.get("city") or "").strip()
    return bool(area) and area != city and len(area) > len(city)


def norm_groups(spots):
    buckets = collections.defaultdict(list)
    for i, s in enumerate(spots):
        key = MS.norm_name(s.get("name"))
        if key:
            buckets[key].append((i, s))
    return buckets


def cluster_members(members):
    """组内连通分量：同 city 或距离 <15km 即视为同一处。"""
    parent = list(range(len(members)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(len(members)):
        for j in range(i + 1, len(members)):
            a, b = members[i][1], members[j][1]
            same_city = bool(a.get("city")) and a.get("city") == b.get("city")
            near = MS.hav_km(a["lon"], a["lat"], b["lon"], b["lat"]) < DUP_KM
            if same_city or near:
                union(i, j)
    comps = collections.defaultdict(list)
    for i in range(len(members)):
        comps[find(i)].append(members[i])
    return [sorted(v, key=lambda it: it[0]) for v in comps.values()]


def area_evidence(spots, group_ids):
    """每个 id 到「最近的同 area 其它景点」的距离（km）；无同 area 记录则 None。"""
    by_area = collections.defaultdict(list)
    for s in spots:
        by_area[(s.get("area") or "").strip()].append(s)
    out = {}
    for s in spots:
        area = (s.get("area") or "").strip()
        if not area:
            out[s["id"]] = None
            continue
        best = None
        for o in by_area[area]:
            if o["id"] in group_ids or o["id"] == s["id"]:
                continue
            d = MS.hav_km(s["lon"], s["lat"], o["lon"], o["lat"])
            if best is None or d < best:
                best = d
        out[s["id"]] = best
    return out


def choose_coords(members, rep_item, d_area, photos):
    """S1 坐标仲裁：返回 (lon, lat, 来源 id, 依据, 置信标记)。"""
    rep_idx, rep = rep_item
    others = [it for it in members if it[0] != rep_idx]

    # S1.1 代表坐标被组内成员印证
    near = [(MS.hav_km(rep["lon"], rep["lat"], it[1]["lon"], it[1]["lat"]), it) for it in others]
    near = [t for t in near if t[0] <= DUP_KM]
    if near:
        d = min(t[0] for t in near)
        return rep["lon"], rep["lat"], rep["id"], "S1.1 代表坐标被组内成员印证(%.3fkm)" % d, "corroborated"

    # S1.2 同 area 邻域证据（只信区县级 area）
    qual = []
    for it in members:
        d = d_area.get(it[1]["id"])
        if d is None or not district_level(it[1]):
            continue
        if d <= AREA_EVIDENCE_KM:
            qual.append((d, it))
    if qual:
        qual.sort(key=lambda t: (t[0], rep_key(t[1])))
        d, it = qual[0]
        return it[1]["lon"], it[1]["lat"], it[1]["id"], \
            "S1.2 同 area 邻域证据(d_area=%.3fkm, area=%s)" % (d, it[1].get("area")), "area-evidence"

    # S1.3 组内带照片条目（人工核定锚点）
    wp = [it for it in members if it[1]["id"] in photos]
    if wp:
        it = min(wp, key=rep_key)
        return it[1]["lon"], it[1]["lat"], it[1]["id"], "S1.3 组内带照片条目(人工核定锚点)", "photo"

    # S1.4 保留代表坐标
    return rep["lon"], rep["lat"], rep["id"], "S1.4 无其它证据，保留代表记录坐标", "unresolved"


def merge_fields(members, rep_item):
    """按规则 d 合并字段，返回 (合并后记录, 字段迁移说明)。"""
    rep_idx, rep = rep_item
    ordered = [rep_item] + sorted([it for it in members if it[0] != rep_idx], key=rep_key)
    out = dict(rep)
    mig = {}

    # spot / tips：取更长者
    for f in ("spot", "tips"):
        best = max(ordered, key=lambda it: len(it[1].get(f) or ""))
        if len(best[1].get(f) or "") > len(out.get(f) or ""):
            out[f] = best[1][f]
            mig[f] = best[1]["id"]

    # tag：模板标签 vs 手写标签（补充规则 S2）
    tag_cands = [it for it in ordered if (it[1].get("tag") or "")]
    if tag_cands:
        custom = [it for it in tag_cands if not is_generic_tag(it[1].get("tag"), it[1].get("level"))]
        pool = custom if custom else tag_cands
        best = max(pool, key=lambda it: (len(it[1].get("tag") or ""), -it[0]))
        if (best[1].get("tag") or "") != (out.get("tag") or ""):
            out["tag"] = best[1]["tag"]
            mig["tag"] = best[1]["id"]

    # q：并集去重
    seen, qs = set(), []
    for _, s in ordered:
        for alias in (s.get("q") or []):
            alias = alias if isinstance(alias, str) else str(alias)
            if alias and alias not in seen:
                seen.add(alias)
                qs.append(alias)
    old_q = out.get("q") or []
    if qs != old_q:
        mig["q"] = "并集 %d 条（原 %d 条）" % (len(qs), len(old_q))
        out["q"] = qs

    # 其余字段：代表记录为空时用组内非空值补齐（src / 身份字段除外）
    for _, s in ordered:
        for k, v in s.items():
            if k in ("id", "name", "src", "lon", "lat"):
                continue
            if out.get(k) in (None, "", [], {}) and v not in (None, "", [], {}):
                out[k] = v
                mig[k] = s["id"]
    return out, mig


def residual_near_duplicates(spots):
    """归一化名不同但坐标几乎重合的残余重复（按 0.1° 网格邻域排查）。"""
    cells = collections.defaultdict(list)
    for s in spots:
        cells[(int(s["lon"] // 0.1), int(s["lat"] // 0.1))].append(s)
    found = []
    for (cx, cy), arr in cells.items():
        cand = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                cand.extend(cells.get((cx + dx, cy + dy), []))
        for i, a in enumerate(arr):
            for b in cand:
                if b["id"] <= a["id"]:
                    continue
                if MS.norm_name(a["name"]) == MS.norm_name(b["name"]):
                    continue
                d = MS.hav_km(a["lon"], a["lat"], b["lon"], b["lat"])
                if d <= RESIDUAL_KM:
                    found.append((round(d, 3), a["id"], a["name"], b["id"], b["name"]))
    found.sort()
    return found


def self_check(spots, backup_data, hash_before, hash_after, merges_this_run):
    """题面 5 项自查。"""
    res = {}
    backup_spots = (backup_data or {}).get("spots") or []

    # 1) 齐云山组只剩 1 条，且坐标来自官方名录条目
    qy = [s for s in spots if MS.norm_name(s.get("name")) == "齐云山"]
    ref = None
    for s in (backup_spots or []):
        if MS.norm_name(s.get("name")) == "齐云山" and str(s.get("src") or "").startswith("prov_"):
            ref = s
            break
    detail = "齐云山组剩余 %d 条" % len(qy)
    ok = len(qy) == 1
    if ok and ref:
        same = abs(qy[0]["lon"] - ref["lon"]) < 1e-9 and abs(qy[0]["lat"] - ref["lat"]) < 1e-9
        ok = same and qy[0]["id"] == ref["id"]
        detail = "剩余 id=%s 坐标=(%s, %s)，官方名录条目 id=%s 坐标=(%s, %s)，一致=%s" % (
            qy[0]["id"], qy[0]["lon"], qy[0]["lat"], ref["id"], ref["lon"], ref["lat"], same)
    elif ok:
        detail = "剩余 id=%s（备份中未找到 prov_ 条目，仅校验条数）" % qy[0]["id"]
    res["齐云山组只剩 1 条且坐标来自官方名录条目"] = {
        "result": "通过" if ok else "不通过", "pass": ok, "detail": detail}

    # 2) 不存在「city 相同且归一化名相同」的两条记录
    buckets = norm_groups(spots)
    bad_city = []
    for key, members in buckets.items():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                a, b = members[i][1], members[j][1]
                if a.get("city") and a.get("city") == b.get("city"):
                    bad_city.append((a["id"], b["id"], key))
    res["不存在 city 相同且归一化名相同的两条记录"] = {
        "result": "通过" if not bad_city else "不通过",
        "pass": not bad_city, "violations": len(bad_city), "samples": bad_city[:10]}

    # 3) 不存在「归一化名相同且距离 <15km」的两条记录
    bad_near = []
    for key, members in buckets.items():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                a, b = members[i][1], members[j][1]
                d = MS.hav_km(a["lon"], a["lat"], b["lon"], b["lat"])
                if d < DUP_KM:
                    bad_near.append((a["id"], b["id"], key, round(d, 3)))
    res["不存在归一化名相同且距离 <15km 的两条记录"] = {
        "result": "通过" if not bad_near else "不通过",
        "pass": not bad_near, "violations": len(bad_near), "samples": bad_near[:10]}

    # 4) 幂等：本次运行未改动数据文件（第二次运行为空跑，文件 hash 不变）
    if merges_this_run > 0:
        res["脚本幂等（本次运行未改动 spots.json）"] = {
            "result": "不适用（本次执行了去重，文件按预期变更）",
            "pass": None,
            "detail": "本次合并组数=%d，hash 前=%s 后=%s" % (merges_this_run, hash_before[:16], hash_after[:16]),
            "hashBefore": hash_before, "hashAfter": hash_after}
    else:
        res["脚本幂等（本次运行未改动 spots.json）"] = {
            "result": "通过" if hash_before == hash_after else "不通过",
            "pass": hash_before == hash_after,
            "detail": "本次合并组数=0（重跑空跑），hash 前=%s 后=%s" % (hash_before[:16], hash_after[:16]),
            "hashBefore": hash_before, "hashAfter": hash_after}

    # 5) JSON 合法 + meta/tiers 结构不变 + 每条仍有 id/name/lon/lat
    struct_ok = True
    problems = []
    for s in spots:
        for f in ("id", "name", "lon", "lat"):
            if s.get(f) in (None, ""):
                struct_ok = False
                problems.append("%s 缺 %s" % (s.get("id"), f))
    ids = [s["id"] for s in spots]
    if len(ids) != len(set(ids)):
        struct_ok = False
        problems.append("id 有重复")
    res["JSON 合法 / meta·tiers 结构不变 / 每条含 id·name·lon·lat"] = {
        "result": "通过" if struct_ok else "不通过",
        "pass": struct_ok,
        "detail": "meta keys=%s，tiers=%s 项，spots=%d 条，重复 id=%d" % (
            sorted((backup_data or {}).get("meta", {}).keys()),
            len((backup_data or {}).get("tiers", {}) or {}),
            len(spots), len(ids) - len(set(ids))),
        "problems": problems[:10]}
    return res


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump_json(path, obj, indent=2):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def dump_json_lf(path, obj, indent=2):
    """写 LF 行尾 + 末尾换行（levels.json 原有格式：LF、indent=2、末尾换行）。"""
    text = json.dumps(obj, ensure_ascii=False, indent=indent) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def merge_moves(prev_list, cur_list):
    """合并历次运行的键迁移记录，按 (from, to) 去重。"""
    seen = set()
    out = []
    for m in list(prev_list or []) + list(cur_list or []):
        k = (m.get("from"), m.get("to"))
        if k in seen:
            continue
        seen.add(k)
        out.append(m)
    return out


def main(argv):
    dry = "--dry-run" in argv
    data = load_json(SPOTS)
    spots = data["spots"]
    photos = load_json(PHOTOS) if os.path.exists(PHOTOS) else {}
    hash_before = sha256(SPOTS)

    P("=== 景区数据去重 build/dedupe_spots.py ===")
    P("运行时间: %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    P("模式: %s" % ("dry-run（不写文件）" if dry else "写回"))
    P("去重前 spots: %d   照片键: %d" % (len(spots), len(photos)))

    # ---------- 分组 & 找重复 ----------
    buckets = norm_groups(spots)
    merge_groups = []           # [(key, members)]
    kept_separate = []          # 同名但跨市/远距
    for key, members in buckets.items():
        if len(members) < 2:
            continue
        comps = cluster_members(members)
        for comp in comps:
            if len(comp) > 1:
                merge_groups.append((key, comp))
        if len(comps) > 1:
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    a, b = members[i][1], members[j][1]
                    if a.get("city") == b.get("city"):
                        continue
                    d = MS.hav_km(a["lon"], a["lat"], b["lon"], b["lat"])
                    if d >= DUP_KM:
                        kept_separate.append({
                            "normName": key,
                            "a": {"id": a["id"], "name": a["name"], "city": a.get("city")},
                            "b": {"id": b["id"], "name": b["name"], "city": b.get("city")},
                            "distanceKm": round(d, 3),
                            "reason": "同名但跨 city 且相距 %.2fkm >= 15km，按规则 b 保持独立" % d})
    P("同名分组: %d 组，其中需合并 %d 组，同名但跨市/远距保留 %d 对" % (
        len(buckets), len(merge_groups), len(kept_separate)))

    # ---------- 合并 ----------
    merges = []
    new_spots = []
    consumed = set()            # 被丢弃的原始下标
    replace_at = {}             # 原始下标 -> 合并后的记录
    for key, members in merge_groups:
        ids = {s["id"] for _, s in members}
        rep_item = min(members, key=rep_key)
        rep = rep_item[1]
        d_area = area_evidence(spots, ids)
        lon, lat, coord_src, coord_reason, coord_conf = choose_coords(members, rep_item, d_area, photos)
        merged, mig = merge_fields(members, rep_item)
        merged["lon"] = lon
        merged["lat"] = lat
        if coord_src != rep["id"]:
            mig["lon/lat"] = coord_src
        else:
            mig["lon/lat"] = "代表记录"
        for idx, s in members:
            if idx != rep_item[0]:
                consumed.add(idx)
        replace_at[members[0][0]] = merged
        # 字段迁移来源明细
        field_src = {}
        for f in ("spot", "tips", "tag", "en", "area", "city", "level", "lvConf", "tier", "driveMin"):
            if f in mig and isinstance(mig[f], str):
                field_src[f] = mig[f]
        merges.append({
            "group": key,
            "name": rep.get("name"),
            "kept": {"id": rep["id"], "name": rep.get("name"), "city": rep.get("city"),
                     "area": rep.get("area"), "level": rep.get("level"), "src": rep.get("src"),
                     "lon": lon, "lat": lat, "spotSrc": rep.get("src")},
            "dropped": [{
                "id": s["id"], "name": s.get("name"), "city": s.get("city"), "area": s.get("area"),
                "level": s.get("level"), "src": s.get("src"), "lon": s["lon"], "lat": s["lat"],
                "distanceKm": round(MS.hav_km(rep["lon"], rep["lat"], s["lon"], s["lat"]), 3),
                "hasPhoto": s["id"] in photos,
            } for idx, s in members if idx != rep_item[0]],
            "distanceKm": {s["id"]: round(MS.hav_km(rep["lon"], rep["lat"], s["lon"], s["lat"]), 3)
                           for idx, s in members if idx != rep_item[0]},
            "reason": "归一化名相同（%s）+ %s；代表记录按「官方名录 prov_* > 等级 > 描述更长」选出 %s" % (
                key,
                "同 city(%s)" % rep.get("city") if all(
                    (s.get("city") == rep.get("city")) for _, s in members) else "距离 <15km",
                rep["id"]),
            "coordinate": {"source": coord_src, "basis": coord_reason, "confidence": coord_conf,
                           "lon": lon, "lat": lat,
                           "candidates": [{"id": s["id"], "lon": s["lon"], "lat": s["lat"],
                                           "dAreaKm": (round(d_area[s["id"]], 3)
                                                       if d_area.get(s["id"]) is not None else None)}
                                          for _, s in members]},
            "coordinateReview": [{
                "id": s["id"], "name": s.get("name"), "src": s.get("src"),
                "lon": s["lon"], "lat": s["lat"],
                "distanceKm": round(MS.hav_km(lon, lat, s["lon"], s["lat"]), 3),
                "note": "该条坐标与最终采用坐标相差 %.2fkm，供人工复核" % MS.hav_km(lon, lat, s["lon"], s["lat"]),
            } for idx, s in members
                if idx != rep_item[0] and MS.hav_km(lon, lat, s["lon"], s["lat"]) >= DUP_KM],
            "fieldMigration": mig,
            "fieldMigrationDetail": field_src,
            "fieldMigrated": bool([k for k in mig if k not in ("lon/lat",)]),
        })
        P("  合并 %-14s 保留 %-12s 丢弃 %s" % (
            key, rep["id"], ",".join(s["id"] for idx, s in members if idx != rep_item[0])))

    # ---------- 重建列表（保持原顺序；每组合并后只占组内最小下标一个位置） ----------
    anchor = {}                 # 原始下标 -> 该组锚点下标（组内最小下标）
    for _, members in merge_groups:
        a = members[0][0]
        for idx, _s in members:
            anchor[idx] = a
    for i, s in enumerate(spots):
        if anchor.get(i, i) != i:      # 组内非锚点成员：丢弃
            continue
        if i in replace_at:
            new_spots.append(replace_at[i])
        else:
            new_spots.append(s)

    # ---------- 历史报告（本次无合并时也要能解析 旧 id -> 代表 id） ----------
    prev = {}
    if os.path.exists(REPORT_JSON):
        try:
            prev = load_json(REPORT_JSON)
        except Exception:
            prev = {}

    # ---------- 照片键同步 ----------
    photo_moves = []
    photo_conflicts = []
    new_photos = {}
    kept_ids = {s["id"] for s in new_spots}
    rep_of = {}
    for m in merges:
        for d in m["dropped"]:
            rep_of[d["id"]] = m["kept"]["id"]
    for m in (prev.get("merges") or []):          # 历史运行已建立的 旧id->代表id
        kept = (m.get("kept") or {}).get("id")
        if kept:
            for d in m.get("dropped") or []:
                rep_of.setdefault(d.get("id"), kept)
    for pid, val in photos.items():
        if pid in kept_ids:
            new_photos[pid] = val
        elif pid in rep_of:
            target = rep_of[pid]
            if target in new_photos:
                photo_conflicts.append({"from": pid, "to": target, "reason": "代表 id 已有照片，保留代表照片"})
            else:
                new_photos[target] = val
                photo_moves.append({"from": pid, "to": target})
        else:
            photo_conflicts.append({"from": pid, "to": None, "reason": "景点已不存在且无代表记录，键已移除"})
    orphans_before = [k for k in photos if k not in {s["id"] for s in spots}]
    orphans_after = [k for k in new_photos if k not in kept_ids]
    photos_changed = (new_photos != photos)

    # ---------- levels.json 键同步（与 photos.json 同为 76 个人工策划 id 命名空间） ----------
    levels = load_json(LEVELS) if os.path.exists(LEVELS) else {}
    levels_map = levels.get("levels") or {}
    level_moves = []
    level_conflicts = []
    new_levels = {}
    for kid, val in levels_map.items():
        if kid in kept_ids:
            new_levels[kid] = val
        elif kid in rep_of:
            target = rep_of[kid]
            if target in new_levels:
                level_conflicts.append({"from": kid, "to": target,
                                        "reason": "代表 id 已有等级条目，保留代表条目"})
            else:
                new_levels[target] = val
                level_moves.append({"from": kid, "to": target})
        else:
            new_levels[kid] = val
            level_conflicts.append({"from": kid, "to": None,
                                    "reason": "景点已不存在且无代表记录，键原样保留待人工处理"})
    levels_changed = (new_levels != levels_map)

    # ---------- 写回 ----------
    backup_note = ""
    changed = bool(merges) or photos_changed or levels_changed
    if not dry:
        if not os.path.exists(BACKUP):
            shutil.copyfile(SPOTS, BACKUP)
            backup_note = "已创建备份 %s（去重前原文）" % os.path.relpath(BACKUP, ROOT)
        else:
            backup_note = "备份已存在，未覆盖：%s" % os.path.relpath(BACKUP, ROOT)
        if changed:
            if merges or new_spots != spots:
                dump_json(SPOTS, dict(data, spots=new_spots), indent=2)
            if photos_changed:
                dump_json(PHOTOS, new_photos, indent=1)
            if levels_changed:
                dump_json_lf(LEVELS, dict(levels, levels=new_levels), indent=2)
        else:
            backup_note += "；本次无合并，照片与等级键均无变化，未重写 spots.json / photos.json / levels.json"
    else:
        backup_note = "dry-run：未写任何文件"

    hash_after = sha256(SPOTS) if not dry else hash_before

    # ---------- 自查 ----------
    backup_data = None
    if os.path.exists(BACKUP):
        try:
            backup_data = load_json(BACKUP)
        except Exception:
            backup_data = None
    check_spots = new_spots if dry else load_json(SPOTS)["spots"]
    checks = self_check(check_spots, backup_data, hash_before, hash_after, len(merges))

    # 6) levels.json 的键必须都指向仍存在的景点（去重后不得留悬空 id）
    kept_set = {s["id"] for s in check_spots}
    dangling = sorted(k for k in new_levels if k not in kept_set)
    checks["levels.json 键无悬空 id"] = {
        "result": "通过" if not dangling else "不通过",
        "pass": not dangling,
        "detail": "levels 键 %d 个（本次迁移 %d 个），悬空 %d 个" % (
            len(new_levels), len(level_moves), len(dangling)),
        "dangling": dangling[:10]}

    # ---------- 报告 ----------
    runs = [] if "--reset-history" in argv else list(prev.get("runs") or [])
    run_id = len(runs) + 1
    before_count = prev.get("summary", {}).get("before", len(spots))
    campaign_merges = merges if merges else (prev.get("merges") or [])
    campaign_merges_run = run_id if merges else prev.get("mergesRun")
    campaign_photos = merge_moves((prev.get("photos") or {}).get("migrated"), photo_moves)
    campaign_levels = merge_moves((prev.get("levels") or {}).get("migrated"), level_moves)

    residual = residual_near_duplicates(check_spots)
    report = {
        "generatedBy": "build/dedupe_spots.py",
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rules": {
            "normName": "复用 build/merge_spots.py 的 norm_name（剥景区类后缀 + 去空白标点）",
            "sameSpot": "同归一化名分组内，距离 <15km 判同；city 相同也判同；跨 city 且 >=15km 保持独立",
            "representative": "src 以 prov_ 开头 > 等级更高(5A>4A>3A>2A>1A>无) > 描述文本更长 > 原顺序",
            "fieldMerge": "spot/tips 取更长者；tag 取更有个性的更长者(S2)；q 取并集去重；代表记录为空的字段由组内非空值补齐",
            "srcHandling": "src 保留代表记录原值（不与被丢弃条目并接，避免误标来源）；被丢弃条目的来源见 merges[].dropped[].src",
            "supplementary": {
                "S1": "坐标仲裁：组内互证 > 同 area 区县级邻域证据(<=15km) > 组内带照片条目 > 保留代表坐标并标记存疑",
                "S2": "tag：模板等级标签与手写标签冲突时保留手写标签",
            },
        },
        "summary": {
            "before": before_count,
            "after": len(new_spots),
            "mergeGroups": len(campaign_merges),
            "droppedRecords": before_count - len(new_spots),
            "photoMigrated": len(campaign_photos),
            "photosRemoved": len(photos) - len(new_photos),
            "levelsMigrated": len(campaign_levels),
            "thisRun": {
                "run": run_id,
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "mode": "dry-run" if dry else "write",
                "before": len(spots),
                "after": len(new_spots),
                "mergeGroups": len(merges),
                "droppedRecords": len(spots) - len(new_spots),
                "photoMigrated": len(photo_moves),
                "levelsMigrated": len(level_moves),
                "spotsHashBefore": hash_before,
                "spotsHashAfter": hash_after,
                "spotsChanged": hash_before != hash_after,
            },
        },
        "mergesRun": campaign_merges_run,
        "merges": campaign_merges,
        "keptSeparate": kept_separate,
        "photos": {
            "migrated": photo_moves,
            "campaignMigrated": campaign_photos,
            "conflicts": photo_conflicts,
            "orphanKeysBefore": orphans_before,
            "orphanKeysAfter": orphans_after,
            "keysBefore": len(photos),
            "keysAfter": len(new_photos),
        },
        "levels": {
            "file": "build/assets/levels.json",
            "migrated": level_moves,
            "campaignMigrated": campaign_levels,
            "conflicts": level_conflicts,
            "keysBefore": len(levels_map),
            "keysAfter": len(new_levels),
            "changed": levels_changed,
        },
        "residualNearDuplicates": {
            "note": "归一化名不同但坐标相距 <=%skm 的残余重复（本脚本按题面「同名」规则未处理，供后续决策）" % RESIDUAL_KM,
            "count": len(residual),
            "samples": [{"distanceKm": d, "a": {"id": a, "name": an}, "b": {"id": b, "name": bn}}
                        for d, a, an, b, bn in residual[:30]],
        },
        "selfCheck": checks,
        "backup": backup_note,
        "runs": runs + [{
            "run": run_id, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "mode": "dry-run" if dry else "write",
            "before": len(spots), "after": len(new_spots),
            "mergeGroups": len(merges), "droppedRecords": len(spots) - len(new_spots),
            "photoMigrated": len(photo_moves),
            "levelsMigrated": len(level_moves),
            "spotsHashBefore": hash_before, "spotsHashAfter": hash_after,
            "spotsChanged": hash_before != hash_after,
            "selfCheckPass": all(v.get("pass") is not False for v in checks.values()),
        }],
    }
    if not dry:
        os.makedirs(os.path.dirname(REPORT_JSON), exist_ok=True)
        os.makedirs(os.path.dirname(REPORT_TXT), exist_ok=True)
        dump_json(REPORT_JSON, report, indent=2)
        write_txt(report, checks, kept_separate, residual, photo_moves)

    # ---------- 控制台摘要 ----------
    P("")
    P("去重前 %d 条 -> 去重后 %d 条（删除 %d 条，合并组 %d 组）" % (
        before_count, len(new_spots), before_count - len(new_spots), len(campaign_merges)))
    P("照片迁移 %d 条，照片键 %d -> %d" % (len(photo_moves), len(photos), len(new_photos)))
    P("等级键迁移 %d 条，levels 键 %d -> %d" % (len(level_moves), len(levels_map), len(new_levels)))
    P("hash 前 %s / 后 %s（本次运行合并组 %d）" % (hash_before[:16], hash_after[:16], len(merges)))
    for k, v in checks.items():
        P("自查 %-44s %s" % (k, v.get("result", "?")))
    P(backup_note)
    return 0


def write_txt(report, checks, kept_separate, residual, photo_moves):
    s = report["summary"]
    lines = []
    lines.append("景区数据去重摘要  build/dedupe_spots.py")
    lines.append("生成时间: %s" % report["generatedAt"])
    lines.append("")
    lines.append("【总览】")
    lines.append("  去重前总数: %d" % s["before"])
    lines.append("  去重后总数: %d" % s["after"])
    lines.append("  合并组数  : %d" % s["mergeGroups"])
    lines.append("  删除条目数: %d" % s["droppedRecords"])
    lines.append("  照片迁移条数: %d" % s["photoMigrated"])
    lines.append("  照片键数  : %d -> %d" % (report["photos"]["keysBefore"], report["photos"]["keysAfter"]))
    lines.append("  等级键迁移条数: %d" % s.get("levelsMigrated", 0))
    lines.append("  等级键数  : %d -> %d" % (report["levels"]["keysBefore"], report["levels"]["keysAfter"]))
    lines.append("  备份      : %s" % report["backup"])
    lines.append("")
    lines.append("【合并明细】")
    for m in report["merges"]:
        lines.append("  · %s (归一化名 %s)" % (m["name"], m["group"]))
        lines.append("      保留 kept : %s  %s  src=%s  city=%s  坐标=(%s, %s)" % (
            m["kept"]["id"], m["kept"]["name"], m["kept"]["src"], m["kept"]["city"],
            m["kept"]["lon"], m["kept"]["lat"]))
        for d in m["dropped"]:
            lines.append("      丢弃 dropped: %s  %s  src=%s  距离 %.2fkm  原坐标=(%s, %s)%s" % (
                d["id"], d["name"], d["src"], d["distanceKm"], d["lon"], d["lat"],
                "  [有照片]" if d["hasPhoto"] else ""))
        lines.append("      判定理由: %s" % m["reason"])
        lines.append("      坐标依据: %s (来源 %s, %s)" % (
            m["coordinate"]["basis"], m["coordinate"]["source"], m["coordinate"]["confidence"]))
        for rv in m.get("coordinateReview") or []:
            lines.append("      坐标待复核: %s %s 原坐标=(%s, %s) 与采用坐标相差 %.2fkm" % (
                rv["id"], rv["name"], rv["lon"], rv["lat"], rv["distanceKm"]))
        lines.append("      字段迁移: %s" % (json.dumps(m["fieldMigration"], ensure_ascii=False)))
    lines.append("")
    lines.append("【照片迁移】")
    for pm in photo_moves:
        lines.append("  %s -> %s" % (pm["from"], pm["to"]))
    if not photo_moves:
        lines.append("  （无）")
    lines.append("")
    lines.append("【等级键迁移 levels.json】")
    for lm in report["levels"]["migrated"]:
        lines.append("  %s -> %s" % (lm["from"], lm["to"]))
    if not report["levels"]["migrated"]:
        lines.append("  （无）")
    lines.append("")
    lines.append("【保留：同名但跨市或远距】")
    for k in kept_separate:
        lines.append("  %s %s (%s) <-> %s %s (%s)  %.2fkm" % (
            k["a"]["id"], k["a"]["name"], k["a"]["city"], k["b"]["id"], k["b"]["name"], k["b"]["city"],
            k["distanceKm"]))
    lines.append("")
    lines.append("【残余近距重复（归一化名不同，未处理）】")
    lines.append("  数量: %d" % len(residual))
    for d, a, an, b, bn in residual[:20]:
        lines.append("  %s %s <-> %s %s  %.3fkm" % (a, an, b, bn, d))
    lines.append("")
    lines.append("【自查】")
    for k, v in checks.items():
        lines.append("  [%s] %s" % (v.get("result", "?"), k))
        if v.get("detail"):
            lines.append("        %s" % v["detail"])
    lines.append("")
    lines.append("【运行历史】")
    for r in report["runs"]:
        lines.append("  #%d %s %s 前=%d 后=%d 合并组=%d 照片迁移=%d 等级迁移=%d 文件变化=%s 自查=%s" % (
            r["run"], r["time"], r["mode"], r["before"], r["after"], r["mergeGroups"],
            r["photoMigrated"], r.get("levelsMigrated", 0),
            "是" if r["spotsChanged"] else "否",
            "全通过" if r.get("selfCheckPass") else "有不通过"))
    lines.append("")
    with open(REPORT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
