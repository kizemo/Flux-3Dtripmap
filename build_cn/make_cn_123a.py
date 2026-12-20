# -*- coding: utf-8 -*-
"""生成全国 3A / 2A / 1A 名录资产（N6）：roam_attractions.json → regions/cn/assets/123a_spots.json

用法：
    python build_cn/make_cn_123a.py

输入（cache 不入库）：
    build_cn/cache/n5/roam_attractions.json   roam 开源景区数据集（siya-xing-hu/roam；各省文旅厅公开名录；
                                              顶层 coordSystem=GCJ-02，coordinateSource.original 为 WGS84 原始坐标）
    regions/cn/spots.json                     既有站点（仅用于生成车程基准口径，不参与去重——去重在 merge_cn_spots.py）

输出：
    regions/cn/assets/123a_spots.json  {meta, spots:[level in 3A/2A/1A，均带坐标]}

口径：
    · level：roam level 3/2/1 → 3A/2A/1A（level 0 含义为「未定级/其他」，level 4/5 已被 N5/N4 覆盖，均不取）。
    · 坐标：优先取 coordinateSource.original（coordSystem=WGS84，OSM 原始点）；否则由顶层 GCJ-02 迭代反算为 WGS84。
    · 城市：roam city 去后缀（市/自治州/地区/盟/州等）；空值回退省简称。上海沿用全国图历史特例代码 sh。
    · 车程估算同 N4/N5：sh/henan 沿用 N1 基准（人民广场 / 二七广场），其余各省以省会为基准，
      driveMin = max(5, round(haversine_km*1.25/70*60))；tier 由 merge_cn_spots.py 统一重算。
    · 短名去重：同 N5 的 4 轮兜底（省简称 → 城市·name → 原始名 → roam id）。
"""
import io
import json
import os
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "build_cn", "cache", "n5", "roam_attractions.json")
OUT = os.path.join(ROOT, "regions", "cn", "assets", "123a_spots.json")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_cn_5a as M5  # noqa: E402
import make_cn_4a as M4  # noqa: E402

CAPITAL = M5.CAPITAL
FIXED_REF = M5.FIXED_REF
PROV_SHORT = M5.PROV_SHORT
LEVELS = {3: "3A", 2: "2A", 1: "1A"}
EXPECT = {"3A": 775, "2A": 132, "1A": 10}
EXTRA_PROV = {"香港特别行政区": "xianggang", "澳门特别行政区": "aomen", "台湾省": "taiwan"}


def prov_code(full):
    n = (full or "").strip()
    if n in EXTRA_PROV:
        return EXTRA_PROV[n]
    for code, short in PROV_SHORT.items():
        if n.startswith(short):
            return code
    return None


def main():
    t0 = time.time()
    doc = json.load(io.open(SRC, encoding="utf-8"))
    items = [x for x in doc["items"]
             if str(x.get("level")) in ("1", "2", "3")
             and x.get("lng") is not None and x.get("lat") is not None]
    cs = Counter()
    out = []
    for x in items:
        lv = LEVELS[int(x["level"])]
        prov = prov_code(x.get("province"))
        assert prov, "unknown province: %r (%s)" % (x.get("province"), x.get("name"))
        city = M4.city_short(x.get("city") or "") or PROV_SHORT[prov]
        # 坐标：优先 OSM 原始 WGS84，其次 GCJ-02 迭代反算
        src = x.get("coordinateSource") or {}
        orig = src.get("original") or {}
        if str(orig.get("coordSystem") or "").upper() == "WGS84" and orig.get("lng") is not None and orig.get("lat") is not None:
            lon, lat = float(orig["lng"]), float(orig["lat"])
            csrc = "roam_osm"
        else:
            lon, lat = M4.gcj2wgs(float(x["lng"]), float(x["lat"]))
            csrc = "roam_gcj2wgs"
        cs[csrc] += 1
        lon, lat = round(lon, 6), round(lat, 6)
        ref_name, ref_lon, ref_lat = FIXED_REF.get(prov) or (
            "所在省省会（%s）" % CAPITAL[prov][0], CAPITAL[prov][1], CAPITAL[prov][2])
        km = M4.hav(ref_lon, ref_lat, lon, lat)
        drive_min = max(5, int(round(km * 1.25 / 70.0 * 60.0)))
        raw = x["name"]
        name = M4.display_name(raw, prov, city)
        pub = ((x.get("source") or {}).get("publishedAt") or "")[:4]
        out.append({
            "id": "cn%s-%04d" % (lv.lower(), len(out) + 1),
            "name": name,
            "rawName": raw,
            "level": lv,
            "prov": prov,
            "provName": PROV_SHORT[prov],
            "city": city,
            "year": pub,
            "lon": lon,
            "lat": lat,
            "coordSrc": csrc,
            "driveRef": ref_name,
            "driveMin": drive_min,
            "roamId": x.get("id") or "",
            "srcName": (x.get("source") or {}).get("name") or "",
        })

    # 按等级重编号（3A 在前，2A，1A）
    order = {"3A": 0, "2A": 1, "1A": 2}
    out.sort(key=lambda r: (order[r["level"]], r["roamId"], r["rawName"]))
    seq = Counter()
    for r in out:
        seq[r["level"]] += 1
        r["id"] = "cn%s-%04d" % (r["level"].lower(), seq[r["level"]])

    lv_cnt = Counter(r["level"] for r in out)
    assert dict(lv_cnt) == EXPECT, "level counts mismatch: %s" % dict(lv_cnt)

    # 短名去重（先省简称，再 城市·name；仍重名者用原始名，最后用 roamId 兜底）
    for k in range(4):
        dup = {n: v for n, v in Counter(s["name"] for s in out).items() if v > 1}
        if not dup:
            break
        for s in out:
            if s["name"] in dup:
                if k == 0:
                    s["name"] = "%s（%s）" % (s["name"], s["provName"])
                elif k == 1:
                    s["name"] = "%s·%s" % (s["city"], s["name"])
                elif k == 2:
                    s["name"] = s["rawName"].strip()
                else:
                    s["name"] = "%s·%s" % (s["name"], s["roamId"][-6:])
    else:
        remain = {n: v for n, v in Counter(s["name"] for s in out).items() if v > 1}
        if remain:
            raise SystemExit("duplicate display names remain: %s" % remain)

    provs = sorted({r["prov"] for r in out})
    meta = {
        "source": "roam 开源景区数据集（siya-xing-hu/roam；各省文化和旅游厅公开名录）",
        "sourceRepo": "https://github.com/siya-xing-hu/roam",
        "roamGeneratedAt": doc.get("generatedAt"),
        "dataAsOf": (doc.get("generatedAt") or "")[:10],
        "count": len(out),
        "levels": dict(lv_cnt),
        "provinceCount": len(provs),
        "provinces": provs,
        "generatedBy": "build_cn/make_cn_123a.py",
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "coordSources": dict(cs),
        "coordNote": "优先采用 coordinateSource.original（WGS84，OSM 原始点）；缺失时由顶层 GCJ-02 经 gcj2wgs 迭代反算为 WGS84。"
                     "坐标系署名：© OpenStreetMap contributors（ODbL-1.0）。",
        "driveNote": "driveMin 为景点相对所属基准点的估算单程车程：sh/henan 沿用 N1 基准（人民广场/二七广场），其余各省以省会为基准，"
                     "直线距离 ×1.25 / 70km·h⁻¹ 估算；tier 由 merge_cn_spots.py 统一重算。",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "spots": out}, f, ensure_ascii=False, separators=(",", ":"))

    print("[123a] total=%d levels=%s bytes=%d" % (len(out), dict(lv_cnt), os.path.getsize(OUT)))
    print("[123a] coordSources=%s provinces=%d" % (dict(cs), len(provs)))
    print("[123a] byProv=%s" % dict(Counter(r["prov"] for r in out)))
    print("[123a] sample=%s" % [(r["id"], r["name"], r["city"], r["prov"], r["driveMin"]) for r in out[:5]])
    print("[123a] elapsed=%.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
