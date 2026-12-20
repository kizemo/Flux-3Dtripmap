# -*- coding: utf-8 -*-
"""推算「上海出发 · 单程 5 小时车程圈」边界多边形。

思路（纯本地，无外部等时圈服务依赖）：
  1. 以人民广场为原点，对 76 个景点计算大圆距离 d(km)、方位角 θ(deg)、车程 t(h)；
  2. 按方位角分箱（±30° 窗口），对「车程 ~ 直线距离」做加权线性回归 t = a*d + b，
     外推到 t = 5h 得到该方位的 5 小时半径 r(θ) = (5 - b) / a；
  3. 无数据方位用环形插值补齐，再做高斯平滑；
  4. 强制所有车程 ≤ 5h 的景点落在边界之内（半径不足则抬高对应方位）；
  5. 输出 regions/sh/assets/isochrone.json：360 个边界点（lon/lat）+ 每方位半径 + 诊断。

输出被 build_html.py 注入为 window.__ISO，由 app.js 生成遮罩纹理与边界带。
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOTS = os.path.join(ROOT, "regions", "sh", "spots.json")
OUT = os.path.join(ROOT, "regions", "sh", "assets", "isochrone.json")

ORIGIN = (121.4737, 31.2304)      # 人民广场（上海市中心，地图「上海市区」视角原点）
R_EARTH = 6371.0088
TARGET_H = 5.0                    # 目标车程（小时）
NAZ = 360                         # 方位角分辨率
WIN = 30.0                        # 分箱半窗（度）
MIN_KM_H = 0.0035                 # 合法斜率下限 h/km（≈285 km/h）
MAX_KM_H = 0.0600                 # 合法斜率上限 h/km（≈17 km/h）
R_MIN, R_MAX = 120.0, 720.0       # 半径合法区间 km


def gc(lon1, lat1, lon2, lat2):
    """返回 (大圆距离 km, 方位角 deg)。"""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    d = 2 * R_EARTH * math.asin(min(1.0, math.sqrt(a)))
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    brg = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    return d, brg


def dest(lon, lat, brg_deg, dist_km):
    """从 (lon,lat) 沿方位角 brg_deg 走 dist_km 后的经纬度。"""
    p = math.radians(lat)
    l = math.radians(lon)
    t = math.radians(brg_deg)
    dr = dist_km / R_EARTH
    p2 = math.asin(math.sin(p) * math.cos(dr) + math.cos(p) * math.sin(dr) * math.cos(t))
    l2 = l + math.atan2(math.sin(t) * math.sin(dr) * math.cos(p),
                         math.cos(dr) - math.sin(p) * math.sin(p2))
    lon2 = ((math.degrees(l2) + 180.0) % 360.0) - 180.0
    return lon2, math.degrees(p2)


def ang_diff(a, b):
    return (a - b + 540.0) % 360.0 - 180.0


def wls(xs, ys, ws):
    sw = sum(ws)
    mx = sum(w * x for w, x in zip(ws, xs)) / sw
    my = sum(w * y for w, y in zip(ws, ys)) / sw
    num = sum(w * (x - mx) * (y - my) for w, x, y in zip(ws, xs, ys))
    den = sum(w * (x - mx) ** 2 for w, x in zip(ws, xs))
    if den < 1e-9:
        return 0.0, my
    a = num / den
    return a, my - a * mx


def smooth_circle(r, sigma_deg, passes=2):
    """环形高斯平滑。"""
    n = len(r)
    half = max(1, int(round(sigma_deg * 3)))
    ker = []
    for i in range(-half, half + 1):
        ker.append(math.exp(-(i / sigma_deg) ** 2 / 2.0))
    s = sum(ker)
    ker = [k / s for k in ker]
    for _ in range(passes):
        out = list(r)
        for i in range(n):
            acc = 0.0
            for j, k in enumerate(ker):
                acc += r[(i + j - half) % n] * k
            out[i] = acc
        r = out
    return r


def fill_gaps(r):
    """空缺方位用环形线性插值补齐（两侧最近的有效值）。"""
    n = len(r)
    known = [i for i, v in enumerate(r) if v is not None]
    if not known:
        return [300.0] * n
    out = [None] * n
    kset = set(known)
    for i in range(n):
        if i in kset:
            out[i] = r[i]
            continue
        # 向两侧找最近的已知方位
        lo = hi = None
        for step in range(1, n):
            j = (i - step) % n
            if j in kset:
                lo = (j, step)
                break
        for step in range(1, n):
            j = (i + step) % n
            if j in kset:
                hi = (j, step)
                break
        if lo and hi:
            t = lo[1] / float(lo[1] + hi[1])
            out[i] = r[lo[0]] * (1 - t) + r[hi[0]] * t
        elif lo:
            out[i] = r[lo[0]]
        else:
            out[i] = r[hi[0]]
    return out


def main():
    data = json.load(open(SPOTS, encoding="utf-8"))
    spots = data["spots"]
    ox, oy = ORIGIN

    rows = []
    for s in spots:
        d, brg = gc(ox, oy, s["lon"], s["lat"])
        rows.append({
            "id": s["id"], "name": s["name"], "city": s["city"], "tier": s["tier"],
            "d": d, "brg": brg, "h": s["driveMin"] / 60.0,
        })
    rows.sort(key=lambda r: r["h"])

    # ---- 逐方位：加权线性回归外推 ----
    radii = [None] * NAZ
    detail = []
    for i in range(NAZ):
        az = float(i)
        cand = []
        for r in rows:
            dd = abs(ang_diff(r["brg"], az))
            if dd <= WIN:
                w = math.exp(-(dd / 22.0) ** 2 / 2.0) * (0.30 + 0.70 * min(r["d"] / 400.0, 1.0))
                cand.append((r, w))
        if len(cand) < 2:
            continue
        xs = [c[0]["d"] for c in cand]
        ys = [c[0]["h"] for c in cand]
        ws = [c[1] for c in cand]
        a, b = wls(xs, ys, ws)
        if a < MIN_KM_H or a > MAX_KM_H:
            # 回归不可用 → 用最远点的平均速度外推
            far = max(cand, key=lambda c: c[0]["d"])[0]
            if far["h"] <= 0:
                continue
            r_km = far["d"] * (TARGET_H / far["h"])
            a, b = 0.0, 0.0
        else:
            r_km = (TARGET_H - b) / a
        # 合理性夹取：与箱内最远点同量级
        dmax = max(xs)
        r_km = max(r_km, dmax * 0.92)
        r_km = min(r_km, dmax * 2.6)
        r_km = max(R_MIN, min(R_MAX, r_km))
        radii[i] = r_km
        detail.append((az, round(r_km, 1), round(1.0 / a, 1) if a else None, len(cand)))

    # ---- 补齐 + 平滑 ----
    filled = fill_gaps(radii)
    sm = smooth_circle(filled, 7.0, 2)
    sm = [max(R_MIN, min(R_MAX, v)) for v in sm]

    # ---- 强制所有 ≤5h 景点在边界内 ----
    bumps = 0
    for _ in range(4):
        bad = 0
        for r in rows:
            if r["h"] > TARGET_H + 1e-9:
                continue
            need = r["d"] * 1.04
            idx = int(round(r["brg"])) % NAZ
            for off in range(-10, 11):
                j = (idx + off) % NAZ
                w = 1.0 - abs(off) / 11.0
                if sm[j] < need * (0.55 + 0.45 * w):
                    sm[j] = need * (0.55 + 0.45 * w)
                    bad += 1
        bumps += bad
        sm = smooth_circle(sm, 3.0, 1)
        sm = [max(R_MIN, min(R_MAX, v)) for v in sm]
        if bad == 0:
            break

    # ---- 输出多边形 ----
    poly = []
    for i in range(NAZ):
        lon, lat = dest(ox, oy, float(i), sm[i])
        poly.append([round(lon, 5), round(lat, 5)])

    # ---- 诊断 ----
    inside = 0
    worst = None
    for r in rows:
        idx = int(round(r["brg"])) % NAZ
        rr = sm[idx]
        # 该景点在半径 r["d"]、方位 brg 处，沿同方位查边界半径
        ok = r["d"] <= rr * 1.02
        if ok:
            inside += 1
        else:
            worst = (r["name"], round(r["d"], 1), round(rr, 1), r["h"])
    over = [r for r in rows if r["h"] > TARGET_H + 1e-9]
    print("radius km: min %.1f  max %.1f  mean %.1f" % (min(sm), max(sm), sum(sm) / len(sm)))
    for az in range(0, 360, 30):
        print("  az %3d  r=%6.1f km" % (az, sm[az]))
    print("spots inside boundary: %d / %d" % (inside, len(rows)))
    if worst:
        print("!! outside:", worst)
    print("spots with drive > 5h:", len(over))
    for r in rows:
        print("   %-22s %-8s %4.1fh  d=%6.1fkm  az=%5.1f  r(az)=%6.1f  %s"
              % (r["name"], r["city"], r["h"], r["d"], r["brg"],
                 sm[int(round(r["brg"])) % NAZ],
                 "IN" if r["d"] <= sm[int(round(r["brg"])) % NAZ] * 1.02 else "OUT"))

    out = {
        "origin": {"lon": ox, "lat": oy, "name": "人民广场"},
        "targetHours": TARGET_H,
        "radiusKm": [round(v, 2) for v in sm],
        "polygon": poly,
        "method": "76 站实测车程 → 方位加权回归 t=a·d+b → 外推 t=5h → 环形插值+高斯平滑+景点内含约束",
        "note": "直线距离近似，未接入真实路网等时圈服务（离线可用优先）",
        "built": "make_isochrone.py",
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("written:", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
