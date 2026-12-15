# -*- coding: utf-8 -*-
"""第 13 组：加宽过渡带 + 平缓淡出曲线 + 图幅东缘收边。

背景（2026-12-15 第 12 组实测，reports/run19.log）：
  · 着色器改线性混色后 maxStep 107 → 93（判据 <80 仍红）；
  · 逐行剖面显示最陡的一段出现在**离岸 30~50 km** 处（颜色场线性斜率 + alpha 斜率叠加），
    而图幅东缘（lon 123.398）那一列海面离岸只有 2..168 km ⇒ 有些行「海岸离图幅边界仅 2 km」，
    浅蓝海面被图幅边界直接切断 ⇒ 这正是用户看到的「生硬明显的边界」的极端形态。

本组三处改动（全部在数据侧 build/make_sea.py）：
 1. D_COAST_KM 150 → 180：颜色带再加宽 20%（用户当面要求「浅蓝色过渡带增宽」）；
 2. D_FADE_KM 250 → 300：alpha 淡出带加长；
    淡出曲线由线性 t 改成 smoothstep(0,1,t)：两端斜率为 0，
    近岸（原先斜率最大处）变平，台阶被摊到整条带里；
 3. 新增 EDGE_FADE_KM = 25：按「到图幅东缘的距离」给 vis 乘一条收边曲线
    ⇒ 海面在图幅右边界前 25 km 就溶进画布背景，alpha → 0，
    无论该行海岸离图幅边界多近，都不会出现「浅蓝被图幅边界一刀切」。
    （东缘有海岸的窄行：整条海带都落在收边区内 ⇒ 不再出现被切断的浅蓝细条。）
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
    # 1) 颜色带加宽
    ("D_COAST_KM = 150.0    # 离岸多远完全变成深蓝（颜色带；图幅最东一列海面离岸最远 ~168 km ⇒ 取 150 让东缘化进背景）",
     "D_COAST_KM = 180.0    # 离岸多远完全变成深蓝（颜色带；第 13 组再加宽 20%，应用户「浅蓝过渡带增宽」）"),
    # 2) 淡出带加长
    ("D_FADE_KM = 250.0     # 离岸多远海域可见度降到 0（alpha 淡出带 ≈ 540 px；先变深色再渐隐 ⇒ 更缓）",
     "D_FADE_KM = 300.0     # 离岸多远海域可见度降到 0（alpha 淡出带 ≈ 650 px；第 13 组加长）\n"
     "EDGE_FADE_KM = 25.0   # 图幅东缘收边：海面在东边界前这么多 km 就溶进画布背景（alpha→0）"),
    # 3) 淡出曲线改 smoothstep（两端平缓）+ 东缘收边
    ("    t = np.clip(1.0 - d_coast / D_FADE_KM, 0.0, 1.0)\n"
     "    vis = np.where(sea_s, t ** VIS_GAMMA, 0.0)\n"
     "    vis = ndimage.gaussian_filter(vis, sigma=1.2)",
     "    t = np.clip(1.0 - d_coast / D_FADE_KM, 0.0, 1.0)\n"
     "    # 2026-12-15 第 13 组：淡出曲线由线性改成 smoothstep —— 两端斜率为 0，\n"
     "    # 近岸（原先最陡处）变平，台阶被摊进整条带里（探针 maxStep 93 → 目标 <80）。\n"
     "    vis = np.where(sea_s, smoothstep(0.0, 1.0, t) ** VIS_GAMMA, 0.0)\n"
     "    # 图幅东缘收边：按「到图幅东缘的距离」再乘一条曲线 ⇒ 海面在边界前溶进画布背景，\n"
     "    # 杜绝「海岸离图幅边界只有 2 km 的窄行，浅蓝海面被图幅边界一刀切」的硬边。\n"
     "    _xw = np.arange(w, dtype=np.float32)\n"
     "    _d_edge_km = (w - 1 - _xw) * (px_lon_km * DOWN)\n"
     "    _edge_fade = smoothstep(0.0, EDGE_FADE_KM, _d_edge_km)[None, :]\n"
     "    vis = vis * _edge_fade\n"
     "    vis = ndimage.gaussian_filter(vis, sigma=1.2)"),
]

for old, new in reps:
    o = nl(old)
    if o not in src:
        print("MISS: %s" % old.splitlines()[0][:80])
        sys.exit(2)
    cnt = src.count(o)
    src = src.replace(o, nl(new))
    print("HIT x%d : %s" % (cnt, old.splitlines()[0][:80]))

with io.open(P, "w", encoding="utf-8-sig", newline="") as f:
    f.write(src)
print("PATCH15 OK ->", P)
