# -*- coding: utf-8 -*-
"""N22：港澳台详细外轮廓（替换 DataV 省级简化边界）。

背景：`admin_region.json` 的省级边界来自 DataV `areas_v3/bound/100000_full.json`，
港澳台三地在此文件里被大幅简化（香港仅 3 环 59 点，北界沿 22.47–22.56°N 拉成近似直线，
推近后「顶部平齐」；澳门仅 1 环 6 点；台湾主岛 67 点）。
本脚本用更细的数据重建三地外环，写回 `regions/cn/assets/admin_region.json`：

  * 香港 810000：DataV 区级边界 `810000_full.json`（18 区）shapely union → 137 环（含离岛），
    简化容差 0.0003°（≈30 m），主岛 1600+ 点，北界沿深圳河 / 沙头角真实弯折。
  * 澳门 820000：DataV 区级边界 `820000_full.json`（8 堂区）union → 2 环（澳门半岛 + 氹仔/路环），
    简化容差 0.0002°。
  * 台湾 710000：DataV 无区级边界（710000_full 404），改用 N18 的 z11 局部底图
    `tw_detail.json`（2048×2845，无路无字）按水色判据提取海岸线（墨卡托反算回经纬度），
    替换主岛与澎湖各岛；钓鱼岛 / 赤尾屿 / 兰屿 / 绿岛 / 小琉球等底图外小岛保留原 DataV 环。

用法：
    python -X utf8 build_cn/make_cn_admin_detail.py            # 改写 admin_region.json
    python -X utf8 build_cn/make_cn_admin_detail.py --check    # 只打印对比，不写盘
`make_cn_assets.py admin` 生成省级单元后会调用 `refine_units()`，重跑不会漂移。
"""
import base64
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from shapely.geometry import shape
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "admin")

HK_TOL = 0.0003
MO_TOL = 0.0002
HK_MIN_AREA = 1e-7      # 过滤极小礁石环（0.0000001 deg² ≈ 1 千 m²）
TW_MAIN_MIN_PX = 200000
TW_ISLET_MIN_PX = 40
TW_PENGHU_BOX = (119.40, 23.15, 119.78, 23.75)


def log(*a):
    print(*a, flush=True)


def _ring_clean(coords, nd=5):
    out = []
    for x, y in coords:
        p = [round(float(x), nd), round(float(y), nd)]
        if not out or p != out[-1]:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out if len(out) >= 3 else None


def _poly_area(ring):
    s = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def _bbox_of(polys):
    xs = [p[0] for r in polys for p in r]
    ys = [p[1] for r in polys for p in r]
    return [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]


def _centroid_of_largest(polys):
    big = max(polys, key=_poly_area)
    n = len(big)
    sx = sy = sa = 0.0
    for i in range(n):
        x1, y1 = big[i]
        x2, y2 = big[(i + 1) % n]
        cr = x1 * y2 - x2 * y1
        sa += cr
        sx += (x1 + x2) * cr
        sy += (y1 + y2) * cr
    if abs(sa) < 1e-18:
        return [round(sum(p[0] for p in big) / n, 4), round(sum(p[1] for p in big) / n, 4)]
    return [round(sx / (3 * sa), 4), round(sy / (3 * sa), 4)]


def load_district_fc(code):
    p = os.path.join(CACHE, code + "_full.json")
    if not os.path.exists(p):
        raise SystemExit("缺 %s（先下载 https://geo.datav.aliyun.com/areas_v3/bound/%s_full.json）" % (p, code))
    return json.load(open(p, encoding="utf-8"))


def union_districts(code, tol, min_area):
    fc = load_district_fc(code)
    geoms = [shape(f["geometry"]) for f in fc.get("features") or [] if f.get("geometry")]
    u = unary_union(geoms).buffer(0)
    v = u.simplify(tol, preserve_topology=True)
    parts = list(v.geoms) if hasattr(v, "geoms") else [v]
    parts = [p for p in parts if p.geom_type == "Polygon" and not p.is_empty]
    parts.sort(key=lambda p: -p.area)
    polys = []
    for p in parts:
        if p.area < min_area:
            continue
        r = _ring_clean(p.exterior.coords)
        if r:
            polys.append(r)
    return polys


def merc_y(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def inv_merc_y(m):
    return (2 * math.atan(math.exp(m)) - math.pi / 2) * 180 / math.pi


def taiwan_from_detail():
    """从 tw_detail.json（z11 无路无字底图）提取台湾主岛 + 澎湖各岛海岸线。"""
    import cv2
    d = json.load(open(os.path.join(A, "tw_detail.json"), encoding="utf-8"))
    raw = base64.b64decode(d["png"].split(",", 1)[-1])
    im = np.array(Image.open(io.BytesIO(raw)).convert("RGB"))
    H, W = im.shape[:2]
    bb = d["bbox"]
    r = im[..., 0].astype(np.int16)
    b = im[..., 2].astype(np.int16)
    # 与 make_cn_hk_detail.py / 着色器一致的水色判据：WATER=(170,211,223)，b-r=53
    water = ((b - r) > 25).astype(np.uint8)
    land = (1 - water).astype(np.uint8) * 255
    # 河道以 2px 水色线画在陆地上，闭运算把细水线补回陆地，避免主岛被河切开
    land = cv2.morphologyEx(land, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    cnts, _ = cv2.findContours(land, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    def px2ll(x, y):
        lon = bb[0] + x / W * (bb[2] - bb[0])
        m = merc_y(bb[3]) - y / H * (merc_y(bb[3]) - merc_y(bb[1]))
        return lon, inv_merc_y(m)

    main = None
    islets = []
    for c in cnts:
        area = cv2.contourArea(c)
        if area < TW_ISLET_MIN_PX:
            continue
        ap = cv2.approxPolyDP(c, 0.8, True).reshape(-1, 2)
        ring = [px2ll(float(x), float(y)) for x, y in ap]
        if area >= TW_MAIN_MIN_PX:
            if main is None or area > main[0]:
                main = (area, ring)
            continue
        x, y, w, h = cv2.boundingRect(c)
        lon0, lat0 = px2ll(x, y + h)
        lon1, lat1 = px2ll(x + w, y)
        if (TW_PENGHU_BOX[0] <= (lon0 + lon1) / 2 <= TW_PENGHU_BOX[2]
                and TW_PENGHU_BOX[1] <= (lat0 + lat1) / 2 <= TW_PENGHU_BOX[3]):
            islets.append(ring)
    if main is None:
        raise SystemExit("tw_detail 未提取到台湾主岛")
    return main[1], islets


def refine_units(units):
    """就地替换 units 中 810000 / 820000 / 710000 的外环，返回统计信息。"""
    stats = {}
    by_code = {str(u.get("adcode")): u for u in units}

    # ---- 香港 / 澳门：区级边界 union ----
    for code, tol, mina in (("810000", HK_TOL, HK_MIN_AREA), ("820000", MO_TOL, HK_MIN_AREA)):
        u = by_code.get(code)
        if not u:
            continue
        polys = union_districts(code, tol, mina)
        if not polys:
            continue
        stats[code] = {"old_polys": len(u.get("polygons") or []),
                       "old_pts": sum(len(r) for r in (u.get("polygons") or [])),
                       "new_polys": len(polys), "new_pts": sum(len(r) for r in polys)}
        u["polygons"] = polys
        u["bbox"] = _bbox_of(polys)
        u["center"] = _centroid_of_largest(polys)
        u["boundaryNote"] = "DataV 区级边界 union（%s_full.json，tol=%.4f°）" % (code, tol)

    # ---- 台湾：tw_detail 海岸线（主岛 + 澎湖）+ 保留底图外小岛 ----
    u = by_code.get("710000")
    if u:
        old = u.get("polygons") or []
        main, islets = taiwan_from_detail()
        main_r = _ring_clean(main)
        old_main = max(old, key=_poly_area) if old else None
        keep = []
        for r in old:
            bb = _bbox_of([r])
            inside_penghu = (TW_PENGHU_BOX[0] <= bb[0] and bb[2] <= TW_PENGHU_BOX[2]
                             and TW_PENGHU_BOX[1] <= bb[1] and bb[3] <= TW_PENGHU_BOX[3])
            # 旧主岛（最大环）与澎湖各环由底图提取结果替换
            if r is old_main or inside_penghu:
                continue
            keep.append(r)
        polys = [main_r] + [_ring_clean(r) for r in islets if _ring_clean(r)] + keep
        polys.sort(key=lambda r: -_poly_area(r))
        stats["710000"] = {"old_polys": len(old), "old_pts": sum(len(r) for r in old),
                           "new_polys": len(polys), "new_pts": sum(len(r) for r in polys),
                           "islets": len(islets), "kept": len(keep)}
        u["polygons"] = polys
        u["bbox"] = _bbox_of(polys)
        u["center"] = _centroid_of_largest(polys)
        u["boundaryNote"] = "主岛+澎湖：tw_detail z11 底图海岸线提取；外岛保留 DataV 原环"
    return stats


def main():
    check = "--check" in sys.argv
    p = os.path.join(A, "admin_region.json")
    d = json.load(open(p, encoding="utf-8"))
    units = d.get("units") or []
    stats = refine_units(units)
    log("[admin_detail]", json.dumps(stats, ensure_ascii=False))
    if check:
        return
    meta = d.setdefault("meta", {})
    meta["detailRefine"] = {
        "built": "build_cn/make_cn_admin_detail.py",
        "hk": "DataV 810000_full 18 区 union，tol=%.4f°" % HK_TOL,
        "mo": "DataV 820000_full 8 堂区 union，tol=%.4f°" % MO_TOL,
        "tw": "tw_detail z11 底图海岸线提取（主岛+澎湖），外岛保留 DataV",
        "stats": stats,
    }
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    log("[admin_detail] saved %s %.2f KB" % (p, os.path.getsize(p) / 1024))


if __name__ == "__main__":
    main()
