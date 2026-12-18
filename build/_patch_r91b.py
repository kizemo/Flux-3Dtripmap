# -*- coding: utf-8 -*-
"""r91b 补丁：iso 标签（山名 / 海拔 / 边缘标注）的遮挡框宽度改用**实测文字宽度**。

问题（2026-12-18 r91 门禁 verify_layers 实测）：
    底图行政区注记（省/市/县/镇）被挤掉 —— r90 基线 lv1=1 lv2=5 lv3=19 lv4=78，
    r91 变成 lv1=0 lv2=3 lv3=7 lv4=66。
    根因：drawPlaces / drawRoadLabels / drawTopDownPlaces / tick() 四处都用
    **固定** 半宽 `l.kind === 'peakname' ? 46 : 34` 算 iso 标签的遮挡框，
    「佘山」「黄山」这种 2 字山名的真实宽度只有 ~42px，固定值把它当 92px 算，
    多算了一倍面积；本轮山名标签又从 147 条涨到 218 条，于是成片把县注记挤没。

修法：
    新增 isoHalfWidth(l)：优先用 placeLabel() 已经量好的 el._w（真实像素宽），
    取不到时回落到原来的固定值。纵向框不动（宁多勿少，避免与 DOM 标签视觉重叠）。
"""
import io, re, sys

P = r'G:\SH_tripmap\build\app.js'
s = io.open(P, encoding='utf-8').read()

HELPER = """const isoLabels = [];            // 边界 / 山峰 的 DOM 标签
/* 2026-12-18 r91b：iso 标签（山名 / 海拔 / 边缘）的遮挡框半宽改用**实测文字宽度**。
   旧代码固定用 46px（山名）/ 34px（海拔），对「佘山」「黄山」这类 2 字短名多算了一倍面积；
   本轮山名标签从 147 条涨到 218 条后，底图行政区注记被成片挤掉
   （verify_layers 实测：县注记 14 → 4，省注记 1 → 0）。
   el._w 由 placeLabel() 测量并缓存；取不到时回落到旧固定值。 */
function isoHalfWidth(l) {
  const w = (l && l.el && l.el._w) || 0;
  if (w > 0) return Math.max(12, w / 2 + 2);
  return (l && l.kind === 'peakname') ? 46 : 34;
}"""

OLD_CONST = "const isoLabels = [];            // 边界 / 山峰 的 DOM 标签"
assert s.count(OLD_CONST) == 1, 'anchor const isoLabels not unique: %d' % s.count(OLD_CONST)
s = s.replace(OLD_CONST, HELPER)

OLD_HW = "const hw = l.kind === 'peakname' ? 46 : 34;"
n = s.count(OLD_HW)
assert n == 4, 'expected 4 iso hw sites, got %d' % n
s = s.replace(OLD_HW, "const hw = isoHalfWidth(l);")

io.open(P, 'w', encoding='utf-8').write(s)
print('patched isoHalfWidth: helper inserted, %d hw sites replaced' % n)

# 复核：确认没有残留固定值
left = s.count("l.kind === 'peakname' ? 46 : 34")
print('remaining fixed-width literals:', left)
for m in re.finditer(r'isoHalfWidth\(l\)', s):
    ln = s[:m.start()].count('\n') + 1
    print('  used at line', ln)
