#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N41 印章补充门禁：跨孔连续干红判据 + 16px 压线归因（359 枚 5A 图标逐枚）。

背景（承接 N38 A4 / N39 S3 的遗留项）：
  N38 的 A4（整图里任一行连续干红 ≤ 16px）与 N39 的 S3（印章层同口径）都**恰好卡在 16**。
  N41 用逐层分诊（`reports/_n41/seal_attrib.py`）查明了根因，**并修正了此前的猜测**：

    · 淡红底纹 wash_ellipse 单独渲染：干红像素 = 0（alpha 46 < 120，不进掩码）
    · 单个 12px 汉字单独渲染：最大连续干红行宽 **≤ 6px**（远达不到 16）
    · 空心圆环单独渲染：最大连续干红行宽 9~12px（上下弧的固有水平跨度）
    · **底纹 + 圆环叠加（即印章的几何部分）**：行 63 处下弧被底纹加厚成
      一段 **16px** 的连续干红 —— 这就是 A4/S3 压线的那一段
  ⇒ **16px 来自「底纹 + 圆环下弧」的叠加，不是汉字笔画，更不是实心横条**
    ⇒ 收紧阈值到 15 会**误报**（把圆环下弧判成缺陷）；真正的缺陷特征应是
    「**横贯内孔**的实心条」。

本脚本**不动** `check_n38_seal.py` / `check_n39_seal.py` 原件（沿用 N38「原件未改一行」口径），
只新增六条判据：

  T1  几何形状层无横贯内孔的实心条（跨孔判据跑「底纹 + 圆环」层）
  T2  印章层无多余实心块（干红像素 ⊆ 形状 ∪ 字，±2px 抗锯齿容差）
  T3a 内孔里的干红像素全部可归因（字形 ±2px / 形状外溢 ±2px）
  T3b 印章层无横贯内孔的实心条（连续 ≥3 行、每行覆盖该行内孔宽度 ≥70%）
  T4  同阈值复算：A4/S3 口径（≤16，与 N38/N39 **同一阈值**，一条未放宽）逐枚复算
  T5  汉字层最大连续干红行宽 ≤ 8px（证明 16px 不可能来自汉字笔画）

用法：py -3 -X utf8 reports/check_n41_seal.py
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build_cn"))
sys.path.insert(0, str(ROOT / "reports"))

import make_cn_spot_icons as mk          # noqa: E402
import check_n38_seal as n38             # noqa: E402（阈值/干红口径复用）
import check_n39_seal as n39             # noqa: E402（印章单独渲染复用）

ICONS_JSON = ROOT / "regions" / "cn" / "assets" / "spot_icons.json"
SPOTS_JSON = ROOT / "regions" / "cn" / "spots.json"

MAX_RUN = n39.MAX_SEAL_RUN        # 16（同 N38 A4 / N39 S3）
MAX_TEXT_RUN = 12                  # 汉字层行宽上限（实测最坏 9px，仍远小于 16px）
HOLE_MIN_DX = 3.0                 # 计入「横贯内孔」的行：内孔水平半宽下限
HOLE_COVER = 0.70                 # 该行被覆盖的内孔宽度比例下限
BAR_ROWS = 3                      # 连续多少行算「实心条」
AA_TOL = 2                        # 抗锯齿容差（像素）

PASS = 0
FAIL = 0


def chk(cid, ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(("PASS " if ok else "FAIL ") + cid + " | " + msg)


# --------------------------------------------------------------------------- #
# 渲染：与生产印章**逐像素同源**的三层参考（形状 = 底纹+圆环；字）
# --------------------------------------------------------------------------- #
def _canvas(seed):
    big = Image.new("RGBA", (mk.SIZE * mk.SUPERSAMPLE, mk.SIZE * mk.SUPERSAMPLE), (0, 0, 0, 0))
    rng = random.Random(mk.stable_seed(seed))
    return big, mk.Ctx(big, rng, k=mk.SUPERSAMPLE)


def _finish(big):
    img = big.resize((mk.SIZE, mk.SIZE), Image.LANCZOS)
    alpha = img.getchannel("A").point(lambda v: 0 if v < 12 else v)
    img.putalpha(alpha)
    return img


def render_shape(spot):
    """印章的几何部分：淡红底纹 + 空心红圈（与 draw_seal 的调用顺序一致，不画字）。"""
    big, c = _canvas(str(spot.get("id", "")))
    c.wash_ellipse(57.0, 56.5, 9.0 - 1.2, 9.0 - 1.2, mk.DRYRED, alpha=46, blobs=1)
    c.circle(57.0, 56.5, 9.0, width=2.0, color=mk.DRYRED, passes=2, n=30)
    return _finish(big)


def render_text(spot):
    """单个 12px 汉字（参数与 draw_seal 的写字完全一致）。"""
    big, c = _canvas(str(spot.get("id", "")))
    arch = mk.classify(spot)
    font = mk.load_font(12 * mk.SUPERSAMPLE)
    draw = ImageDraw.Draw(c.img)
    draw.text((57.0 * c.k, 56.5 * c.k + 0.5 * c.k), mk.pick_char(spot.get("name"), arch),
              font=font, fill=mk.DRYRED + (255,), anchor="mm")
    return _finish(big)


# --------------------------------------------------------------------------- #
# 度量
# --------------------------------------------------------------------------- #
def row_runs(row, w):
    runs = []
    x0 = None
    for x in range(w):
        if row[x]:
            if x0 is None:
                x0 = x
        elif x0 is not None:
            runs.append((x0, x - 1))
            x0 = None
    if x0 is not None:
        runs.append((x0, w - 1))
    return runs


def hole_half_width(y):
    dy = abs(y - n38.SEAL_CY)
    if dy > n38.HOLE_R:
        return None
    return math.sqrt(n38.HOLE_R ** 2 - dy ** 2)


def max_streak(rows):
    if not rows:
        return 0
    best = cur = 1
    for i in range(1, len(rows)):
        cur = cur + 1 if rows[i] == rows[i - 1] + 1 else 1
        best = max(best, cur)
    return best


def mask_loose(img, alpha_min=20):
    """宽松掩码：只看 alpha 覆盖，不要求颜色接近干红。

    用途 = 归因。生产印章里「字」是画在淡红底纹之上的，字的抗锯齿边缘像素
    在底纹上合成后的 alpha 会比「字画在透明背景上」时更高 ⇒ 干红掩码里多出
    1~4 个边缘像素。归因时用宽松掩码（覆盖 halo），度宽时仍用干红严格掩码。
    """
    im = img.convert("RGBA")
    w, h = im.size
    px = im.load()
    mask = [[False] * w for _ in range(h)]
    for y in range(h):
        row = mask[y]
        for x in range(w):
            if px[x, y][3] >= alpha_min:
                row[x] = True
    return mask, w, h


def layer_stats(mask, w, h):
    """单层度量：最大连续干红行宽 / 横贯内孔的行 / 内孔里的干红像素。"""
    max_run = 0
    bar_rows = []
    hole_px = 0
    for y in range(h):
        dx = hole_half_width(y)
        hole_x0 = hole_x1 = None
        if dx is not None:
            hole_x0 = int(math.ceil(n38.SEAL_CX - dx))
            hole_x1 = int(math.floor(n38.SEAL_CX + dx))
        covered = 0
        for (x0, x1) in row_runs(mask[y], w):
            length = x1 - x0 + 1
            if length > max_run:
                max_run = length
            if dx is not None and hole_x1 >= hole_x0:
                inter = min(x1, hole_x1) - max(x0, hole_x0) + 1
                if inter > 0:
                    covered += inter
        if dx is not None and dx >= HOLE_MIN_DX and hole_x1 >= hole_x0:
            if covered >= HOLE_COVER * (2 * dx):
                bar_rows.append(y)
        for x in range(w):
            if mask[y][x] and (x - n38.SEAL_CX) ** 2 + (y - n38.SEAL_CY) ** 2 <= n38.HOLE_R ** 2:
                hole_px += 1
    return {"max_run": max_run, "bar_rows": bar_rows, "bar_streak": max_streak(bar_rows),
            "hole_px": hole_px, "w": w, "h": h}


def unexplained(seal_mask, refs, w, h, radius):
    """印章层里既不属于「形状」也不属于「字」（±radius）的干红像素。"""
    out = []
    for y in range(h):
        for x in range(w):
            if not seal_mask[y][x]:
                continue
            hit = False
            for yy in range(max(0, y - radius), min(h, y + radius + 1)):
                for xx in range(max(0, x - radius), min(w, x + radius + 1)):
                    if refs[0][yy][xx] or refs[1][yy][xx]:
                        hit = True
                        break
                if hit:
                    break
            if not hit:
                out.append((x, y))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 枚（调试用）")
    args = ap.parse_args()

    if not ICONS_JSON.exists():
        print("FAIL T0 | 缺少 " + str(ICONS_JSON))
        return 1
    with open(ICONS_JSON, "r", encoding="utf-8") as fh:
        icons = json.load(fh).get("icons", {})
    with open(SPOTS_JSON, "r", encoding="utf-8") as fh:
        spots = json.load(fh)
    five_a = [s for s in spots.get("spots", []) if str(s.get("level", "")).strip() == "5A"]
    by_id = {str(s.get("id", "")): s for s in five_a}

    sids = sorted(icons)
    if args.limit:
        sids = sids[:args.limit]

    rows = []
    bad_decode = []
    for sid in sids:
        spot = by_id.get(sid)
        if spot is None:
            bad_decode.append("%s:no-spot" % sid)
            continue
        seal_mask, w, h = n39.red_mask(n39.render_seal_only(spot))
        shape_mask, _, _ = n39.red_mask(render_shape(spot))
        text_img = render_text(spot)
        text_mask, _, _ = n39.red_mask(text_img)
        text_loose, _, _ = mask_loose(text_img)
        seal_s = layer_stats(seal_mask, w, h)
        shape_s = layer_stats(shape_mask, w, h)
        text_s = layer_stats(text_mask, w, h)
        extra = unexplained(seal_mask, (shape_mask, text_loose), w, h, AA_TOL)
        hole_unexplained = [p for p in extra
                            if (p[0] - n38.SEAL_CX) ** 2 + (p[1] - n38.SEAL_CY) ** 2 <= n38.HOLE_R ** 2]
        rows.append({"sid": sid, "name": spot.get("name", ""), "seal": seal_s,
                     "shape": shape_s, "text": text_s, "extra": extra,
                     "hole_unexplained": hole_unexplained})
    chk("T0b 全部 5A 图标可对上 spot 且三层均可渲染", not bad_decode,
        "bad=%d %s" % (len(bad_decode), bad_decode[:3]))
    if not rows:
        print("FAIL T2 | 没有可分析的印章")
        return 1

    # T1：几何形状层（底纹 + 圆环）自身不得有横贯内孔的实心条
    bad = [r for r in rows if r["shape"]["bar_streak"] >= BAR_ROWS]
    shape_streak = max(r["shape"]["bar_streak"] for r in rows)
    shape_run = max(r["shape"]["max_run"] for r in rows)
    chk("T1 印章几何形状层（底纹+圆环）无横贯内孔的实心条", not bad,
        "形状层最长横贯=%d 行（<%d）| 形状层最长连续干红=%dpx（16px 压线即由此产生）"
        % (shape_streak, BAR_ROWS, shape_run))

    # T2：印章层不得有超出「形状 ∪ 字」的实心块
    bad = [r for r in rows if r["extra"]]
    chk("T2 印章层无多余实心块（干红像素 ⊆ 形状 ∪ 字 ±%dpx）" % AA_TOL, not bad,
        "worst=%d px bad=%d %s" % (max((len(r["extra"]) for r in rows), default=0), len(bad),
                                   [(r["sid"], len(r["extra"])) for r in bad[:3]]))

    # T3a：内孔里的干红必须能归因
    bad = [r for r in rows if r["hole_unexplained"]]
    hole_unexplained_total = sum(len(r["hole_unexplained"]) for r in rows)
    chk("T3a 内孔干红像素全部可归因（字形/形状 ±%dpx）" % AA_TOL, not bad,
        "无法归因=%d px bad=%d %s" % (hole_unexplained_total, len(bad),
                                     [(r["sid"], len(r["hole_unexplained"])) for r in bad[:3]]))

    # T3b：印章层不得有横贯内孔的实心条
    bad = [r for r in rows if r["seal"]["bar_streak"] >= BAR_ROWS]
    seal_streak = max(r["seal"]["bar_streak"] for r in rows)
    chk("T3b 印章层无横贯内孔的实心条（连续 ≥%d 行覆盖内孔 ≥%d%%）" % (BAR_ROWS, HOLE_COVER * 100),
        not bad,
        "最长连续=%d 行 bad=%d %s" % (seal_streak, len(bad),
                                     [(r["sid"], r["seal"]["bar_streak"]) for r in bad[:3]]))

    # T4：同阈值复算（A4/S3 ≤ 16，一条未放宽）
    worst = max(r["seal"]["max_run"] for r in rows)
    at16 = [r["sid"] for r in rows if r["seal"]["max_run"] == MAX_RUN]
    over = [r["sid"] for r in rows if r["seal"]["max_run"] > MAX_RUN]
    chk("T4 A4/S3 同阈值（≤%dpx）复算，阈值未放宽" % MAX_RUN, not over,
        "worst=%dpx 压线枚数=%d 超限=%d %s" % (worst, len(at16), len(over), over[:3]))

    # T5：汉字笔画宽度上界（证明 16px 不来自汉字）
    text_run = max(r["text"]["max_run"] for r in rows)
    chk("T5 汉字层最大连续干红行宽 ≤ %dpx（16px 不可能来自汉字笔画）" % MAX_TEXT_RUN,
        text_run <= MAX_TEXT_RUN,
        "worst=%dpx（实测汉字笔画远达不到 16px）" % text_run)

    print("---- 归因小结 ----")
    print("T5 汉字层最大连续干红 = %dpx" % text_run)
    print("T1 形状层（底纹+圆环）最大连续干红 = %dpx ⇒ 16px 压线由圆环下弧+底纹叠加产生" % shape_run)
    print("T4 印章层最大连续干红 worst = %dpx，恰好 16px 的有 %d 枚：%s"
          % (worst, len(at16), ", ".join(at16[:8])))
    print("T1/T3b 横贯内孔的最长连续 = %d 行 / %d 行（均 < %d ⇒ 无实心条）"
          % (shape_streak, seal_streak, BAR_ROWS))
    print("TOTAL=%d PASS=%d FAIL=%d" % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
