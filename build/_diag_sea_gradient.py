# -*- coding: utf-8 -*-
"""需求 5 离线量化核验：海 → 内陆河流的过渡色带到底有多长、颜色怎么变。

数据来源（全部盘上回读，不引用任何摘要）：
  build/assets/sea.json   —— gradLoKm / gradHiKm / size
  build/assets/sea.png    —— R = 海域闸门 gate，G = 「到开阔海域的测地距离」归一化档
公式来源（build/app.js 片元着色器，269-299 行）：
  grad = seaF.g ; fade = smoothstep(0.3462, 1.0, grad) ; wcol = mix(深蓝, 河湖蓝, fade)
  seaAmt = wat * (1.0 - fade) ; alpha = (1 - m) * (1 - seaAmt)
输出：过渡带各距离段的实际像素占比 + 着色器色/透明度随距离的采样表。
"""
import json
import os

import numpy as np
from PIL import Image

A = r"G:\SH_tripmap\build\assets"
meta = json.load(open(os.path.join(A, "sea.json"), encoding="utf-8"))
W, H = meta["size"]
LO = float(meta["gradLoKm"])
HI = float(meta["gradHiKm"])

img = np.array(Image.open(os.path.join(A, "sea.png")).convert("RGB")).astype(np.int32)
R = img[:, :, 0]
G = img[:, :, 1]
gate = R > 127
water = G > 0                      # grad 只在水体像素上赋值
d = G / 255.0 * HI                 # 还原成「到开阔海域的公里数」

print("== sea.png 盘上事实 ==")
print("grid %dx%d   gradLoKm=%.0f  gradHiKm=%.0f   bytes=%d" % (W, H, LO, HI, meta["bytes"]))
print("gate px=%d (%.3f)   water px(grad>0)=%d   grad==0 px=%d"
      % (gate.sum(), gate.sum() / (W * H), water.sum(), int((G == 0).sum())))
if water.sum():
    print("water dist-to-sea km: p10=%.1f p50=%.1f p90=%.1f max=%.1f"
          % (np.percentile(d[water], 10), np.percentile(d[water], 50),
             np.percentile(d[water], 90), d[water].max()))

print("\n== 过渡带各距离段的水体像素分布（过渡带被拉长 ⇒ 每一段都有实体像素） ==")
edges = [0, 15, 30, 45, 60, 90, 120, 130, 131]
for a, b in zip(edges[:-1], edges[1:]):
    m = water & (d >= a) & (d < b)
    tag = ""
    if a == LO:
        tag = "  <= 过渡带起点(%.0f km)" % LO
    if a == 120:
        tag = "  <= 过渡带尾部"
    print("  %3d-%3d km : %8d px  (%5.2f%% of water)%s"
          % (a, b, int(m.sum()), 100.0 * m.sum() / max(1, water.sum()), tag))

band = water & (d >= LO) & (d < HI)
print("\n过渡带(%.0f-%.0f km)覆盖水体像素 = %d (%.2f%% of water)  ⇒ 带长 %.0f km"
      % (LO, HI, int(band.sum()), 100.0 * band.sum() / max(1, water.sum()), HI - LO))


def smoothstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


lo_n = LO / HI
print("\n== 着色器输出随距离变化（复刻 app.js 公式） ==  smoothstep 下沿 = %.4f (= %d/%d)" % (lo_n, LO, HI))
print("  距离km   grad    fade   水色RGB      角点alpha(wat=1)")
for km in [0, 15, 30, 45, 60, 75, 90, 110, 130]:
    g = km / HI
    fade = smoothstep(lo_n, 1.0, g)
    r = (0.070 + (0.160 - 0.070) * fade) * 255.0
    gg = (0.190 + (0.360 - 0.190) * fade) * 255.0
    b = (0.278 + (0.470 - 0.278) * fade) * 255.0
    print("  %5d  %.4f  %.4f   #%02x%02x%02x   %.4f"
          % (km, g, fade, int(round(r)), int(round(gg)), int(round(b)), fade))
print("\n说明：距离 <= %d km 时 fade=0 ⇒ 海面被画成页面背景深蓝且 alpha=0（透明）；" % LO)
print("      距离 >= %d km 时 fade=1 ⇒ 内陆河湖完全不透明（alpha=1）且呈河湖蓝；" % HI)
print("      两者之间 %.0f km 是连续过渡带（上一版是 60 km 硬切）。" % (HI - LO))
