# -*- coding: utf-8 -*-
"""生成东侧海域的「近岸浅蓝 → 深海深蓝」渐变场（供地形片元着色器使用）。

背景（2026-12-15 用户需求）：地图东侧海域靠近海岸线的区域要显示为浅蓝色，
与岛屿 / 海岸形成明显对比，并逐渐过渡到与「5 小时范围外」深蓝遮罩一致的深蓝，
避免海域与遮罩之间出现硬边。

做法：
  1. 从地图模式底图 atlas_clean.jpg 按**与着色器完全一致**的蓝色判据取水面；
  2. 连通域分析：只保留与图幅边缘连通的水面（即外海 + 与之连通的江口 / 大河），
     内陆湖库（太湖、巢湖等）不参与，保持原有水色；
  3. 距离变换得到 d_coast（到最近陆地的距离，单位 km）；
  4. field = clip(1 - d_coast / D_COAST_KM) ∈ [0,1]（近岸浅蓝、离岸渐深）；
     另算「开放水域」权重：外海核心（局部水面宽于 D_OPEN_KM）+ 近岸浅滩 = 1，
     窄河道（长江上游等）平滑降到 0。
  5. 海域可见度 vis：范围内 = 1；范围外按「到 5 小时范围边界的距离」线性淡出
     （D_FADE_KM 内降到 0）⇒ 浅蓝海域溶进遮罩深蓝，边界处连续、没有硬边。
  6. 输出 1/4 分辨率 RGB PNG：R = 海域标记（0/255，轻微抗锯齿），
     G = field * 255，B = vis * 255。由 build_html.py 以 window.__SEA 注入。
     着色器：颜色 = mix(深蓝, 浅蓝, smoothstep(G))；alpha = B
     ⇒ 海域在圈外按离边界距离淡出，溶进画布深蓝背景，没有硬边。

输出：build/assets/sea.png 与 build/assets/sea.json（统计与参数）。
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")

D_COAST_KM = 180.0    # 离岸多远完全变成深蓝（颜色带；第 13 组再加宽 20%，应用户「浅蓝过渡带增宽」）
D_FLAT_KM = 15.0     # （已弃用：第 8 组起 alpha 淡出改为单段线性）
D_FADE_KM = 300.0     # 离岸多远海域可见度降到 0（alpha 淡出带 ≈ 650 px；第 13 组加长）
EDGE_FADE_KM = 25.0   # 图幅东缘收边：海面在东边界前这么多 km 就溶进画布背景（alpha→0）
D_BOUND_KM = 120.0    # （已弃用：第 10 组起颜色/可见度统一由离岸距离场驱动）
                      # 2026-12-15：距离场此前在 1/4 降采样网格上算却按全分辨率像素给 sampling
                      #           ⇒ 所有 km 距离被低估 4 倍，已修正（sampling 乘 DOWN）
VIS_GAMMA = 1.0      # 淡出曲线幂指数（平台段之后用线性即可；γ=2 用于无平台的旧方案）
D_OPEN_KM = 2.5       # 「到岸距离」超过该值才算开放水域核心（外海核心）；窄河道没有核心
D_OPEN_NEAR_KM = 4.0  # 离开放水域核心多近仍算「海」（近岸浅滩属于海）
D_OPEN_FAR_KM = 12.0  # 离核心更远就逐渐判定为窄河道，圈外不再显示蓝线
DOWN = 4              # 距离场降采样倍数（1/4 分辨率足够平滑）


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def main():
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    region = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))
    img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
    W, H = img.size
    a = np.asarray(img, dtype=np.uint8)
    r = a[:, :, 0].astype(np.int16)
    b = a[:, :, 2].astype(np.int16)
    blue = (b - r)                       # 着色器里是 (base.b - base.r) * 255
    wat = smoothstep(6.0, 26.0, blue.astype(np.float32)) * smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)
    water = wat > 0.5
    print("atlas %dx%d  water frac %.4f" % (W, H, water.mean()))

    # ---- 海域 = 与图幅边缘连通的水面 ----
    lab, n = ndimage.label(water)
    edge = np.unique(np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]]))
    edge = edge[edge > 0]
    sea = np.isin(lab, edge)
    del lab
    print("components %d  sea-touching %d  sea frac %.4f" % (n, len(edge), sea.mean()))

    # ---- 5 小时范围遮罩（与 app.js buildMaskTexture 同一套投影）----
    R_EARTH = 6371.0

    def merc_y(lat):
        return np.log(np.tan(np.pi / 4 + lat * np.pi / 360))

    lon0, lon1 = elev["lon_left"], elev["lon_right"]
    lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
    u0, u1 = (lon0 + 180) / 360, (lon1 + 180) / 360
    v0 = 0.5 - merc_y(lat_top) / (2 * np.pi)
    v1 = 0.5 - merc_y(lat_bot) / (2 * np.pi)
    w, h = W // DOWN, H // DOWN
    m = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(m)
    for u in region["units"]:
        for ring in u.get("polygons", []):
            pts = [(((p[0] + 180) / 360 - u0) / (u1 - u0) * w,
                    (0.5 - merc_y(p[1]) / (2 * np.pi) - v0) / (v1 - v0) * h) for p in ring]
            if len(pts) >= 3:
                dr.polygon(pts, fill=255)
    inside = np.asarray(m, dtype=np.uint8) > 127
    print("region inside frac (1/%d res) %.4f" % (DOWN, inside.mean()))

    # ---- 降采样到 1/4，再做距离变换 ----
    sea_s = sea.reshape(h, DOWN, w, DOWN).mean(axis=(1, 3)) > 0.5
    # 每像素地面距离（km）：经度方向随纬度收缩，取图幅中线纬度
    mid_lat = (lat_top + lat_bot) / 2
    km_per_deg_lat = 111.32
    km_per_deg_lon = 111.32 * np.cos(np.radians(mid_lat))
    px_lon_km = (lon1 - lon0) * km_per_deg_lon / w
    px_lat_km = (lat_top - lat_bot) * km_per_deg_lat / h
    print("km per px (FULL res): lon %.5f  lat %.5f  | dist-grid step = %d full px" % (px_lon_km, px_lat_km, DOWN))
    print("grid w,h = %d x %d ; lon %.3f..%.3f lat %.3f..%.3f" % (w, h, lon0, lon1, lat_bot, lat_top))
    # 各向异性距离变换：先按经纬像素比缩放
    d_coast_px = ndimage.distance_transform_edt(sea_s, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))
    # 2026-12-15：灰度开运算 —— 消除「海上小岛」造成的离岸距离局部极小值，
    # 否则舟山岛链一带海面会冒出浅蓝斑块，与相邻深蓝形成台阶（探针 Δ=113）。
    d_coast_px = ndimage.grey_opening(d_coast_px, size=5)
    d_out_px = ndimage.distance_transform_edt(inside, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))
    d_coast = np.where(sea_s, d_coast_px, 0.0)
    d_out = np.where(sea_s, d_out_px, 0.0)

    # 浅蓝程度 L：只按离岸距离。
    # 2026-12-15：原来 L = min(1 - d_coast/60, d_out/14)，d_out 是「到 5 小时范围边界的距离」，
    # 而范围边界只离岸约 15 km ⇒ 圈外整片海域 L=0，海域只剩岸边一条 15 km 的浅蓝细带，
    # 紧跟着就是遮罩硬切边（这正是用户看到的生硬边界）。现在 L 只看离岸距离，
    # 「出圈」交给着色器按 L 做 alpha 淡出 ⇒ 浅蓝 → 深蓝 → 画布背景，逐级过渡。
    # 「到 5 小时范围边界的距离」（圈内 = 0；出圈后按真实 km 增长）
    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))
    # 浅蓝程度 L = 离岸层次 × 边界渐变因子：
    #   离岸层次：近岸最浅、远海渐深（D_COAST_KM，真实 km）
    #   边界渐变：出圈后随「到 5 小时范围边界的距离」线性降到 0
    #            ⇒ 浅蓝连续溶进遮罩深蓝，没有一刀切的硬边
    light = np.clip(1.0 - d_coast / D_COAST_KM, 0.0, 1.0)
    field = light
    # 轻微平滑，避免等值线出现台阶
    field = ndimage.gaussian_filter(field, sigma=1.2)
    # 2026-12-15：海标记只在海侧羽化，陆地侧强制 0 ——
    # 否则陆地边缘残留海标记，海域 alpha 不再依赖 wat 后圈外陆地片元 alpha≠0（撞 mask_south A1）。
    # 2026-12-15 第 14 组：海标记改成「离岸距离斜坡」，不再用高斯模糊 ——
    # 高斯模糊的尾巴会漫到陆地块（降采样网格里「一半水一半陆」的格子整体判成海，
    # 模糊再把 0.2~0.5 的海标记染到相邻陆地）⇒ 圈外沿海陆地片元 alpha≠0
    # ⇒ 门禁「outside region renders transparent」自 run10 起一直判红（alpha=67），
    # 视觉上就是海岸线上残留一条蓝色细线。
    # 现在：陆地块 d_coast=0 ⇒ flag 严格为 0；海侧约 5 km 内线性升到 1。
    _px_km_grid = px_lat_km * DOWN
    flag = np.where(sea_s, np.clip(d_coast / (2.5 * _px_km_grid), 0.0, 1.0), 0.0)
    # 开放水域权重（诊断量，不参与 alpha）：外海核心 = 1，窄河道 → 0。
    # 2026-12-15 实测：把它乘进 vis 会在舟山岛链一带把「范围边界」重新切成硬边
    # （探针 y=540/620 过渡带只有 24px），因此 vis 只按「到范围边界的距离」淡出。
    core = sea_s & (d_coast > D_OPEN_KM)
    d_core = ndimage.distance_transform_edt(~core, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))
    openw = np.clip((D_OPEN_FAR_KM - d_core) / (D_OPEN_FAR_KM - D_OPEN_NEAR_KM), 0.0, 1.0)
    # 海域可见度：范围内 = 1；范围外按「到 5 小时范围边界的距离」线性淡出（D_FADE_KM）。
    # 边界处 vis = 1 ⇒ 与范围内的海面完全连续；边界外逐步降到 0 ⇒ 浅蓝溶进遮罩深蓝。
    # d_outside 已在上面（field 的边界渐变因子）算过
    # 海域可见度：范围内 = 1；范围外先用「平台段」保持不透明（近岸浅蓝海面完整可读），
    # 再用一段长线性渐变溶进画布背景。平台 + 渐变两段式（2026-12-15 四轮）：
    # 单靠幂律/线性都会让「浅蓝带」被压窄或被图幅东缘切断。
    t = np.clip(1.0 - d_coast / D_FADE_KM, 0.0, 1.0)
    # 2026-12-15 第 13 组：淡出曲线由线性改成 smoothstep —— 两端斜率为 0，
    # 近岸（原先最陡处）变平，台阶被摊进整条带里（探针 maxStep 93 → 目标 <80）。
    vis = np.where(sea_s, smoothstep(0.0, 1.0, t) ** VIS_GAMMA, 0.0)
    # 图幅东缘收边：按「到图幅东缘的距离」再乘一条曲线 ⇒ 海面在边界前溶进画布背景，
    # 杜绝「海岸离图幅边界只有 2 km 的窄行，浅蓝海面被图幅边界一刀切」的硬边。
    _xw = np.arange(w, dtype=np.float32)
    _d_edge_km = (w - 1 - _xw) * (px_lon_km * DOWN)
    _edge_fade = smoothstep(0.0, EDGE_FADE_KM, _d_edge_km)[None, :]
    vis = vis * _edge_fade
    vis = ndimage.gaussian_filter(vis, sigma=1.2)
    # ---- 真实尺度诊断（2026-12-15 修正 4 倍单位错配后）----
    _sd = d_coast[sea_s]
    print('d_coast(km) in sea: p50=%.1f p90=%.1f p99=%.1f max=%.1f' % (
        np.percentile(_sd, 50), np.percentile(_sd, 90), np.percentile(_sd, 99), _sd.max()))
    _os = (~inside) & sea_s
    if _os.any():
        print('d_outside(km) outside-sea: p50=%.1f p90=%.1f max=%.1f' % (
            np.percentile(d_outside[_os], 50), np.percentile(d_outside[_os], 90), d_outside[_os].max()))
    else:
        print('d_outside: no sea outside region')

    # ---- 逐列海面几何诊断（2026-12-15，参数标定用）----
    print("col-diag (full-res x): sea_px  d_outside[min,max]  d_coast[min,max]")
    _sw = sea_s.shape[1]
    for _i in range(0, _sw, 16):
        _col = sea_s[:, _i]
        _n = int(_col.sum())
        if _n == 0:
            print("  x=%4d sea=0" % (_i * DOWN))
            continue
        _do = d_outside[_col, _i]
        _dc = d_coast[_col, _i]
        print("  x=%4d sea=%4d d_outside %5.0f..%5.0f d_coast %5.0f..%5.0f" % (
            _i * DOWN, _n, _do.min(), _do.max(), _dc.min(), _dc.max()))
    out = np.zeros((h, w, 3), dtype=np.uint8)
    out[:, :, 0] = np.clip(flag * 255, 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(field * 255, 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(vis * 255, 0, 255).astype(np.uint8)
    dst = os.path.join(A, "sea.png")
    Image.fromarray(out, "RGB").save(dst, optimize=True)

    sea_in = sea_s & inside
    if sea_in.any():
        lv = field[sea_in]
        print("L in sea∩region: mean %.3f  p10 %.3f  p50 %.3f  p90 %.3f  frac>0.5 %.3f"
              % (lv.mean(), np.percentile(lv, 10), np.percentile(lv, 50), np.percentile(lv, 90),
                 float((lv > 0.5).mean())))
        dc = d_coast[sea_in]
        do = d_out[sea_in]
        print("d_coast km in sea∩region: p50 %.1f p90 %.1f max %.1f | d_out km: p50 %.1f p90 %.1f max %.1f"
              % (np.percentile(dc, 50), np.percentile(dc, 90), dc.max(),
                 np.percentile(do, 50), np.percentile(do, 90), do.max()))
    sea_out = sea_s & (~inside)
    if sea_out.any():
        print("sea outside region: frac %.4f | d_outside km p50 %.1f p90 %.1f max %.1f | vis p50 %.3f p90 %.3f"
              % (float(sea_out.mean()), np.percentile(d_outside[sea_out], 50),
                 np.percentile(d_outside[sea_out], 90), d_outside[sea_out].max(),
                 np.percentile(vis[sea_out], 50), np.percentile(vis[sea_out], 90)))
        print("vis in sea∩region: p10 %.3f p50 %.3f | openw in sea∩region p10 %.3f p50 %.3f"
              % (np.percentile(vis[sea_in], 10), np.percentile(vis[sea_in], 50),
                 np.percentile(openw[sea_in], 10), np.percentile(openw[sea_in], 50)))
    meta = {
        "built": "make_sea.py",
        "size": [w, h],
        "down": DOWN,
        "dCoastKm": D_COAST_KM,
        "dOpenKm": D_OPEN_KM,
        "dFadeKm": D_FADE_KM,
        "dOpenNearKm": D_OPEN_NEAR_KM,
        "dOpenFarKm": D_OPEN_FAR_KM,
        "openFrac": round(float((sea_s & (d_coast > D_OPEN_KM)).mean()), 4),
        "kmPerPx": [round(px_lon_km, 4), round(px_lat_km, 4)],
        "seaFrac": round(float(sea_s.mean()), 4),
        "seaInsideRegionFrac": round(float(sea_in.mean()), 4),
        "fieldMeanInSea": round(float(field[sea_s].mean()), 4) if sea_s.any() else 0,
        "fieldMeanSeaInRegion": round(float(field[sea_in].mean()), 4) if sea_in.any() else 0,
        "bytes": os.path.getsize(dst),
    }
    json.dump(meta, open(os.path.join(A, "sea.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
