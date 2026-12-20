# -*- coding: utf-8 -*-
"""生成 (1) 海域闸门场 regions/sh/assets/sea.png  (2) 5 小时范围遮罩 regions/sh/assets/mask.png

2026-12-16 用户需求：
  1. 海域不要浅蓝色，改用与「5 小时范围外」遮罩**完全相同**的深蓝（有 / 无遮罩时颜色一致）；
  2. 海岸、海岛边界细致处理：海岸线清晰、不混入浅蓝海色；靠近海岸的海岛 / 公路完整显示，不被遮罩盖掉；
  3. 范围外的湖、河流等不要显示。

做法：
  * 海域 = 「开放水域核心」∪ 核心周围 D_SEA_KM 内的水面。
      核心 = 水面离岸距离 > D_OPEN_KM 的连通块，且面积 ≥ 最大块的 CORE_MIN_FRAC。
      东海 / 黄海 / 杭州湾 / 长江口拿得到核心；太湖、巢湖、鄱阳湖、洪泽湖与长江上游
      拿不到核心（面积太小或根本不连通）⇒ 不算海，保持底图水色。
      （旧口径「与图幅边缘连通的水面」会把太湖 / 巢湖 / 鄱阳湖 / 洪泽湖 / 长江全部算进海，已弃用。）
  * 着色器里海域**不涂色，直接 alpha=0**，与遮罩区逐像素一样透出页面背景渐变
    ⇒ 需求 1 天然成立，且海域 / 遮罩之间没有任何硬边。
  * 岸线由**全分辨率**底图水色判据 wat 决定（1 texel ≈ 0.12 km），
    1/4 降采样的海闸门只负责「是不是海」，不再负责岸线
    ⇒ 海岸线是底图原始精度，不会把浅蓝渗到陆地（这正是上一轮 alpha=30 残留与海岸蓝线的成因）。
  * 遮罩 = 行政区并集 ∪ 填洞 ∪ 海岸带陆地救援
      （圈外**陆地** ∧ 距圈内 ≤ RESCUE_IN_KM ∧ 离海 ≤ RESCUE_SEA_KM）
    ⇒ 近岸海岛 / 公路不被遮罩盖掉（需求 2）；
    圈外**水面**（湖、河流）一律不救援 ⇒ 边界外的湖、河流不显示（需求 3）。

输出：regions/sh/assets/sea.png（R = 海域闸门）、sea.json、mask.png（255 = 范围外）、mask.json
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "regions", "sh", "assets")

DOWN = 4                 # 海域闸门场的降采样倍数（1/4 网格：1408 x 1664，约 0.52 km/px）
MASK_N = 4096            # 遮罩边长（与旧 buildMaskTexture 的 2048 同 UV 口径，分辨率翻倍）
D_OPEN_KM = 4.0          # 水面离岸距离 > 该值才算「开放水域核心」：窄河道 / 小湖拿不到核心
CORE_MIN_FRAC = 0.02     # 核心块面积 ≥ 最大块的该比例才保留（太湖 / 巢湖 / 鄱阳湖 / 洪泽湖都低于此）
D_SEA_KM = 14.0          # 核心向周围水面生长多远仍算海（覆盖全部近岸水域与长江口）
GATE_DILATE_PX = 2       # 闸门向外膨胀几格（≈1 km），保证全分辨率水面像素都拿得到 gate=1
RESCUE_IN_KM = 12.0       # 圈外陆地距圈内 ≤ 该值才救援（2026-12-16 用户需求 2：原来 None=不限，
                          # 救援带会一路铺到图幅底边，被底边水平切断 ⇒ 温州南界成一条直线）。
                          # 现限 12 km：只保留「贴着范围的近岸陆地 / 海岛」，范围边界重新由县域边界决定。
RESCUE_SEA_KM = 30.0     # 离海 ≤ 该值才救援（内陆圈外陆地保持遮罩）

# 2026-12-16 需求 2：窄海湾沿水面测地生长
D_WIDE_KM = 0.0          # 测地生长穿过全部水面。
                          # 2026-12-16 实测：设成 1.2 km（只穿宽水面）会把宁海湾 / 象山港湾顶 / 三门湾
                          # 这些**本身就窄**的海湾整条挡住 ⇒ 目标点仍是浅蓝（gate=0）。
                          # 放开后安全性由实测保证：太湖 / 巢湖 / 洪泽湖 / 鄱阳湖 / 长江南京段
                          # 在 1/4 网格上与海**不连通**（测地距离 INF），不会被吞进海。
D_GEO_KM = 60.0          # 测地距离上限（实测：象山港 / 宁海湾连通块上限 55.5 km，乐清湾 51.4 km）
GEO_FILL_PX = 4          # 抵达后把 4 格（≈2 km）内的水面一并并入（岸线贴边的窄水带）
GEO_MAX_ITERS = 800      # chamfer 传播轮数上限（每 4 轮查一次收敛，提前停）

# 2026-12-16 需求 5：海 → 内陆河流的过渡色带（渐变通道 G）
D_GRAD_LO = 45.0          # 过渡带起点：沿水面测地距离 45 km 以内仍算「海域」（透明）
D_GRAD_HI = 130.0         # 过渡带终点：130 km 处水面完全不透明（内陆河湖）
                          # 旧口径是 60 km 硬切（闸门到头突然变实色），现拉长到 85 km 的平滑带。

# 2026-12-16 需求 3：跨海公路救援
ROAD_RESCUE_KM = 150.0   # 跨海公路离范围内陆地 ≤ 该值才救援（且所在折线必须与范围内陆地相连）
ROAD_DILATE_PX = 3       # 公路栅格膨胀 3 px，保证 ribbon 整体落在可见区内


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def merc_y(lat):
    return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))


def _geodesic(src, passable, kx, ky, cap_km):
    """沿 passable 掩膜的 chamfer 测地距离（km），从 src 出发，上限 cap_km。"""
    kd = float(np.hypot(kx, ky))
    d = np.where(src, 0.0, np.inf).astype(np.float32)
    P = np.pad(d, 1, constant_values=np.inf)
    for it in range(GEO_MAX_ITERS):
        cur = P[1:-1, 1:-1]
        m = cur.copy()
        m = np.minimum(m, P[:-2, 1:-1] + ky)
        m = np.minimum(m, P[2:, 1:-1] + ky)
        m = np.minimum(m, P[1:-1, :-2] + kx)
        m = np.minimum(m, P[1:-1, 2:] + kx)
        m = np.minimum(m, P[:-2, :-2] + kd)
        m = np.minimum(m, P[:-2, 2:] + kd)
        m = np.minimum(m, P[2:, :-2] + kd)
        m = np.minimum(m, P[2:, 2:] + kd)
        m = np.where(passable | src, np.minimum(m, cap_km + 1.0), np.inf)
        if it % 4 == 3 and np.array_equal(m, cur):
            break
        P[1:-1, 1:-1] = m
    return P[1:-1, 1:-1]


def main():
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    region = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))
    img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
    W, H = img.size
    a = np.asarray(img, dtype=np.uint8)
    r = a[:, :, 0].astype(np.int16)
    b = a[:, :, 2].astype(np.int16)
    blue = (b - r).astype(np.float32)
    # 与着色器完全一致的蓝色判据：(base.b - base.r) * 255 与 base.b
    wat = smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)
    water = wat > 0.5
    del a, r, b, blue, wat
    print("atlas %dx%d  water frac %.4f" % (W, H, water.mean()))

    lon0, lon1 = elev["lon_left"], elev["lon_right"]
    lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
    u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
    v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
    v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)
    w, h = W // DOWN, H // DOWN
    mid_lat = (lat_top + lat_bot) / 2
    # 注意：这两个值是 **1/4 网格**每格多少 km（旧版把它当成全分辨率又乘了 DOWN ⇒ 距离被放大 4 倍）
    px_lon_km = (lon1 - lon0) * 111.32 * np.cos(np.radians(mid_lat)) / w
    px_lat_km = (lat_top - lat_bot) * 111.32 / h
    print("grid %dx%d  km/px lon %.4f lat %.4f" % (w, h, px_lon_km, px_lat_km))

    # ---------------- 海域 ----------------
    water_s = water.reshape(h, DOWN, w, DOWN).mean(axis=(1, 3)) > 0.5
    d_coast = ndimage.distance_transform_edt(water_s, sampling=(px_lat_km, px_lon_km))
    core = water_s & (d_coast > D_OPEN_KM)
    lab, n = ndimage.label(core)
    if n == 0:
        raise SystemExit("!! 没有开放水域核心，检查 D_OPEN_KM")
    sizes = ndimage.sum(core, lab, range(1, n + 1))
    big = float(sizes.max())
    keep_ids = [i + 1 for i in range(n) if sizes[i] >= CORE_MIN_FRAC * big]
    core_big = np.isin(lab, keep_ids)
    print("core comps %d  kept %d  largest px %d  core frac %.4f"
          % (n, len(keep_ids), int(big), core_big.mean()))
    del lab
    d_core = ndimage.distance_transform_edt(~core_big, sampling=(px_lat_km, px_lon_km))
    sea_s = water_s & (d_core <= D_SEA_KM)
    # 只保留与核心连通的部分（防止隔着一段陆地跳到别处的水面）
    lab2, n2 = ndimage.label(sea_s)
    keep2 = np.unique(lab2[core_big])
    keep2 = keep2[keep2 > 0]
    sea_s = np.isin(lab2, keep2)
    del lab2
    # 2026-12-16 需求 2：窄海湾（象山港 / 宁海湾 / 乐清湾）离核心的**欧氏**距离 > D_SEA_KM，
    # 虽与海连通却拿不到闸门 ⇒ 水面按底图水色画成浅蓝。补一条「沿水面测地生长」：
    #   · 穿过全部水面（D_WIDE_KM=0；曾试过「只穿宽水面」会把窄海湾整条挡住，已放开）；
    #   · 测地上限 D_GEO_KM（实测：象山港 / 宁海湾连通块上限 55.5 km，乐清湾 51.4 km；
    #     太湖 / 巢湖 / 洪泽湖 / 鄱阳湖 / 长江南京段在 1/4 网格上与海不连通 ⇒ 天然排除）；
    #   · 抵达后把 GEO_FILL_PX 格内的水面一并并入（岸线贴边的窄水带）。
    wide = water_s & (d_coast > D_WIDE_KM)
    # 2026-12-16 需求 5：测地传播上限提到 D_GRAD_HI，用来算「海 → 内陆」渐变档（下面的 grad 通道）；
    # D_GEO_KM 仍只决定「哪些窄海湾算海」，口径不变。
    geod = _geodesic(core_big, wide, px_lon_km, px_lat_km, D_GRAD_HI)
    reached = wide & (geod <= D_GEO_KM)
    near = ndimage.binary_dilation(reached, iterations=GEO_FILL_PX) & water_s
    _added = int((near & ~sea_s).sum())
    sea_s = sea_s | near
    print("geodesic sea: reached px %d  added px %d  sea frac %.4f"
          % (int(reached.sum()), _added, sea_s.mean()))
    gate = ndimage.binary_dilation(sea_s, iterations=GATE_DILATE_PX)
    print("sea frac %.4f  gate frac %.4f  (water frac %.4f)"
          % (sea_s.mean(), gate.mean(), water_s.mean()))
    _dc = d_coast[sea_s]
    print("d_coast(km) in sea: p50 %.1f p90 %.1f max %.1f"
          % (np.percentile(_dc, 50), np.percentile(_dc, 90), _dc.max()))
    # 海域里有没有被误吞的内陆大湖：列出「海」中离核心最远的水面
    _far = np.where(sea_s, d_core, 0.0)
    print("max d_core in sea = %.1f km (应 ≈ D_SEA_KM)" % _far.max())

    # 2026-12-16 需求 5：G 通道 = 「海 → 内陆」渐变档（沿水面测地距离归一化）。
    #   0 = 开放海域核心；1 = 内陆河湖（与海不连通 ⇒ 满档，着色器里完全不透明）。
    #   着色器在 D_GRAD_LO(45 km) → D_GRAD_HI(130 km) 之间做平滑过渡 ⇒ 过渡色带变长、颜色过渡更自然。
    grad = np.zeros((h, w), dtype=np.float32)
    fin = np.isfinite(geod)
    g_w = water_s & fin
    grad[g_w] = np.clip(geod[g_w] / D_GRAD_HI, 0.0, 1.0)
    grad[water_s & ~fin] = 1.0
    if water_s.any():
        print("grad: water frac %.4f  mean %.3f  p50 %.3f p90 %.3f"
              % (float((grad > 0).mean()), float(grad[water_s].mean()),
                 float(np.percentile(grad[water_s], 50)), float(np.percentile(grad[water_s], 90))))
    out = np.zeros((h, w, 3), dtype=np.uint8)
    out[:, :, 0] = np.where(gate, 255, 0)
    out[:, :, 1] = (grad * 255.0 + 0.5).astype(np.uint8)
    dst = os.path.join(A, "sea.png")
    Image.fromarray(out, "RGB").save(dst, optimize=True)

    # ---------------- 遮罩 ----------------
    N = MASK_N
    m = Image.new("L", (N, N), 0)
    dr = ImageDraw.Draw(m)
    for u in region["units"]:
        for ring in u.get("polygons", []):
            pts = [(((p[0] + 180) / 360 - u0) / (u1 - u0) * N,
                    (0.5 - merc_y(p[1]) / (2 * np.pi) - v0) / (v1 - v0) * N) for p in ring]
            if len(pts) >= 3:
                dr.polygon(pts, fill=255)
    inside = np.asarray(m, dtype=np.uint8) > 127
    # 边界内空洞回填：被范围完全包围的飞地一律算作范围内（与 app.js fillEnclosedHoles 同口径）
    lab3, n3 = ndimage.label(~inside)
    border = np.unique(np.concatenate([lab3[0, :], lab3[-1, :], lab3[:, 0], lab3[:, -1]]))
    border = border[border > 0]
    outside = np.isin(lab3, border)
    hole_filled = int((~inside & ~outside).sum())
    inside2 = ~outside
    del lab3
    print("mask %dx%d  inside frac %.4f  holeFilled px %d" % (N, N, inside2.mean(), hole_filled))

    # 海岸带陆地救援（在 1/4 网格上算距离场，再放大回遮罩分辨率）
    ins_s = np.asarray(Image.fromarray((inside2 * 255).astype(np.uint8))
                       .resize((w, h), Image.BILINEAR)) > 127
    land_s = ~water_s
    d_in = ndimage.distance_transform_edt(~ins_s, sampling=(px_lat_km, px_lon_km))
    d_sea = ndimage.distance_transform_edt(~sea_s, sampling=(px_lat_km, px_lon_km))
    out_land = (~ins_s) & land_s
    # 2026-12-17：救援带只保留**海岛**。
    # 根因：原口径「圈外陆地 ∧ 离海 ≤30 km ∧ 距圈内 ≤12 km」会把温州以南的福建海岸整条带出来
    # （= 遮罩区里的飞地，连带上面的公路网）。圈外陆地只要和大陆连成一片就不是海岛，一律不救援。
    # 大陆 / 海岛判定（在全分辨率上判，避免 1/4 网格把窄水道糊死）。
    # 直接 label 会把被江河切碎的大陆块误判成海岛（r86 实测 island frac 0.3529，
    # 结果连云港一带 1.4 万 px 的大陆延伸被当成海岛放出来）。
    # 所以先按 BRIDGE_PX 做一次「膨胀连通」把窄水道桥接掉，再取连通块：
    # 桥接后最大的块、以及任何 > MAIN_MIN_PX 的块算大陆，其余才算海岛。
    BRIDGE_PX = 10          # ≈1.3 km，桥接宽度 ≤ 2.6 km 的江面 / 河道
    MAIN_MIN_PX = 150000    # ≈2500 km²，超过即视为大陆（舟山岛 ≈3 万 px，仍算海岛）
    land_full = ~water
    # 注意：EDT(land) 给出的是「离水多近」＝腐蚀；要用 EDT(water) 才能得到膨胀（陆地外扩 BRIDGE_PX）。
    bridge = land_full | (ndimage.distance_transform_edt(water) <= BRIDGE_PX)
    lab_l, n_l = ndimage.label(bridge)
    main_mask = np.zeros(n_l + 1, dtype=bool)
    if n_l > 0:
        sizes_l = np.bincount(lab_l.ravel())[1:]
        main_mask[1:] = sizes_l > MAIN_MIN_PX
        main_mask[1 + int(np.argmax(sizes_l))] = True
    island_full = land_full & ~main_mask[lab_l]
    island_s = island_full.reshape(h, DOWN, w, DOWN).mean(axis=(1, 3)) > 0.5
    print("land comps %d  main land frac %.4f  island frac %.4f  (bridge %d px, main>=%d px)"
          % (n_l, float(land_full.mean() - island_full.mean()), float(island_full.mean()),
             BRIDGE_PX, MAIN_MIN_PX))
    del island_full, land_full, bridge, lab_l, main_mask
    print("圈外陆地 (1/4 grid) px %d  frac %.4f" % (int(out_land.sum()), out_land.mean()))
    for _din in (15.0, 40.0, None):
        for _dsea in (15.0, 30.0, 50.0):
            _m = out_land & (d_sea <= _dsea)
            if _din is not None:
                _m &= (d_in <= _din)
            print("  rescue d_in<=%-4s d_sea<=%4.0f : px %7d  frac %.4f"
                  % (str(_din), _dsea, int(_m.sum()), _m.mean()))
    rescue_s = out_land & island_s & (d_sea <= RESCUE_SEA_KM)
    if RESCUE_IN_KM is not None:
        rescue_s &= (d_in <= RESCUE_IN_KM)
    print("rescue (1/4 grid) px %d  frac %.4f  [仅海岛；大陆延伸已剔除 %d px]"
          % (int(rescue_s.sum()), rescue_s.mean(), int((out_land & ~island_s & (d_sea <= RESCUE_SEA_KM)).sum())))
    _ys, _xs = np.nonzero(rescue_s)
    if len(_xs):
        print("rescue bbox: x %d..%d (%.2f..%.2f E)  y %d..%d (%.2f..%.2f N)" % (
            _xs.min(), _xs.max(), lon0 + _xs.min() / w * (lon1 - lon0), lon0 + _xs.max() / w * (lon1 - lon0),
            _ys.min(), _ys.max(), lat_top - _ys.min() / h * (lat_top - lat_bot),
            lat_top - _ys.max() / h * (lat_top - lat_bot)))
    rescue_up = np.asarray(Image.fromarray((rescue_s * 255).astype(np.uint8))
                           .resize((N, N), Image.BILINEAR)) > 127
    # 救援区再与「全分辨率陆地」取交集：放大后的救援带不能把圈外的湖 / 河流带出来（需求 3）
    land_n = np.asarray(Image.fromarray((~water).astype(np.uint8) * 255)
                        .resize((N, N), Image.BILINEAR)) > 127
    # 救援带不得把范围推到图幅边缘：否则范围会被图幅边水平切断
    # （2026-12-16 实测：救援带填满了底边最后 5px，_probe_mask_south B2 从 8/8 掉到 7/8）
    BORDER_MARGIN_PX = 16      # ≈3 km（遮罩 4096 px 覆盖 7.8° ≈ 0.19 km/px）
    rescue_up[:BORDER_MARGIN_PX, :] = False
    rescue_up[-BORDER_MARGIN_PX:, :] = False
    rescue_up[:, :BORDER_MARGIN_PX] = False
    rescue_up[:, -BORDER_MARGIN_PX:] = False
    rescue_up &= land_n & (~inside2)
    final_inside = inside2 | rescue_up
    # 2026-12-16：把「海岸救援带」与「界内飞地」两段单独出图，供门禁判定「圈外但可见」是否合法。
    #   rescue.png = 255：该像素属于海岸带救援（圈外陆地 ∧ 离海 ≤ RESCUE_SEA_KM）
    #   hole.png   = 255：该像素属于界内飞地（被区域完全包围的空洞，make_sea.py:207 的 holeFilled）
    #   两个文件只给门禁用：build_html.py 按文件名取资产、不扫目录 ⇒ 不会内嵌进 HTML。
    Image.fromarray(np.where(rescue_up, 255, 0).astype(np.uint8), "L").save(
        os.path.join(A, "rescue.png"), optimize=True)
    hole_band = inside2 & ~inside
    Image.fromarray(np.where(hole_band, 255, 0).astype(np.uint8), "L").save(
        os.path.join(A, "hole.png"), optimize=True)
    print("rescue band px %d  hole band px %d" % (int(rescue_up.sum()), int(hole_band.sum())))
    outm = np.where(final_inside, 0, 255).astype(np.uint8)   # 255 = 范围外（与旧 buildMaskTexture 一致）
    dstm = os.path.join(A, "mask.png")
    Image.fromarray(outm, "L").save(dstm, optimize=True)
    ratio = float((outm == 255).mean())
    print("mask written: outside ratio %.4f  bytes %d" % (ratio, os.path.getsize(dstm)))

    # ---------------- 道路专用遮罩 roadmask.png ----------------
    # 2026-12-16 需求 3：连接大陆与海岛、海岛之间的公路必须完整显示。
    # 根因：道路片元着色器按 uMask 裁剪，而跨海桥 / 堤所在海面属「范围外」(mask=255) ⇒ 整段被裁掉。
    # 做法：另出一张**只给道路层**用的遮罩 —— 范围内陆地照旧可见，另外把
    #   「压在海闸门水面 ∧ 所在折线至少有一个顶点落在范围内陆地 ∧ 离范围内陆地 ≤ ROAD_RESCUE_KM」
    # 的公路栅格置为可见。不动 mask.png ⇒ 圈外陆地 / 湖河不会被带出来。
    roads_p = os.path.join(A, "roads.json")
    rm_stats = {"polylines": 0, "connected": 0, "rescuePx": 0}
    if os.path.exists(roads_p):
        import base64
        import struct
        rj = json.load(open(roads_p, encoding="utf-8"))
        raw = base64.b64decode(rj["data"])
        q = float(rj["meta"].get("quant", 10000))
        allimg = Image.new("L", (N, N), 0)
        conimg = Image.new("L", (N, N), 0)
        da = ImageDraw.Draw(allimg)
        dc = ImageDraw.Draw(conimg)
        p = 0
        nb = len(raw)
        n_poly = 0
        n_conn = 0
        while p + 12 <= nb:
            ci, cnt = struct.unpack_from("<HH", raw, p)
            qx, qy = struct.unpack_from("<ii", raw, p + 4)
            p += 12
            lons = [qx / q]
            lats = [qy / q]
            for _ in range(1, cnt):
                if p + 4 > nb:
                    break
                dx, dy = struct.unpack_from("<hh", raw, p)
                p += 4
                qx += dx
                qy += dy
                lons.append(qx / q)
                lats.append(qy / q)
            if len(lons) < 2:
                continue
            xs = (np.asarray(lons) + 180.0) / 360.0
            xs = (xs - u0) / (u1 - u0) * N
            ys = (0.5 - merc_y(np.asarray(lats)) / (2 * np.pi) - v0) / (v1 - v0) * N
            xs = np.clip(xs, 0, N - 1)
            ys = np.clip(ys, 0, N - 1)
            px = list(zip(xs.tolist(), ys.tolist()))
            da.line(px, fill=255, width=1)
            n_poly += 1
            ix = np.clip(xs.astype(np.int64), 0, N - 1)
            iy = np.clip(ys.astype(np.int64), 0, N - 1)
            if bool(final_inside[iy, ix].any()):
                dc.line(px, fill=255, width=1)
                n_conn += 1
        road_all = np.asarray(allimg, dtype=np.uint8) > 127
        road_con = np.asarray(conimg, dtype=np.uint8) > 127
        gate_up = np.asarray(Image.fromarray((gate * 255).astype(np.uint8))
                             .resize((N, N), Image.BILINEAR)) > 127
        # 2026-12-17：跨海公路只保留「两端都落在可见陆地上、且全程不碰被遮罩陆地」的段。
        # 根因：原口径「压海面 ∧ 离范围内陆地 ≤ ROAD_RESCUE_KM(150 km)」会把通向被遮罩陆地的沿海公路
        # 整段放出来（温州南部遮罩区里那一片公路网就是这么来的）。改为按**连通段**判定：
        #   候选 = 落在可见区之外的公路栅格（压海面，或压在被遮罩的陆地上）
        #   丢弃：段的外圈碰到被遮罩陆地（这条路通向 / 沿着看不见的陆地）
        #   保留：段的外圈在 ≥2 个互不相连的位置碰到可见陆地（= 海岛 ↔ 大陆 / 海岛 ↔ 海岛）
        vis_land = final_inside & land_n
        hid_land = (~final_inside) & land_n
        cand = road_all & (~final_inside)
        st3 = np.ones((3, 3), dtype=bool)
        lab_r, n_r = ndimage.label(cand, structure=st3)
        keep_r = np.zeros_like(cand)
        n_hidden = n_single = n_keep = 0
        for i, sl in enumerate(ndimage.find_objects(lab_r), start=1):
            if sl is None:
                continue
            ys, xs = sl
            y0, y1 = max(0, ys.start - 3), min(N, ys.stop + 3)
            x0, x1 = max(0, xs.start - 3), min(N, xs.stop + 3)
            m = lab_r[y0:y1, x0:x1] == i
            ring = ndimage.binary_dilation(m, structure=st3, iterations=2) & ~m
            if (ring & hid_land[y0:y1, x0:x1]).any():
                n_hidden += 1
                continue
            _, nv = ndimage.label(ring & vis_land[y0:y1, x0:x1], structure=st3)
            if nv >= 2:
                keep_r[y0:y1, x0:x1] |= m
                n_keep += 1
            else:
                n_single += 1
        del lab_r
        print("road stretches outside range: %d  kept(两端可见陆地) %d  dropped(通向被遮陆地) %d  dropped(单端/悬空) %d"
              % (n_r, n_keep, n_hidden, n_single))
        print("road over sea (connected only) px %d" % int((road_con & gate_up & ~final_inside).sum()))
        rescue_road = ndimage.binary_dilation(keep_r, iterations=ROAD_DILATE_PX)
        rm_visible = final_inside | rescue_road
        rm_stats = {"polylines": n_poly, "connected": n_conn, "rescuePx": int(rescue_road.sum()),
                    "stretches": int(n_r), "keptStretches": int(n_keep),
                    "droppedHiddenLand": int(n_hidden), "droppedSingleAnchor": int(n_single)}
        print("roadmask: polylines %d  connected %d  rescue px %d"
              % (n_poly, n_conn, int(rescue_road.sum())))
    else:
        print("!! 缺 roads.json：roadmask 退化为 mask（跨海公路仍会被裁）")
        rm_visible = final_inside
    outr = np.where(rm_visible, 0, 255).astype(np.uint8)
    dstr = os.path.join(A, "roadmask.png")
    Image.fromarray(outr, "L").save(dstr, optimize=True)
    print("roadmask written: hidden ratio %.4f  bytes %d"
          % (float((outr == 255).mean()), os.path.getsize(dstr)))
    json.dump({"built": "make_sea.py", "size": [N, N],
               "rescueKm": ROAD_RESCUE_KM, "dilatePx": ROAD_DILATE_PX,
               "bytes": os.path.getsize(dstr), **rm_stats},
              open(os.path.join(A, "roadmask.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    meta = {
        "built": "make_sea.py (2026-12-16 海域透明化 + 海岸带陆地救援)",
        "size": [w, h], "down": DOWN,
        "dOpenKm": D_OPEN_KM, "dSeaKm": D_SEA_KM, "coreMinFrac": CORE_MIN_FRAC,
        "gradLoKm": D_GRAD_LO, "gradHiKm": D_GRAD_HI,
        "gateDilatePx": GATE_DILATE_PX,
        "rescueInKm": RESCUE_IN_KM, "rescueSeaKm": RESCUE_SEA_KM,
        "kmPerPx": [round(px_lon_km, 4), round(px_lat_km, 4)],
        "waterFrac": round(float(water_s.mean()), 4),
        "seaFrac": round(float(sea_s.mean()), 4),
        "gateFrac": round(float(gate.mean()), 4),
        "coreFrac": round(float(core_big.mean()), 4),
        "coreComps": int(n), "coreKept": len(keep_ids),
        "bytes": os.path.getsize(dst),
    }
    json.dump(meta, open(os.path.join(A, "sea.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    mmeta = {
        "built": "make_sea.py", "size": [N, N],
        "holeFilled": hole_filled,
        "outsideRatio": round(ratio, 4),
        "rescuePx": int(rescue_up.sum()),
        "rescueInKm": RESCUE_IN_KM, "rescueSeaKm": RESCUE_SEA_KM,
        "bytes": os.path.getsize(dstm),
    }
    json.dump(mmeta, open(os.path.join(A, "mask.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(mmeta, ensure_ascii=False))


if __name__ == "__main__":
    main()
