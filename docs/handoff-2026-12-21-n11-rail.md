# Handoff · 2026-12-21 · N11 全国铁路（rail）

> 自包含交接文档。读本文件即可掌握 N11 的背景、目标、本轮改动、验收证据、未验证项与下一棒。**已 commit / push / 部署**（用户当轮授权后执行，回执见 §11；白名单见 §5）。

**一句话接力 prompt（新开会话直接复制）**：请先完整阅读 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n11-rail.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md` 与 `F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`，自行掌握项目背景、目标、进度与下一阶段计划后按计划推进下一层；未经授权不得 commit / push / 部署，提交只 `git add` handoff §5 白名单文件。

## 1. 背景与目标

- 全国旅行地图（`dist/cn/`，national split）按 `docs/plan-national-map-2026-12-20.md` §0/§6 逐层加图层：N7 高速 → N8 国道 → N9 省道 → N10 县道（均已上线，见 `docs/handoff-2026-12-21-n10-secondary.md`）→ **N11 铁路（本轮）**。
- N10 现状：公路网为两个懒加载分片 `roads.js`（高速+国道+省道，`window.__ROADS`）+ `roads_low.js`（县道，`window.__ROADS_LOW`，按 LOD 按需加载），壳内 `window.__ROADS_META` 为合并元数据；`shared/app.js` 的 `buildRoads(src)` 已支持分片源。
- N11 目标：新增 `regions/cn/assets/railways.json`（仅 `class=rail`）与独立懒加载分片 `dist/cn/data/rail.js`（`window.__RAIL`），新增独立图层分组 / 图例开关 / 探针 / 数据检查 / 全门禁回归，更新文档与「来源说明」文案。
- **关键评估结论（先抽样后动手）**：OpenFreeMap（OpenMapTiles transportation 层）**z7 及以下没有 `rail`**，z8 起才出现（实测 z7 北京/郑州瓦片 rail=0；z8 北京 146 段 / 郑州 184 段 / 上海 84 段）。z8 全国 bbox 共 **1,980 块瓦片**（z9 为 7,654 块）；z8 已够「全国概览级」，整层只有 **17,820 段 / 89,172 点 / blob 0.50 MB**（资产 0.67 MB），远低于 8 MB 单层预算，**无需拆片或放宽容差**，单档 tol 0.004° 直接达标。若改用 z9 约 5 MB / 21 万段，建网格开销接近县道（2.9 s SwiftShader），对概览级铁路层不划算，故定 z8。

## 2. 本轮改动

### 2.1 新增生成器 `build_cn/make_cn_rail.py`（9,341 B，sha256[:8] `903b3242`）

- 以 `make_cn_roads_secondary.py` 的流式结构改写：`Z=8`、`ROAD_CLASSES→RAIL_CLASSES=["rail"]`、`RAIL_LABEL={"rail":"铁路"}`、过滤 `cls != "rail"`、`counts={"rail": nsegs}`、输出 `railways.json`、缓存 `build_cn/cache/mvt8`、UA 注明 N11 rail；输出编码与 roads 完全一致（`<HHii` 段头 + `<hh` 差分 + base64），运行时与公路共用解码/建网格函数。
- 瓦片：`ensure_tiles` 24 线程补缺，**1,980 块新增，162 s，缓存 86 MB**；单遍（tol 0.004）约 40 s。
- 运行：`python -X utf8 build_cn\make_cn_rail.py`（`--offline` 复用缓存）。日志 `build/logs/n11_gen_rail.log`：**17,820 段 / 89,172 顶点 / tol 0.004° / blob 0.50 MB / 资产 0.67 MB**。

### 2.2 构建 `shared/build.py`（19,629 B，sha256[:8] `1ac90d7d`）

- national 模式读 `assets/railways.json` → `rail`；`--single` 路径的 `data_js` 追加 `window.__RAIL=…`（仅当资产存在）。
- national split：`shard_defs` 追加 `("rail.js", "window.__RAIL=…")`；`LAZY` 增加 `"rail.js"`（首屏 `<script>` 标签排除，URL 带 `?v=<sha8>`）；壳内 `meta_js_split` 追加 `window.__RAIL_META=<rail.meta>` 与 `window.__RAIL_URL='data/rail.js?v=362b7e1f'`（图例在分片未加载时也能显示段数）。
- 非 national 构建（sh / henan）不受影响：`rail` 仅 national 读取，单省产物无 `__RAIL*`。

### 2.3 运行时 `shared/app.js`（182,400 B，sha256[:8] `37bd778b`）

- 新增全局：`let RAIL`（`window.__RAIL`）、`const RAIL_META`（`window.__RAIL_META`）、`state.railOn`（默认 true）、`railGroup`（独立 `THREE.Group`）、`railMeshes`、`railLoading`、`railSamples`、`railFadeNow`。
- `ROAD_STYLE` 追加 `rail: { color:'#2f5fd0', color2:'#eaf2ff', w:1.9, double:true }`（深蓝边线 + 浅色芯，与红/橙/黄/白公路区分；不进公路图例）。
- **重构（几何数学零改动）**：把 `buildRoads` 里的 blob 解码抽成 `decodeRoadBlob(SRC)`、把折线→屏幕空间 ribbon 抽成 `roadRibbonGeometry(list, samples)`；`buildRoads` 改写为调用这两个函数（同一等级只建一次、`roadSamples[cls]` 抽样规则 `li%97===0` 不变），新增 `buildRails(src)` 复用同一套函数建 `railGroup`。n10/n9/n8 探针的三角形数与 LOD 断言全部复跑通过，证明几何与抽样逐位一致。
- 懒加载与开关：`setRail(on)`（设 `state.railOn`、`railGroup.visible`、同步 `#lyRail` 勾选，打开时调 `ensureRail()`）、`ensureRail(cb)`（单飞 Promise，加载 `window.__RAIL_URL` → `RAIL` → `buildRails()`）；`buildRailLegend()` 在 `#railCls` 渲染一行图例（`#lyRail` 复选框 + 双线色条 + `铁路` + `17820 段` + 说明文字「全国铁路网（OpenStreetMap 矢量瓦片，区域视图默认显示）」），元数据取 `RAIL_META || RAIL.meta`。
- `applyView`：`ov`（全国概览）时 `setRail(false)`，区域视图 `setRail(true)`（与公路同口径：概览不加载分片，进入任一省视图才拉 `rail.js`）。
- `tick()`：公路循环之后新增铁路循环——`railFadeNow = state.railOn ? 1 : 0`、`mesh.visible = railFadeNow > 0.004`、`u.uFade`、`u.uW = max(st.w, hwFloor/roadPx)`、`u.uRoadPx`、`u.uDouble = clamp((w*roadPx-1.7)/0.5,0,1)`（与公路同一套线宽/双线判定；铁路**无 LOD 分级**，区域视图开着即画）。
- `boot()` 在 `buildRoadLegend()` 后调用 `buildRailLegend()`；`#lgAll`（全部显示）追加 `setRail(true)`。
- `window.__app.layers.rail` 新增：`present / loading / meta / segments / points / tol / on / set / load / meshes() / samples(cls) / fade() / style()`。

### 2.4 模板与文案

- `shared/index_template.html`（7,904 B，`01a8dabe`）：`<div id="roadCls"></div>` 后新增 `<div id="railCls"></div>`；`#lgAll` 的 title 补「铁路」。
- `regions/cn/region.json`（6,414 B，`1be056a9`）与 `build_cn/make_cn_assets.py`（33,484 B，`f0dbb396`）同步更新「来源说明」：新增「路网与铁路」段（高速 13,540 / 国道 20,706 / 省道 62,118 / 县道 260,839 / 铁路 17,820 段，ODbL 署名），「交互」段删去过时的「后续按 N7–N9 补公路网等图层」，改为已含 N7–N10 公路网与 N11 铁路。

### 2.5 新增验收脚本（均不入库）

- `reports/check_n11_rail.py`（6,119 B，`898aeab1`）：解码 `railways.json` 校验 segments/points/counts/classes/bbox；35/35 省级单元 bbox 内均有铁路点（最少澳门 4、香港 97、上海 330）；12 个铁路枢纽城市到最近铁路顶点距离 worst 0.053°（郑州 0.002、北京 0.013、上海 0.026…）；用 `build_cn/cache/mvt8` 等距抽样 200 块瓦片、原始 rail 顶点 2,124 个验证简化误差：最坏 **0.0039°** ≤ tol+量化 0.0060°。
- `reports/n11_probe.mjs`（12,150 B，`8bbfc629`）：12 项，见 §3。
- `reports/n11_visual.mjs`（视觉复核辅助，不入库）：只留铁路 / 正常叠加各拍一张。
- `reports/online_cn_check.py` 补 `data/rail.js`；`reports/online_verify.mjs` 补 3 条断言（首屏未加载 rail.js、`__RAIL_URL` 带版本、`__RAIL_META` 为单类 rail）——均为部署后验收预留。

## 3. 验收门禁（2026-12-21 实测）

| 门禁 | 结果 | 说明 |
|---|---|---|
| `python -X utf8 reports\check_n11_rail.py`（新） | **PASS** | 0.67 MB；17,820 段 / 89,172 点与 meta 一致；范围 lon 73.503..135.095 / lat 3.824..53.563；35/35 省级单元有铁路点；枢纽城市 worst 0.053°；化简误差 worst 0.0039° ≤ 0.0060°（2,124 抽样） |
| `node reports\n11_probe.mjs`（新） | **12/12 PASS**，首屏 `__READY=6179 ms` | 首屏不加载 rail.js（0 标签），`__RAIL_URL='data/rail.js?v=362b7e1f'`，`__RAIL_META` 单类 rail 17,820 段 / 89,172 点 / tol 0.004；首屏铁路默认关（`railOn=false`），图例行已渲染且未勾选（「铁路 17820 段」）；进入河南 → rail.js 懒加载（仅 1 标签，7,411 ms 含与 roads.js 竞争 / SwiftShader）并建铁路网格 **142,704 tris**，roads.js 照常加载；区域视图 `railOn=true, fade=1, mesh 可见`，且无 LOD 分级（dist=870 也显示，此时公路仅 motorway fade=1）；取消勾选 → fade 0 不可见、高速不受影响；重勾 → 恢复且不重复加载；关公路网 → 铁路仍可见；切回全国概览 → 铁路自动关（分片保留、仍 1 标签）；切四川视图 → 恢复可见；console error=0 |
| `node reports\n10_probe.mjs`（回归） | **18/18 PASS** | `__READY=7182 ms`（roads.js / roads_low.js 懒加载、合并元数据、三类+县道网格 tris、4 行图例、LOD 870/720/620/500/440/370/330/300、县道开关全过） |
| `node reports\n9_probe.mjs`（回归） | **14/14 PASS** | `__READY=6120 ms` |
| `node reports\n8_probe.mjs`（回归） | **12/12 PASS** | `__READY=5938 ms` |
| `node reports\n7_probe.mjs`（回归） | **31/31 PASS** | `__READY=4924 ms` |
| `node reports\n6_probe.mjs`（回归） | **27/27 PASS** | `__READY=6823 ms` |
| `node reports\n4_probe.mjs`（回归） | **22/22 PASS** | `__READY=6950 ms` |
| `node reports\n3_probe.mjs`（回归） | **40/40 PASS** | — |
| `node reports\n2_probe.mjs`（回归） | **33/33 PASS** | — |
| `node reports\n1_probe.mjs`（回归） | **29/29 PASS** | — |
| `node reports\n1_regress.mjs`（回归） | **20/20 PASS** | — |
| `node reports\n0_probe.mjs`（回归） | **TOTAL=31 FAIL=0** | EXIT=0 |
| `python -X utf8 shared\build.py cn --single --out build/smoke/cn_single_test.html` | 可构建 21.1 MB | 含 `window.__RAIL`；测完已删 |

- 日志：`build/logs/n11_gen_rail.log`、`n11_check_rail.log`、`n11_probe.log`、`n11_regress_summary.log`、`n11_regress_{n10,n9,n8,n7,n6,n4,n3,n2,n1,n0}_probe.log`、`n11_regress_n1_regress.log`（全部 EXIT=0）；探针 JSON：`reports/n11_probe.json`；截图：`reports/n11_henan_rail.png`、`reports/n11_sichuan_rail.png`、`reports/_n11_rail_only.png`、`reports/_n11_overlay.png` 及局部裁剪 `reports/_n11_crop_*.png`。
- 视觉复核（人工看图）：只留铁路时可见郑州为枢纽的放射状干线，**深蓝边 + 浅色芯双线**清晰连续、无断裂成点；与公路叠加时与红色高速双线（红边白芯）色相区分明显、线宽略细于高速（w 1.9 vs 2.6），未压过公路；图例栏「铁路 17820 段」一行显示正常。
- 线宽调参记录：首版 `w=1.25` 时 `w*roadPx≈1.6 < 1.7` 永远触发不了双线，只呈一条较细的暗蓝单线、在绿/黄地形上偏弱；改为 `w=1.9` 后 `uDouble` 满值，双线在 dist=870 即清晰可辨。

## 4. 关键设计与依据

1. **为什么 z8 而不是 z9**：z7 及以下无 `rail`；z8 全国 1,980 块瓦片、17,820 段 / 89,172 点 / 0.67 MB，单档 tol 0.004 即达标且无需拆片；z9 估算 ~21 万段 / ~5 MB、建网格 ~3 s（SwiftShader），对概览级铁路层不划算。z8 与「先做全国概览级、推近再补细节」口径一致（省道 primary 也是 z7 概览级）。
2. **为什么独立分组 / 独立开关**：铁路不是公路等级，不应进 `ROADS_META` / `#roadCls` 图例，也不应受公路分级（`roadLodFade`）与「公路网」按钮控制。故 `railGroup` / `railMeshes` 独立，开关为图例栏 `#lyRail` 复选框；`rail.js` 独立分片，与 `roads.js` / `roads_low.js` 互不影响。
3. **为什么与公路同口径懒加载**：首屏（全国概览 `all`）不加载 `rail.js`（与公路一致，概览只留省界省名），进入任一区域视图（`applyView` 非 `ov`）自动 `setRail(true)` 触发懒加载；切回概览自动关但不卸载分片。`__RAIL_META` 写入壳内使图例行在首屏就可见（含段数），用户也可在概览手动勾选触发加载。
4. **为什么复用 roads 编码与 ribbon 函数**：格式/量化/容差/段头完全一致，抽 `decodeRoadBlob` + `roadRibbonGeometry` 两个纯函数后公路与铁路共用，避免复制 80 行几何代码；重构保持数学与抽样逐位一致（n10 探针 tris 与 LOD 断言复跑通过）。
5. **铁路无 LOD 分级**：z8 铁路线网稀疏（全国 1.78 万段，河南视图可见干线约十余条），区域视图默认距离（河南 870、四川 1389 等）下不会糊成一片，故不做按距离淡入；`railLod` 如需分级可在 `tick()` 铁路循环里加，与 `ROAD_LOD` 同构。
6. **体积**：`dist/cn/data/` 9 文件 20,259,444 B（≈19.32 MiB）；`dist/cn/` 合计 21,102,310 B（≈20.12 MiB ≤ 80 MB）；壳 842,866 B（≤ 2 MB）；最大单层 `roads_low.js` 6,814,619 B（≤ 8 MB）；`rail.js` 665,969 B；首屏不加载任何 roads / rail 分片，`__READY` 6.2 s 与 N10 同档。

## 5. 提交白名单（**已按此白名单提交**；仅 `git add` 以下文件，禁止 `git add -A`）

- `M shared/app.js`（182,400 B，`37bd778b`）
- `M shared/build.py`（19,629 B，`1ac90d7d`）
- `M shared/index_template.html`（7,904 B，`01a8dabe`）
- `M regions/cn/region.json`（6,414 B，`1be056a9`）
- `M build_cn/make_cn_assets.py`（33,484 B，`f0dbb396`）
- `M dist/cn/index.html`（842,866 B，`94da9b98`；含 `__RAIL_META` / `__RAIL_URL='data/rail.js?v=362b7e1f'`）
- `?? dist/cn/data/rail.js`（665,969 B，`a08e1941`；铁路分片，新）
- `?? regions/cn/assets/railways.json`（665,952 B，`4d7e8248`；17,820 段 / 89,172 点 / tol 0.004 / z8）
- `?? build_cn/make_cn_rail.py`（9,341 B，`903b3242`）
- `?? docs/handoff-2026-12-21-n11-rail.md`（本文件）
- `M docs/plan-national-map-2026-12-20.md`（§4.1 资产清单、§9/§10 更新为 N11）
- `M docs/naming-convention.md`（cn 分片说明补 `rail.js` / `railways.json`）
- `M docs/handoff-2026-12-21-n10-secondary.md`（上一会话收尾更新：顶部接力 prompt、§6/§7/§9/§10/§11 状态同步；顺带纳入本轮提交）

**禁止纳入**：`build/verify/*`、`build/smoke/*`、`build/logs/*`、`build_cn/cache/**`（含新增 `mvt8/` 1,980 块 86 MB）、`build_hn/**`、`reports/**`（`check_n11_rail.py`、`n11_probe.mjs`、`n11_visual.mjs`、`online_cn_check.py` / `online_verify.mjs` 修改、探针 JSON、截图、裁剪图、日志均不入库）。
**注意**：`git status` 里 `build/verify/*` 的 M/?? 与 `build_hn/_*`、`build/logs/*`、`build/smoke/*`、`reports/*` 都是历史遗留未跟踪/已改文件，一律不 add。

## 6. 下一棒建议

1. **提交 / 推送 / 部署已完成**（2026-12-21 用户授权「commit / push / 部署」后执行）：按 §5 白名单显式 `git add` 13 文件提交 `6f0556a`，`git push origin main` 成功（默认代理可用，无需绕代理），部署 10 文件远端 sha 全 OK，线上验收 15/15 PASS；详见 §11。本会话随后的 handoff 回执更新另行提交（docs only）。
2. **部署命令存档**：`C:\Python314\python.exe -X utf8 build\deploy_aiec.py --region cn`（默认 python 缺 paramiko）；`region_files` 递归收集 `dist/cn/**`，`data/rail.js` 自动包含；部署后 `reports/online_cn_check.py` + `reports/online_verify.mjs`（线上 15/15）。
3. **下一层由用户指定**：公路（N7–N10）与铁路（N11）已落地；候选方向如路名 / 铁路名标注（`road_labels.json`，OSM `transportation_name` 在 z8 有「连霍高速 / 大卢线」等名称）、铁路细分（高铁 / 普速 `subclass` 或 `usage`，z9+ 可能才带）、局部高细节包（`regions/sh` / `regions/henan` 已有高细节资产）、目录页登记 `cn`（`dist/index.html` / `dist/regions.json`，需用户授权）。
4. **数据口径提醒**：OpenFreeMap z8 的 `rail` 只含概览级主要线路（支线 / 专用线在更高 zoom 才出现），`subclass` 抽样均为 `rail`（未见 `subway`/`tram` 混入；港铁 / 澳门轻轨属 transit 类不在本层）；如需更密线网再评估 z9 拆片。

## 7. 未验证 / 已知项

- **已提交 / 已推送 / 已部署**：线上为 N11 版（`index.html` `94da9b98` + `rail.js` `a08e1941`，公路分片 `723819fc` / `280d1091` 未变）；回执见 §11。
- **真机 GPU 帧率未测**：铁路层仅 142,704 三角形、单网格，预估开销可忽略；本轮只做了无头 SwiftShader 功能验收与截图人工看图，未跑 `reports/n10_gpu_fps.mjs`。
- **单省产物未重打包**：`shared/build.py` 改动只影响 national 模式；`n1_regress`（sh / henan 临时副本）20/20 通过证明单省路径无回归；`dist/sh`、`dist/henan` 未动。
- **`build_cn/cache/mvt8/`（1,980 块、86 MB）为新增缓存，不入库**；新会话重跑生成器需要网络（约 3 分钟）或复用此缓存。
- **铁路线在密集城市区会被景点标签遮挡**（与公路同理，属既有标签层级）；`rail` 颜色 `#2f5fd0` / 芯色 `#eaf2ff` 为本轮人工看图定稿，如需更醒目可调 `ROAD_STYLE.rail`。
- **`regions/cn/region.json` 的 about 文案**：本轮同步改了 `build_cn/make_cn_assets.py` 里对应字符串，但**未重跑** `make_cn_assets.py`（避免重写 views.json 等）；两处文本已保持一致，后续若重跑该脚本 about 不会回退。

## 8. 本轮工具坑（避免重踩）

- **OpenFreeMap zoom 分层**：z6 只有 motorway/trunk（+construction/ferry）；z7 加 primary；**z8 才有 rail**；z9 才有 secondary。做新层前先抽样解码看 `transportation` 的 class 分布，别按面积外推瓦片数（z8 1,980 块 / z9 7,654 块是 3.87 倍，不是 4 倍）。
- **双线阈值**：`uDouble = clamp((w*roadPx-1.7)/0.5,0,1)`，`roadPx = 1.3*zoom`（zoom 0.45..1.0）⇒ `w < 1.35` 永远单线；想要「边线+浅芯」必须 `w ≥ ~1.8`。
- **首屏图例差异**：`buildRoadLegend()` 在 `ROADS` 未加载时直接 return（首屏公路图例为空是既有行为，n10 探针是在进入河南后才断言行数）；铁路图例用壳内 `__RAIL_META`，首屏即有 1 行。
- **不要在回归探针运行期间重建 dist**：探针读的是 `dist/cn/index.html`，中途重建会让不同探针对应不同产物；先定稿 → 重建 → 再整套回归。
- 默认 `python` 控制台为 GBK，探针日志中文在 bash 里 `cat` 会乱码，用 `grep -a` / `python -X utf8` 读；`PIL` 只在 `C:\Python314\python.exe` 可用（默认 python 无）。

## 9. 数据回读清单（盘上实测，2026-12-21）

| 路径 | 字节 | sha256[:8] | 备注 |
|---|---|---|---|
| `regions/cn/assets/railways.json` | 665,952 | `4d7e8248` | 17,820 段 / 89,172 点 / tol 0.004 / z8 / blob 0.50 MB |
| `dist/cn/data/rail.js` | 665,969 | `a08e1941` | 铁路分片，`window.__RAIL`，URL `?v=362b7e1f` |
| `dist/cn/data/roads.js` | 4,003,822 | `723819fc` | 未变 |
| `dist/cn/data/roads_low.js` | 6,814,619 | `280d1091` | 未变 |
| `dist/cn/index.html` | 842,866 | `94da9b98` | 壳 + `__RAIL_META` + `__RAIL_URL` + 更新后的 about |
| `dist/cn/data/` 合计 | 20,259,444 | — | 9 文件（base 2,897,743 / elev 400,477 / rail 665,969 / ranges 14,915 / region 350,690 / roads 4,003,822 / roads_low 6,814,619 / spots 5,102,022 / waterlabels 9,187） |
| `dist/cn/` 合计 | 21,102,310 | — | ≤80 MB |
| `build_cn/make_cn_rail.py` | 9,341 | `903b3242` | Z=8，mvt8 缓存 1,980 块 86 MB |
| `shared/build.py` | 19,629 | `1ac90d7d` | rail 分片 + `__RAIL_META` / `__RAIL_URL` |
| `shared/app.js` | 182,400 | `37bd778b` | 铁路图层 + `decodeRoadBlob` / `roadRibbonGeometry` 抽取 |
| `shared/index_template.html` | 7,904 | `01a8dabe` | `#railCls` 容器 |
| `regions/cn/region.json` | 6,414 | `1be056a9` | about 新增「路网与铁路」段 |
| `build_cn/make_cn_assets.py` | 33,484 | `f0dbb396` | about 文案同步 |
| `reports/check_n11_rail.py` | 6,119 | `898aeab1` | PASS（不入库） |
| `reports/n11_probe.mjs` | 12,150 | `8bbfc629` | 12/12 PASS（不入库） |
| git HEAD | `6f0556a` | — | N11 功能提交（13 文件）；回执 docs 提交见 §11 |

## 10. 接力提示

下一会话请先读（完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n11-rail.md`（本文件）、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`。本文件顶部「一句话接力 prompt」可直接复制使用；N11 已完成代码、门禁、提交、推送与部署（§11）；**后续任何新提交 / 推送 / 部署仍需当轮用户授权**，提交只 `git add` 对应 handoff §5 白名单文件。下一层由用户指定。

## 11. 提交 / 推送 / 部署 / 线上验收回执（2026-12-21，用户授权「commit / push / 部署」后执行）

- **提交**：提交前逐一核对 §5 中 9 个关键文件大小与 sha256[:8] 与 handoff 记录一致（`ALL_MATCH=True`）；显式 `git add` §5 白名单 **13 文件**（未用 `git add -A`），`git diff --cached --name-only` 复核恰为 13 项、`--stat` 13 files changed, 839 insertions(+), 145 deletions(-)。提交 `6f0556a`（全 SHA `6f0556a6afb0313f17fa2d1f2a608ef829759f48`），标题 `feat(cn): add national railway layer (N11) with lazy rail shard`。`build/verify/*`、`build/logs/*`、`build/smoke/*`、`build_cn/cache/**`（含 mvt8 1,980 块 86 MB）、`build_hn/**`、`reports/**`、`.workbuddy-ai/` 均未入库。
- **推送**：`git push origin main` 一次成功 `4e07aa4..6f0556a main -> main`（默认代理正常，无需绕代理）；`git ls-remote origin refs/heads/main` 回读 `6f0556a6afb0313f17fa2d1f2a608ef829759f48`，与本地 HEAD 一致。
- **部署**：`C:\Python314\python.exe -X utf8 build\deploy_aiec.py --region cn`（日志 `build/logs/n11_deploy.log`）递归收集 `dist/cn/**` 共 **10 文件全部「远端 sha256 => OK」**：`index.html` 842,866 B `94da9b98…`（含 `__RAIL_META` / `__RAIL_URL='data/rail.js?v=362b7e1f'`）；`base.js` 2,897,743 B `469b478f…`；`elev.js` 400,477 B `2da30cc4…`；**`rail.js` 665,969 B `a08e1941…`（新增）**；`ranges.js` 14,915 B `f5ab6aff…`；`region.js` 350,690 B `0dfc8dad…`；`roads.js` 4,003,822 B `723819fc…`；`roads_low.js` 6,814,619 B `280d1091…`；`spots.js` 5,102,022 B `84120598…`；`waterlabels.js` 9,187 B `fd1ab35a…`。
- **线上资源回读**（`reports/online_cn_check.py`，日志 `build/logs/n11_online_cn_check.log`）：`spots.js` / `roads.js` / `roads_low.js` / `rail.js` 四件线上字节数与 sha256[:8] 均与本地一致；线上 `index.html` 843,338 B vs 本地 842,866 B，差 472 B **逐行 diff 确认为托管平台注入**（`<head>` 后 WordPress Jetpack RSD `<link>` + `</body>` 前 Cloudflare beacon `<script>`），项目内容本身一致；首屏 6 个数据脚本带 `?v=`，无 rail 脚本（懒加载）。
- **部署后线上验收**（`reports/online_verify.mjs`，日志 `build/logs/n11_online_verify.log`）：**15/15 PASS**（首屏 `__READY` 18121 ms）；新增 3 条 rail 断言全过——首屏未加载 `rail.js`、`__RAIL_URL='data/rail.js?v=362b7e1f'`、`__RAIL_META.classes=["rail"]`；原有 12 条（含 `__ROADS_META` 四类、roads/roads_low 懒加载、7521 站/7521 pins、console error=0）保持全绿。
- **未做 / 已知项**：真机 GPU 帧率未测（铁路单网格 142,704 tris）；`dist/sh` / `dist/henan` 未重打包；目录页 `dist/index.html` / `dist/regions.json` 未登记 `cn`（需另授权）；本 §11 回执为 docs-only 收尾提交，与功能提交同轮推送。
