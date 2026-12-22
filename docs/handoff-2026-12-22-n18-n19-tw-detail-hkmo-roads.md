# Handoff · 2026-12-22 · N18 台湾局部高细节底图 / N19 港澳局部详细矢量路网

> 自包含交接文档。读本文件即可掌握 N18–N19 的背景、数据源结论、本轮改动、验收证据、未验证项与下一棒。**本轮已全部落盘并通过全量回归（19 探针 + 9 数据门禁全绿），但尚未 commit / push / 部署（用户本轮未授权）**。N14–N17 已上线（提交 `fce7843`、docs 收尾 `66a4728`，线上 24/24 PASS，回执见 `docs/handoff-2026-12-21-n14-n17-detail.md` §9）；N18–N19 是接在该 handoff §6「下一棒候选」①②之后推进的。

**一句话接力 prompt（新开会话直接复制）**：请先完整阅读 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md` 与 `F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`（三份均为完整路径），自行掌握项目背景、目标、当前进度与下一阶段计划后，按本 handoff §6 建议推进下一层；未经授权不得 commit / push / 部署，提交只 `git add` 对应 handoff §5 白名单文件。

## 1. 背景与用户目标

- 上一棒 `docs/handoff-2026-12-21-n14-n17-detail.md` §6 列出下一层候选：① 台湾也做局部高细节底图；② 港澳矢量公路网 / 地名补充（N17 detail 底图本身无路无字，港澳矢量路网稀疏）；③ 目录页登记 `cn`；④ 真机 GPU 帧率复测。
- 用户本轮（2026-12-22）要求推进 **① 台湾局部高细节底图** 与 **② 港澳矢量路网**，并在完成后更新完整 handoff 文档与一句话接力 prompt（prompt 只引导阅读必要文档，不重复 handoff 具体内容，文档一律给完整路径）。
- 所有改动只动 `regions/cn/`、`shared/`、`build_cn/`、`docs/`；`dist/sh` / `dist/henan` 未重打包；目录页 `dist/index.html` / `dist/regions.json` 未改；未 commit / push / deploy（本轮无授权）。

## 2. 本轮改动

### 2.1 N18 台湾局部高细节底图（z11，2048×2845）

- **补瓦片脚本** `build_cn/fetch_hkmo_detail_tiles.py`（4,156 B，`05dc4580`）：
  - `AREAS` 从「name → bbox（固定 z14）」扩为 `name → {bbox, z}`：`hk` z14、`mo` z14、**新增 `tw` `{bbox:[119.35,21.85,122.10,25.35], z:11}`**；支持命令行只跑指定区域（`hk|mo|tw`），缓存文件名仍 `z{z}_{x}_{y}.pbf`，目录仍是 `build_cn/cache/hkmo_tw/`（缓存不入库）。
  - 运行 `python -X utf8 build_cn/fetch_hkmo_detail_tiles.py`（日志 `build/logs/n18_fetch_tw_tiles.log`）：`total 1091 cached 700 missing 391`，**新下 391 块台湾 z11 瓦片，0 失败，120.9 s**。
  - **为什么用 z11 而不是 z14**：台湾 bbox 2.75°×3.5°，z14 需 16,800 块（约 1.2 GB 级）；z11 仅 391 块，原生分辨率 `360/2048/256 ≈ 0.000686°/px`，已细于 2048 px 输出（`0.00134°/px`），对当前视图屏幕密度（约 198 px/°）有 ~3.8× 超采样。
- **底图生成器** `build_cn/make_cn_hk_detail.py`（6,682 B，`c706b154`）：
  - `AREAS` 每区新增 `z` 与台湾配置：`tw: {bbox:[119.35,21.85,122.10,25.35], width:2048, z:11}`；`render_area` 按 `cfg.get("z", 14)` 取瓦片；支持命令行按区域筛选；缺瓦片时打印 `missing tiles` 并提示先跑补瓦片脚本。
  - **墨卡托 y 修正**：`ll2pixel` 的 y 从线性纬度改为 `(mercY(la1)-mercY(lat))/(mercY(la1)-mercY(la0))*H`（`mercY(lat)=ln(tan(π/4+lat/2))`）。运行时 `uDetailRect` 与 `vUv` 都是墨卡托口径；港澳 0.42° 纬度跨度误差亚像素，但台湾 3.5° 跨度用线性纬度会有数像素偏移。**港澳资产用同一修正一并重生成**（尺寸/bbox 不变）。
  - 生成结果（日志 `build/logs/n18_make_detail.log`，总耗时 45 s）：
    - `regions/cn/assets/tw_detail.json`（512,897 B，`2d062d73`）：2048×2845，bbox `[119.35,21.85,122.10,25.35]`，z11 391 块，draw stat `landcover 5097 / landuse 11986 / water 3816 / waterway 1740 / park 663`，PNG 颜色数 12，`png` 为 `data:image/png;base64,...`。
    - `regions/cn/assets/hk_detail.json`（201,408 B，`20bc16c1`）：1024×727（660 块，missing 0）。
    - `regions/cn/assets/mo_detail.json`（68,131 B，`3e42b014`）：640×898（40 块，missing 0）。
- **构建** `shared/build.py`（21,892 B，`1667b648`）：`details` 增加 `"taiwan": d_taiwan`（读 `tw_detail.json`），条件改为 `if d_image or d_macao or d_taiwan`；单文件与分片（`base.js`）双路径注入 `window.__DETAILS`。产物 `dist/cn/data/base.js` 3,680,232 B（`f988c831`），`__DETAILS` 含 `xianggang / aomen / taiwan` 三区。
- **运行时** `shared/app.js`（197,621 B，`b1d62aa6`）：
  - `applyDetail()` 本就按视图 code 通用查 `DETAILS[code]`，台湾无需新逻辑（`applyView` 的 `if (DETAILS) applyDetail(v.code)` 直接命中 `taiwan`）；只更新注释并新增 `__app.layers.details.set(code)`（`set: code => applyDetail(code || '')`）供探针开关核验。
  - 探针验证：台湾视图 `tex=[2048,2845]`，`uDetailRect=[0.768148,0.815408,0.808889,0.890870]` 与 bbox 墨卡托换算一致；关闭 detail 后 uniform 关闭且同画面截图字节变化（证明纹理真实参与采样），重新启用可恢复。
- **门禁**：`reports/check_n18_tw_detail.py` **25/25 PASS**；`reports/n18_probe.mjs` **12/12 PASS**（ready 8,403 ms，console error 0），截图 `reports/n18_taiwan_detail.png`。
- **旧门禁适配（N17）**：`reports/n17_probe.mjs` 的 `__DETAILS` 断言由「恰好 2 区」放宽为「≥2 区且含 xianggang/aomen」，关闭视图循环由 `['taiwan','all']` 改为 `['henan','all']`（台湾现在有 detail）；`reports/check_n17_detail.py` 产物断言改为 `{"xianggang","aomen"}.issubset(keys)`（允许超集）。改后 n17_probe 11/11、check_n17_detail 31/31。

### 2.2 N19 港澳局部详细矢量路网（z14，6 类，独立懒加载分片）

- **问题定位**：全国概览路网在港澳只有稀疏几条（z6 高速 65 段 / z6 国道 86 段 / z7 省道 302 段 / z9 县道 2,087 段，且 z9 几何粗）；更关键的是 `roadLodFade` 按视图默认距离缩放（香港 `dist=120`，`k=120/760`，`secondary` 的 far 330×k≈52），**港澳视图默认只能看到高速**；N17 的 z14 底图本身无路无字 ⇒ 港澳看起来几乎没有路网。
- **新增生成器** `build_cn/make_cn_hkmo_roads.py`（8,617 B，`67ed4240`）：
  - 数据源：`build_cn/cache/hkmo_tw/z14_*.pbf`（N17 已缓存的港澳 z14 瓦片，香港 660 块 + 澳门 40 块，全部命中；运行前先做瓦片完整性校验，缺块直接 `exit 2`）。
  - 取 `transportation` 层 `LINESTRING`，class ∈ **`motorway / trunk / primary / secondary / tertiary / minor`**（6 类）；排除 `service`（停车场/巷道）、`path`（步道/台阶）、`track`、`*_construction`、`ferry`、`pier`、`rail`、`transit`、`busway`、`aerialway` 等。
  - 每条线转经纬度后按各自区域 bbox 裁剪（`clip_runs`）+ Douglas-Peucker 简化；`quant=100000`（≈1 m，z14 原始约 0.6 m）；容差步进 `[0.00008, 0.00012, 0.00016, 0.00024, 0.00032, 0.00048]`，**首档 0.00008° 即达标**（blob 1.15 MB，预算 5 MB）。
  - 输出 `regions/cn/assets/roads_hkmo.json`（1,534,712 B，`e98af85f`）：`meta.source` 标注 OpenFreeMap / OSM ODbL，`classes` 6 类，`labels={motorway:高速, trunk:快速路, primary:主干道, secondary:次干道, tertiary:支路, minor:街巷}`，`segments=64,303`，`points=158,990`，`counts={motorway:5316, trunk:5893, primary:12619, secondary:13631, tertiary:9232, minor:17612}`，`areas={xianggang:{tiles:660, segments:57640, points:143189, counts:{motorway:5254,trunk:5717,primary:10643,secondary:12491,tertiary:8330,minor:15205}}, aomen:{tiles:40, segments:6663, points:15801, counts:{motorway:62,trunk:176,primary:1976,secondary:1140,tertiary:902,minor:2407}}}`，`bbox=[113.52,22.10,114.44,22.58]`；`data` 为 int16 差分 + base64（与 `roads_secondary.json` 完全同格式）。
  - 注意：`segments=64,303` 是**瓦片裁剪后的线段数**（同一道路跨瓦片会被切成多段），不是 64,303 条独立道路。
- **构建** `shared/build.py`（`1667b648`）：
  - national 模式读 `roads_hkmo.json` → `roads_hkmo`；分片模式新增 `shard_defs` 项 `("roads_hkmo.js", "window.__ROADS_HKMO=" + …)`；`LAZY` 扩为 `("roads.js", "roads_low.js", "rail.js", "roads_hkmo.js")`；壳内注入 `window.__ROADS_HKMO_META` 与 `window.__ROADS_HKMO_URL='data/roads_hkmo.js?v=7190b850'`；单文件模式也内联 `window.__ROADS_HKMO`。
  - 产物 `dist/cn/data/roads_hkmo.js`（1,534,735 B，`88028ba4`，1.53 MB）为独立懒加载分片，**不进首屏、不并入 `roads.js`**；`dist/cn/index.html` 860,471 B（`504b48bf`）。
- **运行时** `shared/app.js`（`b1d62aa6`）：
  - 全局：`let ROADS_HKMO`、`const ROADS_HKMO_META`、`let roadsHkmoLoading`；`state.hkmoDetail=false`。
  - `ROAD_STYLE` 新增 `tertiary {color:'#c9d6e6', w:0.62}`（支路）、`minor {color:'#a9bacd', w:0.5}`（街巷）。
  - 独立分组 `hkmoRoadGroup` / `hkmoRoadMeshes` / `hkmoRoadSamples`；`buildHkmoRoads()`（复用 `decodeRoadBlob` + `roadRibbonGeometry` + `roadMaterial`）；`ensureHkmoRoads()` 懒加载 `__ROADS_HKMO_URL`（加载完成前保留全国概览路网作回退）。
  - `applyView()`：`const hkmoView = !!(NATIONAL && (v.code === 'xianggang' || v.code === 'aomen'))`；`state.hkmoDetail !== hkmoView` 时切换并重建图例；港澳视图调用 `ensureHkmoRoads()`。
  - `tick()`：`hkmoShow = state.roadOn && state.hkmoDetail && hkmoRoadMeshes.length > 0`；港澳视图且 hkmo 已加载时强制 `roadGroup.visible=false`（隐藏全国概览路网，避免粗线与详细街道重叠），`hkmoRoadGroup.visible=hkmoShow`；hkmo 网格无 LOD（港澳视图内常显），逐类按 `roadClassOn[cls]` 与公路同一套屏幕空间线宽参数更新 uniform。
  - `setRoad(on)` 同步 `hkmoRoadGroup.visible = state.roadOn && state.hkmoDetail && hkmoRoadMeshes.length > 0`；`setRoadClass` 同时更新 `hkmoRoadMeshes`。
  - `buildRoadLegend()`：港澳视图且 `ROADS_HKMO_META` 存在时改用港澳 6 类元数据出图例，底部说明改为「港澳局部路网（z14 详细街道；本视图隐藏全国概览路网，放大可看支路 / 街巷）」；其他视图仍用 `ROADS_META`（4 类）。复选框 `checked` 改为反映 `roadClassOn[cls]` 实际状态。
  - 接口导出（`__app.layers.roads` 新增）：`hkmoPresent`、`hkmoLoading`、`hkmoMeta`、`hkmoSegments`、`hkmoActive()`、`loadHkmo(cb)`、`hkmoMeshes()`、`hkmoSamples(cls)`、`groups()`（`{roads: roadGroup.visible, hkmo: hkmoRoadGroup.visible}`）。
- **门禁**：`reports/check_n19_hkmo_roads.py` **40/40 PASS**（资产元数据、blob 逐段解码 64,303 段 / 158,990 点 / 等级计数一致 / 坐标越界 0、build 分片注入、产物 1.53 MB ≤ 8 MB、壳首屏不含该脚本、运行时接口、生成器配置）；`reports/n19_probe.mjs` **16/16 PASS**（ready 9,111 ms，console error 0）：
  - 首屏不加载 `roads_hkmo.js`、`__ROADS_HKMO_URL=data/roads_hkmo.js?v=7190b850`、`__ROADS_HKMO_META` 6 类 / 64,303 段 / 158,990 点 / 两区 6 类计数齐全、首屏图例仍全国 4 类；
  - 香港视图按需加载后 6 类网格可见（tris：`minor 68300 / motorway 13614 / secondary 34938 / primary 31604 / tertiary 26144 / trunk 14774`，合计 **189,374 = 2×(158,990−64,303)**）、`groups.roads=false / groups.hkmo=true`、图例切 6 类且含「港澳局部路网」、各等级样本点落在香港 bbox；
  - 澳门视图复用分片启用、样本覆盖 5 个等级（`motorway` 在澳仅 62 段，按每 97 段取中点的抽样未落到澳门，已改用 `meta.areas` 断言两区 6 类计数齐全）；
  - 台湾视图 hkmo 关闭并回退全国概览路网（`groups.roads=true / hkmo=false`）、图例恢复全国 4 类；香港视图公路开关可关闭/恢复 hkmo 路网。
  - 截图 `reports/n19_hongkong_roads.png`、`reports/n19_macao_roads.png`（肉眼看香港九龙/港岛、澳门半岛/氹仔路网已从「几条干道」变为完整街道网，图例 6 类）。
- **过程中修掉的 bug**：`setRoad(false)` 最初只切 `roadGroup.visible`，港澳视图关公路后 `hkmoRoadGroup.visible` 仍为 true（网格由 tick 隐藏，但分组标记未变）；已在 `setRoad` 同步切换，探针 16/16。

## 3. 验收证据（2026-12-22 定稿后干净全量回归）

- **浏览器探针 19/19 全绿**（日志 `build/logs/final_n18/*.log`，汇总 `build/logs/final_n18/summary.txt`，全部 EXIT=0）：
  - `n0_probe` TOTAL=31 FAIL=0；`n1_probe` 29/29；`n1_regress` 20/20；`n2_probe` 33/33；`n3_probe` 40/40；`n4_probe` 22/22；`n6_probe` 27/27；`n7_probe` 31/31；`n8_probe` 12/12；`n9_probe` 14/14；`n10_probe` 18/18；`n11_probe` 12/12；`n12_probe` 9/9；`n13_probe` 9/9；`n14_probe` 9/9；`n16_probe` 9/9；`n17_probe` 11/11；**`n18_probe` 12/12（ready 8,403 ms）**；**`n19_probe` 16/16（ready 9,111 ms）**。
- **数据门禁 9/9 全绿**（日志 `build/logs/final_n18/gates.txt` 与同名 `.log`，全部 EXIT=0）：`check_n10_roads`、`check_n11_rail`、`check_n12_road_labels`、`check_n13_rail_hsr`、`check_n14_rail_labels` 19/19、`check_n15_dense` 17/17、`check_n17_detail` 31/31、**`check_n18_tw_detail` 25/25**、**`check_n19_hkmo_roads` 40/40**。
- **产物体积**：`dist/cn/index.html` 860,471 B（0.86 MB）、`dist/cn/data/` 12 文件合计 **22,787,992 B（约 22.79 MB）**，首屏 8 个脚本合计 **9,768,712 B（约 9.77 MB）**，最大单层仍 `roads_low.js` 6.81 MB（≤8 MB），首屏 ≤30 MB，均达标；`roads_hkmo.js` 1.53 MB 仅港澳视图懒加载。
- **未做**：真机 GPU 帧率未重测（新增台湾 detail 2048×2845 纹理 + 港澳 189,374 三角面详细路网）；`dist/sh` / `dist/henan` 未重打包；目录页 `dist/index.html` / `dist/regions.json` 未登记 `cn`；**未 commit / push / deploy / 线上验收**（本轮无授权）。`reports/online_verify.mjs` **尚未更新**：其现有断言写死 `detailsCodes.length === 2`，部署 N18 后线上会变 3 区，下一棒部署前必须先改（见 §6）。

## 4. 数据权属与局限

- N18：台湾局部底图来自 OpenFreeMap z11 矢量瓦片（© OSM contributors, ODbL），只渲染 `landcover/landuse/park/water/waterway`，**无道路、无文字**（道路仍由矢量路网提供；台湾路网仍是全国 z6/z7/z9 概览级，本轮未做台湾详细路网）；bbox 含台湾本岛、澎湖与周边小岛，bbox 外仍用全国底图；分辨率 2048×2845 约覆盖屏幕默认视图 3.8× 密度，推近超过约 4× 会再次变糊。
- N19：港澳详细路网来自 OpenFreeMap z14 `transportation` 层（© OSM contributors, ODbL），只取 6 类机动车道（不含步道/台阶/服务道/施工中道路/轮渡/轨道/公交专用道）；线段按瓦片裁剪、跨瓦片道路会拆成多段；**港澳尚无详细路名标注**（`road_labels.json` 仍是全国 z6 高速 / z8 国道，`check_n12_road_labels` 显示省级覆盖 33/35，香港/澳门为 0，属下一层候选）；`tertiary/minor` 是仅港澳详细路网使用的新样式类，全国路网资产与图例不变。
- 港澳视图内全国概览路网被隐藏、改显示详细路网；全国视图与其他省份视图仍只加载并显示全国概览路网，不拉取 `roads_hkmo.js`。

## 5. 提交白名单（**本轮尚未提交**；后续授权后只 `git add` 以下文件，禁止 `git add -A`）

**新增（`??`）**：
- `build_cn/make_cn_hkmo_roads.py`（8,617 B，`67ed4240`）
- `regions/cn/assets/tw_detail.json`（512,897 B，`2d062d73`）
- `regions/cn/assets/roads_hkmo.json`（1,534,712 B，`e98af85f`）
- `dist/cn/data/roads_hkmo.js`（1,534,735 B，`88028ba4`）
- `docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`（本文件）

**修改（`M`）**：
- `build_cn/fetch_hkmo_detail_tiles.py`（4,156 B，`05dc4580`；新增 tw z11 区域与按区域 z）
- `build_cn/make_cn_hk_detail.py`（6,682 B，`c706b154`；台湾 z11 + 墨卡托 y 修正 + 区域筛选）
- `regions/cn/assets/hk_detail.json`（201,408 B，`20bc16c1`；墨卡托 y 重生成）
- `regions/cn/assets/mo_detail.json`（68,131 B，`3e42b014`；墨卡托 y 重生成）
- `shared/app.js`（197,621 B，`b1d62aa6`；N18 details.set + N19 港澳详细路网全部运行时改动）
- `shared/build.py`（21,892 B，`1667b648`；`__DETAILS.taiwan` + `__ROADS_HKMO` 分片/META/URL 注入）
- `dist/cn/index.html`（860,471 B，`504b48bf`）
- `dist/cn/data/base.js`（3,680,232 B，`f988c831`；含三区 `__DETAILS`）
- `docs/plan-national-map-2026-12-20.md`（§6/§9/§10 加 N18–N19）
- `docs/naming-convention.md`（N18–N19 条目）

**禁止纳入**：`reports/**`（含全部 check/probe 脚本、JSON、截图、日志）、`build/logs/**`、`build/verify/**`（含本轮 `station_*.png` 变动）、`build/smoke/**`、`build_cn/cache/**`（z14 港澳 700 块 + z11 台湾 391 块瓦片，不入库）、`build_hn/**`、`.workbuddy-ai/`、`regions/cn/assets/railways.json`（N11 回退资产，零改动）、`dist/cn/data/` 其余未变动分片。

**注意**：提交前逐一核对上述文件大小与 sha256[:8]；文档（本 handoff、plan、naming）哈希在本轮文档写入后会变化，以 `git status` 与实际文件为准；若 `shared/app.js` / `shared/build.py` / 产物哈希与本文不符，先查是否有他人改动再 add。

## 6. 下一棒建议

1. **提交 / 推送 / 部署 / 线上验收（需当轮用户授权）**：按 §5 白名单显式 `git add`（禁止 `git add -A`），提交后推送（`git push` 可能遇 `schannel` 握手错误，重试一次通常成功）。部署前先更新线上验收脚本：
   - `reports/online_verify.mjs`：`detailsCodes` 断言改为 3 区（含 `taiwan`）；新增 `__ROADS_HKMO_URL` 带 `?v=`、首屏不加载 `roads_hkmo.js`、`__ROADS_HKMO_META` 6 类 / 64,303 段、线上切香港视图后 `hkmoActive()===true` 且 `groups.hkmo===true / roads===false`、台湾视图 `tex=[2048,2845]` 等断言。
   - `reports/online_cn_check.py`：本地/线上比对清单加入 `data/roads_hkmo.js`、`data/base.js`（cb 换新值），确认 `base.js` 含 `__DETAILS` 三区。
   - 用 `build/deploy_aiec.py --region cn` 部署（本次 `dist/cn/**` 共 **13 文件**：index.html + 12 个 data 分片，新增 `roads_hkmo.js`），回读哈希后跑 `online_verify.mjs`。
2. **线上验收脚本不入库**：`online_verify.mjs` / `online_cn_check.py` 改动只在本地，不影响 §5 白名单。
3. **下一层候选**：① **港澳路名标注**（用已缓存 z14 瓦片 `transportation_name` 层生成 `hkmo` 路名，补足 `road_labels.json` 港澳 0 覆盖，可与 `roads_hkmo` 同视图启用）；② 台湾详细矢量路网（当前台湾仍只有全国 z6/z7/z9 概览路网，可仿 N19 做 z11/z12 分片）；③ 目录页登记 `cn`；④ 真机 GPU 帧率复测（台湾 detail 纹理 + 港澳详细路网）。
4. **不要在回归期间重建 `dist`**：探针读 `dist/cn/index.html`，中途重建会让不同探针对应不同产物。

## 7. 本轮工具坑与决策（避免重踩）

- **台湾底图 zoom 选择**：z14 覆盖台湾需 16,800 块瓦片，不现实；z11 391 块且原生分辨率细于 2048 px 输出，已足够。下轮若要提高台湾分辨率到 4096 px 宽，需同步升级到 z12（1,485 块）并注意 `base.js` 体积与 GPU 纹理上限（2048×2845 当前约 23 MB 显存）。
- **墨卡托 y 口径**：`make_cn_hk_detail.py` 旧版 `ll2pixel` 用线性纬度；运行时 UV 是墨卡托，台湾 3.5° 纬度跨度会产生数像素偏移。N18 已统一为 `mercY` 线性插值并重生成港澳资产；后续任何改底图投影的改动都要与 `latToV`/`lonToU` 对齐。
- **新增 detail 区域会打破旧断言**：`n17_probe` 原先断言 `codes.length===2` 且把 `taiwan` 当作「无 detail」验证关闭；`check_n17_detail` 断言 `__DETAILS` 恰好两区；`online_verify.mjs` 同样写死 2 区。加第三区后必须放宽旧门禁（本轮已改 n17 两个，online 留待部署前改）。
- **港澳路网 LOD 陷阱**：全国公路 `roadLodFade` 按 `viewDist/760` 缩放，香港视图 `dist=120` 时 `secondary` 淡入阈值只有约 52，默认视角根本看不到县道；因此港澳详细路网不能复用 `roadMeshes`/LOD，必须独立分组 + 无 LOD + 视图联动隐藏全国概览路网。
- **图例重建时机**：`ensureRoads` 完成时会调用 `buildRoadLegend()`；若它不判断 `state.hkmoDetail`，会在全国路网后加载完成时把港澳 6 类图例覆盖回 4 类。当前 `buildRoadLegend()` 内部按 `state.hkmoDetail && ROADS_HKMO_META` 选元数据，可避免竞态。
- **开关同步**：`setRoad()` 必须同步 `hkmoRoadGroup.visible`，不能只依赖 `tick()`（headless 低帧率下 300 ms 内可能还没跑到下一帧）。
- **抽样断言的局限**：`roadRibbonGeometry` 每 97 段取中点做样本，澳门 `motorway` 只有 62 段，样本可能全在香港；区域完整性应断言 `meta.areas` 的分区计数，不要依赖抽样点。
- **瓦片完整性**：`make_cn_hk_detail.py` 对缺失瓦片是静默跳过（现改为打印 `missing tiles` 并警告）；`make_cn_hkmo_roads.py` 缺瓦片直接失败。补瓦片统一跑 `build_cn/fetch_hkmo_detail_tiles.py`（`hk`/`mo`/`tw` 可单独指定）。
- **全量探针耗时**：本轮顺序跑 19 个 Edge 探针约 13 分钟（每枚约 40–60 s），属正常；`build/logs/final_n18/` 留存全部日志。

## 8. 接力提示

下一会话请先读（完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`（本文件）、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`。本文件顶部「一句话接力 prompt」可直接复制使用。N18–N19 已完成代码、数据、门禁、全量回归与视觉验证，**尚未 commit / push / deploy / 线上验收**；后续任何提交仍需当轮用户授权，且只 `git add` §5 白名单文件。
