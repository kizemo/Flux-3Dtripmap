# -*- coding: utf-8 -*-
"""N20：香港麦理浩径（MacLehose Trail）徒步路线资产 regions/cn/assets/hk_trails.json

背景：麦理浩径是香港第一条长途远足径（1979 年启用，全长约 100 km，分 10 段，西贡北潭涌 →
屯门），被誉为亚洲十大徒步线路之一，既是景点也是路线。N19 的港澳详细路网只取机动车道
（motorway/trunk/primary/secondary/tertiary/minor），不含步道，因此路线需单独成层。

数据源：OpenStreetMap 远足径关系（route=hiking，10 个分段 relation，nwn 网络），
经 Overpass API（overpass.openstreetmap.fr）抓取并缓存到
build_cn/cache/hk_trails/maclehose_overpass.json（缓存不入库；缺失时本脚本自动重抓）。
© OpenStreetMap contributors，ODbL 1.0。

处理：
  1. 每个分段 relation 的 way 成员按成员顺序拼接（首尾距离 < 0.15 km 判定相接，
     必要时反转），无法相接的另起一条链（chains）；
  2. 每条链 Douglas-Peucker 简化（tol=0.00012° ≈ 13 m），量化到 1e-5（≈1 m）；
  3. 输出 10 段几何 + 官方段名 / 起止点 / 官方里程（合计 100 km）+ 几何里程校核。

产物由 shared/build.py 打成独立懒加载分片 dist/cn/data/trails.js（window.__TRAILS），
壳内注入 window.__TRAILS_META / window.__TRAILS_URL，仅香港视图启用。

用法：python -X utf8 build_cn/make_cn_hk_trails.py [--refetch]
"""
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "hk_trails")
SRC = os.path.join(CACHE, "maclehose_overpass.json")
OUT = os.path.join(A, "hk_trails.json")
OVERPASS = "https://overpass.openstreetmap.fr/api/interpreter"
UA = "Flux3Dtripmap-build/1.0 (OSM ODbL; local)"
TOL = 0.00012
QUANT = 100000
SPOT_ID = "hk-217"

# 分段官方口径（from/to 为通行中文段名，lengthKm 为香港官方公布里程，合计 100.0 km）
SECTIONS = [
    (1, "北潭涌", "浪茄", 10.6),
    (2, "浪茄", "北潭凹", 13.5),
    (3, "北潭凹", "企岭下", 10.2),
    (4, "企岭下", "大老山", 12.7),
    (5, "大老山", "大埔公路", 10.6),
    (6, "大埔公路", "城门水塘", 4.6),
    (7, "城门水塘", "荃锦公路", 6.2),
    (8, "荃锦公路", "屯门", 9.7),
    (9, "屯门", "田夫仔", 6.3),
    (10, "田夫仔", "屯门", 15.6),
]
SEC_META = {no: (fr, to, km) for no, fr, to, km in SECTIONS}


def log(*a):
    print(*a, flush=True)


def hav(lon1, lat1, lon2, lat2):
    r = math.pi / 180.0
    la1, lo1, la2, lo2 = lat1 * r, lon1 * r, lat2 * r, lon2 * r
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def simplify(pts, tol):
    n = len(pts)
    if n < 3:
        return pts
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    t2 = tol * tol
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            if L2 == 0.0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = ((px - ax) * dx + (py - ay) * dy) / L2
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                d = (px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2
            if d > best:
                best, bi = d, i
        if best > t2:
            keep[bi] = True
            stack.append((a, bi))
            stack.append((bi, b))
    return [p for p, k in zip(pts, keep) if k]


def fetch_overpass():
    """从 Overpass API（overpass.openstreetmap.fr）抓取 10 段 relation 的几何并写缓存。"""
    os.makedirs(CACHE, exist_ok=True)
    # 先按名称查分段 relation id（nwn 网络，10 段）
    q = '[out:json][timeout:30];rel["route"="hiking"]["name"~"MacLehose",i];out tags;'
    url = OVERPASS + "?data=" + urllib.parse.quote(q)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
    rels = []
    for e in d.get("elements", []):
        nm = e.get("tags", {}).get("name", "")
        for no in range(1, 11):
            if ("第%d段" % no) in nm and "MacLehose" in nm:
                rels.append((no, e["id"]))
    rels.sort()
    if len(rels) != 10:
        raise SystemExit("Overpass 分段 relation 数量异常: %d" % len(rels))
    sections = []
    for no, rid in rels:
        q = "[out:json][timeout:60];rel(%d);out geom;" % rid
        url = OVERPASS + "?data=" + urllib.parse.quote(q)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        for k in range(3):
            try:
                dd = json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8"))
                break
            except Exception as ex:  # noqa: BLE001
                if k == 2:
                    raise
                log("  retry sec", no, ex)
                time.sleep(1.5 * (k + 1))
        e = dd["elements"][0]
        sections.append({"section": no, "relation": rid, "name": e.get("tags", {}).get("name", ""),
                         "tags": e.get("tags", {}), "members": e.get("members", [])})
        log("  fetched sec %d rel %d members %d" % (no, rid, len(sections[-1]["members"])))
    out = {"source": "OpenStreetMap via Overpass API (overpass.openstreetmap.fr), © OSM contributors, ODbL 1.0",
           "fetched": time.strftime("%Y-%m-%d"), "sections": sections}
    json.dump(out, open(SRC, "w", encoding="utf-8"), ensure_ascii=False)
    return out


def stitch(sec):
    ways = [m for m in sec.get("members", []) if m.get("type") == "way" and m.get("geometry")]
    chains, cur = [], None
    for w in ways:
        pts = [(p["lon"], p["lat"]) for p in w["geometry"]]
        if len(pts) < 2:
            continue
        if cur is None:
            cur = list(pts)
            continue
        e = cur[-1]
        ds = hav(e[0], e[1], pts[0][0], pts[0][1])
        de = hav(e[0], e[1], pts[-1][0], pts[-1][1])
        if ds <= de and ds < 0.15:
            cur += pts[1:]
        elif de < 0.15:
            cur += list(reversed(pts))[1:]
        else:
            chains.append(cur)
            cur = list(pts)
    if cur:
        chains.append(cur)
    return chains


def main():
    refetch = "--refetch" in sys.argv
    if refetch or not os.path.exists(SRC):
        data = fetch_overpass()
    else:
        data = json.load(open(SRC, encoding="utf-8"))
    by_no = {}
    for sec in data.get("sections", []):
        by_no[int(sec["section"])] = sec
    if sorted(by_no) != list(range(1, 11)):
        raise SystemExit("缓存分段不全: %s" % sorted(by_no))

    out_sections = []
    geom_total = 0.0
    pts_total = 0
    for no, fr, to, km in SECTIONS:
        sec = by_no[no]
        raw_chains = stitch(sec)
        chains_out = []
        geom_km = 0.0
        for ch in raw_chains:
            if len(ch) < 2:
                continue
            geom_km += sum(hav(a[0], a[1], b[0], b[1]) for a, b in zip(ch, ch[1:]))
            simp = simplify(ch, TOL)
            flat = []
            for lon, lat in simp:
                flat.append(round(lon, 5))
                flat.append(round(lat, 5))
            if len(flat) >= 4:
                chains_out.append(flat)
                pts_total += len(flat) // 2
        geom_total += geom_km
        out_sections.append({
            "no": no, "name": sec.get("name", "麥理浩徑第%d段" % no),
            "nameZh": "麦理浩径第%d段" % no,
            "from": fr, "to": to, "lengthKm": km,
            "geomKm": round(geom_km, 2),
            "chains": chains_out,
        })
        log("sec %2d %-4s→%-4s official %.1f km / geom %.2f km | chains %d pts %d" % (
            no, fr, to, km, geom_km, len(chains_out), sum(len(c) // 2 for c in chains_out)))

    official_total = round(sum(s[3] for s in SECTIONS), 1)
    trail = {
        "id": "maclehose", "name": "麦理浩径", "nameEn": "MacLehose Trail",
        "nameZhHant": "麥理浩徑", "prov": "xianggang", "spotId": SPOT_ID,
        "lengthKm": official_total, "sections": out_sections,
    }
    doc = {
        "meta": {
            "generatedBy": "build_cn/make_cn_hk_trails.py",
            "source": "OpenStreetMap 远足径关系（route=hiking，10 段，Overpass API overpass.openstreetmap.fr）· © OpenStreetMap contributors, ODbL 1.0",
            "fetched": data.get("fetched", ""),
            "quant": QUANT, "tol": TOL,
            "count": 1, "lengthKm": official_total, "geomKm": round(geom_total, 2),
            "sections": 10, "points": pts_total,
            "trails": [{"id": "maclehose", "name": "麦理浩径", "nameEn": "MacLehose Trail",
                        "prov": "xianggang", "spotId": SPOT_ID, "lengthKm": official_total,
                        "sections": 10, "points": pts_total}],
        },
        "trails": [trail],
    }
    json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    log("DONE: %s %.1f KB | sections %d | points %d | official %.1f km / geom %.2f km" % (
        OUT, os.path.getsize(OUT) / 1024.0, len(out_sections), pts_total, official_total, geom_total))


if __name__ == "__main__":
    main()
