"""离线对比 atlas_sat.jpg（去路前）与 atlas_sat_noroads.jpg（去路后），口径与 measure_noroads.py 同类但适配卫星影像。

为什么不能用「公路色像素数」：卫星影像没有 OSM 那种公路色。实测（build/_probe_sat_road_profile*.log）
z10 影像里四级公路是亚像素细线，全样本平均的法线亮度剖面只有 ±0.3 灰阶；只有在建成区（路比屋顶暗）
和植被区（路比植被亮）才测得到稳定的「走廊-环带亮度差」。所以这里用：

  主指标  corridor_excess = mean(lum[|k|<=3]) - mean(lum[|k|>=8])
          沿公路法线取剖面（k 为到矢量中线的带符号像素距离），分 urban / veg / other 三层 + 全体。
          去路前应明显偏离 0，去路后应回落到「非路对照」的水平。
  对照    同样的剖面取在离任何公路 > 12 px 的随机点上（这些点两张图集都没改过），
          用来证明指标的零点不是被整体模糊/整体提亮带出来的。
  纹理    hf_ratio = 走廊内高频能量 / 环带高频能量。归一化卷积填出来的是平滑色带，
          不补颗粒的话这个比值会明显 < 1（平涂色带），补了颗粒应接近 1。
  色调    两张图集的整体平均 BGR 差 + 改动像素占比（证明没有跳色、没有把整片地形糊掉）。

输出：build/measure_sat_noroads.log
"""
import math
import os
import random
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_basemaps as mb  # noqa: E402

KS = list(range(-10, 11))
RING = [i for i, k in enumerate(KS) if abs(k) >= 8]
CORE = [i for i, k in enumerate(KS) if abs(k) <= 3]
PER_CLASS = 1500
N_CTRL = 6000
SEED = 20261213


def bil(arr, xx, yy):
    ix, iy = int(math.floor(xx)), int(math.floor(yy))
    fx, fy = xx - ix, yy - iy
    return (arr[iy, ix] * (1 - fx) * (1 - fy) + arr[iy, ix + 1] * fx * (1 - fy)
            + arr[iy + 1, ix] * (1 - fx) * fy + arr[iy + 1, ix + 1] * fx * fy)


def stratum(bgr_ring, lum_ring):
    b, g, rr = bgr_ring
    if (b - rr > 25) and b > 110:
        return "water"
    if (g - rr > 8) and (g - b > 4):
        return "veg"
    if lum_ring > 105 and (max(b, g, rr) - min(b, g, rr)) < 45:
        return "urban"
    return "other"


def main():
    m = mb.meta()
    W, H = m["width"], m["height"]
    r, segs = mb.decode_roads()
    px = mb.make_px(m)
    ci_name = {i: c for i, c in enumerate(r["meta"].get("classes") or [])}

    p_src = os.path.join(mb.A, "atlas_sat.jpg")
    p_out = os.path.join(mb.A, "atlas_sat_noroads.jpg")
    a = cv2.imread(p_src, cv2.IMREAD_COLOR)
    b_ = cv2.imread(p_out, cv2.IMREAD_COLOR)
    if a is None or b_ is None:
        raise SystemExit("缺少 atlas_sat.jpg / atlas_sat_noroads.jpg")
    if a.shape != b_.shape:
        raise SystemExit("两张图集尺寸不一致：%s vs %s" % (a.shape, b_.shape))

    def prep(img):
        lum = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
        hf = np.abs(lum - cv2.GaussianBlur(lum, (0, 0), 1.5)).astype(np.float32)
        return img.astype(np.float32), lum, hf

    A_bgr, A_lum, A_hf = prep(a)
    B_bgr, B_lum, B_hf = prep(b_)

    rnd = random.Random(SEED)
    # ---- 公路抽样点（每级 PER_CLASS 个线段中点）----
    by_cls = {}
    for ci, pts in segs:
        if len(pts) >= 2:
            by_cls.setdefault(ci_name.get(ci, "secondary"), []).append(pts)
    samples = []                                  # (cls, x, y, nx, ny, stratum)
    for cls, seglist in sorted(by_cls.items()):
        rnd.shuffle(seglist)
        n = 0
        for pts in seglist:
            if n >= PER_CLASS:
                break
            i = rnd.randrange(len(pts) - 1)
            (lon0, lat0), (lon1, lat1) = pts[i], pts[i + 1]
            x0, y0 = px(lon0, lat0)
            x1, y1 = px(lon1, lat1)
            if not (20 < x0 < W - 20 and 20 < y0 < H - 20):
                continue
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln < 1.0:
                continue
            nx, ny = -dy / ln, dx / ln
            ring_bgr = np.mean([[bil(A_bgr[..., c], x0 + nx * k, y0 + ny * k) for c in range(3)] for k in KS if abs(k) >= 8], axis=0)
            ring_lum = float(np.mean([bil(A_lum, x0 + nx * k, y0 + ny * k) for k in KS if abs(k) >= 8]))
            samples.append((cls, x0, y0, nx, ny, stratum(ring_bgr, ring_lum)))
            n += 1

    # ---- 非路对照点（离任何公路 > 12 px）----
    line = np.zeros((H, W), np.uint8)
    for ci, pts in segs:
        arr = np.array([px(lon, lat) for lon, lat in pts], np.float32)
        cv2.polylines(line, [np.round(arr).astype(np.int32)], False, 255, 1, cv2.LINE_8)
    far = cv2.dilate(line, np.ones((25, 25), np.uint8)) > 0
    ctrl = []
    while len(ctrl) < N_CTRL:
        x, y = rnd.randrange(20, W - 20), rnd.randrange(20, H - 20)
        if far[y, x]:
            continue
        ang = rnd.uniform(0, math.pi)
        nx, ny = math.cos(ang), math.sin(ang)
        ring_bgr = np.mean([[bil(A_bgr[..., c], x + nx * k, y + ny * k) for c in range(3)] for k in KS if abs(k) >= 8], axis=0)
        ring_lum = float(np.mean([bil(A_lum, x + nx * k, y + ny * k) for k in KS if abs(k) >= 8]))
        ctrl.append(("ctrl", x, y, nx, ny, stratum(ring_bgr, ring_lum)))

    def stats(rows, lum, hf):
        """返回 {stratum: (n, corridor_excess, hf_ratio)}"""
        acc = {}
        for _, x, y, nx, ny, st in rows:
            l = [bil(lum, x + nx * k, y + ny * k) for k in KS]
            h = [bil(hf, x + nx * k, y + ny * k) for k in KS]
            ex = float(np.mean([l[i] for i in CORE]) - np.mean([l[i] for i in RING]))
            hr = float(np.mean([h[i] for i in CORE]) / max(np.mean([h[i] for i in RING]), 1e-3))
            a_ = acc.setdefault(st, [0, 0.0, 0.0])
            a_[0] += 1
            a_[1] += ex
            a_[2] += hr
        return {k: (v[0], v[1] / v[0], v[2] / v[0]) for k, v in acc.items()}

    roadA, roadB = stats(samples, A_lum, A_hf), stats(samples, B_lum, B_hf)
    ctrlA, ctrlB = stats(ctrl, A_lum, A_hf), stats(ctrl, B_lum, B_hf)

    def merge(d):
        n = sum(v[0] for v in d.values())
        ex = sum(v[0] * v[1] for v in d.values()) / max(n, 1)
        hr = sum(v[0] * v[2] for v in d.values()) / max(n, 1)
        return n, ex, hr

    out = []
    out.append("尺寸 %dx%d  |  atlas_sat.jpg %.2f MB  |  atlas_sat_noroads.jpg %.2f MB" % (
        W, H, os.path.getsize(p_src) / 1e6, os.path.getsize(p_out) / 1e6))
    out.append("")
    out.append("【主指标】走廊-环带亮度差 corridor_excess（灰阶，|k|<=3 对 |k|>=8）")
    out.append("  %-8s %-6s %10s %10s %10s | %10s %10s" % ("层", "n", "去路前", "去路后", "变化", "对照前", "对照后"))
    for st in ("urban", "veg", "other", "water"):
        if st not in roadA:
            continue
        n, exA, _ = roadA[st]
        _, exB, _ = roadB[st]
        cA = ctrlA.get(st, (0, 0.0, 0.0))[1]
        cB = ctrlB.get(st, (0, 0.0, 0.0))[1]
        out.append("  %-8s %-6d %+10.2f %+10.2f %+10.2f | %+10.2f %+10.2f" % (st, n, exA, exB, exB - exA, cA, cB))
    nA, exA, _ = merge(roadA)
    nB, exB, _ = merge(roadB)
    nC, cA, _ = merge(ctrlA)
    _, cB, _ = merge(ctrlB)
    out.append("  %-8s %-6d %+10.2f %+10.2f %+10.2f | %+10.2f %+10.2f" % ("全体", nA, exA, exB, exB - exA, cA, cB))
    out.append("")
    out.append("【纹理】走廊/环带 高频能量比 hf_ratio（< 1 = 走廊比周围平，接近 1 = 颗粒匹配）")
    for st in ("urban", "veg", "other", "water"):
        if st not in roadA:
            continue
        n, _, hrA = roadA[st]
        _, _, hrB = roadB[st]
        _, _, chA = ctrlA.get(st, (0, 0.0, 1.0))
        _, _, chB = ctrlB.get(st, (0, 0.0, 1.0))
        out.append("  %-8s n=%-6d 去路前 %.3f  去路后 %.3f | 对照前 %.3f 对照后 %.3f" % (st, n, hrA, hrB, chA, chB))
    _, _, hrA = merge(roadA)
    _, _, hrB = merge(roadB)
    _, _, chA = merge(ctrlA)
    _, _, chB = merge(ctrlB)
    out.append("  %-8s n=%-6d 去路前 %.3f  去路后 %.3f | 对照前 %.3f 对照后 %.3f" % ("全体", nA, hrA, hrB, chA, chB))
    out.append("")
    out.append("【色调一致性】两张图集整体平均 BGR")
    mA = [float(A_bgr[..., c].mean()) for c in range(3)]
    mB = [float(B_bgr[..., c].mean()) for c in range(3)]
    out.append("  去路前 BGR = %.2f / %.2f / %.2f" % tuple(mA))
    out.append("  去路后 BGR = %.2f / %.2f / %.2f" % tuple(mB))
    out.append("  平均差    = %+.2f / %+.2f / %+.2f（灰阶）" % tuple(mB[i] - mA[i] for i in range(3)))
    d = np.abs(A_bgr - B_bgr).sum(axis=2)
    out.append("  逐像素绝对差之和：均值 %.2f  中位数 %.2f  p99 %.1f" % (float(d.mean()), float(np.median(d)), float(np.percentile(d, 99))))
    out.append("  改动像素（差 > 24）占比 %.2f%%；差 > 60 占比 %.2f%%" % ((d > 24).mean() * 100, (d > 60).mean() * 100))
    out.append("  对照点平均差（应接近 JPEG 重编码噪声底）%.2f" % float(np.mean([np.mean([abs(bil(A_bgr[..., c], x, y) - bil(B_bgr[..., c], x, y)) for c in range(3)]) for _, x, y, _, _, _ in ctrl])))
    out.append("")
    out.append("【判据】")
    out.append("  注：「全体」一行是各层正负相抵的结果（建成区为负、植被区为正），不能当去路判据；判据按层给。")
    # ① 有可测信号的层：走廊信号绝对值必须被削掉 >= 65%（对照只作参考，不参与判定——
    #    对照点自身的 走廊-环带 差是自然地形的属性（植被层 +0.39），不是填充造成的，
    #    拿它做减法会把「填充后走廊回到 0」误判成「填充后走廊偏暗」。）
    ok1 = True
    for st in ("urban", "veg", "other", "water"):
        if st not in roadA:
            continue
        _, eA, _ = roadA[st]
        _, eB, _ = roadB[st]
        cA_ = ctrlA.get(st, (0, 0.0, 0.0))[1]
        cB_ = ctrlB.get(st, (0, 0.0, 0.0))[1]
        if abs(eA) < 1.0:
            out.append("  ① %-6s 去路前走廊信号 |%+.2f| < 1.0 灰阶（本层无可测路面信号，不设削掉比例判据；见 ②）" % (st, eA))
            continue
        cut = 1.0 - abs(eB) / abs(eA)
        good = cut >= 0.65
        ok1 = ok1 and good
        out.append("  ① %-6s 走廊信号 去路前 %+.2f -> 去路后 %+.2f，削掉 %.0f%%（需 >= 65%%）  %s"
                   "　[参考：对照点 %+.2f / %+.2f]" % (st, eA, eB, cut * 100, "PASS" if good else "FAIL", cA_, cB_))

    # ② 所有层：去路后走廊信号回落到对照水平
    ok2 = True
    for st in sorted(roadA):
        _, eB, _ = roadB[st]
        cB_ = ctrlB.get(st, (0, 0.0, 0.0))[1]
        good = abs(eB - cB_) <= 1.0
        ok2 = ok2 and good
        out.append("  ② %-6s 去路后走廊与对照之差 %+.2f（需 |.| <= 1.0 灰阶）  %s" % (st, eB - cB_, "PASS" if good else "FAIL"))
    ok3 = hrB > 0.80 and all(roadB[st][2] > 0.80 for st in roadB)
    out.append("  ③ 填充区颗粒与邻域匹配（各层 hf_ratio 去路后 > 0.80）：全体 %.3f，%s  %s" % (
        hrB, " / ".join("%s %.3f" % (st, roadB[st][2]) for st in sorted(roadB)), "PASS" if ok3 else "FAIL"))
    ok4 = max(abs(mB[i] - mA[i]) for i in range(3)) < 1.0
    out.append("  ④ 两张图集色调一致（各通道平均差 < 1.0 灰阶）：%s  %s" % (
        " / ".join("%+.2f" % (mB[i] - mA[i]) for i in range(3)), "PASS" if ok4 else "FAIL"))
    ok5 = (d > 24).mean() < 0.40
    out.append("  ⑤ 没有把整片地形糊掉（改动像素占比 < 40%%）：%.2f%%  %s" % ((d > 24).mean() * 100, "PASS" if ok5 else "FAIL"))
    ctrl_diff = float(np.mean([np.mean([abs(bil(A_bgr[..., c], x, y) - bil(B_bgr[..., c], x, y)) for c in range(3)]) for _, x, y, _, _, _ in ctrl]))
    ok6 = ctrl_diff < 2.0
    out.append("  ⑥ 非路区域未被改动（对照点两张图集平均差 < 2.0 灰阶）：%.3f  %s" % (ctrl_diff, "PASS" if ok6 else "FAIL"))
    out.append("  合计：%s" % ("全部 PASS" if (ok1 and ok2 and ok3 and ok4 and ok5 and ok6) else "有 FAIL"))

    out.append("")
    out.append("事实边界：z10（≈130 m/px）卫星影像里四级公路是亚像素细线，全样本法线剖面只有 ±0.3 灰阶；"
               "只有建成区（路比屋顶暗）与植被区（路比植被亮）测得到稳定的走廊信号。"
               "本图集只按矢量几何去路 + 局部纹理修复，不做颜色门控/线检测，也不做色调处理（色调统一放在运行时着色器）。")

    txt = "\n".join(out) + "\n"
    open(os.path.join(mb.B, "measure_sat_noroads.log"), "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
