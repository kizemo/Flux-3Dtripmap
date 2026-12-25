# -*- coding: utf-8 -*-
"""N33c：修正 n33_probe.mjs 两处探针口径缺陷（非应用缺陷）
1) F 段城市 5A 计数恒 0：cities.spotCity(id) 返回的是 adcode，而城市条目的 .code 可能是另一套编码，
   原代码用 cnt[c.code] 取值永远取不到；改为 cnt[c.code] / cnt[c.adcode] 取大者，并确保 currentView 落到该省。
2) H2 指标饱和：topFrac 统计的是「含暗像素的单元占比」，山区/平原都≈1；新增像素级 darkFrac（暗像素占比）。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(ROOT, 'reports', 'n33_probe.mjs')

with io.open(PROBE, 'r', encoding='utf-8', newline='') as f:
    src = f.read()

hits = []


def rep(old, new, tag):
    global src
    n = src.count(old)
    if n != 1:
        print('MISS[%s] count=%d' % (tag, n))
        hits.append((tag, False))
        return
    src = src.replace(old, new, 1)
    hits.append((tag, True))
    print('HIT[%s]' % tag)


# ---- 1) TH 增加暗像素倍数阈值 ----
rep(
    "  hachureMul: +(process.env.T_HACHURE_MUL || 1.6),",
    "  hachureMul: +(process.env.T_HACHURE_MUL || 1.6),\n"
    "  hachureDarkMul: +(process.env.T_HACHURE_DARK_MUL || 1.25),  // 山区/平原暗像素占比倍数下限",
    'TH.hachureDarkMul')

# ---- 2) blockStats 新增像素级 darkFrac ----
rep(
    "    const R = 3, CS = 7;\n    let top = 0, cells = 0;",
    "    const R = 3, CS = 7;\n    let top = 0, cells = 0;\n"
    "    let sumL = 0;\n"
    "    for (let i = 0; i < n; i++) sumL += L[i];\n"
    "    const meanL = sumL / n, darkCut = meanL * 0.78;\n"
    "    let darkPx = 0;\n"
    "    for (let i = 0; i < n; i++) if (L[i] < darkCut) darkPx++;",
    'blockStats.darkFrac.cal')

rep(
    "      cells, topFrac: cells ? +(top / cells).toFixed(4) : 0 };",
    "      cells, topFrac: cells ? +(top / cells).toFixed(4) : 0, darkFrac: +(darkPx / n).toFixed(4) };",
    'blockStats.darkFrac.ret')

# ---- 3) H2 改用像素级暗占比 ----
rep(
    "    check('H2 山区细暗线（山区纹理）显著多于平原',\n"
    "      bp.topFrac > 0 && bm.topFrac >= bp.topFrac * TH.hachureMul,\n"
    "      '山区 ' + bm.topFrac + ' vs 平原 ' + bp.topFrac + '（采样单元 ' + bm.cells + '/' + bp.cells + '）');",
    "    check('H2 山区细暗线（山区纹理）显著多于平原',\n"
    "      bm.darkFrac > 0 && bm.darkFrac >= bp.darkFrac * TH.hachureDarkMul,\n"
    "      '暗像素占比 山区 ' + bm.darkFrac + ' vs 平原 ' + bp.darkFrac +\n"
    "      '（倍数 ' + (bm.darkFrac / Math.max(1e-6, bp.darkFrac)).toFixed(2) +\n"
    "      '，旧单元指标 ' + bm.topFrac + '/' + bp.topFrac + '）');",
    'H2.darkFrac')

# ---- 4) F 段：views 过滤加类型守卫 ----
rep(
    "    const want = (a.views || []).filter(v => v && v.code && v.code !== 'all')\n"
    "      .map(v => [v.code, v.name || v.title || '']);",
    "    const want = (a.views || []).filter(v => v && typeof v.code === 'string' && v.code && v.code !== 'all')\n"
    "      .map(v => [v.code, v.name || v.title || '']);",
    'F.want.guard')

# ---- 5) F 段：确保 currentView 落到该省（spotCity 依赖 currentView.code） ----
rep(
    "      a.applyView(v.code, { instant: true });\n"
    "      await new Promise(r => setTimeout(r, 300));\n"
    "      await a.cities.ensure(v.code);",
    "      a.applyView(v.code, { instant: true });\n"
    "      await new Promise(r => setTimeout(r, 300));\n"
    "      await a.cities.ensure(v.code);\n"
    "      a.applyView(v.code, { instant: true });   // N33c：确保 currentView 落到该省\n"
    "      await new Promise(r => setTimeout(r, 150));",
    'F.applyView.ensure')

# ---- 6) F 段：计数键同时匹配 code / adcode ----
rep(
    "      for (const c of (a.cities.list(v.code) || [])) {\n"
    "        const n = cnt[c.code] || 0;\n"
    "        if (n > best.n) { best.n = n; best.prov = v.code; best.city = c.code; best.adcode = c.adcode; best.name = c.name; }\n"
    "      }",
    "      for (const c of (a.cities.list(v.code) || [])) {\n"
    "        const n = Math.max(cnt[c.code] || 0, cnt[c.adcode] || 0);   // N33c：spotCity 返回 adcode\n"
    "        if (n > best.n) { best.n = n; best.prov = v.code; best.city = c.code; best.adcode = c.adcode || c.code; best.name = c.name; }\n"
    "      }",
    'F.count.adcode')

# ---- 7) F 段进入门槛改为可配（全国 5A 稀疏，默认 1） ----
rep(
    "  if (!cityPick.city || cityPick.n < 3) {",
    "  const minCity5A = +(process.env.T_CITY_MIN_5A || 1);\n"
    "  if (!cityPick.city || cityPick.n < minCity5A) {",
    'F.skip.threshold')

rep(
    "    check('F0 取证地市含足量 5A 景点（≥' + TH.cityMin5A + '）', cityPick.n >= TH.cityMin5A,",
    "    check('F0 取证地市含足量 5A 景点（≥' + minCity5A + '）', cityPick.n >= minCity5A,",
    'F0.threshold')

all_hit = all(h[1] for h in hits)
if not all_hit:
    print('PATCH_FAILED: some anchors missed; file NOT written')
    sys.exit(2)

with io.open(PROBE, 'w', encoding='utf-8', newline='') as f:
    f.write(src)
print('ALL_HIT n33_probe.mjs  EXIT=0')
