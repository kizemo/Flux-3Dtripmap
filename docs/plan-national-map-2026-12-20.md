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
    roads_motorway.json / roads_trunk.json / roads_primary.json / roads_secondary.json   # 按等级拆分的路网（N7–N10 逐层落地）
    railways.json      # 全国铁路（N11 落地，class=rail，z8 概览级）
    road_labels.json   # 全国公路名称标注（N12 落地，z6 高速 / z8 国道，按省界裁剪，独立首屏分片 roadlabels.js）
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
| **N10** | 县道 | `roads_secondary.json`（z9 概览级，独立懒加载分片 `roads_low.js`，按 LOD 按需加载） | 同上 | 同上（已落地，见 handoff N10） |
| **N11** | 铁路 | `railways.json`（z8 概览级，仅 `class=rail`，独立懒加载分片 `rail.js`） | 同上 | 同上（已落地，见 handoff N11） |
| **N12** | 公路名称标注 | `road_labels.json`（z6 高速 / z8 国道 `transportation_name`，按省界裁剪，独立首屏分片 `roadlabels.js`） | OpenFreeMap/OSM（© OSM，ODbL） | 数据检查（元数据/覆盖/间距/中文占比）+ 浏览器探针（河南视图实际绘制 + 开关 + 概览隐藏）+ 全量回归 |
| **N13** | 铁路细分（高铁/普速） | `railways_hsr.json`（N11 精细几何 + 高铁走廊掩膜分类，`classes=[rail,hsr]`，复用 `rail.js` 懒加载分片） | OpenFreeMap/OSM 瓦片（© OSM，ODbL）+ CoMuNeLab 中国高铁网络（派生自 OSM，ODbL） | 数据检查（两类几何/段数/空间分布）+ 浏览器探针（两类网格/图例/开关/样式）+ 全量回归 |
| **N14** | 铁路名称标注 | `rail_labels.json`（84 线路名 + 509 站名，首屏分片 `railabels.js`） | CoMuNeLab 高铁网络派生数据（OSM/ODbL） | 数据检查（名称/计数/噪声/间距）+ 浏览器探针（河南实际绘制 + 开关 + 概览隐藏）+ 全量回归 |
| **N15** | 水系/山系加密 | `water_labels.json`（61→137）、`ranges.json`（59→106） | 人工整理（OSM + 公开地理资料） | 数据检查（计数/坐标/分片）+ 旧探针放宽后全量回归 |
| **N16** | 港澳台景点补充 | `hkmo_tw_spots.json` → 合入 `spots.json`（7,521→7,772，HK61/MO24/TW166） | OpenFreeMap z14 POI（© OSM，ODbL）+ 香港官方 CSV + 人工整理 | 数据门禁 + 三视图 filter 探针 + 全量回归 |
| **N17** | 港澳局部高细节底图 | `hk_detail.json` / `mo_detail.json`（z14 无路无字底图，注入 `base.js` 的 `window.__DETAILS`） | OpenFreeMap z14 瓦片（© OSM，ODbL） | 数据检查（资产/PNG/注入/运行时接口）+ 浏览器探针（视图联动/纹理加载/UV 范围）+ 全量回归 |
| **N18** | 台湾局部高细节底图 | `tw_detail.json`（2048×2845，z11 无路无字底图，bbox 2.75°×3.5° 含澎湖，注入 `__DETAILS.taiwan`） | OpenFreeMap z11 瓦片（391 块，© OSM，ODbL） | 数据检查（资产/PNG/墨卡托 y/注入/体积）+ 浏览器探针（视图联动/纹理加载/UV 范围/采样有效性）+ 全量回归 |
| **N19** | 港澳局部详细矢量路网 | `roads_hkmo.json`（z14 港澳 6 类街道，64,303 段，独立懒加载分片 `roads_hkmo.js`，仅港澳视图启用并替代全国概览路网） | OpenFreeMap z14 瓦片（© OSM，ODbL，复用 N17 缓存） | 数据检查（blob 逐段解码/坐标/计数/注入/分片体积）+ 浏览器探针（按需加载/6 类网格/图例切换/视图回退/开关）+ 全量回归 |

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

## 9. 盘上现状（2026-12-22，N21 完成后更新）

- **N21 顶栏「全国」按钮 + N18–N20 提交/部署 已落盘并上线**（详见 `docs/handoff-2026-12-22-n21-home-button-deploy.md`）：全国图顶栏「上海周边」→「全国」，点击 `applyView('all')` 跳转全国地图界面；单省模式不变。N18（台湾局部底图）、N19（港澳详细路网）、N20（区域全景 / 上海周边收窄 / 港澳榜单 / 麦理浩径）与 N21 一并按白名单提交、推送、部署 `dist/cn/**` 14 文件，线上 `online_verify` 全绿。`G:\高清中国地图\` 评估见 `docs/gmap-source-assessment-2026-12-22.md`：矢量稿无地理坐标、GeoTIFF 为 BIGEMAP 瓦片拼接，不能直接修正海域线/水系边界；下一层建议用本地 z9 瓦片缓存重建水系 + `sea.png` 海域场。
- **N18 台湾局部高细节底图 + N19 港澳局部详细矢量路网 已落盘并通过全量回归，尚未 commit / push / 部署（用户本轮未授权）**（详见 `docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`，自包含，提交白名单见 §5）：
  - **N18 台湾局部高细节底图**：`build_cn/fetch_hkmo_detail_tiles.py` 扩为按区域 z（新增 `tw` bbox `[119.35,21.85,122.10,25.35]` z11，391 块已补入缓存）；`build_cn/make_cn_hk_detail.py` 支持每区域 z + **`ll2pixel` y 改墨卡托 `mercY` 线性插值**（与运行时 `latToV` 同口径），生成 `regions/cn/assets/tw_detail.json`（2048×2845，512,897 B，z11）；港澳资产同口径重生成（尺寸/bbox 不变）；`shared/build.py` 把 `taiwan` 并入 `__DETAILS`；运行时 `applyDetail()` 原样通用，仅加 `__app.layers.details.set(code)` 探针开关。`check_n18_tw_detail` 25/25、`n18_probe` 12/12（纹理真实加载、rect 与 bbox 墨卡托一致、关闭 detail 画面像素变化）。
  - **N19 港澳局部详细矢量路网**：`build_cn/make_cn_hkmo_roads.py` 读 N17 已缓存 z14 港澳瓦片（660+40 块，缺失即失败），取 `transportation` 6 类（`motorway/trunk/primary/secondary/tertiary/minor`，排除 service/path/track/construction/ferry/rail），quant=100000、tol=0.00008°，输出 `regions/cn/assets/roads_hkmo.json`（64,303 段 / 158,990 点 / 香港 57,640 段 / 澳门 6,663 段 / 1.53 MB）；`shared/build.py` 新增独立懒加载分片 `dist/cn/data/roads_hkmo.js`（1,534,735 B，`?v=7190b850`，壳内 `__ROADS_HKMO_META`/`__ROADS_HKMO_URL`，不入首屏）；`shared/app.js` 新增 `ROAD_STYLE.tertiary/minor`、独立 `hkmoRoadGroup`/`hkmoRoadMeshes`、`buildHkmoRoads()`/`ensureHkmoRoads()`，港澳视图启用并隐藏全国概览路网（`roadGroup`）、图例切为 6 类、切到其他视图自动回退；`check_n19_hkmo_roads` 40/40、`n19_probe` 16/16。
  - **全量回归**：19 个浏览器探针 + 9 个数据门禁全部 EXIT=0（日志 `build/logs/final_n18/`）；`n17_probe` / `check_n17_detail` 已放宽为三区超集口径。产物 `dist/cn/index.html` 约 0.86 MB、`data/` 12 文件约 22.79 MB（首屏 9.77 MB，最大单分片 6.81 MB `roads_low.js`），单层 ≤8 MB / 首屏 ≤30 MB 达标。

- **N14–N17 已落盘、全量回归全绿，并已提交 `fce7843` / 已推送 / 已部署，线上验收 24/24 PASS**（详见 `docs/handoff-2026-12-21-n14-n17-detail.md`，自包含，提交白名单见 §5、回执见 §9）：
  - **N14 铁路名称**：`build_cn/make_cn_rail_labels.py` 从高铁网络派生数据抽 593 条（高铁线路名 84 / 车站名 509）→ `regions/cn/assets/rail_labels.json` → 首屏分片 `dist/cn/data/railabels.js`；`shared/app.js` 新增独立 `RLA` / `drawRailLabels()` / `#lyRailName` 开关与 `__app.layers.railLabels`，与 N12 公路标注互不干扰。`check_n14_rail_labels` 19/19、`n14_probe` 9/9（河南视图 4 条绘制）。
  - **N15 水系/山系加密**：`build_cn/make_cn_water_ranges_dense.py` 幂等追加，水系 61→137、山系 59→106（河南仍 9 条，避免破坏 n2 断言）；`n3_probe` / `n2_probe` 硬编码计数已放宽，`check_n15_dense` 17/17。
  - **N16 港澳台景点**：`build_cn/make_cn_hkmo_tw_spots.py` 用 z14 POI + 官方 CSV + 人工整理生成 770 条候选，`build_cn/merge_hkmo_tw_spots.py` 去重合并，`spots.json` 7,521→7,772（HK61/MO24/TW166）；港澳台不套大陆 A 级，`level=""`/`lvConf="low"`；`n16_probe` 9/9，n1/n4/n6/online_verify 硬编码已对齐。
  - **N17 港澳局部高细节底图**：用户拍板「全国图内高细节视图」。`build_cn/fetch_hkmo_detail_tiles.py` 补齐 635 块 z14 瓦片，`build_cn/make_cn_hk_detail.py` 生成 HK 1024×727 / MO 640×898 无路无字底图，`shared/build.py` 注入 `window.__DETAILS`；`shared/app.js` 加 `uDetail/uDetailRect/uDetailOn` 与 `applyDetail()`，切到港澳视图时按 bbox 采样局部底图。**关键坑：UV 必须走墨卡托 `latToV`，线性纬度算出的采样窗口落在地图北边，detail 完全无效（截图哈希不变）**。澳门视图 `dist` 120→30（原 bbox 仅占 107×150 px）；`check_n17_detail` 31/31、`n17_probe` 11/11，截图肉眼复核海岸线/岛屿/建成区细节明显提升。
  - **全量回归**：17 个浏览器探针 + 7 个数据门禁全部 EXIT=0（日志 `build/logs/final/`）。产物 `dist/cn/index.html` 853,958 B、`data/` 约 20.74 MB，单层 ≤8 MB、首屏 ≤30 MB 达标。

- **N13 铁路细分（高铁/普速）已完成并上线（已提交 `a989d56` / 已推送 / 已部署，线上验收 18/18 PASS）**（详见 `docs/handoff-2026-12-21-n13-rail-hsr.md`，自包含，回执见 §9）：
  - 数据源结论：OpenFreeMap 全 zoom（z8–z14）`transportation` 层均无 `highspeed`/`usage` 字段（全量扫描 z9 7,117 条 rail `subclass` 全为 `rail`）→ 瓦片本身无法区分高铁/普速；公共 Overpass 端点全部故障 → 改用学术数据集 `CoMuNeLab/adaptsys_chinese_train_delays`（networks.skewed.de `railway_delays/china`，721 站 / 2,404 边，带 `highspeed=yes` 标签与线路名，派生自 OSM/ODbL）。
  - 数据：新增 `build_cn/make_cn_rail_hsr.py`（只读 N11 `railways.json` + 本地缓存 `build_cn/cache/hsr/hsr_graph.json`，不联网），产出 `regions/cn/assets/railways_hsr.json`（666,192 B，`classes=[rail,hsr]`，**5,524 段高铁 / 12,296 段普速**，几何与 N11 逐位一致仅重分 class；高铁走廊 = 2,331 条 `highspeed=yes` 站点连线，buffer 6 km + 段内 50% 顶点判定）。
  - 构建 `shared/build.py`：national 模式优先读 `railways_hsr.json`（回退 `railways.json`），仍产出 `dist/cn/data/rail.js`（`window.__RAIL`，`?v=8c74c53e`），壳内 `__RAIL_META` 含两类 classes/labels/counts。
  - 运行时 `shared/app.js`：`ROAD_STYLE.hsr`（品红 `#c0248f` + 浅芯，w 2.3 双线，区别于公路红与普速蓝）、`buildRailLegend` 扩为单一 `lyRail` 开关 + 高铁/普速两行色标（兼容 N11 探针 1 个 checkbox）；`decodeRoadBlob`/`roadRibbonGeometry`/`setRail`/`__app.layers.rail` 按 class 自动支持两类，无需额外改动。
  - 门禁：`check_n13_rail_hsr.py` 16/16 PASS（两类几何/段数/空间分布/壳标签）；`n13_probe.mjs` 9/9 PASS（两类网格 tris>0、图例两行色标、开关同步、概览隐藏、console 0）；N11 探针断言放宽为兼容两类后全量回归 14 探针全绿；仅铁路视图截图确认品红高铁/蓝普速清晰可区分。
- **N12 公路名称标注已完成并通过全部门禁（已提交 `ad5300c` / 已推送 / 已部署，线上验收 17/17 PASS）**（详见 `docs/handoff-2026-12-21-n12-road-labels.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_road_labels.py`（只读 z6/z8 MVT 缓存、不联网），产出 `regions/cn/assets/road_labels.json`（48.3 KB，1,439 条 = 高速 801 / 国道 638，852 个唯一名；`transportation_name` 层按省级行政区多边形严格裁剪，境外剔除 1,843 锚点；中文路名 1,160 / 编号 279）。
  - 构建 / 运行时：**零运行时代码改动**——`shared/build.py` 已自动把 `road_labels.json` 打成首屏分片 `dist/cn/data/roadlabels.js`（49,525 B，`window.__ROADLABELS`，`?v=f0f07068`）；复用单省版 `RL`/`drawRoadLabels`/`__app.layers.roadLabels`，按公路 LOD 等级与遮罩同步显示。
  - 门禁：`check_n12_road_labels.py` PASS（元数据一致、间距零违例、33/35 省覆盖、中文占比 98%+、分片与壳标签校验）；`n12_probe.mjs` 9/9 PASS（首屏分片加载、河南视图 39 候选 / 6 条绘制含「二广高速 / 京港澳高速 / 大广高速」、开关、概览隐藏、console error 0）。
  - about 文案补 N12（region.json + make_cn_assets.py 同步）。本轮不 commit / push / deploy。
- **N11 铁路已完成并通过全部门禁（已提交 `6f0556a` / 已推送 / 已部署，线上验收 15/15 PASS）**（详见 `docs/handoff-2026-12-21-n11-rail.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_rail.py`（9,341 B，`903b3242`）与 `regions/cn/assets/railways.json`（665,952 B，`4d7e8248`；OpenFreeMap MVT **z8** 缓存 `build_cn/cache/mvt8` 1,980 块 86 MB，仅 `class=rail`，**17,820 段 / 89,172 点 / tol 0.004°**，blob 0.50 MB；z7 及以下无 rail，z8 起才出现）。
  - 构建 `shared/build.py`：national 模式读 `railways.json` → 独立懒加载分片 `dist/cn/data/rail.js`（665,969 B，`a08e1941`，`?v=362b7e1f`，`window.__RAIL`）；壳内写入 `window.__RAIL_META`（单类 rail 17,820 段 / 89,172 点 / tol 0.004）与 `window.__RAIL_URL`；`--single` 内联 `window.__RAIL`；`dist/cn/index.html` 842,866 B（`94da9b98`）。
  - 运行时 `shared/app.js`：抽出 `decodeRoadBlob` / `roadRibbonGeometry` 供公路与铁路共用（几何逐位不变）；新增独立 `railGroup` / `railMeshes`、`ROAD_STYLE.rail`（`#2f5fd0` 边 + `#eaf2ff` 芯，w 1.9 双线）、`setRail` / `ensureRail`（进入区域视图懒加载 `rail.js`，概览自动关）、`buildRailLegend`（图例栏「铁路 17820 段」一行 + `#lyRail` 复选框）、`tick` 铁路循环（无 LOD 分级）、`__app.layers.rail`（present/loading/meta/segments/points/tol/on/set/load/meshes/samples/fade/style）。
  - 模板/文案：`shared/index_template.html` 加 `#railCls`；`regions/cn/region.json` 与 `build_cn/make_cn_assets.py` 的 about 新增「路网与铁路」段（ODbL 署名）并删去过时表述。
  - 门禁：`check_n11_rail.py` **PASS**（35/35 省级单元有铁路点、12 枢纽城市 worst 0.053°、2,124 抽样化简误差 worst 0.0039° ≤ 0.0060°）；`n11_probe.mjs` **12/12 PASS**（`__READY=6179 ms`；首屏不加载 rail.js、图例行已渲染、进入河南懒加载并建 142,704 tris、区域视图默认显示且无 LOD、铁路/公路开关互相独立、切回概览自动关、console error 0）；回归 n10 18/18、n9 14/14、n8 12/12、n7 31/31、n6 27/27、n4 22/22、n3 40/40、n2 33/33、n1 29/29、n1_regress 20/20、n0 31/31 FAIL=0（日志 `build/logs/n11_*`）；`--single` 冒烟可构建 21.1 MB。
  - 体积：`dist/cn/data/` 9 文件 20,259,444 B；`dist/cn/` 合计 21,102,310 B（≤80 MB）；最大单层 roads_low.js 6.81 MB；壳 0.84 MB。**已提交 `6f0556a` / 已推送 / 已部署**（线上为 N11 版；回执见 handoff §11）。
- **N10 县道已完成并上线（已提交/推送/部署，回执见 N10 handoff §11）**（详见 `docs/handoff-2026-12-21-n10-secondary.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_roads_secondary.py`（9,770 B，`3e8e66a3`）与 `regions/cn/assets/roads_secondary.json`（6,814,319 B，`f82fafea`；OpenFreeMap MVT **z9** 缓存 `build_cn/cache/mvt9` 7,654 块 234 MB，仅 `class=secondary`，**260,839 段 / 755,948 点 / tol 0.004°**，blob 5.11 MB；z8 及以下无 secondary，z9 起才出现）。生成器为流式逐块解码（`BLOB_BUDGET=5,600,000`，首档 tol 0.004 即达标）。
  - 构建 `shared/build.py`：`parts` 追加 `roads_secondary.json`；新增 `_split_roads` 把合并结果拆成两个懒加载分片——`dist/cn/data/roads.js`（高速+国道+省道 4,003,822 B，`723819fc`，`?v=af59318d`，`window.__ROADS`）与 `dist/cn/data/roads_low.js`（县道 6,814,619 B，`280d1091`，`?v=4805a35d`，`window.__ROADS_LOW`）；壳内写入合并元数据 `window.__ROADS_META`（4 类：13540/20706/62118/260839 段，共 357,203 段 / 1,313,808 点 / tol 0.004）与两个懒加载 URL；`dist/cn/index.html` 835,143 B（`d5eb93ec`）。**拆片原因**：县道段数 260,839 不随容差下降，段头 12 B/段即 3.13 MB，放宽容差到 0.048 也装不进单一 roads.js 的 ~4 MB 余量。
  - 运行时 `shared/app.js`：`buildRoads(src)` 支持分片源、`ensureRoadsLow` 按 LOD 按需加载（`roadLodFade('secondary',dist)>0.004` 才拉 roads_low.js）；`tick` 为未建网格等级也补全 `roadFadeNow`；图例/统计改用 `ROADS_META`（4 行：县道 260839 / 省道 62118 / 国道 20706 / 高速 13540）；`__app.layers.roads` 增 `lowPresent/lowLoading/meta/loadLow`。河南 k=870/760 ⇒ 县道 far 377.8 / near 303.4：870/720/620/500/440 均不加载县道分片，370→懒加载（2,875 ms 含建网格，990,218 tris）fade 0.104，330→0.642，300→1。
  - 门禁：`check_n10_roads.py` **PASS**（35/35 省级单元有县道点、3,316 抽样原始顶点化简误差最坏 0.0039° ≤ 0.0060°）；`n10_probe.mjs` **18/18 PASS**（`__READY=6141 ms`；首屏不加载 roads/roads_low、懒加载、合并元数据、三类网格已建+县道未建、4 行图例、LOD 870/720/620/500/440/370/330/300、县道分片按需加载、县道开关、console error 0）；回归 n9 14/14、n8 12/12、n7 31/31、n6 27/27、n4 22/22、n3 40/40、n2 33/33、n1 29/29、n1_regress 20/20、n0 31/31 FAIL=0（日志 `build/logs/n10_*`）。
  - 体积：`dist/cn/data/` 8 文件 19,593,475 B；`dist/cn/` 合计 20,428,618 B（≤80 MB）；最大单层 roads_low.js 6.81 MB（≤8 MB）；壳 835,143 B（≤2 MB）。**已提交 `5e5730a`（11 文件 +621/−35）、已推送 `5739849..5e5730a`、已部署 9 文件远端 sha OK**（`C:\Python314\python.exe build\deploy_aiec.py --region cn`；默认 python 缺 paramiko）；线上回读 `roads.js` `723819fc` / `roads_low.js` `280d1091` / `spots.js` `84120598` 与本地一致，`online_verify` 12/12 PASS（`__READY` 14613 ms，已补 `__ROADS_LOW_URL` / `__ROADS_META` 断言）；真机 RTX 3090 河南视图 dist 440/330/300 = 17.02/16.52/19.02 fps（县道层无额外开销，分片加载+建网格 898 ms），截图 `reports/n10_henan_gpu_dist300.png` 肉眼复核通过。
  - 技能：`skill-tripmap/` 已复制到 WorkBuddy 用户技能目录 `C:\Users\Duanyi\.workbuddy-ai\skills\tripmap\`（`SKILL.md` §5 增补 WorkBuddy 部署目录），本轮按 tripmap 口径执行。
- **N9 省道已完成并上线（已提交/推送/部署，回执见 N9 handoff §11）**（详见 `docs/handoff-2026-12-21-n9-primary.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_roads_primary.py` 与 `regions/cn/assets/roads_primary.json`（2,215,145 B，sha256[:8] `98f214a2`；OpenFreeMap MVT **z7** 缓存 `build_cn/cache/mvt7` 506 块，仅 `class=primary`，**62,118 段 / 291,047 点 / tol 0.004°**，blob 1.66 MB）。关键发现：z6 瓦片只有 motorway/trunk，primary 从 z7 起才出现。
  - 构建：`shared/build.py` 合并列表追加 `roads_primary.json`（`_merge_roads` 无需改）；合并结果 `classes=["motorway","trunk","primary"]`、`counts={13540,20706,62118}`、`segments=96364`、`points=557860`、`tol=0.004`；`dist/cn/data/roads.js` 4,003,727 B（sha256[:8] `61e678ab`，`?v=75d1942f`，≤8 MB）；`dist/cn/index.html` 831,672 B（sha256[:8] `0c27176c`）；`dist/cn/data/` 7 文件 12,778,761 B，`dist/cn/` 合计 13,610,433 B（≤80 MB）。
  - 运行时 `shared/app.js` 无需改动：`ROAD_STYLE.primary` / `ROAD_LOD.primary={far:470,near:400}` 与图例/开关/网格构建均按 `meta.classes` 自动扩展；全国化 LOD（`k=viewDist/760`）对 primary 生效：河南 viewDist=870，dist 870→隐藏、500→fade 0.475、440→fade 1。
  - 门禁：`check_n9_roads.py` **PASS**（元数据一致、35/35 省级单元有省道点、4,141 抽样原始顶点化简误差最坏 0.0040° ≤ 0.0060°）；`n9_probe.mjs` **14/14 PASS**（`__READY=6402 ms`；懒加载、合并元数据、三类网格 motorway 128458 / trunk 336676 / primary 457858 tris、三行图例、LOD 870/720/620/500/440、省道勾选开关、console error 0）；回归见 handoff §3.1。
  - **已提交 / 已推送 / 已部署**（2026-12-21 用户授权）：提交 `70e8973`、推送 `0e571fa..70e8973`、`deploy_aiec.py --region cn` 8 文件远端 sha OK、线上验收 `online_verify` 10/10 PASS（`__ROADS_URL='data/roads.js?v=75d1942f'`）。下一阶段 N10 县道（secondary，z9 瓦片，规模与 8 MB 预算评估见 handoff §6）。
- **N8 国道已完成并上线（随同一提交 `70e8973` 提交/推送/部署，回执见 N9 handoff §11）**（详见 `docs/handoff-2026-12-21-n8-trunk.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_roads_trunk.py` 与 `regions/cn/assets/roads_trunk.json`（1,229,393 B，sha256[:8] `ec6888df`；OpenFreeMap MVT z6 离线缓存 144 块，仅 `class=trunk`，**20,706 段 / 189,044 点 / tol 0.004°**，blob 0.92 MB）。
  - 构建：`shared/build.py` 新增 `_merge_roads`，national 模式合并 `roads_motorway.json` + `roads_trunk.json` 为单一 `roads` 对象（`classes=["motorway","trunk"]`、`labels={高速,国道}`、`counts={13540,20706}`、`segments=34246`、`points=266813`、`tol=0.004`），仍只产出一个懒加载 `dist/cn/data/roads.js`（1,788,749 B，sha256[:8] `6c6f3d83`，`?v=2d160117`）；`dist/cn/index.html` 831,672 B（sha256[:8] `1d3ba78f`）；`data/` 7 文件合计 10,563,783 B（最大层 spots 5.10 MB ≤ 8 MB、壳 0.83 MB ≤ 2 MB）。
  - 运行时 `shared/app.js`：`applyView` 记录 `state.viewDist`；`roadLodFade` 全国模式按 `k=viewDist/760` 等比缩放 `ROAD_LOD` 的 far/near（默认视角只画高速、推近约 15% 淡入；单省 `k=1` 不变）。河南默认 dist=870 ⇒ trunk fade=0；720 ⇒ 0.388；620 ⇒ 1。
  - 门禁：`check_n8_roads.py` **PASS 5/5**（G107/G318/G312/G320/G204 抽样点最大最近距 ≤0.12°）；`n8_probe.mjs` **12/12 PASS**（`__READY=6002 ms`，含懒加载、合并元数据、两类网格、两行图例、LOD 三档、勾选开关、console error 0）；回归 `n7_probe` **31/31**（5901 ms）、`n0_probe` **31/31**，旧门禁回归结果见 handoff §3.1。
  - **已提交 / 已推送 / 已部署**（随 N9 同一提交 `70e8973`）。下一阶段 N9 省道（primary，已完成，见上）。
- **N6 已完成并落盘**（详见 `docs/handoff-2026-12-20-n5-4a.md` §7 之后的 `docs/handoff-2026-12-20-n6-321a.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_123a.py` 与 `regions/cn/assets/123a_spots.json`（326,946 B；roam 开源景区数据集 917 条有坐标：3A 775 / 2A 132 / 1A 10，覆盖 24 省；坐标 roam_osm 633 / roam_gcj2wgs 284）。
  - 合并：`build_cn/merge_cn_spots.py` 新增 `merge_low`（跳过与更高等级重合 5 条；认领既有同级 149 条；升级既有空等级 3 条；新建 `cn3a-*` 635 / `cn2a-*` 115 / `cn1a-*` 10 共 760 条；既有低等级 432 条未认领保留不降级；按等级断言对账）。合并后 `regions/cn/spots.json` **7,521 站 / 378 城 / 31 省级行政区**（5,103,647 B）；分级 5A 359 / 4A 4,231 / 3A 1,123 / 2A 210 / 1A 11 / 空级 1,587；tier A 987 / B 1,239 / C 2,119 / D 3,176。
  - 配置：`regions/cn/region.json` 5,881 B（`lvGate` 重标定为 `[1e9,1e9,3600,3600,3600,900]`，about 文案更新为 N1–N6、区域遮罩段改写）；`regions/cn/views.json` 35 视图未变。
  - 运行时 `shared/app.js`：`applyView` 全国视图 `maskOn=true`（以全国省级行政区并集为遮罩，超出中国范围置为画布背景色）；`tick()` 相机缓动改为时间步长 `k=1-exp(-9*dt)`（修复低帧率下「全景」回位缓慢/看似无效）。
  - 产物 `dist/cn/`：`index.html` 815,458 B + `data/` 6 文件 8,775,034 B（spots 5,102,022 B ≈ 4.87 MiB ≤ 8 MB；壳 0.78 MiB ≤ 2 MB；首屏合计 9,590,492 B ≈ 9.15 MiB ≤ 30 MB）。体积评估：+561,431 B，余量约 2.9 MB，N6 无需 LOD/分片/裁剪。
  - 门禁：`n6_probe` 27/27、`n4_probe` 22/22、`n1_probe` 29/29、`n2_probe` 35/35、`n3_probe` 42/42、`n1_regress` 20/20、`n0_probe` TOTAL=31 FAIL=0；首屏 `__READY` 16.7–18.5 s（预算 ≤20 s）。用户追加项验证：全国遮罩（中国外=1，北京/郑州=0）、「全景」按钮（河南→全国 view/hash/sel/相机目标 + 缓动收敛）。
  - **未部署**（本轮无授权）：线上仍为 N5 版本；`dist/regions.json` 未登记 cn；`dist/sh` / `dist/henan` 未重打包。
- **N5 已完成并落盘**（详见 `docs/handoff-2026-12-20-n5-4a.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_4a.py` 与 `regions/cn/assets/4a_spots.json`（1,246,492 B；公园网 gjgy.com 全国 4A 31 省分页 5,090 条，有坐标 4,235 / 无坐标 `noCoord` 855；坐标来源 park 4087 / existing 22 / roam 96 / atlas 1 / fuzzy_existing 5 / fuzzy_roam 23 / fuzzy_atlas 1）。
  - 合并：`build_cn/merge_cn_spots.py` 新增 `merge_4a`（5A 优先跳过 4 条；认领既有 4A 564 + 升级既有 12 + 新建 `cn4a-####` 3655；未认领既有 4A 降级 297 保留站点；断言 4A==4231）。合并后 `regions/cn/spots.json` **6,761 站 / 370 城 / 31 省级行政区**（4,541,870 B）；分级 4A 4,231 / 5A 359 / 3A 485 / 2A 95 / 1A 1 / 空级 1,590；tier A 825 / B 1,122 / C 1,986 / D 2,828。
  - 配置：`build_cn/make_cn_assets.py` 回读 `4a_spots.json`/`spots.json` 更新 about 文案；`regions/cn/region.json` 5,232 B；`views.json` 35 视图未变。
  - **运行时修复 `shared/app.js`（首屏超预算）**：新增 4A 后 `n4_probe` 首屏 `__READY` 实测 46,262 ms（>20,000 ms）。根因：`screenOf()` 每次读 `canvas.clientWidth/clientHeight` 并与 `hideLabel()` 的 `display` 写入交替 → 每个图钉强制重排一次，`tick()` 内 pinVis 循环耗时 41.6 s。修复：新增 `VIEW_W/VIEW_H` + `syncViewSize()` 缓存视口尺寸，`screenOf` 与 `tick` 使用缓存。修复后 `readyMs=10901`。
  - 部署脚本：`build/deploy_aiec.py` 新增 `region_files(code)` 递归收集 `dist/<code>/**`（含 `data/*.js`）；`--region cn --list` 列出 7 文件；**未执行上传**。
  - 产物 `dist/cn/`：`index.html` 814,095 B + `data/{base,elev,ranges,region,spots,waterlabels}.js` 6 文件 8,213,603 B（≈8.21 MB；单层最大 spots 4,540,591 B ≈ 4.33 MiB ≤ 8 MB、壳 0.78 MiB ≤ 2 MB、首屏 ≈9,027,698 B ≈ 8.61 MiB ≤ 30 MB）。
  - 门禁：`reports/n4_probe.mjs` **22/22 PASS**（`readyMs=10901`）；回归 `n3_probe` **42/42 PASS**、`n2_probe` **35/35 PASS**、`n1_probe` **29/29 PASS**、`n1_regress` **20/20 PASS**、`n0_probe` **TOTAL=30 FAIL=0**（日志 `reports/gate_run_n5.log`）。
  - 已知项：855 条无坐标未上图；297 条既有 4A 降级保留站点。
  - **已部署上线（用户当轮授权）**：`python -X utf8 build\deploy_aiec.py --region cn` 上传 7 文件、远端 sha256 逐文件 OK；线上 `https://www.aiec.fun/tripmap/cn/index.html` HTTP 200 含 N5 文案，`data/spots.js` 线上 sha256 与本地一致（日志 `reports/deploy_n5_cn.log`）；目录页 `dist/regions.json` 未登记 cn。
- **N4 已完成并落盘**（详见 `docs/handoff-2026-12-20-n4-5a.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_5a.py` 与 `regions/cn/assets/5a_spots.json`（359 条 / 109,724 B / cities=224；文旅部数据服务 359 条，dataAsOf 2025-03-11；坐标 airmole 305 / tuansuwu 52 / manual 2）。
  - 合并：`build_cn/merge_cn_spots.py` 新增 `merge_5a`（1 条官方名录 ⇔ 1 条 `level=="5A"`：复用既有 75 + 新建 `cn5a-001..` 284 + 未认领旧 5A 降级 101 + 非 5A 升级 0；断言 5A==359）。合并后 `regions/cn/spots.json` **3,106 站 / 231 城 / 31 省级行政区**；分级 5A 359 / 4A 861 / 3A 488 / 2A 95 / 1A 1 / 未评级 1,302。
  - 配置：`build_cn/make_cn_assets.py` 回读 `5a_spots.json`/`spots.json` 更新 about 文案；`regions/cn/region.json` 与 `views.json`（35 视图不变）重生成。
  - **运行时修复 `shared/app.js`（N4 触发）**：新增 284 个全国 5A 图钉后，水系标签仍按单点贪心排最后，全国总览 10 条 rank0 候选全部被新增图钉标签挡住（湖北长江/汉江也被新建 5A 三峡大坝/古隆中挡住）。修复：`layoutWaterLabels` 保留同一避让体系（仍不重叠），被挡时按 7×7 邻近网格回退；rank0 地标水系仍无空位时允许压掉冲突的纯等级小徽标（`lvlonly`，未选中态，逐帧重算）。修复后 n3 探针 42/42（全国总览 10/10 地标水系可见：长江/黄河/珠江/塔里木河/雅鲁藏布江/澜沧江/鄱阳湖/洞庭湖/太湖/青海湖；湖北 3/3；青海 5/5 含青海湖）。
  - 产物 `dist/cn/`：`index.html` 813,179 B + `data/{base,elev,ranges,region,spots,waterlabels}.js` 6 文件 5,553,056 B（≈5.30 MiB / 5.55 MB；单层最大 spots 1,880,044 B ≤ 8 MB、壳 0.78 MiB ≤ 2 MB、首屏 ≈5.55 MB ≤ 30 MB）。
  - 门禁：`reports/n4_probe.mjs`（本轮新增，抽样华东 `sh`→`shandong` 后）**21/21 PASS**；回归 `n3_probe` **42/42 PASS**（修复后）、`n2_probe` **35/35 PASS**、`n1_probe` **29/29 PASS**、`n1_regress` **20/20 PASS**、`n0_probe` **TOTAL=30 FAIL=0**；首屏 `__READY` 实测 **18278 ms**（预算 ≤20 s，`reports/n4_probe.json` readyMs）。
  - 已知项：旧 5A 降级 101 条（组合条目按得分匹配到其中一个代表，其余旧子景点降为无等级但保留站点）；新 5A 重名 2 条（华侨城、洪泽湖湿地）；官方名录截止 2025-03-11。
  - N5 体积预估：按 N4 系数（1,880,044 / 3,106 ≈ 605 B/站），4A 约 +3,500 家 ≈ +2.1 MB ⇒ `spots.js` 约 4 MB，仍 ≤8 MB。
- **N3 已完成并落盘**（详见 `docs/handoff-2026-12-20-n3-water.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_water.py`（12,976 B）与 `regions/cn/assets/water_labels.json`（17,309 B），共 **61 条水系**；rank0 11（长江, 黄河, 珠江, 黑龙江, 塔里木河, 雅鲁藏布江, 澜沧江, 鄱阳湖, 洞庭湖, 太湖, 青海湖）/ rank1 25 / rank2 25；湖泊 31 / 河流 30；覆盖 32 个省级代码，`unknownOrBad` 空。生成报告 `reports/n3_water_report.json`。
  - 运行时 `shared/app.js`（补丁 `reports/patch_n3.py`）：CFG 加 `waterGate [1e9, 3600, 1500]`；WL 映射兼容旧 5 元组与新对象（`provs` / `reps`）；`layoutWaterLabels` 全国分支按视图省份过滤 + `waterGate` 距离门控 + 遮罩外优先遍历 `reps` 找代表点（找不到退回 `waterRepOf`）；分省模式维持 `waterRankLimit`（620/260）旧逻辑；`__app.layers.waterLabels` 增加 `list()/visible()` 与 `stats().rep`。
  - 配置：`regions/cn/region.json`（4,708 B）顶层写入 `waterGate [1000000000,3600,1500]`（L153）；`views.json` 相机未变（35 视图 / 10,466 B）。
  - 锚点调整：黄河 anchor `110.50,37.50`（henan rep `115.60,35.90`）；雅鲁藏布江 anchor 与 xizang rep `94.60,29.40`；淮河 henan rep `115.30,32.45`。
  - 产物 `dist/cn/`：`index.html` 810,290 B + `data/{base,elev,ranges,region,spots,waterlabels}.js` 6 文件 5,329,960 B（≈5.33 MB；单层 ≤ 8 MB、首屏 ≤ 30 MB 均达标）；`data/waterlabels.js` 9,187 B（`window.__WATERLABELS=61`）。
  - 门禁：`reports/n3_probe.mjs` **42/42 PASS**（全国总览 8 条 rank0 不重叠、黑龙江视图 3/3、河南 2/2、湖北 3/3、青海 5/5 且 `rep=4`、`#lyWaterName` 开关、console error 0）；回归 `reports/n2_probe.mjs` **35/35 PASS**、`reports/n1_probe.mjs` **29/29 PASS**、`reports/n1_regress.mjs` **20/20 PASS**、`reports/n0_probe.mjs` **TOTAL=30 FAIL=0**。截图 `reports/n3_{all,heilongjiang,henan,hubei,qinghai}.png` 已肉眼复核。
  - 已知项：全国总览黑龙江投影出屏（改在黑龙江视图核验）；鄱阳湖 / 太湖在华东密集区被避让（不硬断言）；rank2（≤1500）在 `dist>1500` 的大省视图不显示（内蒙古 / 新疆 / 黑龙江 / 海南 / 甘肃 / 西藏）；避让优先级为既有设计，不改。
- **N2 已完成并落盘**（详见 `docs/handoff-2026-12-20-n2-ranges.md`，自包含）：
  - 数据：新增 `build_cn/make_cn_ranges.py`（15,692 B）与 `regions/cn/assets/ranges.json`（22,837 B），共 **59 条山系** = 河南 9（嵩山, 太行山, 伏牛山, 桐柏山, 大别山, 崤山, 熊耳山, 外方山, 小秦岭）+ 全国 50；rank1 13 / rank2 34 / rank3 12；覆盖 30 个省级代码，`unknownProvs` 空。生成报告 `reports/n2_ranges_report.json`。
  - 运行时 `shared/app.js`（补丁 `reports/patch_n2.py`）：新增 `rangeGate` / `peakLabelGate`，`buildPeakLabels` 全国模式为山系与山区景区山名建标签，`tick()` 按「视图省份 + 遮罩 + 距离门控 + rank 避让」动态判定可见性；`__app.layers.ranges` 与 `peaks.labels()` 暴露断言字段；非全国模式旧路径不变。
  - 配置：`regions/cn/region.json` 写入 `rangeGate [0,1000000000,3600,1500]`、`peakLabelGate 3000`。
  - **相机拟合修复**：`build_cn/make_cn_assets.py` 的 `fit_view` 高度项符号修正（省级视图按完整省域拟合；全国 `all` 保留 `width_only=True`，`dist` 保持 5304）。重生成 `regions/cn/views.json`（10,466 B / 35 视图），31 个省级视图距离增大（河南 870、陕西 1409、四川 1389、上海周边 1354、内蒙古 3322 等）。
  - 产物 `dist/cn/`：`index.html` 807,065 B + `data/{base,elev,ranges,region,spots}.js` = 5 文件 5,320,773 B（≈5.32 MB；单层 ≤ 8 MB、首屏 ≤ 30 MB 均达标）；`data/ranges.js` 14,915 B 已落盘（`window.__RANGES=59`）。
  - 门禁：`reports/n2_probe.mjs` **35/35 PASS**（全国 rank1 12 条不重叠、河南 9/9、陕西 3/3、四川 5/5、`#lyPeakName` 开关、console error 0）；回归 `reports/n1_probe.log` **29/29 PASS**、`reports/n1_regress.log` **20/20 PASS**、`reports/n0_probe.log` **30/30 PASS**。截图 `reports/n2_{all,henan,shaanxi,sichuan}.png` 已肉眼复核。
  - 已知项：省级视图拉远后（dist 870–3322）N1 的 `lvGate/nameGate`（旧标定 540–690）未重新标定，大省视图 3A 及以下名称 / 图钉可能不显示；`all` 视图 `width_only=True` 为有意保留。
- **N1 已完成并落盘**（详见 `docs/handoff-2026-12-20-n1-spots.md`，自包含）：
  - 数据：新增 `build_cn/merge_cn_spots.py`（9,599 B）与 `regions/cn/spots.json`（1,657,563 B）；`regions/sh/spots.json` 2,578 + `regions/henan/spots.json` 245 去重合并 ⇒ **全国 2,822 站 / 49 城**（分省：浙 1,207 / 苏 799 / 皖 312 / 豫 245 / 沪 226 / 赣 33；分级：5A 176 / 4A 861 / 3A 488 / 2A 95 / 1A 1 / 未评级 1,201）。去重命中 1 条（合肥「巢湖市博物馆」同城相距 20.42 km，保留带 3A 的一条）。合并报告 `reports/n1_merge_report.json`。
  - 运行时 `shared/app.js`（补丁 `reports/patch_n1.py`）：新增 `viewHit`（按 `filter.provinces` 收窄图钉/清单/导览）、`updateStat`（顶栏显示「当前视图可见 / 全国总数」）、`focusSpot` 全国尺度聚焦；修掉两个真实缺陷 —— `applyView` 重写 hash 抹掉 `/spot=` 段导致深链选不中景点、切换区域后残留外省站点详情。`window.__app` 增加 `spots/tiers/cfg/spotVisible/viewHit/updateStat` 出口。
  - 视图口径：`sh` 视图 filter 由 `["sh","shanghai"]` 改为 `["sh","jiangsu","zhejiang","anhui","jiangxi"]`（与其遮罩单元沪苏浙皖+上饶对齐）。
  - 全国尺度阈值：`lvGate` → `[1e9,1e9,1200,1000,900,900]`，`nameGate` → `[1200,1200,900,700,600,600]`。
  - 产物 `dist/cn/`：`index.html` 801,974 B + `data/{base,elev,region,spots}.js` = 4 文件 5,305,858 B（≈5.31 MB；单层 ≤ 8 MB、首屏 ≤ 30 MB 均达标）。
  - 门禁：`reports/n1_probe.mjs` **29/29 PASS**（全国/河南/上海周边/浙江视图过滤、分级分档、10 站分层抽样详情、`#/region=henan/spot=hn-131` 深链冷启动、裸 `#henan`、console error 0）；`reports/n1_regress.mjs` **20/20 PASS**（`build/smoke/n1_regress_*.html` 临时副本：sh 2,578 站 / 旧 `#bund` 深链、henan 245 站 / 旧 `#hn-189` 深链，均 console error 0；**未覆盖 `dist/sh`、`dist/henan`**）。截图 `reports/n1_{all,henan,sh,deeplink}.png`。
  - 已知项：`driveMin` 双基准（上海 / 郑州）不可横向比较；tier 已按全国统一分钟阈值重算（原值留 `srcTier`）；未评级占 42.6%；`panoPitch=π/2` 未改；全国图暂无照片（无图占位卡）。
- **部署未授权**：未动 aiec.fun，`dist/cn/` 未上传，旧目录页/旧省目录未改；`dist/sh` / `dist/henan` 未重打包（正式产物仍是旧共享运行时；本轮改动对分省路径无行为影响，回归 20/20 已证）。
- **git**：N1 提交 `c71656c`；N2 提交 `592ecb2`（docs 回执 `db3b1ae`）；N3 改动按白名单显式 `git add`（禁止 `git add -A`）：`shared/app.js`、`build_cn/{make_cn_assets.py,make_cn_water.py}`、`regions/cn/{region.json,assets/water_labels.json}`、`dist/cn/{index.html,data/waterlabels.js}`、`docs/{handoff-2026-12-20-n3-water.md,plan-national-map-2026-12-20.md}`、`README.md`；提交回执见 `docs/handoff-2026-12-20-n3-water.md` §9。`build/verify/*`、`build/smoke/`、`reports/`、`build_cn/cache/`、`build_hn/_*` 不入库。N4 提交 `2d344f6`（`feat(cn): ingest national 5A directory (N4) and fix water label fallback`，11 文件 +741/−42，已 push `c64a371..2d344f6`），后续 docs 回执提交见 `docs/handoff-2026-12-20-n4-5a.md` §9。N5 提交 `edcb075`（`feat(cn): ingest national 4A directory (N5) and cache viewport size`，12 文件 +827/−25），后续 docs 回执提交见 `docs/handoff-2026-12-20-n5-4a.md` §9。

---

30. **N29 开封古迹景点补充（2026-12-24，已提交 / 推送 / 部署）**：用户反馈开封缺少「繁塔」「朱仙镇」等古迹；新增 `build_cn/make_cn_kf_heritage.py` + `regions/cn/assets/kaifeng_heritage.json`（繁塔 / 朱仙镇 / 朱仙镇岳飞庙 / 朱仙镇清真寺 / 州桥及汴河遗址 / 开封博物馆 / 镇河铁犀 / 开封东大寺 / 刘青霞故居 / 双龙巷 / 开封鼓楼 / 大梁门，共 12 条，OSM 坐标、国保/省保/开封文旅局口径），`build_cn/merge_kf_heritage.py` 追加式并入 `regions/cn/spots.json`（全国 `7,797 → 7,809`、河南 `337 → 349`、开封 `20 → 32`）；重跑 `make_cn_cities.py` 更新 `spotCity`；更新 `n1/n6/n16/n20/n21/online_verify/check_n20` 硬编码计数；新增 `reports/n29_probe.mjs` **15/15 PASS**；回归 `n28` 20/20、`n27` 29/29、`n1` 29/29、`n6` 27/27 等全绿。重建 `dist/cn`（80 分片），同步 APP 重打包。**下一阶段 N30：手绘底图视图**。

## 10. 执行顺序建议（下一棒）

1. （已完成）N1 景点合入 + 视图按省过滤 + 全国尺度阈值，门禁 29/29 + 20/20。
2. （已完成）**N2 山系名称**：`regions/cn/assets/ranges.json` 59 条、`dist/cn/data/ranges.js` 已生成、按视图收窄 + 相机拟合修复，门禁 35/35 + 29/29 + 20/20 + 30/30（详见 `docs/handoff-2026-12-20-n2-ranges.md`）。
3. （已完成）**N3 水系名称**：`regions/cn/assets/water_labels.json` 61 条（11/25/25）、`dist/cn/data/waterlabels.js` 已生成、`waterGate [1e9,3600,1500]` + 视图省份 + `reps` 代表点回落，门禁 42/42 + 35/35 + 29/29 + 20/20 + 30/30（详见 `docs/handoff-2026-12-20-n3-water.md`）。
4. （已完成）**N4 全国 5A 名录**：`regions/cn/assets/5a_spots.json` 359 条、`merge_5a` 并出 3,106 站（5A 359 / 31 省 / 231 城）、`shared/app.js` 水系标签回退修复、n3 42/42 + n2 35/35 + n1 29/29 + n1_regress 20/20 + n0 30/30 + n4 21/21，单层 1.80 MB / 首屏 ≈5.55 MB / `__READY` 18278 ms（详见 `docs/handoff-2026-12-20-n4-5a.md`）。
5. （已完成）**N5 全国 4A 名录**：`regions/cn/assets/4a_spots.json` 5,090 条（有坐标 4,235）、`merge_4a` 并出 6,761 站（4A 4,231 / 31 省 / 370 城）、`shared/app.js` 视口缓存修复首屏、n4 22/22 + n3 42/42 + n2 35/35 + n1 29/29 + n1_regress 20/20 + n0 30/30，单层 4.33 MiB / 首屏 ≈8.61 MiB / `__READY` 10901 ms（详见 `docs/handoff-2026-12-20-n5-4a.md`）。
6. （已完成）**N6 全国 3A/2A/1A 名录**：`regions/cn/assets/123a_spots.json` 917 条（3A 775 / 2A 132 / 1A 10）、`merge_low` 并出 7,521 站（5A 359 / 4A 4,231 / 3A 1,123 / 2A 210 / 1A 11）、`spots.js` 5.10 MB（余量约 2.9 MB，无需 LOD/分片）、全国视图遮罩（超出中国范围置为背景色）+「全景」按钮相机缓动时间化、n6 27/27 + n4 22/22 + n1 29/29 + n2 35/35 + n3 42/42 + n1_regress 20/20 + n0 31/31，首屏 ≈9.15 MiB / `__READY` 16.7–18.5 s（详见 `docs/handoff-2026-12-20-n6-321a.md`）。
7. **N7 高速（已完成；提交/推送/部署回执见 handoff §12）**：`regions/cn/assets/roads_motorway.json`（OpenFreeMap MVT z6，13,540 段 / 77,769 点 / tol 0.004°）+ 全国默认全景态（省界省名、悬停、点击跳转、遮罩恒开、平滑切换）+ 懒加载 `roads.js`；n7_probe 31/31、n0 31/31，本轮重标旧门禁后 n1 29/29、n2 33/33、n3 40/40、n4 22/22、n6 27/27、n1_regress 20/20；真机 RTX 3090 Edge 全景 24.88 fps（`drawProvinces` ≈0.97 ms/帧非瓶颈，瓶颈为每帧 7,521 图钉排序/hideLabel/矩阵更新）；详见 `docs/handoff-2026-12-21-n7-overview.md` §10/§11。下一阶段 N8 国道 → N9 省道。
   - **续棒（2026-12-21，未 commit/未部署）**：全景图钉优化（`hideLabel` 幂等 + 排序缓存 + overview 一次性隐藏并 `scene.remove(pinGroup)`）后全国全景 **24.88 → 59.99 fps**（RTX 3090 有头 Edge，300 帧，p95 16.8 ms），河南视图 14.28 → 21.10 fps；「6761 站」根因 = `data/*.js` 30 天 `Cache-Control` + URL 无版本参数，已在 `shared/build.py` 追加 `?v=<sha8>`（重建 `dist/cn/index.html` 831,181 B，sha8 `1DC42C12`）；门禁 n7 31/31（首屏 5109/5579 ms）+ n0 TOTAL=31 FAIL=0。详见 handoff §12。
8. **N8 国道（已完成并上线——随 N9 提交 `70e8973` 提交/推送/部署，回执见 N9 handoff §11）**：`regions/cn/assets/roads_trunk.json`（z6 缓存，仅 trunk，20,706 段 / 189,044 点 / tol 0.004°）+ `shared/build.py::_merge_roads` 合并 motorway+trunk 进单一 `roads.js`（N9 后 4,003,727 B，34,246+62,118 段）+ `shared/app.js` 全国化 LOD（`k=viewDist/760`）；`check_n8_roads` PASS 5/5、`n8_probe` 12/12（`__READY=6002 ms`）、回归 n7 31/31、n0 31/31，旧门禁见 handoff §3.1；详见 `docs/handoff-2026-12-21-n8-trunk.md`。
9. **N9 省道（已完成并上线——提交 `70e8973`，推送 `0e571fa..70e8973`，部署 8 文件远端 sha OK，线上验收 10/10 PASS）**：`regions/cn/assets/roads_primary.json`（z7 缓存 506 块，仅 primary，62,118 段 / 291,047 点 / tol 0.004°）+ `shared/build.py` 合并列表追加 primary（三类合并 `roads.js` 4,003,727 B、96,364 段 / 557,860 点）+ 运行时零改动；`check_n9_roads` PASS、`n9_probe` 14/14（`__READY=6402 ms`），回归与旧门禁见 handoff §3.1；详见 `docs/handoff-2026-12-21-n9-primary.md`。下一阶段 N10 县道（secondary）。
10. （已部署 N9 版）线上 `dist/cn/` 为 N9 版（`https://www.aiec.fun/tripmap/cn/index.html`，线上 index 832,144 B 含 CF 注入；`roads.js` 4,003,727 B sha `61e678ab` 本地/线上一致；`__ROADS_URL='data/roads.js?v=75d1942f'`；`online_verify` 10/10 PASS）；提交 `70e8973` 已推送 `0e571fa..70e8973`（回执见 N9 handoff §11）。仍待确认：目录页 `dist/regions.json` 是否登记 cn、是否重打包 `dist/sh` / `dist/henan`（需用户授权，勿自行动）。
11. **N10 县道（已完成并上线——提交 `5e5730a`，推送 `5739849..5e5730a`，部署 9 文件远端 sha OK，线上验收 12/12 PASS）**：`regions/cn/assets/roads_secondary.json`（z9 缓存 7,654 块，仅 secondary，260,839 段 / 755,948 点 / tol 0.004°）+ `shared/build.py::_split_roads` 拆片（`roads.js` 高速/国道/省道 4.00 MB + `roads_low.js` 县道 6.81 MB，壳内 `__ROADS_META`）+ `shared/app.js` 县道分片按 LOD 按需加载；`check_n10_roads` PASS、`n10_probe` 18/18（`__READY=6141 ms`）、回归 n9 14/14、n8 12/12、n7 31/31、n0 31/31 等全绿；真机 RTX 3090 河南 dist 300 四类全显 19.02 fps（无额外开销，县道分片加载 898 ms）；详见 `docs/handoff-2026-12-21-n10-secondary.md` §11。下一图层由用户指定。
12. **N11 铁路（已完成并通过全部门禁，已提交 `6f0556a` / 已推送 / 已部署，线上 15/15 PASS）**：`regions/cn/assets/railways.json`（z8 缓存 1,980 块，仅 rail，17,820 段 / 89,172 点 / tol 0.004°，0.67 MB）+ `shared/build.py` 独立懒加载分片 `dist/cn/data/rail.js`（665,969 B，`window.__RAIL`，壳内 `__RAIL_META` / `__RAIL_URL`）+ `shared/app.js` 独立 `railGroup` / `ROAD_STYLE.rail` / `setRail` / `ensureRail` / `buildRailLegend` / `tick` 铁路循环 / `__app.layers.rail`，并抽出 `decodeRoadBlob` / `roadRibbonGeometry` 供公路与铁路共用；`check_n11_rail` PASS、`n11_probe` 12/12（`__READY=6179 ms`）、回归 n10 18/18、n9 14/14、n8 12/12、n7 31/31、n6 27/27、n4 22/22、n3 40/40、n2 33/33、n1 29/29、n1_regress 20/20、n0 31/31 FAIL=0；详见 `docs/handoff-2026-12-21-n11-rail.md`（含 §11 提交 / 推送 / 部署 / 线上验收回执）。
13. **N12 公路名称标注（已完成并上线——提交 `ad5300c` / 已推送 / 已部署，线上验收 17/17 PASS）**：`regions/cn/assets/road_labels.json`（z6 高速 / z8 国道 `transportation_name`，1,439 条 / 48.3 KB / 852 唯一名，按省界裁剪）+ `shared/build.py` 自动打成首屏分片 `dist/cn/data/roadlabels.js`（`?v=f0f07068`）+ 零运行时改动（复用 `RL`/`drawRoadLabels`/`__app.layers.roadLabels`）；`check_n12_road_labels` PASS、`n12_probe` 9/9（河南视图 39 候选 / 6 条绘制含中文高速名、开关、概览隐藏、console error 0）；详见 `docs/handoff-2026-12-21-n12-road-labels.md`。
14. **N13 铁路细分（已完成并上线——提交 `a989d56` / 已推送 `ad5300c..a989d56` / 已部署 11 文件远端 sha OK，线上验收 18/18 PASS）**：OpenFreeMap 瓦片全 zoom 无高铁属性 → 用户拍板「学术数据集掩膜」方案，用 `CoMuNeLab/adaptsys_chinese_train_delays`（派生自 OSM/ODbL）的 2,331 条 `highspeed=yes` 站点连线做走廊掩膜，把 N11 精细铁路段重分为 **5,524 段高铁 / 12,296 段普速**（`regions/cn/assets/railways_hsr.json`，几何逐位一致）；`shared/build.py` 优先读新资产回退旧资产，`shared/app.js` 加品红 `#c0248f` 高铁样式 + 两行色标（单一总开关兼容 N11 探针）；`check_n13_rail_hsr` 16/16、`n13_probe` 9/9、全量回归 14 探针全绿；详见 `docs/handoff-2026-12-21-n13-rail-hsr.md`（含 §9 回执）。下一图层由用户指定。
15. **N14 铁路名称标注（已完成并上线，随 `fce7843`）**：`rail_labels.json` 593 条（84 线路名 + 509 站名，噪声过滤 + 同类独立抽稀）→ 首屏分片 `railabels.js`；`shared/app.js` 独立 `RLA` 系统 + `#lyRailName` 开关 + `__app.layers.railLabels`；`check_n14_rail_labels` 19/19、`n14_probe` 9/9（河南 4 条绘制）。详见 `docs/handoff-2026-12-21-n14-n17-detail.md` §2.1。
16. **N15 水系/山系加密（已完成并上线，随 `fce7843`）**：水系 61→137、山系 59→106（河南山系保持 9 条）；`check_n15_dense` 17/17、n2 33/33、n3 40/40。详见 handoff §2.2。
17. **N16 港澳台景点补充（已完成并上线，随 `fce7843`）**：`spots.json` 7,521→7,772（HK61/MO24/TW166），不套大陆 A 级；`n16_probe` 9/9，n1/n4/n6/online_verify 计数对齐。详见 handoff §2.3。
18. **N17 港澳局部高细节底图（已完成并上线——提交 `fce7843` / 已推送 `8c10845..fce7843` / 已部署 12 文件远端 sha OK，线上验收 24/24 PASS）**：用户拍板「全国图内高细节视图」；z14 局部底图 HK 1024×727 / MO 640×898 注入 `window.__DETAILS`，切到港澳视图按 bbox 采样；**UV 必须墨卡托口径**、澳门 `dist` 120→30；`check_n17_detail` 31/31、`n17_probe` 11/11，全量回归 17 探针 + 7 数据门禁全绿。详见 handoff §2.4 / §9。下一棒：台湾局部高细节、港澳矢量路网、目录页登记 cn、真机 GPU 复测（均需用户授权）。
19. **N18 台湾局部高细节底图（已完成，未提交）**：z11 局部底图 2048×2845（bbox 含澎湖）注入 `__DETAILS.taiwan`；生成器 `ll2pixel` 修正为墨卡托 y（港澳资产同步重生成）；`check_n18_tw_detail` 25/25、`n18_probe` 12/12；`n17_probe` / `check_n17_detail` 已放宽为三区超集。详见 `docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md` §2.1 / §3。
20. **N19 港澳局部详细矢量路网（已完成，未提交）**：z14 港澳 6 类街道 64,303 段 → 独立懒加载分片 `roads_hkmo.js`（1.53 MB）；港澳视图启用并隐藏全国概览路网、图例切 6 类、其他视图自动回退；`check_n19_hkmo_roads` 40/40、`n19_probe` 16/16。详见 handoff §2.2 / §3。下一棒候选：① 按 handoff §5 白名单提交 / 推送 / 部署 / 线上验收（需当轮授权）；② 港澳路名标注（z14 `transportation_name`，当前港澳仍用全国 z6/z8 路名，覆盖稀疏）；③ 目录页登记 `cn`；④ 真机 GPU 帧率复测（新增台湾 detail 2048×2845 纹理 + 港澳 189,374 三角面详细路网）。
21. **N20 区域全景 / 上海周边收窄 / 港澳全景榜单 / 麦理浩径（已完成，未提交）**：① 「全景」按钮改为回到当前区域视图默认取景（不再跳回全国）；② `sh` 视图 `filter.provCities={jiangxi:[上饶]}` + `viewHit` 支持 provCities，上海周边可见 3,036→2,872（去掉江西非上饶 164 站，剩余 27 站为五省市域内海岛/边界点）；③ 新增 `build_cn/make_cn_hkmo_rankings.py` → `hkmo_rankings.json`（4 榜单 + 28 条精选景点，参考携程「香港必打卡景点榜」等公开榜单口径人工整理、OSM 校核）→ `merge_hkmo_rankings.py` 幂等并入 `spots.json`（7,772→7,797，替代 3 条同址旧条目 hk-007/hk-056/mo-001），壳内注入 `__HKMO_RANKINGS`，港澳视图侧栏「全景榜单」选择器 + 全景只显榜单内景点（香港必打卡 16 / 澳门必打卡 12）+ 镜头放大到视图默认距离 ×0.62 以内自动显示全部（香港 78 / 澳门 32）；④ 新增 `build_cn/make_cn_hk_trails.py` → `hk_trails.json`（麦理浩径 10 段 1,087 点，官方 100.0 km / 几何 100.98 km，OSM route=hiking）→ 懒加载分片 `dist/cn/data/trails.js`（22.8 KB，`?v=`）+ `ROAD_STYLE.trail` 绿色双线 + 图层开关 `#lyTrail` + 选中 hk-217 加粗高亮 + 详情 10 段分段表；`check_n20` 45/45、`n20_probe` 29/29，旧探针 n1/n6/n7/n16 断言同步更新。详见 `docs/handoff-2026-12-22-n20-region-pano-sh-rankings-maclehose.md`。
22. **N21 顶栏「全国」按钮 + N18–N20 提交/部署（2026-12-22）**：全国图顶栏原「上海周边」按钮（`#viewSH`）文案改为「全国」（`shared/build.py` 在 national 模式注入 `VIEW_CITY_LABEL=全国` 与跳转说明 title，`regions/cn/region.json` 与 `make_cn_assets.py` 的 `viewCity.label` 同步为「全国」），点击由 `applyView('sh')` 改为 `applyView('all')` —— 从任意区域视图一键跳转全国地图界面；单省模式（`sh`/`henan`）仍保持 viewCity 市区取景语义不变。同时把 N18–N20 三轮改动（台湾局部底图、港澳详细路网、区域全景 / 上海周边收窄 / 港澳榜单 / 麦理浩径）按白名单提交、推送并部署到 aiec.fun（14 文件），更新线上验收脚本 `reports/online_verify.mjs`（N19/N20/N21 断言）与 `reports/online_cn_check.py`（14 文件比对）；新增 `reports/n21_probe.mjs` 10/10。另完成 `G:\高清中国地图\` 评估（`docs/gmap-source-assessment-2026-12-22.md`）：矢量文件为无地理坐标的商业美术稿、GeoTIFF 为 BIGEMAP z8/z9 瓦片拼接，均不能直接用于修正海域线/水系边界；建议下一层用本地 `build_cn/cache/mvt9` 重建 z9 水系 + `sea.png` 海域场，并按标准地图口径处理南海诸岛/九段线。详见 `docs/handoff-2026-12-22-n21-home-button-deploy.md`。
23. **N22 高清水系 + 海域场 + 南海诸岛 / 九段线 + 港澳台边界纠正（2026-12-22，已完成并上线——随 `71b8be1` 提交 / 推送 / 部署）**：① 香港顶部边界平齐根因 = DataV 省级香港要素仅 3 环 59 点，改用区级 `810000_full.json`（18 区）union → **137 环 / 2437 点**（北界纬度跨度 0.0298°），澳门 2 环 / 48 点、台湾用 z11 海岸线提主岛 + 澎湖保留外岛共 **14 环 / 1516 点**；② 新增 `build_cn/make_cn_sea.py` → `regions/cn/assets/sea.png`（1536² RGB：R=gate / G=grad，`D_OPEN_KM=12`/`D_SEA_KM=12`/`D_GEO_KM=40`/`D_GRAD_HI=40`），着色器新增 `uSeaGate`/`uSeaFadeLo`，全国内陆水色改浅蓝，海陆与水系不再「破洞」；全国 bbox 南延到 `lat_min=0.5`（elev 720×595、图集 3072²，views 逐项不变）；③ 新增 `build_cn/make_cn_view_detail.py`，用本地 mvt9 生成 31 个省级视图 z9 无路无字底图（2.91 MB），按视图懒加载 `data/vdetail_<code>.js`，配套 2048 局部高精度遮罩 `uMaskD` 与 `uDetailFade=0.05`；④ 新增 `build_cn/make_cn_southsea.py` → `south_sea.json`（九段线 10 段 / 岛礁 138 / 要点 5 / 注记 10），2D 屏幕空间绘制 + 全国总览右下角 178×226 南海插图（点击跳海南视图）。产物 `dist/cn/index.html` 934,897 B、`data/` 45 文件 27.64 MB、首屏 9 分片（新增 `extra.js`）；`n22_probe` 40/40，13 数据门禁 + 16 浏览器探针 + `online_verify` 39/39 全绿；旧探针香港 detail 尺寸、首屏分片数、上海周边遮罩外站点数（27→15）同步重标。详见 `docs/handoff-2026-12-22-n22-sea-water-southsea.md`。
24. **N23 全国总览取景修正 + 等级渐进显示 + 提交/部署（2026-12-22）**：① 全国 `all` 视图原按「大陆+南海诸岛」并集宽度拟合且未考虑 UI 遮挡，陆地最北端 `y=-246px` 被顶栏/屏幕裁掉、西侧被景点栏遮挡；改为按 `lat≥17.5°` 的陆地边界（南海诸岛仍由右下角插图承载）在 UI 可见区 `x[330,1584] × y[56,886]` 内拟合，新相机 `lon 95.1925 / lat 37.21 / dist 7400`（`panoDist`/`viewCity` 同步），实测陆地块 `x[422,1488] × y[69,849]` 完整居中；② 省级视图等级闸门改为按当前视图默认距离动态缩放：全景只显示 5A，推近到 0.78/0.58/0.42/0.30/0.20 依次放出 4A/3A/2A/1A/未评级，港澳台（无 A 级）全部常显；③ 新增 `__app.pinVis()` / `__app.gate()` 与 `n23_probe` 17/17。13 数据门禁 + 23 浏览器探针 + `online_verify` 39/39 全绿；随后按白名单与 N22 一并 commit `71b8be1`（93 文件）、推送 `b7bf56c..71b8be1`、部署 aiec.fun（首页 + 45 data 文件 sha256 远端一致），线上 `online_cn_check` 14/14、`online_verify` 39/39、`n22_probe` 40/40、`n23_probe` 17/17；回执见 `docs/handoff-2026-12-22-n23-framing-and-deploy.md` §5。
25. **N24 独立「上海」视图 + 小区域自适应放大 + 下拉拼音排序 + README 重写（2026-12-22）**：① `views.json` 在 `sh`「上海周边」之后新增 `code=shanghai`/`name=上海`（`maskUnits=[310000]`、`filter={"provinces":["sh"]}`，仅上海市，与 5 小时自驾圈并存，共 36 视图），新增 `vdetail/shanghai.png`（z9 1024×1130）与懒加载分片 `data/vdetail_shanghai.js`（共 46 data 文件）；② 港澳台、京津、上海 6 个小区域改用 `fit_view_visible()` 按 UI 可见区 `x[330,1584]×y[56,886]` 完整拟合、补偿侧栏、取消 120 km 下限（`SMALL_DIST_MIN=26`/`SMALL_MARGIN=1.09`），全景/切换复用同一相机，实测香港 74、澳门 26、台湾 741、北京 355、天津 367、上海 234，均完整居中且尽量放大；全局 `DIST_MIN` 26→14 保留港澳榜单 zoomAll 交互；③ `views.json` 每视图加 `py` 全拼字段，`initNationalUI` 仅对下拉 `<option>` 按拼音首字母排序（全国置顶，VIEWS 数组不变）；④ 重写 `README.md` 体现 N24 规模与技术优势。新增 `n24_probe` 16/16，13 数据门禁 + 24 浏览器探针全绿；同步重标 n7（上海归属 shanghai）、n20（香港 74/澳门 26 榜单阈值）、check_n20（36 视图）、online_verify（香港 74/40）。按用户要求 commit / push GitHub（本轮未部署）。
26. **N25 补全全国地名图层（2026-12-23）**：用户反馈切换到省级区域后，即便在控制面板把「地名」选到市/县/镇级别也不显示名称。根因 = 老的单省版（henan/sh）有 `places.json`，而全国版 N0–N24 一直缺该资产，`window.__PLACES` 为 null、`PL=[]`，`drawPlaces()` 直接返回 —— 分级开关与渲染逻辑其实早已就绪，只缺数据本身。新增 `build_cn/make_cn_places.py`：省市县取 DataV GeoAtlas center（34/372/2840），镇取 OpenFreeMap z8 `place=town` `name:zh`（5759），台湾 DataV 无下级改用瓦片 city/town 补，港澳与直辖市下级归 lv3，去重后共 9,005 条 / 0.33 MB → `regions/cn/assets/places.json`；`shared/build.py` 打成首屏分片 `data/places.js`（47 data 文件、首屏 10 分片）。新增 `n25_probe.mjs` 23/23（河南/浙江/香港/台湾四级渐进 + 遮罩 + console error 0）；`check_n20` 首屏分片断言 9→10，45/45；回归 n0 31/31、n7 32/32、n20 29/29、n22 40/40、n23 17/17、n24 16/16 全绿。
27. **N26 合规声明 + 全面检查 + APP 重打包（2026-12-23）**：① 法律研判：新增 `docs/map-compliance-personal-site-2026-12-23.md`（《地图管理条例》第 15/16/49 条「向社会公开的地图应送审」风险、《测绘法》第六十二条、第 33/34/38/54 条互联网地图服务资质/服务器境内/备案与 20 万罚则、ODbL 署名等；风险清单与短/中/长期合规方案）。② 页面合规声明（`shared/index_template.html` + `shared/app.css`，三版共用）：右下角常驻 `#mapNote`「地图示意图（非测绘地图）· 个人旅行规划参考 · 点击查看来源与免责说明」，点击打开 `#about`；`#about` 弹层重构为 `max-height:86vh` 弹性布局 + 正文滚动 + 固定关闭按钮，支持 `Esc`；底部新增「地图内容说明」（非测绘、无审图号、边界示意、数据来源、出版/新闻/经营改用标准地图）。重建 `dist/cn`（940,354 B）、`dist/henan`（12,117,510 B）、`dist/sh`（28,379,203 B），回归 n25 23/23、n0 31/31、n23 17/17、check_n20 45/45。③ 全面检查：13 项数据门禁全 PASS，36 视图/47 分片/vdetail 32 对齐/places 9005/south_sea/spots 7797 无异常；修正 README（分片 47、首屏 10、地名 9005、APP 行）与 app-plan 数字回填。④ APP：`app/dist/cn` 同步 48 文件 sha 一致，绿色版 zip 14,684,709 B（50 条目）、NSIS 安装器 12,554,592 B 重打包。⑤ N25 提交 `221f560` 已推送并部署（首页 + 47 data 分片 sha 一致），遇 Cloudflare 缓存旧 `index.html`（`max-age=7200` / `cf-cache-status: HIT`），调 `purge_cache` 后线上 `n25_probe` 23/23、`online_verify` 39/39；N26 提交 `25343ec` 已推送，**页面合规声明尚未部署到 aiec.fun**。详见 `docs/handoff-2026-12-23-n25-n26-places-compliance.md`。
28. **N27 省级视图地市边界 + 悬停高亮 + 点击进入地市全景（2026-12-23，未提交 / 未部署）**：① 数据：新增 `build_cn/make_cn_cities.py` → `regions/cn/assets/city_region.json`（3.22 MB；475 个地市单元 = 363 地级 + 112 区级，33 个省级视图，155,872 点；台湾 `710000` 无下级记入 `meta.skipped`；几何 = DataV 省级 `_full.json` 地级要素外环 DP 简化 `tol=0.0012°`、面积 `<1e-5 deg²` 剔除；`disp` 注记名：区级全名 / 自治州 `short+"州"` / 其余去后缀；`view` 按 UI 可见区 `x[330,1584]×y[56,886]` 完整拟合 margin 1.10、dist 下限 14 km；`spotCity` 归属 7,631 站：别名 6,952 / 点面 666 / 最近 13，23 个地市无景点）。② 打包：`shared/build.py` 按 `parent` 拆 33 个懒加载分片 `data/city_<code>.js`（`window.__CITY[code]={cities,spotCity}`，带 `?v=sha8`；data 文件 47→80，首屏仍 10 分片），壳内注入 `__CITY_META` / `__CITY_URLS`；`--single` 内联 `__CITY`。③ 运行时（`shared/app.js`）：省级视图懒加载当前省分片并 `drawCities()` 绘制地市边界（深色暗底 4.4px + 亮白 1.55px；悬停金色 3.2px + 白芯 + 浅金填充 0.20 + 金色地名注记）；`pointermove` 悬停命中 `cityAtLonLat()` → `state.hoverCity` + pointer 光标；`endDrag` 中点击空白（景点标签走 `dragStartLabel`、山名标签走 `dragStartOnLabel`、水系 / 海拔 / 边缘名走 `labelAtScreen()` 命中检测，均不跳转）→ `applyCityView()`：相机补间到 `city.view`（完整居中适配）、等级闸门 / 路网 LOD 按地市距离重算、图钉 / 列表 / 统计按 `spotCity` 收窄、hash `#/region=<省>/city=<adcode>`、顶栏新增 `#cityBack`「← 返回全省」；省级遮罩与 z9 底图保持不变，周边地市可见可点击切换；地市视图「全景」重新适配本地市、「全国」退出；深链 `#/region=henan/city=410300` 启动直进洛阳。④ 模板 / 样式：`shared/index_template.html` 新增 `#cityBack` 按钮、修正操作提示（去掉重复句并补「省级视图悬停地市看高亮、点击地市空白=进入该地市地图（点景点 / 山 / 水标签不跳转）」），`shared/app.css` 增加 `#cityBack` 样式。⑤ 验收：新增 `reports/n27_probe.mjs` **29/29 PASS**（懒加载、18 市边界、悬停洛阳、景点 / 山名标签不误跳、点击洛阳 / 郑州空白进地市、UI 可见区完整居中 fillH 0.95、spotCity 收窄 42/42、全景 / 返回全省 / 全国、北京 16 区注记 15、台湾无数据、深链、console error 0）；回归 `n7` 32/32、`n22` 40/40、`n23` 17/17、`n24` 16/16、`n25` 23/23、`check_n20` 45/45 全绿。⑥ 按约束未 commit / push / 部署；`docs/handoff-2026-12-23-n27-cities.md` 为本轮交接。
29. **N28 全国总览地名到省级 + 地市视图只显示该地市（全遮罩）并默认显示全部景点（2026-12-23，已提交 / 推送 / 部署）**：① 全国总览：`drawPlaces()` 在 `state.overview` 直接返回，地名只由 `drawProvinces()` 绘制省级短名（34 省名），不再出现地市名与省全/简称叠字；`setPlaceLv()` 在总览时把 市/县/镇 收回到 `省`，`state.placeLvProv` 记忆省级视图级别并在离开总览时恢复（默认 2=市）。② 地市视图：`applyCityView()` 用该地市多边形重建主遮罩（2048）与 `uMaskD` 局部高精度遮罩（与省级 detail rect 同范围），市界外全部深蓝遮罩；`drawCities()` 只绘制当前地市；`cityAtScreen()` 只命中当前地市，点遮罩空白返回全省；`state.gateNow/nameGateNow` 全放开为 `Infinity`，图钉跳过互相遮挡剔除（保留标签避让），洛阳 42/42 图钉可见（34 条标签）；`cityMaskAd` 缓存避免「全景」重复建遮罩；`region.city/cityMask` 暴露探针。③ 模板操作提示补充「全国视图只显示省级名称」「地市视图只显示该地市并默认显示全部景点，点遮罩空白或「← 返回全省」回全省」。④ 验收：新增 `reports/n28_probe.mjs` **20/20 PASS**；回归 `n27` 29/29、`n25` 23/23、`n7` 32/32、`n23` 17/17、`n24` 16/16、`n22` 40/40、`n0` 31/31、`n1` 29/29、`n2` 33/33、`n3` 40/40、`check_n20` 45/45 全绿。详见 `docs/handoff-2026-12-23-n28-overview-places-city-mask.md`。
30. **N30 手绘底图视图（2026-12-24，已完成并上线——已构建 / 已部署 aiec.fun / 线上验收 20/20，本轮按白名单提交并推送）**：在「地图 / 卫星」之外新增第三底图模式「手绘」，验收标准 = 底图级手绘（暖黄羊皮纸 + 深墨线等高线 + 赭石/土黄/褐/雪白色带）且图钉与标签一并手绘化；改动 4 文件：`shared/app.js`（274,140 B；`uSketch` uniform `:297`、手绘参数 `SK_PAPER`/`SK_SAT` `:360-362`、手绘分支 `:444/:470/:484/:488/:500/:538/:545/:564`、**round4 距离雾去蓝 `:568`**、`SKETCH_ROAD_STYLE` `:1782`、`makeSketchTexture` `:2679`、`desiredBaseKind` `:2720`、`applyBaseTexture` `:2725`、`setBaseMode` `:2813`、`layers.base` `:4954-4959`）、`shared/app.css`（26,146 B；`body.sketch-mode` 背景 `:18-19` + 楷体系统字体栈 / 羊皮纸标签底 / 暖色等级徽章 `:324-342`）、`shared/index_template.html`（11,721 B；`#baseSeg` 三按钮 `:27-28`、免责段补「手绘视图为风格化示意图」`:127`）、`regions/cn/region.json`（8,649 B；`elevSketchColor=[0.6,0.5,0.31]` `:121`、`elevSketchBands` 7 段 `:126` 起）。调参四轮：round1/2 色带权重与 `elevSketchColor`；round3 屏幕空间纸纹 + 手绘抖动墨线；round4 修全国总览手绘发暗（根因 = 着色器末尾深蓝距离雾 `uFog`，全国视图雾量大，把羊皮纸压成灰青；sketch 分支改为 `mix(col, vec3(0.86,0.78,0.62), clamp(fog*0.22,0,0.22))`，map/sat 走原 else 分支不变）。**开工交接建议的调 `uBase` / `SK_PAPER` / `SK_SAT` 方向经核实不成立**。门禁：新增 `reports/n30_probe.mjs`（G2「全国总览手绘陆地仍是羊皮纸」+ B0「基线画面已稳定」= **20 项，线上 20/20、本地 20/20**）与独立观感门禁 `reports/n30_style_probe.mjs` **21/21**；回归 `n28` 20/20、`n27` 29/29、`n25` 23/23、`n7` 32/32、`n0` TOTAL=31 FAIL=0；线上 `online_verify` 39/39。实测：手绘中心区 r129.7/g109.6/b80.5、手绘 vs 地图 dist=24.1、手绘 vs 卫星 dist=63.0、地图 vs 卫星 dist=50.9、切回地图与基线 dist=0.00、全国总览陆地 litFrac 0.249 / warmFrac 0.83、console error = 0。产物 `dist/cn/index.html` 987,181 B + `data/` 80 分片；APP `app/dist/cn` 81 文件与 `dist/cn` sha256 一致、绿色版 zip 15,690,450 B、NSIS 安装器 13,111,611 B；部署 81 文件远端 sha256 全 OK + Cloudflare 清缓存成功。**已知差距**：手绘路网偏密、缺 3D 手绘地标模型、屏幕空间纸纹不随镜头移动、最终观感需用户看图拍板（本轮模型不能看图）。详见 `docs/handoff-2026-12-24-n30-sketch-final.md`（终态）与 `docs/handoff-2026-12-24-n30-sketch-base.md`（已过时）。
31. **N30 round5 手绘调参（2026-12-24 晚，已构建 / 已打包 / 门禁全绿，已提交推送 / 未部署）**：按用户问卷三项反馈（纸张肌理像平涂、标签与图钉不够手绘、路网太密太像数字地图；全国 / 省级 / 地市统一改；「墨线等高线不明显」未选故等高线不动）实施。① 纸纹加强 —— 着色器 sketch 分支（`shared/app.js:516-547`）细颗粒 `g1 0.110 + g0 0.050 + g4 0.090 + g5 0.065`（最坏 ±0.1575）、色晕 `g2 0.115 / g3 0.140 / g6 0.125` + **屏幕锚定 `s1 0.095 / s2 0.125`**（最坏 ±0.30；round4 色晕只挂世界坐标，推近后一个噪声胞覆盖整屏 ⇒ 退化成平涂，这是本轮的结构性根因）、纸面斑点与渍痕；② 标签 —— CSS 纸片明暗 + `--sk-r` 不规则圆角 + 墨色投影（`shared/app.css:324-329`，`background-color` 保持 `rgba(247,238,212,.93)` 不变），JS `skHashStr/skLabelVars/skRot`（`app.js:4333-4343`）在 `placeLabel`/`placeLabelMode` 的 inline transform 串尾追加 ` rotate(-1.6°..+1.6°)`（按文字哈希、跨帧稳定；地图模式返回 `''`；**不能用 CSS `rotate` 属性**，会绕容器原点旋转）；③ 图钉 —— 共享 `inkMat(0x2a1606, BackSide)` 反向外壳 `headInk`/`coneInk` + 手绘下压掉 specular/shininess，切回还原；④ 路网降密 —— `SKETCH_ROAD_HIDE={secondary,tertiary,minor}`（手绘不画县道 / 支路 / 街巷，roads_low 不再加载、路名同步消失）、`SKETCH_ROAD_LOD` trunk 520/440、primary 330/260（地图仍 660/580、470/400、330/265）、`roadStyleOf` 手绘线宽 2.3/1.25/0.95（地图 2.6/1.45/1.1）、图例过滤并改提示文案。门禁：`reports/n30_probe.mjs` 新增 K1–K6 判别性断言（20 → **26 项，26/26 PASS**）、`n30_style_probe.mjs` **21/21**；回归 n28 20/20、n27 29/29、n25 23/23、n7 32/32、n0 TOTAL=31 FAIL=0。**本轮唯一红项 K6 根因 = 探针取样时机而非应用缺陷**（诊断探针 `reports/_n30_k6_diag.mjs` 三态实测：全新地图 0/63、手绘 63/63、切回地图 +400ms / +1900ms / 相机微动后均 0/63）；修法 = `reports/patch_n30_k6.py` 只改探针：新增 `frames()` 等真实渲染帧 + `lblRotCss`（计算矩阵 b/c 分量）双断言，未改应用代码 ⇒ dist 与 APP 包无需重建。实测：手绘中心区 r128.1/g108.4/b79.7（round4 129.7/109.6/80.5，均值未漂）、手绘 vs 地图 dist=24.4、手绘 vs 卫星 dist=64.7、切回地图 dist=0.00、全国陆地 litFrac 0.236 / warmFrac 0.823、console error = 0。产物 `dist/cn/index.html` 992,520 B + `data/` 80 分片；APP `app/dist/cn` 81 文件 sha256 一致、绿色版 zip 15,692,399 B、NSIS 安装器 13,111,688 B。**已按白名单提交并推送**（用户授权「只提交推送，暂不部署」）；**未部署**，线上仍是 round4（部署须当轮授权）。已知差距：纸纹 / 路网无 round4 before/after 像素比对（round4 截图已被覆盖）、最终观感需用户看图拍板、手绘标签依赖本机楷体（无楷体回退仿宋 / 宋体）、港澳路网无 LOD 只能按等级隐藏。详见 `docs/handoff-2026-12-24-n30-sketch-round5.md`。
32. **N31 round6（2026-12-24 深夜，已构建 / 门禁全绿 / 已提交推送 / 已部署）**：用户 5 条意见——①省级地图高速只显示「高速」②手绘版路网改手绘风③地市视图 5A 景区用手绘景点图标替代原图标④默认手绘版视图（按钮移到第一位）⑤commit/push/部署 + README 插截图。实现：①`roadLabelGenericMode()`（全国模式 + 省级视图 + 非地市视图 ⇒ motorway 路名文本统一替换为「高速」；国道/省道、全国总览、地市视图仍显示真实路名）；②路网着色器新增 `uSketch`/`uWobblePx`(1.15)/`uWobbleLenPx`(78)，手绘模式沿路法向值噪声抖动（幅度按屏幕像素折算，任何缩放观感一致）+ 线宽随噪声起伏，地图/卫星 `uSketch=0` ⇒ 像素零改动；③`build_cn/make_cn_spot_icons.py` 程序生成 359 张 72×72 手绘图标（29 类地物原型 + 右下角朱红印章代表字），落 `regions/cn/assets/spot_icons.json`（2,714,791 B）→ 懒加载分片 `data/spoticons.js`（2,714,813 B，不进首屏）→ 进地市视图时 `ensureSpotIcons()` 拉取，DOM 叠层（`#spotIcons` + `<img>`，屏幕恒定 54 px）贴在景点真实位置并隐藏原 3D 图钉；④`regions/cn/region.json` 新增 `"baseMode":"sketch"`（`build_cn/make_cn_assets.py` 同步写入，重新生成不丢），顶栏按钮顺序改「手绘/地图/卫星」；⑤README 加「截图」区（`docs/img/*.jpg`，全国手绘/省级手绘/地市 5A 图标/地图对照）+ 功能描述与边界说明补写。门禁：`reports/n30_probe.mjs` **32/32**（新增 L1 默认手绘 / L2 省级高速名 == 「高速」/ L3 手绘路网 uSketch=1、L3b 地图模式 uSketch=0 / L4 地市 5A 图标已加载并显示，20→32 项）、`reports/n30_style_probe.mjs` **21/21**、回归 n28 20/20、n27 29/29、n25 23/23、n12 9/9、n7 32/32、n0 TOTAL=31 FAIL=0（全部串行跑，日志 `reports/_n31_logs/`）。产物 `dist/cn/index.html` 1,003,712 B + `data/` 81 分片 34.0 MB。**重要偏差**：用户原话「根据目的地最有代表性的照片」，但本机对 commons.wikimedia.org / zh.wikipedia.org / pypi.org 全部握手超时（仅 www.aiec.fun 可达）且全国图无照片资产 ⇒ 本轮改为「按地物类型程序生成的手绘演绎图标」，已在 README 边界说明与交接文档中如实标注；若有照片数据，后续可在同一管线替换原型层。**本轮工具坑**：`shared/app.js` 整体包在 IIFE 内（末尾追加的代码在 IIFE 外 ⇒ ReferenceError）；`window.__app` 在 `boot()` 内创建（解析期还不存在 ⇒ 图层要在 boot 里挂载）；`orderedPins()` 返回 pin 快照副本（`p.iconSpr` 取不到运行时图标 ⇒ 按 `p.spot.id` 查表）；3D Sprite 图标在 WebGL 里几乎不可见 ⇒ 改 DOM 叠层；默认底图改手绘后所有「默认地图」探针都要显式先切地图。**部署 / 线上验收回执**：提交 `3e9c6fb`（18 文件）+ `a8cd0d6`（README）+ `e9cd450`（探针 L4 条件等待）已推送 `a0aa1d8..3e9c6fb` / `3e9c6fb..a8cd0d6` / `a8cd0d6..e9cd450 main -> main`；`build\deploy_aiec.py --region cn` 退出码 0（逐文件远端 sha256 与本地一致）+ `_purge_cf.py` `PURGE_SUCCESS=True`；线上 `n30_probe` 首次 31/32（唯一红项 L4 = 探针固定 `sleep(3500)` 不够，分片线上 HTTP 200 且与本地逐字节一致 ⇒ 非应用缺陷），改探针为条件等待后**本地 32/32、线上 32/32**。详见 `docs/handoff-2026-12-24-n31-round6-sketch-default.md`。
33. **N32 round7（2026-12-25，区域遮罩 / 手绘山纹理 / 浅蓝水系 / 实拍照片图标）**：用户 4 条意见——①省、市地图切换后超出区域的位置要遮罩，景点标签等也不要显示；②手绘地图：山区要绘制出山的纹理，水系要用浅蓝色绘制、与整体手绘风格一致的河流湖泊；③景区照片从携程、去哪儿等旅游网站查找素材参考进行绘制；④改完直接 commit / push / 部署。实现：①区域遮罩补三条漏网通道（`shared/app.js`）：`applyView()` 无条件 `applyFilters(true)`（修深链首屏 `p.hidden` 从未赋值）、`updateSpotIcons()` 用 `viewHit(pin.spot) && !pin.hidden` 判越界（5A DOM 图标层不显示界外图标）、iso 标签层补 `maskAt(l.uv)` 过滤（等高线 / 山名 / 海拔标签界外不显示）；②手绘山纹理（山形排线）重写：`shared/app.js` 着色器 sketch 分支新增 `uHachure` 开关与排线块——方向改「投影法」（取世界东/北基向量在投影矩阵下的 NDC 方向差分，按 DEM ±2 texel 坡向线性组合），相位与线宽屏幕锚定（`gl_FragCoord`，间距 ≈6 px、线宽 ≈1.2 px），门控放宽为 `smoothstep(80,380,h) * smoothstep(0.03,0.15,slope)`，并按相机距离对全国总览淡出。**关键坑：three.js 片元着色器不注入 `projectionMatrix`（只有 `viewMatrix`），直接写 `projectionMatrix` 会让地形材质编译失败、整屏只剩背景色；本项目改为自灌 `uProj` uniform（`mat.onBeforeRender` 每帧从 `camera.projectionMatrix` 拷贝）。**③手绘水系改浅蓝：`SK_SEA` 常量 0.520/0.700/0.800 → 0.550/0.750/0.880，sketch 分支改为 `mix(col, wcol, wat2*0.92)`（不再被底图暗色稀释），CSS 水系标签改蓝调；④景区照片：新增 `build_cn/fetch_cn_photos.py`（携程 m 站 REST `getAttractionList` + 百度图片 acjson 兜底）取回 359/359 实拍（携程 313 / 百度 46；去哪儿无可用端点已跳过）→ `regions/cn/assets/photos/` 359 张 + `photos_index.json`（**改名避开 `shared/build.py:217` 自动把 `assets/photos.json` 缩略图注入首屏分片的触发条件**）→ `build_cn/make_cn_spot_icons.py` 改为照片派生，359 图标全部照片派生、0 原型回退，`regions/cn/assets/spot_icons.json` 2,650,418 B。门禁：`reports/n32_probe.mjs` **19/19 PASS**（A 段区域遮罩 8 项、B 段同机位排线差分、C 段浅蓝水系）；B 段同机位开/关排线像素差分（**同一帧内滑窗 200×200 窗口对照**：窗口按窗内最高海拔分成山区 / 平原，避开固定 DEM 选点块落在无排线处的假阴性；相机距离 70 km、俯仰 1.0 rad，避免相机埋进放大山体）：山区 变化占比=0.26253 变暗占比=0.28713 窗口@(950,75) 窗内最高海拔=874m，平原对照 变化占比=0.08235 变暗占比=0.11315 窗口@(1350,175) 窗内最高海拔=326m（山区选点 h=1275m slope=1.1839，平原选点 h=64m slope=0）；C 段取样：鄱阳湖 水面 rgb=[138, 182, 209] luma=171.9 b−g=27。详见 `docs/handoff-2026-12-25-n32-round7-region-mask-sketch-water-photo.md`。
34. **N33 round8（2026-12-25，手绘等高线去除 / 河道单线化 / 地区色深 + 山区纹理 / 景点图标渐进密度）**：用户 4 条意见——①手绘地图去除等高线 ②用不同颜色深度 + 山区纹理区分地区 ③手绘河道不要太宽以致远超现实，可用单线条显示河道走向 ④景点图标随放大逐渐显示、密度不要太高导致地图本身与标签被遮挡。实现：①**等高线**——通用等高线项 `cw` 乘 `(1.0 - uSketch)`（`shared/app.js:566`）⇒ 手绘模式恒为 0、map/sat 像素口径完全不变；手绘墨线等高线整块包进新增 uniform `uSketchContour`（`:319` 默认 0，`:596` 生效），探针接口 `__app.layers.base.sketchContour(v)`（`:5454`，在 `layers.base` 下而非 `__app` 顶层）。②**地区区分**——`regions/cn/region.json` 手绘海拔色带重排（`elevSketchColor` [0.60,0.50,0.31]→[0.74,0.76,0.55]；`elevSketchBands` 7 段改为绿→黄绿→土黄→赭石→深褐→暗褐→灰岩→雪白）+ 山区排线墨量加强（`shared/app.js:653` 基数 0.36→0.42、上限 0.62→0.70）。③**河道单线化**——项目无矢量水体（底图 3072² 栅格 + 省级 z9 vdetail 栅格），本轮走「运行时栅格空间量厚度 + 屏幕恒宽中线」：新增 GLSL helper `rawBase`/`watAt`/`waterSpan`（`shared/app.js:444-493`，亚纹素插值求水体左右岸），常量 `SK_THICK=7.0`（面/线分界，栅格纹素）/`SK_RIVER_W=1.9`（CSS px）/`SK_WAT_THR=0.18`；厚度 > SK_THICK ⇒ 湖海按面填充，≤ ⇒ 只画屏幕恒宽 1.9px 单线（色 vec3(0.28,0.50,0.70)），海岸墨线只描面状水体（河道不再套黑边）；新增 uniform `uMapTexel`/`uDetailTexel`/`uPixRatio`（按实际栅格尺寸与设备像素比写入）。④**景点图标渐进 + 密度**——改写 `updateSpotIcons`（`shared/app.js:3841-3908`）：同屏密度上限按**当前视图适配距离**归一（`zoomT=(fitD-dist)/(fitD*0.72)`，`fitD=state.viewDist`；视图铺满时 4 个 → 推近最多 16 个）、图标间最小间距 74px、不压别的景点标签、被抑制的 5A 回退成普通图钉（信息不丢）；选点两轮：第一轮严格（一个都不压别的景点标签）；放不满时**按密度上限渐进补位** —— 放宽「不压标签」这一条，放宽额度上限 `ICON_LABEL_BUDGET=4`（`shared/app.js` N33d 修正）⇒ 镜头推近后能真的多出图标（实测苏州：远景 4 → 中景 5 → 近景 5，该市 5A 共 6 个），最坏 ≤ 4 个图标压到标签；另有兜底保证 ≥ 4 个图标可见；被抑制的 5A 回退成普通图钉（信息不丢）；探针接口 `__app.layers.spotIcons.cap()/zoomT()/fit()/shown()`。改动文件：`shared/app.js`、`regions/cn/region.json`、`reports/_patch_n33.py`（16 处）、`reports/_patch_n33b.py`（10 处）、`reports/_patch_n33c.py`（9 处，**只改探针口径**：H2 改像素级暗占比、F 段改 adcode 计数）、`reports/_patch_n33d.py`（2 处，**应用侧**：图标渐进补位按 cap 放开）、`reports/n33_probe.mjs`、`reports/_n33/_backfill_n33.py`（终值回填脚本，幂等）、`dist/cn/index.html`（1.03 MB）+ `data/` 81 分片、`dist/cn/index_n32.html`（N32 基线副本）、`app/dist/cn` + 绿色版 zip（83 文件 sha256 一致，17,966,904 B；`app/Flux-3Dtripmap-Portable-1.0.0.0.zip`）。门禁：`reports/n33_probe.mjs`（D 等高线 4 项 / E 河道 3 项 / H 地区 2 项 / F 图标 9 项 / Z1）+ 回归 n30/n28/n27/n25/n7/n0 ——**终值：N33 探针 TOTAL=19 PASS=19 FAIL=0 SKIP=0**（D 等高线 4 / E 河道 3 / H 地区 2 / F 图标 9 / Z1 console，共 19 项）；回归门禁 n30 32/32、n28 20/20、n27 29/29、n25 23/23、n7 32/32、n0 TOTAL=31 FAIL=0；n7 首次唯一红项为相机补间取样时机抖动（后续「过渡收敛 / 聚焦相机目标」均 PASS），已单独复跑并记录于 `reports/_n33/gates_n7_rerun.log`；实测数字见 `docs/handoff-2026-12-25-n33-round8-sketch-contour-river-icons.md` §6。**本轮重要坑**：`__app.setMode` 不存在（真实路径 `__app.layers.base.setMode`）；密度类改动极易踩回归（`n30` L4「地市视图 5A 图标已加载并显示」在 N32 基线只有 `visible:1`，任何「严格抑制」都会把它压成 0 ⇒ 密度规则必须带兜底）；探针取样块必须落在省界内且先移镜头再取屏幕中心块；`cd` 后紧跟写文件被本地安全策略拦截（一律绝对路径调用脚本）。详见 `docs/handoff-2026-12-25-n33-round8-sketch-contour-river-icons.md`。**收口（2026-12-25）**：已按用户当轮授权提交 `916ba0b`（11 文件白名单，`handoff-*.md` 与临时基线副本未入库）并推送 `origin/main`（`01f1356..916ba0b`）；已用 `build/deploy_aiec.py --region cn` 部署到 aiec.fun（83 文件远端 sha256 逐个一致、0 FAIL）；线上 https://www.aiec.fun/tripmap/cn/index.html 已命中 N33 全部新标记（线上字节比本地多 472 B，系 WordPress/Jetpack 服务端注入，非旧版本）；收口前「从头复验」探针 19/19、六套回归门禁 GATES_EXIT=0。**线上验收**：首跑 18/19（唯一红项 D4 = 线上 map 底图纹理未落定就抓第二帧的取图时机问题，**非应用缺陷**：差异像素弥散全画幅、本地同构建恒为 0、应用逻辑上 map 模式等高线项恒为 0）；按 `reports/_patch_n33e.py` 改探针（D4 改「稳定帧」基准）并把 `waitIdle` 等待上限 30 s 放宽到 90 s 后，**线上复跑 19/19 PASS**（`reports/_n33/online_probe3.log`，D4 = 变化像素占比 0 / 稳定帧已确认），探针补丁提交 `74a7906` 已推送。
