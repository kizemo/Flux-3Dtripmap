#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate one hand-drawn (sketch) PNG icon per 5A tourist spot in the CN dataset.

Input : regions/cn/spots.json          (spots with level == "5A")
Output: regions/cn/assets/spot_icons.json
          {"meta": {...}, "icons": {"<spot id>": "data:image/png;base64,..."}}

Every icon is a 72x72 RGBA PNG with a transparent background: one hand-drawn
landmark silhouette (upper ~60%) plus a small dry-red seal carrying a single
Chinese character (lower right).

No network, no image model: everything is drawn with Pillow primitives whose
long strokes are jittered by a seeded random walk so the ink looks hand made.

Usage:
    py -3 -X utf8 build_cn/make_cn_spot_icons.py           # generate
    py -3 -X utf8 build_cn/make_cn_spot_icons.py --check   # validate output
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
import random
import re
import sys
from collections import Counter

from PIL import Image, ImageDraw, ImageFont

# --------------------------------------------------------------------------- #
# constants
# --------------------------------------------------------------------------- #

SIZE = 72
SUPERSAMPLE = 2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOTS_JSON = os.path.join(ROOT, "regions", "cn", "spots.json")
OUT_JSON = os.path.join(ROOT, "regions", "cn", "assets", "spot_icons.json")
SAMPLE_DIR = os.path.join(ROOT, "build_cn", "_sample_spot_icons")

INK = (58, 36, 18)          # #3a2412  deep sepia ink
PAPER = (247, 238, 212)    # #f7eed4  cream paper
CELADON = (124, 154, 134)   # #7c9a86  verdigris
OCHRE = (199, 154, 78)      # #c79a4e
TERRA = (181, 97, 63)       # #b5613f
SLATE = (107, 127, 156)     # #6b7f9c
SAND = (217, 192, 138)      # #d9c08a
DRYRED = (156, 74, 60)      # #9c4a3c

FONT_CANDIDATES = (
    "C:/Windows/Fonts/simsun.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simsunb.ttf",
)

# characters scanned in this exact order when picking the seal character
CHAR_PRIORITY = [
    "山", "峰", "岭", "岳", "塔", "阁", "寺", "庙", "宫", "殿", "祠", "窟", "洞",
    "佛", "崖", "瀑", "泉", "潭", "湖", "江", "河", "溪", "峡", "谷", "城", "关",
    "桥", "楼", "园", "林", "竹", "茶", "梯", "田", "坝", "滩", "岛", "海", "湾",
    "沙", "漠", "草", "原", "冰", "川", "湿", "地", "庄", "村", "镇", "街", "馆",
    "院", "石", "壁", "坪", "口",
]

# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #


def stable_seed(text: str) -> int:
    """Stable across runs and platforms (never Python's randomized hash())."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def darken(color, factor=0.76):
    return tuple(max(0, min(255, int(c * factor))) for c in color)


def lighten(color, factor=1.18):
    return tuple(max(0, min(255, int(c * factor))) for c in color)


def wave_pts(x0, x1, y, amp=1.6, n=10, phase=0.0):
    return [
        (x0 + (x1 - x0) * i / n, y + amp * math.sin(phase + math.pi * 2.0 * i / n))
        for i in range(n + 1)
    ]


def dome_pts(cx, base, rx, ry, n=22):
    """Half-ellipse dome sitting on `base`."""
    pts = []
    for i in range(n + 1):
        t = math.pi * (1.0 - i / n)
        pts.append((cx + rx * math.cos(t), base - ry * math.sin(t)))
    pts.append((cx + rx, base))
    pts.append((cx - rx, base))
    return pts


def ellipse_pts(cx, cy, rx, ry, n=28):
    return [
        (cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n))
        for i in range(n)
    ]


def load_font(size=15):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return None


# --------------------------------------------------------------------------- #
# sketch primitives
# --------------------------------------------------------------------------- #


class Ctx:
    """Drawing context: holds the RGBA image and a seeded RNG.

    All archetype code works in the 72x72 design space; `k` maps it onto the
    (optionally supersampled) canvas.
    """

    def __init__(self, img: Image.Image, rng: random.Random, k: float = 1.0):
        self.img = img
        self.rng = rng
        self.k = k

    def _s(self, pt):
        return (pt[0] * self.k, pt[1] * self.k)

    def _sw(self, width):
        return max(1, int(round(width * self.k)))

    # -- jittered geometry -------------------------------------------------- #

    def _walk(self, points, amp=0.7, seg=4.5, closed=False):
        rng = self.rng
        seq = list(points)
        if closed and seq:
            seq = seq + [seq[0]]
        out = []
        ox = oy = 0.0
        for i in range(len(seq) - 1):
            x0, y0 = seq[i]
            x1, y1 = seq[i + 1]
            dist = math.hypot(x1 - x0, y1 - y0)
            steps = max(1, int(dist / seg))
            for k in range(steps):
                t = k / steps
                ox = ox * 0.72 + rng.uniform(-0.38, 0.38)
                oy = oy * 0.72 + rng.uniform(-0.38, 0.38)
                ox = max(-amp, min(amp, ox))
                oy = max(-amp, min(amp, oy))
                out.append((x0 + (x1 - x0) * t + ox, y0 + (y1 - y0) * t + oy))
        if seq:
            x1, y1 = seq[-1]
            ox = ox * 0.72 + rng.uniform(-0.38, 0.38)
            oy = oy * 0.72 + rng.uniform(-0.38, 0.38)
            out.append((x1 + max(-amp, min(amp, ox)), y1 + max(-amp, min(amp, oy))))
        return out

    def _stroke(self, points, width, color, passes=2, closed=False):
        draw = ImageDraw.Draw(self.img)
        rng = self.rng
        k = self.k
        for p in range(passes):
            dx = 0.0 if p == 0 else rng.uniform(-0.45, 0.45) * k
            dy = 0.0 if p == 0 else rng.uniform(-0.45, 0.45) * k
            pts = [(x * k + dx, y * k + dy) for (x, y) in points]
            walk = self._walk(pts, amp=0.7 * k, seg=4.5 * k, closed=closed)
            if len(walk) >= 2:
                draw.line(walk, fill=color, width=self._sw(width), joint="curve")

    # -- public API --------------------------------------------------------- #

    def line(self, pts, width=2, color=INK, passes=2):
        self._stroke(pts, width, color, passes, closed=False)

    def poly(self, pts, width=2, color=INK, passes=2):
        self._stroke(pts, width, color, passes, closed=True)

    def rect(self, x0, y0, x1, y1, width=2, color=INK, passes=2):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], width, color, passes)

    def circle(self, cx, cy, r, width=2, color=INK, passes=2, n=34):
        pts = [
            (
                cx + r * math.cos(2 * math.pi * i / n),
                cy + r * math.sin(2 * math.pi * i / n),
            )
            for i in range(n)
        ]
        self._stroke(pts, width, color, passes, closed=True)

    def arc(self, cx, cy, r, a0, a1, width=2, color=INK, passes=2, n=22):
        pts = [
            (
                cx + r * math.cos(a0 + (a1 - a0) * i / n),
                cy + r * math.sin(a0 + (a1 - a0) * i / n),
            )
            for i in range(n + 1)
        ]
        self._stroke(pts, width, color, passes, closed=False)

    def ellipse(self, cx, cy, rx, ry, width=2, color=INK, passes=2, n=30):
        pts = [
            (
                cx + rx * math.cos(2 * math.pi * i / n),
                cy + ry * math.sin(2 * math.pi * i / n),
            )
            for i in range(n)
        ]
        self._stroke(pts, width, color, passes, closed=True)

    # -- watercolor --------------------------------------------------------- #

    def wash(self, pts, color, alpha=175, blobs=3, blob_r=(1.6, 3.6), factor=0.74):
        """Fill a polygon with translucent pigment and add edge pooling blobs."""
        if len(pts) < 3:
            return
        rng = self.rng
        k = self.k
        layer = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.polygon([self._s(p) for p in pts], fill=color + (alpha,))
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        pool = darken(color, factor)
        for _ in range(blobs):
            ex, ey = pts[rng.randrange(len(pts))]
            dx, dy = cx - ex, cy - ey
            length = math.hypot(dx, dy) or 1.0
            r = rng.uniform(*blob_r)
            off = rng.uniform(0.15, 0.85)
            bx = ex + dx / length * r * off * 1.4
            by = ey + dy / length * r * off * 1.4
            ld.ellipse(
                [(bx - r) * k, (by - r * 0.75) * k, (bx + r) * k, (by + r * 0.75) * k],
                fill=pool + (min(255, alpha + 45),),
            )
        self.img.alpha_composite(layer)

    def wash_ellipse(self, cx, cy, rx, ry, color, alpha=170, blobs=2):
        self.wash(ellipse_pts(cx, cy, rx, ry), color, alpha, blobs)

    def hatch(self, pts, color, width=1, spacing=3.0, direction=None, jitter=0.5):
        """Short jittered strokes clipped to a polygon (simple scanline test)."""
        if len(pts) < 3:
            return
        minx = min(p[0] for p in pts)
        maxx = max(p[0] for p in pts)
        miny = min(p[1] for p in pts)
        maxy = max(p[1] for p in pts)
        dx = direction[0] if direction else 0.0
        dy = direction[1] if direction else 1.0

        def inside(x, y):
            hit = False
            j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]
                xj, yj = pts[j]
                if (yi > y) != (yj > y):
                    xint = (xj - xi) * (y - yi) / ((yj - yi) or 1e-6) + xi
                    if x < xint:
                        hit = not hit
                j = i
            return hit

        y = miny + spacing * 0.5
        while y < maxy:
            x = minx + 1.0
            while x < maxx:
                if inside(x, y):
                    x2 = x + dx * spacing * 2.0
                    y2 = y + dy * spacing * 2.0
                    self.line(
                        [
                            (x + self.rng.uniform(-jitter, jitter), y + self.rng.uniform(-jitter, jitter)),
                            (x2 + self.rng.uniform(-jitter, jitter), y2 + self.rng.uniform(-jitter, jitter)),
                        ],
                        width=width,
                        color=color,
                        passes=1,
                    )
                    x += spacing * 2.0
                else:
                    x += spacing
            y += spacing


# --------------------------------------------------------------------------- #
# archetypes
# --------------------------------------------------------------------------- #

BASE = 45.0  # ground line of the silhouette area


def arch_mountain(c: Ctx):
    far = [(6, BASE), (17, 20), (24, 31), (35, 9), (45, 30), (53, 22), (66, BASE)]
    c.wash(far, SLATE, 150, blobs=3)
    near = [(4, BASE), (14, 30), (22, 38), (33, 19), (43, 36), (52, 27), (64, BASE)]
    c.wash(near, CELADON, 185, blobs=4)
    c.poly(near, 2, INK)
    # hatched shading on the right flank of the main peak
    c.hatch(
        [(33, 19), (43, 36), (40, BASE), (28, BASE)],
        darken(CELADON, 0.55),
        width=1,
        spacing=3.2,
        direction=(0.55, 1.0),
    )
    c.line([(31, 22), (34, 15), (37, 22)], 1, darken(SLATE, 0.6))


def arch_karst(c: Ctx):
    c.wash([(6, BASE), (66, BASE), (66, 34), (6, 34)], SLATE, 130, blobs=2)
    domes = [(19, 20, 12, 21), (38, 14, 13, 26), (55, 21, 10, 18)]
    for i, (cx, ry, rx, hh) in enumerate(domes):
        body = dome_pts(cx, BASE, rx, hh)
        c.wash(body, CELADON if i % 2 == 0 else SAND, 180, blobs=3)
        c.poly(body, 2, INK)
        c.hatch(body, darken(CELADON, 0.5), width=1, spacing=3.4, direction=(0, 1))
    c.line(wave_pts(6, 66, 33, 1.2, 9), 1, SLATE)


def arch_pagoda(c: Ctx):
    cx = 36.0
    tiers = [(17.0, 26.0, 37.0), (13.0, 15.0, 28.0), (9.0, 6.0, 20.0)]
    for half, top, base_y in tiers:
        body = [(cx - half * 0.52, top + 3), (cx + half * 0.52, top + 3),
                (cx + half * 0.52, base_y), (cx - half * 0.52, base_y)]
        c.wash(body, TERRA, 170, blobs=2)
        c.poly(body, 2, INK)
        roof = [
            (cx - half - 3.5, base_y - 1.5),
            (cx - half * 0.55, base_y - 7.5),
            (cx, base_y - 10.0),
            (cx + half * 0.55, base_y - 7.5),
            (cx + half + 3.5, base_y - 1.5),
            (cx + half * 0.6, base_y - 3.0),
            (cx - half * 0.6, base_y - 3.0),
        ]
        c.wash(roof, OCHRE, 185, blobs=3)
        c.poly(roof, 2, INK)
        c.line([(cx - half * 0.35, top + 3), (cx - half * 0.35, base_y - 2)], 1, darken(TERRA, 0.6))
        c.line([(cx + half * 0.35, top + 3), (cx + half * 0.35, base_y - 2)], 1, darken(TERRA, 0.6))
    c.line([(cx, 1.0), (cx, 5.0)], 2, INK)
    c.circle(cx, 1.0, 1.6, 1, INK)
    c.rect(cx - 11, BASE - 3, cx + 11, BASE, 2, INK)
    c.wash([(cx - 11, BASE - 3), (cx + 11, BASE - 3), (cx + 11, BASE), (cx - 11, BASE)], SAND, 170, 2)


def arch_temple(c: Ctx):
    roof = []
    for i in range(13):
        t = i / 12.0
        x = 12 + 48 * t
        y = 28 - 15 * (math.sin(math.pi * t) ** 0.72)
        roof.append((x, y))
    roof = [(10.0, 25.0)] + roof + [(62.0, 25.0)]
    roof = roof + [(58.0, 29.0), (14.0, 29.0)]
    c.wash(roof, TERRA, 185, blobs=4)
    c.poly(roof, 2, INK)
    for x in (20, 27, 34, 41, 48):
        c.line([(x, 28), (x, 37)], 2, INK)
        c.line([(x + 3.4, 28), (x + 3.4, 37)], 2, INK)
    c.wash([(12, 36), (56, 36), (58, 40), (10, 40)], OCHRE, 165, 2)
    c.poly([(12, 36), (56, 36), (58, 40), (10, 40)], 2, INK)
    c.rect(8, 40, 60, 45, 2, INK)
    c.wash([(8, 40), (60, 40), (60, 45), (8, 45)], SAND, 175, 2)


def arch_gate(c: Ctx):
    for x0, x1 in ((8, 24), (48, 64)):
        wall = [(x0, 45), (x0, 26), (x1, 26), (x1, 45)]
        c.wash(wall, SAND, 175, blobs=3)
        c.poly(wall, 2, INK)
        roof = [(x0 - 3, 25), (x0 + 4, 18), ((x0 + x1) / 2, 14), (x1 - 4, 18), (x1 + 3, 25),
                (x1 - 2, 27), (x0 + 2, 27)]
        c.wash(roof, TERRA, 180, blobs=3)
        c.poly(roof, 2, INK)
        c.rect(x0 + 3, 31, x1 - 3, 36, 1, INK)
    # central arch
    arch = [(26, 45), (26, 32)]
    for i in range(13):
        t = math.pi * (1 - i / 12.0)
        arch.append((36 + 10 * math.cos(t), 32 + 11 * math.sin(t)))
    arch += [(46, 45)]
    c.line(arch, 2, INK)
    c.line([(26, 32), (26, 45)], 2, INK)
    c.line([(46, 32), (46, 45)], 2, INK)
    c.wash([(8, 44), (64, 44), (64, 45), (8, 45)], SAND, 150, 1)


def arch_wall(c: Ctx):
    top = 26.0
    body = []
    x = 6.0
    while x < 66:
        body.append((x, top))
        body.append((x, top - 5))
        body.append((x + 5, top - 5))
        body.append((x + 5, top))
        x += 9
    body += [(66, BASE), (6, BASE)]
    c.wash(body, OCHRE, 175, blobs=4)
    c.poly(body, 2, INK)
    c.hatch(body, darken(OCHRE, 0.6), width=1, spacing=4.0, direction=(0.35, 1))
    # watchtower, receding
    tw = [(46, BASE), (46, 14), (62, 14), (62, BASE)]
    c.wash(tw, TERRA, 180, blobs=3)
    c.poly(tw, 2, INK)
    roof = [(44, 13), (54, 6), (64, 13), (54, 10)]
    c.wash(roof, TERRA, 190, blobs=2)
    c.poly(roof, 2, INK)


def arch_grotto(c: Ctx):
    # jagged cliff mass with a cave mouth cut into the lower middle
    cliff = [(5, BASE), (5, 22), (12, 12), (20, 17), (28, 8), (36, 14),
             (46, 7), (54, 15), (62, 10), (67, 20), (67, BASE)]
    c.wash(cliff, SLATE, 165, blobs=4)
    c.poly(cliff, 2, INK)
    c.hatch([(28, 8), (46, 7), (54, 15), (36, 22)], darken(SLATE, 0.6),
            width=1, spacing=3.6, direction=(0.4, 1))
    # cave mouth
    opening = [(26, BASE), (26, 31)]
    for i in range(13):
        t = math.pi * (1 - i / 12.0)
        opening.append((36 + 9 * math.cos(t), 31 + 9 * math.sin(t)))
    opening += [(46, BASE)]
    c.wash(opening, darken(SLATE, 0.5), 205, blobs=2)
    c.line(opening, 2, INK)
    # buddha silhouette inside the cave
    c.circle(36, 33, 2.8, 2, lighten(PAPER, 1.0))
    c.poly([(33.4, 36), (38.6, 36), (40, BASE), (32, BASE)], 2, lighten(PAPER, 1.0))
    c.line([(30.5, BASE), (41.5, BASE)], 2, INK)


def arch_lake(c: Ctx):
    c.wash([(6, 32), (66, 32), (66, BASE), (6, BASE)], SLATE, 155, blobs=3)
    for i, y in enumerate((35.0, 39.0, 43.0)):
        c.line(wave_pts(7, 65, y, 1.1, 8, phase=i * 0.7), 1, lighten(SLATE, 1.15))
    c.circle(54, 14, 5.0, 2, OCHRE)
    c.wash_ellipse(54, 14, 5.0, 5.0, OCHRE, 150, 1)
    for x, h in ((12, 13), (16, 10), (20, 14), (24, 9)):
        c.line([(x, 32), (x - 1.5, 32 - h)], 1, darken(CELADON, 0.7))
    c.line([(13, 30), (21, 26)], 1, darken(CELADON, 0.7))


def arch_river(c: Ctx):
    left = [(6, 12), (14, 20), (18, 30), (14, BASE), (6, BASE)]
    right = [(66, 14), (58, 22), (54, 32), (58, BASE), (66, BASE)]
    c.wash(left, CELADON, 175, blobs=3)
    c.wash(right, CELADON, 175, blobs=3)
    c.poly(left, 2, INK)
    c.poly(right, 2, INK)
    c.wash([(14, 24), (58, 24), (58, BASE), (14, BASE)], SLATE, 120, blobs=2)
    c.line(wave_pts(16, 56, 30, 2.0, 10, phase=0.4), 2, darken(SLATE, 0.75))
    c.line(wave_pts(16, 56, 36, 2.4, 10, phase=1.5), 2, darken(SLATE, 0.75))
    c.line(wave_pts(18, 54, 42, 1.8, 8, phase=2.6), 1, lighten(SLATE, 1.2))


def arch_waterfall(c: Ctx):
    left = [(6, 8), (22, 8), (20, 26), (24, BASE), (6, BASE)]
    right = [(66, 6), (50, 8), (52, 26), (46, BASE), (66, BASE)]
    c.wash(left, SAND, 180, blobs=3)
    c.wash(right, SAND, 180, blobs=3)
    c.poly(left, 2, INK)
    c.poly(right, 2, INK)
    c.wash([(21, 10), (51, 10), (49, 34), (23, 34)], CELADON, 120, blobs=2)
    for x in (26, 30, 34, 38, 42, 46):
        c.line([(x, 10), (x + c.rng.uniform(-1.5, 1.5), 33)], 2, darken(CELADON, 0.65))
    for i in range(5):
        c.arc(36, 34, 5 + i * 2.6, math.pi * 1.05, math.pi * 1.95, 1, lighten(SLATE, 1.2))
    c.wash_ellipse(36, 38, 14, 4.5, SLATE, 120, 2)


def arch_wetland(c: Ctx):
    c.wash([(6, 33), (66, 33), (66, BASE), (6, BASE)], SLATE, 150, blobs=3)
    c.line(wave_pts(7, 65, 37, 1.0, 8), 1, lighten(SLATE, 1.15))
    c.circle(20, 13, 5.0, 2, OCHRE)
    c.wash_ellipse(20, 13, 5.0, 5.0, OCHRE, 145, 1)
    for x, h in ((36, 14), (41, 11), (46, 16), (51, 10), (56, 13)):
        c.line([(x, 34), (x - 2, 34 - h)], 1, darken(CELADON, 0.65))
        c.line([(x, 34), (x + 2, 34 - h * 0.8)], 1, darken(CELADON, 0.65))
    # bird
    c.arc(44, 18, 4, math.pi * 0.95, math.pi * 1.55, 1, INK)
    c.arc(48, 18, 4, math.pi * 1.45, math.pi * 2.05, 1, INK)


def arch_desert(c: Ctx):
    c.wash([(6, 30), (26, 18), (46, 30), (66, 22), (66, BASE), (6, BASE)], OCHRE, 165, blobs=4)
    c.line(wave_pts(6, 66, 30, 4.0, 9, phase=0.2), 2, darken(OCHRE, 0.7))
    dune = [(6, 38), (24, 27), (44, 38), (66, 30), (66, BASE), (6, BASE)]
    c.wash(dune, SAND, 175, blobs=3)
    c.line(wave_pts(6, 66, 38, 4.5, 9, phase=1.4), 2, darken(SAND, 0.65))
    c.circle(54, 12, 4.5, 2, TERRA)
    c.wash_ellipse(54, 12, 4.5, 4.5, TERRA, 150, 1)


def arch_yardang(c: Ctx):
    blocks = [
        [(8, BASE), (10, 18), (22, 16), (24, BASE)],
        [(26, BASE), (28, 10), (42, 9), (44, BASE)],
        [(46, BASE), (48, 22), (60, 21), (62, BASE)],
    ]
    for i, b in enumerate(blocks):
        c.wash(b, TERRA if i % 2 == 0 else OCHRE, 175, blobs=3)
        c.poly(b, 2, INK)
        c.hatch(b, darken(TERRA, 0.6), width=1, spacing=4.0, direction=(0.2, 1))
    c.line([(4, BASE), (68, BASE)], 2, INK)


def arch_glacier(c: Ctx):
    blocks = [
        [(6, BASE), (8, 22), (24, 16), (28, BASE)],
        [(26, BASE), (30, 8), (46, 10), (48, BASE)],
        [(46, BASE), (50, 20), (64, 18), (66, BASE)],
    ]
    for i, b in enumerate(blocks):
        c.wash(b, CELADON if i % 2 == 0 else lighten(CELADON, 1.25), 180, blobs=3)
        c.poly(b, 2, INK)
        c.line([(b[0][0] + 3, b[0][1] - 6), (b[0][0] + 8, b[1][1] + 4)], 1, darken(CELADON, 0.6))
        c.line([(b[1][0] - 2, b[1][1] + 5), (b[2][0] - 8, b[2][1] - 8)], 1, darken(CELADON, 0.6))
    c.line([(4, BASE), (68, BASE)], 2, INK)


def arch_forest(c: Ctx):
    hill = [(6, BASE), (18, 33), (34, 28), (50, 34), (66, 29), (66, BASE), (6, BASE)]
    c.wash(hill, CELADON, 160, blobs=3)
    c.line(wave_pts(6, 66, 33, 4.0, 8), 2, darken(CELADON, 0.7))
    for cx, base, half, h in ((13, 42, 6, 16), (24, 43, 5, 13), (35, 42, 7, 18),
                              (47, 43, 5, 14), (58, 42, 6, 16)):
        tri = [(cx, base - h), (cx + half, base), (cx - half, base)]
        c.wash(tri, darken(CELADON, 0.88), 165, blobs=2)
        c.poly(tri, 2, INK)
    c.line([(4, BASE), (68, BASE)], 2, INK)


def arch_island(c: Ctx):
    c.wash([(6, 34), (66, 34), (66, BASE), (6, BASE)], SLATE, 145, blobs=3)
    island = [(20, 36), (28, 24), (38, 21), (48, 27), (54, 36)]
    c.wash(island, CELADON, 185, blobs=3)
    c.poly(island, 2, INK)
    c.line([(36, 24), (36, 15)], 2, INK)
    c.poly([(36, 15), (43, 19), (36, 21), (29, 19)], 2, INK)
    for i, y in enumerate((38.0, 41.5)):
        c.line(wave_pts(7, 65, y, 1.2, 8, phase=i * 0.9), 1, lighten(SLATE, 1.15))


def arch_bridge(c: Ctx):
    c.wash([(4, 34), (68, 34), (68, BASE), (4, BASE)], SLATE, 140, blobs=2)
    deck = []
    for i in range(15):
        t = i / 14.0
        deck.append((6 + 60 * t, 26 - 6 * math.sin(math.pi * t)))
    c.wash(deck + [(66, 30), (6, 30)], OCHRE, 185, blobs=3)
    c.line(deck, 2, INK)
    arch_pts = [(16, 30), (36, 44), (56, 30)]
    c.line(arch_pts, 2, INK)
    c.line([(6, 30), (66, 30)], 2, INK)
    for x in (14, 24, 34, 44, 54):
        c.line([(x, 26), (x, 31)], 1, darken(OCHRE, 0.6))
    for i, y in enumerate((39.0, 42.0)):
        c.line(wave_pts(7, 65, y, 0.9, 8, phase=i), 1, lighten(SLATE, 1.15))


def arch_museum(c: Ctx):
    body = [(12, 26), (60, 26), (60, 41), (12, 41)]
    c.wash(body, SAND, 175, blobs=3)
    c.poly(body, 2, INK)
    ped = [(12, 26), (36, 13), (60, 26)]
    c.wash(ped, TERRA, 185, blobs=3)
    c.poly(ped, 2, INK)
    for x in range(17, 57, 8):
        c.rect(x, 28, x + 4, 40, 2, INK)
    c.rect(9, 41, 63, 45, 2, INK)
    c.wash([(9, 41), (63, 41), (63, 45), (9, 45)], SAND, 160, 2)
    c.line([(30, 18), (36, 21), (42, 18)], 1, darken(TERRA, 0.6))


def arch_town(c: Ctx):
    houses = [(14, 34, 12), (30, 30, 14), (46, 34, 12)]
    for cx, top, w in houses:
        wall = [(cx - w / 2, 45), (cx - w / 2, top), (cx + w / 2, top), (cx + w / 2, 45)]
        c.wash(wall, OCHRE, 175, blobs=2)
        c.poly(wall, 2, INK)
        roof = [(cx - w / 2 - 3, top), (cx, top - 7), (cx + w / 2 + 3, top)]
        c.wash(roof, TERRA, 190, blobs=3)
        c.poly(roof, 2, INK)
        c.rect(cx - 2.5, top + 6, cx + 2.5, top + 12, 1, INK)
    c.rect(6, 43, 66, 46, 2, INK)
    c.wash([(6, 43), (66, 43), (66, 46), (6, 46)], SAND, 160, 1)


def arch_canyon(c: Ctx):
    left = [(4, 8), (22, 8), (20, 24), (26, 34), (22, BASE), (4, BASE)]
    right = [(68, 8), (50, 8), (52, 24), (46, 34), (50, BASE), (68, BASE)]
    c.wash(left, SAND, 180, blobs=3)
    c.wash(right, SAND, 180, blobs=3)
    c.poly(left, 2, INK)
    c.poly(right, 2, INK)
    c.hatch(left, darken(SAND, 0.6), width=1, spacing=4.0, direction=(0.3, 1))
    c.hatch(right, darken(SAND, 0.6), width=1, spacing=4.0, direction=(-0.3, 1))
    c.wash([(22, 36), (50, 36), (50, BASE), (22, BASE)], SLATE, 120, blobs=2)
    c.line(wave_pts(24, 48, 40, 1.6, 8, phase=0.3), 2, darken(SLATE, 0.75))


def arch_volcano(c: Ctx):
    cone = [(10, BASE), (30, 18), (38, 22), (46, 18), (64, BASE)]
    c.wash(cone, SLATE, 175, blobs=4)
    c.poly(cone, 2, INK)
    c.hatch([(10, BASE), (30, 18), (38, BASE)], darken(SLATE, 0.65), width=1, spacing=3.6, direction=(0.4, 1))
    # plume
    c.wash([(30, 18), (34, 12), (38, 18)], TERRA, 150, blobs=2)
    for i, (x0, y0) in enumerate(((32, 16), (36, 12), (30, 9))):
        c.line(
            [(x0, y0), (x0 + 3, y0 - 4), (x0 - 1, y0 - 8), (x0 + 2, y0 - 11)],
            2,
            darken(TERRA, 0.75),
        )
    c.circle(33, 4, 3.0, 1, darken(TERRA, 0.7))


def arch_spring(c: Ctx):
    pool = ellipse_pts(36, 38, 22, 8)
    c.wash(pool, CELADON, 175, blobs=4)
    c.poly(pool, 2, INK)
    c.line(wave_pts(18, 54, 38, 1.4, 8), 1, darken(CELADON, 0.6))
    for x in (26, 34, 42):
        c.line([(x, 30), (x + 2, 25), (x - 1, 20), (x + 2, 15)], 2, lighten(SLATE, 1.25))
    c.line([(4, 44), (16, 44)], 2, INK)
    c.line([(56, 44), (68, 44)], 2, INK)


def arch_garden(c: Ctx):
    c.wash([(6, BASE), (66, BASE), (66, 38), (6, 38)], CELADON, 150, blobs=2)
    for cx in (14, 56):
        c.line([(cx, 38), (cx, 24)], 2, INK)
        c.circle(cx, 21, 7, 2, INK)
        c.wash_ellipse(cx, 21, 7, 6.5, CELADON, 165, 2)
    roof = [(24, 22), (36, 12), (48, 22), (44, 25), (28, 25)]
    c.wash(roof, TERRA, 190, blobs=3)
    c.poly(roof, 2, INK)
    for x in (29, 36, 43):
        c.line([(x, 24), (x, 36)], 2, INK)
    c.line([(4, 38), (68, 38)], 2, INK)


def arch_lighthouse(c: Ctx):
    rocks = [(10, BASE), (16, 36), (30, 33), (42, 37), (56, 33), (64, BASE)]
    c.wash(rocks, SAND, 180, blobs=3)
    c.poly(rocks, 2, INK)
    tower = [(30, 36), (33, 14), (41, 14), (44, 36)]
    c.wash(tower, lighten(SAND, 1.05), 185, blobs=2)
    c.poly(tower, 2, INK)
    c.line([(31, 28), (43, 28)], 2, TERRA)
    c.line([(32, 21), (42, 21)], 2, TERRA)
    c.rect(31, 9, 43, 14, 2, INK)
    c.wash([(31, 9), (43, 9), (43, 14), (31, 14)], OCHRE, 175, 2)
    c.line([(43, 11), (60, 6)], 1, OCHRE)
    c.line([(43, 11), (60, 14)], 1, OCHRE)


def arch_tomb(c: Ctx):
    mound = dome_pts(36, BASE, 22, 17)
    c.wash(mound, CELADON, 175, blobs=3)
    c.poly(mound, 2, INK)
    c.line([(20, BASE), (52, BASE)], 2, INK)
    stele = [(30, 42), (42, 42), (42, 28), (36, 23), (30, 28)]
    c.wash(stele, SAND, 180, blobs=2)
    c.poly(stele, 2, INK)
    c.line([(33, 38), (39, 38)], 1, darken(SAND, 0.6))
    c.line([(33, 34), (39, 34)], 1, darken(SAND, 0.6))


def arch_canal(c: Ctx):
    c.wash([(6, 26), (30, 26), (30, BASE), (6, BASE)], OCHRE, 170, blobs=2)
    c.wash([(42, 26), (66, 26), (66, BASE), (42, BASE)], OCHRE, 170, blobs=2)
    c.poly([(6, 26), (30, 26), (30, BASE), (6, BASE)], 2, INK)
    c.poly([(42, 26), (66, 26), (66, BASE), (42, BASE)], 2, INK)
    c.wash([(30, 26), (42, 26), (42, BASE), (30, BASE)], SLATE, 145, blobs=2)
    c.line(wave_pts(31, 41, 34, 0.8, 4), 1, lighten(SLATE, 1.15))
    boat = [(24, 30), (40, 30), (37, 36), (27, 36)]
    c.wash(boat, TERRA, 185, blobs=2)
    c.poly(boat, 2, INK)
    c.line([(32, 30), (32, 21)], 2, INK)
    c.poly([(32, 21), (40, 29), (32, 29)], 2, INK)


def arch_panda(c: Ctx):
    for x in (12, 60):
        c.line([(x, 44), (x + (1 if x < 30 else -1), 12)], 2, darken(CELADON, 0.6))
        for k in range(3):
            y = 16 + k * 9
            c.line([(x, y), (x + 7, y - 3)], 1, darken(CELADON, 0.6))
            c.line([(x, y), (x - 7, y - 3)], 1, darken(CELADON, 0.6))
    head = ellipse_pts(36, 28, 15, 13)
    c.wash(head, lighten(PAPER, 1.02), 210, blobs=2)
    c.poly(head, 2, INK)
    c.circle(26, 18, 4.6, 2, INK)
    c.circle(46, 18, 4.6, 2, INK)
    c.wash_ellipse(26, 18, 4.6, 4.6, INK, 200, 1)
    c.wash_ellipse(46, 18, 4.6, 4.6, INK, 200, 1)
    c.wash_ellipse(30, 27, 3.4, 4.2, INK, 210, 1)
    c.wash_ellipse(42, 27, 3.4, 4.2, INK, 210, 1)
    c.ellipse(36, 32, 2.6, 2.0, 2, INK)


def arch_desertfort(c: Ctx):
    wall = [(6, BASE), (6, 32), (66, 32), (66, BASE)]
    c.wash(wall, OCHRE, 170, blobs=3)
    c.poly(wall, 2, INK)
    for x in range(8, 66, 8):
        c.rect(x, 27, x + 5, 32, 2, INK)
    fort = [(24, 32), (24, 16), (48, 16), (48, 32)]
    c.wash(fort, SAND, 180, blobs=3)
    c.poly(fort, 2, INK)
    for x in range(25, 48, 6):
        c.rect(x, 11, x + 4, 16, 2, INK)
    c.rect(33, 22, 39, 32, 2, INK)
    c.line([(36, 11), (36, 3)], 2, INK)
    c.poly([(36, 3), (46, 6), (36, 9)], 2, TERRA)


def arch_generic(c: Ctx):
    hill = [(6, BASE), (20, 28), (36, 22), (52, 30), (66, 26), (66, BASE), (6, BASE)]
    c.wash(hill, CELADON, 165, blobs=3)
    c.line(wave_pts(6, 66, 29, 3.6, 8), 2, darken(CELADON, 0.7))
    c.circle(54, 13, 5.5, 2, TERRA)
    c.wash_ellipse(54, 13, 5.5, 5.5, TERRA, 155, 1)
    c.arc(22, 14, 5, math.pi * 0.95, math.pi * 1.55, 1, INK)
    c.arc(28, 14, 5, math.pi * 1.45, math.pi * 2.05, 1, INK)
    c.line([(8, 41), (30, 38)], 2, INK)
    c.line([(38, 40), (64, 36)], 2, INK)


ARCHETYPES = {
    "mountain": arch_mountain,
    "karst": arch_karst,
    "pagoda": arch_pagoda,
    "temple": arch_temple,
    "gate": arch_gate,
    "wall": arch_wall,
    "grotto": arch_grotto,
    "lake": arch_lake,
    "river": arch_river,
    "waterfall": arch_waterfall,
    "wetland": arch_wetland,
    "desert": arch_desert,
    "yardang": arch_yardang,
    "glacier": arch_glacier,
    "forest": arch_forest,
    "island": arch_island,
    "bridge": arch_bridge,
    "museum": arch_museum,
    "town": arch_town,
    "canyon": arch_canyon,
    "volcano": arch_volcano,
    "spring": arch_spring,
    "garden": arch_garden,
    "lighthouse": arch_lighthouse,
    "tomb": arch_tomb,
    "canal": arch_canal,
    "panda": arch_panda,
    "desertfort": arch_desertfort,
    "generic": arch_generic,
}

# --------------------------------------------------------------------------- #
# classification
# --------------------------------------------------------------------------- #

# Ordered rules: (archetype, [keywords]).  The first matching rule wins.
# The order follows the brief; two deliberate deviations:
#   * "karst" is tested before "mountain", otherwise 万峰林 / 石林 would be
#     swallowed by the single character keyword 山/峰 of the mountain rule.
#   * single character keys that are also common words (沙, 园, 湖, 水) were
#     made specific enough to avoid false hits.
RULES = [
    ("karst", ["峰林", "石林", "喀斯特", "溶岩", "阳朔", "天坑", "漏斗"]),
    ("desertfort", ["烽火", "驿站", "堡", "土楼", "碉楼"]),
    ("yardang", ["雅丹", "丹霞", "魔鬼城", "乌尔禾", "五彩城", "彩色城"]),
    ("volcano", ["火山", "火山口"]),
    ("glacier", ["冰川", "冰山", "雪原", "雪山"]),
    ("wetland", ["湿地", "沼泽", "鸟岛", "淀"]),
    ("desert", ["沙漠", "鸣沙", "响沙", "沙山", "沙湾", "沙湖", "戈壁", "库木塔格"]),
    ("waterfall", ["瀑", "瀑布"]),
    ("spring", ["温泉", "泉"]),
    ("grotto", ["石窟", "摩崖", "岩窟", "石刻", "石佛", "千佛", "佛窟", "洞", "窟"]),
    ("pagoda", ["塔", "阁", "寺", "庙", "禅寺", "佛塔", "大佛", "经幢"]),
    ("museum", ["博物馆", "博物院", "纪念馆", "陈列馆", "故居", "故里", "美术馆",
                "科技馆", "展览馆", "革命", "纪念", "三孔", "文物", "遗址"]),
    ("temple", ["宫", "殿", "祠", "坛", "王府"]),
    ("tomb", ["陵", "墓", "坟", "祠堂"]),
    ("town", ["古镇", "古村", "古城", "老街", "巷", "街", "屯", "寨", "侗", "徽",
              "土家", "羌", "黎苗", "民居", "大院", "镇", "村", "庄", "影视城"]),
    ("canal", ["运河", "水乡", "漕运"]),
    ("gate", ["关", "城门", "古城墙", "牌坊", "楼"]),
    ("wall", ["长城", "城墙", "塞", "关隘"]),
    ("canyon", ["峡谷", "大峡谷", "裂谷", "地缝", "缝", "沟", "峡"]),
    ("forest", ["林", "森林", "竹", "杉", "树", "茶", "梯田", "草原", "草", "花海", "杜鹃"]),
    ("island", ["岛", "海岛", "半岛", "湾", "滩", "渔", "屿", "海角", "海滨"]),
    ("bridge", ["桥", "廊桥", "坝"]),
    ("garden", ["园", "苑", "圃", "植物园"]),
    ("panda", ["熊猫", "动物", "鸟", "蛇", "龟", "恐龙", "白虎"]),
    ("lighthouse", ["灯塔"]),
    ("lake", ["湖", "潭", "海子", "水库", "池"]),
    ("river", ["江", "河", "溪", "水"]),
    ("mountain", ["山", "峰", "岭", "岳", "山脉"]),
    ("generic", []),
]

# Curated overrides for landmarks whose wording carries no usable keyword
# (checked before the rule table).
EXPLICIT = [
    # specific before generic
    ("天山大峡谷", "canyon"), ("太行山大峡谷", "canyon"), ("太行大峡谷", "canyon"),
    ("八泉峡", "canyon"), ("武陵山大裂谷", "canyon"), ("德夯", "canyon"),
    ("十八洞", "canyon"), ("碧峰峡", "canyon"), ("金丝峡", "canyon"),
    ("大峡谷", "canyon"), ("虎跳峡", "canyon"), ("太白山", "mountain"),
    ("天山", "mountain"), ("太行", "mountain"), ("燕山", "mountain"),
    ("阴山", "mountain"), ("阿尔泰", "mountain"), ("昆仑", "mountain"),
    ("喜马拉雅", "mountain"), ("帕米尔", "mountain"), ("巴音布鲁克", "mountain"),
    ("江郎山", "mountain"), ("天堂寨", "mountain"), ("龙虎山", "mountain"),
    ("武陵源", "mountain"), ("龟峰", "mountain"), ("江郎山", "mountain"),
    ("梵净山", "mountain"), ("普陀山", "mountain"), ("舟山普陀山", "mountain"),
    ("普者黑", "lake"), ("赛里木湖", "lake"), ("巴松措", "lake"), ("千岛湖", "lake"),
    ("白云山", "mountain"), ("鸡公山", "mountain"), ("阿尔山", "mountain"),
    ("柴河", "mountain"), ("万佛湖", "lake"), ("大佛", "pagoda"),
    ("东方明珠", "generic"), ("方特", "generic"), ("华侨城", "generic"),
    ("奥林匹克", "garden"), ("古文化街", "town"), ("津门故里", "town"),
    ("华夏城", "town"), ("皇城相府", "town"), ("大槐树", "town"), ("廿八都", "town"),
    ("园林", "garden"), ("植物园", "garden"), ("鼋头渚", "lake"), ("普达措", "lake"),
    ("影视基地", "town"), ("独秀峰", "mountain"),
    ("花明楼", "museum"), ("君山岛", "island"), ("海陵岛", "island"),
    ("分界洲岛", "island"), ("双龙", "grotto"), ("木林", "forest"),
    ("木兰", "forest"), ("野生动物", "panda"), ("恐龙", "panda"),
    ("三国赤壁古战场", "wall"), ("塔克拉玛干", "desert"), ("沙坡头", "desert"),
    ("查干湖", "lake"), ("呼伦贝尔", "forest"), ("长岛", "island"),
    ("泰宁", "yardang"), ("龙川", "town"), ("恭王府", "temple"), ("濯水", "town"),
    ("避暑山庄", "temple"), ("漓江", "river"), ("两江四湖", "lake"),
    ("桃花源", "canyon"), ("龙缸", "canyon"), ("瞿塘峡", "canyon"), ("古隆中", "museum"),
    ("虎头", "wall"), ("殷墟", "gate"), ("淹城", "wall"), ("西柏坡", "museum"),
    ("野三坡", "canyon"), ("共和国摇篮", "town"), ("阿咪东索", "canyon"),
    ("那拉提", "forest"), ("喀拉峻", "forest"), ("可可托海", "canyon"),
    ("喀纳斯", "lake"), ("仙都", "mountain"), ("神仙居", "mountain"),
    ("亚丁", "mountain"), ("法门", "temple"), ("中俄边境", "lake"),
    ("古田", "lake"), ("嘉峪关", "wall"), ("神农架", "forest"),
    ("扎龙", "wetland"), ("北戴河", "island"), ("圆明园", "garden"), ("洱海", "lake"),
    ("长影世纪城", "town"), ("南浔", "town"), ("西塘", "town"), ("同里", "town"),
    ("寒山寺", "pagoda"), ("灵岩寺", "pagoda"), ("九寨沟", "canyon"), ("黄龙", "lake"),
    ("稻城", "mountain"), ("海螺沟", "glacier"), ("长江", "river"), ("黄河", "river"),
    ("珠江", "river"), ("淮河", "river"),
]

# Seal character preference per archetype (ordered).  The generic priority
# list stays the fallback, so the brief's examples still hold:
# 黄山 -> 山, 故宫博物院 -> 宫, 龙门石窟 -> 窟, 西湖 -> 湖.
ARCH_CHARS = {
    "mountain": ["山", "峰", "岭", "岳"],
    "karst": ["峰", "林", "石"],
    "pagoda": ["塔", "阁"],
    "temple": ["宫", "殿", "寺", "庙", "祠", "佛"],
    "gate": ["关", "城", "楼"],
    "wall": ["城", "关", "岭"],
    "grotto": ["窟", "佛", "崖", "洞"],
    "lake": ["湖", "潭", "海"],
    "river": ["江", "河", "溪", "峡"],
    "waterfall": ["瀑"],
    "wetland": ["湿", "鸟", "淀"],
    "desert": ["沙", "漠"],
    "yardang": ["丹", "雅", "城"],
    "glacier": ["冰", "雪", "川"],
    "forest": ["林", "竹", "杉", "树", "草", "茶", "梯"],
    "island": ["岛", "湾", "滩", "海"],
    "bridge": ["桥", "坝"],
    "museum": ["宫", "院", "馆", "故", "物", "博"],
    "town": ["镇", "村", "寨", "街", "古", "城"],
    "canyon": ["峡", "谷", "缝", "沟"],
    "volcano": ["火"],
    "spring": ["泉", "温"],
    "garden": ["园", "苑", "圃"],
    "lighthouse": ["塔", "灯"],
    "tomb": ["陵", "墓", "祠", "坟"],
    "canal": ["运", "河", "乡", "水"],
    "panda": ["猫", "熊", "鸟", "龟", "蛇"],
    "desertfort": ["烽", "火", "驿", "堡", "关", "隘"],
    "generic": [],
}


AREA_PREFIX_CITY = re.compile(r"^[\u4e00-\u9fff]{1,3}州|^[\u4e00-\u9fff]{2,3}市")
AREA_PREFIX = re.compile(r"^[\u4e00-\u9fff]{2,4}(?:省|市|州|县|区|盟|旗)")
AREA_TAIL = re.compile(r"[（(][^）)]*[）)]\s*$")


def _norm_area(area):
    """Strip the leading city/province token and a trailing parenthetical.

    Names and areas are stored as "<province><city><spot>" (e.g. 青岛市崂山
    景区, 浙江省温州市乐清市雁荡山景区, 池州青阳县).  Without this the
    administrative prefix alone would trigger single character keywords
    (湖 in 芜湖, 岛 in 青岛, 坝 in 阿坝州, 林 in 桂林, 江 in 浙江省, 池 in 池州).
    """
    s = area
    for _ in range(4):
        s2 = AREA_PREFIX_CITY.sub("", s, count=1)
        if s2 == s:
            s2 = AREA_PREFIX.sub("", s, count=1)
        # never strip away the whole string: "龙川景区" must not become ""
        if s2 == s or not s2:
            break
        s = s2
    return AREA_TAIL.sub("", s).strip()


def _blob(spot, keys):
    parts = []
    for key in keys:
        val = spot.get(key)
        if not isinstance(val, str):
            continue
        if key in ("name", "area"):
            val = _norm_area(val)
        if val:
            parts.append(val)
    return " ".join(parts)


def classify(spot):
    """Return the archetype name for one spot (never raises).

    The primary text (name + area) is examined first; the weaker hints
    (tag + city) are consulted only when nothing matched, so a city name
    like 长沙 never turns a mountain into a desert.
    """
    for keys in (("name", "area"), ("tag", "city")):
        blob = _blob(spot, keys)
        if not blob:
            continue
        for sub, arch in EXPLICIT:
            if sub in blob:
                return arch
        for arch, keywords in RULES:
            for kw in keywords:
                if kw and kw in blob:
                    return arch
    return "generic"


def pick_char(name, archetype="generic"):
    """Pick the seal character for a spot name."""
    if not isinstance(name, str) or not name:
        return None
    for ch in ARCH_CHARS.get(archetype, []):
        if ch in name:
            return ch
    for ch in CHAR_PRIORITY:
        if ch in name:
            return ch
    for ch in name:
        if "\u4e00" <= ch <= "\u9fff":
            return ch
    return None


# --------------------------------------------------------------------------- #
# icon rendering
# --------------------------------------------------------------------------- #


def rounded_square(cx, cy, half, radius=4.0, n=4):
    """Jitter-friendly outline points of a rounded square."""
    pts = []
    corners = [
        (cx + half - radius, cy - half + radius, -math.pi / 2, 0.0),
        (cx + half - radius, cy + half - radius, 0.0, math.pi / 2),
        (cx - half + radius, cy + half - radius, math.pi / 2, math.pi),
        (cx - half + radius, cy - half + radius, math.pi, 3 * math.pi / 2),
    ]
    for ox, oy, a0, a1 in corners:
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            pts.append((ox + radius * math.cos(a), oy + radius * math.sin(a)))
    return pts


def draw_seal(c: Ctx, font, char):
    """Dry red seal in the lower right corner carrying one character."""
    cx, cy, half = 55.5, 56.5, 12.0
    outline = rounded_square(cx, cy, half, 4.0)
    c.wash(outline, DRYRED, 225, blobs=2, blob_r=(1.2, 2.4), factor=0.85)
    c.poly(outline, 2, DRYRED)
    if font is not None and char:
        draw = ImageDraw.Draw(c.img)
        draw.text((cx * c.k, cy * c.k + 0.5 * c.k), char, font=font,
                  fill=(255, 255, 255, 255), anchor="mm")


def render_icon(spot):
    """Render one spot into a 72x72 RGBA image."""
    sid = str(spot.get("id", ""))
    rng = random.Random(stable_seed(sid))
    big = Image.new("RGBA", (SIZE * SUPERSAMPLE, SIZE * SUPERSAMPLE), (0, 0, 0, 0))
    c = Ctx(big, rng, k=SUPERSAMPLE)

    arch = classify(spot)
    ARCHETYPES[arch](c)

    # seal
    font = load_font(15 * SUPERSAMPLE)
    draw_seal(c, font, pick_char(spot.get("name"), arch))

    img = big.resize((SIZE, SIZE), Image.LANCZOS)
    # kill the LANCZOS ringing so the background is strictly transparent
    alpha = img.getchannel("A").point(lambda v: 0 if v < 12 else v)
    img.putalpha(alpha)
    return img, arch


def encode_png(img):
    """PNG-encode, shrinking if needed so each icon stays well under 9 KB."""
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()
    if len(data) > 9000:
        # posterize the colour channels (keeps RGBA + transparent background)
        flat = img.convert("RGB")
        flat = flat.quantize(colors=64, method=Image.MEDIANCUT).convert("RGB")
        alpha = img.getchannel("A").point(lambda v: 0 if v < 26 else min(255, (v // 32) * 32 + 30))
        small = flat.convert("RGBA")
        small.putalpha(alpha)
        buf = io.BytesIO()
        small.save(buf, format="PNG", optimize=True)
        data = buf.getvalue()
    return data


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #


def load_5a_spots():
    with open(SPOTS_JSON, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    spots = doc.get("spots", [])
    return [s for s in spots if str(s.get("level", "")).strip() == "5A"]


def generate():
    spots = load_5a_spots()
    icons = {}
    archetype_counts = Counter()
    sizes = []
    samples = []
    for spot in spots:
        img, arch = render_icon(spot)
        data = encode_png(img)
        sid = str(spot.get("id"))
        icons[sid] = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
        archetype_counts[arch] += 1
        sizes.append(len(data))
        samples.append((sid, arch, pick_char(spot.get("name"), arch), data))

    out = {
        "meta": {
            "size": SIZE,
            "count": len(icons),
            "generator": "make_cn_spot_icons.py",
            "palette": {"ink": "#3a2412", "paper": "#f7eed4"},
            "archetypes": dict(sorted(archetype_counts.items())),
        },
        "icons": icons,
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    payload = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with open(OUT_JSON, "wb") as fh:
        fh.write(payload)

    # review artifacts
    os.makedirs(SAMPLE_DIR, exist_ok=True)
    picks = [samples[i] for i in (0, len(samples) // 5, len(samples) // 3,
                                  len(samples) // 2, 2 * len(samples) // 3,
                                  len(samples) - 1)]
    for sid, _arch, _ch, data in picks:
        with open(os.path.join(SAMPLE_DIR, sid + ".png"), "wb") as fh:
            fh.write(data)

    report(sizes, archetype_counts, len(payload), samples)
    return 0


def report(sizes, archetype_counts, total_bytes, samples):
    sizes_sorted = sorted(sizes)
    avg = sum(sizes) / len(sizes) if sizes else 0
    print("spot_icons: count=%d" % len(sizes))
    print("archetype histogram:")
    for name, n in sorted(archetype_counts.items()):
        print("  %-12s %3d" % (name, n))
    print("png bytes: min=%d avg=%.0f max=%d" % (sizes_sorted[0], avg, sizes_sorted[-1]))
    print("total json bytes: %d" % total_bytes)
    print("examples:")
    for sid, arch, ch in [(s[0], s[1], s[2]) for s in samples[:3]]:
        print("  %-16s archetype=%-11s char=%s" % (sid, arch, ch))


def check():
    """Validate the generated asset."""
    errors = []
    if not os.path.exists(OUT_JSON):
        print("FAIL: %s does not exist" % OUT_JSON)
        return 1
    with open(OUT_JSON, "rb") as fh:
        raw = fh.read()
    doc = json.loads(raw.decode("utf-8"))
    meta = doc.get("meta", {})
    icons = doc.get("icons", {})

    spots = load_5a_spots()
    expected = {str(s.get("id")) for s in spots}
    if meta.get("size") != SIZE:
        errors.append("meta.size != %d" % SIZE)
    if meta.get("count") != len(icons):
        errors.append("meta.count(%s) != icons(%d)" % (meta.get("count"), len(icons)))
    if set(icons) != expected:
        missing = sorted(expected - set(icons))[:5]
        extra = sorted(set(icons) - expected)[:5]
        errors.append("icon keys mismatch (missing=%s extra=%s)" % (missing, extra))

    sizes = []
    for sid, uri in icons.items():
        if not uri.startswith("data:image/png;base64,"):
            errors.append("%s: bad data uri" % sid)
            continue
        data = base64.b64decode(uri.split(",", 1)[1])
        sizes.append(len(data))
        if len(data) > 9000:
            errors.append("%s: png too large (%d bytes)" % (sid, len(data)))
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception as exc:  # pragma: no cover - defensive
            errors.append("%s: not a decodable png (%s)" % (sid, exc))
            continue
        if img.size != (SIZE, SIZE):
            errors.append("%s: size %s" % (sid, img.size))
        if img.mode != "RGBA":
            errors.append("%s: mode %s" % (sid, img.mode))
        bbox = img.getchannel("A").getbbox()
        if bbox is None:
            errors.append("%s: fully transparent" % sid)
        else:
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
            if w < 24 or h < 24:
                errors.append("%s: trivial bbox %s" % (sid, bbox))

    if errors:
        print("FAIL: %d problem(s)" % len(errors))
        for e in errors[:20]:
            print("  - %s" % e)
        return 1

    sizes.sort()
    print("PASS: %d icons, all %dx%d RGBA, png bytes min=%d avg=%.0f max=%d, json bytes=%d"
          % (len(icons), SIZE, SIZE, sizes[0], sum(sizes) / len(sizes), sizes[-1], len(raw)))
    print("archetypes: %s" % json.dumps(meta.get("archetypes", {}), ensure_ascii=False))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate hand-drawn 5A spot icons")
    ap.add_argument("--check", action="store_true", help="validate the existing output only")
    args = ap.parse_args(argv)
    if args.check:
        return check()
    return generate()


if __name__ == "__main__":
    sys.exit(main())
