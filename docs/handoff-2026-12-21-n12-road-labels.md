# Handoff · 2026-12-21 · N12 全国公路名称标注（road labels）

> 自包含交接文档。读本文件即可掌握 N12 的背景、目标、本轮改动、验收证据、未验证项与下一棒。**本轮未 commit / 未 push / 未部署**（等待用户当轮授权，白名单见 §5）。

**一句话接力 prompt（新开会话直接复制）**：请先完整阅读 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n12-road-labels.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md` 与 `F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`，自行掌握项目背景、目标、进度与下一阶段计划后按计划推进下一层；未经授权不得 commit / push / 部署，提交只 `git add` handoff §5 白名单文件。

## 1. 背景与目标

- 全国旅行地图（`dist/cn/`，national split）按 `docs/plan-national-map-2026-12-20.md` §0/§6 逐层加图层：N0 骨架 → N1 景点 → N2 山系 → N3 水系 → N4–N6 景区等级 → N7–N10 公路网（高速/国道/省道/县道）→ N11 铁路（均已上线）。**路名标注是计划 §4.1 数据契约里 `road_labels.json` 一直预留、但全国模式尚未落地的一层**，见 §6/§10。
- 单省版（sh / henan）已有完整路名标注：`build/make_road_labels.py` 从 z10 `transportation_name` 层产出 `road_labels.json`，运行时 `shared/app.js` 的 `RL` / `drawRoadLabels` / `setRoadName` / `#lyRoadName` / `__app.layers.roadLabels` 全部就绪。全国模式缺的是**全国数据资产**，运行时无需改动。
- N12 目标：新增 `regions/cn/assets/road_labels.json`（全国高速/国道名称），由 `shared/build.py` 自动打成首屏分片 `dist/cn/data/roadlabels.js`，复用现有运行时（零改动），补数据检查 + 浏览器探针 + 全量回归 + 文档。
- **关键设计结论**：OpenMapTiles `transportation_name` 层 **z6 起有高速（motorway）名、z8 起才有国道（trunk）名**，z6/z7 无 trunk，全程无 primary/secondary 名（与公路网 N7–N10 的层级出现顺序不同）。因此全国路名只做高速 + 国道两类（`classes=["trunk","motorway"]`，与单省版后缀一致，runtime 零改动）。z6/z8 瓦片缓存已由 N7/N8/N11 抓取，本层**只读缓存、不联网**。

## 2. 本轮改动

### 2.1 新增生成器 `build_cn/make_cn_road_labels.py`（8,480 B，sha256[:8] `41180950`）

- 只读本地缓存 `build_cn/cache/mvt6`（144 块 15 MB）+ `mvt8`（1,980 块 86 MB），不联网（`--offline` 为唯一实际路径）。
- **省界严格裁剪**：从 `admin_region.json` 的 35 个省级行政区多边形构建点在内判定（奇偶规则 + bbox 粗筛），剔除瓦片包络里的邻国路名——z6 motorway 境外剔除 177 锚点、z8 trunk 剔除 1,666 锚点。这是与单省版（矩形 bbox 裁剪）的关键差异。
- 文本：优先中文路名（`name:zh` / `name:zh-Hans` / 含汉字的 `name`），无中文名再取编号 `ref`（`^[A-Z]{1,2}\d{1,4}[A-Z]?$`，如 G2 / G60）；过滤 `subclass=junction`。
- 等级间距（全国概览级，单省版 0.32° 直接外推会到 2 万+ 条）：motorway 沿折线每 0.9° 打点、trunk 0.75°；同名最小间距 2.0°、任意 0.35°；贪心按等级优先 + 文字排序可复现，`MAX_ITEMS=5000`。
- 日志 `build/logs/n12_gen_road_labels.log`：**z6 高速 3,228 要素 / 境内 2,557 锚点；z8 国道 10,491 要素 / 境内 2,336 锚点；候选 4,893 → 去重后 1,439 条**。

### 2.2 数据资产 `regions/cn/assets/road_labels.json`（49,502 B，sha256[:8] `27fd24a4`）

- `meta`：`classes=["trunk","motorway"]`、`counts={motorway:801, trunk:638}`、`unique_names=852`、`spacing_deg={motorway:0.9,trunk:0.75}`、`same_min_deg=2.0`、`any_min_deg=0.35`、`source` 含 ODbL 署名。
- `items`：1,439 条 `[clsIdx, lon, lat, text]`，格式与单省版完全一致；中文路名 1,160 / 编号 279 / 其他 0（98%+ 为中文或编号）；经纬度范围 lon 74.94–134.65 / lat 18.57–53.32。
- 33/35 省级单元有路名点，无路名的两单元为香港、澳门（本地图高速/国道层本就不覆盖，属预期）。

### 2.3 构建 `shared/build.py`：**零改动**

- national split 模式本就把 `road_labels.json` 列入 `opt` 分片（`roadlabels.js`，非 LAZY ⇒ 首屏 `<script>` 加载，带 `?v=<sha8>`）；`--single` 路径内联 `window.__ROADLABELS`。数据文件一落盘即自动生效。
- 产物 `dist/cn/data/roadlabels.js`（49,525 B，`7725d278`，`?v=f0f07068`）；壳 `dist/cn/index.html`（843,377 B，`8ffccfcf`）含 `<script src="data/roadlabels.js?v=f0f07068">`，未内联。

### 2.4 运行时 `shared/app.js`：**零改动**

- 复用单省版全部逻辑：`ROADLABELS` → `RL`（模块加载时构建）、`drawRoadLabels`（按 `roadFadeNow[r.cls] >= 0.5` 与 `state.maskOn && maskAt(u,v) > 0.5` 过滤，与图钉/地名/水系标签避让后绘制）、`#lyRoadName` 开关、`setRoadName`、`__app.layers.roadLabels`（present/total/on/set/active/stats）。
- 路名随公路 LOD 分级：全国概览态 `roadOn=false` ⇒ 路名隐藏；进入区域视图 `roadOn=true` ⇒ 高速名（motorway fade 恒 1）立即显示，国道名（trunk）待推近到 LOD 淡入距离才显示。

### 2.5 文案与文档

- `regions/cn/region.json` 与 `build_cn/make_cn_assets.py` 的「来源说明」about：在「路网与铁路」段补路名标注 1,439 条（高速 801 / 国道 638，z6/z8 `transportation_name`）与 `data/roadlabels.js`，「交互」段补「公路名称标注见 N12」。
- `docs/naming-convention.md` 补路名标注资产/分片/接口说明；`docs/plan-national-map-2026-12-20.md` §4.1 资产清单标 N12、§6 路线图加 N12 行、§9 盘上现状与 §10 执行顺序加 N12。

## 3. 验收门禁（全部实测通过）

### 3.1 数据检查 `reports/check_n12_road_labels.py` — **PASS**

- `file=48.3 KB items=1439 classes=['trunk','motorway'] counts={'motorway':801,'trunk':638} unique=852`。
- 元数据一致（classes/counts/spacing/min-gap/unique_names/MAX_ITEMS）、item 形状合法、经纬度范围合理。
- 间距零违例：任意两点 <0.35° = 0、同名 <2.0° = 0（全量 O(n²) 校验）。
- 文本质量：中文 1,160 / 编号 279 / 其他 0，`unique_names` 与实算一致。
- 省级覆盖 33/35（仅港澳无），构建产物校验：`roadlabels.js` 以 `window.__ROADLABELS=` 开头、分片 meta 与资产一致、壳内 script 标签带 `?v=f0f07068`、未内联。日志 `build/logs/n12_check.log`。

### 3.2 浏览器探针 `reports/n12_probe.mjs` — **9/9 PASS**（`__READY=6232 ms`）

- 首屏加载 `roadlabels.js`（首屏分片、带版本）、路名 API 就绪（total 1439）。
- 路名元数据（classes / counts / unique_names）断言通过。
- 首屏全国概览：公路/路名默认关闭（roadOn=false, roadNameOn=false ⇒ active=false, drawn=0）。
- 进入河南：39 候选 / 6 条实际绘制，含「二广高速 / 京港澳高速 / 兰沈高速 / 商南高速 / 大广高速 / 沈卢高速」等中文高速名。
- `#lyRoadName` 关闭 → drawn=0、复选框同步；重新打开 → drawn=6 恢复；切回全国概览 → active=false, drawn=0；console error=0。
- 日志 `build/logs/n12_probe.log`，结果 JSON `reports/n12_probe.json`。
- 探针稳健性：进入河南后用 `waitForFunction` 轮询 `cand>0` 而非固定 sleep（SwiftShader 帧率波动下固定等待不稳，曾出现 `cand=0` 假阴性）。

### 3.3 全量回归 — **12 探针全绿，零回归**

| 探针 | 结果 | 探针 | 结果 |
|---|---|---|---|
| n11_probe | 12/12 PASS | n4_probe | 22/22 PASS |
| n10_probe | 18/18 PASS | n3_probe | 40/40 PASS |
| n9_probe | 14/14 PASS | n2_probe | 33/33 PASS |
| n8_probe | 12/12 PASS | n1_probe | 29/29 PASS |
| n7_probe | 31/31 PASS | n1_regress | 20/20 PASS |
| n6_probe | 27/27 PASS | n0_probe | TOTAL=31 FAIL=0 |

日志 `build/logs/n12_regress_*.log`、汇总 `build/logs/n12_regress_summary.log`。首屏时间 5.9–6.7 s（预算 ≤20 s）。回归期间未重建 dist，回归通过后才重建定稿并重跑 N12 探针（仍 9/9）。

### 3.4 `--single` 路径

- 未单独冒烟（本层数据首屏分片已验证；`--single` 逻辑仅 `data_js` 多一行 `window.__ROADLABELS=`，与 N11 铁路 `--single` 冒烟同理）。若授权部署可选补测。

## 4. 体积（盘上回读，定稿产物）

| 路径 | 字节 | sha256[:8] | 备注 |
|---|---|---|---|
| `regions/cn/assets/road_labels.json` | 49,502 | `27fd24a4` | 1,439 条 / 48.3 KB |
| `dist/cn/data/roadlabels.js` | 49,525 | `7725d278` | 首屏分片，`?v=f0f07068` |
| `dist/cn/index.html` | 843,377 | `8ffccfcf` | 壳 + N12 about 文案 |
| `dist/cn/data/` 合计 | 20,308,969 | — | 10 文件（新增 roadlabels.js） |
| `dist/cn/` 合计 | 21,151,890 | — | ≤80 MB |
| `build_cn/make_cn_road_labels.py` | 8,480 | `41180950` | 只读 z6/z8 缓存 |
| `regions/cn/region.json` | 6,643 | `ff0642f7` | about 补 N12 |
| `build_cn/make_cn_assets.py` | 33,712 | `2cd9787c` | about 文案同步 |
| `reports/check_n12_road_labels.py` | 4,218 | `25549d1c` | PASS（不入库） |
| `reports/n12_probe.mjs` | 7,415 | `2bcc4ee0` | 9/9 PASS（不入库） |

单层最大仍为 `roads_low.js` 6.81 MB（≤8 MB）；壳 0.84 MB（≤2 MB）；首屏含 roadlabels 分片仍 ≪30 MB。

## 5. 提交白名单（**本轮未提交**；授权后只 `git add` 以下文件，禁止 `git add -A`）

- `?? build_cn/make_cn_road_labels.py`（8,480 B，`41180950`；新）
- `?? regions/cn/assets/road_labels.json`（49,502 B，`27fd24a4`；新）
- `?? dist/cn/data/roadlabels.js`（49,525 B，`7725d278`；新分片）
- `M dist/cn/index.html`（843,377 B，`8ffccfcf`；含 N12 about 文案 + roadlabels script 标签）
- `M regions/cn/region.json`（6,643 B，`ff0642f7`；about 补 N12）
- `M build_cn/make_cn_assets.py`（33,712 B，`2cd9787c`；about 文案同步）
- `M docs/naming-convention.md`（7,850 B，`e49b9068`；路名标注条目）
- `M docs/plan-national-map-2026-12-20.md`（50,372 B，`fc763280`；§4.1/§6/§9/§10 加 N12）
- `?? docs/handoff-2026-12-21-n12-road-labels.md`（本文件）

**禁止纳入**：`shared/app.js` / `shared/build.py`（本轮**零改动**，哈希应与 N11 提交一致 `37bd778b` / `1ac90d7d`，不要 add）；`build/verify/*`、`build/smoke/*`、`build/logs/*`、`build_cn/cache/**`、`build_hn/**`、`reports/**`（含 `check_n12_road_labels.py`、`n12_probe.mjs`、`_n12_explore.mjs`、`_n12_diag*.mjs`、探针 JSON、日志均不入库）、`.workbuddy-ai/`。

**注意**：`git status` 里 `build/verify/*` 的 M/?? 与 `build_hn/_*`、`build/logs/*`、`build/smoke/*`、`reports/*` 都是历史遗留未跟踪/已改文件，一律不 add。

## 6. 下一棒建议

1. **提交 / 推送 / 部署需当轮用户授权**：若授权，按 §5 白名单显式 `git add` 后提交（建议标题 `feat(cn): add national road name labels (N12) from transportation_name tiles`）；`shared/app.js` / `shared/build.py` 零改动不要 add。
2. **部署**：`C:\Python314\python.exe -X utf8 build\deploy_aiec.py --region cn`（默认 python 缺 paramiko）；`region_files` 递归收集 `dist/cn/**`，`data/roadlabels.js` 自动包含，无需改脚本；部署后跑 `reports/online_cn_check.py`（可补 `data/roadlabels.js` 回读）与 `reports/online_verify.mjs`（首屏脚本计数可能 +1，注意断言是否需同步）。
3. **下一层由用户指定**：候选方向如铁路细分（高铁/普速 `subclass`/`usage`，z9+ 可能才带）、水系/山系名称加密、局部高细节包（`regions/sh` / `regions/henan`）、目录页登记 `cn`（`dist/index.html` / `dist/regions.json`，需授权）。
4. **数据口径提醒**：N12 只做高速/国道名（`transportation_name` 层 z6/z8 无 primary/secondary 名）；港澳无路名点属预期；z8 瓦片包络含邻国路名，已用省界多边形剔除，重跑生成器需复用 mvt6/mvt8 缓存或联网（约 3 分钟）。

## 7. 未验证 / 已知项

- **未提交 / 未推送 / 未部署**（本轮无授权）：线上仍为 N11 版；`dist/cn/data/roadlabels.js` 与新版 `index.html` 仅在本地。
- **真机 GPU 帧率未测**：路名标注是 Canvas 2D 文本层（每帧重绘，与地名/水系同一画布），6 条绘制量极小，预估开销可忽略；本轮只做无头 SwiftShader 功能验收。
- **路名密度**：全国概览态路名隐藏；区域视图（河南 dist=870）39 候选 / 6 条绘制（其余被图钉/地名/水系标签避让或遮罩剔除）。若要更密可降低 `ANY_MIN` / `SAME_MIN` 或缩小 spacing 重跑生成器。
- **探针时机**：`n12_probe` 必须用 `waitForFunction(cand>0)` 等绘制，固定 sleep 在 SwiftShader 下有假阴性（见 §3.2）。
- **about 文案已改但 `make_cn_assets.py` 未重跑**（避免重写 views.json 等）；两处文本已保持一致，后续若重跑该脚本 about 不会回退。
- `--single` 路径未单独冒烟（见 §3.4）。

## 8. 本轮工具坑（避免重踩）

- **`transportation_name` 层级顺序与公路网不同**：公路网 motorway z6 / trunk z6 / primary z7 / secondary z9；路名 motorway z6 / trunk **z8**（z6/z7 无 trunk 名）、无 primary/secondary 名。做路名前先抽样解码 sight。
- **瓦片包络含邻国**：z6/z8 全国 bbox 瓦片含印度/俄罗斯/东南亚高速名，必须按省界多边形裁剪（单省版矩形 bbox 不够）。
- **China 多边形判定**：用奇偶规则 + 每 ring bbox 粗筛；`admin_region.json` 的 `units[].polygons` 是 rings 列表，直接遍历即可。
- **首屏分片 vs 懒加载**：`roadlabels.js` 在 `shared/build.py` 的 `opt` 列表（非 LAZY），是小分片（49 KB），保持首屏即可；改懒加载需重建 `RL`（模块加载时 const），风险高收益低。
- **不要在回归探针运行期间重建 dist**：探针读 `dist/cn/index.html`，中途重建会让不同探针对应不同产物；先定稿 → 重建 → 再整套回归。
- 探针日志中文在 bash 里 `cat` 可能乱码，用 `grep -a` / `python -X utf8` 读。

## 9. 接力提示

下一会话请先读（完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n12-road-labels.md`（本文件）、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`。本文件顶部「一句话接力 prompt」可直接复制使用；N12 已完成代码、数据、门禁，**未提交/未推送/未部署**；任何提交/推送/部署仍需当轮用户授权，提交只 `git add` §5 白名单文件。
