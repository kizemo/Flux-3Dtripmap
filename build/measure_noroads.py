"""离线对比 atlas.jpg 与 atlas_noroads.jpg 的「公路色」像素，用两套口径：

strict —— 构建脚本口径（OSM Carto 公路填充/描边色）
loose  —— verify_basemap.mjs 口径（更宽，会把城市肌理/沙地也算进去）

输出写到 build/measure_noroads.txt
"""
import os

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "regions", "sh", "assets")


def strict(a):
    b, g, r = [a[..., i].astype(np.int16) for i in range(3)]
    return (r > 190) & (g > 110) & (g < 215) & (b < 175) & (r - b > 45)


def loose(a):
    b, g, r = [a[..., i].astype(np.int16) for i in range(3)]
    return (r > 185) & (g > 95) & (g < 215) & (b < 190) & (r - b > 38)


def main():
    src = cv2.imread(os.path.join(A, "atlas.jpg"), cv2.IMREAD_COLOR)
    nor = cv2.imread(os.path.join(A, "atlas_noroads.jpg"), cv2.IMREAD_COLOR)
    out = []
    out.append(f"size {src.shape[1]}x{src.shape[0]}")
    for name, fn in (("strict", strict), ("loose", loose)):
        a = int(fn(src).sum())
        b = int(fn(nor).sum())
        out.append(f"{name}: atlas={a} noroads={b} 残存={b / max(a, 1) * 100:.1f}%")
    # 变化图：只在公路走廊附近看
    diff = np.abs(src.astype(np.int16) - nor.astype(np.int16)).sum(axis=2)
    out.append(f"改动像素(>24)={(diff > 24).mean() * 100:.2f}%")
    open(os.path.join(ROOT, "build", "measure_noroads.txt"), "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
