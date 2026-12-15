"""临时探针 3：卫星影像里的水体颜色 + 跨水桥梁路段的法线剖面。

影像水体不像 OSM 栅格那样是浅蓝，而是深蓝/墨绿，所以这里先统计影像里「偏蓝且暗」的像素分布，
再用同一判据挑出「环带是水」的公路抽样点（= 跨江桥梁），看桥面亮线信号有多强。
产物：build/_probe_sat_water.log
"""
import math
import os
import random
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_basemaps as mb  # noqa: E402

KS = list(range(-10, 11))
RING = [i for i, k in enumerate(KS) if abs(k) >= 8]


def main():
    m = mb.meta()
    W, H = m["width"], m["height"]
    r, segs = mb.decode_roads()
    px = mb.make_px(m)
    img = cv2.imread(os.path.join(mb.A, "atlas_sat.jpg"), cv2.IMREAD_COLOR)
    b, g, rr = [img[..., i].astype(np.int16) for i in range(3)]
    lum = (0.114 * b + 0.587 * g + 0.299 * rr)
    lines = []
    lines.append("影像整体：mean BGR=%.1f/%.1f/%.1f" % (b.mean(), g.mean(), rr.mean()))
    for name, cond in (
        ("b-r>25 & b>110 (OSM 水体判据)", (b - rr > 25) & (b > 110)),
        ("b-r>15 & lum<95", (b - rr > 15) & (lum < 95)),
        ("b-r>10 & lum<80", (b - rr > 10) & (lum < 80)),
        ("g-r>10 & lum<70 (墨绿水体)", (g - rr > 10) & (lum < 70)),
        ("lum<45 (极暗)", lum < 45),
    ):
        n = int(cond.sum())
        if n:
            lines.append("%-32s 占比 %.3f%%  mean BGR=%.0f/%.0f/%.0f" % (name, n / (W * H) * 100, b[cond].mean(), g[cond].mean(), rr[cond].mean()))
        else:
            lines.append("%-32s 占比 0" % name)

    water = ((b - rr > 10) & (lum < 80))
    # 水体掩膜做一次开运算，去掉零星噪点
    water = cv2.morphologyEx(water.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    lines.append("水体掩膜(b-r>10 & lum<80, 开运算) 占比 %.3f%%" % (water.mean() * 100))

    lumf = lum.astype(np.float32)

    def bil(arr, xx, yy):
        ix, iy = int(math.floor(xx)), int(math.floor(yy))
        fx, fy = xx - ix, yy - iy
        return (arr[iy, ix] * (1 - fx) * (1 - fy) + arr[iy, ix + 1] * fx * (1 - fy)
                + arr[iy + 1, ix] * (1 - fx) * fy + arr[iy + 1, ix + 1] * fx * fy)

    rnd = random.Random(20261213)
    order = segs[:]
    rnd.shuffle(order)
    prof = np.zeros(len(KS))
    n = 0
    tried = 0
    for ci, pts in order:
        if n >= 800 or tried > 400000:
            break
        if len(pts) < 2:
            continue
        tried += 1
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
        # 环带必须全是水
        okw = True
        for k in KS:
            if abs(k) < 6:
                continue
            xx, yy = int(round(x0 + nx * k)), int(round(y0 + ny * k))
            if not (0 <= xx < W and 0 <= yy < H) or not water[yy, xx]:
                okw = False
                break
        if not okw:
            continue
        vals = [bil(lumf, x0 + nx * k, y0 + ny * k) for k in KS]
        prof += np.array(vals)
        n += 1
    if n:
        prof /= n
        base = float(np.mean([prof[i] for i in RING]))
        lines.append("跨水桥梁抽样 n=%d（尝试 %d 段） 基准=%.1f  剖面 %s" % (n, tried, base, " ".join("%+.1f" % (v - base) for v in prof)))
        lines.append("  k=0 %+.2f | |k|<=1 %+.2f | |k|<=2 %+.2f | |k|<=3 %+.2f" % (
            prof[10] - base, np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 1]) - base,
            np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 2]) - base,
            np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 3]) - base))
    else:
        lines.append("跨水桥梁抽样 n=0（尝试 %d 段）" % tried)

    out = os.path.join(mb.B, "_probe_sat_water.log")
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
