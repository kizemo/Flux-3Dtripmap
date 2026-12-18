# -*- coding: utf-8 -*-
"""对比两张截图的整体亮度分布：判断 diag2 那张是不是抓到空画布。"""
from PIL import Image

for name in ("_r93_shot_default.png", "_r93_diag2_shot.png"):
    p = r"G:\SH_tripmap\build" + "\\" + name
    im = Image.open(p).convert("RGB")
    W, H = im.size
    dark = green = other = 0
    tot = 0
    for y in range(60, H - 40, 12):
        for x in range(300, 1210, 12):
            r, g, b = im.getpixel((x, y))
            tot += 1
            if r + g + b < 120:
                dark += 1
            elif g > r + 12 and g > b + 8:
                green += 1
            else:
                other += 1
    print(f"{name}: {W}x{H} sampled={tot} dark={dark} green={green} other={other}")
