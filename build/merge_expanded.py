# -*- coding: utf-8 -*-
"""把官方 A 级名录（3A/2A/1A）+ 携程未评级真景区并入 data/spots.json。

口径完全沿用 build/merge_spots.py（直接 import 复用，避免两套规则漂移）：
  · 车程模型 driveMin = a + b * 直线距离(km)，在现有 spots 上重新拟合
  · in_region(多边形) + driveMin<=300 过滤
  · norm_name 去重；同名且相距 <15km 视为同一
  · 官方名录(prov_*) 优先级高于 携程池；命中已有景点时升级等级而非丢弃

新增：build/merge_expanded.py 的记录 src 命名 prov_<省>，便于回溯来源。
"""
import collections
import hashlib
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import merge_spots as MS  # noqa: E402

SPOTS = os.path.join(ROOT, "data", "spots.json")
BACKUP = os.path.join(ROOT, "data", "spots.backup-expanded.json")
ROSTERS = os.path.join(ROOT, "build", "cache", "rosters", "rosters_v3.json")
UNRATED = os.path.join(ROOT, "build", "cache", "rosters", "unrated_candidates.json")
REPORT = os.path.join(ROOT, "build", "reports", "merge_expanded.txt")

PROV_OF = {
    "上海": "上海",
    "苏州": "江苏", "南京": "江苏", "无锡": "江苏", "常州": "江苏", "南通": "江苏",
    "扬州": "江苏", "泰州": "江苏", "镇江": "江苏", "淮安": "江苏", "盐城": "江苏",
    "宿迁": "江苏", "连云港": "江苏",
    "杭州": "浙江", "宁波": "浙江", "嘉兴": "浙江", "湖州": "浙江", "绍兴": "浙江",
    "舟山": "浙江", "台州": "浙江", "金华": "浙江", "衢州": "浙江", "温州": "浙江",
    "丽水": "浙江",
    "黄山": "安徽", "宣城": "安徽", "池州": "安徽", "铜陵": "安徽", "芜湖": "安徽",
    "马鞍山": "安徽", "安庆": "安徽", "合肥": "安徽", "滁州": "安徽",
}
LV_RANK = {"5A": 0, "4A": 1, "3A": 2, "2A": 3, "1A": 4, None: 5}

# ---- 县级市/县 -> 地级市 归一 --------------------------------------------------
# 携程只给县级 districtName（乐清/宜兴/义乌…），官方名录给地级市；前端按 city 统计
# 城市数并用 city 取携程外链（window.__CTRIP），县级名会虚增城市数且取不到外链。
# 映射表来自全国行政区划数据集（modood/Administrative-divisions-of-China，dist/areas.csv），
# 覆盖沪(31)/苏(32)/浙(33)/皖(34)/赣(36)，见 build/assets/county_city_map.json。
CITY_FIX = {}
PREF_CITY = {"上海"}
_MAP_PATH = os.path.join(ROOT, "build", "assets", "county_city_map.json")
if os.path.exists(_MAP_PATH):
    CITY_FIX = json.load(open(_MAP_PATH, encoding="utf-8"))
    PREF_CITY |= set(CITY_FIX.values())


def fix_city(raw):
    """返回 (地级市, 区县名)。已是地级市则 (原值, "")。无法映射时原样返回。"""
    c = MS.city_of(raw or "")
    if not c:
        return "", ""
    if c in PREF_CITY:
        return c, ""
    b = c
    for suf in ("市", "县", "区", "旗"):
        if b.endswith(suf) and len(b) > len(suf):
            b = b[: -len(suf)]
            break
    if b in CITY_FIX:
        return CITY_FIX[b], c
    return c, ""

SRC_RANK = {"prov_上海": 0, "prov_江苏": 0, "prov_浙江": 0, "prov_安徽": 0,
            "atlas": 1, "roam": 2, "ctrip_unrated": 3}
BAD = re.compile(r"酒店|宾馆|民宿|咖啡|茶室|酒楼|饭店|餐厅|医院|学校|学院|大学|超市|商场|购物中心|"
                 r"家具|服装城|商贸|建材|停车场|加油站|服务区|售楼|写字楼|银行|派出所|汽车销售|"
                 r"4S店|眼镜城|农贸市场|批发市场|货运|物流|仓库|工厂|总部|基地$")
log = []


def P(*a):
    s = " ".join(str(x) for x in a)
    log.append(s)
    print(s)


def main():
    data = json.load(open(SPOTS, encoding="utf-8"))
    old = data["spots"]
    before = collections.Counter(s.get("level") or "无" for s in old)
    P("原有景点:", len(old), "等级分布:", json.dumps(before, ensure_ascii=False))

    # ---- 车程模型：在现有全部景点上重新拟合（现有值本身就由该模型生成，拟合可还原同一模型）
    xs = [MS.hav_km(MS.ORIGIN[0], MS.ORIGIN[1], s["lon"], s["lat"]) for s in old]
    ys = [s["driveMin"] for s in old]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    a = my - b * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    r2 = 1 - ss_res / ss_tot
    P(f"车程模型: driveMin = {a:.2f} + {b:.4f} * km   R²={r2:.4f}  (n={n})")

    def drive_min(lon, lat):
        return int(round(a + b * MS.hav_km(MS.ORIGIN[0], MS.ORIGIN[1], lon, lat)))

    cand = []

    def add(name, level, city, district, lon, lat, src, conf):
        if not name or lon is None or lat is None:
            return
        if BAD.search(name):
            return
        if not (115 < lon < 124 and 26 < lat < 35):
            return
        fc, fdist = fix_city(city)
        dist = (district or "").strip()
        if fdist:
            dist = fdist
        elif dist and fc and dist.startswith(fc):
            dist = dist[len(fc):].lstrip("市县区")
        cand.append({"name": str(name).strip(), "level": level, "city": fc,
                     "district": dist, "lon": lon, "lat": lat,
                     "src": src, "conf": conf})

    # ---- 官方名录
    if os.path.exists(ROSTERS):
        rz = json.load(open(ROSTERS, encoding="utf-8"))
        for r in rz.get("with_coord", []):
            prov = PROV_OF.get(r.get("city"), "")
            if not prov:
                continue
            add(r["name"], MS.level_of(r["level"]), r.get("city"), r.get("district"),
                r.get("lon"), r.get("lat"), "prov_" + prov, "high")
        P("官方名录候选（含坐标）:", len(cand))
    else:
        P("!! 缺 rosters_v3.json:", ROSTERS)

    # ---- 携程未评级真景区
    if os.path.exists(UNRATED):
        un = json.load(open(UNRATED, encoding="utf-8"))
        for r in un:
            add(r.get("name"), None, r.get("districtName"), "", r.get("lon"), r.get("lat"),
                "ctrip_unrated", "low")
        P("+ 携程未评级候选后:", len(cand))

    # ---- 范围 / 车程过滤
    keep, drop_out, drop_far = [], 0, 0
    for c in cand:
        if not MS.in_region(c["lon"], c["lat"]):
            drop_out += 1
            continue
        c["driveMin"] = drive_min(c["lon"], c["lat"])
        if c["driveMin"] > MS.MAX_MIN:
            drop_far += 1
            continue
        keep.append(c)
    P(f"范围外丢弃 {drop_out}，超 5h 丢弃 {drop_far}，剩 {len(keep)}")

    # ---- 去重（同名 + <15km）；官方优先
    def better(x, y):
        return (SRC_RANK.get(x["src"], 9), LV_RANK.get(x["level"], 5)) < \
               (SRC_RANK.get(y["src"], 9), LV_RANK.get(y["level"], 5))

    old_names = {}
    for s in old:
        old_names.setdefault(MS.norm_name(s["name"]), []).append(s)

    buckets = collections.defaultdict(list)
    for c in keep:
        k = MS.norm_name(c["name"])
        if k:
            buckets[k].append(c)

    merged, upgraded = [], []
    for key, arr in buckets.items():
        groups = []
        for c in sorted(arr, key=lambda z: (SRC_RANK.get(z["src"], 9), LV_RANK.get(z["level"], 5))):
            hit = None
            for g in groups:
                if MS.hav_km(c["lon"], c["lat"], g[0]["lon"], g[0]["lat"]) < 15:
                    hit = g
                    break
            if hit:
                if better(c, hit[0]):
                    hit[0] = c
            else:
                groups.append([c])
        best = [g[0] for g in groups]
        olds = old_names.get(key)
        if olds:
            for c in best:
                near = [s for s in olds
                        if MS.hav_km(c["lon"], c["lat"], s["lon"], s["lat"]) < 15]
                if not near:
                    merged.append(c)
                    continue
                # 命中已有景点 -> 升级等级（官方名录优先），不丢弃
                s = near[0]
                ol = s.get("level")
                nl = c["level"]
                if LV_RANK.get(nl, 5) < LV_RANK.get(ol, 5) and nl:
                    where = s.get("area") or "".join(x for x in [c["city"], c["district"]] if x)
                    s["level"] = nl
                    s["tag"] = f"{nl} 级景区"
                    s["spot"] = f"{s['name']}位于{where}，为 {nl} 级旅游景区。"
                    s["lvConf"] = "high" if c["src"].startswith("prov_") else s.get("lvConf", "medium")
                    if c["src"] not in (s.get("src") or ""):
                        s["src"] = (s.get("src") or "") + "+" + c["src"]
                    upgraded.append((s["name"], ol, nl, c["src"]))
                elif nl is None and ol is None and c["src"].startswith("prov_"):
                    if c["src"] not in (s.get("src") or ""):
                        s["src"] = (s.get("src") or "") + "+" + c["src"]
        else:
            merged.extend(best)
    # ---- 既有景点的城市字段归一（县/县级市 -> 地级市），不改动 area/spot 文案
    fixed_city = 0
    for s in old:
        fc, _ = fix_city(s.get("city"))
        if fc and fc != s.get("city"):
            s["city"] = fc
            fixed_city += 1
    P("既有景点城市归一:", fixed_city)

    P("新增候选:", len(merged), "升级已有景点:", len(upgraded))
    for u in upgraded[:40]:
        P("   UPGRADE", u[0], u[1], "->", u[2], u[3])

    # ---- 生成新记录
    TIER = lambda m: "A" if m <= 90 else "B" if m <= 180 else "C" if m <= 270 else "D"
    used_ids = {s["id"] for s in old}
    new_spots = []
    for c in sorted(merged, key=lambda z: (LV_RANK.get(z["level"], 5), z["driveMin"])):
        base = "s" + hashlib.md5((c["name"] + "%.4f%.4f" % (c["lon"], c["lat"])).encode("utf-8")).hexdigest()[:8]
        sid, k = base, 1
        while sid in used_ids:
            sid = base + str(k)
            k += 1
        used_ids.add(sid)
        lv = c["level"]
        where = "".join(x for x in [c["city"], c["district"]] if x)
        new_spots.append({
            "id": sid, "name": c["name"], "en": "",
            "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
            "city": c["city"] or "未知", "level": lv, "area": where,
            "lvConf": c["conf"] if c["conf"] in ("high", "medium", "low") else "medium",
            "tier": TIER(c["driveMin"]), "driveMin": c["driveMin"],
            "tag": (lv + " 级景区") if lv else "未评级景区",
            "spot": f"{c['name']}位于{where or c['city']}" +
                    (f"，为 {lv} 级旅游景区。" if lv else "，暂未列入 A 级景区名录。"),
            "tips": "开放时间、门票与交通以景区官方公告为准；出行前可在详情页的携程「攻略·景点」链接查看最新攻略。",
            "q": [c["name"]], "src": c["src"],
        })

    if not os.path.exists(BACKUP):
        shutil.copyfile(SPOTS, BACKUP)
        P("已备份 ->", os.path.relpath(BACKUP, ROOT))
    data["spots"] = old + new_spots
    meta = data.setdefault("meta", {})
    meta["merge"] = {
        "generatedBy": "build/merge_expanded.py",
        "added": len(new_spots),
        "upgraded": len(upgraded),
        "total": len(data["spots"]),
        "driveModel": {"a": round(a, 3), "b": round(b, 4), "r2": round(r2, 4), "n": n},
        "sources": sorted({c["src"] for c in merged}),
        "note": "3A/2A/1A 来自政府官方 A 级景区名录（prov_*）；未评级来自携程全量池筛选；等级与坐标以来源为准。",
    }
    with open(SPOTS, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    after = collections.Counter(s.get("level") or "无" for s in data["spots"])
    P("新增按等级:", json.dumps(collections.Counter(s.get("level") or "无" for s in new_spots), ensure_ascii=False))
    P("新增按来源:", json.dumps(collections.Counter(s["src"] for s in new_spots), ensure_ascii=False))
    P("新增按城市:", json.dumps(dict(collections.Counter(s["city"] for s in new_spots).most_common()), ensure_ascii=False))
    P("等级分布 前:", json.dumps(before, ensure_ascii=False))
    P("等级分布 后:", json.dumps(after, ensure_ascii=False))
    P("spots.json 现有:", len(data["spots"]))
    open(REPORT, "w", encoding="utf-8").write("\n".join(log))


if __name__ == "__main__":
    import re  # noqa
    main()
