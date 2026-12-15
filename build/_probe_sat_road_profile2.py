"""临时探针 2：按邻域类型分层，看卫星影像里哪类路段真的「看得见路」。

分层（用 |k|>=8 的环带颜色判定）：
  water —— 环带偏蓝（跨江桥梁：深色水面上有一条亮线，信号最强）
  urban —— 环带亮且低饱和（建成区：路网与建筑同色，弱信号）
  veg   —— 环带偏绿（植被：公路应比植被亮）
  other —— 其余
输出每层的法线亮度剖面与 k=0 / |k|<=1 / |k|<=2 的相对增量，外加非路对照。
产物：build/_probe_sat_road_profile2.log
"""
import math
import os
import random
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_basemaps as mb  # noqa: E402

PER_STRATUM = 1500
KS = list(range(-10, 11))
RING = [i for i, k in enumerate(KS) if abs(k) >= 8]


def main():
    m = mb.meta()
    W, H = m["width"], m["height"]
    r, segs = mb.decode_roads()
    px = mb.make_px(m)
    ci_name = {i: c for i, c in enumerate(r["meta"].get("classes") or [])}
    img = cv2.imread(os.path.join(mb.A, "atlas_sat.jpg"), cv2.IMREAD_COLOR).astype(np.float32)
    lum = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)

    def bil(arr, xx, yy):
        ix, iy = int(math.floor(xx)), int(math.floor(yy))
        fx, fy = xx - ix, yy - iy
        return (arr[iy, ix] * (1 - fx) * (1 - fy) + arr[iy, ix + 1] * fx * (1 - fy)
                + arr[iy + 1, ix] * (1 - fx) * fy + arr[iy + 1, ix + 1] * fx * fy)

    rnd = random.Random(20261213)
    order = segs[:]
    rnd.shuffle(order)
    acc = {}
    for ci, pts in order:
        if len(pts) < 2:
            continue
        cls = ci_name.get(ci, "secondary")
        i = rnd.randrange(len(pts) - 1)
        (lon0, lat0), (lon1, lat1) = pts[i], pts[i + 1]
        x0, y0 = px(lon0, lat0)
        x1, y1 = px(lon1, lat1)
        if not (20 < x0 < W - 20 and 20 < y0 < H - 20):
            continue
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 1.0:
            continue
        nx, ny = -dy / ln, dx / ln
        vals = []
        ring_bgr = np.zeros(3, np.float64)
        ok = True
        for k in KS:
            xx, yy = x0 + nx * k, y0 + ny * k
            if not (2 <= xx < W - 3 and 2 <= yy < H - 3):
                ok = False
                break
            vals.append(bil(lum, xx, yy))
            if abs(k) >= 8:
                ring_bgr += [bil(img[..., c], xx, yy) for c in range(3)]
        if not ok:
            continue
        ring_bgr /= len(RING)
        b, g, rr = ring_bgr
        ring_lum = float(np.mean([vals[i] for i in RING]))
        if (b - rr > 25) and b > 110:
            st = "water"
        elif (g - rr > 8) and (g - b > 4):
            st = "veg"
        elif ring_lum > 105 and (max(b, g, rr) - min(b, g, rr)) < 45:
            st = "urban"
        else:
            st = "other"
        key = (st, cls)
        if key in acc and acc[key][1] >= PER_STRATUM:
            continue
        a = acc.setdefault(key, [np.zeros(len(KS)), 0])
        a[0] += np.array(vals)
        a[1] += 1

    lines = []
    for (st, cls), (prof, n) in sorted(acc.items()):
        prof = prof / max(n, 1)
        base = float(np.mean([prof[i] for i in RING]))
        ex0 = prof[10] - base
        ex1 = float(np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 1])) - base
        ex2 = float(np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 2])) - base
        lines.append("%-6s %-10s n=%-5d 基准=%.1f  k=0 %+.2f | |k|<=1 %+.2f | |k|<=2 %+.2f | 剖面 %s" % (
            st, cls, n, base, ex0, ex1, ex2, " ".join("%+.1f" % (v - base) for v in prof)))
    # 非路对照（同样分层）
    mask = np.zeros((H, W), np.uint8)
    for ci, pts in segs:
        arr = np.array([px(lon, lat) for lon, lat in pts], np.float32)
        cv2.polylines(mask, [np.round(arr).astype(np.int32)], False, 255, 1, cv2.LINE_8)
    far = cv2.dilate(mask, np.ones((25, 25), np.uint8))
    acc2 = {}
    n = 0
    while n < 6000:
        x, y = rnd.randrange(20, W - 20), rnd.randrange(20, H - 20)
        if far[y, x]:
            continue
        ang = rnd.uniform(0, math.pi)
        nx, ny = math.cos(ang), math.sin(ang)
        vals = []
        ring_bgr = np.zeros(3, np.float64)
        for k in KS:
            xx, yy = x + nx * k, y + ny * k
            vals.append(bil(lum, xx, yy))
            if abs(k) >= 8:
                ring_bgr += [bil(img[..., c], xx, yy) for c in range(3)]
        ring_bgr /= len(RING)
        b, g, rr = ring_bgr
        ring_lum = float(np.mean([vals[i] for i in RING]))
        if (b - rr > 25) and b > 110:
            st = "water"
        elif (g - rr > 8) and (g - b > 4):
            st = "veg"
        elif ring_lum > 105 and (max(b, g, rr) - min(b, g, rr)) < 45:
            st = "urban"
        else:
            st = "other"
        a = acc2.setdefault(st, [np.zeros(len(KS)), 0])
        a[0] += np.array(vals)
        a[1] += 1
        n += 1
    for st, (prof, n) in sorted(acc2.items()):
        prof = prof / max(n, 1)
        base = float(np.mean([prof[i] for i in RING]))
        ex0 = prof[10] - base
        ex1 = float(np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 1])) - base
        ex2 = float(np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 2])) - base
        lines.append("对照   %-6s n=%-5d 基准=%.1f  k=0 %+.2f | |k|<=1 %+.2f | |k|<=2 %+.2f" % (st, n, base, ex0, ex1, ex2))

    out = os.path.join(mb.B, "_probe_sat_road_profile2.log")
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
