"""生成「公路名称标注」资产（只读本地缓存的矢量瓦片，不联网）。

  regions/sh/assets/road_labels.json  ← OpenFreeMap 矢量瓦片（z10）transportation_name 层

用途：卫星模式底图上没有路名，导航时看不出这是哪条高速 / 国道。这里把
transportation_name 层里的编号（ref，如 G2 / G60）与路名（name:zh）抽出来，
沿折线按固定间距打标注点，运行时只在「卫星模式 + 公路网图层开」时画在画布上。

用法：python build\\make_road_labels.py
"""
import json
import math
import os
import re
import sys

B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "regions", "sh", "assets")
CACHE_MVT = os.path.join(B, "cache", "mvt")

ROAD_CLASSES = ["secondary", "primary", "trunk", "motorway"]   # 顺序 = 优先级（后者优先占位）
SPACING = 0.32          # 沿同一条路每隔多少度打一个标注点
MIN_RUN = 0.12          # 折线短于这个长度（度）不打点
SAME_MIN = 0.55         # 同名标注之间的最小间距（度）
ANY_MIN = 0.14          # 任意两个标注之间的最小间距（度）
MAX_ITEMS = 4000

REF_RE = re.compile(r"^[A-Z]{1,2}\d{1,4}$")      # G2 / G60 / S20 / G1503

sys.path.insert(0, B)
import mvt  # noqa: E402


def log(*a):
    print(*a, flush=True)


def pick_text(tags):
    """优先用公路编号（G2 / G60 / S20），没有编号再用中文路名。"""
    ref = (tags.get("ref") or "").strip()
    refs = [r.strip() for r in ref.split(";") if r.strip()]     # 共线段会带多个编号，只取第一个
    for r in refs:
        if REF_RE.match(r):
            return r
    for k in ("name:zh", "name:zh-Hans", "name", "name_int"):
        v = (tags.get(k) or "").strip()
        if v:
            return v
    return refs[0] if refs else None


def clip_runs(pts, bbox):
    lon0, lat0, lon1, lat1 = bbox
    runs, cur = [], []
    for p in pts:
        if lon0 <= p[0] <= lon1 and lat0 <= p[1] <= lat1:
            cur.append(p)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def anchors_on(run, spacing, min_run):
    """沿折线按弧长等距取点；返回 [(lon, lat, 距起点弧长)]。"""
    seg = []
    total = 0.0
    for i in range(1, len(run)):
        d = math.hypot(run[i][0] - run[i - 1][0], run[i][1] - run[i - 1][1])
        seg.append(d)
        total += d
    if total < min_run:
        return []
    out = []
    k = 0
    target = spacing / 2.0
    acc = 0.0
    for i, d in enumerate(seg):
        while target <= acc + d and d > 0:
            t = (target - acc) / d
            lon = run[i][0] + (run[i + 1][0] - run[i][0]) * t
            lat = run[i][1] + (run[i + 1][1] - run[i][1]) * t
            out.append((lon, lat, target))
            target += spacing
        acc += d
    return out


def main():
    atlas = json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))
    z = atlas["z"]
    bb = atlas["bbox"]
    bbox = (bb["lon_min"], bb["lat_min"], bb["lon_max"], bb["lat_max"])
    xs = range(atlas["x_min"], atlas["x_max"] + 1)
    ys = range(atlas["y_min"], atlas["y_max"] + 1)

    cand = []                      # (cls, text, lon, lat)
    nfeat = 0
    for x in xs:
        for y in ys:
            p = os.path.join(CACHE_MVT, "%d_%d_%d.pbf" % (z, x, y))
            if not os.path.exists(p):
                continue
            with open(p, "rb") as f:
                lay = mvt.decode_tile(f.read()).get("transportation_name")
            if not lay:
                continue
            ext = lay["extent"]
            for f in lay["features"]:
                if f["type"] != mvt.LINESTRING:
                    continue
                t = f["tags"]
                cls = t.get("class")
                if cls not in ROAD_CLASSES:
                    continue
                if t.get("subclass") == "junction":      # 互通立交名，不是路名
                    continue
                text = pick_text(t)
                if not text:
                    continue
                nfeat += 1
                for part in f["parts"]:
                    if len(part) < 2:
                        continue
                    ll = [mvt.tile_xy_to_lonlat(z, x, y, px, py, ext) for px, py in part]
                    for run in clip_runs(ll, bbox):
                        for lon, lat, _ in anchors_on(run, SPACING, MIN_RUN):
                            cand.append((cls, text, lon, lat))
    log("候选标注点 %d（来自 %d 个要素）" % (len(cand), nfeat))

    # 贪心去重：高速 > 国道 > 省道 > 县道；同类按文字排序保证可复现
    accepted = []
    for cls in reversed(ROAD_CLASSES):
        rows = sorted([c for c in cand if c[0] == cls], key=lambda c: (c[1], round(c[2], 4), round(c[3], 4)))
        for _, text, lon, lat in rows:
            ok = True
            for a in accepted:
                d = math.hypot(a[2] - lon, a[3] - lat)
                if d < ANY_MIN or (a[1] == text and d < SAME_MIN):
                    ok = False
                    break
            if ok:
                accepted.append((cls, text, lon, lat))
                if len(accepted) >= MAX_ITEMS:
                    break
        if len(accepted) >= MAX_ITEMS:
            break

    items = [[ROAD_CLASSES.index(c), round(lon, 4), round(lat, 4), text] for c, text, lon, lat in accepted]
    cnt = {}
    for c, _, _, _ in accepted:
        cnt[c] = cnt.get(c, 0) + 1
    out = {
        "meta": {
            "source": "OpenFreeMap 矢量瓦片（OpenMapTiles transportation_name 层，z%d）" % z,
            "classes": ROAD_CLASSES,
            "spacing_deg": SPACING,
            "same_min_deg": SAME_MIN,
            "any_min_deg": ANY_MIN,
            "counts": cnt,
        },
        "items": items,
    }
    p = os.path.join(A, "road_labels.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    log("road_labels.json  %.1f KB  共 %d 条  %s" % (os.path.getsize(p) / 1024.0, len(items), cnt))
    log("例：%s" % " / ".join(sorted({i[3] for i in items})[:25]))


if __name__ == "__main__":
    main()
