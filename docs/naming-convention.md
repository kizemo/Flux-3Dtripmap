# 区域代码与文件命名规范

自 P2（多区域架构收敛）起，一张地图的所有输入、配置与产物都按**区域代码 `<code>`** 定位，不再在仓库根放 `*_tripmap.html` 这类散装文件。

## 区域代码 `<code>`

- 只许小写 ASCII：`^[a-z][a-z0-9]*(-[a-z0-9]+)*$`，总长 ≤ 24。
- 省级区域一律用**小写全拼**；派生区域（某一省下的子区域、跨省主题区域）用 `<主代码>-<子区域>`，例如 `henan-luoyang`、`yunnan-dianzang`。
- 历史特例：`sh` = 「上海周边 5 小时自驾圈」。它实际是以上海为出发点的跨省圈，不是单省，代码沿用上线时已有的 `sh`，不再改。
- 代码一经上线（进入 `dist/<code>/`）不得再改，否则线上地址失效。新增区域只追加、不重排。

### 34 个省级行政区代码表

| 省级行政区 | code | 省级行政区 | code | 省级行政区 | code |
| --- | --- | --- | --- | --- | --- |
| 北京市 | `beijing` | 安徽省 | `anhui` | 四川省 | `sichuan` |
| 天津市 | `tianjin` | 福建省 | `fujian` | 贵州省 | `guizhou` |
| 河北省 | `hebei` | 江西省 | `jiangxi` | 云南省 | `yunnan` |
| 山西省 | `shanxi` | 山东省 | `shandong` | 西藏自治区 | `xizang` |
| 内蒙古自治区 | `neimenggu` | 河南省 | `henan` | 陕西省 | `shaanxi` |
| 辽宁省 | `liaoning` | 湖北省 | `hubei` | 甘肃省 | `gansu` |
| 吉林省 | `jilin` | 湖南省 | `hunan` | 青海省 | `qinghai` |
| 黑龙江省 | `heilongjiang` | 广东省 | `guangdong` | 宁夏回族自治区 | `ningxia` |
| 上海市（周边圈） | `sh` | 广西壮族自治区 | `guangxi` | 新疆维吾尔自治区 | `xinjiang` |
| 江苏省 | `jiangsu` | 海南省 | `hainan` | 香港特别行政区 | `xianggang` |
| 浙江省 | `zhejiang` | 重庆市 | `chongqing` | 澳门特别行政区 | `aomen` |
| 台湾省 | `taiwan` | | | | |

> 山西 `shanxi` / 陕西 `shaanxi` 必须区分，写错会把西安的景点挂到太原头上。

## 目录与文件命名

| 用途 | 路径 | 说明 |
| --- | --- | --- |
| 区域配置 | `regions/<code>/region.json` | 文案、默认视角、地形夸张、色带、车程分档阈值、`lvGate`/`nameGate`、`nameFix` 等一切区域差异 |
| 景点数据 | `regions/<code>/spots.json` | `{meta, tiers, spots}` |
| 区域资产 | `regions/<code>/assets/` | `admin_region.json`（行政区边界）、`ranges.json`（可选，山系）、`elev.json`、`atlas*.jpg`、`*mask.png`、`roads.json`、`places.json`、`*labels.json`、`ctrip*.json`、`photos.json` |
| 打包产物 | `dist/<code>/index.html` | 单文件 HTML；线上地址 `https://www.aiec.fun/tripmap/<code>/index.html` |
| 目录页 | `dist/index.html` | 所有区域的索引页（`shared/build_index.py` 生成；同目录产出 `dist/regions.json`） |
| 目录元数据 | `regions/catalog.json` | 七大分区 + 34 个省级行政区的展示名 / 状态（`online`/`ready`/`wip`/`planned`）/ 版本日期 |
| 生成脚本 | `build_<code>/` | 该区域**数据**的抓取/生成脚本（可选；河南为 `build_hn/`，上海为 `build/`） |
| 共享运行时 | `shared/` | `index_template.html`、`app.js`、`app.css`、`vendor/three.min.js`、`build.py`（区域打包器）、`build_index.py`（目录页生成器）、`probe_index.mjs`（目录页探针）—— 所有区域共用，禁止写入单一区域常量 |

- 区域目录 `regions/<code>/` 只放三样：`region.json`、`spots.json`、`assets/`。不往里放脚本或临时文件。
- 共享模板里只允许出现占位符 `{{TOKEN}}` 与 `window.__CFG` 读取，不允许出现某个省名/市名/车程阈值。
- `assets/region.json` 这个旧名（行政区边界几何，注入 `window.__REGION`）一律改叫 `assets/admin_region.json`，避免与配置 `region.json` 混淆。

## 全国统一图（code `cn`，2026-12-20 起）

- `cn` 是**特例代码**（不进 34 省代码表）：全国统一图，区域目录 `regions/cn/`，产物 `dist/cn/`。
- 省份 / 区域不再各自建 `regions/<省>/`，而是作为 `regions/cn/views.json` 中的**视图预设**：代码沿用上表省级代码（`sh`、`henan`、`jiangsu`…）+ `all`（全国概览）。每个视图含 `title`、`view{lon,lat,dist,pitch}`、`maskUnits`（`"all"` 或 adcode 列表，`sh` 含 310000/320000/330000/340000/361100）、`filter`（如 `{"provinces":["henan"]}`）。
- 运行模式 `mode: "national"`（见 `regions/cn/region.json`）：左上角标题改为 `#regionSel` 下拉切换视图；hash 约定 `#/region=<code>`（带景点 `#/region=<code>/spot=<id>`，兼容裸 `#<code>`）。
- 打包采用「分片数据包 + 可选单文件」：`python shared/build.py cn` 输出壳 `dist/cn/index.html`（内联 CSS/THREE/APP/`__CFG`/`__VIEWS`）+ `dist/cn/data/*.js`（`region.js`、`elev.js`、`base.js`，后续 `spots.js`、`roads.js`…）；`--single` 可强制全内联。旧单省 `regions/sh/`、`regions/henan/` 与单文件产物保持不变。
- 路网分片（N10 起）：`dist/cn/data/roads.js`（高速+国道+省道，`window.__ROADS`，懒加载）与 `dist/cn/data/roads_low.js`（县道，`window.__ROADS_LOW`，推到县道 LOD 距离内按需懒加载）两片；壳内 `window.__ROADS_META` 为拆片前的合并元数据（图例/统计用）。
- 港澳路网分片（N19 起）：`dist/cn/data/roads_hkmo.js` 为独立懒加载分片，不进首屏、不并入 `roads.js`；徒步路线分片（N20）`dist/cn/data/trails.js` 同理；首屏数据脚本原为 8 个（`region/elev/base/spots/roadlabels/railabels/waterlabels/ranges`），**N22 起为 9 个**（新增 `extra.js` 承载 `window.__SEA` 海域场）；懒加载分片原为 5 个（`roads.js/roads_low.js/rail.js/roads_hkmo.js/trails.js`），**N22 起再加 31 个 `vdetail_<code>.js`**（省级视图 z9 高清水系底图，按视图按需加载，不进首屏 `<script>`）；**N27 起再加 33 个 `city_<code>.js`**（省级视图地市边界 / 地市视图，见下）。
- 铁路分片（N11 起，N13 细分）：资产 `regions/cn/assets/railways_hsr.json`（N13，`classes=["rail","hsr"]` 普速/高铁，精细几何沿用 N11 的 z8 `railways.json` + 高铁走廊掩膜分类；回退资产 `railways.json` 仅 `class=rail`），产物 `dist/cn/data/rail.js`（`window.__RAIL`，进入区域视图时懒加载）；壳内 `window.__RAIL_META` 为铁路元数据（含两类 classes/labels/counts）、`window.__RAIL_URL` 为带 `?v=` 的分片地址。运行时接口 `window.__app.layers.rail`；高铁样式 `ROAD_STYLE.hsr`（品红），普速 `ROAD_STYLE.rail`（蓝）；图例单一 `lyRail` 开关 + 两类色标行。生成脚本 `build_cn/make_cn_rail_hsr.py`（只读本地缓存 `build_cn/cache/hsr/hsr_graph.json`，派生自 OSM/ODbL）。
- 公路名称标注（N12 起）：资产 `regions/cn/assets/road_labels.json`（`transportation_name` 层，z6 高速 / z8 国道，按省界多边形裁剪），产物 `dist/cn/data/roadlabels.js`（`window.__ROADLABELS`，首屏分片、带 `?v=`）；沿用单省版数据格式与运行时 `RL`/`drawRoadLabels`，接口 `window.__app.layers.roadLabels`。
- 铁路名称标注（N14 起）：资产 `regions/cn/assets/rail_labels.json`（`classes=["hsr_line","hsr_station"]`，items `[clsIdx,lon,lat,text]`，格式同 `road_labels.json`），产物 `dist/cn/data/railabels.js`（`window.__RAILABELS`，首屏分片、带 `?v=`）；运行时独立 `RLA`/`drawRailLabels()`/`setRailName()`，开关 `#lyRailName`，接口 `window.__app.layers.railLabels`；生成脚本 `build_cn/make_cn_rail_labels.py`（派生自 `build_cn/cache/hsr/hsr_graph.json` + `railways_hsr.json`，线路名需过滤站台/地铁/专用线噪声）。
- 水系/山系加密（N15 起）：资产 `regions/cn/assets/water_labels.json`（137 条）与 `regions/cn/assets/ranges.json`（106 条），沿用原分片 `dist/cn/data/waterlabels.js` / `ranges.js`；生成脚本 `build_cn/make_cn_water_ranges_dense.py`（幂等按 name 去重）；河南山系保持 9 条，勿新增王屋山/白云山/老君山（会破坏 n2 断言）。
- 港澳台景点（N16 起）：源资产 `regions/cn/assets/hkmo_tw_spots.json`（770 条候选），合并脚本 `build_cn/merge_hkmo_tw_spots.py` 幂等并入 `regions/cn/spots.json`（7,772 站）；`prov` 分别为 `xianggang`/`aomen`/`taiwan`，**不套用大陆 A 级**：`level=""`、`lvConf="low"`，`tag`/`spot`/`tips` 写来源说明，城市填真实名称；生成脚本 `build_cn/make_cn_hkmo_tw_spots.py`（z14 POI 用 `parts` 反算经纬度，非 `geometry`）。
- 港澳局部高细节底图（N17 起）：资产 `regions/cn/assets/hk_detail.json` / `mo_detail.json`（`{bbox:[lon0,lat0,lon1,lat1],width,height,png:dataURL}`，z14 无路无字底图，© OSM/ODbL），由 `shared/build.py` 注入 `window.__DETAILS` 到 `base.js`；运行时 uniform `uDetail`/`uDetailRect`/`uDetailOn` + `applyDetail()`，仅 `xianggang`/`aomen` 视图启用，接口 `window.__app.layers.details`。**bbox→UV 换算必须用墨卡托 `latToV`/`lonToU`，不可用线性纬度**。生成脚本 `build_cn/make_cn_hk_detail.py`（生成前先跑 `build_cn/fetch_hkmo_detail_tiles.py` 补齐 z14 瓦片，缺失瓦片会被静默跳过）；澳门视图 `dist=30`、香港 `dist=120`。
- 台湾局部高细节底图（N18 起）：资产 `regions/cn/assets/tw_detail.json`（2048×2845，bbox `[119.35,21.85,122.10,25.35]`，z11 无路无字底图），与港澳资产同由 `make_cn_hk_detail.py` 生成（补瓦片脚本 `fetch_hkmo_detail_tiles.py` 的 `tw` 区 z11，391 块），`shared/build.py` 注入 `window.__DETAILS.taiwan`；`applyDetail()` 通用按视图 code 启用（`xianggang`/`aomen`/`taiwan`）。**生成器 `ll2pixel` 的 y 必须用墨卡托 `mercY` 线性插值**（N18 修正，与运行时 `latToV` 同口径）。`__app.layers.details.set(code)` 供探针开关核验。
- 港澳局部详细矢量路网（N19 起）：资产 `regions/cn/assets/roads_hkmo.json`（z14 港澳 transportation 层 6 类 `motorway/trunk/primary/secondary/tertiary/minor`，quant=100000，64,303 段 / 158,990 点，© OSM/ODbL），生成脚本 `build_cn/make_cn_hkmo_roads.py`（读 `build_cn/cache/hkmo_tw/z14_*.pbf`，瓦片缺失直接失败）；产物独立懒加载分片 `dist/cn/data/roads_hkmo.js`（`window.__ROADS_HKMO`，壳内 `window.__ROADS_HKMO_META` / `window.__ROADS_HKMO_URL` 带 `?v=`）。运行时独立分组 `hkmoRoadGroup`/`hkmoRoadMeshes`，`applyView()` 仅 `xianggang`/`aomen` 启用并 `ensureHkmoRoads()` 懒加载，加载完成后隐藏全国概览路网（`roadGroup`），切到其他视图回退；公路图例在港澳视图改用 `__ROADS_HKMO_META`（含 `tertiary` 支路 / `minor` 街巷），接口 `window.__app.layers.roads.hkmoPresent/hkmoActive/hkmoMeshes/hkmoSamples/loadHkmo/groups`。
- 港澳全景榜单（N20 起）：资产 `regions/cn/assets/hkmo_rankings.json`（`{meta,rankings,spots}`：4 榜单 `hk-must`/`hk-family`/`hk-outdoor`/`mo-must` + 28 条精选景点 `hk-2xx`/`mo-2xx`，`srcRegion="hkmo_rank"`、`level=""`、`lvConf="low"`），生成脚本 `build_cn/make_cn_hkmo_rankings.py`；并入脚本 `build_cn/merge_hkmo_rankings.py`（幂等：先删 `srcRegion=="hkmo_rank"` 再追加，与精选同址 ≤0.1 km 的旧 OSM 条目记为 `meta.hkmoRank.superseded`，当前 3 条 hk-007/hk-056/mo-001）。`shared/build.py` 壳内注入 `window.__HKMO_RANKINGS`（只含 meta + rankings，不含景点明细）；运行时 `state.rankProv/rankFilter/rankZoomAll`、`rankActive()/rankHit()/setRankFilter()`、侧栏 `#rankRow/#rankSel/#rankHint`、`RANK_ALL_FACTOR=meta.zoomAllFactor(0.62)`，接口 `window.__app.rankings`。**榜单只影响 `spotVisible`，不改 `viewHit`**；当前选中景点（`state.active`）始终可见。
- 徒步路线（N20 起）：资产 `regions/cn/assets/hk_trails.json`（`{meta,trails:[{id:"maclehose",name,prov,spotId:"hk-217",sections:[{no,nameZh,from,to,lengthKm,geomKm,chains:[[lon,lat,...]]}]}]}`，10 段 1,087 点，OSM route=hiking 关系拼接，© OSM contributors ODbL），生成脚本 `build_cn/make_cn_hk_trails.py`（缓存 `build_cn/cache/hk_trails/maclehose_overpass.json` 不入库；`--refetch` 走 overpass.openstreetmap.fr）；产物独立懒加载分片 `dist/cn/data/trails.js`（`window.__TRAILS`，壳内 `window.__TRAILS_META`（含分段里程、无 chains）/ `window.__TRAILS_URL` 带 `?v=`，首屏脚本仍 8 个）；运行时独立分组 `trailGroup`/`trailMeshes`、`ROAD_STYLE.trail`（深绿边+亮绿芯双线）、`buildTrails()/ensureTrails()/setTrail()`、图例勾选行 `#lyTrailRow/#lyTrail`（仅 `prov` 匹配视图显示）、`trailForSpot()` 详情分段、选中对应景点加粗 1.8×、`focusSpot` 对路线景点取 `0.32×viewDist` 全线取景；接口 `window.__app.layers.trails`。
- 区域视图过滤（N20 起）：`views.json` 的 `filter` 除 `provinces` 外可含 `provCities`（`{prov:[city,...]}`，如 `sh` 视图 `{"jiangxi":["上饶"]}` 对应遮罩只含上饶市 361100），`viewHit()` 依次校验 provinces 与 provCities；`make_cn_assets.py gen_views` 同步写入。
- 顶栏「全国」按钮（N21 起）：全国图（`mode:"national"`）顶栏原「上海周边」按钮 DOM id 仍为 `#viewSH`（兼容单省探针），文案由 `shared/build.py` 注入 `VIEW_CITY_LABEL=全国`、`VIEW_CITY_TITLE=跳转到全国地图界面…`，点击调用 `applyView('all')` 跳转全国总览；`regions/cn/region.json` 与 `make_cn_assets.py` 的 `viewCity.label` 同步为「全国」。单省模式（`sh`/`henan`）仍按 `viewCity` 文案与市区取景不变。
- 港澳台高精度边界（N22 起）：`build_cn/make_cn_admin_detail.py::refine_units(units)` 在 `make_cn_assets.py::gen_admin()` 末尾替换三个单元 —— 香港区级 `810000_full.json`（18 区）union → **137 环 / 2437 点**，澳门 `820000_full.json`（8 堂区）→ **2 环 / 48 点**，台湾从 `tw_detail.json` 水色提岸线 → **14 环 / 1516 点**；写入 `meta.detailRefine` / `boundaryNote`。**香港北界不再是省级简化数据的直线**。
- 海域场（N22 起）：资产 `regions/cn/assets/sea.png`（1536×1536 RGB，R=海域闸门 gate、G=海→内陆渐变 grad）与 `sea.json`（`down/kmPerPx/dOpenKm/dSeaKm/dGeoKm/dGradHi/gateFrac/bounds`），生成脚本 `build_cn/make_cn_sea.py`（读 `atlas_clean.jpg`，与单省版 `build_hn/make_sea.py` 同口径）；`shared/build.py` 注入 `window.__SEA` 到首屏分片 `data/extra.js`，着色器 uniform `uSea`（RGB 双通道）、`uSeaGate`（全国=1 / 单省=0）、`uSeaFadeLo`（全国=0.2 / 单省=0.3462）；探针 `window.__app.seaAtGeoRG(lon,lat)` / `seaGateMode()`。**`D_OPEN_KM` 必须 > 3 px（当前 12 km），否则窄河道会被误判为开放海域**。
- 省级视图高清水系底图（N22 起）：资产 `regions/cn/assets/vdetail.json`（`{code:{bbox,width,height,file,fade:0.05}, meta}`）+ `regions/cn/assets/vdetail/<code>.png` **31 张**（z9 无路无字，宽 1024，按墨卡托比例定高 ≤2048，© OSM/ODbL），生成脚本 `build_cn/make_cn_view_detail.py`（读 `build_cn/cache/mvt9/9_*.pbf`，`SKIP=all/xianggang/aomen/taiwan`）；产物 `dist/cn/data/vdetail_<code>.js`（`window.__VDETAIL[code]` 含 dataURL png），壳内 `__VDETAIL_META` / `__VDETAIL_URLS`，带 `?v=sha8`；运行时 `detailMeta()` 统一查 `__DETAILS || __VDETAIL_META`，`applyDetail()` 动态插入分片后启用，配套局部遮罩 `uMaskD` / `uMaskDOn` 与边缘淡出 `uDetailFade`。**必须先 build 全国遮罩再 build 局部遮罩**，否则 detail bbox 外区域会露出。
- 南海诸岛 / 九段线（N22 起）：资产 `regions/cn/assets/south_sea.json`（`{meta,dashes,islands,points,labels}`：九段线 10 段来自 DataV `100000_full` 的 `adchar=JD`，岛礁 138 个 `{r,c,a,g}`，要点 5 个，注记 10 条），生成脚本 `build_cn/make_cn_southsea.py`；`shared/build.py` 壳内注入 `window.__SOUTHSEA`，模板容器 `#southSeaInset`（178×226，右下角，仅全国总览显示，点击跳 `hainan`），运行时 `drawSouthSea()` 在 `#geo` 屏幕空间绘制（**不受遮罩裁剪**）+ `drawSouthSeaInset()`；接口 `window.__app.southSea`。仅在 `all` / `hainan` 视图显示。
- 地市边界 / 地市视图（N27 起）：资产 `regions/cn/assets/city_region.json`（`{"meta","cities":[…],"spotCity":{spotId:adcode}}`；475 个地市单元 = 363 地级 + 112 区级，覆盖 33 个省级视图，台湾 `710000` 因 DataV 无下级跳过并记入 `meta.skipped`；几何取 DataV 省级 `_full.json` 地级要素外环 Douglas-Peucker 简化 `tol=0.0012°`、面积 `<1e-5 deg²` 剔除；景点归属 `spotCity` = 别名优先 → 点面归属 → 最近中心，共 7,631 站（台湾 166 站无地市数据不归属）），生成脚本 `build_cn/make_cn_cities.py`。**地市代码** `<省级视图代码>-<拼音>`（全小写 ASCII、`≤26` 字符，如 `henan-luoyang`、`shanghai-huangpu`、`xianggang-zhongxi`，冲突追加 adcode），`disp` 为地图注记名（区级保留全名、自治州 `short+"州"`、其余去行政后缀），`view` 按 UI 可见区 `x[330,1584]×y[56,886]` 完整拟合（`margin=1.10`、`dist` 下限 14 km）。产物按省级视图拆懒加载分片 `dist/cn/data/city_<code>.js`（`window.__CITY[code] = {cities, spotCity}`，33 片，带 `?v=sha8`，共 80 data 文件），壳内注入 `__CITY_META`（每省 count/points/bbox/spots）与 `__CITY_URLS`；`--single` 模式全量内联 `__CITY`。运行时 `cityIndex` / `ensureCity()` / `cityAtLonLat()` / `cityAtScreen()` / `applyCityView()` / `drawCities()`：省级视图绘制地市边界（深色暗底 + 亮白细线，悬停金色描边 + 浅金填充 + 地市名注记），点击空白（景点 / 山 / 水标签不触发）进入地市视图（省级遮罩与 z9 底图不变、相机飞 `city.view`、图钉 / 列表 / 统计按 `spotCity` 收窄、hash `#/region=<省>/city=<adcode>`、顶栏 `#cityBack` 返回全省），接口 `window.__app.cities`；门禁 `reports/n27_probe.mjs`。
- 全国总览地名只到省级 / 地市视图全遮罩（N28 起）：全国总览（`all`）`drawPlaces()` 直接返回，地名只由 `drawProvinces()` 绘制省级短名（34 个省名，不再出现「黑龙江省 + 黑龙江」叠字与地市名）；`setPlaceLv()` 在总览时把 市/县/镇 收回到 `省`（`state.placeLv=1`），`state.placeLvProv` 记忆省级视图的地名级别（默认 2 = 市），离开全国总览时恢复。`applyCityView()` 用该地市多边形重建主遮罩（2048）与局部高精度遮罩 `uMaskD`（与省级 detail rect 同范围），遮罩外深蓝、只显示该地市；`drawCities()` 地市视图只画当前地市（`drawn=1`）；`cityAtScreen()` 地市视图只命中当前地市，点遮罩空白返回全省；`state.gateNow/nameGateNow` 在地市视图全部放开为 `Infinity`，图钉不做互相遮挡剔除（仍保留屏幕外剔除与标签避让），默认显示该地市全部景点。`cityMaskAd` 缓存当前地市遮罩，地市视图点「全景」不重复建遮罩；`region.city` / `region.cityMask` 供探针核验。门禁 `reports/n28_probe.mjs`（20 项）。
- 资产：`regions/cn/assets/`（`admin_region.json` 35 units、`elev.json` 720×595、`atlas_clean.jpg` / `atlas_sat.jpg` 3072×3072、`sea.png`、`sea.json`、`south_sea.json`、`vdetail.json`、`vdetail/*.png`、`city_region.json`）；生成脚本 `build_cn/make_cn_assets.py`（`BBOX.lat_min=0.5`，缓存 `build_cn/cache/` 不入库）。
- 全国总览取景（N23 起）：`all` 视图不再按含南海诸岛的并集宽度拟合，也不再按整块 1600×950 画布居中；`build_cn/make_cn_assets.py::gen_views` 用 `UI_PAD_L/R/T/B = 330/16/56/64` 定义 UI 可见区，取 `lat≥17.5°` 的陆地边界（`ALL_LAND_MIN_LAT`）拟合，并把视点西移补偿左侧景点栏 / 图层栏遮挡，纵向用 `ALL_LAT_ADJ=-0.7312` 平衡留白。当前终值 `lon 95.1925 / lat 37.21 / dist 7400`（`panoDist` 与 `viewCity` 同步）；南海诸岛与九段线仍由右下角插图承载。探针 `n23_probe.mjs` 用 `projectGeo` 校验陆地块完整落在 `x[330,1584] × y[56,886]` 且居中。
- 等级渐进显示（N23 起）：`shared/app.js` 新增 `LV_FRAC=[Infinity,0.78,0.58,0.42,0.30,0.20]` 与 `LV_UNRATED_VIEWS=['xianggang','aomen','taiwan']`；`applyView()` 按 `state.viewDist` 计算 `state.gateNow/nameGateNow`，`tick()` 用它们替换 `CFG.lvGate/nameGate`。全景只显 5A，推近逐级放出 4A→3A→2A→1A→未评级；港澳台无 A 级评定，闸门全为 `Infinity` 常显。探针接口 `window.__app.pinVis()` / `window.__app.gate()`。单省模式仍使用 `CFG` 静态闸门，不受影响。
- 独立「上海」视图（N24 起）：`views.json` 在 `sh`「上海周边」之后新增 `code="shanghai"`、`name="上海"`、`maskUnits=[310000]`、`filter={"provinces":["sh"]}`（仅上海市，与 5 小时圈 `sh` 并存）；36 个视图（all + sh + shanghai + 33 省级）。`build_cn/make_cn_assets.py::gen_views` 同步生成；`vdetail.json` 增 `vdetail/shanghai.png`（z9 1024×1130），懒加载分片 `data/vdetail_shanghai.js`（共 46 data 文件）。`buildProvIndex` 的 `singleMap` 把 310000 归属 `shanghai`，点击上海省份进入独立「上海」视图。
- 小区域可见区自适应取景（N24 起）：`SMALL_VIEW_CODES={xianggang,aomen,taiwan,beijing,tianjin,shanghai}`，`fit_view_visible()` 按 UI 可见区 `x[330,1584]×y[56,886]` 完整拟合、补偿侧栏（视点西移 dx=157px）、取消 120 km 下限（`SMALL_DIST_MIN=26`、`SMALL_MARGIN=1.09`）；全景按钮与切换视图复用同一 `v.view`。新终值：香港 dist=74、澳门 26、台湾 741、北京 355、天津 367、上海 234（均完整居中且尽量放大）。全局 `DIST_MIN` 26→14 以支持港澳 zoomAll 交互。探针 `n24_probe.mjs` 16/16。
- 下拉按拼音首字母排序（N24 起）：`views.json` 每个视图新增 `py` 字段（全拼小写，见 `VIEW_PINYIN`）；`shared/app.js::initNationalUI` 仅对下拉 `<option>` 排序（全国置顶，其余按 `py` 升序），`VIEWS` 数组顺序不变。
- 全国地名图层（N25 起）：资产 `regions/cn/assets/places.json`（`{"meta","items":[[lv,lon,lat,name,rank],...]}`），共 9,005 条 —— 省 34 / 市 372 / 县(区) 2,840 / 镇(街道、乡) 5,759，0.33 MB；生成脚本 `build_cn/make_cn_places.py`（省/市/县取 DataV GeoAtlas 各级 center；镇取 OpenFreeMap z8 `place=town` 的 `name:zh`，1168 块瓦片缓存 `build_cn/cache/places_mvt/`；台湾 DataV 710000 无下级，由瓦片 `place=city` 补 lv2、`place=town` 补 lv4；直辖市与港澳 `DIRECT_COUNTY` 下级直接归 lv3）。`shared/build.py` 自动打成首屏分片 `data/places.js`（`window.__PLACES`，共 47 data 文件、首屏 10 分片）；运行时 `drawPlaces()` 与 `#placeSeg`「关/省/市/县/镇」按 `state.placeLv` 分级显示、遮罩外过滤、省市软让位 / 县镇原位避让。**N0–N24 全国版一直缺此资产导致控制面板分级无效，N25 补齐后省级视图可见市/县/镇名称**。探针 `reports/n25_probe.mjs` 23/23。
- 合规声明（N26 起）：`shared/index_template.html` 新增常驻右下角 `#mapNote`（「地图示意图（非测绘地图）· 个人旅行规划参考 · 点击查看来源与免责说明」，`shared/app.css` 定位 `right:14px;bottom:5px;z-index:9`），点击打开 `#about` 弹层；`#about` 改为 `max-width:720px;max-height:86vh;display:flex;flex-direction:column`，正文区 `overflow-y:auto` 可滚动、关闭按钮固定底部，`Esc` 可关闭；弹层底部新增「地图内容说明」段（非测绘成果、不作行政/边界/导航依据、未取得测绘资质、未报送审核无审图号、数据来源与许可、出版/新闻/经营请改用自然资源部标准地图服务 `bzdt.ch.mnr.gov.cn`）。全国 / henan / sh 三版共用同一模板；合规研判文档 `docs/map-compliance-personal-site-2026-12-23.md`。
- 桌面 APP 数据同步（N25/N26）：`app/dist/cn/` 为 `dist/cn/` 的本地同步副本（48 文件，sha256 一致；**不入 git**）；重打包 `app/Flux-3Dtripmap-Portable-1.0.0.0.zip`（50 条目）与 `app/Flux-3Dtripmap-Setup-1.0.0.0.exe`（NSIS `makensis.exe -V2 app/native/installer.nsi`）。

## 打包与校验

```
python shared/build.py <code>            # → dist/<code>/index.html
python shared/build.py henan --out dist/henan/index.html
python shared/build.py cn                # 全国图：→ dist/cn/index.html + dist/cn/data/*.js
python shared/build.py cn --single       # 全国图强制单文件
python shared/build_index.py            # → dist/index.html + dist/regions.json（目录页）
```

`shared/build.py` 会校验 `region.json` 的 `code` 与目录名一致，并在产物里注入 `window.__CFG`。区域新增只走「加 `regions/<code>/` + 跑一次 build」这条路径，不许写一次性区域补丁脚本（老的 `apply_hn_patch.py` 已删除）。

区域上线或状态变化时改 `regions/catalog.json` 后重跑 `python shared/build_index.py`：目录页卡片链接一律相对路径 `./<code>/index.html`（`file://`、exe、aiec.fun 三处通用）；标记 `online`/`ready` 的区域若缺 `dist/<code>/index.html` 构建直接失败。目录页验收：`node shared/probe_index.mjs`。

## 上海版迁移记录（P2 → P4，2026-12-20 完成）

- P2：只改产物路径 `SH_tripmap.html` → `dist/sh/index.html`。
- P4（2026-12-20）：数据迁入 `regions/sh/`（`region.json`、`spots.json`、`assets/`，其中原 `assets/region.json` 改名 `assets/admin_region.json`）；产物改由 `python shared/build.py sh` 从共享模板生成；旧 `build/build_html.py`、`build/app.js`、`build/app.css`、`build/index_template.html`、`build/vendor/three.min.js` 已删除；`build/` 只保留上海数据抓取/生成脚本（路径已指向 `regions/sh/`）。
