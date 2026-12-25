#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N36 round11：往 docs/plan-national-map-2026-12-20.md 追加台账第 37 条。

用法：
  py -3 -X utf8 reports/_n36_ledger.py          # 追加第 37 条（提交号占位符）
  py -3 -X utf8 reports/_n36_ledger.py <commit> # 追加并把占位符回填成真实提交号

保持文件原有换行风格（脚本自动探测），UTF-8 无 BOM。
"""
import io
import os
import re
import sys

LEDGER = os.path.join('docs', 'plan-national-map-2026-12-20.md')
PLACEHOLDER = '<COMMIT>'

ENTRY = """
37. **N36 round11（2026-12-25，顶栏「铁路网」开关 / 铁路斑马纹与分色 / 5A 徽标前置 / 省级地图去路名）**：用户本轮 4 条意见——①顶栏「公路网」按钮右侧加「铁路网」按钮，点击切换铁路网显示 / 隐藏；②铁路网样式改造：增加普通地图式「斑马纹」，不同铁路使用不同配色，手绘铁路保留斑马纹但改成手绘风格、去掉与手绘不协调的配色；③优化 5A 景点标签中「手绘景点图标 + 5A + 景点名称」的排版：5A 放在景点名称前面，整体协调，调整对齐方式；④省级地图不再显示「高速」字样以及路名。实现：①**顶栏按钮**——`shared/index_template.html:27` 新增 `<button class="tbtn" id="railBtn" title="显示 / 隐藏铁路网图层（普速铁路 / 高速铁路）">🚄 铁路网</button>`（紧跟 `:26` 的 `#roadBtn`）；`shared/app.js` 的 `setRail()` 内同步 `#railBtn` 的 `on` class，点击 → `setRail(!state.railOn)`，**完全复用既有 `setRail()` 路径**（图例复选框同步 / `rail.js` 懒加载 / fade / 网格 visible），不新增状态字段。②**斑马纹（着色器级）**——几何新增沿线累计长度属性 `aDist`（`roadRibbonGeometry`，`app.js:2312`），顶点着色器 `vDistPx = aDist / max(px0,1e-7)`（`:2139`，世界长度→设备像素），片元 `stripe = uStripe * step(fract(vDistPx / max(uStripePx,1.0)), 0.5)`（`:2196`）、`inkCol = mix(uColor, uColor2, max(inner, stripe))`（`:2205`），条纹周期 `RAIL_STRIPE_PX = 9`（`:2018`，单位 = 设备像素 ⇒ 任何缩放下粗细恒定）；**公路 `uStripe` 恒 0 ⇒ `stripe ≡ 0` ⇒ 像素与旧版逐像素等价**（N35 G11 守）；手绘模式再叠 `skVNoise` 低频起伏 ±3.5px（`:2148`）⇒ 条纹边界有手绘毛边感，该扰动只在手绘分支生效。③**分色**——`ROAD_STYLE.rail` `#2f5fd0`/`#eaf2ff` w1.9、`hsr` `#c0248f`/`#fdeef8` w2.3（均 `stripe:true`）；手绘 `SKETCH_ROAD_STYLE.rail` `#5c3c1b`/`#f0e2c2`、`hsr` `#8c3327`/`#f6e0c6`（去品红）；新增 `styleBarCss(st)`（`:3278`）让铁路图例色条走 `repeating-linear-gradient(90deg, color 0 4px, color2 4px 8px)`，公路图例色条不受影响。④**5A 徽标前置**——`shared/app.css:352-361` 的 `.lbl.hascr` 块：徽标不再被 `display:none` 隐藏（N34 把图标并入标签时顺手把 5A 徽标也藏了 ⇒ 用户根本看不到等级），改用 CSS `order`（`.lv{order:1}` / `.nm{order:2}` / `img.spoticon{order:0}`）⇒ 正常朝向视觉 `[图标][5A][名称]`、`.flip`（`row-reverse`）视觉 `[5A][名称][图标]`，**徽标恒在景点名称之前**；**图标仍是标签 DOM 首子元素 ⇒ n34 I3 门禁不破**；徽标与名称统一 `line-height:18px` + `align-self:center` 垂直居中、`gap:5px` 留白。⑤**省级去路名**——新增 `roadLabelsHiddenInProvinceView()`（`:2591`：`NATIONAL && currentView && !state.cityView && currentView.code !== 'all'`），`drawRoadLabels()` 在 `:2603` 直接 `return` ⇒ 省级**一条路名都不画**（含 N31 的「高速」泛称），覆盖范围与 N31 同范围（省级视图）；地市视图与全国总览行为不变（郑州地市实测仍画出「京港澳高速 / 郑少高速」2 条真实路名）。⑥**修真实 bug**——`window.__n31.roadLabelGeneric` 闭包仍引用已改名的 `roadLabelGenericMode()` ⇒ 探针一调用即 `ReferenceError`（`reports/_patch_n36c.py`，`app.js:5877-5879` 改为 `roadLabelGeneric: () => false` 并新增 `roadLabelsHiddenInProvince: () => roadLabelsHiddenInProvinceView()`）。门禁（本地最终构建 `dist/cn/index.html` 1,046,583 B，sha256 `3ec262b22412309e4aaf6308e53bdb742d7aeb6dda830ab82b50eec957cfd702`）：新增 `reports/n36_probe.mjs` **TOTAL=20 PASS=20 FAIL=0**（A 顶栏 5 / B 铁路样式 6 / C 5A 排版 5 / D 路名 3 / E 1；B3 铁路 `uStripe=1/uStripePx=9/hasDist=true`、公路 `uStripe=0`；B4 像素级 `diff=10986 picks=9 跨色带采样点=2`；C3 图标首子元素 `bad=0`；C4 徽标与名称中心差 `maxCenterDiff=0.8px`；C5 留白 `gap=[5,4.9,4.6,4.7]`；D1 河南省级 `cand=0 drawn=0`；D2 郑州 `cand=2 drawn=2`）；既有门禁 n35 **22/22**、n34 **19/19**、n33 **19/19**、n12 **9/9**（ready 13278ms）、n11 **12/12**（ready 16411ms）、n10 **18/18**（ready 16213ms）；回归组 `reports/run_n31_gates.py`：n30 **32/32**（复验 `__n31` 修复通过）、n28 **20/20**（ready 14902ms）、n27 **29/29**（ready 12720ms）、n25 **23/23**（ready 9919ms）、n0 **TOTAL=31 FAIL=0**、n7 **32/32**。构建 `py -3 -X utf8 shared\\build.py cn` ⇒ `written (national split): dist\\cn\\index.html 1.05 MB | data 81 files 33.93 MB | views 36 | regions 35 | cities 33 / 475 | clean True | sat True`。**探针口径变更（须单列）**：n30 的 L2 改为 N36 新口径（`hiddenInProvince===true && generic===false && cand===0 && drawn===0 && mwTexts.length===0`）；n11 公路图例行数由固定 4 改为 `rail.mapMode==='sketch' ? 3 : 4`；n12 地市判据由苏州改**郑州**（苏州因景点标签碰撞稳定 `drawn=0`）；n10 首屏后插入 `setMode('map')`（该探针验的是地图模式的四类路网与 `ROAD_LOD` 分级）；n36 的 A1 比较方向修正为 `road.compareDocumentPosition(railBtn) & Node.DOCUMENT_POSITION_FOLLOWING`、B4 采样与像素分析重写为「沿线 diff 序列交替次数 `trans`」。改动文件：`shared/app.js`、`shared/app.css`、`shared/index_template.html`、`dist/cn/index.html`、`reports/_patch_n36.py`、`reports/_patch_n36b.py`、`reports/_patch_n36c.py`、`reports/_patch_n36_probe_n7.py`、`reports/n36_probe.mjs`/`.json`、`reports/n7_probe.mjs`/`.json`、`reports/n10_probe.mjs`/`.json`、`reports/n11_probe.mjs`/`.json`、`reports/n12_probe.mjs`/`.json`、`reports/n30_probe.mjs`/`.json`、`reports/n33_probe.json`、`reports/n34_probe.json`、`reports/n35_probe.json`、本台账。**本轮重要坑**：①n7 探针的整页截图在全国概览下实测要 20.4~25.9 秒（用 HEAD 的 N35 基线构建与 N36 构建做 A/B，同一量级 ⇒ **非本轮性能回退**），而 Playwright 默认截图超时 30 秒 ⇒ 机器一有负载必然超时、探针在「取件步骤」上中断、后续断言根本没机会跑 ⇒ 给 n7 的 4 处截图加 `timeout: 120000`（**只放宽取件超时，32 条断言与阈值一行未动**）；②`state.cam` 每帧由 `state.cur` 派生，探针里直接写 `state.cam` 会被下一帧覆盖；③`edit` 工具与 Python 补丁脚本对 `SKETCH_ROAD_STYLE` 那两行的整段精确匹配反复失败（count=0）⇒ 改用行级正则 `^  rail:` / `^  hsr:` 定位；④诊断补丁脚本不能用 `importlib` 导入（会执行模块体并 `sys.exit(1)`）⇒ 用 `ast.parse` + `ast.literal_eval` 提取替换对；⑤含 `__READY ≤ 20000ms` 判据的探针（n27/n7/n10/n11）最多与 1 个其他探针并发（4 并发实测首屏被拖到 50s+ ⇒ 假红）；⑥补丁脚本的幂等守卫不能只 grep `timeout: 120000`（会与 `page.goto` 既有超时串撞）⇒ 改成匹配 `page.screenshot({... timeout:` 形态。详见 `docs/handoff-2026-12-25-n36-round11-rail-zebra-5a-badge-province-roadlabels.md`。**收口（2026-12-25）**：白名单逐文件提交 `__COMMIT__`（`docs/handoff-*.md`、`reports/_n36/` 临时诊断脚本与截图均未入库）并推送 `origin/main`；**本轮未部署**（部署须当轮授权）。
"""


def main():
    commit = sys.argv[1] if len(sys.argv) > 1 else PLACEHOLDER

    with io.open(LEDGER, 'rb') as f:
        raw = f.read()
    crlf = raw.count(b'\r\n') > raw.count(b'\n') / 2
    nl = '\r\n' if crlf else '\n'

    text = raw.decode('utf-8')
    if 'N36 round11' in text:
        print('SKIP: entry 37 already present')
        return 0

    entry = ENTRY.replace('__COMMIT__', commit)
    if not text.endswith('\n'):
        text += nl
    text += entry

    with io.open(LEDGER, 'w', encoding='utf-8', newline='') as f:
        f.write(text)

    print('APPENDED entry 37 (commit=%s, newline=%s)' % (commit, 'CRLF' if crlf else 'LF'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
