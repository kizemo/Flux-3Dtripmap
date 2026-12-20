# Handoff · 2026-12-20 · N3 全国水系名称层（61 条水系 + 视图收窄 + 代表点遮罩回落）

> 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`（分支 `main`，origin `https://github.com/kizemo/Flux-3Dtripmap.git`）
> 上游规划：`docs/plan-national-map-2026-12-20.md` · 命名：`docs/naming-convention.md` · 上一棒：`docs/handoff-2026-12-20-n2-ranges.md`
> 本文件自包含：背景、目标、裁决、已完成、盘上数字、证据路径、未完成、已知项、工具坑、下一棒计划。

## 0. 当前状态（2026-12-20 盘上复核）

- **本会话阶段任务已完成**：N3（全国水系名称层）落地 —— `regions/cn/assets/water_labels.json` 61 条水系、`dist/cn/data/waterlabels.js` 已生成、运行时按「视图省份 + 距离门控 `waterGate` + 遮罩代表点 `reps` + 避让」动态判定可见性；N3 探针 **42/42 PASS**，回归全绿：N2 探针 **35/35 PASS**、N1 探针 **29/29 PASS**、旧路径回归 **20/20 PASS**、N0 探针 **TOTAL=30 FAIL=0**（详见 §3.4）。
- **git**：提交与推送情况见 §3.5 / 文末 «§9 提交回执»（本节在提交前写就，提交回执以文末为准）。
- **未做 / 待授权**：① 部署 aiec.fun 未获授权，线上与 `dist/cn/` 均未上传；② `dist/sh/index.html`、`dist/henan/index.html` 未用新共享运行时重打包（本轮回归用 `build/smoke/n1_regress_*.html` 临时副本，正式产物未被覆盖）；③ **N4（全国 5A 名录）未开始**。
- **下阶段入口**：按本文 §7 与 `docs/plan-national-map-2026-12-20.md` §6 从 N4 开始。

## 1. 背景与目标

- 2026-12-20 用户指示：一份全国 3D 旅行地图（`regions/cn`），逐层推进：区域遮罩 → 景点（N1）→ 山系（N2）→ **水系（N3，本轮）** → 5A（N4）→ 4A → …。
- 上一棒 N2 结束时 `regions/cn/assets/water_labels.json` 不存在，运行时只有分省旧水系标签（`window.__WATERLABELS` 旧 5 元组 `[kind,lon,lat,name,rank]`，henan 166 条 / sh 465 条），全国尺度下没有统一的水系名称层。
- 本轮任务：新建 `regions/cn/assets/water_labels.json`（长江、黄河、珠江、黑龙江、塔里木河、雅鲁藏布江、澜沧江、鄱阳湖、洞庭湖、太湖、青海湖等）共 61 条；按 N2 同构口径接入运行时（视图省份过滤 + 遮罩代表点 + 距离门控 + 避让）；补齐 `buildWaterLabels` / `layoutWaterLabels` 的全国 LOD 阈值；门禁探针与回归不破。
- 纪律：部署未授权不动线上；commit/push 白名单显式 `git add`，禁止 `git add -A`。

## 2. 裁决（本轮做定的事）

1. **数据模型**：条目对象格式 `{name, kind, lon, lat, rank, provs[], reps[{lon,lat}]}`；`kind` 0=湖泊 1=河流（沿用旧契约编码）；`rank` 0/1/2 三级。61 条 = **rank0 11 / rank1 25 / rank2 25**；**湖泊 31 / 河流 30**；覆盖 **32** 个省级代码（`provs ⊆ views.json filter.provinces ∪ spots.json prov`，`unknownOrBad` 空）。名称唯一，坐标在 73–136 / 18–54 范围内。
   - rank0（地标级，11）：长江、黄河、珠江、黑龙江、塔里木河、雅鲁藏布江、澜沧江、鄱阳湖、洞庭湖、太湖、青海湖。
   - rank1（省级，25）：松花江、淮河、海河、辽河、怒江、京杭大运河、乌苏里江、鸭绿江、闽江、钱塘江、湘江、赣江、汉江、渭河、汾河、岷江、嘉陵江、雅砻江、洪泽湖、巢湖、呼伦湖、纳木错、博斯腾湖、丹江口水库、密云水库。
   - rank2（地方级，25）：滇池、洱海、抚仙湖、泸沽湖、白洋淀、微山湖、千岛湖、镜泊湖、五大连池、赛里木湖、喀纳斯湖、艾比湖、乌梁素海、长白山天池、兴凯湖、高邮湖、东平湖、松花湖、乌伦古湖、西湖、南渡江、浊水溪、黄浦江、乌江、沅江。
2. **运行时兼容**：`window.__WATERLABELS.items` 既有 5 元组契约（henan/sh 分省产物）继续支持；全国条目带 `provs` / `reps` 时走新路径。`shared/app.js` 的 WL 映射两种形状都接受，分省旧路径零改动。
3. **距离门控 `waterGate`**：`region.json` 顶层写入 `waterGate = [1000000000, 3600, 1500]`（下标即 rank：rank0 全国总览常显、rank1 省级视图 ≤ 3600、rank2 地方级 ≤ 1500）；`app.js` CFG fallback 默认值同值。35 个视图 dist 范围 720–5304：`all=5304` 只显 rank0；省视图 720–3322 覆盖 rank1（黑龙江 2229、青海 1354、河南 870、湖北 720 等）；rank2 仅在 `dist ≤ 1500` 的省视图出现（如河南 870、湖北 720、青海 1354）。
4. **视图省份过滤**：全国模式 `vf = state.viewFilter.provinces`，条目 `provs` 与 `vf` 取交集；`all` 视图 `vf=null` 不过滤。
5. **遮罩代表点回落（全国模式）**：先遍历条目 `reps`（各省代表点）取投影后 `maskAt <= 0.5` 的点；找不到再退回旧 `waterRepOf`；仍无则隐藏。分省模式保持旧逻辑不变。
6. **避让优先级不改**：地名 / 图钉 / isoLabels 框先行占位，水系按 rank 升序落位，撞框隐藏。全国总览有 155 个图钉标签框 + 20 个 isoLabels 框参与避让；可见性靠**调锚点 / reps 到空位**解决，而不是改优先级。
7. **锚点调整（调后值）**：黄河 anchor `110.50,37.50`（晋陕峡谷，避开豫西/晋南密集图钉），henan rep `115.60,35.90`（濮阳范县/台前段空位）；雅鲁藏布江 anchor 与 xizang rep `94.60,29.40`（林芝，避开 6592m 山峰标签）；淮河 henan rep `115.30,32.45`（淮滨段空位）。其余关键锚点：长江 `110.50,30.80`、黑龙江 `127.50,50.20`、塔里木河 `81.30,40.55`、澜沧江 `100.80,22.00`、鄱阳湖 `116.35,29.12`、洞庭湖 `112.90,29.20`、太湖 `120.20,31.20`、青海湖 `100.20,36.90`、淮河 anchor `117.30,32.90`。

## 3. 已完成

### 3.1 数据生成器与数据（新增）

| 文件 | 字节 | 说明 |
| --- | ---: | --- |
| `build_cn/make_cn_water.py` | 12,976 | 水系数据生成器；`python build_cn\make_cn_water.py` 幂等可重跑 |
| `regions/cn/assets/water_labels.json` | 17,309 | 全国水系层（61 条：11/25/25，湖泊 31 / 河流 30） |
| `dist/cn/data/waterlabels.js` | 9,187 | 构建分片（`window.__WATERLABELS = 61`） |
| `reports/n3_water_report.json` | 869 | 生成报告：`total 61 / rankCounts {0:11,1:25,2:25} / kindCounts {lake:31,river:30} / provCounts 32 项 / unknownOrBad [] / knownProvCount 34`（`bytes 17309`，`at 2026-12-20T16:21:07`） |

**盘上回读的关键数字**：`water_labels.json` items=61；ranks `0:11,1:25,2:25`；kinds `0:31,1:30`；provs 去重 32 个。`views.json` 35 个视图（10,466 B）。

### 3.2 运行时改造（`shared/app.js`，补丁来源 `reports/patch_n3.py`）

- CFG 默认值新增 `waterGate: [1e9, 3600, 1500]`。
- WL 映射兼容旧 5 元组与新对象（`provs` / `reps`）。
- `layoutWaterLabels`：全国分支按 `CFG.waterGate[x.rank]` 距离门控 + `vf` 视图省份过滤 + 遮罩外优先遍历条目 `reps` 找 `maskAt<=0.5` 的代表点（找不到退回 `waterRepOf`）；分省模式维持 `waterRankLimit`（620/260）旧逻辑。
- `window.__app.layers.waterLabels` 增加 `list()`、`visible()`，`stats()` 增加 `rep` 字段（本视图用代表点命中的条数，供探针断言）。
- 文件编码保持 UTF-8 BOM + CRLF（盘上校验：`CRLF=2947`、`LF=2947`、`node --check` 通过；现 158,206 B）。

### 3.3 配置、视图与产物

- `build_cn/make_cn_assets.py`（无 BOM + LF，现 28,612 B）：回读 `water_labels.json` 条数；`gen_views` 的 cfg 写入 `waterGate [1000000000, 3600, 1500]`；`about` 升级为「N1 景点层 + N2 山系层 + N3 水系层」，下一阶段改 N4–N9。
- 重跑 `python build_cn\make_cn_assets.py views`（exit 0）：`views=35 missing=[]`；`regions/cn/views.json` 10,466 B；`regions/cn/region.json` 4,708 B（顶层字段 `waterGate [1000000000,3600,1500]`，L153；`rangeGate [0,1000000000,3600,1500]`、`peakLabelGate 3000` 不变；`views.json` 相机未变，`all` 仍 5304）。
- 产物 `python shared\build.py cn`（exit 0）：`written (national split): dist\cn\index.html 0.81 MB | data 6 files 5.33 MB | views 35 | regions 35 | clean True | sat True`。
  - `dist/cn/index.html` **810,290 B**（壳 ≤ 2 MB 达标）
  - `dist/cn/data/` 6 文件：`base.js` 2,897,743 + `elev.js` 400,477 + `ranges.js` 14,915 + `region.js` 350,690 + `spots.js` 1,656,948 + `waterlabels.js` 9,187 = **5,329,960 B ≈ 5.33 MB**（单层 ≤ 8 MB 达标；首屏 ≤ 30 MB 达标）。

### 3.4 门禁证据（全部 exit 0，盘上日志回读）

1. **N3 探针** `reports/n3_probe.mjs` → `reports/n3_probe.json`（`at 2026-12-20T08:21:42.158Z`）：**42/42 PASS**，`failures: []`，console error 0。覆盖：
   - 数据完整性：图层存在、`window.__WATERLABELS=61`、每条 `provs` 非空、`rank∈0..2`、`kind∈{0,1}`、11 条地标级全在列、rank 分布 11/25/25、`waterGate=[1000000000,3600,1500]`、`#lyWaterName` 开关存在。
   - 全国总览（dist 5304）：可见 8 条且全为 rank0 —— 长江, 黄河, 珠江, 塔里木河, 雅鲁藏布江, 澜沧江, 洞庭湖, 青海湖；关键 5 条（长江/黄河/珠江/塔里木河/雅鲁藏布江）齐全；DOM `.lbl.watername` 可见数 8/8；均带水滴图标 `svg.wicon` 与 lake/river 类；不重叠 `[]`。
   - **黑龙江视图**（dist 2229，新加 2b 段）：遮罩开、可见 黑龙江, 松花江, 乌苏里江、均属 heilongjiang provs、不重叠。
   - 河南视图（dist 870）：可见 黄河, 淮河（2/2，`stats.rep=3`）、均属 henan、DOM 2/2、不重叠。
   - 湖北视图（dist 720）：可见 长江, 汉江, 丹江口水库（3/3）、均属 hubei、DOM 3/3、不重叠。
   - 青海视图（dist 1354）：可见 长江, 黄河, 澜沧江, 青海湖, 雅砻江（5/5）、均属 qinghai、遮罩代表点生效 `rep=4`、DOM 5/5、不重叠。
   - 开关：`#lyWaterName` 关闭 DOM 0 / visible 0；重开恢复 5/5（期望 5）。
2. **N2 探针回归** `node reports\n2_probe.mjs`：**35/35 PASS**（`window.__RANGES=59`，`rangeGate` / `peakLabelGate` 不变，全国 12 条 rank1、河南 9/9、陕西 3/3、四川 5/5、开关正常、console error 0）。
3. **N1 探针回归** `node reports\n1_probe.mjs`：**29/29 PASS**（全国 2,822 站 / 49 城、河南 245、上海周边 2,577、浙江 1,207，`lvGate`/`nameGate` 不变，抽样 10 站详情全可用，深链 `hn-131` 正常）。
4. **旧路径回归** `node reports\n1_regress.mjs`：**20/20 PASS**。用临时副本 `build/smoke/n1_regress_sh.html`（28.3 MB，2,578 站，ranges 0）与 `build/smoke/n1_regress_henan.html`（12.04 MB，245 站，ranges 9）构建（**未覆盖 `dist/sh`、`dist/henan`**）。
5. **N0 探针回归** `node reports\n0_probe.mjs`：**`TOTAL=30 FAIL=0`**（35 视图、遮罩、相机等式 all 5304 / henan 870 / sh 1354、`#henan` 下拉切换、深链、console errors 0）。
6. 后台批量回归任务最终输出 `EXITS n1_regress=0 n2_probe=0 n1_probe=0 n0_probe=0`。
7. **截图肉眼复核**（探针重写，已逐张查看）：
   - `reports/n3_all.png`（1,541,049 B）：全国总览可见黄河 / 青海湖 / 长江 / 洞庭湖 / 珠江 / 澜沧江 等；西侧标签被左侧栏遮住属既有行为。
   - `reports/n3_heilongjiang.png`（697,525 B）：黑龙江 / 松花江 / 乌苏里江。
   - `reports/n3_henan.png`（879,039 B）：黄河（右上）、淮河（右下），带水滴图标。
   - `reports/n3_hubei.png`（848,319 B）：丹江口水库、汉江可见；长江锚点在鄂西 `110.5,30.8` 被图层面板遮住（属面板遮挡非未绘制）。
   - `reports/n3_qinghai.png`（1,261,642 B）：青海湖 / 黄河 / 长江 / 澜沧江 / 雅砻江。

### 3.5 提交与推送

- 白名单显式 `git add`（禁止 `git add -A`）：`shared/app.js`、`build_cn/make_cn_assets.py`、`build_cn/make_cn_water.py`、`regions/cn/assets/water_labels.json`、`regions/cn/region.json`、`dist/cn/index.html`、`dist/cn/data/waterlabels.js`、`docs/handoff-2026-12-20-n3-water.md`、`docs/plan-national-map-2026-12-20.md`、`README.md`。
- **不入库**：`build/verify/*`、`build/smoke/`、`reports/*`（含 `patch_n3.py`、`n3_probe.mjs`、截图、报告、`_n3_debug.mjs` / `_n3_scan.mjs`）、`build_cn/cache/`、`build_hn/_*`、`build/logs/`。
- 提交标题（英文）：`feat(n3): add 61 national water labels with view-scoped visibility and rep-based mask fallback`。
- 推送回执见文末 «§9 提交回执»。

## 4. 本轮未完成 / 未验证

- **部署未授权**：未动 aiec.fun；`dist/cn/` 未上传；旧 `dist/index.html`、`dist/sh/`、`dist/henan/` 未改。
- **正式分省产物未重打包**：`dist/sh/index.html`、`dist/henan/index.html` 仍是旧共享运行时产物；本轮回归用临时副本证明分省路径无行为影响（20/20 PASS），但正式产物不含本轮运行时改动。
- **N4 未开始**：全国 5A 名录（约 350 家量级）未采集 / 未并入 `regions/cn/spots.json`，`build_cn/merge_cn_spots.py` 未扩展。
- **观感仅无头 Edge + SwiftShader 截图**，未人工真机 / 线上验证；本轮未做「单层体积 / 首屏时间实测」（plan §7 留给 N4 收口记录）。
- **`n0_regress.mjs` 本轮未单独跑**（已跑 N0 探针 30/30、N1 回归 20/20 兜底）。

## 5. 已知项与风险（下一棒注意）

1. **全国总览黑龙江出屏**：`127.50,50.20` 在全国 `all` 视图（dist 5304、1600×950）投影 `y=-114` 出屏，故 N3 探针改为在「黑龙江视图」核验黑龙江 / 松花江 / 乌苏里江（3/3）。若下一棒希望全国总览直接看到黑龙江，调整 `all` 视图相机或锚点是独立决策，不要顺手改 `all.view.dist=5304`（保护 N0/N1 基线）。
2. **全国总览鄱阳湖 / 太湖被避让**：二者锚点位于华东图钉 / 地名标签密集区，避让体系下被隐藏（可见 8/11 条 rank0）。N3 探针**不硬断言**鄱阳湖 / 太湖（已记入 `reports/n3_probe.mjs` 说明）。后续若要它们在全国总览常显，需调锚点到空位（不改避让优先级）。
3. **rank2 地方级在较大省视图不显示**：省视图 `dist` 范围 720–3322，`waterGate[2]=1500` ⇒ 内蒙古 3322、新疆 2907、黑龙江 2229、海南 2432、甘肃 1875、西藏 1784 等大省视图的 rank2 水系（如镜泊湖 / 五大连池 / 兴凯湖）不显示；rank1（≤3600）全覆盖。如观感需要可调 `waterGate[2]` 或按 `dist` 比例缩放 —— 属调参，勿动 `waterGate[0]` 的 1e9。
4. **避让优先级是既有设计**：地名 / 图钉 / isoLabels 先行占位，水系 rank 升序落位，撞框隐藏；解决可见性靠调锚点 / reps（`reports/_n3_scan.mjs` 可复刻避让做网格扫描）。`_n3_scan.mjs` 需等相机转场稳定（`state.cur.dist` 等于目标视图 dist，如 henan=870）再扫描，否则误用旧尺度。
5. **分省旧水系路径未动**：henan 166 条 / sh 465 条旧 5 元组契约由 WL 映射兼容；分省视图保留 `waterRankLimit`（620/260）。正式 `dist/sh`、`dist/henan` 未重打包。
6. **水系锚点坐标为单点 + reps**，不是沿河线标注；名称为公开地理资料人工整理（常识值，未逐条联网核验）。
7. **N2 遗留未动**：省级视图拉远后（dist 870–3322）N1 的 `lvGate`/`nameGate`（旧标定 540–690）未重新标定，大省视图 3A 及以下图钉 / 站名标签可能不显示（见 N2 handoff §5.1）。
8. **无 `mask.png`** 提示属预期（全国图动态遮罩）。

## 6. 本轮工具坑 / 可复用命令

- **编码/行尾**：`shared/app.js` 是 UTF-8 BOM + CRLF（改后 `node --check` 并校验 `CRLF=LF=2947`）；`build_cn/make_cn_assets.py` 是无 BOM + LF。运行时补丁沿用 `reports/patch_n2.py` 模板：`utf-8-sig` 解码、保留 BOM、CRLF 感知替换、命中唯一性断言。
- **`reports/patch_n3.py` 已执行，不可重跑**（替换命中已消费，重跑会断言失败）。
- **探针自身会写 `reports\n*_probe.log`**：不要把 stdout 重定向到探针自写同名日志（EBUSY 风险）。
- **不要在 bash 调用开头用 `cd F:/...; ...`**（本地安全策略拒绝「write/delete targets cannot be verified safely after a command working directory change」）；工作目录已是仓库根，直接用相对路径。
- **PowerShell 回读 region.json 的 `waterGate`**：字段在 JSON **顶层**（`$r.waterGate`，L153），不是 `$r.cfg.waterGate`（该对象不存在，回读为空会误判）。
- **相机转场**：切视图后探针需等状态稳定（`state.cur.dist` 等于目标视图 dist）再做投影 / 截图断言；`_n3_scan.mjs` 第一次未等待导致 henan 投影误用 all 尺度。
- 可复用命令：
  - `python build_cn\make_cn_water.py`（生成水系数据与报告）
  - `python build_cn\make_cn_assets.py views`（重生成 views/region；输出 `[views] views=35 missing=[]`）
  - `python shared\build.py cn`（构建全国图，产物 `dist/cn/`）
  - `node reports\n3_probe.mjs`（N3 门禁 42/42）
  - `python shared\build.py sh --out build\smoke\n1_regress_sh.html`、`python shared\build.py henan --out build\smoke\n1_regress_henan.html`、`node reports\n1_regress.mjs`
  - `node reports\n2_probe.mjs`、`node reports\n1_probe.mjs`、`node reports\n0_probe.mjs`
  - 行尾校验：`$t = [IO.File]::ReadAllText('shared\app.js'); ([regex]::Matches($t,"`r`n")).Count; ([regex]::Matches($t,"`n")).Count`

## 7. 下一棒计划

1. **N4（全国 5A 名录）**：采集全国 5A 名录（约 350 家量级）并入 `regions/cn/spots.json`，补齐当前仅 176 站覆盖的省份空白；扩展 `build_cn/merge_cn_spots.py` 合并流程，同步 `level` / `prov` / 坐标口径；收口时记录「单层体积 / 首屏时间实测」（plan §7 预算）。
2. **N3 观感可选项（低优先，需先评估）**：① 全国总览黑龙江出屏（§5.1）；② 鄱阳湖 / 太湖在华东密集区被避让（§5.2，可调锚点）；③ `waterGate[2]` 在大省视图的显示口径（§5.3）。
3. **N1 观感遗留（可选，优先度低于 N4）**：按 N2 handoff §5.1 重新标定 `lvGate` / `nameGate` 在省级视图拉远后的显示口径。
4. 之后按 §6 顺序 N5 4A → N6 3A/2A → N7 高速 → N8 国道 → N9 省道。
5. **待用户授权（不要自行动）**：① 重打包 `dist/sh` / `dist/henan`；② 部署 `dist/cn/` 到 aiec.fun。

## 8. 交接速查

- 规划：`docs/plan-national-map-2026-12-20.md`（§6 N0–N9 路线图、§7 预算、§9 现状、§10 下一棒）
- 命名：`docs/naming-convention.md`（`cn` 特例、视图代码、分片打包）
- 上一棒：`docs/handoff-2026-12-20-n2-ranges.md`（N2 山系层，自包含）；更早 `docs/handoff-2026-12-20-n1-spots.md`
- 脚本：`build_cn/make_cn_water.py`（水系数据）、`build_cn/make_cn_assets.py`（views/region 生成，`fit_view` 已修）、`reports/patch_n3.py`（本轮运行时补丁，已执行）
- 探针与日志：`reports/n3_probe.mjs`（42/42，`reports/n3_probe.json`）、`reports/n2_probe.mjs`（35/35）、`reports/n1_probe.mjs`（29/29）、`reports/n1_regress.mjs`（20/20）、`reports/n0_probe.mjs`（30/30）；调试脚本 `reports/_n3_debug.mjs`、`reports/_n3_scan.mjs`（不入库）
- 运行时：`shared/app.js`（national 分支 `waterGate` / `layoutWaterLabels` / `WL` 映射兼容 / `__app.layers.waterLabels`）、`shared/index_template.html`、`shared/app.css`、`shared/build.py`
- 数据与产物：`regions/cn/assets/water_labels.json`（17,309 B / 61 条）、`regions/cn/assets/ranges.json`（22,837 B / 59 条）、`regions/cn/views.json`（10,466 B / 35 视图）、`regions/cn/region.json`（4,708 B，顶层 `waterGate` L153）、`dist/cn/index.html`（810,290 B）+ `dist/cn/data/{base,elev,ranges,region,spots,waterlabels}.js`（5,329,960 B ≈ 5.33 MB）
- 截图：`reports/n3_all.png`、`n3_heilongjiang.png`、`n3_henan.png`、`n3_hubei.png`、`n3_qinghai.png`

## 9. 提交回执

- 提交：`cde83e5a39eb3d2fc2cdbe296e7c8427cb88c328`（`feat(n3): add 61 national water labels with view-scoped visibility and rep-based mask fallback`），10 个文件（白名单显式 `git add`）：`shared/app.js`、`build_cn/make_cn_assets.py`、`build_cn/make_cn_water.py`、`regions/cn/assets/water_labels.json`、`regions/cn/region.json`、`dist/cn/index.html`、`dist/cn/data/waterlabels.js`、`docs/handoff-2026-12-20-n3-water.md`、`docs/plan-national-map-2026-12-20.md`、`README.md`。
- 推送：`db3b1ae..cde83e5 main -> main`；`git ls-remote origin refs/heads/main` 回读 `cde83e5a39eb3d2fc2cdbe296e7c8427cb88c328`，与本地 HEAD 一致。
- 本节回填后另有 docs 提交仅记录回执（`docs(n3): record commit cde83e5 push receipt in handoff`），不影响上述代码提交。
