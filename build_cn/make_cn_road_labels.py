# -*- coding: utf-8 -*-
"""N12：全国公路名称标注资产 regions/cn/assets/road_labels.json

数据源：OpenFreeMap 矢量瓦片（OpenMapTiles transportation_name 层），本地缓存
  build_cn/cache/mvt6/*.pbf   -> motorway 高速名（z6 起出现，覆盖全国主干）
  build_cn/cache/mvt8/*.pbf   -> trunk 国道名（z8 起出现，z6/z7 无 trunk 名）
瓦片由 N7/N8/N11 生成器已抓取，本脚本只读缓存、不联网。

输出格式与 build/make_road_labels.py（单省版）完全一致：
  {meta:{source,classes,spacing_deg,same_min_deg,any_min_deg,counts}, items:[[clsIdx,lon,lat,text],...]}
  classes = ["trunk","motorway"]（后缀与单省一致，runtime 零改动）。

与单省版的差异（全国概览级）：
  · 按省级行政区多边形严格裁剪，排除邻国路名（瓦片包络含印度/俄罗斯/东南亚高速）。
  · 等级间距放大（motorway 0.9° / trunk 0.75°），同名最小间距 2.0°，任意 0.35°，
    控制全国标注条数在数千量级（单省 spacing 0.32° 直接外推会到 2 万+ 条）。
  · 文本优先中文路名（name:zh / name），无中文名再用编号 ref（G2 / G60）。

用法：python -X utf8 build_cn\\make_cn_road_labels.py [--offline]
"""
import json
import math
import os
import re
import sys
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")

# 等级顺序 = 优先级（后者优先占位，与单省版 ROAD_CLASSES 后缀一致）
ROAD_CLASSES = ["trunk", "motorway"]
# 每级沿折线打点间距（度）：全国概览级比单省 0.32° 稀疏
SPACING = {"motorway": 0.90, "trunk": 0.75}
MIN_RUN = {"motorway": 0.30, "trunk": 0.24}
SAME_MIN = 2.0          # 同名标注最小间距（度）
ANY_MIN = 0.35          # 任意两标注最小间距（度）
MAX_ITEMS = 5000

REF_RE = re.compile(r"^[A-Z]{1,2}\d{1,4}[A-Z]?$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402


def log(*a):
    print(*a, flush=True)


def pick_text(tags):
    """优先中文路名（连霍高速 / 大卢线），无中文名再用编号（G2 / G60）。"""
    for k in ("name:zh", "name:zh-Hans", "name"):
        v = (tags.get(k) or "").strip()
        if v and CJK_RE.search(v):
            return v
    ref = (tags.get("ref") or "").strip()
    for r in [x.strip() for x in ref.split(";") if x.strip()]:
        if REF_RE.match(r):
            return r
    for k in ("name:zh", "name:zh-Hans", "name", "name_int"):
        v = (tags.get(k) or "").strip()
        if v and len(v) <= 28:
            return v
    return None


def load_china_polygons():
    """从 admin_region.json 读省级行政区多边形（rings 列表）+ 每单元 bbox 粗筛。"""
    adm = json.load(open(os.path.join(A, "admin_region.json"), encoding="utf-8"))
    units = adm.get("units") if isinstance(adm, dict) else adm
    cells = []
    for u in units:
        polys = u.get("polygons") or []
        if not polys:
            continue
        rings = []
        for ring in polys:
            pts = [(float(p[0]), float(p[1])) for p in ring if len(p) >= 2]
            if len(pts) >= 3:
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                rings.append((pts, min(xs), min(ys), max(xs), max(ys)))
        if rings:
            cells.append((rings, u.get("name", "")))
    return cells


def in_china(lon, lat, cells):
    """点是否在任一省级多边形内（奇偶规则；先 bbox 粗筛）。"""
    for rings, _ in cells:
        for pts, x0, y0, x1, y1 in rings:
            if not (x0 <= lon <= x1 and y0 <= lat <= y1):
                continue
            inside = False
            j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]
                xj, yj = pts[j]
                if (yi > lat) != (yj > lat):
                    xin = xi + (lat - yi) * (xj - xi) / (yj - yi)
                    if lon < xin:
                        inside = not inside
                j = i
            if inside:
                return True
    return False


def anchors_on(run, spacing, min_run):
    """沿折线按弧长等距取点；返回 [(lon, lat)]。"""
    seg = []
    total = 0.0
    for i in range(1, len(run)):
        d = math.hypot(run[i][0] - run[i - 1][0], run[i][1] - run[i - 1][1])
        seg.append(d)
        total += d
    if total < min_run:
        return []
    out = []
    target = spacing / 2.0
    acc = 0.0
    for i, d in enumerate(seg):
        while target <= acc + d and d > 0:
            t = (target - acc) / d
            out.append((run[i][0] + (run[i + 1][0] - run[i][0]) * t,
                        run[i][1] + (run[i + 1][1] - run[i][1]) * t))
            target += spacing
        acc += d
    return out


def tile_names(z, cls, cells):
    """读某 zoom 的本地瓦片缓存，返回 [(cls, text, lon, lat)]。"""
    cache = os.path.join(HERE, "cache", "mvt%d" % z)
    files = sorted(glob.glob(os.path.join(cache, "*.pbf")))
    cand = []
    nfeat = nskip = 0
    for f in files:
        base = os.path.basename(f).split(".")[0]
        parts = base.split("_")
        if len(parts) != 3:
            continue
        _, xs, ys = parts
        x, y = int(xs), int(ys)
        lay = mvt.decode_tile(open(f, "rb").read()).get("transportation_name")
        if not lay:
            continue
        ext = lay["extent"]
        for ft in lay["features"]:
            if ft["type"] != mvt.LINESTRING or ft["tags"].get("class") != cls:
                continue
            if ft["tags"].get("subclass") == "junction":
                continue
            text = pick_text(ft["tags"])
            if not text:
                continue
            nfeat += 1
            for part in ft["parts"]:
                if len(part) < 2:
                    continue
                ll = [mvt.tile_xy_to_lonlat(z, x, y, px, py, ext) for px, py in part]
                for lon, lat in anchors_on(ll, SPACING[cls], MIN_RUN[cls]):
                    if in_china(lon, lat, cells):
                        cand.append((cls, text, lon, lat))
                    else:
                        nskip += 1
    log("  z%d %s: 瓦片 %d / 要素 %d / 境内锚点 %d / 境外剔除 %d" % (
        z, cls, len(files), nfeat, len(cand), nskip))
    return cand


def main():
    cells = load_china_polygons()
    log("省级多边形 %d 个单元" % len(cells))
    cand = []
    cand += tile_names(6, "motorway", cells)
    cand += tile_names(8, "trunk", cells)
    log("候选标注点 %d" % len(cand))

    # 贪心去重：高速优先，同类按文字排序保证可复现
    accepted = []
    for cls in reversed(ROAD_CLASSES):
        rows = sorted([c for c in cand if c[0] == cls],
                      key=lambda c: (c[1], round(c[2], 4), round(c[3], 4)))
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

    items = [[ROAD_CLASSES.index(c), round(lon, 4), round(lat, 4), text]
             for c, text, lon, lat in accepted]
    cnt = {}
    uniq = set()
    for c, t, _, _ in accepted:
        cnt[c] = cnt.get(c, 0) + 1
        uniq.add(t)
    out = {
        "meta": {
            "source": "OpenFreeMap 矢量瓦片（OpenMapTiles transportation_name 层，z6 高速 / z8 国道，© OpenStreetMap contributors，ODbL-1.0）",
            "classes": ROAD_CLASSES,
            "spacing_deg": SPACING,
            "same_min_deg": SAME_MIN,
            "any_min_deg": ANY_MIN,
            "counts": cnt,
            "unique_names": len(uniq),
        },
        "items": items,
    }
    p = os.path.join(A, "road_labels.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    log("road_labels.json  %.1f KB  共 %d 条  %s  唯一名 %d" % (
        os.path.getsize(p) / 1024.0, len(items), cnt, len(uniq)))
    log("例：%s" % " / ".join(sorted(uniq)[:30]))


if __name__ == "__main__":
    main()
