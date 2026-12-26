#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N39 数据门禁：印章「单独渲染」口径（补 N38 §5 教训）+ 359 张缩略图总览。

为什么必须再加一道门禁
----------------------
N38 首跑 A4（单行连续干红 <= 16px）时 FAIL 22/359、worst=23px，但根因**不是图标
有实心横条**，而是**度量口径错了**：门禁在整张图标里按「最近调色板色 == 干红」
找红像素，把主景的深棕描边 (111,87,58) 误判成干红（该色离 DRYRED(156,74,60)
比离 INK(58,36,18) 更近），于是把主景的「建筑底边地平线」当成了印章的实心横条。
决定性实验 reports/_n38/seal_row.py：把 draw_seal 置空重画同一张图标，y=46 那
23 个不透明像素**原样存在** ⇒ 属主景、不属印章。

正解 = **把印章单独渲染出来再量**。本脚本直接调用
build_cn/make_cn_spot_icons.py 的 draw_seal()，在一张空白画布上只画印章，得到
「印章层」；所有形状判据改在印章层上量 ⇒ 主景再也不可能污染测量。

门禁（对全部 359 张 5A 图标逐张量）
  S1 印章层存在：可见像素(alpha>=12) >= 80            —— 印章没被整体删掉
  S2 圆环闭合：60 个方向角在环带 r∈[7.5,10.5] 命中干红 >= 85% —— 是圈不是色块
  S3 印章层无实心横条：任一行连续干红 <= 16px          —— A4 的独立口径
  S4 印章层内孔非红 >= 50%                            —— A3 的独立口径
  S5 印章层外接框 <= 24px                             —— A6 的独立口径
  S6 整图里印章仍可见：整图印章区干红 >= 印章层干红*0.75 —— 未被主景吞掉
  S7 整图口径复算：N38 的 A1~A6 用**同一阈值**重算仍全 PASS（阈值一条未放宽）

用法：py -3 -X utf8 reports/check_n39_seal.py
     py -3 -X utf8 reports/check_n39_seal.py --no-sheet   # 跳过总览图
退出码 0 = 全过。

产物：reports/_n39/contact_sheet_{1,2,3}.png（359 张 5A 图标缩略图总览，供肉眼全量复核）
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build_cn"))
sys.path.insert(0, str(ROOT / "reports"))

import make_cn_spot_icons as mk          # noqa: E402
import check_n38_seal as n38             # noqa: E402  (N38 数据门禁，阈值与口径复用)

ICONS_JSON = ROOT / "regions" / "cn" / "assets" / "spot_icons.json"
SPOTS_JSON = ROOT / "regions" / "cn" / "spots.json"
OUT_DIR = ROOT / "reports" / "_n39"

# ---- 阈值（全部来自设计意图，见 build_cn/make_cn_spot_icons.py 的 draw_seal）----
MIN_SEAL_VISIBLE = 80      # 环周长 2*pi*9≈57 px x 2px 宽 ≈ 113 px，缩放后仍应 > 80
MIN_RING_COVER = 0.85      # 环带命中率
MAX_SEAL_RUN = 16          # 同 A4
MIN_SEAL_HOLE = 0.50       # 同 A3
MAX_SEAL_SPAN = 24         # 同 A6
MIN_VISIBLE_RATIO = 0.75   # 整图里印章可见度相对印章层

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
# 印章单独渲染
# --------------------------------------------------------------------------- #
def render_seal_only(spot):
    """只画印章层（不画主景），返回 72x72 RGBA。

    与 render_icon 的唯一差别：不调用 ARCHETYPES / render_photo_icon，
    只调用 draw_seal()。底纹（wash_ellipse）的随机形状会与整图略有差异
    （rng 消耗顺序不同），但环与字的形状判据完全一致。
    """
    big = Image.new("RGBA", (mk.SIZE * mk.SUPERSAMPLE, mk.SIZE * mk.SUPERSAMPLE),
                    (0, 0, 0, 0))
    rng = random.Random(mk.stable_seed(str(spot.get("id", ""))))
    c = mk.Ctx(big, rng, k=mk.SUPERSAMPLE)
    arch = mk.classify(spot)
    font = mk.load_font(12 * mk.SUPERSAMPLE)
    mk.draw_seal(c, font, mk.pick_char(spot.get("name"), arch))
    img = big.resize((mk.SIZE, mk.SIZE), Image.LANCZOS)
    alpha = img.getchannel("A").point(lambda v: 0 if v < 12 else v)
    img.putalpha(alpha)
    return img


def red_mask(img):
    """RGBA -> 二值「干红」掩码（沿用 N38 的 V2 严格口径：alpha>=120 且到 DRYRED
    的距离平方 <= 1163）。"""
    im = img.convert("RGBA")
    w, h = im.size
    px = im.load()
    mask = [[False] * w for _ in range(h)]
    for y in range(h):
        row = mask[y]
        for x in range(w):
            r, g, b, a = px[x, y]
            if a >= 120 and n38.nearest_dryred((r, g, b)):
                row[x] = True
    return mask, w, h


def seal_metrics(img):
    """印章层度量：可见像素 / 环带覆盖 / 最大连续红 / 内孔非红 / 外接框。"""
    im = img.convert("RGBA")
    w, h = im.size
    px = im.load()
    red = [[False] * w for _ in range(h)]
    visible = 0
    for y in range(h):
        row = red[y]
        for x in range(w):
            r, g, b, a = px[x, y]
            if a >= 12:
                visible += 1
            if a >= 120 and n38.nearest_dryred((r, g, b)):
                row[x] = True

    max_run = 0
    for y in range(h):
        run = 0
        for x in range(w):
            if red[y][x]:
                run += 1
                if run > max_run:
                    max_run = run
            else:
                run = 0

    hole_total = 0
    hole_red = 0
    for y in range(h):
        for x in range(w):
            if (x - n38.SEAL_CX) ** 2 + (y - n38.SEAL_CY) ** 2 <= n38.HOLE_R ** 2:
                hole_total += 1
                if red[y][x]:
                    hole_red += 1
    hole_free = 0.0 if hole_total == 0 else (hole_total - hole_red) / float(hole_total)

    xs = []
    ys = []
    for y in range(h):
        row = red[y]
        for x in range(w):
            if row[x]:
                xs.append(x)
                ys.append(y)
    span_x = (max(xs) - min(xs) + 1) if xs else 0
    span_y = (max(ys) - min(ys) + 1) if ys else 0

    covered = 0
    for i in range(60):
        ang = 2.0 * math.pi * i / 60.0
        hit = False
        for rr in (7.5, 8.0, 8.5, 9.0, 9.5, 10.0, 10.5):
            sx = int(round(n38.SEAL_CX + rr * math.cos(ang)))
            sy = int(round(n38.SEAL_CY + rr * math.sin(ang)))
            if 0 <= sx < w and 0 <= sy < h and red[sy][sx]:
                hit = True
                break
        if hit:
            covered += 1

    return {
        "visible": visible,
        "cover": covered / 60.0,
        "max_run": max_run,
        "hole_free": hole_free,
        "span": max(span_x, span_y),
        "red_total": len(xs),
    }


def full_metrics(img):
    """整图度量：印章区(BOX)干红数 + 主景在印章盘内的占比（供人工分诊）。"""
    im = img.convert("RGBA")
    w, h = im.size
    px = im.load()
    red = [[False] * w for _ in range(h)]
    for y in range(h):
        row = red[y]
        for x in range(w):
            r, g, b, a = px[x, y]
            if a >= 120 and n38.nearest_dryred((r, g, b)):
                row[x] = True

    x0, y0, x1, y1 = n38.BOX
    box_red = 0
    for y in range(y0, y1):
        row = red[y]
        for x in range(x0, x1):
            if row[x]:
                box_red += 1

    # 印章盘内「非干红且不透明」的像素 = 主景压在印章底下（视觉拥挤度）
    disc_total = 0
    disc_main = 0
    for y in range(h):
        for x in range(w):
            if (x - n38.SEAL_CX) ** 2 + (y - n38.SEAL_CY) ** 2 <= 10.0 ** 2:
                disc_total += 1
                r, g, b, a = px[x, y]
                if a >= 120 and not red[y][x]:
                    disc_main += 1
    busy = 0.0 if disc_total == 0 else disc_main / float(disc_total)
    return {"box_red": box_red, "busy": busy}


# --------------------------------------------------------------------------- #
# 缩略图总览
# --------------------------------------------------------------------------- #
def write_contact_sheets(items, per_sheet=120, cell=100, cols=12):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        font = mk.load_font(11)
    except Exception:
        font = None
    if font is None:
        font = ImageFont.load_default()
    paths = []
    for s in range(0, len(items), per_sheet):
        chunk = items[s:s + per_sheet]
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cell, rows * cell), (250, 248, 242))
        d = ImageDraw.Draw(sheet)
        for i, (_sid, img) in enumerate(chunk):
            cx = (i % cols) * cell
            cy = (i // cols) * cell
            d.rectangle([cx, cy, cx + cell - 1, cy + cell - 1], outline=(214, 205, 188))
            d.text((cx + 3, cy + 2), str(s + i + 1), fill=(120, 110, 95), font=font)
            im = img.convert("RGBA")
            bg = Image.new("RGBA", im.size, (250, 248, 242, 255))
            bg.alpha_composite(im)
            sheet.paste(bg.convert("RGB"), (cx + (cell - im.size[0]) // 2,
                                           cy + (cell - im.size[1]) // 2))
        p = OUT_DIR / ("contact_sheet_%d.png" % (len(paths) + 1))
        sheet.save(p)
        paths.append(p)
    return paths


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-sheet", action="store_true", help="跳过缩略图总览图")
    args = ap.parse_args()

    if not ICONS_JSON.exists():
        print("FAIL S0 | 缺少 " + str(ICONS_JSON))
        return 1
    with open(ICONS_JSON, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    icons = doc.get("icons", {})
    with open(SPOTS_JSON, "r", encoding="utf-8") as fh:
        spots = json.load(fh)
    five_a = [s for s in spots.get("spots", []) if str(s.get("level", "")).strip() == "5A"]
    by_id = {str(s.get("id", "")): s for s in five_a}

    chk("S0 5A 条数与图标数一致", len(icons) == len(five_a),
        "icons=%d 5A=%d" % (len(icons), len(five_a)))

    rows = []
    bad_decode = []
    for sid in sorted(icons):
        spot = by_id.get(sid)
        if spot is None:
            bad_decode.append("%s:no-spot" % sid)
            continue
        raw = icons[sid].split(",", 1)[1] if icons[sid].startswith("data:image/png;base64,") else ""
        try:
            full = Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGBA")
        except Exception as exc:
            bad_decode.append("%s:decode(%s)" % (sid, exc))
            continue
        seal = render_seal_only(spot)
        sm = seal_metrics(seal)
        fm = full_metrics(full)
        a = n38.analyse(full)
        rows.append({"sid": sid, "name": spot.get("name", ""), "sm": sm, "fm": fm, "a": a,
                     "full": full})
    chk("S0b 全部 5A 图标可解码且能对上 spot", not bad_decode,
        "bad=%d %s" % (len(bad_decode), bad_decode[:3]))
    if not rows:
        print("FAIL S1 | 没有可分析的图标")
        return 1

    # ---- S1 印章层存在 ----
    bad = [r for r in rows if r["sm"]["visible"] < MIN_SEAL_VISIBLE]
    chk("S1 印章层存在（可见像素 >= %d，未被整体删除）" % MIN_SEAL_VISIBLE, not bad,
        "min=%d bad=%d %s" % (min(r["sm"]["visible"] for r in rows), len(bad),
                               [(r["sid"], r["sm"]["visible"]) for r in bad[:3]]))

    # ---- S2 圆环闭合 ----
    bad = [r for r in rows if r["sm"]["cover"] < MIN_RING_COVER]
    chk("S2 圆环闭合（60 方向角环带命中率 >= %.0f%%）" % (MIN_RING_COVER * 100), not bad,
        "worst=%.3f bad=%d %s" % (min(r["sm"]["cover"] for r in rows), len(bad),
                                  [(r["sid"], round(r["sm"]["cover"], 3)) for r in bad[:3]]))

    # ---- S3 印章层无实心横条（A4 独立口径）----
    bad = [r for r in rows if r["sm"]["max_run"] > MAX_SEAL_RUN]
    chk("S3 印章层单行连续干红 <= %dpx（不是实心横条）" % MAX_SEAL_RUN, not bad,
        "worst=%d bad=%d %s" % (max(r["sm"]["max_run"] for r in rows), len(bad),
                                [(r["sid"], r["sm"]["max_run"]) for r in bad[:3]]))

    # ---- S4 印章层内孔非红（A3 独立口径）----
    bad = [r for r in rows if r["sm"]["hole_free"] < MIN_SEAL_HOLE]
    chk("S4 印章层内孔非干红 >= %.0f%%（空心圆环）" % (MIN_SEAL_HOLE * 100), not bad,
        "worst=%.3f bad=%d %s" % (min(r["sm"]["hole_free"] for r in rows), len(bad),
                                  [(r["sid"], round(r["sm"]["hole_free"], 3)) for r in bad[:3]]))

    # ---- S5 印章层外接框（A6 独立口径）----
    bad = [r for r in rows if r["sm"]["span"] > MAX_SEAL_SPAN]
    chk("S5 印章层外接框 <= %dpx（已角标化）" % MAX_SEAL_SPAN, not bad,
        "worst=%d bad=%d %s" % (max(r["sm"]["span"] for r in rows), len(bad),
                                [(r["sid"], r["sm"]["span"]) for r in bad[:3]]))

    # ---- S6 整图里印章仍然可见 ----
    ratios = []
    for r in rows:
        base = max(1, r["sm"]["red_total"])
        ratios.append((r["fm"]["box_red"] / float(base), r))
    bad = [(v, r) for v, r in ratios if v < MIN_VISIBLE_RATIO]
    chk("S6 整图里印章仍可见（整图印章区干红 >= 印章层干红 * %.2f）" % MIN_VISIBLE_RATIO,
        not bad,
        "worst=%.3f bad=%d %s" % (min(v for v, _r in ratios), len(bad),
                                  [(r["sid"], round(v, 3)) for v, r in bad[:3]]))

    # ---- S7 整图口径复算（N38 的 A1~A6，同阈值）----
    fill_bad = [(r["sid"], r["a"]["fill"]) for r in rows if r["a"]["fill"] > n38.MAX_FILL]
    chk("S7a 整图复算 A2 印章区干红占比 <= %.0f%%" % (n38.MAX_FILL * 100), not fill_bad,
        "worst=%.3f bad=%d" % (max(r["a"]["fill"] for r in rows), len(fill_bad)))
    hole_bad = [(r["sid"], r["a"]["hole_free"]) for r in rows if r["a"]["hole_free"] < n38.MIN_HOLE]
    chk("S7b 整图复算 A3 内孔非干红 >= %.0f%%" % (n38.MIN_HOLE * 100), not hole_bad,
        "worst=%.3f bad=%d" % (min(r["a"]["hole_free"] for r in rows), len(hole_bad)))
    run_bad = [(r["sid"], r["a"]["max_run"]) for r in rows if r["a"]["max_run"] > n38.MAX_RUN]
    chk("S7c 整图复算 A4 单行连续干红 <= %dpx" % n38.MAX_RUN, not run_bad,
        "worst=%d bad=%d" % (max(r["a"]["max_run"] for r in rows), len(run_bad)))
    gone_bad = [r["sid"] for r in rows if r["a"]["total_red"] < n38.MIN_RED]
    chk("S7d 整图复算 A5 印章未被整体删除（干红 >= %d）" % n38.MIN_RED, not gone_bad,
        "min=%d bad=%d" % (min(r["a"]["total_red"] for r in rows), len(gone_bad)))
    span_bad = [(r["sid"], r["a"]["span"]) for r in rows
                if r["a"]["span"] > n38.MAX_SPAN or r["a"]["span_h"] > n38.MAX_SPAN]
    chk("S7e 整图复算 A6 干红外接框 <= %dpx" % n38.MAX_SPAN, not span_bad,
        "worst=%d bad=%d" % (max(max(r["a"]["span"], r["a"]["span_h"]) for r in rows),
                             len(span_bad)))

    # ---- 分诊信息（不设硬阈值，供人工复核挑图）----
    print("---- 分诊：印章底下主景最挤的 12 张（busy = 印章盘内不透明非红像素占比）----")
    for r in sorted(rows, key=lambda r: -r["fm"]["busy"])[:12]:
        print("  %-16s busy=%.3f sealRed=%d boxRed=%d cover=%.2f  %s"
              % (r["sid"], r["fm"]["busy"], r["sm"]["red_total"], r["fm"]["box_red"],
                 r["sm"]["cover"], r["name"][:12]))
    print("---- 分诊：印章可见度 ratio 最低的 8 张 ----")
    for v, r in sorted(ratios, key=lambda t: t[0])[:8]:
        print("  %-16s ratio=%.3f sealRed=%d boxRed=%d busy=%.3f  %s"
              % (r["sid"], v, r["sm"]["red_total"], r["fm"]["box_red"], r["fm"]["busy"],
                 r["name"][:12]))
    print("---- 分诊：印章层最淡/最小（visible 最低 8 张）----")
    for r in sorted(rows, key=lambda r: r["sm"]["visible"])[:8]:
        print("  %-16s visible=%d cover=%.2f span=%d  %s"
              % (r["sid"], r["sm"]["visible"], r["sm"]["cover"], r["sm"]["span"],
                 r["name"][:12]))

    # ---- 缩略图总览 ----
    if not args.no_sheet:
        items = [(r["sid"], r["full"]) for r in rows]
        paths = write_contact_sheets(items)
        print("---- 缩略图总览 ----")
        for p in paths:
            print("  " + str(p) + " (%d B)" % p.stat().st_size)
        with open(OUT_DIR / "contact_sheet_index.json", "w", encoding="utf-8") as fh:
            json.dump([{"n": i + 1, "sid": r["sid"], "name": r["name"]}
                       for i, r in enumerate(rows)], fh, ensure_ascii=False, indent=1)

    print("---- 抽样明细（前 5 张）----")
    for r in rows[:5]:
        print("  %-16s visible=%d cover=%.2f max_run=%d hole=%.3f span=%d ratio=%.2f"
              % (r["sid"], r["sm"]["visible"], r["sm"]["cover"], r["sm"]["max_run"],
                 r["sm"]["hole_free"], r["sm"]["span"],
                 r["fm"]["box_red"] / float(max(1, r["sm"]["red_total"]))))

    print("TOTAL=%d PASS=%d FAIL=%d" % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
