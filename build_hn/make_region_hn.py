"""河南行政边界并集：生成 region.json + mask.png / roadmask.png / mask.json（内陆省，无海域逻辑）

坐标映射与 app.js 完全一致：
  x = ((lon+180)/360 - u0) / (u1 - u0) * N
  y = (0.5 - mercY(lat)/(2π) - v0) / (v1 - v0) * N       mercY = ln(tan(π/4 + lat*π/360))
其中 u0/u1/v0/v1 取自 elev.json 的 lon_left/lon_right/lat_top/lat_bot（均来自 atlas 全幅）。
mask.png：0 = 河南省界内，255 = 界外；roadmask.png 相同（内陆无跨海救援）。
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw

B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(B), "regions", "henan", "assets")
CACHE_ADM = os.path.join(B, "cache", "admin")
ROOT = os.path.dirname(B)


def merc_y(lat):
    return math.log(math.tan(math.pi / 4 + lat * math.pi / 360))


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


def ring_area(r):
    s = 0.0
    for i in range(len(r) - 1):
        s += r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]
    return abs(s) * 0.5


def pip(x, y, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-18) + xi):
            inside = not inside
        j = i
    return inside


def polys_of(feat):
    g = feat.get("geometry") or {}
    if g.get("type") == "Polygon":
        return g["coordinates"]
    if g.get("type") == "MultiPolygon":
        return g["coordinates"]
    return []


def main():
    adm = json.load(open(os.path.join(CACHE_ADM, "410000_full.json"), encoding="utf-8"))
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    lon_left, lon_right = elev["lon_left"], elev["lon_right"]
    lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
    u0 = (lon_left + 180.0) / 360.0
    u1 = (lon_right + 180.0) / 360.0
    v0 = 0.5 - merc_y(lat_top) / (2 * math.pi)
    v1 = 0.5 - merc_y(lat_bot) / (2 * math.pi)

    units = []
    full_rings = []   # (name, ring)
    for f in adm["features"]:
        pr = f["properties"]
        name = pr["name"]
        adcode = str(pr.get("adcode"))
        polys_out = []
        for poly in polys_of(f):
            for ring in poly:
                pts = [(float(p[0]), float(p[1])) for p in ring]
                if len(pts) >= 4 and ring_area(pts) > 1e-5:
                    full_rings.append((name, pts))
            # 每个多边形取外环（DataV 县级/市级一般无内环；有也保留以保真）
            out_poly = []
            for ring in poly:
                pts = [(float(p[0]), float(p[1])) for p in ring]
                if len(pts) < 4:
                    continue
                sp = simplify(pts, 0.0022)
                if len(sp) >= 4:
                    out_poly.append([[round(x, 5), round(y, 5)] for x, y in sp])
            if out_poly:
                polys_out.append(out_poly)
        if polys_out:
            units.append({"name": name, "adcode": adcode, "polygons": polys_out})

    # 全部原始外环用于界内判定
    all_full = []
    for f in adm["features"]:
        pr = f["properties"]
        for poly in polys_of(f):
            exterior = [(float(p[0]), float(p[1])) for p in poly[0]]
            if len(exterior) >= 4:
                all_full.append((pr["name"], exterior))

    def inside(x, y):
        for _, r in all_full:
            if pip(x, y, r):
                return True
        return False

    region = {
        "meta": {
            "source": "阿里云 DataV GeoAtlas 410000_full.json（河南省 18 个地市/济源示范区边界）",
            "method": "河南省行政区划边界并集（含济源），不画边界线，范围外渲染为画布背景色；内陆省，无海域/飞地救援",
            "units": [u["name"] for u in units],
            "unitsCount": len(units),
            "spotsInside": 0, "spotsTotal": 0,
        },
        "units": units,
    }
    with open(os.path.join(A, "admin_region.json"), "w", encoding="utf-8") as f:
        json.dump(region, f, ensure_ascii=False, separators=(",", ":"))

    # 景点界内校验（若 data_hn/spots.json 已生成）
    sp = os.path.join(ROOT, "regions", "henan", "spots.json")
    outside = []
    if os.path.exists(sp):
        spots = json.load(open(sp, encoding="utf-8"))["spots"]
        for s in spots:
            if not inside(s["lon"], s["lat"]):
                outside.append((s["name"], s["city"], s["lon"], s["lat"]))
        region["meta"]["spotsTotal"] = len(spots)
        region["meta"]["spotsInside"] = len(spots) - len(outside)
        with open(os.path.join(A, "admin_region.json"), "w", encoding="utf-8") as f:
            json.dump(region, f, ensure_ascii=False, separators=(",", ":"))
        print(f"[region] spots {len(spots) - len(outside)}/{len(spots)} inside Henan; outside={outside[:10]}", flush=True)
    print(f"[region] units={len(units)} rings={sum(len(u['polygons']) for u in units)} size={os.path.getsize(os.path.join(A, 'region.json'))/1024:.0f}KB", flush=True)

    # 遮罩
    N = 3072
    img = Image.new("L", (N, N), 255)
    dr = ImageDraw.Draw(img)

    def to_px(lon, lat):
        x = ((lon + 180.0) / 360.0 - u0) / (u1 - u0) * N
        y = (0.5 - merc_y(lat) / (2 * math.pi) - v0) / (v1 - v0) * N
        return x, y

    for name, ring in full_rings:
        pts = [to_px(x, y) for x, y in ring]
        if len(pts) >= 3:
            dr.polygon(pts, fill=0)
    # outsideRatio
    px = img.load()
    cnt = 0
    step = 4
    tot = 0
    for yy in range(0, N, step):
        for xx in range(0, N, step):
            tot += 1
            if px[xx, yy] > 127:
                cnt += 1
    outside_ratio = round(cnt / tot, 4)
    img.save(os.path.join(A, "mask.png"), optimize=True)
    img.save(os.path.join(A, "roadmask.png"), optimize=True)
    meta = {"built": "make_region_hn.py", "size": [N, N], "holeFilled": 0,
            "outsideRatio": outside_ratio, "rescuePx": 0,
            "scope": "henan", "bounds": [round(lon_left, 5), round(lat_bot, 5), round(lon_right, 5), round(lat_top, 5)]}
    with open(os.path.join(A, "mask.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    print(f"[mask] saved mask.png/roadmask.png {N}x{N} outsideRatio={outside_ratio}", flush=True)

    # 占位资产（河南版暂无照片/携程 POI/水系圈外重投影；内陆不需要 sea）
    for fn, obj in (("photos.json", {}), ("ctrip.json", {}), ("ctrip_poi.json", {}), ("water_region.json", {"items": []})):
        p = os.path.join(A, fn)
        if not os.path.exists(p):
            with open(p, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    print("REGION_DONE", flush=True)


if __name__ == "__main__":
    main()
