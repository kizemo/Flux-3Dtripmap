# -*- coding: utf-8 -*-
"""读 diag2 截图在 3 个诊断点上的合成像素，和 GL 读数对照。"""
import sys

try:
    from PIL import Image
except Exception as e:
    print("NO_PIL", e)
    sys.exit(2)

PTS = [(1006, 459), (841, 800), (988, 781)]
GL = {(1006, 459): (123, 152, 106), (841, 800): (91, 120, 88), (988, 781): (129, 153, 105)}

im = Image.open(r"G:\SH_tripmap\build\_r93_diag2_shot.png").convert("RGB")
print("size =", im.size)
for (x, y) in PTS:
    px = im.getpixel((x, y))
    print(f"({x},{y}) composite={px} gl={GL[(x, y)]} delta={max(abs(px[i]-GL[(x,y)][i]) for i in range(3))}")
