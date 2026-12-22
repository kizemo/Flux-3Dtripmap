# Handoff · 2026-12-22 · N22 高清水系 + 海域场 / 南海诸岛 + 九段线 / 港澳台边界纠正

> 自包含交接文档。本轮完成四件事：① 港澳台行政区边界用区级 / 底图海岸线重建，**香港顶部（北界）不再平齐**；② 全国图首次注入 `sea.png` 海域场，海陆与水系分色正确；③ 31 个省级视图接入 z9 高清水系底图（按视图懒加载），并配套 2048 局部高精度遮罩与边缘淡出；④ 南海诸岛 / 九段线 / 10 条注记 + 全国总览右下角南海插图。全量回归 **13 数据门禁 + 15 浏览器探针全绿（含线上 39/39）**。本轮**未 commit / 未 push / 未部署**。

## 0. 接力 prompt（仅当需要新开会话时复制）

```text
请先完整阅读以下四份文档（均为完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n22-sea-water-southsea.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/gmap-source-assessment-2026-12-22.md`，充分掌握项目背景、当前进度与下一阶段计划后，按 handoff §9 的建议推进下一层；未经授权不得 commit / push / 部署，提交范围与约束以 handoff 为准。
```

## 1. 香港顶部边界平齐：根因与修正

- **根因**：`regions/cn/assets/admin_region.json` 的香港单元来自 DataV 省级 `100000_full.json` 的香港要素，仅 **3 环 / 59 点**（主岛 49 点），北部与深圳接壤的折线被简化成近似直线；澳门同样只有 1 环 / 6 点，台湾省级边界 14 环 / 135 点且海岸线粗糙。
- **方案**：新增 `build_cn/make_cn_admin_detail.py`，在 `make_cn_assets.py::gen_admin()` 末尾调用 `refine_units(units)`，把三个单元替换为：
  - 香港：DataV **区级** `810000_full.json`（18 区）→ shapely `unary_union` + `buffer(0)` + `simplify(0.0003°)` → **137 环 / 2437 点**；`HK_TOL=0.0003`、`HK_MIN_AREA=1e-7`。
  - 澳门：DataV 区级 `820000_full.json`（8 堂区）→ **2 环 / 48 点**；`MO_TOL=0.0002`。
  - 台湾：`tw_detail.json`（z11 2048×2845 无路无字底图）水色判据 + `cv2.findContours` + `approxPolyDP(0.8px)` 提主岛 / 澎湖各岛，并保留底图外 8 个小岛（钓鱼岛 / 兰屿 / 绿岛等）→ **14 环 / 1516 点**。
  - 元数据写入 `meta.detailRefine` 与 `boundaryNote`；`--check` 可只校验不写盘。
- **验收**：`n22_probe` 用「北部 10% 纬度带的 distinct 纬度跨度」量化平齐问题：旧版近似直线，新版 **0.0298°**（22.5591 → 22.5293）；香港视图 `maskAtGeo(114.12,22.52)=0`（境内可见）、`maskAtGeo(114.10,22.56)=1`（深圳侧压暗）；截图 `reports/_n22_xianggang.png` 北界已随深圳河弯曲。

## 2. 海域场 `sea.png`（解决「海=破洞 / 湖河=破洞」）

- **新增** `build_cn/make_cn_sea.py`：从 `atlas_clean.jpg` 水色掩膜生成 RGB 双通道场，输出 `regions/cn/assets/sea.png`（**1536×1536 / 111.5 KB**，R=海域闸门 gate、G=海→内陆渐变 grad）与 `sea.json`。
- **算法**（与单省版 `build_hn/make_sea.py` 同口径）：降采样 `DOWN=2`（≈4.2 km/px）→ 开放水域核心（离岸 > `D_OPEN_KM=12 km` 且面积 ≥ `CORE_MIN_FRAC=0.02`×最大核心）→ 欧氏生长 `D_SEA_KM=12` → 测地 chamfer 生长 `D_GEO_KM=40` → 膨胀 `GATE_DILATE_PX=2` → `grad=clip(geod/40,0,1)`。不连通水面 grad=1。
  - **`D_OPEN_KM` 必须 > ~3 px**：首版用 4 km 时，1–2 px 宽河道自身 `d_coast≈4.2 km` 被误判为开放核心，鄱阳湖 / 洞庭湖 / 洪泽湖被吞成海；改 12 km 后恢复。
  - `gate = dilate(sea_s | (wide & geod<=40), 2)`：闸门必须覆盖整条渐变带；z9 水系中粗网格没解析到的小河 gate=0，着色器用 `max(grad, 1-gateMix)` 把它们强制 fade=1 按内陆水处理。
- **运行时**（`shared/app.js` 片元着色器）：新增 uniform `uSeaGate`（全国=1 / 单省=0）、`uSeaFadeLo`（全国=0.2 / 单省=0.3462）；`gateMix=mix(1,seaGate,uSeaGate)`、`fade=smoothstep(uSeaFadeLo,1,max(grad,1-gateMix))`、`seaAmt=wat*gateMix*(1-fade)`、`alpha=(1-m)*(1-seaAmt)`；内陆水色在全国模式混到 `(0.667,0.827,0.875)`（底图浅蓝），避免窄河被涂成深海蓝 / 透明。
- **bbox 南延**：`make_cn_assets.py` 的 `BBOX.lat_min` 18 → **0.5**（z6 行 20–31，实际 `lat_bot=0`，`lon 67.5–135`，`lat_top=55.776573`）；`elev.json` 变 **720×595**，`atlas_clean.jpg` / `atlas_sat.jpg` 变 **3072×3072**。重建后 `views.json` / `region.json` 与旧值**逐项相同**（`all`: lon 104.299 / lat 31.9513 / dist 5304）。
- **探针取值**：南海 / 东海 / 渤海 / 黄海 / 琼州海峡等 `[gate,grad]=[1,0]`；杭州湾 `[1,0.35]`、长江口 `[1,0.101]`；太湖 / 鄱阳湖 / 洞庭湖 / 洪泽湖 / 青海湖 `[0,1]`；`gateFrac=0.3363`、`waterFrac=0.3767`。

## 3. z9 高清水系底图（31 个省级视图懒加载）

- **新增** `build_cn/make_cn_view_detail.py`：读本地 `build_cn/cache/mvt9/9_{x}_{y}.pbf`（OpenFreeMap/OSM ODbL，补了 214 块边缘瓦片，现约 7,868 块），按 `buildProvIndex` 的遮罩单元并集外扩 7% 定 bbox，宽 1024、按墨卡托比例定高（≤2048），渲染 **z9 无路无字底图**（配色同 `atlas_clean`：LAND/WATER/LANDCOVER/LANDUSE/PARK，64 色 PNG），每瓦片只解码一次、按 `DRAW_ORDER` 绘制，`ProcessPoolExecutor` 并行。
  - 产物 `regions/cn/assets/vdetail/<code>.png` **31 张 / 2.91 MB**（henan 1024×978、jiangsu 1024×950、zhejiang 1024×985、hainan 1024×1859、neimenggu 1024×814…）+ `vdetail.json`（每视图 `{bbox,width,height,file,fade:0.05}`，meta `{zoom:9,margin:0.07,width:1024,hMax:2048}`）。
  - `SKIP = all/xianggang/aomen/taiwan`（港澳台仍用各自的 z14/z11 内联 detail）。
- **构建注入**（`shared/build.py`）：每个视图一个懒加载分片 `dist/cn/data/vdetail_<code>.js`（`window.__VDETAIL[code]={bbox,width,height,fade,png:dataURL}`，带 `?v=sha8`），加入 `LAZY`，**不进首屏 `<script>`**；壳内另注入 `__VDETAIL_META`（清单）与 `__VDETAIL_URLS`（URL）。首屏分片由 8 个增至 **9 个**（新增 `extra.js` 承载 `window.__SEA`）；`dist/cn/data/` 共 **45 文件 / 27.64 MB**，首屏合计 10.72 MB。
- **运行时**：`detailMeta(code)` 统一查 `__DETAILS || __VDETAIL_META`；`applyDetail()` 无内联 png 时动态插入分片 `<script>`，加载完成后递归启用（`state.vdetailLoading[code]` 防重复，约 1–2 s）；新增 `uDetailFade`（省级 0.05、港澳台 0）做 bbox 边缘淡出。
- **局部高精度遮罩**：`buildMaskTexture(units,{rect})` 在 detail bbox 内绘制 2048 局部遮罩 → `uMaskD`/`uMaskDOn`/`maskStateD`；片元着色器在 detail 矩形内用 `uMaskD` 替换 `mCur/mPrev`。**时序必须「先全国遮罩、再局部遮罩」**，否则 detail bbox 外（如台湾视图钓鱼岛、河南邻省）会全部露出。探针需 `waitForTimeout ≥ 2500 ms`，否则分片未加载会误判 detail.active=false（不是 bug）。
- **效果**：河南 / 江苏 / 浙江 / 广东截图 `reports/_n22_{henan,jiangsu,zhejiang,guangdong}.png` 中河网为清晰浅蓝，省外被遮罩压暗，detail 边缘无可见接缝。

## 4. 南海诸岛 / 九段线 / 插图

- **新增** `build_cn/make_cn_southsea.py` → `regions/cn/assets/south_sea.json`（**24.0 KB**）：
  - `dashes` **10 段**（DataV `100000_full.json` 无名要素 `adchar=JD`，按面积排序，各段 22–40 点）。
  - `islands` **138 个** `{r,c,a,g}`（海南单元 `cy<17.5` 的 129 环 + 广东东沙环礁 1 + 台湾外岛 8 并排除澎湖），按面积降序。
  - `points` **5 个**要点（曾母暗沙 / 黄岩岛 / 永兴岛 / 钓鱼岛 / 赤尾屿）；`labels` **10 条**（南海、东沙/西沙/中沙/南沙群岛 + 5 个要点）。
  - 已下载 `460300.json` / `460300_full.json`（三沙市）作备用，**未入库**。
- **构建 / 容器**：`shared/build.py` 在壳首屏注入 `window.__SOUTHSEA=…`；`shared/index_template.html` 在 `#geo` 后加 `<canvas id="southSeaInset" …>`；`shared/app.css` 追加右下角 `178×226` 样式（`bottom:76px; z-index:12`，hover 高亮）。
- **运行时**（`shared/app.js` 新增 `drawSouthSea(w,h)` + `drawSouthSeaInset()`）：
  - 九段线在 **2D 叠加画布屏幕空间**绘制（暗底描边 + 暖红主线，恒定 3.4–5.5 px，随镜头略加粗），不读遮罩 ⇒ 全国视图海南遮罩外（lat<16.6）的段仍可见。
  - 岛礁多边形填充 + 细描边；屏幕长边 <2.2 px 的改画 1.5–3 px 圆点；海南视图另画 5 个要点圆点。全国总览 + 海南视图均绘制注记（海南视图字号 ×0.88，「南海」大字下移 46 px 避让），按屏幕位置做简单矩形避让。
  - 显示范围 `SS_VIEWS=['all','hainan']`；其他视图隐藏。卫星模式沿用同一 2D 叠加（不依赖底图纹理）。
  - 插图仅在**全国总览** `state.overview` 显示：独立 Mercator 简化投影（X/Y 独立缩放以填满方框，否则南海纵向跨度大、横向窄会压成一条线），画海南/台湾等陆地、九段线、岛礁点与 7 条注记；**点击插图 `applyView('hainan')`**（已由 `n22_probe` 实测）。南海视图自动隐藏插图。
  - 探针接口 `window.__app.southSea`：`present/dashes/islands/islandGroups/points/labels/views/visible()/stats()/atScreen()/dashList()/islandList()/labelList()/pointList()/inset()/insetBox()`。
- **注意**：`admin_region.json` 的海南省 460000 多边形覆盖南海诸岛部分岛礁但不含永兴岛（DataV 简化丢失），因此海南视图中这些点的地形底图仍是海色；2D 叠加层独立绘制岛礁 / 注记，表现与标准地图插图一致。若要让永兴岛等也参与地形遮罩，需另加小环（本轮未做，避免扩大改动面）。

## 5. 构建产物（2026-12-22，`py -3 -X utf8 shared/build.py cn`）

| 路径 | 大小 / sha8 |
| --- | --- |
| `dist/cn/index.html` | 934,897 B / `54452376` |
| `dist/cn/data/` | 45 文件 / 27,643,319 B |
| 首屏 9 分片合计 | 10,718,200 B（≤30 MB） |
| 最大单片 `roads_low.js` | 6,814,619 B（≤8 MB） |
| `regions/cn/assets/sea.png` | 114,179 B / `e06f419b` |
| `regions/cn/assets/south_sea.json` | 24,554 B / `cdca2773` |
| `regions/cn/assets/admin_region.json` | 430,757 B / `b9e28b95` |
| `regions/cn/assets/elev.json` | 571,340 B / `4bf5c75f` |
| `regions/cn/assets/atlas_clean.jpg` | 537,121 B / `3e94d16c` |
| `regions/cn/assets/atlas_sat.jpg` | 1,498,207 B / `7bd9f470` |
| `regions/cn/assets/hk_detail.json` | 197,167 B / `2526af76` |
| `shared/app.js` | 233,698 B / `01ef70f1` |
| `shared/build.py` | 28,128 B / `aa41e91f` |

新增生成脚本：`build_cn/make_cn_admin_detail.py`（9,426 B / `f79b6f95`）、`build_cn/make_cn_sea.py`（9,193 B / `440816c7`）、`build_cn/make_cn_view_detail.py`（11,289 B / `10b29b47`）、`build_cn/make_cn_southsea.py`（6,185 B / `67cc18ef`）。

## 6. 门禁 / 回归（全部 EXIT=0）

- **新增** `reports/n22_probe.mjs` **40/40 PASS**（ready ≈5.7 s）：海域场 8 个采样点、港澳台边界点数与北界跨度、4 个视图 detail/遮罩/fade、南海数据/绘制/插图/点击跳转、console 0；截图 `reports/n22_all.png`、`reports/n22_hainan.png`。
- **数据门禁 13/13**：`check_n7_roads` 5/5、`check_n8_roads` 5/5、`check_n9_roads` PASS、`check_n10_roads` PASS、`check_n11_rail` PASS、`check_n12_road_labels` ALL PASS、`check_n13_rail_hsr` ALL PASS、`check_n14_rail_labels` 19/19、`check_n15_dense` 17/17、`check_n17_detail` 31/31、`check_n18_tw_detail` 25/25、`check_n19_hkmo_roads` 40/40、`check_n20` 45/45。
- **浏览器探针**：`n0` 31/31、`n1` 29/29、`n1_regress` 20/20、`n2` 33/33、`n10` 18/18、`n11` 12/12、`n12` 9/9、`n13` 9/9、`n14` 9/9、`n16` 9/9、`n17` 10/10、`n18` 11/11、`n19` 16/16、`n20` 29/29、`n21` 10/10、`n22` 40/40、`online_verify` **39/39**（日志 `reports/_n22_regress/`）。
- **旧探针因 N22 变更同步更新**（只改断言，不降标准）：
  - `n17_probe` / `n18_probe`：香港 detail 纹理 1024×727 → **1024×798**，bbox `[113.80,22.11,114.48,22.60]`；「henan 视图 detail 关闭」改为只测 `all`，因为 N22 起所有省级视图都有 vdetail。
  - `check_n17_detail.py` / `check_n18_tw_detail.py`：`"if (DETAILS) applyDetail(v.code)"` → `"applyDetail(v.code)"`（N22 统一入口）。
  - `check_n20.py`：首屏分片 8 → **9**（新增 `extra.js` 海域场；明确 `vdetail_*.js` 不在首屏）。
  - `n20_probe.mjs`：上海周边遮罩外站点 27 → **15**（N22 z9 局部高精度遮罩使 12 个沿海站点回到遮罩内），省份集合不变。
  - `online_verify.mjs`：香港 detail 尺寸文案同步 1024×798。
- **肉眼复核截图**：`reports/_n22_hk.png`（北界弯曲）、`reports/_n22_all.png` + `reports/_n22_all_inset.png`（九段线 / 岛礁 / 注记 / 插图）、`reports/_n22_hainan.png`（南海注记与要点）、`reports/_base_{henan,jiangsu,guangdong,zhejiang,all}.png`（水色 / 遮罩 / detail 边缘）。

## 7. 提交 / 线上状态（2026-12-22 更新）

- **已 commit / 已 push / 已部署**：N22 与 N23 一并提交为 `71b8be1`（93 文件），已推送 `origin main`（`b7bf56c..71b8be1`），并部署到 `https://www.aiec.fun/tripmap/cn/index.html`。详细回执见 `docs/handoff-2026-12-22-n23-framing-and-deploy.md` §5。
- 线上复核：`online_verify` 39/39、`n22_probe`（`TARGET_URL=线上`）40/40、`n23_probe`（`TARGET_URL=线上`）17/17。
- 本地预览：`F:/soft/00selfmade/Flux_3Dtripmap/dist/cn/index.html`（`file://` 打开；`data/*.js` 与壳配套，勿单独替换）。
- 入库范围：`shared/{app.js,build.py,app.css,index_template.html}`、`build_cn/{make_cn_assets.py,make_cn_hk_detail.py,fetch_hkmo_detail_tiles.py}` + 4 个新生成脚本、`regions/cn/assets/*`（含 31 张 vdetail png、sea.png/sea.json、south_sea.json）、`dist/cn/*`、`docs/{plan-national-map-2026-12-20.md,naming-convention.md,本文件}`。按既有约定 `reports/**`、`build/logs/**`、`build/verify/**`、`build/smoke/**`、`build_cn/cache/**`、`build_hn/**`、`.workbuddy-ai/` **不入库**；提交按白名单显式 `git add`，禁止 `git add -A`。

## 8. 踩坑记录

1. `buildMaskTexture` 只 build 局部遮罩时，detail bbox 外（台湾外岛 / 河南邻省）会全部可见 → 必须「全国遮罩 → 局部遮罩」两步都做。
2. 海域场 `D_OPEN_KM=4` 时窄河被当开放核心，鄱阳湖 / 洞庭湖 / 洪泽湖误判为海 → 12 km；同时 `gate` 要覆盖渐变带，否则 z9 小河道被涂成深海蓝 / 透明。
3. 全国内陆水色原 `(0.160,0.360,0.470)` 混合后偏暗绿 → 全国模式改混到底图浅蓝 `(0.667,0.827,0.875)`。
4. z9 视图底图缺 240 块边缘瓦片 → 补 214 块（另 26 重复），0 失败。
5. 南海插图首版用统一 `min(scaleX,scaleY)`，南海纵向跨度远大于横向 → 压成一条线；改为 X/Y 独立缩放。
6. 初始 `southSeaStats.visible` 只置 false 未置 true → 探针误判；已在 `drawSouthSea` 开头补 `southSeaStats.visible = true`。
7. 懒加载 detail 约需 1–2 s，`instant:true` 后立刻取 `details.active()` 会读到 false（非 bug），探针统一等 ≥2.5 s。

## 9. 下一棒建议

1. ~~提交 / 推送 / 部署（需用户授权）~~ **已完成**：N22 + N23 同批提交 `71b8be1` 并推送、部署；共 **45 个 data 文件**（原 14 个）已全部上传并 sha256 校验一致。下一棒无需重复该步骤。
2. **目录页登记 `cn`**：`dist/index.html` / `dist/regions.json` 仍未登记全国图（需授权改 `regions/catalog.json` 并重跑 `shared/build_index.py`）。
3. **港澳路名标注**（z14 `transportation_name`）、**台湾详细矢量路网**（当前台湾仍只有全国概览路网）、**真机 GPU 帧率复测**（N22 新增 31 张 detail 纹理（单张 ≤2048）、海域纹理 1536²、九段线 2D 每帧描线；SwiftShader 下 console 0，但帧率未在有头 GPU 复测）。
4. **南海表现细化**（可选）：给永兴岛 / 黄岩岛 / 曾母暗沙等要点在 `admin_region.json` 海南单元补小环，使其参与地形遮罩；或把插图改为标准地图审图号版本（需用户提供合规底图）。
5. **不要在回归期间重建 `dist`**：所有探针读 `dist/cn/index.html`；改 `shared/app.js` 后必须重跑 `shared/build.py cn`。
