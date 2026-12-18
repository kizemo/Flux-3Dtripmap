"""r91 需求 4：按行政区（县）统计现有景点覆盖，定位缺口。"""
import json
import math
import os
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "build", "cache", "admin")
OUT = []


def p(*a):
    s = " ".join(str(x) for x in a)
    OUT.append(s)
    print(s)


# ---------- 行政区 GeoJSON ----------
files = sorted(os.listdir(C))
p("admin 缓存文件:", [f for f in files if f.endswith(".json")])

def load(fn):
    return json.load(open(os.path.join(C, fn), encoding="utf-8"))


def features_of(gj):
    if isinstance(gj, dict) and gj.get("type") == "FeatureCollection":
        return gj.get("features") or []
    if isinstance(gj, dict) and "features" in gj:
        return gj["features"]
    if isinstance(gj, list):
        return gj
    return []


def ring_of(feat):
    g = feat.get("geometry") or {}
    polys = g.get("coordinates") or []
    out = []
    for poly in polys:
        if poly and isinstance(poly[0], list) and poly[0] and isinstance(poly[0][0], list):
            out.append(poly[0])          # Polygon
        elif poly and isinstance(poly[0], (int, float)):
            out.append(poly)             # single ring
    return out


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


# 收集所有县级多边形（名称 → rings）
counties = {}
for fn in files:
    if not fn.endswith(".json"):
        continue
    gj = load(fn)
    for feat in features_of(gj):
        pr = feat.get("properties") or {}
        nm = pr.get("name") or pr.get("NAME") or pr.get("fullname")
        ad = pr.get("adcode") or pr.get("adCode") or ""
        rings = ring_of(feat)
        if nm and rings:
            counties.setdefault((nm, str(ad)), []).extend(rings)
p("解析出的县级要素: %d" % len(counties))

# ---------- 现有景点按县归类 ----------
spots = json.load(open(os.path.join(ROOT, "data", "spots.json"), encoding="utf-8"))["spots"]
pts = [(s["name"], s["lon"], s["lat"], s.get("city")) for s in spots]


def locate(lon, lat):
    for (nm, ad), rings in counties.items():
        for r in rings:
            if in_ring(lon, lat, r):
                return nm, ad
    return None, None


cnt = collections.Counter()
unl = []
for nm, lon, lat, city in pts:
    c, ad = locate(lon, lat)
    if c:
        cnt[c] += 1
    else:
        unl.append((nm, city))
p("归入县级多边形的景点: %d，未归入: %d" % (sum(cnt.values()), len(unl)))
p("未归入样例:", unl[:12])

p("\n== 目标市县现有景点数 ==")
TARGET = ["丽水市", "景宁县", "景宁畲族自治县", "龙泉市", "庆元县", "瑞安市", "台州市",
          "温岭市", "玉环市", "铅山县", "玉山县", "横峰县", "婺源县",
          "合肥市", "庐江县", "定远县", "凤阳县", "盱眙县"]
for t in TARGET:
    p("  %-12s -> 命中名 %s, 景点 %d" % (t, [k for k in counties if t in k[0] or k[0] in t][:3], cnt.get(t, 0)))

p("\n== 全部有名字的县级要素：景点数（少的是缺口）==")
rows = sorted(cnt.items(), key=lambda kv: kv[1])
for nm, n in rows[:40]:
    p("  %-14s %d" % (nm, n))
p("  ... 共 %d 个县" % len(cnt))

with open(os.path.join(ROOT, "build", "_r91_county.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
