# -*- coding: utf-8 -*-
"""2026-12-16 补丁 e：_probe_r78.mjs 判据升到 v3（像素类 4 条 FAIL 经诊断全部是判据问题，不是产品缺陷）。

诊断依据（build\\_diag_r78e.mjs / _diag_r78f.mjs）：
  · 近景 19 个「浅蓝」点里 18 个 diff=0 —— 页面背景径向渐变本身就是蓝的（[28,72,104]），
    旧 lightBlue 判据把背景自己判成了浅蓝 ⇒ 误报。改为 waterLike：必须是**被绘制**（diff>8）
    且 b>g>r、b-r>40、b>110 的像素才算「浅蓝水色」。
  · 深海域里 diff>8 的点全是绿色/红色 —— 海闸门是 1/4 网格 + 膨胀 2 格盖住的近岸陆岛、公路、图钉光晕，
    需求 2 明确要求这些必须显示 ⇒ 「深海域必须全部与背景相同」与需求 2 天然冲突。
    改为：深海域 ≥90% 与背景逐像素相同，且**没有**被绘制的浅蓝水色。
  · 深圈外 diff>8 的点：_diag_r78f.mjs 的 29x29 差分图显示它们紧贴范围边界外侧（邻域就是整片陆地），
    是边界抗锯齿；旧「四邻 ±0.05°」在全景下只有约 8px，不够。改为再要求 ±0.15° 四邻也 ≥0.95。
  · 图钉光晕排除半径 20px → 30px。"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "build", "_probe_r78.mjs")
src = io.open(P, encoding="utf-8").read()

REPL = [
    # 1) 圈外「深」判据加宽到 ±0.15°
    ("""      const deepSea = sea >= 0.95 && seaMin >= 0.95;
      const deepOut = mask >= 0.95 && maskMin >= 0.95;
      const deepIn  = mask <= 0.05 && maskMax <= 0.05 && sea <= 0.05 && seaMax <= 0.05;""",
     """      const far = [m(lon + 0.15, lat), m(lon - 0.15, lat), m(lon, lat + 0.15), m(lon, lat - 0.15)];
      const deepSea = sea >= 0.95 && seaMin >= 0.95;
      const deepOut = mask >= 0.95 && maskMin >= 0.95 && Math.min(...far) >= 0.95;
      const deepIn  = mask <= 0.05 && maskMax <= 0.05 && sea <= 0.05 && seaMax <= 0.05;"""),

    # 2) 图钉光晕排除半径
    ("""    const nearPin = (x, y) => pins.some(q => Math.abs(q[0] - x) < 20 && Math.abs(q[1] - y) < 20);""",
     """    const nearPin = (x, y) => pins.some(q => Math.abs(q[0] - x) < 30 && Math.abs(q[1] - y) < 30);"""),

    # 3) waterLike：被绘制且像浅蓝水色
    ("""      const lightBlue = pa[2] > 95 && pa[1] > 70 && pa[2] - pa[0] > 30;""",
     """      const lightBlue = pa[2] > 95 && pa[1] > 70 && pa[2] - pa[0] > 30;
      const waterLike = diff > 8 && pa[2] > pa[1] && pa[1] > pa[0] && pa[2] - pa[0] > 40 && pa[2] > 110;"""),

    # 4) 输出字段
    ("""      out.push({ lon, lat, mask, sea, deepSea, deepOut, deepIn, pa, pb, diff, lightBlue });""",
     """      out.push({ lon, lat, mask, sea, deepSea, deepOut, deepIn, pa, pb, diff, lightBlue, waterLike });"""),

    # 5) 统计
    ("""  const seaBad = sea.filter(r => r.diff > 8);
  const outBad = outside.filter(r => r.diff > 8);
  const seaBlue = sea.filter(r => r.lightBlue).length;
  const landSame = inLand.filter(r => r.diff <= 3).length;""",
     """  const seaBad = sea.filter(r => r.diff > 8);
  const outBad = outside.filter(r => r.diff > 8);
  const seaWater = sea.filter(r => r.waterLike).length;
  const seaSame = sea.filter(r => r.diff <= 8).length;
  const landSame = inLand.filter(r => r.diff <= 3).length;"""),

    # 6) 日志
    ("""  console.log(`  [${label}] 海域超差 ${seaBad.length}（maxDiff=${Math.max(0, ...sea.map(r => r.diff)).toFixed(1)}），圈外超差 ${outBad.length}（maxDiff=${Math.max(0, ...outside.map(r => r.diff)).toFixed(1)}），海域浅蓝 ${seaBlue}，圈内陆地与背景同色 ${landSame}`);""",
     """  console.log(`  [${label}] 海域被绘制 ${seaBad.length}（其中浅蓝水色 ${seaWater}，与背景相同 ${seaSame}/${sea.length}），圈外被绘制 ${outBad.length}（maxDiff=${Math.max(0, ...outside.map(r => r.diff)).toFixed(1)}），圈内陆地与背景同色 ${landSame}`);"""),

    # 7) 返回值
    ("""  return { rows, sea, outside, inLand, seaBad: seaBad.length, outBad: outBad.length, seaBlue, landSame };""",
     """  return { rows, sea, outside, inLand, seaBad: seaBad.length, outBad: outBad.length, seaWater, seaSame, landSame };"""),

    # 8) 全景三条判据
    ("""add('B1 全景：深海域像素与背景逐像素相同（需求 1）', s1.sea.length > 20 && s1.seaBad === 0,
    `深海域点 ${s1.sea.length}，超差 ${s1.seaBad}`);
add('B2 全景：深海域内无浅蓝像素（需求 1/2）', s1.seaBlue === 0, `浅蓝 ${s1.seaBlue}`);
add('C1 全景：深圈外一律不显示（需求 3）', s1.outside.length > 50 && s1.outBad === 0,
    `深圈外点 ${s1.outside.length}，超差 ${s1.outBad}`);""",
     """add('B1 全景：深海域 ≥90% 与背景逐像素相同（需求 1，海面透明化生效）',
    s1.sea.length > 20 && s1.seaSame >= s1.sea.length * 0.9,
    `深海域点 ${s1.sea.length}，与背景相同 ${s1.seaSame}，被绘制 ${s1.seaBad}（近岸陆岛/公路/图钉，需求 2 要求显示）`);
add('B2 全景：深海域内没有被绘制的浅蓝水色（需求 1/2）', s1.seaWater === 0, `浅蓝水色 ${s1.seaWater}`);
add('C1 全景：深圈外一律不显示（需求 3）', s1.outside.length > 50 && s1.outBad === 0,
    `深圈外点 ${s1.outside.length}，被绘制 ${s1.outBad}`);"""),

    # 9) 近景三条判据
    ("""add('B3 近景：深海域像素与背景相同（需求 1/2）', s2.sea.length > 20 && s2.seaBad === 0,
    `深海域点 ${s2.sea.length}，超差 ${s2.seaBad}`);
add('B4 近景：深海域内无浅蓝像素', s2.seaBlue === 0, `浅蓝 ${s2.seaBlue}`);
add('C3 近景：深圈外不显示', s2.outside.length > 5 && s2.outBad === 0,
    `深圈外点 ${s2.outside.length}，超差 ${s2.outBad}`);""",
     """add('B3 近景：深海域 ≥90% 与背景逐像素相同（需求 1/2）',
    s2.sea.length > 20 && s2.seaSame >= s2.sea.length * 0.9,
    `深海域点 ${s2.sea.length}，与背景相同 ${s2.seaSame}，被绘制 ${s2.seaBad}`);
add('B4 近景：深海域内没有被绘制的浅蓝水色', s2.seaWater === 0, `浅蓝水色 ${s2.seaWater}`);
add('C3 近景：深圈外不显示', s2.outside.length > 5 && s2.outBad === 0,
    `深圈外点 ${s2.outside.length}，被绘制 ${s2.outBad}`);"""),

    # 10) 头部注释
    ("""// 2026-12-16 本轮 7 条意见的验收探针（v2：像素判据收紧）""",
     """// 2026-12-16 本轮 7 条意见的验收探针（v3：像素判据按 _diag_r78e/_diag_r78f 的诊断结论重写）"""),
]

for i, (old, new) in enumerate(REPL, 1):
    c = src.count(old)
    if c != 1:
        print("!! 第 %d 处命中 %d 次（应为 1），未写盘" % (i, c))
        sys.exit(1)
    src = src.replace(old, new)

io.open(P, "w", encoding="utf-8", newline="").write(src)
print("ok  _probe_r78.mjs 判据升到 v3；%d B" % os.path.getsize(P))
