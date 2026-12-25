# -*- coding: utf-8 -*-
# N35 方案 G：景点图标标签（图标 + 名称）不再避让山名 / 边界注记
#   背景：N35 埋点诊断（reports/_n35_diag5.mjs）钉死根因 —— 把金鸡湖 / 太湖 降级成
#         「只留图标」的不是别的景点标签，而是山名 / 边界注记的占位框（isoBoxes）。
#         金鸡湖 iconR 被 2 个注记框挡、iconL 被 7 个挡；太湖 iconR 被 8 个挡。
#   口径：景点名是用户主动找的核心信息，优先级高于辅助注记 ⇒ 图标标签不避让注记；
#         普通地名标签仍避让注记（boxes 不变），注记之间互不重叠的行为全部保留。
#   纪律：只改这一处锚点；不动 clashOf / clashIcon / 阈值。
import io, sys

P = r'F:\soft\00selfmade\Flux_3Dtripmap\shared\app.js'
with io.open(P, 'r', encoding='utf-8', newline='') as f:
    src = f.read()

OLD = '  const boxesI = isoBoxes.slice();'
if OLD not in src:
    print('ANCHOR_MISS')
    sys.exit(1)
n = src.count(OLD)
if n != 1:
    print('ANCHOR_NOT_UNIQUE hits=%d' % n)
    sys.exit(1)

eol = '\r\n' if (OLD + '\r\n') in src else '\n'
NEW = eol.join([
    '  // N35：景点图标标签（图标 + 名称）不再避让山名 / 边界注记 ——',
    '  //   密集地市里注记框会把景点名整块挤没、景点名直接看不见（N34 §7-1 的真实根因）。',
    '  //   景点名是用户主动找的核心信息，优先级高于辅助注记；',
    '  //   普通地名标签仍然避让注记（boxes 不变），注记框的其它行为一律不动。',
    '  const boxesI = [];'])

src = src.replace(OLD, NEW)
with io.open(P, 'w', encoding='utf-8', newline='') as f:
    f.write(src)
print('N35G_PATCHED hits=%d eol=%r' % (n, eol))
