# -*- coding: utf-8 -*-
"""r79 诊断 2：
 (1) 复算 make_sea 的 core / d_core，报告各「被画成浅蓝的水域」连通块的 d_core 范围
     ⇒ 决定是「加大 D_SEA_KM」还是「改成沿水面的测地距离生长」
 (2) 测地距离：从 core 出发沿水面传播的最短路径长度，报告各目标水体的最小测地距离
 (3) 公路：只统计「一段路里既有范围内顶点又有范围外顶点」的段（= 被遮罩切断的桥 / 堤）
"""
import base64
import json
import os
import struct

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
DOWN = 4
D_OPEN_KM = 4.0
CORE_MIN_FRAC = 0.02


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def main():
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    lon0, lon1 = elev["lon_left"], elev["lon_right"]
    lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
    u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
    v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
    v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)
    img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
    W, H = img.size
    a = np.asarray(img, dtype=np.uint8)
    r = a[:, :, 0].astype(np.int16)
    b = a[:, :, 2].astype(np.int16)
    wat = smoothstep(6.0, 26.0, (b - r).astype(np.float32)) * \
        smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)
    water = wat > 0.5
    del a, r, b, wat
    w, h = W // DOWN, H // DOWN
    mid_lat = (lat_top + lat_bot) / 2
    px_lon_km = (lon1 - lon0) * 111.32 * np.cos(np.radians(mid_lat)) / w
    px_lat_km = (lat_top - lat_bot) * 111.32 / h
    water_s = water.reshape(h, DOWN, w, DOWN).mean(axis=(1, 3)) > 0.5
    d_coast = ndimage.distance_transform_edt(water_s, sampling=(px_lat_km, px_lon_km))
    core = water_s & (d_coast > D_OPEN_KM)
    lab, n = ndimage.label(core)
    sizes = ndimage.sum(core, lab, range(1, n + 1))
    big = float(sizes.max())
    keep = [i + 1 for i in range(n) if sizes[i] >= CORE_MIN_FRAC * big]
    core_big = np.isin(lab, keep)
    d_core = ndimage.distance_transform_edt(~core_big, sampling=(px_lat_km, px_lon_km))
    print("core kept %d  frac %.4f" % (len(keep), core_big.mean()))

    def geo_to_s(lon, lat):
        x = ((lon + 180) / 360 - u0) / (u1 - u0) * w
        y = ((0.5 - merc_y(lat) / (2 * np.pi)) - v0) / (v1 - v0) * h
        return int(round(x)), int(round(y))

    def s_to_geo(x, y):
        lon = lon0 + (x / w) * (lon1 - lon0)
        v = v0 + (y / h) * (v1 - v0)
        lat = np.degrees(2 * (np.arctan(np.exp((0.5 - v) * 2 * np.pi)) - np.pi / 4))
        return lon, lat

    # ---- 测地距离（沿水面，8 邻接 chamfer 扫描，多轮收敛） ----
    INF = 1e9
    dist = np.where(core_big, 0.0, INF).astype(np.float32)
    dl = np.hypot(px_lat_km, px_lon_km)
    offs = [(-1, 0, px_lat_km), (1, 0, px_lat_km), (0, -1, px_lon_km), (0, 1, px_lon_km),
            (-1, -1, dl), (-1, 1, dl), (1, -1, dl), (1, 1, dl)]
    for it in range(60):
        changed = 0
        for (dy, dx, c) in offs:
            sh = np.full_like(dist, INF)
            ys = slice(max(0, -dy), h - max(0, dy))
            yd = slice(max(0, dy), h - max(0, -dy))
            xs = slice(max(0, -dx), w - max(0, dx))
            xd = slice(max(0, dx), w - max(0, -dx))
            sh[ys, xs] = dist[yd, xd] + c
            upd = (sh < dist) & water_s
            changed += int(upd.sum())
            dist = np.where(upd, sh, dist)
        if changed == 0:
            print("geodesic converged at pass %d" % (it + 1))
            break
    geo = np.where(water_s, dist, INF)

    probes = {
        "象山港/宁海湾 湾顶": (121.75, 29.55),
        "宁海湾横山岛": (121.53256, 29.46179),
        "乐清湾 湾顶": (121.05, 28.15),
        "海山乡": (121.1662, 28.225),
        "太湖中心": (120.2, 31.2),
        "巢湖": (117.5, 31.5),
        "洪泽湖": (118.6, 33.3),
        "鄱阳湖": (116.3, 29.1),
        "长江南京段": (118.75, 32.1),
        "长江镇江段": (119.45, 32.2),
        "杭州湾顶(海宁)": (120.7, 30.4),
    }
    print("%-22s %10s %10s %10s" % ("probe", "d_core", "geodesic", "water?"))
    for k, (lo, la) in probes.items():
        x, y = geo_to_s(lo, la)
        x = min(max(x, 0), w - 1)
        y = min(max(y, 0), h - 1)
        # 取 5x5 邻域内水面像素的最小值，避免落在岸上
        sl = (slice(max(0, y - 3), y + 4), slice(max(0, x - 3), x + 4))
        mm = water_s[sl]
        dc = float(d_core[sl][mm].min()) if mm.any() else float("nan")
        gd = float(geo[sl][mm].min()) if mm.any() else float("nan")
        print("%-22s %10.1f %10.1f %10s" % (k, dc, gd, bool(mm.any())))

    # ---- 当前被画成浅蓝的水域：d_core 分布 ----
    sea_png = np.asarray(Image.open(os.path.join(A, "sea.png")).convert("RGB"))[:, :, 0] > 127
    mask_s = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L")
                        .resize((w, h), Image.BILINEAR)) < 128
    drawn_s = water_s & mask_s & (~sea_png)
    print("drawn water (1/4 grid) frac %.4f px %d" % (drawn_s.mean(), int(drawn_s.sum())))
    lab2, n2 = ndimage.label(drawn_s)
    sz = ndimage.sum(drawn_s, lab2, range(1, n2 + 1))
    for i in np.argsort(sz)[::-1][:10]:
        cid = int(i) + 1
        ys, xs = np.nonzero(lab2 == cid)
        lo_a, la_a = s_to_geo(xs.min(), ys.min())
        lo_b, la_b = s_to_geo(xs.max(), ys.max())
        dcv = d_core[ys, xs]
        gdv = geo[ys, xs]
        print("  px %7d lon %.3f..%.3f lat %.3f..%.3f  d_core %.1f..%.1f  geodesic %.1f..%.1f"
              % (sz[i], lo_a, lo_b, la_b, la_a, dcv.min(), dcv.max(),
                 gdv.min(), gdv.max()))

    # ---- 公路：被遮罩切断的段（段内同时有范围内与范围外顶点） ----
    roads = json.load(open(os.path.join(A, "roads.json"), encoding="utf-8"))
    raw = base64.b64decode(roads["data"])
    q = roads["meta"].get("quant", 10000)
    classes = roads["meta"]["classes"]
    N = 4096
    mN = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L")).astype(np.float32) / 255.0

    def inside(lon, lat):
        x = ((lon + 180) / 360 - u0) / (u1 - u0) * N
        y = ((0.5 - merc_y(lat) / (2 * np.pi)) - v0) / (v1 - v0) * N
        if x < 0 or y < 0 or x >= N or y >= N:
            return None
        return mN[int(y), int(x)] < 0.5

    p = 0
    cut = []
    nbytes = len(raw)
    while p + 12 <= nbytes:
        ci, cnt = struct.unpack_from("<HH", raw, p)
        qx, qy = struct.unpack_from("<ii", raw, p + 4)
        p += 12
        pts = [(qx / q, qy / q)]
        for _ in range(1, cnt):
            if p + 4 > nbytes:
                break
            dx, dy = struct.unpack_from("<hh", raw, p)
            p += 4
            qx += dx
            qy += dy
            pts.append((qx / q, qy / q))
        cls = classes[ci] if ci < len(classes) else "?"
        ins = [inside(lo, la) for lo, la in pts]
        n_in = sum(1 for v in ins if v is True)
        n_out = sum(1 for v in ins if v is False)
        if n_in and n_out:
            # 范围外且压在水面上的顶点
            ow = 0
            for (lo, la), v in zip(pts, ins):
                if v is False:
                    x, y = geo_to_s(lo, la)
                    if 0 <= x < w and 0 <= y < h and water_s[y, x]:
                        ow += 1
            if ow:
                cut.append((cls, len(pts), n_in, n_out, ow, pts[0], pts[-1]))
    print("cut segments (inside&outside, with water vertices): %d" % len(cut))
    cut.sort(key=lambda t: -t[4])
    for cls, npts, ni, no, ow, p0, p1 in cut[:30]:
        print("  %-9s pts %4d in %4d out %4d outWater %4d  (%.3f,%.3f)->(%.3f,%.3f)"
              % (cls, npts, ni, no, ow, p0[0], p0[1], p1[0], p1[1]))
    json.dump({"cut": [{"cls": c, "pts": n, "in": i, "out": o, "outWater": w_,
                        "from": list(a_), "to": list(b_)} for c, n, i, o, w_, a_, b_ in cut]},
              open(os.path.join(ROOT, "build", "_diag_r79b.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("written build/_diag_r79b.json")


if __name__ == "__main__":
    main()
