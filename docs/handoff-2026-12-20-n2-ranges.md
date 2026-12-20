# Handoff · 2026-12-20 · N2 全国山系名称层（59 条山系 + 视图收窄 + 相机拟合修复）

> 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`（分支 `main`，origin `https://github.com/kizemo/Flux-3Dtripmap.git`）
> 上游规划：`docs/plan-national-map-2026-12-20.md` · 命名：`docs/naming-convention.md` · 上一棒：`docs/handoff-2026-12-20-n1-spots.md`
> 本文件自包含：背景、目标、裁决、已完成、盘上数字、证据路径、未完成、已知项、工具坑、下一棒计划。

## 0. 当前状态（2026-12-20 盘上复核）

- **本会话阶段任务已完成**：N2（全国山系名称层）落地 —— `regions/cn/assets/ranges.json` 59 条山系、`dist/cn/data/ranges.js` 已生成、运行时按视图收窄山系标签、修掉省级视图相机被裁切的 `fit_view` 高度符号 bug；N2 探针 **35/35 PASS**，回归全绿：N1 探针 **29/29 PASS**、旧路径回归 **20/20 PASS**、N0 探针 **30/30 PASS**（详见 §3.4）。
- **git**：提交与推送情况见 §3.5 / 文末（本节在提交前写就，提交回执以文末为准）。
- **未做 / 待授权**：① 部署 aiec.fun 未获授权，线上与 `dist/cn/` 均未上传；② `dist/sh/index.html`、`dist/henan/index.html` 未用新共享运行时重打包（本轮回归用 `build/smoke/n1_regress_*.html` 临时副本，正式产物未被覆盖）；③ **N3（水系名称）未开始**。
- **下阶段入口**：按本文 §7 与 `docs/plan-national-map-2026-12-20.md` §6 从 N3 开始。

## 1. 背景与目标

- 2026-12-20 用户指示：一份全国 3D 旅行地图（`regions/cn`），逐层推进：区域遮罩 → 景点（N1 已完成）→ **山系（N2，本轮）** → 水系（N3）→ 5A（N4）→ 4A → …。
- 上一棒 N1 结束时 `regions/cn/assets/ranges.json` 不存在，`dist/cn/data/` 只有 4 个文件（base/elev/region/spots），运行时无山系名称层。
- 本轮任务：把河南版 9 条山系并入全国 `regions/cn/assets/ranges.json` 并补齐全国主要山系（共 59 条）；确认 `python shared\build.py cn` 落出 `dist/cn/data/ranges.js`；运行时 `buildPeakLabels` 按视图收窄山系标签；探针验证「河南 / 陕西 / 四川三处山系名可见、不重叠、可开关」+ 回归不破。
- 纪律：部署未授权不动线上；commit/push 白名单显式 `git add`，禁止 `git add -A`。

## 2. 裁决（本轮做定的事）

1. **数据模型**：每条山系含 `name / lon / lat / rank(1..3) / provs[]`（省级代码数组，由 `regions/cn/views.json` 的视图省份 + `admin_region.json` 多边形归属确定）。59 条 = 河南 9 + 全国 50；rank1 13 条、rank2 34 条、rank3 12 条；覆盖 30 个省级代码，`unknownProvs` 为空。
2. **视图收窄口径（全国模式）**：构建期对全部山系建 iso 标签（`addIsoLabel` 记录 `range / uv / prov / peakname`），`tick()` 内按「当前视图省份（`state.viewFilter.provinces` 或视图遮罩）+ 距离门控 `rangeGate` + rank 优先级避让」动态切换可见性；**分省模式（sh / henan）旧路径不变**。
3. **距离门控**：`region.json` 写入 `rangeGate = [0, 1000000000, 3600, 1500]`（下标 0 恒不可见，rank1 无上限，rank2 ≤ 3600，rank3 ≤ 1500）；`peakLabelGate = 3000`（山区景区山名标签与山系名的距离阈值）。`shared/app.js` 的 fallback 默认值与 `region.json` 同步为 `3600`。
   - rank2 由初版 3200 放宽到 **3600**：`fit_view` 修复后内蒙古视图 `dist ≈ 3322`，需覆盖贺兰山等省界山系。
   - rank3 保持 1500：陕西视图 `dist = 1409` 仍可显华山 / 小秦岭。
4. **省级视图相机拟合修复（本轮关键 bug 修复）**：`build_cn/make_cn_assets.py` 的 `fit_view` 高度项符号写反 —— `lat_to_v` 随纬度增大而减小，原 `h = (va - vb) / (V1 - V0) * MH` 恒为负，`max(w/(0.828*ASPECT), h/0.828)` 永远只用宽度项，导致所有省级视图上下被裁切（陕西南缘秦岭、河南北缘太行山 / 南缘大别山落在视口外，直接造成 N2 探针 2 个 FAIL）。
   - 修复：`h = (vb - va) / (V1 - V0) * MH`；函数签名 `fit_view(bbox, width_only=False)`，省级视图按宽高双约束拟合完整省域。
   - **全国 `all` 视图显式保留 `width_only=True`**：`all_bbox` 含南海诸岛（lat_min ≈ 3.8°），按高度拟合会把大陆缩到约 57% 宽；保留 N0/N1 基线 `all.view.dist = 5304`、`ZOOM_REF` / `DIST_MAX = 6630` 不变。
   - 重生成 `views.json` 后 31/34 个省级视图距离按完整省域拟合增大：`henan 541→870`、`shaanxi 495→1409`、`sichuan 964→1389`、`sh 685→1354`、`neimenggu → 3322`、`xinjiang → 2907`、`gansu → 1875`、`hainan → 2432`、`xizang → 1784`、`heilongjiang → 2229`；`all` 保持 5304。
   - 已排除锚点省份归属问题：射线法核太行山 / 大别山 / 小秦岭 / 嵩山在河南省、秦岭 / 华山在陕西省。
5. **分省模式不动**：sh / henan 的构建与运行保持原口径（回归 20/20 已证）。

## 3. 已完成

### 3.1 数据生成器与数据（新增）

| 文件 | 字节 | 说明 |
| --- | ---: | --- |
| `build_cn/make_cn_ranges.py` | 15,692 | 山系数据生成器；`python build_cn\make_cn_ranges.py` 幂等可重跑 |
| `regions/cn/assets/ranges.json` | 22,837 | 全国山系层（59 条） |
| `dist/cn/data/ranges.js` | 14,915 | 构建分片（`window.__RANGES = 59`） |
| `reports/n2_ranges_report.json` | — | 生成报告：`total 59 / henan 9 / national 50 / knownProvCount 34 / unknownProvs []`（`bytes 22837`，`at 2026-12-20T15:09:56`） |

**盘上回读的关键数字**：
- 总 59 条：rank1 **13**（太行山, 喜马拉雅, 昆仑山, 天山, 阿尔泰山, 祁连山, 秦岭, 燕山, 阴山, 大兴安岭, 长白山, 横断山, 中央山脉）、rank2 **34**、rank3 **12**。
- 河南 9 条：嵩山, 太行山, 伏牛山, 桐柏山, 大别山, 崤山, 熊耳山, 外方山, 小秦岭。
- 覆盖 30 个省级代码：anhui, beijing, chongqing, fujian, gansu, guangdong, guangxi, guizhou, hainan, hebei, heilongjiang, henan, hubei, hunan, jiangsu, jiangxi, jilin, neimenggu, ningxia, qinghai, shaanxi, shandong, shanxi, sichuan, taiwan, tianjin, xinjiang, xizang, yunnan, zhejiang。

### 3.2 运行时改造（`shared/app.js`，补丁来源 `reports/patch_n2.py`）

- 新增 `rangeGate` / `peakLabelGate`（读 `cfg.rangeGate` / `cfg.peakLabelGate`，fallback 默认值 `[0, 1e9, 3600, 1500]` / `3000`）。
- `addIsoLabel` 记录 `range / uv / prov / peakname`，供山系列表与山名标签复用。
- `buildPeakLabels`：全国模式为山系建标签（含山区景区的山名标签，受 `peakLabelGate` 约束）。
- `tick()`：全国模式 iso 标签动态判定可见性 —— 视图省份 + 遮罩 + 距离门控 + rank 优先级避让；非全国模式走旧路径不变。
- `window.__app.layers.ranges` 暴露 `list / provides / visible`；`window.__app.peaks.labels()` 暴露 `range / rank / prov / uv / sx / sy / vis / shown`（供探针断言）。
- 文件编码保持 UTF-8 BOM + CRLF（盘上校验：`CRLF=2913`、`LF=2913`、`node --check` 通过）。

### 3.3 配置、视图与产物

- `build_cn/make_cn_assets.py`（无 BOM + LF，现 623 行）：`gen_views` 的 cfg 写入 `rangeGate` / `peakLabelGate`；`about` 文案动态计数并指向 N3–N9；`fit_view` 高度符号修复 + `width_only` 参数（见 §2 裁决 4）。
- 重跑 `python build_cn\make_cn_assets.py views`（exit 0）：`views=35 missing=[]`，`all_view={'lon': 104.299, 'lat': 31.9513, 'dist': 5304, 'pitch': 1.5708}`；`regions/cn/views.json` 10,466 B（35 视图）；`regions/cn/region.json` 4,287 B（`rangeGate [0, 1000000000, 3600, 1500]`、`peakLabelGate 3000`）。
- 产物 `python shared\build.py cn`（exit 0）：`written (national split): dist\cn\index.html 0.81 MB | data 5 files 5.32 MB | views 35 | regions 35 | clean True | sat True`（「缺 mask.png：退回运行时按行政区多边形生成遮罩」属预期提示）。
  - `dist/cn/index.html` **807,065 B**（壳 ≤ 2 MB 达标）
  - `dist/cn/data/base.js` 2,897,743 B + `data/elev.js` 400,477 B + `data/ranges.js` 14,915 B + `data/region.js` 350,690 B + `data/spots.js` 1,656,948 B = **5,320,773 B ≈ 5.32 MB**（单层 ≤ 8 MB 达标；首屏 ≤ 30 MB 达标）。

### 3.4 门禁证据（全部 exit 0，盘上日志回读）

1. **N2 探针** `reports/n2_probe.mjs` → `reports/n2_probe.json` / `reports/n2_probe.log`：**35/35 PASS**，console error 0。覆盖：
   - 数据完整性：`window.__RANGES=59`，每条 `provs` 非空、`rank∈1..3`，河南 9 条全在列；`rangeGate` 写入且 `=== [0,1000000000,3600,1500]`、`peakLabelGate=3000`。
   - 全国总览：12 条可见全为 rank1（太行山, 喜马拉雅, 昆仑山, 天山, 阿尔泰山, 祁连山, 秦岭, 燕山, 阴山, 长白山, 横断山, 中央山脉），不含嵩山，12/12 DOM 不重叠，关键山系名（喜马拉雅/昆仑山/天山/秦岭/太行山）齐全。
   - 河南视图：9/9 可见（嵩山, 太行山, 伏牛山, 桐柏山, 大别山, 崤山, 熊耳山, 外方山, 小秦岭）且不重叠。
   - 陕西视图：3/3 可见（秦岭, 大巴山, 华山）且不重叠。
   - 四川视图：5/5 可见（横断山, 岷山, 邛崃山, 大雪山, 峨眉山）且不重叠。
   - 开关：`#lyPeakName` 关闭 DOM 0 / visible 0，重开恢复 5/5；`peaks.labels` 暴露 `range/rank/prov/uv/sx/sy/vis/shown`。
2. **N1 探针回归** `reports/n1_probe.log`：**29/29 PASS**（`N1_EXIT=0`；阈值 `lvGate [1e9,1e9,1200,1000,900,900]`、`nameGate [1200,1200,900,700,600,600]` 仍在，视图过滤 / 抽样详情 / 深链冷启动保持通过）。
3. **旧路径回归** `reports/n1_regress.mjs` → `reports/n1_regress.log`：**20/20 PASS**（`REGRESS_EXIT=0`）。用临时副本 `build/smoke/n1_regress_sh.html`（28.29 MB，2,578 站，ranges 0）与 `build/smoke/n1_regress_henan.html`（12.03 MB，245 站，ranges 9）构建（**未覆盖 `dist/sh`、`dist/henan`**）。
4. **N0 探针回归** `reports/n0_probe.log`：**`TOTAL=30 FAIL=0`**（`N0_EXIT=0`；深链相机经修复后取新值：sh `dist 1354`、henan `dist 870`，相机等式断言自动适配通过）。
5. **截图肉眼复核**（探针重写，已逐张查看）：
   - `reports/n2_all.png`：全国总览，长白山 / 阴山 / 燕山 / 祁连山 / 秦岭 / 横断山 / 中央山脉等 rank1 山系名清晰、不重叠。
   - `reports/n2_henan.png`：河南视图完整省域（北至太行山、南至大别山均在屏内），嵩山 / 桐柏山等 9 条可见、不重叠。
   - `reports/n2_shaanxi.png`：陕西全省完整，华山、秦岭、大巴山三个山系名清晰。
   - `reports/n2_sichuan.png`：四川全省完整，岷山、邛崃山、大雪山、峨眉山等 5 条清晰。

### 3.5 提交与推送

- 白名单显式 `git add`（禁止 `git add -A`）：`shared/app.js`、`build_cn/make_cn_assets.py`、`build_cn/make_cn_ranges.py`、`regions/cn/assets/ranges.json`、`regions/cn/region.json`、`regions/cn/views.json`、`dist/cn/index.html`、`dist/cn/data/ranges.js`、`docs/handoff-2026-12-20-n2-ranges.md`、`docs/plan-national-map-2026-12-20.md`、`README.md`。
- **不入库**：`build/verify/*`、`build/smoke/`、`reports/*`、`build_cn/cache/`、`build_hn/_*`、`build/logs/`。
- 提交标题（英文）：`feat(n2): add 59 national range labels with view-scoped visibility and fix province camera fit`。
- 推送回执（`git ls-remote origin refs/heads/main`）见文末「§9 提交回执」。

## 4. 本轮未完成 / 未验证

- **部署未授权**：未动 aiec.fun；`dist/cn/` 未上传；旧 `dist/index.html`、`dist/sh/`、`dist/henan/` 未改。
- **正式分省产物未重打包**：`dist/sh/index.html`、`dist/henan/index.html` 仍是旧共享运行时产物；本轮回归用临时副本证明分省路径无行为影响（20/20 PASS），但正式产物不含本轮运行时改动。
- **N3 未开始**：`regions/cn/assets/water_labels.json` 不存在，水系名称层未落地。
- **观感仅无头 Edge + SwiftShader 截图**，未人工真机 / 线上验证。
- **`n0_regress.mjs` 本轮未单独跑**（已跑 N0 探针 30/30、N1 回归 20/20 兜底）。

## 5. 已知项与风险（下一棒注意）

1. **省级视图整体拉远后的 N1 阈值标定（重要）**：`fit_view` 修复后省级视图 `dist` 普遍从 540–690 增大到 870–3322（河南 870、上海周边 1354、陕西 1409、四川 1389、内蒙古 3322）。N1 的 `lvGate [1e9,1e9,1200,1000,900,900]` 与 `nameGate [1200,1200,900,700,600,600]` 是基于旧距离 540–690 标定的 ⇒ **大省视图下 3A 及以下图钉 / 站名标签可能不显示**（河南 870 仍可显 3A；>`1200` 的视图 3A 被挡，省视图只剩 5A/4A）。N1 探针只断言配置值与过滤计数，不检查屏幕标签数，故仍 29/29 PASS。下一棒若处理 N1 观感口径，可考虑按当前视图 `dist` 比例缩放阈值或重新标定 —— 属 N1 遗留调参，**不影响 N2 正确性**。
2. **`all` 视图为何不是高度拟合**：`all_bbox` 含南海诸岛，`width_only=True` 保留 `dist=5304` 是有意为之（保护 N0/N1 基线与 `DIST_MAX=6630`），不要顺手改成双约束。
3. **省级视图相机变化影响深链快照**：`views.json` 已随本轮提交，`n0_probe` 相机等式断言基于当盘 `views.json` 动态比对，已通过；若后续再调 `fit_view`，以 `views.json` 为唯一真值重跑探针。
4. **`lvGate` / `rangeGate` 的下标语义**：下标 0 为恒不可见档（与既有 `lvGate` 口径一致），`rangeGate [0, 1e9, 3600, 1500]` 对应 rank1/rank2/rank3（下标 0 占位）。
5. **driveMin 双基准 / 未评级占比** 等 N1 遗留项不变（见 `docs/handoff-2026-12-20-n1-spots.md` §5）。
6. **无 `mask.png`** 提示属预期（全国图动态遮罩）。

## 6. 本轮工具坑 / 可复用命令

- **`shared/app.js` 是 UTF-8 BOM + CRLF；`build_cn/make_cn_assets.py` 是无 BOM + LF**（与 N1 handoff 所写「两者都是 BOM+CRLF」不同，盘上实测以本节为准）。改 `app.js` 用 Python `open(p,'rb').read()` → `decode('utf-8-sig')` → 断言行替换 → `(b'\xef\xbb\xbf' if bom else b'')+s.encode('utf-8')` 回写，再 `node --check shared\app.js` 并校验 `CRLF=LF=2913`。
- **探针自身会写 `reports\n0_probe.log`（writeFileSync）**：后台命令若同时把 stdout 重定向到同一个 `reports\n0_probe.log`，会在最后写日志时 `EBUSY: resource busy or locked`（本轮 N0 回归因此 exit 1，单跑 `node reports\n0_probe.mjs` 得 `TOTAL=30 FAIL=0`、`N0_EXIT=0`）。**重定向日志与探针自写日志不要指向同一文件**（或直接不重定向，由探针自写）。
- 探针脚本放 `reports\`，用 `createRequire(path.join(ROOT,'build','package.json'))` 加载 `playwright-core`；Edge 参数 `--allow-file-access-from-files --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars --force-device-scale-factor=1`，视口 1600×950，等 `window.__READY===true`。
- 可复用命令：
  - `python build_cn\make_cn_ranges.py`（生成山系数据与报告）
  - `python build_cn\make_cn_assets.py views`（重生成 views/region；输出 `[views] views=35 missing=[]`）
  - `python shared\build.py cn`（构建全国图，产物 `dist/cn/`）
  - `node reports\n2_probe.mjs`（N2 门禁 35/35）
  - `python shared\build.py sh --out build\smoke\n1_regress_sh.html`、`python shared\build.py henan --out build\smoke\n1_regress_henan.html`、`node reports\n1_regress.mjs`
  - `node reports\n1_probe.mjs`、`node reports\n0_probe.mjs`
- 本轮排查手法（可复用）：遇到「山系名只在个别省不显示」先核相机拟合（`fit_view` 高度项符号 + 省域 bbox），再核锚点归属（Python 射线法读 `admin_region.json` 多边形）。

## 7. 下一棒计划

1. **N3（水系名称）**：新建 `regions/cn/assets/water_labels.json`（长江、黄河、珠江、黑龙江、塔里木河、雅鲁藏布江、澜沧江、鄱阳湖、洞庭湖、太湖、青海湖、洪泽湖、巢湖等主要江河湖泊），按 `docs/naming-convention.md` 与 N2 同构的口径接入（视图省份 + 距离门控 + 避让）。注意全国图幅下 `buildWaterLabels` 的现有 LOD 阈值要按全国尺度调（参照 N1 对 `lvGate` / N2 对 `rangeGate` 的做法），并参考本轮 §5.1 的省级视图 `dist` 新范围（870–3322）。
2. **N4（全国 5A 名录）**：采集全国 5A 名录（约 350 家量级）并入 `regions/cn/spots.json`，补齐当前仅 176 站覆盖的省份空白；需扩展 `build_cn/merge_cn_spots.py` 合并流程，并同步 `level` / `prov` / 坐标口径；收口时记录「单层体积 / 首屏时间实测」（plan §7 预算）。
3. **N1 观感遗留（可选，优先度低于 N3/N4）**：按本轮 §5.1 重新标定 `lvGate` / `nameGate` 在省级视图拉远后的显示口径。
4. **之后按 §6 顺序** N5 4A → N6 3A/2A → N7 高速 → N8 国道 → N9 省道。
5. **待用户授权（不要自行动）**：① 重打包 `dist/sh` / `dist/henan`；② 部署 `dist/cn/` 到 aiec.fun。

## 8. 交接速查

- 规划：`docs/plan-national-map-2026-12-20.md`（§6 N0–N9 路线图、§7 预算、§9 现状、§10 下一棒）
- 命名：`docs/naming-convention.md`（`cn` 特例、视图代码、分片打包）
- 上一棒：`docs/handoff-2026-12-20-n1-spots.md`（N1 景点层）
- 脚本：`build_cn/make_cn_ranges.py`（山系数据）、`build_cn/make_cn_assets.py`（views/region 生成，`fit_view` 已修）、`reports/patch_n2.py`（本轮运行时补丁）
- 探针与日志：`reports/n2_probe.mjs`（35/35）、`reports/n1_probe.mjs`（29/29）、`reports/n1_regress.mjs`（20/20）、`reports/n0_probe.mjs`（30/30）；对应 `.log` / `.json`
- 运行时：`shared/app.js`（national 分支 `rangeGate` / `peakLabelGate` / `buildPeakLabels` / `tick`）、`shared/index_template.html`、`shared/app.css`、`shared/build.py`
- 数据与产物：`regions/cn/assets/ranges.json`（22,837 B / 59 条）、`regions/cn/views.json`（10,466 B / 35 视图）、`regions/cn/region.json`（4,287 B）、`dist/cn/index.html`（807,065 B）+ `dist/cn/data/{base,elev,ranges,region,spots}.js`（5.32 MB）
- 截图：`reports/n2_all.png`、`n2_henan.png`、`n2_shaanxi.png`、`n2_sichuan.png`

## 9. 提交回执

- 提交：`592ecb2670eee88a5ba29ac1b363c276393d7d6d`（`feat(n2): add 59 national range labels with view-scoped visibility and fix province camera fit`），11 个文件（白名单显式 `git add`）。
- 推送：`4e3b5e0..592ecb2 main -> main`；`git ls-remote origin refs/heads/main` 回读 `592ecb2670eee88a5ba29ac1b363c276393d7d6d`，与本地 HEAD 一致。
- 本节回填后另有 docs 提交仅记录回执（`docs(n2): record commit 592ecb2 push receipt in handoff`），不影响上述代码提交。
