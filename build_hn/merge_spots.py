# -*- coding: utf-8 -*-
"""把公开/官方 A 级景区名录并入 data/spots.json（只增不删：原有 76 个手写景点原样保留）。

数据源（都在 build/cache/attractions/）：
  roam_attractions.json   siya-xing-hu/roam，3045 条，GCJ-02，level 数字 1-5
  atlas_spots-4a.json     china-scenic-atlas，1142 条 4A，GCJ-02
  prov_*.json             子代理整理的官方名录（江苏/浙江/安徽），WGS84，缺文件自动跳过

处理：GCJ-02→WGS84 → 落在 5 小时范围多边形内 → 车程模型估算 driveMin（≤300 分钟才留）
      → 归一化名称去重（与已有 76 个、以及彼此之间）→ 生成 id/文案 → 写回 spots.json
原有 spots.json 先备份为 data/spots.backup-merge.json。
"""
import hashlib
import json
import math
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
C = os.path.join(ROOT, "build", "cache", "attractions")
SPOTS = os.path.join(ROOT, "data", "spots.json")
BACKUP = os.path.join(ROOT, "data", "spots.backup-merge.json")
ORIGIN = (121.4737, 31.2304)          # 上海市中心（人民广场），与 spots.json meta 一致
MAX_MIN = 300                         # 5 小时
PROV_OK = ("上海", "江苏", "浙江", "安徽")

# ---------- GCJ-02 → WGS84 ----------
A_AXIS = 6378245.0
EE = 0.00669342162296594323


def _tl(x, y):
    r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    r += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return r


def _tg(x, y):
    r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    r += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return r


def gcj2wgs(lng, lat):
    dlat = _tl(lng - 105.0, lat - 35.0)
    dlng = _tg(lng - 105.0, lat - 35.0)
    rad = lat / 180.0 * math.pi
    magic = math.sin(rad)
    magic = 1 - EE * magic * magic
    sq = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A_AXIS * (1 - EE)) / (magic * sq) * math.pi)
    dlng = (dlng * 180.0) / (A_AXIS / sq * math.cos(rad) * math.pi)
    return lng - dlng, lat - dlat


def hav_km(lon1, lat1, lon2, lat2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


# ---------- 范围多边形 ----------
REG = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))


def rings_of(u):
    out = []
    for poly in (u.get("polygons") or []):
        r = poly
        while r and isinstance(r[0], list) and r[0] and isinstance(r[0][0], list):
            r = r[0]
        if r and isinstance(r[0], (int, float)):
            r = [r]
        out.append(r)
    return out


RINGS = [ring for u in REG["units"] for ring in rings_of(u)]


def in_ring(x, y, ring):
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y1 > y) != (y2 > y):
            if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def in_region(lon, lat):
    for ring in RINGS:
        if in_ring(lon, lat, ring):
            return True
    return False


# ---------- 名称归一 ----------
SUFFIX = ("国家级旅游度假区", "国家森林公园", "国家湿地公园", "旅游度假区", "旅游景区", "旅游区",
          "风景名胜区", "风景区", "景区", "度假区", "国家公园", "地质公园", "生态旅游区", "文化园")


def norm_name(s):
    s = re.sub(r"[\s·・\-—()（）《》\"'“”‘’、，,。.．/\\]+", "", s or "")
    for suf in SUFFIX:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            s = s[: -len(suf)]
            break
    return s


def city_of(s):
    s = (s or "").strip()
    for suf in ("市", "地区", "自治州"):
        if s.endswith(suf) and len(s) > 2:
            s = s[: -len(suf)]
            break
    return s


def level_of(v):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip().upper().replace("级", "").replace("A", "")
    try:
        n = int(float(v))
    except Exception:
        return None
    return {5: "5A", 4: "4A", 3: "3A", 2: "2A", 1: "1A"}.get(n)


def main():
    data = json.load(open(SPOTS, encoding="utf-8"))
    old = data["spots"]
    print("原有景点:", len(old))

    # 车程模型：用现有 76 个手写景点拟合 driveMin = a + b * 直线距离(km)
    xs = [hav_km(ORIGIN[0], ORIGIN[1], s["lon"], s["lat"]) for s in old]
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
    print(f"车程模型: driveMin = {a:.2f} + {b:.4f} * km   R²={r2:.4f}  (n={n})")

    def drive_min(lon, lat):
        return int(round(a + b * hav_km(ORIGIN[0], ORIGIN[1], lon, lat)))

    # ---------- 载入候选 ----------
    cand = []          # dict(name, level, city, district, lon, lat, src, conf)

    def add(name, level, city, district, lon, lat, src, conf, gcj):
        if not name or lon is None or lat is None:
            return
        if gcj:
            lon, lat = gcj2wgs(lon, lat)
        if not (115 < lon < 124 and 26 < lat < 35):
            return
        cand.append({"name": name.strip(), "level": level, "city": city_of(city),
                     "district": (district or "").strip(), "lon": lon, "lat": lat,
                     "src": src, "conf": conf})

    roam_p = os.path.join(C, "roam_attractions.json")
    if os.path.exists(roam_p):
        roam = json.load(open(roam_p, encoding="utf-8"))
        rows = roam if isinstance(roam, list) else (roam.get("items") or roam.get("data") or [])
        print("roam 条目:", len(rows))
        for r in rows:
            prov = str(r.get("province") or "")
            if not any(p in prov for p in PROV_OK):
                continue
            city, dist = r.get("city"), r.get("district")
            if "上海" in prov:                      # roam 把上海各区写在 city 字段里
                dist = dist or city
                city = "上海"
            add(r.get("name"), level_of(r.get("level")), city, dist,
                r.get("lng"), r.get("lat"), "roam", "medium", True)
        # 抽样核对等级映射（5 应当是 5A）
        samp = [c for c in cand if c["src"] == "roam" and c["level"] == "5A"][:6]
        print("  roam 5A 抽样:", [c["name"] for c in samp])

    at_p = os.path.join(C, "atlas_spots-4a.json")
    if os.path.exists(at_p):
        at = json.load(open(at_p, encoding="utf-8"))
        rows = at if isinstance(at, list) else (at.get("items") or at.get("data") or [])
        print("atlas 4A 条目:", len(rows))
        for r in rows:
            prov = str(r.get("province") or "")
            if not any(p in prov for p in PROV_OK):
                continue
            city = "上海" if "上海" in prov else r.get("city")
            add(r.get("name"), level_of(r.get("level")) or "4A", city, "",
                r.get("lng"), r.get("lat"), "atlas", "high" if r.get("official") else "medium", True)

    for fn in sorted(os.listdir(C)):
        if not (fn.startswith("prov_") and fn.endswith(".json")):
            continue
        d = json.load(open(os.path.join(C, fn), encoding="utf-8"))
        rows = d.get("items") or []
        print(fn, "条目:", len(rows))
        for r in rows:
            if r.get("lng") is None or r.get("lat") is None:
                continue
            add(r.get("name"), level_of(r.get("level")), r.get("city"), r.get("district"),
                r.get("lng"), r.get("lat"), fn[:-5], r.get("confidence") or "high", False)

    print("候选合计:", len(cand))

    # ---------- 范围 / 车程过滤 ----------
    keep = []
    drop_out = drop_far = 0
    for c in cand:
        if not in_region(c["lon"], c["lat"]):
            drop_out += 1
            continue
        c["driveMin"] = drive_min(c["lon"], c["lat"])
        if c["driveMin"] > MAX_MIN:
            drop_far += 1
            continue
        keep.append(c)
    print(f"范围外丢弃 {drop_out}，超 5h 丢弃 {drop_far}，剩 {len(keep)}")

    # ---------- 去重 ----------
    SRC_RANK = {"prov_jiangsu": 0, "prov_zhejiang": 0, "prov_anhui": 0, "atlas": 1, "roam": 2}
    LV_RANK = {"5A": 0, "4A": 1, "3A": 2, "2A": 3, "1A": 4, None: 5}

    def better(x, y):
        kx = (SRC_RANK.get(x["src"], 9), LV_RANK.get(x["level"], 5))
        ky = (SRC_RANK.get(y["src"], 9), LV_RANK.get(y["level"], 5))
        return kx < ky

    old_names = {}
    for s in old:
        old_names.setdefault(norm_name(s["name"]), []).append(s)

    buckets = {}
    for c in keep:
        buckets.setdefault(norm_name(c["name"]), []).append(c)

    merged = []
    dup_old = dup_new = 0
    for key, arr in buckets.items():
        if not key:
            continue
        # 与已有景点同名且相距 <15km ⇒ 视为同一个
        if key in old_names:
            for c in arr:
                if any(hav_km(c["lon"], c["lat"], s["lon"], s["lat"]) < 15 for s in old_names[key]):
                    dup_old += 1
                else:
                    merged.append(c)
            continue
        # 同名候选之间：相距 <15km 的合并，保留最优
        groups = []
        for c in sorted(arr, key=lambda z: (SRC_RANK.get(z["src"], 9), LV_RANK.get(z["level"], 5))):
            hit = None
            for g in groups:
                if hav_km(c["lon"], c["lat"], g[0]["lon"], g[0]["lat"]) < 15:
                    hit = g
                    break
            if hit:
                dup_new += 1
                if better(c, hit[0]):
                    hit[0] = c
            else:
                groups.append([c])
        merged.extend(g[0] for g in groups)
    print(f"与已有景点重复 {dup_old}，候选内部重复 {dup_new}，新增 {len(merged)}")

    # ---------- 生成记录 ----------
    TIER = lambda m: "A" if m <= 90 else "B" if m <= 180 else "C" if m <= 270 else "D"
    used_ids = {s["id"] for s in old}
    new_spots = []
    for c in sorted(merged, key=lambda z: (LV_RANK.get(z["level"], 5), z["driveMin"])):
        base = "s" + hashlib.md5((c["name"] + "%.4f%.4f" % (c["lon"], c["lat"])).encode("utf-8")).hexdigest()[:8]
        sid = base
        k = 1
        while sid in used_ids:
            sid = base + str(k)
            k += 1
        used_ids.add(sid)
        lv = c["level"]
        where = "".join(x for x in [c["city"], c["district"]] if x)
        new_spots.append({
            "id": sid,
            "name": c["name"],
            "en": "",
            "lat": round(c["lat"], 5),
            "lon": round(c["lon"], 5),
            "city": c["city"] or "未知",
            "level": lv,
            "area": where,
            "lvConf": c["conf"] if c["conf"] in ("high", "medium", "low") else "medium",
            "tier": TIER(c["driveMin"]),
            "driveMin": c["driveMin"],
            "tag": (lv + " 级景区") if lv else "未评级景区",
            "spot": f"{c['name']}位于{where or c['city']}" + (f"，为 {lv} 级旅游景区。" if lv else "，暂未列入 A 级景区名录。"),
            "tips": "开放时间、门票与交通以景区官方公告为准；出行前可在详情页的携程「攻略·景点」链接查看最新攻略。",
            "q": [c["name"]],
            "src": c["src"],
        })

    if not os.path.exists(BACKUP):
        shutil.copyfile(SPOTS, BACKUP)
        print("已备份原 spots.json ->", os.path.relpath(BACKUP, ROOT))
    data["spots"] = old + new_spots
    data.setdefault("meta", {})["merge"] = {
        "generatedBy": "build/merge_spots.py",
        "added": len(new_spots),
        "total": len(data["spots"]),
        "driveModel": {"a": round(a, 3), "b": round(b, 4), "r2": round(r2, 4), "n": n},
        "sources": sorted({c["src"] for c in merged}),
        "note": "新增景点为名录批量导入，spot/tips 为模板文案，照片未采集；等级与坐标以来源为准。",
    }
    with open(SPOTS, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    by_lv = {}
    by_src = {}
    by_city = {}
    for s in new_spots:
        by_lv[s["level"] or "无"] = by_lv.get(s["level"] or "无", 0) + 1
        by_src[s["src"]] = by_src.get(s["src"], 0) + 1
        by_city[s["city"]] = by_city.get(s["city"], 0) + 1
    print("新增按等级:", json.dumps(by_lv, ensure_ascii=False))
    print("新增按来源:", json.dumps(by_src, ensure_ascii=False))
    print("新增按城市:", json.dumps(dict(sorted(by_city.items(), key=lambda kv: -kv[1])), ensure_ascii=False))
    print("spots.json 现有:", len(data["spots"]))


if __name__ == "__main__":
    sys.exit(main())
