# -*- coding: utf-8 -*-
"""r79 诊断：
 (A) 被画成浅蓝的水域 = 全分辨率水面 ∧ 遮罩内(mask<0.5) ∧ 海闸门未覆盖(gate<0.5)
     -> 列出最大连通块（经纬度 bbox），并判定 宁海湾横山岛 / 海山乡 两处是否落在其中
 (B) 公路被遮罩切断：统计落在 mask>0.5（范围外）且压在水面上的公路顶点，按连通段聚合
输出：build/_diag_r79.json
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
    print("bbox lon %.3f..%.3f  lat %.3f..%.3f" % (lon0, lon1, lat_bot, lat_top))

    img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
    W, H = img.size
    a = np.asarray(img, dtype=np.uint8)
    r = a[:, :, 0].astype(np.int16)
    b = a[:, :, 2].astype(np.int16)
    wat = smoothstep(6.0, 26.0, (b - r).astype(np.float32)) * \
        smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)
    water = wat > 0.5
    del a, r, b, wat

    sea = Image.open(os.path.join(A, "sea.png")).convert("RGB")
    gate_full = np.asarray(sea.resize((W, H), Image.BILINEAR))[:, :, 0].astype(np.float32) / 255.0
    mask_im = Image.open(os.path.join(A, "mask.png")).convert("L")
    N = mask_im.size[0]
    mask_full = np.asarray(mask_im.resize((W, H), Image.BILINEAR)).astype(np.float32) / 255.0

    drawn = water & (mask_full < 0.5) & (gate_full < 0.5)
    print("water frac %.4f  drawn-water frac %.4f  px %d"
          % (water.mean(), drawn.mean(), int(drawn.sum())))

    def px_to_geo(x, y):
        lon = lon0 + (x / W) * (lon1 - lon0)
        v = v0 + (y / H) * (v1 - v0)
        lat = np.degrees(2 * (np.arctan(np.exp((0.5 - v) * 2 * np.pi)) - np.pi / 4))
        return lon, lat

    def geo_to_px(lon, lat):
        x = (lon - lon0) / (lon1 - lon0) * W
        y = (v0 - (0.5 - merc_y(lat) / (2 * np.pi))) / (v1 - v0) * H
        return x, y

    lab, n = ndimage.label(drawn)
    sizes = ndimage.sum(drawn, lab, range(1, n + 1)) if n else []
    order = np.argsort(sizes)[::-1][:14] if n else []
    comps = []
    for i in order:
        cid = int(i) + 1
        ys, xs = np.nonzero(lab == cid)
        lon_a, lat_a = px_to_geo(xs.min(), ys.min())
        lon_b, lat_b = px_to_geo(xs.max(), ys.max())
        # 离海闸门多远：这块水面是不是「海但没被闸门覆盖」
        dgate = float(gate_full[ys, xs].max())
        comps.append({"px": int(sizes[i]), "lon": [round(float(lon_a), 3), round(float(lon_b), 3)],
                      "lat": [round(float(lat_b), 3), round(float(lat_a), 3)],
                      "gateMax": round(dgate, 3)})
    print("drawn-water comps (top):")
    for c in comps:
        print("  px %8d  lon %.3f..%.3f  lat %.3f..%.3f  gateMax %.2f"
              % (c["px"], c["lon"][0], c["lon"][1], c["lat"][0], c["lat"][1], c["gateMax"]))

    targets = {"ninghaiwan_hengshandao": (121.53256, 29.46179), "haishanxiang": (121.1662, 28.225)}
    tgt = {}
    for k, (tlon, tlat) in targets.items():
        x, y = geo_to_px(tlon, tlat)
        xi, yi = int(round(x)), int(round(y))
        sl = (slice(max(0, yi - 60), yi + 60), slice(max(0, xi - 60), xi + 60))
        dd = drawn[sl]
        near_water = water[sl]
        tgt[k] = {
            "px": [xi, yi],
            "drawnWaterIn120px": int(dd.sum()),
            "waterIn120px": int(near_water.sum()),
            "gateMeanIn120px": round(float(gate_full[sl].mean()), 3),
            "maskMeanIn120px": round(float(mask_full[sl].mean()), 3),
        }
        print(k, tgt[k])

    # ---------------- (B) 公路 ----------------
    roads = json.load(open(os.path.join(A, "roads.json"), encoding="utf-8"))
    raw = base64.b64decode(roads["data"])
    q = roads["meta"].get("quant", 10000)
    classes = roads["meta"]["classes"]
    nbytes = len(raw)
    p = 0
    segs = []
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
        segs.append((classes[ci] if ci < len(classes) else "?", pts))
    print("road segments decoded %d (meta %d)" % (len(segs), roads["meta"]["segments"]))

    mN = np.asarray(mask_im).astype(np.float32) / 255.0

    def mask_at(lon, lat):
        x = ((lon + 180) / 360 - u0) / (u1 - u0) * N
        y = (0.5 - merc_y(lat) / (2 * np.pi) - v0) / (v1 - v0) * N
        if x < 0 or y < 0 or x >= N or y >= N:
            return None, None, None
        return mN[int(y), int(x)], (x, y), None

    def water_at_px(x, y):
        xi, yi = int(x / N * W), int(y / N * H)
        if xi < 0 or yi < 0 or xi >= W or yi >= H:
            return False
        return bool(water[yi, xi])

    tot = 0
    outside_pts = 0
    outside_water_pts = 0
    hit_segs = []
    for cls, pts in segs:
        ov = 0
        ovw = 0
        for (lo, la) in pts:
            m, xy, _ = mask_at(lo, la)
            if m is None:
                continue
            tot += 1
            if m > 0.5:
                ov += 1
                if water_at_px(xy[0], xy[1]):
                    ovw += 1
        if ovw:
            hit_segs.append((cls, len(pts), ov, ovw, pts[0], pts[-1]))
        outside_pts += ov
        outside_water_pts += ovw
    print("road vertices in atlas %d ; outside mask %d ; outside+over water %d ; segs %d"
          % (tot, outside_pts, outside_water_pts, len(hit_segs)))
    hit_segs.sort(key=lambda t: -t[3])
    print("top cut segments:")
    for cls, npts, ov, ovw, p0, p1 in hit_segs[:25]:
        print("  %-9s pts %4d out %4d outWater %4d  (%.3f,%.3f)->(%.3f,%.3f)"
              % (cls, npts, ov, ovw, p0[0], p0[1], p1[0], p1[1]))

    out = {"bbox": [lon0, lat_bot, lon1, lat_top], "drawnWaterFrac": float(drawn.mean()),
           "drawnComps": comps, "targets": tgt,
           "roads": {"verts": tot, "outside": outside_pts, "outsideWater": outside_water_pts,
                     "cutSegs": len(hit_segs),
                     "top": [{"cls": c, "pts": n, "out": o, "outWater": w,
                              "from": list(a_), "to": list(b_)} for c, n, o, w, a_, b_ in hit_segs[:60]]}}
    json.dump(out, open(os.path.join(ROOT, "build", "_diag_r79.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("written build/_diag_r79.json")


if __name__ == "__main__":
    main()
