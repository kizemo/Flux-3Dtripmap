# -*- coding: utf-8 -*-
"""2026-12-16 需求 2/3 量化复核（不依赖页面，纯资产级）。
对照上一轮诊断基线：浅蓝水域 = water ∧ mask<0.5 ∧ gate<0.5，占图幅 5.14%（1,927,501 px），
最大连通块 1.14 M px。"""
import json
import os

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

    img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
    W, H = img.size
    a = np.asarray(img, dtype=np.uint8)
    r = a[:, :, 0].astype(np.int16)
    b = a[:, :, 2].astype(np.int16)
    wat = smoothstep(6.0, 26.0, (b - r).astype(np.float32)) * smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)
    water = wat > 0.5
    del a, r, b, wat

    gate_img = Image.open(os.path.join(A, "sea.png")).convert("RGB")
    gw, gh = gate_img.size
    gate_s = np.asarray(gate_img)[:, :, 0] > 127
    gate = np.asarray(Image.fromarray((gate_s * 255).astype(np.uint8)).resize((W, H), Image.NEAREST)) > 127

    mask_n = np.asarray(Image.open(os.path.join(A, "mask.png")).convert("L"))
    N = mask_n.shape[0]
    hidden = np.asarray(Image.fromarray(mask_n).resize((W, H), Image.NEAREST)) > 127

    light = water & (~gate) & (~hidden)
    lab, n = ndimage.label(light)
    sizes = ndimage.sum(light, lab, range(1, n + 1)) if n else np.array([0])
    print("浅蓝水域 px %d  占图幅 %.4f  连通块 %d  最大块 %d"
          % (int(light.sum()), light.mean(), n, int(sizes.max())))

    def px(lon, lat, w, h):
        x = ((lon + 180) / 360 - u0) / (u1 - u0) * w
        y = ((0.5 - merc_y(lat) / (2 * np.pi)) - v0) / (v1 - v0) * h
        return int(round(x)), int(round(y))

    targets = {
        "宁海湾横山岛": (121.53256, 29.46179),
        "海山乡": (121.1662, 28.225),
        "象山港中段": (121.75, 29.62),
        "象山港湾顶": (121.42, 29.78),
        "乐清湾中段": (121.05, 28.35),
        "三门湾": (121.55, 29.05),
        "太湖(对照,应仍浅蓝)": (120.20, 31.20),
        "巢湖(对照,应仍浅蓝)": (117.50, 31.55),
    }
    for name, (lo, la) in targets.items():
        gx, gy = px(lo, la, gw, gh)
        mx, my = px(lo, la, N, N)
        fx, fy = px(lo, la, W, H)
        gs = gate_s[max(gy - 4, 0):gy + 5, max(gx - 4, 0):gx + 5]
        wn = water[max(fy - 8, 0):fy + 9, max(fx - 8, 0):fx + 9]
        ln = light[max(fy - 8, 0):fy + 9, max(fx - 8, 0):fx + 9]
        print("%-22s gate邻域均值 %.2f  mask隐藏 %d  邻域水面 %.2f  邻域浅蓝 %.2f"
              % (name, float(gs.mean()), int(hidden[my, mx]), float(wn.mean()), float(ln.mean())))

    # ---- 需求 3：道路遮罩实际救出的像素 ----
    rm = np.asarray(Image.open(os.path.join(A, "roadmask.png")).convert("L"))
    rescued = (mask_n > 127) & (rm <= 127)
    lab2, n2 = ndimage.label(rescued)
    sizes2 = ndimage.sum(rescued, lab2, range(1, n2 + 1)) if n2 else np.array([0])
    print("道路遮罩救出 px %d  连通块 %d  最大块 %d" % (int(rescued.sum()), n2, int(sizes2.max())))
    ys, xs = np.nonzero(rescued)
    if len(xs):
        lo = lon0 + xs / N * (lon1 - lon0)
        la = lat_top - ys / N * (lat_top - lat_bot)
        print("  救援范围 lon %.2f..%.2f  lat %.2f..%.2f" % (lo.min(), lo.max(), la.min(), la.max()))
        for cy in np.arange(27.5, 35.0, 0.5):
            for cx in np.arange(119.0, 123.5, 0.5):
                sel = (np.abs(lo - cx) < 0.25) & (np.abs(la - cy) < 0.25)
                if sel.sum() > 30:
                    print("  簇 (%.1f,%.1f) px %d" % (cx, cy, int(sel.sum())))


if __name__ == "__main__":
    main()
