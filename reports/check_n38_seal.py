#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N38 数据门禁：手绘景点图标「印章」不再是实心方块（朱文圆印）。

背景：N37 取证（reports/_n37/n37_badge_crop.png）坐实 —— 图标右下角的实心
干红方印与名称前的 5A 方形徽标并排时，观感上是「两块方记」。N37 去掉了
徽标的实心方块，N38 把图标这侧也改成**朱文圆印**（空心红圈 + 红字）。

判据（对 regions/cn/assets/spot_icons.json 里全部 5A 图标逐张量）：
  A1  图标总数 == spots.json 里 level=="5A" 的条数；每张 72x72 RGBA 且可解码
  A2  印章区（bbox 44..70）干红像素占比 <= 35%  —— 实心方块时约 75%+，空心圆环约 15%
  A3  印章内孔：圆心半径 6.5 内非干红像素 >= 50% —— 实心方块时约 20%（只有白字是白的）
  A4  印章不是实心横条：任一行连续干红像素 <= 16px —— 实心方块时约 24px
  A5  每张图标都还有印章（干红像素 >= 20），没有把印章整个删掉
  A6  印章整体收小：干红像素的外接框宽/高 <= 24px（角标化）

「干红」的严格定义（V2，首跑口径 V1 出过误报，见下）：
  V1 = alpha>=120 且「最近调色板色 == dryred」
  V1 会把主景的深棕描边 (111,87,58) 误判成干红（该色离 DRYRED(156,74,60)
  的距离比离 INK(58,36,18) 更近），于是 A4 把主景的「建筑底边地平线」当成
  「印章实心横条」误报（首跑 22/359 张 FAIL，worst=23px）。
  决定性实验（reports/_n38_seal_row.py）：把 draw_seal 置空重画同一张图标，
  y=46 那 23 个不透明像素原样存在 ⇒ 红杠属于主景，印章本身没有横条。
  V2 = V1 且「到 DRYRED 的距离平方 <= 1163」（1163 = DRYRED 与调色板次近色
  TERRA 的距离平方），即「确实是印章用的那支干红」，而不是「最近色恰好是干红」。

用法：py -3 -X utf8 reports/check_n38_seal.py
退出码 0 = 全过。

注：本脚本刻意只用 pathlib，不碰 os.path —— 本机 reports/ 目录下曾出现
ntpath 遮蔽（见 docs/handoff-2026-12-26-n38-*.md 的「本轮工具坑」），
os.path.dirname 报 AttributeError。
"""
from __future__ import annotations

import base64
import io
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ICONS_JSON = str(ROOT / "regions" / "cn" / "assets" / "spot_icons.json")
SPOTS_JSON = str(ROOT / "regions" / "cn" / "spots.json")

# 图标调色板（make_cn_spot_icons.py 同口径），用于最近色分类
PALETTE = {
    "dryred": (156, 74, 60),
    "terra": (181, 97, 63),
    "ink": (58, 36, 18),
    "paper": (247, 238, 212),
    "celadon": (124, 154, 134),
    "ochre": (199, 154, 78),
    "slate": (107, 127, 156),
    "sand": (217, 192, 138),
}

SEAL_CX, SEAL_CY = 57.0, 56.5          # 新印章圆心（make_cn_spot_icons.draw_seal）
BOX = (44, 44, 70, 70)                 # 印章分析窗口（含旧方印位置）
HOLE_R = 6.5                           # 内孔半径
MAX_RUN = 16                           # 单行连续干红像素上限
MAX_FILL = 0.35                        # 印章区干红占比上限
MIN_HOLE = 0.50                        # 内孔非干红占比下限
MAX_SPAN = 24                          # 印章外接框上限
MIN_RED = 20                           # 每张图标的印章像素下限
DRYRED = PALETTE["dryred"]             # 印章干红
RED_MAX_D2 = 1163                      # 「确实是那支干红」的距离平方上限

PASS = 0
FAIL = 0


def chk(cid, ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(("PASS " if ok else "FAIL ") + cid + " | " + msg)


def nearest_dryred(rgb):
    """True if the pixel really is the seal's dry red (strict V2 rule)."""
    d_red = ((rgb[0] - DRYRED[0]) ** 2 + (rgb[1] - DRYRED[1]) ** 2
             + (rgb[2] - DRYRED[2]) ** 2)
    if d_red > RED_MAX_D2:
        return False
    best = None
    best_d = 1 << 30
    for _name, col in PALETTE.items():
        d = (rgb[0] - col[0]) ** 2 + (rgb[1] - col[1]) ** 2 + (rgb[2] - col[2]) ** 2
        if d < best_d:
            best_d = d
            best = _name
    return best == "dryred"


def analyse(img):
    im = img.convert("RGBA")
    w, h = im.size
    px = im.load()
    red = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a < 120:
                continue
            red[y][x] = nearest_dryred((r, g, b))

    x0, y0, x1, y1 = BOX
    box_red = 0
    box_area = 0
    xs, ys = [], []
    max_run = 0
    for y in range(y0, y1):
        run = 0
        for x in range(x0, x1):
            box_area += 1
            if red[y][x]:
                box_red += 1
                run += 1
                xs.append(x)
                ys.append(y)
            else:
                run = 0
            if run > max_run:
                max_run = run

    hole_total = 0
    hole_red = 0
    for y in range(h):
        for x in range(w):
            if (x - SEAL_CX) ** 2 + (y - SEAL_CY) ** 2 <= HOLE_R * HOLE_R:
                hole_total += 1
                if red[y][x]:
                    hole_red += 1
    hole_free = 0.0 if hole_total == 0 else (hole_total - hole_red) / float(hole_total)

    total_red = sum(1 for y in range(h) for x in range(w) if red[y][x])
    span = (max(xs) - min(xs) + 1) if xs else 0
    span_h = (max(ys) - min(ys) + 1) if ys else 0
    return {
        "fill": box_red / float(box_area) if box_area else 0.0,
        "hole_free": hole_free,
        "max_run": max_run,
        "total_red": total_red,
        "span": span,
        "span_h": span_h,
    }


def main():
    if not Path(ICONS_JSON).exists():
        print("FAIL A0 | 缺少 " + ICONS_JSON)
        return 1
    with open(ICONS_JSON, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    icons = doc.get("icons", {})
    meta = doc.get("meta", {})

    with open(SPOTS_JSON, "r", encoding="utf-8") as fh:
        spots = json.load(fh)
    five_a = [s for s in spots.get("spots", []) if str(s.get("level", "")).strip() == "5A"]

    chk("A1 图标总数与 5A 条数一致", len(icons) == len(five_a),
        "icons=%d 5A=%d meta.count=%s" % (len(icons), len(five_a), meta.get("count")))

    bad_size = []
    stats = []
    for sid, url in icons.items():
        raw = url.split(",", 1)[1] if url.startswith("data:image/png;base64,") else ""
        try:
            img = Image.open(io.BytesIO(base64.b64decode(raw)))
        except Exception as exc:  # pragma: no cover
            bad_size.append("%s:decode(%s)" % (sid, exc))
            continue
        if img.size != (72, 72) or img.mode != "RGBA":
            bad_size.append("%s:%s/%s" % (sid, img.size, img.mode))
        stats.append((sid, analyse(img)))
    chk("A1b 全部图标 72x72 RGBA 且可解码", not bad_size,
        "bad=%d %s" % (len(bad_size), bad_size[:3]))

    if not stats:
        print("FAIL A2 | 没有可分析的图标")
        return 1

    fill_bad = [(s, st["fill"]) for s, st in stats if st["fill"] > MAX_FILL]
    worst_fill = max(st["fill"] for _s, st in stats)
    chk("A2 印章区干红像素占比 <= 35%（不再是实心方块）", not fill_bad,
        "worst=%.3f bad=%d %s" % (worst_fill, len(fill_bad),
                                  [(s, round(v, 3)) for s, v in fill_bad[:3]]))

    hole_bad = [(s, st["hole_free"]) for s, st in stats if st["hole_free"] < MIN_HOLE]
    worst_hole = min(st["hole_free"] for _s, st in stats)
    chk("A3 印章内孔非干红占比 >= 50%（空心圆环）", not hole_bad,
        "worst=%.3f bad=%d %s" % (worst_hole, len(hole_bad),
                                  [(s, round(v, 3)) for s, v in hole_bad[:3]]))

    run_bad = [(s, st["max_run"]) for s, st in stats if st["max_run"] > MAX_RUN]
    worst_run = max(st["max_run"] for _s, st in stats)
    chk("A4 单行连续干红像素 <= 16px（不是实心横条）", not run_bad,
        "worst=%d bad=%d %s" % (worst_run, len(run_bad), [(s, v) for s, v in run_bad[:3]]))

    gone_bad = [(s, st["total_red"]) for s, st in stats if st["total_red"] < MIN_RED]
    min_red = min(st["total_red"] for _s, st in stats)
    chk("A5 每张图标都还带着印章（未被整体删除）", not gone_bad,
        "min=%d bad=%d %s" % (min_red, len(gone_bad), [(s, v) for s, v in gone_bad[:3]]))

    span_bad = [(s, st["span"], st["span_h"]) for s, st in stats
                if st["span"] > MAX_SPAN or st["span_h"] > MAX_SPAN]
    worst_span = max(max(st["span"], st["span_h"]) for _s, st in stats)
    chk("A6 印章整体收小：干红外接框 <= 24px（已收小并角标化）", not span_bad,
        "worst=%d bad=%d %s" % (worst_span, len(span_bad), span_bad[:3]))

    print("---- 明细（抽样 5 张）----")
    for sid, st in stats[:5]:
        print("  %-16s fill=%.3f hole_free=%.3f max_run=%d red=%d span=%dx%d"
              % (sid, st["fill"], st["hole_free"], st["max_run"], st["total_red"],
                 st["span"], st["span_h"]))

    print("TOTAL=%d PASS=%d FAIL=%d" % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
