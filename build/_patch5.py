# -*- coding: utf-8 -*-
"""2026-12-15 需求3 第二轮修正（依据 _probe_round 实测）。

实测（探针 v3，纯净画布）：
  y=300 浅蓝边缘x=916  最大相邻块Δ=69  过渡带宽=664px
  y=380 浅蓝边缘x=980  最大相邻块Δ=74  过渡带宽=504px
  y=460 浅蓝边缘x=1036 最大相邻块Δ=78  过渡带宽=200px
  y=540 浅蓝边缘x=1116 最大相邻块Δ=79  过渡带宽=24px   ← FAIL（需 ≥30px）
  y=620 浅蓝边缘x=1124 最大相邻块Δ=55  过渡带宽=24px   ← FAIL
  ⇒ 「相邻 8px 块 Δ<80」已过；只剩「过渡带宽度」不达标。

原因（像素级对照）：
  淡出场 vis 原式带了「开放水域权重」因子 openw（离外海核心越远权重越低）。
  舟山岛链一带的水道离外海核心 >12 km ⇒ openw≈0 ⇒ 范围边界处 alpha 由 1 直接掉到 0，
  又切出一条硬边（x=1100 的 (97,155,178) → x=1140 的 (14,35,53)，40px 内 Δ=328）。
  开阔海面（y=300/380/460）openw≈1，所以那三行是连续的。

修正：
  1) vis 只按「到 5 小时范围边界的距离」淡出，**不再乘 openw** —— 边界处 vis=1，
     与范围内的海面完全连续，这正是「浅蓝 ↔ 遮罩深蓝」不出现硬边的充要条件。
     openw 保留为诊断量（打印统计），不参与 alpha。
  2) D_FADE_KM 由 55 → 90：淡出带加宽，过渡带（浅蓝 → 深蓝）实测宽度 ≈ 0.185×D_FADE km，
     90 km 对应约 26 km ≈ 60+ px，稳定超过 30px 门槛；相邻 8px 块落差同时降到 ~35。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "build", "make_sea.py")


def read_text(p):
    with open(p, "rb") as f:
        b = f.read()
    bom = b.startswith(b"\xef\xbb\xbf")
    if bom:
        b = b[3:]
    crlf = b"\r\n" in b
    return b.decode("utf-8").replace("\r\n", "\n"), bom, crlf


def write_text(p, t, bom, crlf):
    if crlf:
        t = t.replace("\n", "\r\n")
    b = t.encode("utf-8")
    if bom:
        b = b"\xef\xbb\xbf" + b
    with open(p, "wb") as f:
        f.write(b)


def sub(t, old, new, n, tag):
    c = t.count(old)
    if c != n:
        sys.exit("MISS %s: expect %d got %d" % (tag, n, c))
    return t.replace(old, new)


t, bom, crlf = read_text(P)

t = sub(t,
        "D_FADE_KM = 55.0      # 越过「5 小时范围」边界后，海面可见度线性降到 0 的距离\n",
        "D_FADE_KM = 90.0      # 越过「5 小时范围」边界后，海面可见度线性降到 0 的距离（带宽要够，见补丁说明）\n",
        1, "fade-km")

t = sub(t,
        "    # 开放水域权重：外海核心（局部水面宽于 D_OPEN_KM）为 1；近岸浅滩离核心只有几公里，\n"
        "    # 也算开放海域（不再在离岸 2.5 km 处出现一刀切）；离核心越远越可能是窄河道，\n"
        "    # 权重平滑降到 0，圈外不再冒出蓝色细线。\n"
        "    core = sea_s & (d_coast > D_OPEN_KM)\n"
        "    d_core = ndimage.distance_transform_edt(~core, sampling=(px_lat_km, px_lon_km))\n"
        "    openw = np.clip((D_OPEN_FAR_KM - d_core) / (D_OPEN_FAR_KM - D_OPEN_NEAR_KM), 0.0, 1.0)\n"
        "    # 海域可见度：范围内 = 1；范围外按「到 5 小时范围边界的距离」线性淡出。\n"
        "    # 这一步才是「浅蓝海域 ↔ 遮罩深蓝」不出现一刀切硬边的原因：边界处连续、无跳变。\n"
        "    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km, px_lon_km))\n"
        "    vis = np.where(sea_s, np.clip(1.0 - d_outside / D_FADE_KM, 0.0, 1.0) * openw, 0.0)\n",
        "    # 开放水域权重（诊断量，不参与 alpha）：外海核心 = 1，窄河道 → 0。\n"
        "    # 2026-12-15 实测：把它乘进 vis 会在舟山岛链一带把「范围边界」重新切成硬边\n"
        "    # （探针 y=540/620 过渡带只有 24px），因此 vis 只按「到范围边界的距离」淡出。\n"
        "    core = sea_s & (d_coast > D_OPEN_KM)\n"
        "    d_core = ndimage.distance_transform_edt(~core, sampling=(px_lat_km, px_lon_km))\n"
        "    openw = np.clip((D_OPEN_FAR_KM - d_core) / (D_OPEN_FAR_KM - D_OPEN_NEAR_KM), 0.0, 1.0)\n"
        "    # 海域可见度：范围内 = 1；范围外按「到 5 小时范围边界的距离」线性淡出（D_FADE_KM）。\n"
        "    # 边界处 vis = 1 ⇒ 与范围内的海面完全连续；边界外逐步降到 0 ⇒ 浅蓝溶进遮罩深蓝。\n"
        "    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km, px_lon_km))\n"
        "    vis = np.where(sea_s, np.clip(1.0 - d_outside / D_FADE_KM, 0.0, 1.0), 0.0)\n",
        1, "vis-field")

write_text(P, t, bom, crlf)
print("patched make_sea.py (D_FADE 90km, vis 不再乘 openw)")
