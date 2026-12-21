# Handoff · 2026-12-21 · N10 全国县道（secondary）

> 自包含交接文档。读本文件即可掌握 N10 的背景、目标、本轮改动、验收证据、未验证项与下一棒。**已提交 `5e5730a` / 已推送 / 已部署（用户授权后执行，回执见 §11）**。

**一句话接力 prompt（新开会话直接复制）**：请先完整阅读 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n10-secondary.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md` 与 `F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`，自行掌握项目背景、目标、进度与下一阶段计划后按计划推进下一层；未经授权不得 commit / push / 部署，提交只 `git add` handoff §5 白名单文件。

## 1. 背景与目标

- 全国旅行地图（`dist/cn/`，national split）按 `docs/plan-national-map-2026-12-20.md` §0/§6 的顺序逐层加图层：N7 高速 → N8 国道 → **N9 省道（已上线 `70e8973`）** → **N10 县道（secondary，本轮）**。
- N9 现状：`shared/build.py::_merge_roads` 把 `roads_motorway.json` + `roads_trunk.json` + `roads_primary.json` 合并成单一 `roads` 对象、单一懒加载 `dist/cn/data/roads.js`（4,003,727 B）；`shared/app.js` 的 `roadLodFade` 按 `k = state.viewDist / 760` 缩放 `ROAD_LOD`；`ROAD_STYLE.secondary` 与 `ROAD_LOD.secondary={far:330,near:265}` 已预留在运行时。
- N10 目标：新增 `regions/cn/assets/roads_secondary.json`（仅 `class=secondary`）并入全国路网，补数据校验 / 无头探针 / 回归，更新文档。
- **关键结论（先评估后动手）**：县道 z9 全国数据量远超单一 `roads.js` 剩余预算（见 §4.1），**必须按等级拆成两个懒加载分片**：`roads.js`（高速+国道+省道，4.00 MB，沿用旧 URL/`window.__ROADS`）+ `roads_low.js`（县道，6.81 MB，`window.__ROADS_LOW`，按 LOD 按需加载）。运行时结构对上层（图例/开关/`__app.layers.roads`）保持合并语义。

## 2. 本轮改动

### 2.1 新增生成器 `build_cn/make_cn_roads_secondary.py`（9,770 B，sha256[:8] `3e8e66a3`）

- 复制 `make_cn_roads_primary.py` 改写：`Z=9`、`ROAD_CLASSES=["secondary"]`、`ROAD_LABEL={"secondary":"县道"}`、过滤 `cls != "secondary"`、`counts={"secondary":nsegs}`、输出 `roads_secondary.json`、缓存目录 `build_cn/cache/mvt9`、UA 注明 N10 secondary。
- **z9 规模实测**：全国 bbox（lon 73.50..135.10 / lat 3.82..53.56）在 z9 覆盖 **x=360..448 y=165..250 共 7,654 块瓦片**（z7 为 506 块；handoff §6 里「约 2,000 块」是低估，按 16× 面积算并裁到 bbox 后是 7,654）。抽样确认 **z8 及以下没有 secondary，z9 起才出现**（河南/上海/四川/新疆 z9 单块 secondary 2,152–7,218 顶点，z8 为 0）。
- **改为流式处理**：7,654 块瓦片不能整批解码驻留内存（解码后约 GB 级）。`ensure_tiles` 24 线程补缺瓦片（7654 块新增，366 s，缓存 234 MB）；`build_pass` 逐块读缓存 → 解码 → 抽线 → 裁剪 → DP 简化 → 直接追加编码进 `bytearray`。单遍（tol 0.004）约 70 s。
- **停止条件从「点预算」改为「分片 blob 预算」**：`BLOB_BUDGET=5,600,000`（原始 blob，base64 后 ≤ ~7.5 MB ⇒ 分片 JS ≤ 8 MB）；`TOL_STEPS=[0.004,0.006,0.008,0.010,0.012,0.016,0.020,0.024,0.032,0.040,0.048]`。tol 0.004 首档即达标（blob 5.11 MB），无需放宽容差。
- 运行：`python -X utf8 build_cn\make_cn_roads_secondary.py`（缺瓦片联网补齐；`--offline` 复用缓存）。结果（日志 `build/logs/n10_gen_secondary.log`）：**260,839 段 / 755,948 顶点 / tol 0.004° / blob 5.11 MB / 资产 6.81 MB**。
- 容差扫描（同一次生成，盘上日志）：0.004→260,839 段/755,948 点/5.11 MB；0.006→671,481 点/4.77 MB；0.008→629,033 点/4.60 MB；0.010→603,535 点/4.50 MB。**段数恒为 260,839**（每段至少 2 点，简化不会删段），段头 12 B/段即 3.13 MB，所以放宽容差对体积几乎无帮助（详见 §4.1）。

### 2.2 构建 `shared/build.py`（18,543 B，sha256[:8] `bb08dc51`）

- `parts` 追加 `roads_secondary.json`（N7/N8/N9/N10 四段合并）。
- 新增 `_split_roads(obj, low_classes)`：把合并后的 `roads` 按等级拆成 high（非 secondary）/ low（secondary）两个对象，各带自己的 `meta`（`classes/labels/counts/segments/points/tol/source` 不变）并重映射段头 class index；无 low 等级时返回 `(obj, None)` 保持单分片旧行为。
- national split 分支：
  - `chunks` 追加 `("roads.js", window.__ROADS=<high>)`、`("roads_low.js", window.__ROADS_LOW=<low>)`；两者都从首屏 `<script>` 标签排除（懒加载）。
  - 壳内写入 `window.__ROADS_META=<拆片前完整合并 meta>`（4 类计数/总段数/总点数/tol，供图例与统计在县道分片未加载时也完整）、`window.__ROADS_URL='data/roads.js?v=<sha8>'`、`window.__ROADS_LOW_URL='data/roads_low.js?v=<sha8>'`。
- `--single` 单文件模式未变（`window.__ROADS` 仍是 4 类合并对象，实测 `--out build/smoke/cn_single_test.html` 可正常构建 20.43 MB，测完已删）。

### 2.3 运行时 `shared/app.js`（176,517 B，sha256[:8] `b295fe68`）

- 新增全局：`ROADS_LOW`（`window.__ROADS_LOW`）、`ROADS_META`（`window.__ROADS_META`）、`roadsLowLoading`。
- `buildRoads(src)` 改为可传入分片源（缺省 `ROADS`）：按 `SRC.meta.classes` 解析 class、`SRC.meta.quant` 量化；已建过的等级跳过（防重复建网格）；`roadClassOn[cls]` 仅在未定义时置 true（保留用户先取消勾选的意图）。
- 新增 `ensureRoadsLow(cb)`：加载 `window.__ROADS_LOW_URL` → `ROADS_LOW` → `buildRoads(ROADS_LOW)`；单飞 Promise 防重入。
- `tick()` 路网循环后：
  - 对 `ROADS_META.classes` 中尚未建网格的等级也计算本帧 `roadFadeNow[cls]`（所以县道分片未加载时 `fade.secondary` 也是确定值 0/部分/1）；
  - 触发条件：`!ROADS_LOW && !roadsLowLoading && ROADS && ROADS.data && state.roadOn && roadClassOn.secondary !== false && roadLodFade('secondary', dist) > 0.004` → `ensureRoadsLow()`（即推到县道淡入距离内才拉取 roads_low.js；`roadLodOn=false` 时 fade=1 也会触发）。
- `buildRoadLegend()` 用 `ROADS_META || ROADS.meta`（4 行：县道 260839 段 / 省道 62118 段 / 国道 20706 段 / 高速 13540 段；底部文案「默认只画高速；放大后依次显示国道 / 省道 / 县道」现与实现一致）。
- `window.__app.layers.roads` 新增：`lowPresent`、`lowLoading`、`meta`、`loadLow(cb)`；`segments/points/tol` 改读合并 meta（`ROADS_META || ROADS.meta`），`present` 仍表示高速分片已就绪。
- 兼容性：n7/n8/n9 探针读 `window.__ROADS.meta`（仍是 high 分片 3 类 meta）与 `__app.layers.roads`（合并 4 类统计）均成立；`script[src*="roads.js"]` 不会匹配 `roads_low.js`。

### 2.4 新增验收脚本

- `reports/check_n10_roads.py`（5,648 B，sha256[:8] `a0df53b5`）：解码 `roads_secondary.json` 校验 segments/points/counts/classes/bbox；35/35 省级单元 bbox 内均有县道点（最少澳门 503、上饶市 3,589、香港 3,900）；用 `build_cn/cache/mvt9` 等距抽样 120 块瓦片、原始 secondary 顶点 3,316 个验证简化误差：最坏 **0.0039°** ≤ tol+量化 0.0060°。
- `reports/n10_probe.mjs`（13,476 B，sha256[:8] `015bce77`）：18 项，见 §3。
- `reports/n9_probe.mjs` 兼容调整：合并元数据/图例断言从硬编码「96364 段 / 557860 点 / 3 行 / classes 恰为 3 类」改为「计数 13540/20706/62118 + `segments>=96364` + `points>=557860` + `classes.slice(0,3)` + `legendRows>=3`」；N9 行为断言（LOD 870/720/620/500/440、省道开关、懒加载）未动。
- `reports/n8_probe.mjs` 无需改动（N9 时已改为计数式断言，天然兼容第 4 等级）。

### 2.5 技能安装（tripmap → WorkBuddy）

- 将仓库内 `skill-tripmap/` 整目录复制到 WorkBuddy 用户级技能目录 `C:\Users\Duanyi\.workbuddy-ai\skills\tripmap\`（目录名 = frontmatter `name` = `tripmap`）；`SKILL.md` §5 增补 WorkBuddy 部署目录说明并同步到该副本（`diff -rq` 一致）。
- 本轮工作（数据评估 → 生成 → 构建 → 探针 → 回归）按 `tripmap` 技能口径执行（产物形态、无头 Edge + SwiftShader 探针、判据读 PASS/FAIL 计数、日志分目录落盘、handoff 自包含）。
- 注意：当前会话启动时技能注册表已固定，`Skill` 工具在会话内未识别到新装的 `tripmap`（需下次新会话生效）；本轮通过直接读取 `SKILL.md` 正文执行。

## 3. 验收门禁（2026-12-21 实测）

| 门禁 | 结果 | 说明 |
|---|---|---|
| `python -X utf8 reports\check_n10_roads.py`（新） | **PASS** | 6.81 MB；260,839 段 / 755,948 点与 meta 一致；范围 lon 73.502..135.096 / lat 3.824..53.563；35/35 省级单元有县道点；化简误差 worst 0.0039° ≤ 0.0060°（3,316 抽样） |
| `node reports\n10_probe.mjs`（新） | **18/18 PASS**，首屏 `__READY=6141 ms` | 首屏不加载 roads.js / roads_low.js（两 URL 均带 `?v=`：`roads.js?v=af59318d`、`roads_low.js?v=4805a35d`）；进入河南懒加载 present + 仅 1 个 roads.js 标签、县道分片未加载；合并元数据 357203 段 / 1313808 点 / tol 0.004 / 四类计数 13540+20706+62118+260839；三类网格已建（motorway 128458 / trunk 336676 / primary 457858 tris）、县道未建；图例 4 行；LOD 870→全隐只画高速；720→trunk 0.388；620→trunk 1；500→primary 0.475；440→primary 1 且县道分片仍未加载；**370→触发 roads_low.js 懒加载（1 标签，2,875 ms 含建网格）县道网格 990,218 tris、fade 0.104 可见**；330→fade 0.642；300→fade 1；`setClass('secondary',false)`→fade 0 不可见且省道不受影响，重勾→fade 1 可见；console error=0 |
| `node reports\n9_probe.mjs`（回归，已兼容） | **14/14 PASS** | `__READY=6404 ms` |
| `node reports\n8_probe.mjs`（回归） | **12/12 PASS** | `__READY=6452 ms` |
| `node reports\n7_probe.mjs`（回归） | **31/31 PASS** | `__READY=5877 ms` |
| `node reports\n6_probe.mjs`（回归） | **27/27 PASS** | `__READY=6582 ms` |
| `node reports\n4_probe.mjs`（回归） | **22/22 PASS** | `__READY=6567 ms` |
| `node reports\n3_probe.mjs`（回归） | **40/40 PASS** | — |
| `node reports\n2_probe.mjs`（回归） | **33/33 PASS** | — |
| `node reports\n1_probe.mjs`（回归） | **29/29 PASS** | — |
| `node reports\n1_regress.mjs`（回归） | **20/20 PASS** | — |
| `node reports\n0_probe.mjs`（回归） | **TOTAL=31 FAIL=0** | EXIT=0 |

- 日志：`build/logs/n10_gen_secondary.log`、`n10_check_roads.log`、`n10_probe.log`、`n10_regress_summary.log`、`n10_regress_{n9,n8,n7,n6,n4,n3,n2,n1}_probe.log`、`n10_regress_n1_regress.log`、`n10_regress_n0_probe.log`（全部 EXIT=0）；探针 JSON：`reports/n10_probe.json`；截图：`reports/n10_henan_roads.png`（probe 在 dist=300、县道全显时截取，图例 4 行与县道细线已肉眼复核）。

## 4. 关键设计与依据

1. **为什么必须拆片**：tol 0.004 时县道 260,839 段 / 755,948 点 → 原始 blob 5.11 MB（base64 后 6.81 MB）；合并进现有 `roads.js`（4.00 MB）会到 ~10.8 MB > 8 MB 单层预算。放宽容差救不了：段数恒为 260,839，仅段头 12 B×260,839 = 3.13 MB；tol 0.010 时仍有 603,535 点（blob 4.50 MB），即使 tol 0.048 也到不了「合并后 ≤ 8 MB」所需的 ≤ ~3.0 MB。⇒ 采用 handoff §6 的 (b)：`roads.js`（高速+国道+省道，4.00 MB）+ `roads_low.js`（县道，6.81 MB），两片均 ≤ 8 MB。
2. **为什么保留 tol 0.004**：拆片后县道有独立 8 MB 预算，0.004° 首档即达标（6.81 MB ≤ 8 MB），无需为体积牺牲线形；四类路网统一 tol 0.004°，`meta.tol=0.004` 不变。
3. **为什么按 LOD 按需加载而非随 roads.js 一起拉**：县道只在推近到 ~370（河南 k=870/760 ⇒ far 377.8 / near 303.4）才淡入，且建网格要 990,218 个三角形（约 2.9 s / SwiftShader）；若进入省视图就加载会白白增加 6.8 MB 下载与建网格开销。现在进入河南仍只拉 `roads.js`（4.00 MB），推近到 370 内才拉 `roads_low.js`。
4. **壳内 `__ROADS_META` 的作用**：图例 4 行与 `segments/points/tol/counts` 统计在县道分片未加载时就完整；`__ROADS` 仍是高速分片（旧探针读 `window.__ROADS.meta` 不变）。
5. **fade 对未建网格等级也计算**：避免「县道分片没加载 ⇒ fade.secondary 为 undefined」的语义空洞，LOD 行为可被探针在任意距离断言。
6. **体积**：`dist/cn/data/` 8 文件 19,593,475 B（≈18.69 MiB）；`dist/cn/` 合计 20,428,618 B（≈19.48 MiB ≤ 80 MB）；壳 835,143 B（≤ 2 MB）；最大单层 `roads_low.js` 6,814,619 B（≤ 8 MB）；首屏不加载任何 roads 分片，`__READY` 6.1 s 与 N9 同档。

## 5. 提交白名单（已按此白名单提交 `5e5730a`；后续提交仍须当轮授权，只 `git add` 白名单文件）

N8/N9 已随 `70e8973` 提交；本轮 11 文件已提交并推送（`git status` 复检 clean；下列 `M/??` 为提交前状态记录，供后续同类改动参考）：

- `M shared/app.js`（176,517 B，`b295fe68`）
- `M shared/build.py`（18,543 B，`bb08dc51`）
- `M dist/cn/index.html`（835,143 B，`d5eb93ec`；含 `__ROADS_META` / `__ROADS_URL='data/roads.js?v=af59318d'` / `__ROADS_LOW_URL='data/roads_low.js?v=4805a35d'`）
- `M dist/cn/data/roads.js`（4,003,822 B，`723819fc`；高速+国道+省道分片）
- `?? dist/cn/data/roads_low.js`（6,814,619 B，`280d1091`；县道分片，新）
- `?? regions/cn/assets/roads_secondary.json`（6,814,319 B，`f82fafea`；260,839 段 / 755,948 点 / tol 0.004 / z9）
- `?? build_cn/make_cn_roads_secondary.py`（9,770 B，`3e8e66a3`）
- `?? docs/handoff-2026-12-21-n10-secondary.md`（本文件）
- `M docs/plan-national-map-2026-12-20.md`（§9/§10 更新为 N10）
- `M docs/naming-convention.md`（cn 分片说明补 `roads_low.js`）
- `M skill-tripmap/SKILL.md`（§5 增补 WorkBuddy 部署目录）

**禁止纳入**：`build/verify/*`、`build/smoke/*`、`build/logs/*`、`build_cn/cache/**`（含新增 `mvt9/` 7,654 块 234 MB）、`build_hn/**`、`reports/**`（`check_n10_roads.py`、`n10_probe.mjs`、`n9_probe.mjs` 修改、探针 JSON、截图、日志均不入库）。
**注意**：`git status` 里 `build/verify/*` 的 M/?? 与 `build_hn/_*`、`build/logs/*`、`build/smoke/*` 都是历史遗留未跟踪/已改文件，与本轮无关，一律不 add。

## 6. 下一棒建议（收尾已完成，见 §11）

1. **本轮收尾已全部完成**：提交 / 推送 / 部署 / 线上验收 / 真机 GPU 复核均已在用户授权后执行（回执见 §11）；`reports/online_cn_check.py` 已补 `data/roads_low.js`，`reports/online_verify.mjs` 已补 `__ROADS_LOW_URL` 与 `__ROADS_META` 两条断言；plan §9/§10 与命名规则已同步更新。
2. **下一层由用户指定**：图层顺序见 `docs/plan-national-map-2026-12-20.md` §0/§6（N7 高速 → N8 国道 → N9 省道 → N10 县道已全部落地）；候选方向如路名标注细化、铁路层、更多景区等级/局部高细节包，或目录页登记 `cn`（`dist/index.html` / `dist/regions.json`，需用户授权）。
3. **任何新的提交 / 推送 / 部署仍需当轮用户授权**：只 `git add` §5 白名单文件（禁止 `git add -A`）；推送若遇本地代理 TLS 抖动，见 §11 的绕代理命令与重试经验。
4. **数据口径提醒**：OSM 中国县道（`class=secondary`）在部分城市标为 `tertiary`，线网会有少量间断；若后续补层，沿用「先抽样定 Z / 规模 → 再决定单分片或拆片 → 全门禁回归」的流程。

## 7. 未验证 / 已知项

- **已提交 / 已推送 / 已部署**（2026-12-21 用户授权后执行，回执见 §11）：提交 `5e5730a`、推送 `5739849..5e5730a`；线上已为 N10 版（`https://www.aiec.fun/tripmap/cn/index.html`，`roads_low.js` 线上 sha `280d1091` 与本地一致）；真机 RTX 3090 复核见 §11。
- **单省构建未重跑**：`shared/build.py` 改动只在 national split 分支生效；`--single` 实测可构建（临时产物已删）。
- **真机观感/FPS 已复核**（§11）：RTX 3090 有头 Edge，河南 dist 440/330/300 = 17.02/16.52/19.02 fps（县道层无额外开销），县道分片加载+建网格 898 ms；截图 `reports/n10_henan_gpu_dist300.png` 肉眼确认白色细线层次可辨。
- **数据覆盖以 OSM 为准**：仅取 `class=secondary`；35 个省级单元 bbox 均有县道点，未逐条对照官方 X/Y 编号。
- **`build_cn/cache/mvt9/`（7,654 块、234 MB）为新增缓存，不入库**；新会话重跑生成器需要网络（约 6 分钟）或复用此缓存。
- **技能已安装**：`tripmap` 已复制到 `C:\Users\Duanyi\.workbuddy-ai\skills\tripmap\`（源 `F:\soft\00selfmade\Flux_3Dtripmap\skill-tripmap\`）；本会话因启动时注册表已固定未能通过 `Skill` 工具调用（改为直接读 SKILL.md），新会话应可直接调用；若仍不可用，检查 WorkBuddy 用户技能目录约定。

## 8. 本轮工具坑（避免重踩）

- **z9 全国瓦片数**：bbox 73.50..135.10 / 3.82..53.56 在 z9 是 7,654 块（不是 z7 506 块的 4 倍）；24 线程补齐约 6 分钟、234 MB。
- **不能整批解码驻留**：7,654 块解码后内存过大，必须流式逐块处理；生成器已按流式实现，`--offline` 单遍约 70 s。
- **段头开销主导**：县道段数 260,839 不随容差下降，12 B/段固定占 3.13 MB；体积评估要先看段数再看点数。
- **拆片后探针兼容**：`script[src*="roads.js"]` 不会匹配 `roads_low.js`，但 `window.__ROADS.meta` 只是 high 分片 meta（3 类），合并 4 类统计要从 `__ROADS_META` 或 `__app.layers.roads.meta` 读。
- 探针进程会启动无头 Edge；长日志先重定向文件再 `tail`，避免回灌对话。

## 9. 数据回读清单（盘上实测，2026-12-21）

| 路径 | 字节 | sha256[:8] | 备注 |
|---|---|---|---|
| `regions/cn/assets/roads_secondary.json` | 6,814,319 | `f82fafea` | 260,839 段 / 755,948 点 / tol 0.004 / z9 / blob 5.11 MB |
| `regions/cn/assets/roads_primary.json` | 2,215,145 | `98f214a2` | 62,118 段 / 291,047 点（未变） |
| `regions/cn/assets/roads_trunk.json` | 1,229,393 | `ec6888df` | 20,706 段 / 189,044 点（未变） |
| `regions/cn/assets/roads_motorway.json` | 559,500 | `50266010` | 13,540 段 / 77,769 点（未变） |
| `dist/cn/data/roads.js` | 4,003,822 | `723819fc` | high 分片 3 类 96,364 段 / 557,860 点；URL `?v=af59318d` |
| `dist/cn/data/roads_low.js` | 6,814,619 | `280d1091` | low 分片 secondary 260,839 段 / 755,948 点；URL `?v=4805a35d` |
| `dist/cn/index.html` | 835,143 | `d5eb93ec` | 壳 + `__ROADS_META` + 两个懒加载 URL |
| `dist/cn/data/` 合计 | 19,593,475 | — | 8 文件（base 2,897,743 / elev 400,477 / ranges 14,915 / region 350,690 / roads 4,003,822 / roads_low 6,814,619 / spots 5,102,022 / waterlabels 9,187） |
| `dist/cn/` 合计 | 20,428,618 | — | ≤80 MB |
| `build_cn/make_cn_roads_secondary.py` | 9,770 | `3e8e66a3` | Z=9，mvt9 缓存 7,654 块 234 MB |
| `reports/check_n10_roads.py` | 5,648 | `a0df53b5` | PASS（不入库） |
| `reports/n10_probe.mjs` | 13,476 | `015bce77` | 18/18 PASS（不入库） |
| `shared/app.js` | 176,517 | `b295fe68` | 分片懒加载 + fade 补全 |
| `shared/build.py` | 18,543 | `bb08dc51` | `_split_roads` + 壳内 meta/URL |
| `reports/n9_probe.mjs` | 9,240 | `98215fed` | 兼容调整后 14/14（不入库） |
| git HEAD | `4e07aa4` | — | docs 回执提交；功能提交 `5e5730a`，均已推送 main（回执见 §11） |

## 10. 接力提示

下一会话请先读（完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n10-secondary.md`（本文件）、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`。本文件顶部「一句话接力 prompt」可直接复制使用；N10 已提交/推送/部署（回执见 §11），下一层由用户指定；任何新的提交/推送/部署仍需当轮用户授权，提交只 `git add` §5 白名单文件。

## 11. 提交 / 推送 / 部署 / 真机复核回执（2026-12-21，用户授权「待确认事项全部授权，按推荐执行」后执行）

- **提交**：白名单 11 文件 `git add`（`shared/app.js`、`shared/build.py`、`dist/cn/index.html`、`dist/cn/data/roads.js`、`dist/cn/data/roads_low.js`、`regions/cn/assets/roads_secondary.json`、`build_cn/make_cn_roads_secondary.py`、`docs/handoff-2026-12-21-n10-secondary.md`、`docs/plan-national-map-2026-12-20.md`、`docs/naming-convention.md`、`skill-tripmap/SKILL.md`；`build/verify/*`、`build/logs/*`、`build_cn/cache/**`、`build_hn/**`、`reports/**`、`build/smoke/*` 均未入库）→ 提交 `5e5730a`（全 SHA `5e5730a892a2630e2587c5c26d15fa2756e86629`），标题 `feat(cn): add national secondary road layer (N10) with lazy low shard`（11 files changed, 621 insertions(+), 35 deletions(-)）；随后 docs 回执提交 `4e07aa4`（全 SHA `4e07aa4f665bdb9cd0b040c62585e4f43c4f3be4`，标题 `docs(n10): record commit, push, deployment and GPU check receipt in handoff`）。
- **推送**：功能提交首次 `git push origin main` 因本地代理 `127.0.0.1:7897` 的 TLS 握手失败（`schannel: failed to receive handshake`）；绕过代理 `git -c http.proxy= -c https.proxy= push origin main` 成功 `5739849..5e5730a main -> main`，`git ls-remote origin refs/heads/main` 回读一致。docs 回执提交首次绕代理遇网络连接重置 / 超时，改用默认代理重试成功 `5e5730a..4e07aa4 main -> main`；最终远端 main = `4e07aa4f665bdb9cd0b040c62585e4f43c4f3be4`，与本地 HEAD 一致。代理不稳时两种方式的回退重试都可用。
- **部署**：默认 `python`（WorkBuddy 3.13.12）无 `paramiko` 模块（`ModuleNotFoundError`），改用 `C:\Python314\python.exe -X utf8 build\deploy_aiec.py --region cn`（paramiko 4.0.0）；9 文件全部「远端 sha256 => OK」（日志 `reports/deploy_n10_cn.log`）：index.html 835,143 B `d5eb93ec…`；base.js 2,897,743 B `469b478f…`；elev.js 400,477 B `2da30cc4…`；ranges.js 14,915 B `f5ab6aff…`；region.js 350,690 B `0dfc8dad…`；roads.js 4,003,822 B `723819fc…`；roads_low.js 6,814,619 B `280d1091…`；spots.js 5,102,022 B `84120598…`；waterlabels.js 9,187 B `fd1ab35a…`。
- **线上回读**（`reports/online_cn_check.py` 已补 `data/roads_low.js`，日志 `build/logs/online_check_n10.log`）：线上 `index.html` 835,615 B（本地 835,143 B，差 472 B 为 Cloudflare beacon 注入）；`roads.js` 4,003,822 B sha256[:8] `723819fc`、`roads_low.js` 6,814,619 B sha256[:8] `280d1091`、`spots.js` 5,102,022 B sha256[:8] `84120598` 均与本地一致；首屏 6 个数据脚本带 `?v=`。
- **部署后线上验收**（`reports/online_verify.mjs` 已补 roads_low 两条断言，无头 Edge + SwiftShader，1600×950；日志 `build/logs/online_verify_n10.log`）：**12/12 PASS**，首屏 `__READY` 14613 ms；页头 `7521 站 · 378 城市 · 中国 · 3D 旅行地图`；SPOTS/pins 7521；默认全国全景；首屏未加载 roads.js / roads_low.js；`__ROADS_URL='data/roads.js?v=af59318d'`、`__ROADS_LOW_URL='data/roads_low.js?v=4805a35d'`；`__ROADS_META.classes=["motorway","trunk","primary","secondary"]`；console error=0。
- **真机 GPU 复核**（`reports/n10_gpu_fps.mjs`，有头 Edge + RTX 3090 / ANGLE D3D11，canvas 2400×1425；日志 `build/logs/n10_gpu_fps.log`、JSON `reports/n10_gpu_fps.json`、截图 `reports/n10_henan_gpu_dist300.png`）：河南视图 rAF 300 帧——dist=440（仅高速/国道/省道）**17.02 fps**（p50 50.1 ms / p95 83.4 ms）；dist=330（县道 fade 0.642）**16.52 fps**；dist=300（四类全显，县道 990,218 tris）**19.02 fps**（p50 50 ms / p95 66.8 ms）。县道分片加载+建网格真机 **898 ms**（SwiftShader 2,875 ms）；console error=0。结论：县道层未拖慢帧率（差异在基线波动内；河南视图基线本为 ~17–21 fps，与 N7 记录的 21.10 fps 同档）；截图肉眼复核：县道白色细线（`#f2f6fa` w=0.8）在黄/橙/红路网下层次可辨、未糊成一片，图例 4 行正常。
- **未做**：`dist/index.html`、`dist/regions.json` 未改（目录页未登记 cn）；`dist/sh` / `dist/henan` 未重打包。本轮部署/回读日志与 GPU 探针为本地未跟踪文件，不入库。
- **本次 handoff 收尾更新**（顶部一句话接力 prompt、§6/§7/§9/§10/§11 状态同步）：尚未提交，待用户授权；不影响已上线产物。
