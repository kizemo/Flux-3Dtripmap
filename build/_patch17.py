# -*- coding: utf-8 -*-
"""第 15 组：海域 alpha 再乘一次底图全分辨率水色判据（只作用于紧贴海岸的一圈）。

背景（2026-12-15 run21）：第 14 组把海标记改成「离岸距离斜坡」后，
verify_iso 的「outside region renders transparent」判据的 alpha 从 67 降到 30，
但仍 > 2。剩下的 30 来自**纹理双线性插值**：海标记纹理的陆地块是 0、海地块是 ~0.5，
插值把海标记渗到陆地块上（着色器采样点正好压在单元边界上）。

修法：alpha 通道再乘一次**底图全分辨率**的水色判据 `wat`（着色器里本来就按整张底图算的）：

    float seaEdge = smoothstep(0.55, 0.9, seaR);   // 只在紧贴海岸（离岸 <5 km）才 <1
    float seaAlpha = seaAmt * seaVis * mix(wat, 1.0, seaEdge);

- 陆地块：wat=0 ⇒ alpha 严格为 0（圈外沿海陆地透出画布背景，没有蓝色细线）；
- 近岸真实水面：wat=1 ⇒ 不受影响；
- 外海：seaR=1 ⇒ seaEdge=1 ⇒ 乘子恒为 1 ⇒ **不会**重蹈第 7 组「远海 wat=0 ⇒ alpha 一刀切」的覆辙
  （第 7 组的根因是外海在 atlas 里根本没有水色；现在只有离岸 5 km 以内才看 wat）。
"""
import io
import os
import sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.js")

with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"


def nl(t):
    return t.replace("\n", EOL)


reps = [
    ("        float seaAlpha = seaAmt * seaVis;",
     "        // 2026-12-15 第 15 组：alpha 再乘一次底图全分辨率水色判据 wat（只在离岸 5 km 内生效）。\n"
     "        // 海标记纹理是 1/4 降采样 + 双线性插值 ⇒ 海标记会渗到陆地块上，\n"
     "        // 圈外沿海陆地片元 alpha≠0（门禁「outside region renders transparent」自 run10 起一直红，\n"
     "        // 视觉上就是海岸线残留一条蓝色细线）。\n"
     "        // seaR≈1（外海）⇒ 乘子恒为 1，不会重蹈第 7 组「远海 wat=0 ⇒ alpha 一刀切」的覆辙。\n"
     "        float seaEdge = smoothstep(0.55, 0.9, seaR);\n"
     "        float seaAlpha = seaAmt * seaVis * mix(wat, 1.0, seaEdge);"),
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
print("PATCH17 OK ->", P)
