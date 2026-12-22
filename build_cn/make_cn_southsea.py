# -*- coding: utf-8 -*-
"""N22：南海诸岛 / 九段线矢量数据 `regions/cn/assets/south_sea.json`。

数据来源（均为已缓存的公开数据，不入库）：
  * 九段线：DataV `100000_full.json` 无名要素 `adchar=JD / adcode=100000_JD`
    （MultiPolygon 10 段细长多边形，经纬度 WGS84）；
  * 南海诸岛：`admin_region.json` 海南省单元中纬度 < 17.5° 的 129 个岛礁多边形
    （DataV 把三沙市诸岛并入海南省）；另取广东省单元中东沙群岛环礁（116.75–116.93°E, 20.58–20.78°N）
    与台湾省单元外岛（钓鱼岛 / 赤尾屿 / 兰屿 / 绿岛 / 小琉球）；
  * 注记：公开资料常见位置（西沙 / 中沙 / 南沙 / 东沙群岛、曾母暗沙、黄岩岛、永兴岛、钓鱼岛、赤尾屿）。

运行时由 shared/app.js 在 2D 叠加画布（#geo）上绘制（屏幕空间恒定线宽，不受遮罩 / 底图分辨率影响），
并在全国总览视图右下角绘制「南海诸岛」插图（点击跳到海南 / 南海诸岛视图）。

用法：python -X utf8 build_cn/make_cn_southsea.py
输出：regions/cn/assets/south_sea.json
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "admin")


def ring_area(r):
    s = 0.0
    n = len(r)
    for i in range(n):
        x1, y1 = r[i]
        x2, y2 = r[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def ring_clean(r, nd=4):
    out = []
    for p in r:
        q = [round(float(p[0]), nd), round(float(p[1]), nd)]
        if not out or q != out[-1]:
            out.append(q)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def ring_centroid(r):
    xs = [p[0] for p in r]
    ys = [p[1] for p in r]
    return [round(sum(xs) / len(xs), 4), round(sum(ys) / len(ys), 4)]


# 注记（kind: sea=海域 / group=群岛 / place=岛礁要点）
LABELS = [
    {"name": "南海", "lon": 114.60, "lat": 14.20, "kind": "sea"},
    {"name": "东沙群岛", "lon": 116.72, "lat": 20.70, "kind": "group"},
    {"name": "西沙群岛", "lon": 111.95, "lat": 16.55, "kind": "group"},
    {"name": "中沙群岛", "lon": 114.45, "lat": 15.35, "kind": "group"},
    {"name": "南沙群岛", "lon": 114.00, "lat": 10.20, "kind": "group"},
    {"name": "曾母暗沙", "lon": 112.28, "lat": 3.97, "kind": "place"},
    {"name": "黄岩岛", "lon": 117.76, "lat": 15.15, "kind": "place"},
    {"name": "永兴岛", "lon": 112.34, "lat": 16.83, "kind": "place"},
    {"name": "钓鱼岛", "lon": 123.48, "lat": 25.74, "kind": "place"},
    {"name": "赤尾屿", "lon": 124.56, "lat": 25.92, "kind": "place"},
]

# 岛礁要点（无多边形或底图不可见时用圆点标出）
POINTS = [
    {"name": "曾母暗沙", "lon": 112.28, "lat": 3.97},
    {"name": "黄岩岛", "lon": 117.76, "lat": 15.15},
    {"name": "永兴岛", "lon": 112.34, "lat": 16.83},
    {"name": "钓鱼岛", "lon": 123.48, "lat": 25.74},
    {"name": "赤尾屿", "lon": 124.56, "lat": 25.92},
]


def main():
    adm = json.load(open(os.path.join(A, "admin_region.json"), encoding="utf-8"))
    by = {str(u["adcode"]): u for u in adm["units"]}

    # 九段线（10 段）
    fc = json.load(open(os.path.join(CACHE, "100000_full.json"), encoding="utf-8"))
    dashes = []
    for f in fc.get("features") or []:
        p = f.get("properties") or {}
        if p.get("adchar") != "JD" and p.get("adcode") != "100000_JD":
            continue
        g = f.get("geometry") or {}
        polys = g.get("coordinates") or []
        if g.get("type") == "Polygon":
            polys = [polys]
        for poly in polys:
            r = ring_clean(poly[0], 4)
            if len(r) >= 3:
                dashes.append(r)
    dashes.sort(key=lambda r: -ring_area(r))

    # 岛礁多边形
    islands = []

    def add_ring(r, grp):
        rr = ring_clean(r, 4)
        if len(rr) < 3:
            return
        a = ring_area(rr)
        islands.append({"r": rr, "c": ring_centroid(rr), "a": round(a, 6), "g": grp})

    hn = by.get("460000")
    n_hn = 0
    for r in (hn or {}).get("polygons") or []:
        xs = [p[0] for p in r]; ys = [p[1] for p in r]
        if sum(ys) / len(ys) < 17.5:
            add_ring(r, "hn"); n_hn += 1
    gd = by.get("440000")
    n_ds = 0
    for r in (gd or {}).get("polygons") or []:
        xs = [p[0] for p in r]; ys = [p[1] for p in r]
        if min(xs) >= 116.6 and max(xs) <= 117.05 and min(ys) >= 20.5 and max(ys) <= 20.9:
            add_ring(r, "gd"); n_ds += 1
    tw = by.get("710000")
    n_tw = 0
    old = (tw or {}).get("polygons") or []
    if old:
        main = max(old, key=ring_area)
        for r in old:
            if r is main:
                continue
            xs = [p[0] for p in r]; ys = [p[1] for p in r]
            # 澎湖各岛在主视图 / 台湾 detail 内已有底图与遮罩，不重复画
            if 119.40 <= min(xs) and max(xs) <= 119.78 and 23.15 <= min(ys) and max(ys) <= 23.75:
                continue
            add_ring(r, "tw"); n_tw += 1
    islands.sort(key=lambda x: -x["a"])

    out = {
        "meta": {
            "built": "build_cn/make_cn_southsea.py",
            "source": "九段线 DataV 100000_full (100000_JD)；岛礁 DataV 海南省 / 广东省东沙 / 台湾省外岛多边形",
            "dashes": len(dashes), "islands": len(islands),
            "islandGroups": {"hn": n_hn, "gd": n_ds, "tw": n_tw},
            "note": "坐标系 WGS84；南海诸岛 / 九段线在 2D 叠加画布按屏幕空间绘制，全国视图右下角另有插图",
        },
        "dashes": dashes,
        "islands": islands,
        "points": POINTS,
        "labels": LABELS,
    }
    p = os.path.join(A, "south_sea.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("[southsea] dashes=%d islands=%d (hn %d / gd %d / tw %d) labels=%d size=%.1f KB" % (
        len(dashes), len(islands), n_hn, n_ds, n_tw, len(LABELS), os.path.getsize(p) / 1024))


if __name__ == "__main__":
    main()
