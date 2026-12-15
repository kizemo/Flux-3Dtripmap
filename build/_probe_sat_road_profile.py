"""临时探针：卫星影像里四级公路的「可见宽度」与矢量几何的对齐情况。

对每级公路随机抽样线段中点，沿法线方向取 -10..+10 px 的亮度剖面并求平均：
  - 剖面在 k=0 处出现峰值 ⇒ 矢量几何与影像对齐；
  - 峰值宽度 ⇒ 去路掩膜至少要多宽才能盖住路面亮线。
同时给出「随机非路点」的对照剖面（应平坦），用于确认指标有鉴别力。
产物：build/_probe_sat_road_profile.log。运行：python build\\_probe_sat_road_profile.py
"""
import math
import os
import random
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_basemaps as mb  # noqa: E402

PER_CLASS = 3000
KS = list(range(-10, 11))


def main():
    m = mb.meta()
    W, H = m["width"], m["height"]
    r, segs = mb.decode_roads()
    px = mb.make_px(m)
    ci_name = {i: c for i, c in enumerate(r["meta"].get("classes") or [])}
    img = cv2.imread(os.path.join(mb.A, "atlas_sat.jpg"), cv2.IMREAD_COLOR)
    lum = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)

    rnd = random.Random(20261213)
    by_cls = {}
    for ci, pts in segs:
        cls = ci_name.get(ci, "secondary")
        if len(pts) < 2:
            continue
        by_cls.setdefault(cls, []).append(pts)

    lines = []
    for cls, seglist in sorted(by_cls.items()):
        rnd.shuffle(seglist)
        prof = np.zeros(len(KS), np.float64)
        n = 0
        for pts in seglist:
            if n >= PER_CLASS:
                break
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
            ok = True
            vals = []
            for k in KS:
                xx, yy = x0 + nx * k, y0 + ny * k
                if not (2 <= xx < W - 3 and 2 <= yy < H - 3):
                    ok = False
                    break
                # 双线性采样
                ix, iy = int(math.floor(xx)), int(math.floor(yy))
                fx, fy = xx - ix, yy - iy
                v = (lum[iy, ix] * (1 - fx) * (1 - fy) + lum[iy, ix + 1] * fx * (1 - fy)
                     + lum[iy + 1, ix] * (1 - fx) * fy + lum[iy + 1, ix + 1] * fx * fy)
                vals.append(v)
            if not ok:
                continue
            prof += np.array(vals)
            n += 1
        prof /= max(n, 1)
        base = float(np.mean([prof[i] for i, k in enumerate(KS) if abs(k) >= 8]))
        lines.append("%-10s n=%-5d 基准(|k|>=8)=%.1f  剖面(k:-10..10)= %s" % (
            cls, n, base, " ".join("%.1f" % (v - base) for v in prof)))
        lines.append("%-10s 相对基准的增量：k=0 %+.2f | |k|<=1 %+.2f | |k|<=2 %+.2f | |k|<=3 %+.2f" % (
            cls, prof[10] - base, np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 1]) - base,
            np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 2]) - base,
            np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 3]) - base))

    # 对照：随机非路点（离任何公路 > 12 px）
    mask = np.zeros((H, W), np.uint8)
    for ci, pts in segs:
        arr = np.array([px(lon, lat) for lon, lat in pts], np.float32)
        cv2.polylines(mask, [np.round(arr).astype(np.int32)], False, 255, 1, cv2.LINE_8)
    far = cv2.dilate(mask, np.ones((25, 25), np.uint8))
    prof = np.zeros(len(KS), np.float64)
    n = 0
    while n < PER_CLASS:
        x, y = rnd.randrange(20, W - 20), rnd.randrange(20, H - 20)
        if far[y, x]:
            continue
        ang = rnd.uniform(0, math.pi)
        nx, ny = math.cos(ang), math.sin(ang)
        vals = []
        for k in KS:
            xx, yy = x + nx * k, y + ny * k
            ix, iy = int(math.floor(xx)), int(math.floor(yy))
            fx, fy = xx - ix, yy - iy
            vals.append(lum[iy, ix] * (1 - fx) * (1 - fy) + lum[iy, ix + 1] * fx * (1 - fy)
                        + lum[iy + 1, ix] * (1 - fx) * fy + lum[iy + 1, ix + 1] * fx * fy)
        prof += np.array(vals)
        n += 1
    prof /= max(n, 1)
    base = float(np.mean([prof[i] for i, k in enumerate(KS) if abs(k) >= 8]))
    lines.append("%-10s n=%-5d 基准=%.1f  剖面= %s" % ("对照(非路)", n, base, " ".join("%.1f" % (v - base) for v in prof)))
    lines.append("%-10s 相对基准的增量：k=0 %+.2f | |k|<=1 %+.2f | |k|<=2 %+.2f" % (
        "对照(非路)", prof[10] - base, np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 1]) - base,
        np.mean([prof[i] for i, k in enumerate(KS) if abs(k) <= 2]) - base))

    out = os.path.join(mb.B, "_probe_sat_road_profile.log")
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
