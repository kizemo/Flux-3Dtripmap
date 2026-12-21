# Handoff · 2026-12-21 · N13 全国铁路高铁/普速细分（rail HSR）

> 自包含交接文档。读本文件即可掌握 N13 的背景、数据源结论、本轮改动、验收证据、未验证项与下一棒。**本轮未 commit / 未 push / 未部署**（等待用户当轮授权，白名单见 §5）。

**一句话接力 prompt（新开会话直接复制）**：请先完整阅读 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n13-rail-hsr.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md` 与 `F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`，自行掌握项目背景、目标、进度与下一阶段计划后按计划推进下一层；未经授权不得 commit / push / 部署，提交只 `git add` handoff §5 白名单文件。

## 1. 背景与数据源结论（关键）

- 全国旅行地图（`dist/cn/`，national split）按 plan §6 逐层加图层：N0–N11（景点/山系/水系/景区等级/公路网/铁路）均已上线，N12 公路名称标注已提交 `ad5300c` / 已推送 / 已部署 / 线上 17/17 PASS。**N13 目标：把 N11 铁路层拆成高铁（hsr）/ 普速（rail）两类，视觉区分，保留 N11 精细几何。**
- **核心障碍探查（已确认，勿重复劳动）**：OpenFreeMap/OpenMapTiles 的 `transportation` 层在**全 zoom（z8/z9/z10/z12/z14）都不带 `highspeed` / `usage` 字段**。全量扫描 z9 缓存 7,654 块瓦片共 7,117 条 rail，`subclass` 全是 `rail`，无 `usage`、无 `name`（日志 `build/logs/n13_probe2_attr.log`、`n13_z10_probe.log`）。瓦片本身**无法区分高铁/普速**。
- 公共 Overpass API 全部故障（主端点 502 满载、kumi/private.coffee 数据库 open64 错误、其余 406/超时），无法稳定拉 OSM 原生 `highspeed=yes`（探查日志 `build/logs/n13_overpass_count.json` 等）。
- **采用方案（用户 2026-12-21 拍板「学术数据集掩膜」）**：CoMuNeLab 中国高铁网络（[adaptsys_chinese_train_delays](https://github.com/CoMuNeLab/adaptsys_chinese_train_delays)，经 networks.skewed.de `railway_delays/china` 发布的 GML/GraphML，721 站 / 2,404 边，带 `highspeed=yes` 标签、`usage`/`maxspeed`/线路名如「京沪高铁」，**派生自 OSM，ODbL**；上游许可：中国网络未声明，意大利网络 MIT）。把 `highspeed=yes` 边的站点连线作为高铁走廊掩膜，对 N11 精细铁路段做分类。
- 数据质量：站点连线与真实轨道长度中位偏差仅 6%（p90 21%，仅 46/2404 边偏差 >1.5），站点连线做掩膜精度可接受（日志 `n13_gml_parse.log`）。含真实轨道几何的 GeoPackage（32 MB）下载过慢（后台 30 分钟仅 8 MB）已放弃，GML 站点连线版（101 KB）足够。

## 2. 本轮改动

### 2.1 新增生成器 `build_cn/make_cn_rail_hsr.py`（7,328 B，sha256[:8] `7209f8c6`）

- **只读本地缓存、不联网**：输入 `regions/cn/assets/railways.json`（N11，17,820 段精细几何）+ `build_cn/cache/hsr/hsr_graph.json`（由 `china.gml.zst` 解析出的 `{nodes,edges}`，435,760 B，缓存不入库）。
- 掩膜算法：2,331 条 `highspeed=yes` 站点连线建 1° 空间网格索引；对每段 z8 铁路，逐顶点算到最近走廊线段的距离（等距圆柱近似 + haversine），段内 ≥50% 顶点落在 6 km 内 → 标 `hsr`，否则 `rail`（参数 `--buffer-km 6 --min-frac 0.5` 可调）。
- 输出 `regions/cn/assets/railways_hsr.json`：**5,524 段高铁 / 12,296 段普速**，几何与 N11 逐位一致，仅 class 索引重分配，编码格式不变（int16 差分 + base64，classes 由 `["rail"]` 扩为 `["rail","hsr"]`）。日志 `build/logs/n13_gen_hsr.log`（30 秒）。

### 2.2 数据资产 `regions/cn/assets/railways_hsr.json`（666,192 B，`d075c3a8`）

- `meta.classes=["rail","hsr"]`、`labels={rail:"普速铁路",hsr:"高速铁路"}`、`counts={rail:12296,hsr:5524}`、`segments=17820`、`points=89172`、`quant=10000`、`tol=0.004`、`hsr_method` 记录掩膜参数；`source` 双 ODbL 署名。
- N11 的 `railways.json` **保留不动**（回退资产）；高铁 bbox lon 102.5–130.7 / lat 21.2–47.4（与实际高铁分布一致，西部高铁稀疏属预期）。

### 2.3 构建 `shared/build.py`（19,818 B，`618081b7`）

- national 模式**优先读 `railways_hsr.json`，回退 `railways.json`**（一行改动）。仍产出同一懒加载分片 `dist/cn/data/rail.js`（`window.__RAIL`），壳内 `__RAIL_META` / `__RAIL_URL` 自动带上两类元数据；`--single` 路径同样兼容。

### 2.4 运行时 `shared/app.js`（183,716 B，`e0027bcf`）

- `ROAD_STYLE.hsr`：品红 `#c0248f` + 浅芯 `#fdeef8`，w 2.3 双线（**刻意避开公路高速红 `#ff4b3e` 与普速蓝 `#2f5fd0`**，见 §7 视觉坑）。`ROAD_STYLE.rail` 保持 N11 不变。
- `buildRailLegend`：扩为**单一 `lyRail` 总开关 + 高铁/普速两行色标**（保留 N11 探针 `#railCls input===1` 兼容）；无 hsr 类时自动退回单行（回退数据兼容）。
- `decodeRoadBlob` / `roadRibbonGeometry` / `buildRails` / `setRail` / `ensureRail` / `tick` / `__app.layers.rail` **按 class 自动支持两类，无需改动**（`railMeshes` 天然是 `cls` 分组）。

### 2.5 产物与文案

- `dist/cn/data/rail.js`（666,104 B，`794b4c33`，`?v=8c74c53e`，`window.__RAIL` 含两类）；`dist/cn/index.html`（845,225 B，`59c2c3b1`，about 含 N13 高铁细分说明）。`dist/cn/` 合计 21,154,329 B（≤80 MB），`data/` 20,309,104 B，最大单层仍 `roads_low.js` 6.81 MB。
- `regions/cn/region.json`（6,996 B，`08a4b338`）与 `build_cn/make_cn_assets.py`（33,901 B，`8b5677a3`）about「路网与铁路」段同步 N13 文案（高铁 5,524 段品红 / 普速 12,296 段蓝 + ODbL 署名）；**未重跑 make_cn_assets.py**（避免重写 views.json，两处文本已手工一致，与 N12 惯例相同）。
- `docs/naming-convention.md`（8,296 B，`9a425dc5`）铁路条目更新为两类；`docs/plan-national-map-2026-12-20.md`（52,798 B，`91281e56`）§6 表格加 N13 行、§9 加 N13 现状段。

## 3. 验收证据

- **数据门禁** `reports/check_n13_rail_hsr.py`：**16/16 PASS**（classes/labels/counts 一致、解码段数 17,820 / 顶点 89,172、两类均有几何、hsr 段数与 counts 一致、bbox 合理、rail.js 含两类、壳标签正确、体积 ≤8 MB）。日志 `build/logs/n13_check.log`。
- **浏览器探针** `reports/n13_probe.mjs`：**9/9 PASS**（首屏元数据两类 + 单一开关 + 两行色标；河南视图 `rail.js` 懒加载 1 标签、rail/hsr 两类网格 tris 108,448/34,256、抽样点 127/57；图例品红/蓝色标；开关同步；概览隐藏；ready 7,546 ms；console 0）。日志 `build/logs/n13_probe.log`，JSON `reports/n13_probe.json`。
- **全量回归**：14 个探针（n13/n12/n11/n10/n9/n8/n7/n6/n4/n3/n2/n1/n1_regress/n0）**全部 EXIT=0**（日志 `build/logs/n13_regress_summary.log`）。其中 N11 探针 `reports/n11_probe.mjs` 两处硬编码（单类 rail、`counts.rail===17820`）已放宽为「classes 含 rail + counts 合计 17820」，兼容两类数据后仍全绿。
- **视觉验证**：`reports/_n13_visual.mjs` 关掉公路/地名/景点后截 `reports/n13_rail_only_zoom.png`，品红高铁线与蓝色普速线清晰可区分，高铁沿京广/陇海走廊分布，符合预期。
- **分类质量抽查** `reports/_n13_validate.py`：高铁站 25 km 内绝大多数为 hsr（南京南 46:0、郑州东 75:0、武汉 76:0），少数枢纽有并行普速（上海虹桥 34:16、北京南 95:11，属高铁站接入普速线的真实情况）。日志 `build/logs/n13_validate.log`。

## 4. 数据权属与局限

- 铁路几何：OpenFreeMap / OpenMapTiles transportation 层，© OpenStreetMap contributors，ODbL-1.0（沿用 N11）。
- 高铁掩膜：CoMuNeLab 中国高铁网络（派生自 OSM，ODbL）；中国网络上游未声明许可、意大利网络 MIT——本项目仅用其**站点坐标 + highspeed 分类标签**做掩膜，不分发其原始数据（GML 缓存 `build_cn/cache/hsr/` 不入库）。
- **局限**：① 站点连线是直线，弯曲线路（46/2404 边偏差 >1.5）附近分类可能有误差；② 数据集为研究用高铁网络（含站场/支线 `service` 标签），5,524 段中可能含少量站场内短线（hsr 段长 p50 7 km / p90 41 km）；③ 仅覆盖有高铁站的东部/中部，西部普速站被正确留在 rail 类；④ 未做逐段 OSM `highspeed=yes` 精确匹配（Overpass 不可用时的务实降级）。

## 5. 提交白名单（**本轮未提交**；授权后只 `git add` 以下文件，禁止 `git add -A`）

- `?? build_cn/make_cn_rail_hsr.py`（7,328 B，`7209f8c6`；新）
- `?? regions/cn/assets/railways_hsr.json`（666,192 B，`d075c3a8`；新）
- `M dist/cn/data/rail.js`（666,104 B，`794b4c33`；重打包，含两类）
- `M dist/cn/index.html`（845,225 B，`59c2c3b1`；about N13 + 壳元数据两类）
- `M shared/app.js`（183,716 B，`e0027bcf`；hsr 样式 + 图例两行）
- `M shared/build.py`（19,818 B，`618081b7`；优先读新资产）
- `M regions/cn/region.json`（6,996 B，`08a4b338`；about N13）
- `M build_cn/make_cn_assets.py`（33,901 B，`8b5677a3`；about 文案同步）
- `M docs/naming-convention.md`（8,296 B，`9a425dc5`；铁路条目两类）
- `M docs/plan-national-map-2026-12-20.md`（52,798 B，`91281e56`；§6/§9 加 N13）
- `?? docs/handoff-2026-12-21-n13-rail-hsr.md`（本文件）

**禁止纳入**：`regions/cn/assets/railways.json`（N11 回退资产，本轮零改动，不要 add）；`build_cn/cache/**`（含 hsr 缓存、mvt6/7/8/9 数百 MB，不入库）；`build/verify/*`、`build/logs/*`、`build/smoke/*`、`build_hn/**`、`reports/**`（含 `check_n13_rail_hsr.py`、`n13_probe.mjs`、`_n13_*.py/mjs`、探针 JSON/截图/日志均不入库）、`.workbuddy-ai/`。

**注意**：`git status` 里 `build/verify/*` 的 M/??、`build_hn/_*`、`build/logs/*`、`build/smoke/*`、`reports/*` 都是历史遗留未跟踪/已改文件，一律不 add。若 `shared/app.js` / `shared/build.py` 哈希与本文不符（应 `e0027bcf` / `618081b7`），先查是否有他人改动再 add。

## 6. 下一棒建议

1. **提交 / 推送 / 部署需当轮用户授权**：若授权，按 §5 白名单显式 `git add` 后提交（建议标题 `feat(cn): split national railway into high-speed and conventional (N13)`）；`railways.json` 回退资产零改动不要 add。
2. **部署**：`C:\Python314\python.exe -X utf8 build\deploy_aiec.py --region cn`（默认 python 缺 paramiko）；`region_files` 递归收集 `dist/cn/**`，`rail.js` 覆盖旧版即可，无需改脚本；部署后跑 `reports/online_cn_check.py`（`rail.js` 回读哈希应为 `794b4c33`）与 `reports/online_verify.mjs`（需补 N13 断言：`__RAIL_META.classes=["rail","hsr"]`、`counts.hsr=5524`；N11 的「单类 rail 元数据」断言若存在需放宽）。
3. **下一层由用户指定**：候选方向如铁路名称标注（`transportation_name` z? 是否有 rail 名待探，z9 抽样未见）、水系/山系名称加密、局部高细节包（`regions/sh` / `regions/henan`）、目录页登记 `cn`（`dist/index.html` / `dist/regions.json`，需授权）。
4. **掩膜精度升级（可选）**：若用户要更准的高铁分类，可重试下载 `graph.gpkg`（32 MB，含真实轨道几何）替代站点连线，或待 Overpass 恢复后逐段查 `highspeed=yes`；生成器 `make_cn_rail_hsr.py` 的 `build_corridor` 函数需相应改为读真实几何。

## 7. 本轮工具坑与决策（避免重踩）

- **OpenFreeMap 无高铁属性是硬约束**：别再在瓦片里找 `highspeed`/`usage`——全 zoom 都没有；这是 OpenMapTiles schema 限制，不是缓存 zoom 不够。
- **Overpass 公共端点全故障**：主端点 502、kumi/private.coffee open64、其余 406；不要耗时间重试，直接用离线学术数据集。
- **高铁配色坑**：初版高铁用红 `#e8452c`，截图发现与公路高速红 `#ff4b3e` 混淆；改品红 `#c0248f` 后与公路/普速蓝都清晰区分（见 `n13_rail_only_zoom.png`）。若未来改色，务必同时改 `app.js` 样式、`n13_probe.mjs` 色标断言、about 文案。
- **图例 checkbox 数**：N11 探针断言 `#railCls input===1`；N13 用「总开关 + 无色标 checkbox 的色标 div」实现两行展示，勿加第二个 `<input>`，否则回归失败。
- **N11 探针两处硬编码已放宽**：`classes===['rail']` → `classes 含 rail`；`counts.rail===17820` → `counts 合计 17820`。这是为兼容 N13 两类数据的必要改动，已随本轮提交。
- **不要在回归运行期间重建 dist**：探针读 `dist/cn/index.html`，中途重建会让不同探针对应不同产物；本轮顺序是先定稿 → 重建 → 再整套回归 → about 文案微调 → 再重建 → N13 冒烟（about 仅文本，不影响功能探针）。
- gpkg 直链下载极慢（raw.githubusercontent 30 分钟 8 MB），Range 并行也被超时中断；GML `.zst`（101 KB）经 networks.skewed.de 直链秒下，是更务实的本地缓存源。

## 8. 接力提示

下一会话请先读（完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n13-rail-hsr.md`（本文件）、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`。本文件顶部「一句话接力 prompt」可直接复制使用；N13 已完成代码、数据、门禁、回归，**未提交 / 未推送 / 未部署**；任何提交 / 推送 / 部署仍需当轮用户授权，提交只 `git add` §5 白名单文件。
