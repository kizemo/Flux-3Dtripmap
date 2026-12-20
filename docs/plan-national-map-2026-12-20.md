# 规划调整：全国统一 3D 旅行地图（替代分省地图）· 2026-12-20

> 本文件取代 `docs/handoff-2026-12-19-migration-and-plan.md` 中 **P4「全国 34 个省级行政区扩展（分省做图）」** 的路线。
> P0–P3 已完成成果、P4 前置步骤（上海版迁入 `regions/sh/` + 共享模板）以及 P5（双通道分发）继续有效，只是产物形态从「多张省图」变为「一张全国图 + 视图/遮罩切换」。
> 新会话读本文件 + `docs/handoff-2026-12-20-p4-sh-migration.md` + `README.md` + `docs/naming-convention.md` 即可掌握背景与计划。

---

## 0. 用户指示（2026-12-20，四条）

1. 不再单独制作各省/各区域旅游地图；统一制作**一份全国旅游地图**，不同区域/省份只做**视图定位**与**区域遮罩**效果。
2. 地图左上角标题的区域部分可通过**下拉菜单切换**。
3. 已经完成的部分**不做重复工作**。
4. 以「**区域遮罩 → 景点 → 山系名称 → 水系名称 → 5A 级景区 → 4A 级景区 → … → 高速 → 国道 → 省道 → …**」的顺序逐层推进，每加一层就得到一张更完整的地图。

---

## 1. 评估：统一全国图为什么更省、哪里不是免费的

**成立（确实省掉的工作量）**

- 不再为每省复制取数/制图/验收/部署链路：一份运行时、一套门禁、一次上线。
- 相邻省份的底图、地形、路网、地名、景点池本来就有重叠（例如上海版 2,578 个景点已经覆盖江苏/浙江/安徽的 5 小时圈，河南版又单独取过一遍豫北/豫南），分省做必然重复抓取和重复存储；统一后**同一份底色、同一批景点只存一份**。
- 目录页不用随省数扩张成 34 个入口页，而是全国图内的视图切换。

**不成立（统一后新增的代价，必须设计里消化）**

- **体积与缩放级别**：单区域清楚不等于全国清楚。现在上海版单文件 28.28MB（`dist/sh/index.html`）只覆盖约 7.7°×7.8°；全国图幅约 62°×36°，同样的栅格/路网密度直接放大会到数百 MB。全国图必须是**概览级底图 + 分层数据包**，否则首屏加载与内存都会失控。
- **地形细节**：全国一张网格（概览级）推近到省/市尺度会糊；上海/河南已有的高细节资产（`regions/sh/assets/`、`regions/henan/assets/`）应保留为局部高细节来源，而不是丢进全国网格里重采样。
- **景点规模**：全国 A 级景区约 1.5 万家量级，现在的逐站全量 verify（2,578 站实测 8,074 秒，约 2.6 秒/站）不可线性外推，门禁要改成按等级/区域抽样。
- **照片**：上海版把 76 张照片以 base64 内嵌（单文件 28MB 的一部分），全国图不能沿用内嵌策略，默认走河南版的无图占位卡，有图站点按需外挂。

**结论**：调整方向成立且推荐照做；把「全国图」定义成「**一份全国运行时 + 国家概览底图 + 可独立生成/加载的图层数据**」，把区域做成「视图预设 + 遮罩选择」，就能同时满足 4 条指示并把体积控制在可接受范围。

---

## 2. 目标形态

- **一份全国地图**：区域代码 `cn`（新增特例，见 §5 命名约定增补），产物 `dist/cn/`。
- **区域 = 视图预设 + 遮罩**：每个区域（34 个省级行政区 + 保留 `sh` 上海周边 5 小时圈 + 「全国」）只保存一条预设：名称、相机视角（复用现有 `viewCity{lon,lat,dist,pitch}` 与 `fit_view.mjs` 推导）、遮罩范围（参与行政边界并集的 unit 列表）、可选的景点筛选口径。切换区域 = 相机飞行定位 + 遮罩重绘 + 列表/图钉收窄，**不重新构建 HTML**。
- **左上角标题下拉**：`{{BRAND}}` 处的区域名改为下拉选择器（当前：`中国 · 3D 旅行地图 ▾`）；切换后标题、副标题、统计口径同步变化，URL 用 `#/region=<code>`（如 `#/henan`）记录，刷新与分享可直达。
- **图层逐层加、可独立开关**：遮罩、景点、山系名、水系名、景区等级（5A/4A/3A…）、道路等级（高速/国道/省道…）各自是独立的图层数据 + 独立的侧栏开关；没做的层不加载、不进产物。

---

## 3. 已完成的复用清单（不重复做）

| 已完成资产 | 在统一全国图中的新角色 | 处置 |
| --- | --- | --- |
| `shared/`（`app.js`、`app.css`、`index_template.html`、`build.py`、`vendor/three.min.js`） | 全国图运行时本体 | **扩展** national 模式与图层开关，不重写 |
| `regions/catalog.json`（七大分区 + 34 个省级行政区名/状态） | 下拉菜单与视图清单的元数据源 | 直接复用，补 `cn` 总图条目 |
| `regions/sh/spots.json`（2,578 景点 / 31 城） | 全国景点层的第一批数据（已覆盖沪 + 苏/浙/皖 5 小时圈） | 合并入 `regions/cn/spots.json`，按 `name+坐标` 去重 |
| `regions/henan/spots.json`（245 景点 / 18 地市 / 9 条山系） | 全国景点层 + 山系层的第一批数据 | 同上；`regions/henan/assets/ranges.json` 并入全国山系 |
| `regions/sh/assets/`、`regions/henan/assets/` 高细节底图/高程/路网/边界 | 局部高细节来源（上海圈、河南） | 保留原位；全国概览层之外，推近该两区时可加载其高细节包（后置） |
| `build/`、`build_hn/` 取数脚本（terrarium / OpenFreeMap / Esri / DataV） | 全国各层的数据抓取器复用 | 新建 `build_cn/` 调用同一数据源与缓存口径 |
| `shared/build_index.py` + `dist/index.html`（目录页） | 线上入口兼容 | 保留不删；后续可改为跳转全国图对应 `#/region=<code>`（需授权后动线上） |
| `skill-tripmap/` 与部署副本 | 视觉口径与制图标准 | 数值口径继续作准；全国图完成后补「全国模式」章节，不重写 |
| 现有门禁 `verify_basemap/iso/roadlabels/layers/smoke_iso`、`probe_index` | 区域级回归门禁 | 继续用于 sh/henan；新增全国图层门禁 |

**结论**：P4 里「第 1 批江苏/浙江/安徽」分省制图**取消**——这三省在 5 小时圈里已有部分景点数据，全国图会按图层统一吸收，不单独建省目录。

---

## 4. 架构设计

### 4.1 目录与数据契约（新增 `regions/cn/`）

```
regions/cn/
  region.json          # 全国配置：code:"cn"、bbox（约 lon 73–135 / lat 18–54）、概览视角、通用色带/阈值
  views.json           # 视图预设：[{code,name,view{lon,lat,dist,pitch},maskUnits,filter}]
  spots.json           # 全国景点（含 level 字段，按层逐步扩充）
  assets/
    admin_region.json  # 全国行政区划边界（DataV GeoAtlas，省→市→区县），提前生成
    elev.json          # 全国概览高程网格（分辨率按门禁实测定）
    atlas_clean.jpg    # 全国概览矢量底图（无路无字）
    atlas_sat.jpg      # 全国概览卫星底图（可选）
    places.json        # 全国省/市/县/镇地名
    ranges.json        # 山系名称（N2 落地）
    water_labels.json  # 水系名称（N3 落地）
    roads_motorway.json / roads_trunk.json / roads_primary.json   # 按等级拆分的路网（N7–N9 逐层落地）
    road_labels.json   # 路名标注（随路网逐级补齐）
```

（每个层文件独立存在、独立生成；某层没做时对应文件缺失，构建与运行时不报错。）

### 4.2 运行时改造点（`shared/app.js` + `shared/index_template.html`）

1. **national 模式**：`cfg.mode === "national"` 时启用视图预设切换；现有单区域模式（sh/henan）保持原行为不变，减少回归风险。
2. **遮罩动态化**：现在 `buildMaskTexture()` 用区域 `mask.png` 或 `admin_region.json` 的并集；全国模式改为「按当前视图预设的 `maskUnits` 从 `__REGION`（全国边界）取并集，在画布重绘遮罩」，选「全国」时不遮罩。
3. **左上角下拉**：标题区域名替换为 `<select>`/自定义下拉，选项来自 `views.json`；切换时调用统一的 `applyView(code)`：相机飞行 → 遮罩重绘 → 列表/图钉/标签按 `filter` 收窄 → 更新 `location.hash`。
4. **图层开关扩展**：侧栏现有 4 个复选（底图、路名、水系名、山名）+ 等级 chip 之外，增加 **山系层、水系层、景区等级层（5A/4A/3A…）、道路等级层（高速/国道/省道）** 独立开关。
5. **LOD 与抽样**：全国视角只显示高等级图钉/标签（复用 `lvGate`/`nameGate` 阈值机制）；缩放到省级再显示低等级与更多标签；全国图钉数量大时按屏幕空间剔除。

### 4.3 打包与加载（**需用户拍板**，见 §8）

- **方案 A（推荐）：分片数据包 + 可选单文件**
  - `python shared/build.py cn` 输出 `dist/cn/index.html`（壳，小）+ `dist/cn/data/<layer>.js`（每层一个数据脚本，`window.__CN_<LAYER>`）。
  - 运行时按需 `<script>` 加载（`file://` 下可离线双击、http 下可缓存），只有打开的层才加载；满足「逐层推进」。
  - 发布可再选 `--single` 把当前层内嵌成单文件（给 exe/离线分享）。
- **方案 B：强制单文件**
  - 全部内嵌：体积随层数增长到百 MB 级，首屏解析慢、内存高；仅在必须「一个文件带走」时使用。
- **方案 C：在线按需（aiec.fun 托管数据包）**
  - 最小 HTML，但依赖网络，违背项目「离线双击可开」原则，只作补充。

### 4.4 旧 URL 兼容（延后，需授权）

- 已上线 `https://www.aiec.fun/tripmap/sh/`、`/tripmap/henan/` 与目录页 `/tripmap/` 保持可用；全国图上线后，目录页可改为跳 `./cn/index.html#/sh`、`#/henan`，旧省目录保留或重定向（部署前用 curl 回读确认）。

---

## 5. 命名约定增补（实施时同步进 `docs/naming-convention.md`）

- 新增特例代码 `cn` = 全国统一图（不进 34 省代码表）；区域目录 `regions/cn/`。
- 视图预设代码沿用省级代码表（`sh`、`henan`、`jiangsu`…）+ `all`（全国）。
- 「分省地图」不再新建 `regions/<省>/`；省级内容以 `views.json` 预设 + `regions/cn/assets/` 图层数据表达。

---

## 6. 分阶段路线图（按用户指定顺序逐层推进）

每层都是**独立闭环**：取数脚本（`build_cn/`）→ 层数据落 `regions/cn/assets/` → 运行时开关 → 门禁 → 写入 handoff。上一层绿了再开下一层，任何一层可单独交付。

| 阶段 | 层 | 目标与做法 | 数据来源 | 验收门禁 |
| --- | --- | --- | --- | --- |
| **N0** | 骨架 + 区域遮罩（含全国概览底图/地形） | 建 `regions/cn/`：全国 bbox、概览 `elev.json`、概览 `atlas_clean/sat`、`admin_region.json`（34 省边界）、`views.json`（34 省 + `sh` + `all`）；运行时 national 模式 + 左上角下拉 + 动态遮罩 + hash 深链。先保证「切区域即定位+遮罩」成立 | DataV GeoAtlas、AWS terrarium、OpenFreeMap、Esri | 无头 Edge：默认全国视角 `__READY`；切换 全国→河南→上海 断言相机目标、遮罩覆盖比例（区外暗、区内亮）、下拉标题与 hash；现有 `verify_basemap` 等回归仍绿 |
| **N1** | 景点（已有数据先合入） | `regions/sh/spots.json` 2,578 + `regions/henan/spots.json` 245 合并去重进 `regions/cn/spots.json`；图钉、清单、详情、自动导览在全国视图可用；区域视图按遮罩/城市收窄 | 已有数据（零抓取） | 数量核对（去重后实数盘上回读）；抽样站（按省/等级分层抽样，不再 2,578 站全量）标题/图钉/无图占位/无 console error |
| **N2** | 山系名称 | 全国主要山系（太行山、秦岭、燕山、天山、昆仑山、喜马拉雅… + 河南已有 9 条）落 `ranges.json`；山系标签层可按缩放显示/关闭 | 已有 `regions/henan/assets/ranges.json` + 公开地理资料校核 | 标签探针：至少覆盖 河南/陕西/四川 三处山系名可见、不重叠、可开关 |
| **N3** | 水系名称 | 长江、黄河、珠江、黑龙江、塔里木河、鄱阳湖、太湖、青海湖等干流与大湖名称落 `water_labels.json` | OpenFreeMap/OSM water_name 层 + DataV 水体 | 同上（标签可见、带水滴图标、可开关） |
| **N4** | 5A 级景区（全国） | 采集全国 5A 名录（约 350 家量级，以文旅部最新名录为准）并入 `spots.json`，含坐标/省份/等级 | 文旅部/省文旅厅公开名录 + 携程 POI 交叉 | 名录条数与盘上 `level=="5A"` 实数一致；地图分布抽检（华东/西南/西北各 5 站）；去重 0 冲突 |
| **N5** | 4A 级景区（全国） | 采集全国 4A 名录（约 3,000+ 家量级）并入 `spots.json`；需先定去重与坐标口径（沿用 `nameGate`/`lvGate` 配置） | 公开 A 级景区名录（`prov_*` 同类源）+ 携程交叉 | 同上；全国视角只显示高等级、推近显示 4A；抽样站门禁通过；体积实测进预算 |
| **N6** | 3A / 2A / 1A（按数据可得性） | 逐级并入低等级景区；可只保留按区域/缩放显示 | 公开名录 | 同上 |
| **N7** | 高速 | 全国高速路网层 `roads_motorway.json`（OpenFreeMap 矢量瓦片，按现有四级编码取 motorway）；先做全国概览级简化，推近再补细节 | OpenFreeMap（© OSM，ODbL） | 路网连通性探针（抽 5 条干线无断头）、全国视角可读、体积 ≤ 预算 |
| **N8** | 国道 | `roads_trunk.json` | 同上 | 同上 |
| **N9** | 省道 | `roads_primary.json`（及 secondary） | 同上 | 同上 |

> 进入 N5/N7 之前，先在 N4 收口时记录一份「单层体积/首屏时间实测」；若触及预算（§7），优先采用 LOD/简化或分片加载，不缩交付范围。

---

## 7. 体积与性能预算（初定，实测后修订）

- 壳 HTML（`dist/cn/index.html` 不含数据包）：≤ 2 MB。
- 单个图层数据包：≤ 8 MB（压缩前落盘）；`dist/cn/` 全量随层数增长，设软上限 80 MB。
- 全国视角（`all`）首屏加载的层：遮罩 + 底图 + 概览地形 + N1 景点，目标 ≤ 30 MB、无头 Edge 首帧 `__READY` ≤ 20 秒（SwiftShader 参考）。
- 全量 `verify` 不再逐站扫 1.5 万家：按「省 × 等级」分层抽样（建议每省 ≤ 20 站、每层 ≥ 3 站），单次门禁控制在 30 分钟内。
- 实物基准（盘上回读）：`dist/sh/index.html` 28,281,034 B（2,578 站）；`dist/henan/index.html` 12,019,341 B（245 站）；`regions/sh/spots.json` 1,352,069 B（≈524 B/站，可作全国景点 JSON 体积估算系数）。

---

## 8. 拍板记录（2026-12-20）

1. **全国图打包方式：已定为方案 A「分片数据包 + 可选单文件」**（用户 2026-12-20 选定）——`shared/build.py cn` 输出壳页 + `dist/cn/data/<layer>.js`，运行时按需 `<script>` 加载，`--single` 可内嵌为单文件。
2. **commit / push：已授权并执行**（用户 2026-12-20 授权）——按白名单显式 `git add`（禁止 `git add -A`）提交并推送到 `kizemo/Flux-3Dtripmap`；主提交 `50524fb2d0adbe1f1b2d94580ff922314cec04c0`（`832b3da..50524fb main -> main`），`git ls-remote origin refs/heads/main` 回读一致。
3. **部署授权：尚未给出**——待全量 verify 通过后再确认是否重新部署 `dist/sh/`、`dist/index.html`、`dist/regions.json` 到 aiec.fun。

---

## 9. 盘上现状（2026-12-20，N0 完成后更新）

- **12:17 复核**：HEAD `edab4de`，`origin/main` 一致；N0 完成、全量 verify PASS；部署未授权、`dist/sh`/`dist/henan` 未用新共享运行时重打包、N1 未开始（`regions/cn/spots.json` 不存在）。下一步直接从 §10 第 3 条 N1 开始；阶段收口详情见 `docs/handoff-2026-12-20-n0-skeleton.md` §0 与 §7。
- **N0 已完成并落盘**（详见 `docs/handoff-2026-12-20-n0-skeleton.md`，自包含）：
  - 资产 `regions/cn/`：`region.json` 3,748 B、`views.json` 10,414 B（35 个视图：`all` + 34 个 catalog codes，`missing=[]`）、`assets/admin_region.json` 350,671 B（35 units = 34 省级 + 上饶市 361100）、`assets/elev.json` 400,475 B（720×417，z6，missing=0）、`assets/atlas_clean.jpg` 459,717 B、`assets/atlas_sat.jpg` 1,253,767 B；生成脚本 `build_cn/make_cn_assets.py`（25,179 B，缓存 `build_cn/cache/` 326 文件 / 23,462,998 B 未入库）。
  - 运行时：`shared/app.js`（NATIONAL 分支、`applyView/parseViewHash/initNationalUI`、`DIST_MAX` 全国 6630、`selectSpot` hash）、`shared/index_template.html`（`#brandTitle` + `#regionSel`）、`shared/app.css`（`.region-sel`）、`shared/build.py`（`--single` + national 分片输出 `dist/cn/data/{base,elev,region}.js`）；补丁脚本 `reports/patch_n0.py`。
  - 产物 `dist/cn/`：`index.html` 798,602 B（壳 ≤ 2 MB 达标）+ `data/base.js` 2,897,743 B + `elev.js` 400,477 B + `region.js` 350,690 B（首层 3 文件 3.65 MB ≤ 8 MB 达标）。
  - 门禁：`reports/n0_probe.mjs` **30/30 PASS**（初始 all、切河南/上海周边相机+遮罩 `maskAtGeo`、下拉、hash 深链、hashchange、console errors=0，日志 `reports/n0_probe.log`，截图 `reports/n0_{all,henan,sh}.png`）；`reports/n0_regress.mjs` **10/10 PASS**（用 `--out build/smoke/*.html` 构建的 sh 2,578 站 / henan 245 站临时副本，旧 `#<spot>` 深链仍生效，日志 `reports/n0_regress.log`；未覆盖 `dist/sh`）。
  - 已知项：`panoPitch=π/2` 使「恢复视角」仍为俯视（只解锁 `topLock`）；`lvGate/nameGate` 与图钉缩放仍是分省口径，N1 需按全国重调；`dist/cn` 暂无景点（`SPOTS=[]`），图钉/清单为空。
- **第四次全量 `build/verify.mjs`：已结束并 PASS**（11:04:17 完成，PID 230668 已退出）：`reports/p4_gate5_verify.out.log` 末行 `stations checked: 2578 | fails: 0 | pageErrors: 0 | consoleErrors: 0`；`build/verify/report.json`（556,132 B，11:04:17）回读 `stations=2578`、`fails=[]`、`errors=[]`、`consoleErrors=[]`，`extra` 为 `ready 10.3 s`、`cameraWait p50 1249/p90 8751/max 13505`、`flicker {maxDiff:765,maxChangedRatio:0.0145,meanChangedRatio:0.002,labelDriftPx:0}`、`fps 2`；`p4_gate5_verify.err.log` 0 B。该轮针对 `dist/sh/index.html`（旧共享运行时产物，未受 N0 改动影响）。
- **部署未授权**：未动 aiec.fun，`dist/cn/` 未上传，旧目录页/旧省目录未改。
- 提交：上一轮 `50524fb`（`832b3da..50524fb`）已推送；本轮 N0 按白名单提交 `shared/*`、`build_cn/make_cn_assets.py`、`regions/cn/*`、`dist/cn/*`、`docs/*`、`README.md`（禁止 `git add -A`；`build/verify/*`、`build/smoke/`、`reports/`、`build_cn/cache/` 不入库）。

---

## 10. 执行顺序建议（下一棒）

1. （已完成）第四次全量 verify PASS（见 §9）。
2. （如用户授权重打包/部署）重跑 `python shared/build.py sh`、`python shared/build.py henan` 让共享运行时改动进正式单文件产物（会覆盖已跟踪的 `dist/sh/index.html` 28 MB、`dist/henan/index.html` 12 MB）并复跑 smoke / verify；部署前先问用户，未授权不动线上。
3. 开始 **N1（景点合入）**：合并 `regions/sh/spots.json`（2,578）与 `regions/henan/spots.json`（245）去重进 `regions/cn/spots.json`，按 `state.viewFilter`（`provinces`）与遮罩收窄图钉/清单/导览；按全国尺度重调图钉缩放与 `lvGate/nameGate`；抽样站门禁；按 §7 体积预算实测。
4. 之后按 §6 顺序 N2 山系 → N3 水系 → N4 5A → N5 4A → N7 高速 → N8 国道 → N9 省道。
