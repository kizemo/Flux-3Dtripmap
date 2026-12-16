# -*- coding: utf-8 -*-
"""r79 诊断 3：被遮罩裁掉的海面公路（跨海桥 / 堤 / 岛间连线）清单
判定：折线顶点中 ≥3 个「压在海面（sea gate）且遮罩为范围外」⇒ 该段被遮罩裁掉
输出：build/_diag_r79c.json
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


def main():
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    lon0, lon1 = elev["lon_left"], elev["lon_right"]
    lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
    u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
    v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
    v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)
    N = 4096
    mN = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L")).astype(np.float32) / 255.0
    sea = np.asarray(Image.open(os.path.join(A, "sea.png")).convert("RGB"))[:, :, 0] > 127
    h, w = sea.shape
    d_in = ndimage.distance_transform_edt(mN < 0.5, sampling=((lat_top - lat_bot) * 111.32 / N,
                                                              (lon1 - lon0) * 111.32 * 0.86 / N))

    roads = json.load(open(os.path.join(A, "roads.json"), encoding="utf-8"))
    raw = base64.b64decode(roads["data"])
    q = roads["meta"].get("quant", 10000)
    classes = roads["meta"]["classes"]
    nbytes = len(raw)
    p = 0
    hidden = []
    tot_sea_hidden = 0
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
        n_sea_out = 0
        n_out = 0
        dmax = 0.0
        for lo, la in pts:
            x = ((lo + 180) / 360 - u0) / (u1 - u0) * N
            y = ((0.5 - merc_y(la) / (2 * np.pi)) - v0) / (v1 - v0) * N
            if x < 0 or y < 0 or x >= N or y >= N:
                continue
            xi, yi = int(x), int(y)
            if mN[yi, xi] > 0.5:
                n_out += 1
                sx = min(w - 1, int(xi / N * w))
                sy = min(h - 1, int(yi / N * h))
                if sea[sy, sx]:
                    n_sea_out += 1
                    dmax = max(dmax, float(d_in[yi, xi]))
        if n_sea_out >= 3:
            tot_sea_hidden += n_sea_out
            hidden.append({"cls": cls, "pts": len(pts), "out": n_out, "seaOut": n_sea_out,
                           "dInKm": round(dmax, 1),
                           "from": [round(pts[0][0], 4), round(pts[0][1], 4)],
                           "to": [round(pts[-1][0], 4), round(pts[-1][1], 4)]})
    print("polylines with >=3 hidden sea vertices: %d ; hidden sea vertices %d"
          % (len(hidden), tot_sea_hidden))
    hidden.sort(key=lambda t: -t["seaOut"])
    for t in hidden[:40]:
        print("  %-9s pts %4d out %4d seaOut %4d dIn %6.1f km  (%.3f,%.3f)->(%.3f,%.3f)"
              % (t["cls"], t["pts"], t["out"], t["seaOut"], t["dInKm"],
                 t["from"][0], t["from"][1], t["to"][0], t["to"][1]))
    # 距离分布
    dd = np.array([t["dInKm"] for t in hidden]) if hidden else np.zeros(1)
    print("dInKm percentiles p50 %.1f p90 %.1f max %.1f"
          % (np.percentile(dd, 50), np.percentile(dd, 90), dd.max()))
    # 按 0.5° 网格聚类
    from collections import Counter
    c = Counter((round(t["from"][0] * 2) / 2, round(t["from"][1] * 2) / 2) for t in hidden)
    print("clusters (0.5deg):", c.most_common(12))
    json.dump(hidden, open(os.path.join(ROOT, "build", "_diag_r79c.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("written build/_diag_r79c.json")


if __name__ == "__main__":
    main()
