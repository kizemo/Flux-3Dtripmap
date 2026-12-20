# -*- coding: utf-8 -*-
"""恢复 / 下载「带 A 级等级」的离线景区数据集（2026-12-17 r89）。

背景：r88 清理删掉了 build/cache/attractions/（roam_attractions.json 等），
      导致 3A/2A 名录源丢失。本脚本经 gh-proxy 镜像重新拉取并做「区域增量」体检。

来源：
  siya-xing-hu/roam                public/data/attractions.json   （level 1–5，含 3A/2A/1A）
  AlexanderJ-Carter/china-scenic-atlas  public/data/spots-4a.json、website-5a.json
"""
import collections
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
CACHE = os.path.join(B, "cache", "attractions")
sys.path.insert(0, B)
import merge_spots as M  # noqa: E402  复用 in_region / drive_min / norm_name / hav_km

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
MIRRORS = ["https://gh-proxy.com/", "https://ghproxy.net/", "https://gh-proxy.net/"]
FILES = [
    ("siya-xing-hu/roam", "master", "public/data/attractions.json", "roam_attractions.json"),
    ("siya-xing-hu/roam", "master", "docs/attraction-data-coverage.md", "roam_coverage.md"),
    ("AlexanderJ-Carter/china-scenic-atlas", "main", "public/data/spots-4a.json", "atlas_spots-4a.json"),
    ("AlexanderJ-Carter/china-scenic-atlas", "main", "public/data/website-5a.json", "atlas_website-5a.json"),
]


def fetch(url, timeout=180):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def download(repo, branch, path, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 1000:
        print("  已存在，跳过:", os.path.basename(dst), os.path.getsize(dst), "B")
        return True
    raw_url = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, branch, path)
    for base in [None] + MIRRORS:
        u = (base + raw_url) if base else raw_url
        try:
            b = fetch(u)
            if len(b) < 100:
                raise ValueError("too small %d" % len(b))
            with open(dst, "wb") as f:
                f.write(b)
            print("  OK %s  %d B  <- %s" % (os.path.basename(dst), len(b), u[:70]))
            return True
        except Exception as e:
            print("  FAIL %s <- %s : %s" % (os.path.basename(dst), u[:70], repr(e)[:110]))
    return False


def rows_of(d):
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for k in ("items", "data", "spots", "attractions", "records"):
            if isinstance(d.get(k), list):
                return d[k]
        for v in d.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
    return []


def main():
    os.makedirs(CACHE, exist_ok=True)
    print("[1] 下载数据集", flush=True)
    for repo, br, path, name in FILES:
        download(repo, br, path, os.path.join(CACHE, name))

    print("\n[2] 结构体检", flush=True)
    for fn in sorted(os.listdir(CACHE)):
        p = os.path.join(CACHE, fn)
        if not fn.endswith(".json"):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception as e:
            print("  %s 解析失败 %s" % (fn, e))
            continue
        rows = rows_of(d)
        print("  %-28s %9d B  items=%d" % (fn, os.path.getsize(p), len(rows)))
        if rows and isinstance(rows[0], dict):
            print("      字段:", sorted(rows[0].keys())[:16])
            print("      首条:", json.dumps(rows[0], ensure_ascii=False)[:220])

    print("\n[3] roam 区域增量体检", flush=True)
    rp = os.path.join(CACHE, "roam_attractions.json")
    if not os.path.exists(rp):
        print("  roam 未取到，跳过")
        return
    roam = json.load(open(rp, encoding="utf-8"))
    rows = rows_of(roam)
    prov_cnt = collections.Counter()
    lv_cnt = collections.Counter()
    inreg = []
    for r in rows:
        prov = str(r.get("province") or "")
        city, dist = r.get("city"), r.get("district")
        if "上海" in prov:
            dist = dist or city
            city = "上海"
        if not any(p in prov for p in M.PROV_OK):
            continue
        prov_cnt[prov] += 1
        lv = M.level_of(r.get("level"))
        lv_cnt[lv] += 1
        lon, lat = r.get("lng"), r.get("lat")
        if lon is None or lat is None:
            continue
        lon, lat = M.gcj2wgs(float(lon), float(lat))
        if not M.in_region(lon, lat):
            continue
        inreg.append({"name": r.get("name"), "level": lv, "city": M.city_of(city),
                      "district": dist or "", "lon": lon, "lat": lat,
                      "src": "roam", "gcj": True})
    print("  四省条目: %s" % dict(prov_cnt))
    print("  四省等级: %s" % dict(lv_cnt))
    print("  落在 5h 区域内: %d" % len(inreg))
    print("  区域内存量等级: %s" % dict(collections.Counter(str(x["level"]) for x in inreg)))

    # 与当前 spots.json 比：能新增多少 3A/2A/1A
    doc = json.load(open(os.path.join(ROOT, "regions", "sh", "spots.json"), encoding="utf-8"))
    have = collections.Counter(str(s.get("level")) for s in doc["spots"])
    old_names = collections.defaultdict(list)
    for s in doc["spots"]:
        old_names[M.norm_name(s["name"])].append(s)
    new_by_lv = collections.Counter()
    fresh = []
    for c in inreg:
        key = M.norm_name(c["name"])
        if key and any(M.hav_km(c["lon"], c["lat"], s["lon"], s["lat"]) < 12
                       for s in old_names.get(key, [])):
            continue
        new_by_lv[str(c["level"])] += 1
        fresh.append(c)
    print("  现有等级: %s" % dict(have))
    print("  roam 可新增(按等级): %s" % dict(new_by_lv))
    with open(os.path.join(B, "reports", "roam_region_delta.json"), "w", encoding="utf-8") as f:
        json.dump({"inRegion": len(inreg), "newByLevel": dict(new_by_lv),
                   "fresh": fresh[:2000]}, f, ensure_ascii=False, indent=1)
    print("  → build/reports/roam_region_delta.json")


if __name__ == "__main__":
    main()
