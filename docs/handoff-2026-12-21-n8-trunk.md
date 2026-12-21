# N8 国道（全国概览路网第二等级）交接文档 — 2026-12-21

> 自包含交接。仓库根：`F:\soft\00selfmade\Flux_3Dtripmap`。
> 本轮**未 commit / 未 push / 未部署**（等待用户授权；提交只允许 `git add` 白名单文件，禁止 `git add -A`）。

## 1. 背景与目标

- 依据：`docs/plan-national-map-2026-12-20.md` §4.1 N8（国道资产 `roads_trunk.json`）、§9/§10；`docs/handoff-2026-12-21-n7-overview.md` §5/§7/§10/§11/§12；`docs/naming-convention.md`。
- N7 已完成：全国高速路网（`roads_motorway.json`，13,540 段 / 77,769 点 / tol 0.004°），构建期生成 `dist/cn/data/roads.js` 单分片懒加载（`window.__ROADS_URL='data/roads.js?v=<sha8>'`），图例/开关/LOD/探针已就位。
- 本轮 N8 目标：新增全国国道概览资产 `regions/cn/assets/roads_trunk.json`（OpenFreeMap MVT z6，`class=trunk`），构建时与高速合并进同一个 `roads` 对象与同一个 `roads.js`（不新增首屏负载、不新增第二个懒加载分片），运行时复用既有 `buildRoads` / 图例 / 样式 / 勾选开关，并把公路分级 LOD 从「单省固定阈值」推广到「全国各视图默认距离自适应」；补数据校验与无头门禁探针，更新文档。

## 2. 本轮改动（已验证落盘）

### 2.1 新增生成器 `build_cn/make_cn_roads_trunk.py`（8,578 B，新文件）
- 复制 N7 `build_cn/make_cn_roads_motorway.py` 的数据链路：OpenFreeMap 瓦片缓存 `build_cn/cache/mvt6/{z}_{x}_{y}.pbf`（144 块，z=6，x=45..56，y=20..31；本次全程 `--offline`），`tile_roads` 只取 `class == "trunk"`，`Q=10000`，`ROAD_CLASSES=["trunk"]`，`ROAD_LABEL={"trunk":"国道"}`，输出 `regions/cn/assets/roads_trunk.json`（格式与 `roads_motorway.json` 完全一致：`meta/source/classes/labels/quant/tol/segments/points/counts + bbox + base64 data`，段头 `<HHii` + 差分 `<hh`）。
- 扫描结果（生成器实测日志）：在首个容差 `0.004°` 即满足预算（`POINT_BUDGET=400000`），**20,706 段 / 189,044 顶点 / blob 0.92 MB / JSON 1,229,393 B**，未进入后续容差档（`TOL_STEPS=[0.004,0.006,0.008,0.010,0.016]` 仅作后备）。
- 资产：`regions/cn/assets/roads_trunk.json` = **1,229,393 B**，sha256 前 8 位 `ec6888df`；`meta.classes=["trunk"]`、`meta.counts={"trunk":20706}`、`meta.segments=20706`、`meta.points=189044`、`meta.tol=0.004`、`bbox=[73.5,3.82,135.1,53.56]`。

### 2.2 构建合并 `shared/build.py`
- 新增 `_merge_roads(objs)`：解析各资产 base64 blob 的段头 `<HHii`，按 `classes` 顺序重映射 class index（motorway=0、trunk=1），段体字节原样拼接；汇总 `labels/counts/segments/points`，`tol` 取最小值，`source` 拼接，保留首个资产 `bbox`。`import struct` 已加入。
- 读取逻辑：单省仍优先 `assets/roads.json`；national 且无 `roads.json` 时读取 `roads_motorway.json` + `roads_trunk.json` 交给 `_merge_roads`（同时清理了 N7 遗留的重复 `roads_motorway.json` 回退块）。
- 合并结果（构建产物与探针双重回读）：`classes=["motorway","trunk"]`、`labels={"motorway":"高速","trunk":"国道"}`、`counts={"motorway":13540,"trunk":20706}`、`segments=34246`、`points=266813`、`tol=0.004`。
- 产物回读：
  - `dist/cn/data/roads.js` = **1,788,749 B**，sha256 前 8 位 `6c6f3d83`（URL 版本参数 `?v=2d160117` 为内容 sha256 前缀，与文件 sha256 前缀不同属正常：`_vq` 对整段 JS 文本取 sha256）。
  - `dist/cn/index.html` = **831,672 B**，sha256 前 8 位 `1d3ba78f`；内嵌 `window.__ROADS_URL='data/roads.js?v=2d160117';`。
  - `dist/cn/data/` 共 7 文件 **10,563,783 B**：base.js 2,897,743 / elev.js 400,477 / ranges.js 14,915 / region.js 350,690 / roads.js 1,788,749 / spots.js 5,102,022 / waterlabels.js 9,187。
  - 预算：壳 0.83 MB ≤ 2 MB；最大单层 spots.js 5.10 MB ≤ 8 MB；roads.js 1.79 MB ≤ 8 MB；`dist/cn/` 10.56 MB ≤ 80 MB；首屏不含 roads.js（≤30 MB 达标）。

### 2.3 运行时 `shared/app.js`（保留 UTF-8 BOM + LF）
- `applyView()` 在读取 `v.view` 后写入 `state.viewDist = NATIONAL ? (vw.dist || 0) : 0;`（记录当前视图默认相机距离）。
- `roadLodFade(cls, dist)` 改为全国模式按 `k = state.viewDist / 760` 等比缩放 `ROAD_LOD[cls]` 的 `far/near`：`clamp((L.far*k - dist) / ((L.far - L.near)*k), 0, 1)`；单省模式（`NATIONAL=false`）`k=1` 与原阈值完全一致；`roadLodOn=false` 或 `motorway`（`null`）仍恒为 1。
- 语义：全国任意视图中，默认视角只画高速，推近到约默认距离的 86.8% 开始淡入该等级、76.3% 完全显示（例如河南默认 dist=870 ⇒ trunk far=755.5 / near=664.0，实测 dist=720 时 fade=0.388；dist=620 时 fade=1）。
- 其余（`ROAD_STYLE.trunk` 橙色单线 `#ff9f1c` w=1.45、图例 `buildRoadLegend` 按 `ROADS.meta.classes.slice().reverse()` 渲染、`setRoadClass` 勾选状态 × LOD 合成）沿用 N7 既有实现，未改。`window.__app.layers.roads` 既有出口（`present/segments/points/tol/meshes()/setClass/fade/lodOn/lodTable`）全部可用。

## 3. 门禁与实测结果

| 门禁 | 结果 | 说明 |
|---|---|---|
| `python -X utf8 reports\check_n8_roads.py`（新） | **PASS 5/5** | 解码 `roads_trunk.json`：体积 1.23 MB、segments/points/counts/classes 与 meta 一致；5 条国道抽样点最近距最大：G107 0.030°、G318 0.103°、G312 0.041°、G320 0.062°、G204 0.041°（阈值 ≤0.12°） |
| `node reports\n8_probe.mjs`（新） | **12/12 PASS**，首屏 `__READY=6002 ms` | 首屏未加载 roads.js（脚本标签 0 + URL 带 `?v=2d160117`）；进入河南懒加载 present + 脚本标签 1；合并元数据 34246 段 / 266813 点 / tol 0.004；motorway tris=128458、trunk tris=336676（两类均 >0）；图例两行「国道 20706 段」「高速 13540 段」；LOD 870→trunk fade 0 且 mesh 不可见、720→0.388、620→1 且可见；`setClass('trunk',false)`→fade 0/不可见，重新勾选→fade 1/可见；console error=0 |
| `node reports\n7_probe.mjs`（回归） | **31/31 PASS**，`__READY=5901 ms` | N7 全部行为未被破坏 |
| `node reports\n0_probe.mjs`（回归） | **TOTAL=31 FAIL=0** | 深链/遮罩/哈希等基础门禁 |
| 旧门禁回归 n6/n4/n3/n2/n1/n1_regress | **全部 PASS**（27/22/40/33/29/20） | 明细见 §3.1 |

- 日志：`build/logs/n8_check_roads.log`、`build/logs/n8_probe.log`、`build/logs/n7_probe_regress.log`、`build/logs/0_probe_n8.log`；探针 JSON：`reports/n8_probe.json`、`reports/n7_probe.json`；截图：`reports/n8_henan_roads.png`。
- 备注：`n8_probe` 首次 11/12 失败仅因探针读取不存在的 `#roadLegend` 元素（图例宿主是 `#roadCls`，N7 的 `n7_probe` 同字段也一直为空但未断言）；修正探针选择器后 12/12，运行时无改动。

### 3.1 旧门禁回归（2026-12-21 重跑，全部通过）

本轮改动 `shared/app.js`（LOD 全国化）与 `shared/build.py`（合并）后，在 `dist/cn` 上重跑旧门禁，修正后的 roads.js / index.html 未被破坏：

| 门禁 | 结果 | 关键读数 |
|---|---|---|
| `node reports\n6_probe.mjs` | **27/27 PASS** | `__READY=6909 ms`，全景按钮缓动收敛到 all 视图（104.299/31.951/5304） |
| `node reports\n4_probe.mjs` | **22/22 PASS** | `__READY=6889 ms`，深链过滤=333、遮罩开启 |
| `node reports\n3_probe.mjs` | **40/40 PASS** | 水系标签开关/恢复 5/5 可见、console error=0 |
| `node reports\n2_probe.mjs` | **33/33 PASS** | 山名图层开关/恢复 5/5 可见、`peaks.labels` 字段正常 |
| `node reports\n1_probe.mjs` | **29/29 PASS** | 深链视图过滤=337、遮罩开启、裸 `#henan` 可用 |
| `node reports\n1_regress.mjs` | **20/20 PASS** | henan 视图 245 站、旧深链 `#hn-189` 选中、console error=0 |

- 日志：`build/logs/n8_regress_n6_probe.log`、`n8_regress_n4_probe.log`、`n8_regress_n3_probe.log`、`n8_regress_n2_probe.log`、`n8_regress_n1_probe.log`、`n8_regress_n1_regress.log`（全部 EXIT=0）。
- 备注：`n0_probe` 日志另存 `build/logs/n0_probe_n8.log`（`TOTAL=31 FAIL=0`）；`check_n8_roads` 末行 `RESULT: PASS (5/5 干线抽样点全部贴近路网)`。

## 4. 关键设计与依据

1. **资产分等级、构建期合并**：资产保持 `roads_motorway.json` / `roads_trunk.json` 分文件（符合 plan §4.1 与后续 N9 省道扩展），构建期合并成单一 `roads` 对象仍只产出一个懒加载 `roads.js`，避免首屏多一个脚本与额外加载态；运行时 `buildRoads`/图例/样式/开关按 `meta.classes` 自动支持多等级，无需为新等级写分支。
2. **LOD 全国化**：N7 的 `trunk {far:660,near:580}` 原按单省全景 ~760 标定；全国 35 个视图默认 dist 跨 120–5304（河南 870、新疆 2907、all 5304），固定阈值会导致多数视图全景误画或永远不显示。按 `viewDist/760` 等比缩放可保持与单省一致的「默认只画高速、推近约 15% 淡入」体验，且单省 k=1 完全兼容。`viewDist` 取视图配置默认值而非当前相机，拖动缩放不会改变阈值基准。
3. **数据口径**：沿用 N7 的 OpenFreeMap（OpenMapTiles）z6 缓存，只取 `class='trunk'`（OSM 中国口径 trunk≈国道、motorway≈高速、primary≈省道/主干道），不混入 motorway 重复线。G312 武威以西在 OSM 中部分路段标为 motorway/primary，抽样点选在敦煌/嘉峪关等 trunk 连续段（最近距 ≤0.041°）。

## 5. 提交白名单（待用户授权；只 `git add` 这些文件）

N7 基础上 N8 追加：
- `shared/app.js`
- `shared/build.py`
- `shared/index_template.html`（本轮未改，若 N7 已含在上一提交则可以不列）
- `dist/cn/index.html`
- `dist/cn/data/*.js`（本轮实际变化：`roads.js`；`index.html` 因 `?v=` 变化）
- `regions/cn/assets/roads_trunk.json`（新）
- `regions/cn/assets/roads_motorway.json`（本轮未改，N7 若已提交可不列）
- `build_cn/make_cn_roads_trunk.py`（新）
- `build_cn/make_cn_roads_motorway.py`（本轮未改）
- `docs/handoff-2026-12-21-n7-overview.md`（如需补 N7 部署回执）
- `docs/handoff-2026-12-21-n8-trunk.md`（新，本文件）
- `docs/plan-national-map-2026-12-20.md`

`git status` 当前白名单内变动：`M dist/cn/data/roads.js`、`M dist/cn/index.html`、`M shared/app.js`、`M shared/build.py`、`?? build_cn/make_cn_roads_trunk.py`、`?? regions/cn/assets/roads_trunk.json`，加上本 handoff 与 plan 修改。
**禁止纳入**：`build/verify/*`、`build/logs/*`、`build_cn/cache/**`、`build_hn/**`、`reports/**`（探针输出/截图/日志均不入库）、`build/smoke/*`。

## 6. 下一棒建议：N9 省道（primary）

1. 复制 `build_cn/make_cn_roads_trunk.py` → `make_cn_roads_primary.py`：`ROAD_CLASSES=["primary"]`、`ROAD_LABEL={"primary":"省道"}`、`if cls != "primary"` 过滤、输出 `regions/cn/assets/roads_primary.json`、`cnt={"primary":len(roads)}`。注意先跑 `--offline` 看规模：primary 要素预计明显多于 trunk（可能数百万点），必要时 `POINT_BUDGET` 与 `TOL_STEPS` 放大（如上限 `[0.004,0.006,0.008,0.010,0.016,0.024]`），目标合并后 `roads.js ≤ 8 MB` 且首屏 `__READY ≤ 20 s`。
2. `shared/build.py` 的 `parts` 列表追加 `roads_primary.json`；`_merge_roads` 已通用，无需改。
3. 运行时无需改样式/LOD 结构：`ROAD_STYLE.primary`（`#ffe066`, w=1.1）与 `ROAD_LOD.primary={far:470,near:400}` 已存在，且会被 `k=viewDist/760` 缩放；图例自动多出第三行「省道 N 段」。`buildRoads` 会增加第三类 mesh，注意实测河南/全国推近性能。
4. 新增 `reports/check_n9_roads.py`（仿 `check_n8_roads.py`，抽样 G107 以外的省道如 S102 等）与 `reports/n9_probe.mjs`（仿 `n8_probe.mjs`，断言图例 3 行、primary 网格 tris>0、LOD 切换），并回归 n8/n7/n0 与旧门禁。
5. 更新 plan §9/§10 与 handoff。

## 7. 未验证 / 已知项

- **未 commit / 未 push / 未部署**：线上仍为 N7 版（`https://www.aiec.fun/tripmap/cn/index.html`）；`dist/cn/` 本轮产物未上传。部署需用户当轮授权。
- **单省构建未重跑**：`shared/build.py` 改动只在 `roads.json` 缺失且 `national` 时触发；单省 `roads.json` 路径与 `NATIONAL=false` 时 `roadLodFade k=1` 均保持原行为（推断，未实测单省站点构建）。
- **真机观感/FPS 未复核**：本轮只跑无头 Edge + SwiftShader 功能门禁（N8 探针未断言帧率）；河南视图将多出 336,676 个 trunk 三角形的绘制，真实 RTX 机器推近国道后的帧率与标签遮挡需目视/真机确认。
- **数据覆盖以 OSM 为准**：仅 `trunk`；未把被标成 `primary`/`motorway` 的国道段并入，跨省国道线可能有个别间断（G318 西藏段抽样点最近距 0.103°，仍在阈值内）。
- 图例底部提示仍沿用 N7 文案「默认只画高速；放大后依次显示国道 / 省道 / 县道」（当前实际只有高速/国道两层，文案为后续等级预留）。

## 8. 本轮工具坑（避免重踩）

- PowerShell 下多行 python 脚本用 `@"..."@` / `@'...'@` here-string 传给 `python -X utf8 -c`；不要用 `2>$null`。
- Python 列表推导式内不要用 `:=` 给与内层 `for` 循环同名变量（会报 `SyntaxError: comprehension inner loop cannot rebind assignment expression target`）；用普通 for 循环累加。
- `shared/app.js` 是 UTF-8 BOM + LF：用 Python `io.open(..., encoding='utf-8', newline='')` 手拆/回写 `\ufeff`（或 `utf-8-sig` 读 + 手动补 BOM），否则 BOM 丢失或换行被改。
- 探测图例文本读 `#roadCls`（模板里没有 `#roadLegend` 节点）；`__app.applyView('henan', {instant:true})` 可直接到位（平滑流程由 n7_probe 覆盖）。
- 无头探针异步帧用 `requestAnimationFrame` 双帧等待 LOD 更新；直接改 `state.cur.dist` / `state.cam.dist` 同步两者即可生效。
- 生成器跑 `--offline` 秒级完成（144 瓦片全缓存）；z6 瓦片统计/根因分析注意用 `build.mvt.decode_tile`，模块属性是 `decode_tile` 而非 `decode_layer`。

## 9. 数据回读清单（盘上实测，2026-12-21）

| 路径 | 字节 | sha256[:8] | 备注 |
|---|---|---|---|
| `regions/cn/assets/roads_trunk.json` | 1,229,393 | `ec6888df` | 20,706 段 / 189,044 点 / tol 0.004 |
| `regions/cn/assets/roads_motorway.json` | 559,500 | `50266010` | 13,540 段 / 77,769 点 / tol 0.004（未变） |
| `dist/cn/data/roads.js` | 1,788,749 | `6c6f3d83` | 合并 34,246 段 / 266,813 点；URL `?v=2d160117` |
| `dist/cn/index.html` | 831,672 | `1d3ba78f` | 壳 + `__ROADS_URL` |
| `dist/cn/data/` 合计 | 10,563,783 | — | 7 文件（见 §2.2） |
| `docs/plan-national-map-2026-12-20.md` | 见落盘 | — | 已追加 N8 |
| git HEAD | `0e571fa` | — | 本轮未产生提交 |

## 10. 接力提示

下一会话请先读：`docs/handoff-2026-12-21-n8-trunk.md`（本文件）、`docs/plan-national-map-2026-12-20.md`、`docs/naming-convention.md`；确认是否已获 commit/push/部署授权（未授权不得提交或部署；提交只 `git add` §5 白名单文件），未获授权则按 §6 推进 N9 省道。
