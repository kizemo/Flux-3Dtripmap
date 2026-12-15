"""临时基准：卫星无路底图的去路掩膜绘制耗时 + 两种填充方案在 2048x2048 裁块上的耗时。
只为选型用，产物不参与构建。运行：python build\\_bench_sat_fill.py
"""
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_basemaps as mb  # noqa: E402


def main():
    m = mb.meta()
    W, H = m["width"], m["height"]
    t0 = time.time()
    r, segs = mb.decode_roads()
    px = mb.make_px(m) if hasattr(mb, "make_px") else None
    if px is None:                                   # 兼容改造前的版本
        z, x0, y0 = m["z"], m["x_min"], m["y_min"]
        import math

        def px(lon, lat):
            x = (lon + 180.0) / 360.0 * (2 ** z) * 256 - x0 * 256
            la = math.radians(lat)
            y = (1.0 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2.0 * (2 ** z) * 256 - y0 * 256
            return x, y
    ci_name = {i: c for i, c in enumerate(r["meta"].get("classes") or [])}
    widths = {"motorway": 4, "trunk": 3, "primary": 3, "secondary": 2}
    mask = np.zeros((H, W), np.uint8)
    for ci, pts in segs:
        w = widths.get(ci_name.get(ci, "secondary"), 2)
        arr = np.array([px(lon, lat) for lon, lat in pts], np.float32)
        cv2.polylines(mask, [np.round(arr).astype(np.int32)], False, 255, w, cv2.LINE_8)
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=1)
    print("mask draw %.1fs  coverage=%.2f%%  px=%d" % (time.time() - t0, (mask > 0).mean() * 100, int((mask > 0).sum())), flush=True)

    img = cv2.imread(os.path.join(mb.A, "atlas_sat.jpg"), cv2.IMREAD_COLOR)
    # 找一个掩膜最密的 2048x2048 裁块
    c0 = cv2.boxFilter((mask > 0).astype(np.float32), -1, (2048, 2048), normalize=True)
    iy, ix = np.unravel_index(np.argmax(c0), c0.shape)
    x0 = int(np.clip(ix - 1024, 0, W - 2048)); y0 = int(np.clip(iy - 1024, 0, H - 2048))
    crop = np.ascontiguousarray(img[y0:y0 + 2048, x0:x0 + 2048])
    cm = np.ascontiguousarray(mask[y0:y0 + 2048, x0:x0 + 2048])
    print("crop origin=(%d,%d) mask=%.2f%%" % (x0, y0, (cm > 0).mean() * 100), flush=True)

    for name, flag in (("TELEA", cv2.INPAINT_TELEA), ("NS", cv2.INPAINT_NS)):
        t = time.time()
        out = cv2.inpaint(crop, cm, 3, flag)
        dt = time.time() - t
        print("inpaint %s r=3: %.2fs (全图约 %.0fs)" % (name, dt, dt * (W * H) / (2048 * 2048)), flush=True)
        cv2.imwrite(os.path.join(mb.B, "_bench_%s.png" % name), out[600:1000, 600:1000])

    t = time.time()
    hole = cm > 0
    filled = crop.astype(np.float32)
    unknown = hole.copy()
    for sigma in (1.5, 2.5, 4.0, 6.0, 9.0):
        if not unknown.any():
            break
        wgt = (~unknown).astype(np.float32)
        num = cv2.GaussianBlur(filled * wgt[..., None], (0, 0), sigma)
        den = cv2.GaussianBlur(wgt, (0, 0), sigma)
        ok = unknown & (den > 0.30)
        filled[ok] = num[ok] / den[ok][:, None]
        unknown &= ~ok
        print("  nc sigma=%.1f 剩余未填=%d" % (sigma, int(unknown.sum())), flush=True)
    print("normalized conv: %.2fs (全图约 %.0fs)" % (time.time() - t, (time.time() - t) * (W * H) / (2048 * 2048)), flush=True)
    cv2.imwrite(os.path.join(mb.B, "_bench_nc.png"), filled.astype(np.uint8)[600:1000, 600:1000])
    cv2.imwrite(os.path.join(mb.B, "_bench_src.png"), crop[600:1000, 600:1000])


if __name__ == "__main__":
    main()
