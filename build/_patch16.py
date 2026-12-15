# -*- coding: utf-8 -*-
"""第 14 组：海标记（sea.png 的 R 通道）由高斯模糊改为「离岸距离斜坡」。

背景（2026-12-15 run10~run20）：verify_iso 的判据
    'outside region renders transparent (alpha=0, 透出画布背景)'
一直判红（alpha 列表里有一个 67 —— 一个「圈外沿海陆地」片元带着 26% 的海色 alpha）。
根因不是遮罩，是**海标记的模糊尾巴**：
    flag = np.where(sea_s, gaussian_filter(sea_s, sigma=0.8), 0.0)
`sea_s` 是 1/4 降采样网格，单元边界上「一半水一半陆」的格子整体判成海，
高斯模糊再把 0.2~0.5 的海标记漫进相邻陆地块 ⇒ 陆地块的片元 alpha≠0
⇒ 视觉上就是海岸线上残留一条蓝色细线。

改成按离岸距离线性起坡：
    flag = clip(d_coast / (2.5 * 每格 km), 0, 1)
陆地块 d_coast = 0 ⇒ flag 严格为 0（不再含糊）；海侧约 5 km 内线性升到 1，
近岸过渡与原来的高斯模糊同量级，不改变浅蓝带的观感。
"""
import io
import os
import sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_sea.py")

with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"


def nl(t):
    return t.replace("\n", EOL)


reps = [
    ("    flag = np.where(sea_s, ndimage.gaussian_filter(sea_s.astype(np.float32), sigma=0.8), 0.0)",
     "    # 2026-12-15 第 14 组：海标记改成「离岸距离斜坡」，不再用高斯模糊 ——\n"
     "    # 高斯模糊的尾巴会漫到陆地块（降采样网格里「一半水一半陆」的格子整体判成海，\n"
     "    # 模糊再把 0.2~0.5 的海标记染到相邻陆地）⇒ 圈外沿海陆地片元 alpha≠0\n"
     "    # ⇒ 门禁「outside region renders transparent」自 run10 起一直判红（alpha=67），\n"
     "    # 视觉上就是海岸线上残留一条蓝色细线。\n"
     "    # 现在：陆地块 d_coast=0 ⇒ flag 严格为 0；海侧约 5 km 内线性升到 1。\n"
     "    _px_km_grid = px_lat_km * DOWN\n"
     "    flag = np.where(sea_s, np.clip(d_coast / (2.5 * _px_km_grid), 0.0, 1.0), 0.0)"),
]

for old, new in reps:
    o = nl(old)
    if o not in src:
        print("MISS: %s" % old.strip()[:90])
        sys.exit(2)
    cnt = src.count(o)
    src = src.replace(o, nl(new))
    print("HIT x%d : %s" % (cnt, old.strip()[:90]))

with io.open(P, "w", encoding="utf-8-sig", newline="") as f:
    f.write(src)
print("PATCH16 OK ->", P)
