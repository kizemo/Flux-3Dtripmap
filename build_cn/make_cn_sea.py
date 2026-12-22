# -*- coding: utf-8 -*-
"""N22：全国图海域渐变场 `regions/cn/assets/sea.png`（R = 海域闸门，G = 海→内陆渐变档）。

口径与单省版 `build_hn/make_sea.py` 完全一致，只是输入换成全国图幅：
  * 底图 `atlas_clean.jpg`（N22 起 3072×3072，覆盖 lon 67.5–135.0 / lat 0–55.78，南延至赤道）；
  * 水色判据与着色器相同：wat = smoothstep(6,26,(b-r)*255) * smoothstep(0.50,0.66,b/255)，wat>0.5 为水；
  * 降采样 DOWN=2（1536×1536，约 4.3 km/px；比单省版 0.52 km/px 粗，但全国图幅 67.5° 宽，
    DOWN=2 已能保住琼州海峡 / 杭州湾 / 珠江口等 20 km 级水道）；
  * 开放水域核心 = 离岸 > D_OPEN_KM 的水面，且面积 ≥ 最大核心块的 CORE_MIN_FRAC（太湖 / 鄱阳湖 /
    青海湖等内陆大湖面积远小于海洋核心 ⇒ 拿不到核心）；
  * 闸门 = 核心 ∪ 核心周围 D_SEA_KM 内的水面 ∪ 沿水面测地 ≤ D_GEO_KM 的窄海湾/河口
    ∪ 渐变带（测地 ≤ D_GRAD_HI）；着色器全国模式按 wat * gate * (1 - fade) 隐藏海域，
    粗网格没解析到的 z9 小河道 gate=0 ⇒ 保持可见（不被误当海域）；
  * 渐变档 G = clip(测地距离 / D_GRAD_HI, 0, 1)，与海不连通的水面 = 1（内陆河湖）。
    全国图口径（N22 调参）：D_GRAD_LO=8 / D_GRAD_HI=40 km，着色器 uSeaFadeLo=0.2 ——
    z9 高清水系在沿海省份（苏北 / 珠三角 / 钱塘江口）有大量近岸河道，若沿用单省版 45–130 km
    会把 45 km 内的河道全部透明掉；8–40 km 的短过渡带既保留河口入海渐变，又保住近岸水网。
着色器（shared/app.js）：fade = smoothstep(0.3462, 1.0, grad)，seaAmt = wat * (1 - fade)，
alpha = (1 - m) * (1 - seaAmt) ⇒ 开放海域透出画布深蓝底（与区域外同色），内陆河湖保持底图水色，
海岸线由**底图原始水色**决定（全分辨率 wat），闸门只负责「是不是海」。

用法：python -X utf8 build_cn/make_cn_sea.py
输出：regions/cn/assets/sea.png（RGB，R=gate 0/255，G=grad*255，B=0）+ regions/cn/assets/sea.json（统计）
"""
import json
import os
import time

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")

DOWN = 2
D_OPEN_KM = 12.0   # 全国图 1/2 网格 1 px ≈ 4.2 km：必须 > 3 px，否则 1–2 px 宽的河道线自身 d_coast≈4.2 km 也会被当成开放核心
CORE_MIN_FRAC = 0.02
D_SEA_KM = 12.0
GATE_DILATE_PX = 2
D_GEO_KM = 40.0   # 全国图：窄海湾/河口算海的上限收紧到 40 km（单省版 60 km），避免把近岸河道整段吞成海
GEO_FILL_PX = 3
GEO_MAX_ITERS = 800
D_GRAD_LO = 8.0    # 全国图渐变带 8→40 km（单省版 45→130 km）：z9 高清水系下近岸河道不能大片透明
D_GRAD_HI = 40.0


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
    t0 = time.time()
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    img = Image.open(os.path.join(A, "atlas_clean.jpg")).convert("RGB")
    W, H = img.size
    a = np.asarray(img, dtype=np.uint8)
    r = a[:, :, 0].astype(np.int16)
    b = a[:, :, 2].astype(np.int16)
    blue = (b - r).astype(np.float32)
    wat = smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, b.astype(np.float32) / 255.0)
    water = wat > 0.5
    del a, r, b, blue, wat
    print("atlas %dx%d  water frac %.4f" % (W, H, water.mean()), flush=True)

    lon0, lon1 = elev["lon_left"], elev["lon_right"]
    lat_top, lat_bot = elev["lat_top"], elev["lat_bot"]
    w, h = W // DOWN, H // DOWN
    mid_lat = (lat_top + lat_bot) / 2
    px_lon_km = (lon1 - lon0) * 111.32 * np.cos(np.radians(mid_lat)) / w
    px_lat_km = (lat_top - lat_bot) * 111.32 / h
    print("grid %dx%d  km/px lon %.3f lat %.3f" % (w, h, px_lon_km, px_lat_km), flush=True)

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
    print("core comps %d  kept %d  largest px %d  core frac %.4f" % (n, len(keep_ids), int(big), core_big.mean()), flush=True)
    del lab
    d_core = ndimage.distance_transform_edt(~core_big, sampling=(px_lat_km, px_lon_km))
    sea_s = water_s & (d_core <= D_SEA_KM)
    lab2, n2 = ndimage.label(sea_s)
    keep2 = np.unique(lab2[core_big])
    keep2 = keep2[keep2 > 0]
    sea_s = np.isin(lab2, keep2)
    del lab2
    wide = water_s & (d_coast > 0.0)
    geod = _geodesic(core_big, wide, px_lon_km, px_lat_km, D_GRAD_HI)
    reached = wide & (geod <= D_GEO_KM)
    near = ndimage.binary_dilation(reached, iterations=GEO_FILL_PX) & water_s
    _added = int((near & ~sea_s).sum())
    sea_s = sea_s | near
    print("geodesic sea: reached px %d  added px %d  sea frac %.4f" % (int(reached.sum()), _added, sea_s.mean()), flush=True)
    # N22：全国图海域闸门必须覆盖整条「海→内陆」渐变带（geod ≤ D_GRAD_HI）：
    #   着色器全国模式 seaAmt = wat * seaGate * (1 - fade)。z9 高清水系里有大量粗网格没解析到的
    #   小河道（seaGate 采样为 0）⇒ 不能被误判成海；而渐变带内 gate=1 才能让 fade 平滑过渡到 0。
    gate = ndimage.binary_dilation(sea_s | (wide & (geod <= D_GRAD_HI)), iterations=GATE_DILATE_PX)
    print("gate frac %.4f  (water frac %.4f)" % (gate.mean(), water_s.mean()), flush=True)

    grad = np.zeros((h, w), dtype=np.float32)
    fin = np.isfinite(geod)
    g_w = water_s & fin
    grad[g_w] = np.clip(geod[g_w] / D_GRAD_HI, 0.0, 1.0)
    grad[water_s & ~fin] = 1.0
    out = np.zeros((h, w, 3), dtype=np.uint8)
    out[:, :, 0] = np.where(gate, 255, 0)
    out[:, :, 1] = (grad * 255.0 + 0.5).astype(np.uint8)
    dst = os.path.join(A, "sea.png")
    Image.fromarray(out, "RGB").save(dst, optimize=True)

    # 采样点自检（与探针同口径）
    def at(lon, lat):
        x = int((lon - lon0) / (lon1 - lon0) * w)
        y = int((merc_y(lat) - merc_y(lat_top)) / (merc_y(lat_bot) - merc_y(lat_top)) * h)
        x = min(max(x, 0), w - 1); y = min(max(y, 0), h - 1)
        return int(gate[y, x]), round(float(grad[y, x]), 3)
    pts = {"黄海": (123.0, 34.0), "东海": (124.0, 28.0), "南海": (113.0, 12.0), "渤海": (119.5, 38.6),
           "渤海湾": (118.3, 38.8), "辽东湾": (121.0, 40.4), "杭州湾": (121.0, 30.3), "北部湾": (108.4, 20.8),
           "琼州海峡": (110.3, 20.15), "台湾海峡": (119.4, 24.2), "太湖": (120.2, 31.2), "鄱阳湖": (116.3, 29.1),
           "洞庭湖": (112.9, 29.3), "青海湖": (100.2, 36.9), "洪泽湖": (118.7, 33.3),
           "长江口": (121.9, 31.4), "珠江口": (113.7, 22.3)}
    for k, (lo, la) in pts.items():
        print("  %-5s gate,grad = %s" % (k, at(lo, la)))
    meta = {"built": "build_cn/make_cn_sea.py", "source": "atlas_clean.jpg", "grid": [w, h],
            "down": DOWN, "kmPerPx": [round(px_lon_km, 3), round(px_lat_km, 3)],
            "dOpenKm": D_OPEN_KM, "coreMinFrac": CORE_MIN_FRAC, "dSeaKm": D_SEA_KM,
            "dGeoKm": D_GEO_KM, "dGradLo": D_GRAD_LO, "dGradHi": D_GRAD_HI,
            "waterFrac": round(float(water_s.mean()), 4), "gateFrac": round(float(gate.mean()), 4),
            "bounds": [lon0, lat_bot, lon1, lat_top]}
    with open(os.path.join(A, "sea.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("saved %s %.1f KB  %.1fs" % (dst, os.path.getsize(dst) / 1024, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
