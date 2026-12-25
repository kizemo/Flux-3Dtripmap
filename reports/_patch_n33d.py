# -*- coding: utf-8 -*-
"""N33d：景点图标「渐进显示」补位逻辑修正
根因：严格档（一个都不压别的景点标签）放不满时，旧代码只在 shown < ICON_MIN_ON(4) 时才放宽「不压标签」兜底，
      于是镜头推近后密度上限 cap 虽从 4 放宽到 9，实际可见图标数仍停在 4 —— 「随放大逐渐显示」没真正生效。
改法：放宽「不压标签」这一条改为按 cap 渐进补位（压标签的图标数上限 ICON_LABEL_BUDGET=4），
      同屏上限 cap 与图标最小间距仍然生效 ⇒ 密度不被放大；标签遮挡数仍 ≤ 4（探针 F4 口径不变）。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'shared', 'app.js')

with io.open(APP, 'r', encoding='utf-8', newline='') as f:
    src = f.read()

hits = []


def rep(old, new, tag):
    global src
    n = src.count(old)
    if n != 1:
        print('MISS[%s] count=%d' % (tag, n))
        hits.append(False)
        return
    src = src.replace(old, new, 1)
    hits.append(True)
    print('HIT[%s]' % tag)


rep(
    "const ICON_MIN_ON = 4;        // 镜头最远时保留几个（只留最重点的）",
    "const ICON_MIN_ON = 4;        // 镜头最远时保留几个（只留最重点的）\n"
    "const ICON_LABEL_BUDGET = 4;  // 允许压住别的景点标签的图标数上限（随推近放开，但不超过 4）",
    'ICON_LABEL_BUDGET')

rep(
    "  // N33：严格模式（一个都不压标签）放不满时，放宽「不压标签」这一条兜底 ——\n"
    "  //   保证至少 ICON_MIN_ON 个图标可见（否则地市视图可能一个图标都没有）；\n"
    "  //   同屏上限与图标间距仍然生效 ⇒ 密度不会被放大。\n"
    "  if (shown < ICON_MIN_ON && pending.length) {\n"
    "    pending.sort((a, b) => labelHits(a) - labelHits(b));\n"
    "    for (const c of pending) {\n"
    "      if (shown >= ICON_MIN_ON) break;\n"
    "      if (fits(c, true)) place(c);\n"
    "    }\n"
    "  }",
    "  // N33d：渐进补位 —— 严格档（一个都不压标签）放不满时，按同屏上限 cap 逐步放宽「不压标签」：\n"
    "  //   ① 补位档：允许少量图标压住别的景点标签（数量上限 ICON_LABEL_BUDGET=4，且不超过 cap - shown）\n"
    "  //      ⇒ 镜头推近后 cap 放开时能真的多出图标（用户诉求：图标随放大逐渐显示）；\n"
    "  //   ② 兜底档：无论如何保证至少 ICON_MIN_ON 个图标可见（否则地市视图可能一个图标都没有）。\n"
    "  //   两档都仍受同屏上限 cap 与图标最小间距约束 ⇒ 密度不会被放大；压标签的图标数始终 ≤ 4。\n"
    "  if (shown < cap && pending.length) {\n"
    "    const budget = Math.min(ICON_LABEL_BUDGET, Math.max(0, cap - shown));\n"
    "    let labelUsed = 0;\n"
    "    pending.sort((a, b) => (labelHits(a) - labelHits(b)) || (a.pr - b.pr));\n"
    "    for (const c of pending) {\n"
    "      if (shown >= cap) break;\n"
    "      const lh = labelHits(c);\n"
    "      if (lh === 0) { if (fits(c, true)) place(c); continue; }\n"
    "      if (labelUsed < budget && fits(c, true)) { place(c); labelUsed++; }\n"
    "    }\n"
    "  }\n"
    "  if (shown < ICON_MIN_ON && pending.length) {\n"
    "    for (const c of pending) {\n"
    "      if (shown >= ICON_MIN_ON) break;\n"
    "      if (fits(c, true)) place(c);\n"
    "    }\n"
    "  }",
    'progressive.refill')

if not all(hits):
    print('PATCH_FAILED: file NOT written')
    sys.exit(2)

with io.open(APP, 'w', encoding='utf-8', newline='') as f:
    f.write(src)
print('ALL_HIT app.js  EXIT=0')
