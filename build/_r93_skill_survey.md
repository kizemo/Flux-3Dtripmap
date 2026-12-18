# SH_tripmap 技术调研 —— 面向「换一片地区重做旅行地图」的可迁移标准

> **用途**：把本实现里**可迁移的工程标准**提炼出来，供 skill「如何给另一个地区做旅行地图」复用。
> **写法约束**：本文只写**实测到的事实**；每条事实后标注 `文件:行号`；源码里查不到的直接写 `未找到`，不做推断式补全。
> **最强提醒**：第 10 节把全部常量拆成「可迁移」与「**不可照搬、必须重新测**」两类。只照搬前者会做出一张能跑但不对的图。

| 元项 | 值 | 来源 |
| --- | --- | --- |
| 调研对象 | `G:\SH_tripmap` 单文件 WebGL 旅行地图 | `build/build_html.py:17-20` |
| 代码状态 | **r93 工作态**（`app.js` 顶部注释带 `2026-12-18 r93 需求 3`），非 r92 收口态 | `build/app.js:89` |
| 上游交接 | r92 收口记录 | `docs/handoff-2026-12-18f.md` |
| 权威台账 | 本仓库 `docs/`；**未**读取任何跨项目交接卡 | — |
| 调研日期 | 2026-12-18 | — |
| 调研方式 | 全量读 `build/app.css`（279 行）、`build/app.js`（2633 行）、`build/index_template.html`（151 行）、`build/build_html.py`（142 行）；对 JSON 资产只取元数据；对门禁只抓断言行 | — |

---

## 1. 产物体与构建流水线

### 1.1 产物

- 单一 HTML 文件 `G:\SH_tripmap\SH_tripmap.html`（r92 收口时 28272836 字节，sha256 `4ea1ed0321b63d71b7234a8824d70e5e4411acf9a64de04f480191227d99b34b`）——`docs/handoff-2026-12-18f.md` §6。
- 没有构建产物目录、没有服务端依赖：双击即可打开，探针用 `file:///` 直接加载（`build/_probe_r87_fold.mjs:10`）。
- 仓库**没有 `AGENTS.md`**（`Test-Path AGENTS.md` = False）；`skill-tripmap/` 目录存在但为空。

### 1.2 构建入口

`build/build_html.py` 是唯一的构建脚本，流程是「读 4 个源 + N 个资产 → 替换 4 个占位符 → 写单文件」：

| 步骤 | 动作 | 行号 |
| --- | --- | --- |
| 1 | 读模板 `build/index_template.html` | `build/build_html.py:17` |
| 2 | 读样式 `build/app.css` | `build/build_html.py:18` |
| 3 | 读逻辑 `build/app.js` | `build/build_html.py:19` |
| 4 | 读 three.js `build/vendor/three.min.js`（608081 字节） | `build/build_html.py:20` |
| 5 | 读 `data/spots.json`，取 `spots` 与 `tiers` | `build/build_html.py:22` |
| 6 | 读 `build/assets/*.json`（photos/elev/region/roads/places/road_labels/water_labels/water_region/ctrip/ctrip_poi） | `build/build_html.py:23-38` |
| 7 | 读二进制底图 `atlas.jpg` / `atlas_clean.jpg` / `atlas_sat.jpg` → base64 | `build/build_html.py:89-95` |
| 8 | 读 `sea.png` / `mask.png` / `roadmask.png` → base64 dataURL | `build/build_html.py:49,56,67` |
| 9 | 替换占位符 `/*CSS*/` `/*DATA*/` `/*THREE*/` `/*APP*/` | `build/build_html.py:131` |
| 10 | 写 `SH_tripmap.html`（UTF-8） | `build/build_html.py:133-134` |

模板占位符位置：`/*CSS*/` 在 `build/index_template.html:8`，`/*DATA*/` `/*THREE*/` `/*APP*/` 在 `build/index_template.html:135-137`。

### 1.3 注入的全局变量（共 19 个）

| 全局 | 内容 | 行号 |
| --- | --- | --- |
| `__SPOTS` | 景点数组 | `build/build_html.py:117` |
| `__TIERS` | 车程分档定义 | `build/build_html.py:118` |
| `__PHOTOS` | 照片索引 | `build/build_html.py:119` |
| `__ATLAS` | 底图（地图模式指向干净底图） | `build/build_html.py:120`、注释 `build/build_html.py:86` |
| `__ATLAS_CLEAN` | 干净底图（无路无字） | `build/build_html.py:89` |
| `__ATLAS_SAT` | 卫星底图 | `build/build_html.py:95` |
| `__ELEV` | 高程网格 | `build/build_html.py:121` |
| `__REGION` | 行政区遮罩源 | `build/build_html.py:122` |
| `__ROADS` | 公路矢量 | `build/build_html.py:123` |
| `__PLACES` | 地名点 | `build/build_html.py:124` |
| `__ROADLABELS` | 路名标注 | `build/build_html.py:125` |
| `__WATERLABELS` | 水系标注 | `build/build_html.py:126` |
| `__WATERREGION` | 水系代表点 | `build/build_html.py:127` |
| `__SEA` | 海域 PNG | `build/build_html.py:49` |
| `__MASK` | 范围遮罩 PNG | `build/build_html.py:56` |
| `__MASKMETA` | 遮罩元数据 | `build/build_html.py:59` |
| `__ROADMASK` | 道路专用遮罩 PNG | `build/build_html.py:67` |
| `__CTRIPPOI` | 携程 POI 明细 | `build/build_html.py:74` |
| `__CTRIP` | 城市级携程兜底链接 | `build/build_html.py:81` |

> **迁移要点**：单文件方案的好处是「拷走即用」；代价是任何资产变更都必须重跑构建，且 28 MB 级 HTML 在浏览器里解析一次。

### 1.4 数据生产脚本 → 资产映射

| 脚本 | 产出 | 关键参数 |
| --- | --- | --- |
| `make_region.py` | `build/assets/region.json` | 阿里云 DataV `{adcode}_full.json` |
| `make_sea.py` | `sea.png`/`sea.json`、`mask.png`/`mask.json`、`roadmask.png`/`roadmask.json` | 见 §2.8 |
| `make_layers.py` | `roads.json`、`places.json` | z10 OpenFreeMap 矢量瓦片；缓存 `build/cache/mvt/*.pbf`、`build/cache/admin/*_full.json` |
| `make_cleanbase.py` | `atlas_clean.jpg` | 只画 water/waterway/landcover/landuse/park，不画路不画字；依赖 cv2/numpy/PIL |
| `make_basemaps.py` | `atlas_sat.jpg` | Esri World Imagery |
| `make_road_labels.py` | `road_labels.json` | `SPACING=0.32` 度、`MIN_RUN=0.12`、`SAME_MIN=0.55`、`ANY_MIN=0.14`、`MAX_ITEMS=4000` |
| `make_water_labels.py` | `water_labels.json` | z10 全网格 + z12 对 30 个重点位置 3×3 邻域补采；多边形→名称用「所有锚点投票」 |
| `make_water_region.py` | `water_region.json` | 圈内代表点 |
| `fetch_tiles.py` | `atlas.jpg`、`elev.json` | 高程 = AWS terrain-tiles terrarium，`elev = R*256+G+B/256-32768` |
| `fix_assets.py` | 修 3 处缺陷 | 高程南北镜像、底图与高程不同批瓦片、`lon_right` 取错边界；`OUT_W=5632`（22 块瓦片原始像素） |
| `fetch_photos.py` | `build/assets/photos/<id>.jpg` + `photos.json` | 640 px 宽 JPEG |
| `fetch_attraction_datasets.py` | `build/cache/attractions/` | gh-proxy 镜像拉 `siya-xing-hu/roam`、`AlexanderJ-Carter/china-scenic-atlas` |
| `fetch_ctrip_harvest.py` | `build/cache/ctrip_harvest/<did>.json` | 携程 REST `getAttractionList`，每查询上限 300 |
| `make_ctrip_poi.py` | `ctrip_poi.json` + `ctrip_area.json` | 走 `m.ctrip.com/restapi/soa2/18109/json/getAttractionList`（直连 you.ctrip.com 被 WAF 拦）；坐标 BD09 |
| `make_ctrip_links.py` | 重建 `ctrip_poi.json` + 报告 | 离线，3840 条区域卡片 |
| `merge_spots.py` | `data/spots.json` 基线 + 公共函数 | `hav_km/in_region/norm_name/city_of/level_of/drive_min/gcj2wgs` |
| `merge_expanded.py` | 官方名录 + 携程未评级并入 | `src` 命名为 `prov_<省>` |
| `merge_area_spots.py` | 上饶片区 + 遗漏检查 | — |
| `add_missing_spots.py` | 按 `ctrip_missing.json` 补录 | 黑名单：乐园\|欢乐\|海洋世界\|野生动物世界\|温泉\|影视基地\|博物院\|博物馆\|府署\|温室花园\|皮革城\|嘉乐比\|奇幻\|游乐\|童话\|购物\|商贸\|市场 |
| `merge_levels.py` | `levels.json` 合入 `level/area/lvConf` | 幂等 |
| `dedupe_spots.py` / `_pass2` / `_pass3` / `_final` | 去重 4 阶段 | 详见 §6.7 |
| `merge_spots_r91.py` | 边缘县市缺口 | **不写 `spots.json`**，只产 `_r91_newspots.json` + 报告 |
| `deploy_aiec.py` / `_purge_cf.py` | 部署 + CDN 清缓存 | 见 §9 |

### 1.5 存在但**不参与构建**的遗留资产（重要：别照搬）

| 资产 | 状态 |
| --- | --- |
| `build/assets/isochrone.json` | `build_html.py` 不注入；旧 `window.__ISO` 路径已废弃 |
| `build/make_isochrone.py` | 遗留脚本（`ORIGIN=(121.4737,31.2304)`、`TARGET_H=5.0`、`NAZ=360`、`WIN=30.0`） |
| `build/assets/hole.png`、`rescue.png` | 不注入（只注入 `mask.png`/`roadmask.png`/`sea.png`） |
| `build/assets/atlas_noroads.jpg`、`atlas_sat_noroads.jpg` | 不注入，抹除方案已废弃（见 `make_cleanbase.py` 头注释） |
| `build/assets/ctrip_area.json`、`county_city_map.json` | 构建期中间产物 |
| `build/assets/admin_areas.csv` / `admin_cities.csv` / `admin_provinces.csv` | 构建期中间产物 |

### 1.6 前端依赖

- 只有 three.js（`build/vendor/three.min.js`，608081 字节）内联，**版本号未找到**（压缩产物里 `REVISION` 是导出别名，取不到版本字符串）。
- `build/package.json` 只有 `playwright-core ^1.65.2`（探针用），无构建期框架、无 npm 打包链。

---

## 2. 数据来源与字段口径

### 2.1 `data/spots.json` 总体

- 结构 `{meta, tiers, spots}`；`spots` **2578 条**（r92 从 2580 删掉 `sf82ae9c2` 南禅寺、`s6bf835f8` 东林书院后得到）。
- `meta.origin = {name:"上海市中心（人民广场）", lat:31.2304, lon:121.4737}` —— 车程与遮罩的原点。
- `meta.merge = {generatedBy:"build/merge_expanded.py", added:1613, upgraded:3, total:2618, driveModel:{a:46.358, b:0.6666, r2:0.9815, n:1005}, sources:[ctrip_unrated, prov_上海, prov_安徽, prov_江苏, prov_浙江]}`。

### 2.2 字段口径表（出现次数 = 2578 为全覆盖）

| 字段 | 覆盖 | 含义 |
| --- | --- | --- |
| `id` `name` `en` `lat` `lon` `city` `level` `area` `lvConf` `tier` `driveMin` `tag` `spot` `tips` `q` | 2578 | 全覆盖 |
| `src` | 2506 | **72 条缺失** |
| `ctripBiz` | 153 | 携程 businessId |

- `en` 只有 76 条非空（英文名覆盖率极低，做国际化不能靠它）。
- `level`：`4A` 711、`3A` 454、`5A` 153、`2A` 86、`1A` 1、**无等级 null 1173**（无等级是多数，图钉分层必须兜住 null）。
- `lvConf`：`high` 967、`medium` 578、`low` 1033（名录可信度）。
- `driveMin`：全部有值，范围 **25 – 383.4** 分钟。
- 城市 31 个。

### 2.3 `src` 枚举（数据来源可追溯性）

`ctrip_unrated` 1027、`prov_浙江` 331、`prov_jiangsu` 193、`roam` 272、`prov_zhejiang` 82、`atlas` 148、`ctrip_missing` 80、`prov_安徽` 74、`prov_江苏` 95、`prov_anhui` 27、`ctrip` 139、`prov_上海` 22、`roam+prov_上海` 2、`ctrip_area` 14、无 `src` 72。

> **迁移要点（缺陷）**：省名存在**两套写法并存** —— `prov_浙江`/`prov_zhejiang`、`prov_江苏`/`prov_jiangsu`、`prov_安徽`/`prov_anhui`。按 `src` 做统计或过滤会漏。新项目应**在管线末端统一省名枚举**。

### 2.4 车程模型（关键可迁移量）

- 拟合式：`driveMin = 46.358 + 0.6666 × 直线距离(km)`，`R² = 0.9815`，`n = 1005`（`build/merge_spots.py:147-162` 现场最小二乘拟合；`meta.merge.driveModel` 亦记录同值）。
- **含义**：模型自带 **46.358 分钟固定项**（城区拥堵/换乘/停车），斜率 0.6666 min/km 远低于直线车速，说明是「经验折算」。
- **迁移要点**：换城市必须**重新拟合** `a` 与 `b`（高速公路密度、拥堵、换乘方式都会改这两个数），直接搬 46.358 会整体偏移。

### 2.5 车程分档 `tiers`

`data/spots.json` 的 `tiers`（同 `__TIERS`）：

| 档 | 名称 | 区间 | 色值 | 图钉高度 | 实际条数 | 说明文案 |
| --- | --- | --- | --- | --- | --- | --- |
| A | 近程 | ≤1.5 h | `#f4a261` | 3.4 | 268 | 上海及近郊，半日可达 |
| B | 中程 | 1.5–3 h | `#2a9d8f` | 2.6 | 969 | 苏锡常·嘉兴·杭州北线 |
| C | 远程 | 3–4.5 h | `#4d8fce` | 2.0 | 907 | 南京·扬州·宁波·浙西 |
| D | 极限 | 4.5–5 h | `#9a6fb8` | 1.5 | 434 | 皖南·浙南·苏北边界 |

图例 chip 与说明：`build/index_template.html:50-53`（chip）、`build/index_template.html:84-87`（图例行）。
> **迁移要点**：`tiers` 是**数据层**定义（换地区时改档位区间与文案），但 4 个固定色 `#f4a261/#2a9d8f/#4d8fce/#9a6fb8` 同时写死在 CSS 变量 `--a/--b/--c/--d`（`build/app.css:6`），两处必须同步改。

### 2.6 `q` 字段的真相（易踩坑）

- 数据层**确实**保存了 `q` 检索关键词数组：`merge_spots.py:314` 写 `"q": [c["name"]]`；`merge_area_spots.py:217` 与 `add_missing_spots.py:97` 写 3 条 `[name, 区县+name, "name 门票"]`。
- 但前端 `queryHit` **不使用 `q`**：只匹配 `name + en + city + tag + area + spot`（`build/app.js:1861-1865`）。
- 结论：**`q` 目前是死字段**。新项目若想启用它，改 `queryHit` 一处即可（`build/app.js:1864`）。
- 另：r92 曾对 `q` 做繁简归一（`build/_r92_merge_dupes.py:128-130`），但 `dedupe_spots_pass2.py` 未补这一步 ⇒ **重跑名录管线会让繁体名回来**（见 §10.2）。

### 2.7 其他资产 schema（均为 `build/assets/*.json`）

| 资产 | 关键结构 | 数量 / 参数 |
| --- | --- | --- |
| `places.json` | `{meta:{source:"省/市/县：阿里云 DataV GeoAtlas；镇：OpenFreeMap 矢量瓦片 place=town", levels:[省,市,县,镇]}, items:[lv,lon,lat,name,rank]}` | **4666** 条；lv1=9 / lv2=48 / lv3=359 / lv4=4250 |
| `photos.json` | `[{file:"photos/<id>.jpg", w, h, source, sourceUrl, title, query}]` | 76 条 |
| `elev.json` | `{grid_w,grid_h,scale,lat_top,lat_bot,lon_left,lon_right,data(base64)}` | `grid_w=420, grid_h=424, scale=16.0` |
| `region.json` | `{meta:{source, method, units[46], countyCitySkipped{宜兴:无锡}, extraCities[金华,丽水,淮安,铜陵], extraCounties, countyGroups}, units:[{name,adcode,polygons}]}` | 46 unit / 110 ring |
| `roads.json` | `{meta:{source:"OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层，z10）", classes:[secondary,primary,trunk,motorway], labels:{motorway:高速,trunk:国道/快速路,primary:省道/主干道,secondary:县道}, quant:10000, tol:0.0006, segments:120408, points:467286, counts:{secondary:35034,motorway:28528,primary:30810,trunk:26036}}, bbox, data(base64)}` | 12 万段 |
| `road_labels.json` | `{meta:{source, classes, spacing_deg:0.32, same_min_deg:0.55, any_min_deg:0.14, counts:{motorway:318,trunk:173}}, items:[clsIdx,lon,lat,text]}` | 491 条 |
| `water_labels.json` | `{source, items:[kind,lon,lat,name,rank]}`（kind 0=湖 / 1=河） | 465 条 |
| `water_region.json` | `{items:[kind,name,lon,lat]}` | 19 条圈内代表点 |
| `sea.json` | `size=[1408,1664], down=4, dOpenKm=4.0, dSeaKm=14.0, coreMinFrac=0.02, gradLoKm=45.0, gradHiKm=130.0, gateDilatePx=2, rescueInKm=12.0, rescueSeaKm=30.0, kmPerPx=[0.5227,0.5219], waterFrac=0.3805, seaFrac=0.3028, gateFrac=0.3177, coreFrac=0.2763, coreComps=72, coreKept=1` | — |
| `mask.json` | `size=[4096,4096], holeFilled=115208, outsideRatio=0.5685, rescuePx=2638, rescueInKm=12.0, rescueSeaKm=30.0` | — |
| `roadmask.json` | `size=[4096,4096], rescueKm=150.0, dilatePx=3, polylines=120408, connected=92035, rescuePx=114, stretches=153, keptStretches=1, droppedHiddenLand=127, droppedSingleAnchor=25` | — |
| `atlas.json` | `z=10, x_min=841, x_max=862, y_min=405, y_max=430, width=5632, height=6656, bbox{lon 115.6640625–123.3984375, lat 27.3717673–35.1738083}` | 22 块瓦片拼成 |
| `levels.json` | `{meta:{source:"文化和旅游部 / 各省文旅厅 A 级旅游景区名录", count:76, generated:"2026-12-12"}, levels:{id:{level,area,source,confidence}}}` | 76 条官方名录 |
| `ctrip.json` | `{城市名: "https://you.ctrip.com/sight/<slug><id>.html"}` | 36 条城市级兜底 |
| `ctrip_poi.json` | `{url,poiId,businessId,districtId,name,level,match,score,nameScore,districtBonus,km,src,districtName}` | **1679** 条，覆盖率 1679/2578 = **65.1%**（判据 ≥60%） |

> **迁移要点**：`places.json` 4666 条 / 省9·市48·县359·镇4250 是**本区域行政地名的实际体量**，新区域完全不同（见 §10.2）。
> `ctrip_poi` 65.1% 覆盖率靠「城市兜底链接」补齐剩余 34.9%（`build/app.js:1905`）。

---

## 3. 地理与投影模型

### 3.1 地理范围（来自高程网格）

`build/assets/elev.json`：`lon_left=115.6640625`、`lon_right=123.3984375`、`lat_top=35.17380831799958`、`lat_bot=27.371767300523036`，`grid_w=420`、`grid_h=424`、`scale=16.0`。

代码读取：`build/app.js:30-31`（`LON0/LON1/LAT_TOP/LAT_BOT`）。

### 3.2 墨卡托换算

```
R_EARTH   = 6371.0 km          build/app.js:20
EARTH_CIRC= 40030.173 km       build/app.js:20
mercY(lat)= ln(tan(π/4 + lat·π/360))                  build/app.js:21
lonToU(lon) = (lon+180)/360                          build/app.js:23
latToV(lat) = 0.5 - mercY(lat)/(2π)                   build/app.js:24
MW = (LON1-LON0)/360 · EARTH_CIRC                    build/app.js:32   (km)
MH = (mercY(LAT_TOP) - mercY(LAT_BOT)) · R_EARTH      build/app.js:33   (km)
```

- `mercY` 是**归一化**墨卡托（分母 2π），`latToV` 因此给出 v∈[0,1]，v=0 在北。
- 区域 u/v 由范围裁剪：`U0/U1 = lonToU(LON0/LON1)`、`V0/V1 = latToV(LAT_TOP/LAT_BOT)`（`build/app.js:34-35`）。
- 高程采样 `elevAtU(u,v)` 双线性插值 × `scale`（`build/app.js:45-53`）。

### 3.3 世界坐标

```
worldOfUV(u,v) = { x:(u-0.5)·MW,  y:(0.5-v)·MH,  z: elevAtU(u,v)/1000 }   build/app.js:60-62
```

- x/y 以**图幅中心**为原点，单位 **km**；z 是**km**（米 ÷ 1000）。
- `worldOfSpot` 同式（`build/app.js:63-66`）。

### 3.4 相机模型

```
camera = new THREE.PerspectiveCamera(45, 1, 1.5, 9000)   build/app.js:87
```

- FOV 45°，near 1.5，far 9000（世界单位 km ⇒ 9000 km 远裁剪面）。
- 相机状态 `cam = {lon, lat, dist, bearing, pitch}`（`build/app.js:103-104` 定义 `defaultView()`，`build/app.js:109` 赋给 `state.cam`）。

### 3.5 `pitch` / `bearing` / `dist` 语义

| 量 | 含义 | 关键常量与行号 |
| --- | --- | --- |
| `pitch` | 相机俯仰角（rad）。`0` = 水平贴地看，`π/2` = 正俯视 | `TOP_PITCH = Math.PI/2`（`build/app.js:90`）、`TOP_EPS = 0.02`（`build/app.js:91`）；夹取 `clamp(pitch+dy·0.0035, 0.16, TOP_PITCH)`（`build/app.js:1702`） |
| `bearing` | 水平角（rad）。左键拖**不变**，右键/Ctrl+左键拖改变 | `bearing -= dx·0.0042`（`build/app.js:1700`） |
| `dist` | 相机到目标的距离，**km** | 注释明示「`state.cur.dist` 与世界坐标同为 km」（`build/app.js:1710`） |
| 缩放 | 滚轮指数缩放 | `dist *= exp(clamp(deltaY, ±220)·0.0011)`，夹取 `[26, 1700]`（`build/app.js:1749`、`build/app.js:1761`）；双指 `dist *= pinch/d`，同样夹取（`build/app.js:1775`） |
| 缩放按钮 | 1× = 默认视角距离 | `ZOOM_REF = PANO_DIST`（`build/app.js:123`）、`ZOOM_STEPS = [0.5,1,1.5,2,3,5,8]`（`build/app.js:124`）、逐级 `dist = clamp(ZOOM_REF/target, 26, 1700)`（`build/app.js:2041`） |

### 3.6 默认视角 / 全景 / 俯视（**r93 已改**）

```
PANO_DLAT = -0.6, PANO_DIST = 1200, PANO_PITCH = 0.74      build/app.js:92
panoramaView() → { lon: 图幅经度中点, lat: 图幅纬度中点 + PANO_DLAT, dist: 1200, pitch: 0.74 }   build/app.js:94-97
defaultView()  → { ...panoramaView(), bearing: -0.35, pitch: TOP_PITCH }                        build/app.js:101-104
state.topLock = true                                                                  build/app.js:108
state.cam     = defaultView()                                                          build/app.js:109
```

- 源码注释写明理由：俯视时可视范围 ≈ `2·dist·tan(22.5°) ≈ 0.828·dist`；`dist=1200` ⇒ 约 994 km，而图幅高 `MH ≈ 1020 km`、实际有内容纬度跨度 ≈ 737 km ⇒ 俯视也能看全（`build/app.js:98-100`）。
- **迁移要点**：新区域如果图幅长宽比不同，`PANO_DIST=1200` 和 `PANO_DLAT=-0.6` **必须重算**（用上面那条 `0.828·dist` 公式），否则默认视角会看不全或看太远。
- ⚠️ `build/app.js:535` 的注释仍写「默认全景（dist≈760）只画高速」，是 r92 时代的**过期注释**；实际默认 dist 已是 1200。公路 LOD 按 `dist` **绝对值**判定，与 `ZOOM_REF` 无关。

### 3.7 单位口径陷阱（务必分清）

| 量 | 单位 | 依据 |
| --- | --- | --- |
| `state.cur.dist`、世界坐标 x/y | **km** | `build/app.js:1710` 注释；`MW/MH` 以 km 构造（`build/app.js:32-33`） |
| `worldOfUV().x/y` 在**去重阈值**语境下 | 按**米**使用 | `DUP_M_*` 常量注释「worldOfUV 的单位是米」（`build/app.js:2394`）——与上面的 km 口径**冲突**，见 §6.7 |
| `z` | km（米 ÷ 1000） | `build/app.js:61` |
| 纬度/经度 | 度 | `build/app.js:23-24` |
| 距离文本 | 分钟 → km 用 `round(min·1.45)` | `build/app.js:1804` |

> **迁移要点**：新项目必须**统一并写进注释**一套单位。本仓库正是在此处留下矛盾（km vs m），极易在新地区复现。

---

## 4. 渲染分层

顺序 = 渲染顺序（底 → 顶）：

| # | 层 | 实现 | 开关 | 关键常量 |
| --- | --- | --- | --- | --- |
| 1 | 地形网格 | `N = 480` 网格的 PlaneGeometry，顶点高程来自 `elevAtU` | 恒开 | `build/app.js:138` |
| 2 | 底图纹理 | `__ATLAS_CLEAN`（地图）/ `__ATLAS_SAT`（卫星） | `state.baseOn` / 图层面板「底图」 | `build/build_html.py:89,95`；`state.baseOn`（`build/app.js:107`） |
| 3 | 分层设色（hypsometric） | 着色器 `hypo(h)` 8 档 | `uTint`（滑杆 0–1，默认 0.80） | `build/app.js:233-243`；`state.tint`（`build/app.js:106`）；滑杆 `build/index_template.html:96` |
| 4 | 晕渲（hillshade） | 着色器法向 × `uSun` | `uShade`（默认 1.0） | `build/app.js:272-277`；`state.shade`（`build/app.js:106`） |
| 5 | 等高线 | 细线 100 m、粗线 500 m | 恒开（`uContour`） | `build/app.js:285-286`；`uContour=100`（`build/app.js:148`）；图例 `build/index_template.html:97` |
| 6 | 地形垂直夸张 | `p.z *= uVex` | `uVex`（默认 **24.0**） | `build/app.js:106`、`build/app.js:192` |
| 7 | 区域遮罩（圈外擦除） | `__MASK` PNG，alpha = 圈外遮罩 × 非海域 | `state.maskOn` → `uMaskOn` | `build/app.js:148,315`；图例说明 `build/index_template.html:98` |
| 8 | 海域 / 海岸过渡 | 底图水色判据 `wat` + 海→内陆色带 | 随底图 | `build/app.js:259`、`build/app.js:290` |
| 9 | 公路网（矢量 ribbon） | 4 等级 Line/贴地 ribbon，半宽随距离自适应 | `state.roadOn` + 每级勾选 | `build/app.js:524-529`；`build/app.js:2125-2132` |
| 10 | 道路专用遮罩 | `__ROADMASK` PNG | `uRoadMaskOn`（关闭时退回 `uMask`） | `build/app.js:563`、`build/build_html.py:67` |
| 11 | 地名（Canvas 2D） | `#geo` 画布，4 级样式 | `state.placeLv`（0–4）+ 「地名」分段按钮 | `build/app.js:723-728`；`build/app.js:107` |
| 12 | 路名（Canvas 2D） | 同上画布 | `state.roadNameOn` | `build/app.js:863-869` |
| 13 | DOM 标签层 | `#labels` 容器，`z-index:10; isolation:isolate` | 各子开关 | `build/app.css:24` |
| 13a | 水系名 | `.lbl.watername` | `state.waterNameOn` | `build/app.js:986`；`build/app.css:216-220` |
| 13b | 山名 / 海拔 | `.lbl.peakname` / `.lbl.peak` | `state.peakNameOn`（只管山名，**不管海拔**） | `build/app.js:1074,2248`；`build/app.css:207-208` |
| 13c | 图钉标签 | `.lbl` | 随图钉 | `build/app.css:141-145` |
| 14 | 图钉 / 徽标 | WebGL 几何 | 随等级勾选 | `build/app.js:1496-1501` |
| 15 | 面板 UI | 顶栏 / 侧栏 / 图层 / 详情 / 导览条 | — | `build/app.css:29,47-49,92,175,232,237,244` |

### 4.1 卫星模式常量

| 常量 | 值 | 行号 |
| --- | --- | --- |
| `SAT_SATURATE` | 1.38 | `build/app.js:207` |
| `SAT_GAMMA` | 0.88 | `build/app.js`（与上同块，`SAT_GAMMA` 紧随 `SAT_SATURATE`） |
| `SAT_GAIN` | 1.06 | 同上 |
| `SAT_DETAIL_REF / LO / HI` | 0.62 / 0.72 / 1.12 | 同上 |
| `SAT_TINT` | 0.28 | `build/app.js:213` |
| `SAT_SHADE_LO / HI` | 0.34 / 0.94 | `build/app.js:214-215` |
| `SAT_SLOPE_DARK` | 0.14 | 同上块 |
| `SAT_CONTOUR` | 0.35 | 同上块 |

配套：`uFog = 0x16354b`、`uFogDensity = 0.00009`（`build/app.js:147`）；太阳方向 `uSun = (-0.45, 0.62, 0.65)`（`build/app.js:145`），运行时随 `sunAz` 改写（`build/app.js:2086`）。
地图模式晕渲上下限 `0.42 / 0.70`，卫星模式 `0.34 / 0.94`（`build/app.js:276`）。

---

## 5. 配色与视觉规范

### 5.1 设计 token（`build/app.css:2-7`）

```
--bg1:#0b1a2b; --bg2:#123047; --bg3:#2b4b63;
--panel:rgba(13,26,40,.86); --panel2:rgba(10,20,32,.94);
--line:rgba(255,255,255,.10); --line2:rgba(255,255,255,.18);
--txt:#eaf2f8; --txt2:#9fb3c4; --txt3:#6f879b;
--a:#f4a261; --b:#2a9d8f; --c:#4d8fce; --d:#9a6fb8;
--shadow:0 10px 34px rgba(0,0,0,.45);
```

页面底：`background:#0a1622` + 径向渐变 `#1d4a6b → #123047 → #0a1622`（`build/app.css:10,14-15`）。**全站只有深色主题**，无浅色主题。

### 5.2 海拔分层设色（8 档，着色器内为归一化 RGB）

| 档位 | 着色器 RGB | 图例 hex | 刻度 |
| --- | --- | --- | --- |
| 2–50 m 平原深绿 | `vec3(0.310,0.522,0.278)` | `#4f8547` | 0 |
| 50–150 m 浅绿 | `vec3(0.545,0.725,0.388)` | `#8bb963` | 50 |
| 150–300 m 黄绿 | `vec3(0.820,0.808,0.420)` | `#d1ce6b` | 150 |
| 300–500 m 麦黄 | `vec3(0.933,0.741,0.345)` | `#eebd58` | 300 |
| 500–800 m 橙棕 | `vec3(0.871,0.569,0.302)` | `#de914d` | 500 |
| 800–1100 m 棕红 | `vec3(0.729,0.396,0.259)` | `#ba6542` | 800 |
| 1100–1400 m 深棕红 | `vec3(0.541,0.290,0.243)` | `#8a4a3e` | 1100 |
| >1400 m 灰白 | `vec3(0.937,0.925,0.914)` | `#efece9` | 1400+ |

- 着色器：`build/app.js:233-243`；过渡带 `smoothstep(lo-0.10·(hi-lo), lo+0.10·(hi-lo), h)`（`build/app.js:230-232`）。
- 图例 swatch：`build/index_template.html:92-93`；刻度：`build/index_template.html:95`。
- **迁移要点**：档位边界是**本区域高程分布**决定的（华东低平 + 皖南浙西高山）。新区域必须**按该区域高程直方图重划档**，照搬会出现「全图一色」或「只有最高点有颜色」。

### 5.3 景区等级色（5A–1A）

| 等级 | 色值 | 头高系数 | 光晕 | 双环 | 徽标文字色 |
| --- | --- | --- | --- | --- | --- |
| 5A | `#ffd23f` | 1.45 | 0.34 | ✅ | `#3a2a00` |
| 4A | `#ff6b5e` | 1.22 | 0.20 | — | `#fff` |
| 3A | `#4cc9f0` | 1.06 | 0.10 | — | `#05222e` |
| 2A | `#9fb3c8` | 1.00 | 0.00 | — | `#0d1520` |
| 1A | `#7d8b99` | 1.00 | 0.00 | — | `#0d1520` |

- 渲染侧：`build/app.js:1432-1436`；CSS 徽标 `.lv5`–`.lv1`：`build/app.css:260-264`。
- 5A 双环是**硬性验收项**（`build/verify_iso.mjs:574`）。
- 等级文字色（`#3a2a00/#fff/#05222e/#0d1520/#0d1520`）= 徽标底色上叠加的等级字。

### 5.4 车程分档色与高度

见 §2.5；色值同时写在 `data/spots.json.tiers` 与 `build/app.css:6`。

### 5.5 标签配色（DOM 标签）

| 标签类型 | 字号/字重 | 字色 | 底色 | 描边 | 额外 | 行号 |
| --- | --- | --- | --- | --- | --- | --- |
| `.lbl` 基础 | 12 px | `#e8f1f8` | `rgba(9,20,32,.74)` | `rgba(255,255,255,.2)` | `padding:2px 8px; border-radius:20px; text-shadow:0 1px 3px rgba(0,0,0,.85)` | `build/app.css:141-145` |
| `.lbl:hover` | — | — | `rgba(9,20,32,.95)` | `rgba(255,255,255,.45)` | `z-index:999!important` | `build/app.css:155-157` |
| `.lbl.tiny` | 11 px | — | — | — | `padding:1px 6px; opacity:.85` | `build/app.css:158` |
| `.lbl.lvlonly` | hover 时 12 px | — | — | — | 常态 `.nm{display:none}`，只显等级徽标 | `build/app.css:160-166` |
| `.lbl.act`（选中） | 12.5 px / 700 | `#1a1005` | `rgba(244,162,97,.95)` | `#ffd9ae` | `box-shadow:0 0 16px rgba(244,162,97,.75); z-index:5` | `build/app.css:167-168` |
| `.lbl.peak`（海拔） | 10 px | `#ffd9ae` | `rgba(26,16,6,.74)` | `rgba(255,200,140,.45)` | `padding:1px 6px` | `build/app.css:207` |
| `.lbl.peakname`（山名） | 12 px / 700 | `#eaffd8` | `rgba(6,26,14,.92)` | `rgba(150,220,140,.62)` | — | `build/app.css:208` |
| `.lbl.peakname:hover` / `.pkhover` | — | — | `rgba(12,48,24,.96)` | `rgba(196,255,180,.92)` | `box-shadow:0 0 18px rgba(120,220,130,.6); z-index:999!important` | `build/app.css:211,213` |
| `.lbl.watername` | 12 px / 700 | — | — | — | `letter-spacing:.5px; padding:2px 8px` | `build/app.css:216-217` |
| `.lbl.watername.lake` | — | `#eaf9ff` | `rgba(16,104,152,.9)` | `rgba(150,228,255,.8)` | `box-shadow:0 0 12px rgba(56,189,248,.5)` | `build/app.css:219` |
| `.lbl.watername.river` | — | `#d8f2ff` | `rgba(12,74,130,.86)` | `rgba(118,205,255,.66)` | `box-shadow:0 0 9px rgba(56,189,248,.34)` | `build/app.css:220` |
| `.lbl.edge`（边缘名） | 10.5 px / 700 | `#241505` | `rgba(255,179,71,.95)` | `#ffd9ae` | `box-shadow:0 0 14px rgba(255,179,71,.65); z-index:4` | `build/app.css:228-229` |

图标：`.wicon` 11×11 px（`build/app.css:222`）、`.micon` 13×13 px（`build/app.css:224`）、`.lbl.peak .micon` 9×9 px（`build/app.css:225`）；SVG 源 `WATER_ICON_SVG`（`build/app.js:974`）、`MOUNTAIN_ICON_SVG`（`build/app.js:1186`）、`ELEV_ICON_SVG`（`build/app.js:1190`）。

> **迁移要点**：山名（深绿）/水系（蓝）/海拔（暖褐）三套底色是**必须区分开**的语义配色，验收有硬判据：水系底色亮度必须高于山名、山名 G 通道最高、水系 B 通道最高（`build/_probe_r91.mjs:217-223`）。新项目沿用同一套语义映射即可通过。

### 5.6 面板与图例配色

| 元素 | 值 | 行号 |
| --- | --- | --- |
| 侧栏 | `background:var(--panel)`，`backdrop-filter:blur(14px)`，宽 **326 px**，`z-index:25` | `build/app.css:47-49` |
| 详情面板 | `z-index:26`，`box-shadow:var(--shadow)` | `build/app.css:92` |
| 图层/图例面板 | `z-index:24`，`border-radius:12px; padding:11px 13px; font-size:11px; max-width:280px` | `build/app.css:175` |
| 侧栏收起按钮 | `left:338px; top:66px; z-index:27`，圆形 26×26 px | `build/app.css:98,232` |
| 导览条 | `z-index:26`，`background:#0a1622` | `build/app.css:237` |
| 顶栏 | `z-index:30`，`linear-gradient(180deg,rgba(7,15,24,.92),rgba(7,15,24,.35) 70%,transparent)` | `build/app.css:28-29` |
| 加载层 | `z-index:60`，`background:#0a1622` | `build/app.css:244` |
| 主按钮（激活态） | `linear-gradient(135deg,#f4a261,#e76f51)`，文字 `#1b1206` | `build/app.css:37` |
| 次按钮（激活态） | `linear-gradient(135deg,#2a9d8f,#43aa8b)`，文字 `#04211b` | `build/app.css:38` |
| 图例按钮激活 | `background:rgba(244,162,97,.92); color:#1a1005` | `build/app.css:188` |
| 勾选框主色 | 公路/图层 `accent-color:#f4a261`（`build/app.css:270`）；图例等级 `accent-color:#7cc35a`（`build/app.css:197`） | — |

---

## 6. 标签与注记标准

### 6.1 三套绘制通道（务必区分）

| 通道 | 载体 | 用途 | 特点 |
| --- | --- | --- | --- |
| A. Canvas 2D `#geo` | 单张 2D 画布 | 地名、路名 | 与 WebGL 同屏，**不能单独 hover**；`placeStats` / `roadLabelStats` 统计 |
| B. DOM `.lbl` | `#labels` 容器内的绝对定位 div | 水系名、山名、海拔、图钉标签、边缘名 | 可 hover / 可点，`pointer-events:auto` |
| C. WebGL | 网格 / ribbon / 几何 | 地形、公路、图钉、徽标 | 拾取靠 raycaster |

标签层 `#labels{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:10;isolation:isolate}`（`build/app.css:24`）。`isolation:isolate` 让内部 inline z-index 只在标签层内比较，同时保证标签层整体低于顶栏/侧栏/图层/详情（`build/app.css:21-22`、`build/_probe_r80_ui.mjs:59,61`）。

### 6.2 地名（Canvas 层）

样式 `PLACE_STYLE`（`build/app.js:723-728`）：

| lv | 字号/字重 | 字色 | halo | pad |
| --- | --- | --- | --- | --- |
| 1 省 | 17 / 700 | `#ffe9a8` | `rgba(6,16,28,.92)` | 4 |
| 2 市 | 14 / 700 | `#ffffff` | `rgba(6,16,28,.90)` | 3 |
| 3 县 | 12.5 / 600 | `#e6f1ff` | `rgba(6,16,28,.86)` | 2 |
| 4 镇 | 11 / 500 | `#d3e2f2` | `rgba(6,16,28,.80)` | 1 |

- 字体栈：`"PingFang SC","Microsoft YaHei","Hiragino Sans GB",system-ui,sans-serif`（`build/app.js:736`）。
- 候选位：省/市 **13 个** `PLACE_OFFS`（`build/app.js:742-744`）；县/镇只原位 `PLACE_OFFS0 = [[0,0]]`（`build/app.js:738`，选取逻辑 `build/app.js:801`）。
- 依据：r91 新增 142 个图钉后，省名 5 个候选位全被占住 ⇒ 省注记整条消失（实测 lv1 1→0），因此候选位扩到 13 个（`build/app.js:739-741`）。
- 默认层级 = 市(2)（`build/app.js:107`），面板用分段按钮切 0–4（`build/app.js:320` 判据、`build/verify_layers.mjs:316`）。

### 6.3 路名（Canvas 层）

样式 `ROADLABEL_STYLE`（`build/app.js:863-868`）+ 描边线宽 `ROADLABEL_HALO_W = 3.8`（`build/app.js:869`）：

| 等级 | 字号/字重 | 字色 | halo |
| --- | --- | --- | --- |
| motorway | 13.5 / 700 | `#fff6dc` | `rgba(40,8,4,.94)` |
| trunk | 12.5 / 700 | `#ffeec8` | `rgba(38,18,4,.94)` |
| primary | 12 / 600 | `#f6f8fc` | `rgba(14,18,26,.92)` |
| secondary | 11.5 / 600 | `#eaf0f8` | `rgba(14,18,26,.90)` |

设计说明：路名画在底图之上（卫星影像杂、亮度起伏大），用「暖白字 + 深色描边」保证可读（`build/app.js:860-862`）。

### 6.4 水系名

- 样式 `.lbl.watername`，湖/河两套配色（见 §5.5）。
- 缩放分级 `waterRankLimit(dist)`（`build/app.js:963`）：`dist > 620 → rank0`；`dist > 260 → rank1`；否则 `rank2`。远处只放 rank0 地标，推近放开 rank1/rank2（判据 `build/_probe_water_topdown.mjs:112-113,132`）。
- z-index `1`（`build/app.js:986`），低于图钉标签（100+）。
- 遮罩开启时圈外不画水系名；关掉遮罩后圈外水系名出现（证明遮罩真的生效）—— `build/_probe_r89.mjs:174,182`。

### 6.5 山名与海拔

- 判定：`MOUNTAIN_SUFFIX = /[山峰岭岗崖尖嶂崮岫]$/`（`build/app.js:1226`），`isMountainSpot` 用 `shortName` 判（`build/app.js:1228`）。
- 生成（`build/app.js:1340-1370`）：
  - 山峰标签取局部极大值且 `≥ 700 m`，u/v 必须在 `[0.05,0.95]`，圈外不标（`build/app.js:1350` 附近）。
  - 山系景区在 **9 km** 内取最高点，`R = 9/(EARTH_CIRC/360) ≈ 0.081°`（`build/app.js:1338`）；无点则标景区自身坐标（`build/app.js:1354`）。
  - 无主山峰的海拔标签要避开山系 **14 km**（`R2`，`build/app.js:1359`），最多 8 条。
- 样式：山名 `.lbl.peakname`、海拔 `.lbl.peak`（§5.5），分别带山形/海拔图标。
- 开关：`state.peakNameOn` **只管山名**，关掉不影响海拔标签（`build/app.js:1074,2248`；判据 `build/_probe_r91.mjs:168-170`）。
- 山名标签「软占位」（不再硬占位框）——`build/app.js:784`。

### 6.6 图钉标签与 z-index 层级

| 层 | z-index | 来源 |
| --- | --- | --- |
| 水系名 | 1 | `build/app.js:986` |
| 边缘名 `.lbl.edge` | 4 | `build/app.css:229` |
| 选中标签 `.lbl.act` | 5 | `build/app.css:168` |
| 山名标签 | 6 | `build/app.js:1210` |
| 图钉标签（按等级） | `LV_Z = [500,400,300,200,150,100]`（5A→无等级） | `build/app.js:2269` |
| 选中图钉标签 | 900 | `build/app.js:2305` |
| 悬停山名标签 | 999!important | `build/app.css:157,211` |

> **已知缺陷（写进 skill 的坑）**：山名标签基础层级 6 **低于**图钉标签 100–500 ⇒ 常态下图钉压住山名时收不到 `:hover`。当前靠 `.pkhover` 几何兜底（`build/app.css:213`）强制置顶（`build/_probe_r92.mjs:166`）。新项目建议直接给山名 ≥100 的层级。

### 6.7 去重规则（`dedupeLabels`，`build/app.js:2396`）

常量（`build/app.js:2394`）：

```
DUP_PX = 60        屏幕像素
DUP_M_SAME = 8000  米
DUP_M_NEAR = 2500  米
DUP_M_SUB  = 2000  米
```

判定（`build/app.js:2429-2435`）：
1. 文字完全相同 ⇒ 地理距离 ≤ 8 km **且** 屏幕 ≤ 60 px ⇒ 判重；
2. 名字互相包含（"朱家尖" ⊃ "朱家尖白山"）⇒ 收紧到 ≤ 2 km **且** ≤ 60 px；
3. 处于 2.5–8 km 的「近重名」⇒ 仍需屏幕 ≤ 60 px；
4. 优先级：**山名标签 > 图钉标签**；
5. 处理方式：只 `display:none`，**不回收占位框**。

背景数据：r92 前全景视角下「完全重名」的可见标签有 62 组（`build/app.js:2385` 注释）；r92 后重叠重名组 = 0（`build/_probe_r92.mjs:97`）。

> **迁移要点**：`DUP_M_*` 的单位在源码注释里写「worldOfUV 的单位是米」（`build/app.js:2394`），但 `MW/MH` 是 km（§3.7）——**这是一处真实的单位矛盾**。新项目必须先定死单位再定阈值，否则 8000 这个数会大 1000 倍。

### 6.8 LOD 闸门（缩放分级）

```
LV_GATE   = [1e9, 1e9, 900, 620, 420, 420]   build/app.js:2268   各等级出现的最大镜头距离 dist
NAME_GATE = [380, 380, 300, 250, 210, 210]   build/app.js:2298   各等级显示名称的最大 dist
```

数组下标顺序 = 等级序（5A, 4A, 3A, 2A, 1A, 无等级）：
- 5A/4A **任何距离都显示**；3A 需 `dist ≤ 900`；2A 需 `≤ 620`；1A 与无等级 `≤ 420`。
- 名称另有更严的闸门：5A/4A `≤ 380`；3A `≤ 300`；2A `≤ 250`；1A/无 `≤ 210`。
- 语义：**勾选与「推近才显名」是两件事**（`build/app.js:1468` 注释）。
- 「远处只显等级徽标、推近显示名称」由 `.lbl.lvlonly` 实现（`build/app.css:160-166`），判据 `build/_probe_r91.mjs:134`。

公路网另有独立 LOD（按 `dist` 绝对值）：

```
ROAD_LOD = { motorway: null, trunk:{far:660,near:580}, primary:{far:470,near:400}, secondary:{far:330,near:265} }   build/app.js:537-542
```

线宽随距离线性收放：`ROAD_MIN_HALF_PX=1.3`（`build/app.js:556`）、`ROAD_MIN_HALF_PX_FLOOR=0.9`（`build/app.js:548`）、`ROAD_ZOOM_FAR=1080`、`ROAD_ZOOM_NEAR=300`（`build/app.js:557`）、`ROAD_ZOOM_MIN=0.45`（`build/app.js:558`）；合成式 `build/app.js:2363-2366`。

### 6.9 落位与遮挡算法

- 图钉标签四方位候选（`build/app.js:2319-2324`）：
  - `up` = 上 14 px；`down` = 下 14 px；`right` = 右 12 px；`left` = 左 12 px。
- 碰撞间隙 `LBL_GAP = 2`（`build/app.js:2315`）；碰撞盒 = iso 标签盒 ∪ 图钉标签盒 ∪ 已放置标签盒（`build/app.js:2314,2331`）。
- 四个候选全被占 ⇒ **隐藏标签**（`build/app.js:2335`），不做叠放。
- 图钉遮挡圆：半径 `r = min(40, max(4, |Δs.x|))`（`build/app.js:2287`），重叠判据 `(r + o[2])·1.1`（`build/app.js:2289`）。
- 标签宽高用 `offsetWidth/offsetHeight` 实测（`build/app.js:2311`）。
- 地名之间零重叠是硬判据（`build/verify_layers.mjs:309`）；路名不与地名重叠（`build/verify_roadlabels.mjs:138`）。

### 6.10 名称精简 `cleanName`（`build/app.js:1245`）

规则（按执行顺序）：
1. 剥括号内容；
2. 剥省名：名单 `PROVINCES`（`build/app.js:1236`），另含带/不带后缀两种形式（`build/app.js:1251,1256`）；
3. 剥通用行政区前缀：`ADMIN_RE = /^[\u4e00-\u9fa5]{2,4}(省|市|区|县)/`（`build/app.js:1274`）；
4. 剥通用后缀 `NAME_SUFFIX`（`build/app.js:1242`）；**r93 起末尾「保护区」不剥**（`build/app.js:1238`）；
5. 纯通用词直接判否：`GENERIC_ONLY`（`build/app.js:1243`，命中即返回 false，`build/app.js:1260`）；
6. 剥后不足 2 字 ⇒ 回退原名（`build/app.js:1261` 判据）；
7. 单条特例映射 `NAME_FIX = { '宁海湾横山岛': '海湾横山岛' }`（`build/app.js:1244`，应用点 `build/app.js:1310`）；
8. 「行政前缀与专名连写」兜底（`build/app.js:1307`）。

> **迁移要点**：这一整套是**为中文景区名定制**的。`PROVINCES`/`GENERIC_ONLY`/`NAME_SUFFIX` 全部是中文正则 ⇒ 换到非中文地区必须**整块替换**，不能沿用。

---

## 7. 图钉与交互规范

### 7.1 图钉几何（`build/app.js:1496-1501`）

| 部件 | 几何 | 参数 |
| --- | --- | --- |
| 锥体 | `ConeGeometry` | `0.34, 0.9, 16` |
| 球头 | `SphereGeometry` | `0.30, 20, 14` |
| 内环 | `RingGeometry` | `0.85, 1.12, 40` |
| 外环（5A 双环） | `RingGeometry` | `1.38, 1.66, 48` |
| 圆盘（徽标底） | `CircleGeometry` | `0.62, 24` |
| 光柱 | `CylinderGeometry` | `0.12, 0.30, 1, 12, 1, true` |

- 图钉整体缩放 `s = state.cur.dist / 150`（`build/app.js:1619`）；图钉悬浮高度 `tier.height · (dist/150)`（`build/app.js:2280`）。
- 选中态：光环不透明度 `0.55 + 0.45·pulse`，`pulse = 0.5+0.5·sin(now/380)`（`build/app.js:2343-2348`）；外环不透明度 `0.30+0.40·pulse`（`build/app.js:2350`）。
- 非选中态光环不透明度 = 等级 `glow` 值（`build/app.js:2346-2347`）。

### 7.2 车程分档 ⇒ 图钉高度

`A 3.4 / B 2.6 / C 2.0 / D 1.5`（`data/spots.json.tiers`，`build/app.js:2280` 使用）。

### 7.3 指针交互

| 行为 | 判定 | 行号 |
| --- | --- | --- |
| 拖模式 | `button === 2 \|\| ctrlKey` ⇒ 旋转；否则平移 | `build/app.js:1686` |
| 点击判定 | 位移 < 6 px | `build/app.js:1734` |
| 空白点击 | 取消选中 + 清原生选区（`clearSelection` 定义于 `build/app.js:1722`） | `build/app.js:1737,1739` |
| 拾取半径 | 26 px（`bd = 26`） | `build/app.js:1784` |
| 标签上的拖动 | 标签 `pointerdown` 转发到画布，不误选 | `build/app.js:1579`（图钉标签）、`build/app.js:1211`（山名标签） |
| 右键在标签上 | 也要能转视角（不能被标签吞掉） | `build/app.js:1580-1589` |
| 真空白点判据 | 离所有图钉 > 90 px | `build/_probe_r80_ui.mjs:160-176` |

### 7.4 侧栏 / 列表

- 宽 326 px（`build/app.css:47`），`top:56px`，可收起（`transform:translateX(-100%)`，`build/app.css:50`）。
- 列表分片：首屏 **150** 条（`state.listLimit`，`build/app.js:114`），滚动再 +150（`build/app.js:2101-2102`），切筛选/排序/搜索时重置为 150（`build/app.js:2095,2096,2110,2188`）。
- 排序：`drive`（默认）/ `tier` / `city`（`build/app.js:111`，模板选项 `build/index_template.html:44`）。
- 距离文本：`driveText(min)` 输出 `XhYYm`（`build/app.js:1800`）；`kmText(min) = round(min·1.45)`（`build/app.js:1804`）。
- 等级筛选 chip 5 个（5A/4A/3A/2A/未评级）（`build/app.js:113`）；判据 `build/_probe_r85_ui.mjs:38`。
- 侧栏 chip / 图例等级行 / 图层面板勾选框 **三处状态必须同步**（`build/_probe_r91.mjs:106`；`build/_probe_r85_ui.mjs:75`）。

### 7.5 搜索

- `queryHit` 匹配 `name + en + city + tag + area + spot`（`build/app.js:1861-1865`），**不含 `q`**（见 §2.6）。
- 输入即过滤：`searchEl.addEventListener('input', …)` 重置 `listLimit=150`（`build/app.js:2095`）。
- 判据：搜「古镇」命中 `0 < hit < total`；清空后回到全部（`build/_probe_r85_ui.mjs:110-111`）。

### 7.6 导览

- 自动播放间隔 **6500 ms**（`build/app.js:2005-2007`）。
- 速度 1×/2×/0.5× 循环（`state.speed`，`build/app.js:110`）。
- `step(dir)` 按 `state.order` 顺序循环；筛选后为空则不跳（`build/app.js:1993-1999`）。
- `focusSpot(id)`（`build/app.js:1985-1992`）：相机落到景点经纬，`dist = {A:62, B:92, C:128, D:168}`（`build/app.js:1990`），`pitch = topLocked() ? TOP_PITCH : 0.95`（`build/app.js:1991`）。
- 周边推荐：球面距离最近 5 个（`haversineKm`，`build/app.js:1868`），不列同名近邻（`build/_probe_r85_ui.mjs:125-127`）。

### 7.7 深链与携程外链

- 深链：选中时 `history.replaceState(null,'','#'+id)`（`build/app.js:1978`）；启动时读 `location.hash`（`build/app.js:2518`）。
- 携程链接形态：`https://you.ctrip.com/sight/{分区拼音}{分区id}/{businessId}.html`（注释与示例 `build/app.js:1893-1895`）；命中 `__CTRIPPOI[id].url`，否则退回 `__CTRIP[city]`，兜底 `https://you.ctrip.com/sight/shanghai2.html`（`build/app.js:1905`）。
- 硬判据：**不得出现 `?keyword=` 搜索页链接**，必须全部是详情页形态（`build/_probe_r89.mjs:121-122`）。

### 7.8 快捷键（`build/app.js:2118-2124`）

| 键 | 行为 |
| --- | --- |
| `Space` | 导览开/关（`preventDefault`） |
| `ArrowRight` / `ArrowLeft` | 下一站 / 上一站 |
| `Escape` | 关闭详情面板 |

输入框内不触发（`build/app.js:2119`）。

### 7.9 测试 API（`window.__app`，`build/app.js:2535`）

- 状态：`state` / `pins` / `camera` / `scene` / `renderer`；
- 操作：`select` / `focus` / `step` / `screenOf` / `worldOfSpot` / `pinScreen(id)` / `glow(id)`；
- 视角：`view{topPitch, isTopDown, setTopDown, locked, clearLock, pitch}`；
- 资产：`tierColors` / `region{present,units,rings,outsideRatio,holeFilled,labels,method,source,levels}` / `projectGeo(lon,lat)` / `maskAtGeo` / `seaAtGeo` / `setMask`；
- 图层：`layers{roads{...lod,lodOn,lodTable...}, places{...}, roadLabels{...}, waterLabels{...}, base{on,mode,kind,want,sat,clean,satAsset,settle}, peaks{stats,on,set,labels}}`；
- 另有 `window.__tour{play,pause,goto,step,order,index}` 与 `window.__READY`（`build/app.js:2621-2625`）。
- **迁移要点**：这套 API 是全部自动探针的抓手。新项目若不做等价 API，就得重写所有门禁。

---

## 8. 验收与门禁

### 8.1 编排

`build/_run_gates_r92.ps1`（35 行）按固定顺序跑 **15 步**：

| # | 步骤 | 行号 |
| --- | --- | --- |
| 1 | `_probe_r92.mjs` | `build/_run_gates_r92.ps1:18` |
| 2 | `_probe_r91.mjs` | `:19` |
| 3 | `_probe_r90.mjs` | `:20` |
| 4 | `_probe_r89.mjs` | `:21` |
| 5 | `_probe_water_topdown.mjs` | `:22` |
| 6 | `verify_iso.mjs` | `:23` |
| 7 | `verify_layers.mjs` | `:24` |
| 8 | `_probe_mask_south.mjs` | `:25` |
| 9 | `_probe_road_lod.mjs` | `:26` |
| 10 | `_probe_r80_ui.mjs` | `:27` |
| 11 | `_probe_r85_ui.mjs` | `:28` |
| 12 | `_probe_r87_fold.mjs` | `:29` |
| 13 | `verify_basemap.mjs` | `:30` |
| 14 | `verify_roadlabels.mjs` | `:31` |
| 15 | `_gate_r86_south.py`（python） | `:32` |

- 每步日志落 `build/logs/gates_r92/`；汇总写 `build/_gates_r92_summary.txt`，**末行须为 `ALLDONE`**（`build/_run_gates_r92.ps1:34-35`）。
- 汇总行格式 `"$name EXIT=$code :: $tail"`（`build/_run_gates_r92.ps1:15`）。

### 8.2 运行环境

- 无头 **Edge**：`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`，`headless:true`，参数 `--use-gl=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`（`build/_probe_r87_fold.mjs:9,14-18`）。
- 视口 1440×900（`build/_probe_r87_fold.mjs:19`）；页面 `file:///<repo>/SH_tripmap.html`（`:10`）。
- 等待 `window.__READY === true`，超时 180000 ms（`build/_probe_r87_fold.mjs:21`）。
- 依赖仅 `playwright-core`（`build/package.json`）。

### 8.3 逐条门禁与判据（摘录带数值判据的）

**`verify_iso.mjs`**（几何 / 遮罩 / 地形 / 徽标 / 视角）

| 断言 | 判据 | 行号 |
| --- | --- | --- |
| 无 page / console 错误 | `errs.length === 0` | `:84-85` |
| 遮罩源存在、单元数 | `region.present === true`、`region.units >= 20` | `:91-92` |
| 无橙色边界带 / 边缘标签 | `orange === 0`、`edgeLabels === 0` | `:104-105` |
| 全部景点在遮罩内 | `spotOut.length === 0` | `:112` |
| 遮罩 == 区域 ∪ 界内飞地 ∪ 海岸救援带 | `vInsideMasked === 0 && realLeaks.length === 0` | `:359` |
| 圈内不暗 | `insideLum >= 40` | `:415` |
| 圈外透明 | alpha 中位数 = 0 | `:427` |
| 地形有起伏 | `terrain.zSpan > 0.5`（km） | `:446` |
| 夸张度 | `uVex >= 10` | `:447` |
| 等高线 / 遮罩开关 | `uContour > 0`、`uMaskOn === 1` | `:448-449` |
| 高程读数 | **黄山 > 800 m**、**外滩 < 60 m** | `:461-462` |
| 3D 起伏影响投影 | `Δy >= 12 px`（12× vs 1× 夸张对比） | `:496` |
| 高地暖色带 | `warmRatio >= 0.15` 且 `greenRatio < 0.6`，样本 `n > 50` | `:530` |
| 平原绿带 | `greenRatio >= 0.4`，样本 `n > 50` | `:533` |
| 等级徽标/环/双环 | `chips === rated`、`rings === rated`、`ring2 === fiveA`、图例行 ≥ 2 | `:572-575` |
| 视角 | 左拖 bearing 不变、ctrl+左拖与右键改 bearing（`> 0.05`）且经度不变 | `:656-662` |

**`verify_layers.mjs`**（图层 / LOD / 地名）

| 断言 | 判据 | 行号 |
| --- | --- | --- |
| 公路存在、默认开、4 个 mesh 全可见 | `roadMeta.present/on`、`meshes.length === 4` | `:89-91` |
| 三角形数 | `Σ tris === (points - segments)·2` | `:94` |
| 图例 4 个勾选框 | `legend.length === 4` | `:96` |
| **LOD 四档** | dist 760 → 只有 motorway；600 → 加 trunk；430 → 加 primary；260 → 四级全出 | `:112-123` |
| 图例控件可点且不与侧栏/导览条重叠 | `isLegend && inView`、两个 overlap 均 false | `:146-147` |
| **软件 GL 帧时** | `msOn < 2500` | `:161` |
| 像素命中 | motorway 开 `hit >= 6`、关 `hit === 0`；primary 开 `hit >= 4` | `:195-201` |
| 取消某级不影响其它级 | `priStill.best.hit >= 4` | `:221` |
| **地名总数** | `total === 4666` | `:250` |
| **地名分布** | 省 9 / 市 48 / 县 359 / 镇 4250 | `:251` |
| 地名默认层级 | `lv === 2` | `:254` |
| 范围外地名存在（判据非空） | `maskedOut > 0` | `:255` |
| 地名层级递增 | lv=0 画 0；lv=1 仅省；lv=2 省+市；lv=3 加县；lv=4 加镇；`drawn` 与 `ink` 严格递增 | `:281-292` |
| 地名零重叠 | `overlap === 0` | `:309` |
| 圈外不画地名 | `outsideDrawn === 0` | `:299` |
| 底图默认开；关掉后设色更饱和 | `baseDefault === true`、`baseAfter === false && satOff` | `:351-357` |

**`verify_basemap.mjs`**（底图）

| 断言 | 判据 | 行号 |
| --- | --- | --- |
| 默认地图模式 | `mode=map`、纹理 `clean`、`uSat = 0` | `:167` |
| **干净底图尺寸** | `5632 × 6656` | `:174` |
| 底图无深色像素 | `asset.dark === 0 && asset.minLum > 150` | `:175` |
| 无 OSM 栅格公路色 | `asset.roadFrac < 5e-4`（<0.05%） | `:181` |
| 卫星模式 | `mode=sat`、`uSat=1`、与地图亮度差 `> 0.05` | `:189-190` |
| 卫星关公路网 | 窗口改动 `< 2%`（底图自带路，已抹除方案废弃） | `:209` |
| 卫星开公路网 | 窗口改动 `> 8%`（路来自矢量层） | `:220` |
| 切回地图 | 纹理 `clean` | `:231` |
| 地名文本层 | 默认 `> 0`；切「关」归零且 WebGL 画面不变 | `:273-274` |
| 山名标签 | 带圆角三角山形图标、不含海拔数字；海拔标签图标数 = 海拔标签数；**海拔标签数 < 山名标签数** | `:295-299` |
| 全景下山名可见 | `shown > 0` | `:304` |

**`verify_roadlabels.mjs`**（路名）

| 断言 | 判据 | 行号 |
| --- | --- | --- |
| 资产内联且非空 | `present && total > 100` | `:78` |
| 地图模式也画路名 | `mode === 'map' && active && drawn > 0` | `:82` |
| 卫星模式生效 | `active && drawn > 0` | `:90` |
| 文字形态 | G/S+数字 或中文路名 | `:94` |
| 确有像素 | 抽样窗口不透明像素 `> 20` | `:101` |
| 开关可逆 | 关 `drawn === 0`；再开恢复 | `:108,113` |
| 公路网关 ⇒ 路名一并关 | `roadOn === false && drawn === 0` | `:119` |
| 不与地名重叠 | `bad === 0` | `:138` |
| 5 小时范围外不画 | `bad === 0` | `:147` |
| 资产含主干线编号 | **G2 / G60 / G15** 齐全 | `:154` |

**`_probe_r92.mjs`**（重名 / 悬停）

三视角「屏幕重叠的完全重名组 = 0」（`:97`）、「互含标签对 = 0」（`:108`）、「桃花岛/普陀山可见实例 ≤ 1」（`:113,234`）；「可悬停山名标签悬停后全部置顶 z=999」（`:166`）；「pointer-events=auto」（`:188`）、「:hover 命中」（`:189`）、「悬停后 z-index=999」（`:190`）、「悬停底色为深绿系 `12, 48, 24`」（`:191`）；「山名标签上右键拖动仍可转动视角」（`:207`）；「繁体残留标签 = 0」（`:237`）。

**`_probe_r89.mjs`**（去重 / 携程 / 水系 DOM）

「齐云山只留 1 条」（`:99`）、「同位置同名重复 = 0」（`:100`）、「剩余同名均为异地同名」（`:101`）；「安吉龙王山 = `https://you.ctrip.com/sight/anji686/55798.html`」（`:119`）、「无 `?keyword=` 链接」（`:121`）、「全部详情页形态」（`:122`）、「外链表无孤儿键」（`:123`）、**「详情页覆盖率 ≥ 60%」**（`:124`）；水系名是 DOM 标签 `.lbl.watername`、挂在 `#labels` 内、由 transform 定位、DOM 数与 `stats.drawn` 一致（`:141-146`）；遮罩开 ⇒ 圈外无水系名、关 ⇒ 圈外出现（`:174,182`）。

**`_probe_r90.mjs`**（图标 / 飞地 / 遮罩比例）

水系标签全带 `svg.wicon` 且有实际尺寸、文本仍是水系名、DOM 数 = 数据总数（`:77-83`）；山名全带 `svg.micon` 且 `stroke-linejoin=round`、海拔标签同样带圆角三角图标、文本不含 `⛰` 字符与海拔数字（`:113-118`）；安庆飞地全部被遮罩、铜陵市主体仍在圈内、池州市仍在圈内（`:152-156`）；**「遮罩范围比例 0.5685 ± 0.002」**（`:158`）。

**`_probe_r91.mjs`**（等级勾选 / 山名开关）

图层面板每等级有勾选框、初始全勾（`:78-80`）；取消 5A ⇒ 5A 图钉与列表归零、不影响 4A、三处状态同步（`:103-106`）；重新勾选恢复（`:121`）；缩放闸门保留（`:134`）；山名标签勾选框存在且默认勾选（`:153`）、关闭只影响山名不影响海拔（`:168-170`）、重开恢复（`:183`）；山名数量 > 0、全部以「山峰岭岗崖尖嶂崮岫」结尾、假山名（径山寺/莫干山北野萤火虫/寒山湖）消失、著名真山名仍在（`:197-201`）；水系与山名标签背景色不同、山名深绿系（G 最高）/水系蓝系（B 最高）、水系底色亮度更高（`:217-223`）。

**`_probe_r85_ui.mjs`**（侧栏 / 搜索 / 详情）

5 个等级 chip（`:38`）；只看 5A 时图钉/导览顺序/计数同步收窄（`:52`）；取消筛选后恢复且计数 = `总数 + ' 站'`（`:60`）；图例等级行可点且与侧栏 chip 同步（`:75`）；清单可滚动（`:95`）；**首屏 150 条、滚动续载到 300、450**（`:96`）；搜「古镇」命中 `0 < hit < total`（`:110`）、清空回到全部（`:111`）；详情列出最近 5 处周边、不列同名近邻、可点击跳转（`:125-127`）；无照片景点有占位卡（高 > 100 且有名字）（`:137`）；选中后地址栏写 `#id`（`:141`）；带 `#id` 打开直接落到该景点（相机经差 `< 0.2°`）（`:151`）；全程无 pageerror / console.error（`:154-155`）。

**`_probe_r80_ui.mjs`**（布局 / 空白点击）

顶栏无导览按钮、导览条含 4 个控件、旧重复按钮已删、无重复向右按钮（`:47-50`）；标签层 z-index 低于顶栏/清单/图层/详情（`:59`）、`isolation:isolate`（`:61`）；图层栏可折叠与展开（`:76-77`）；「全部显示」全开（`:87`）；详情标题 = 景点全名（`:104`）、携程链接指向 `/数字.html`（`:106`）；相机收敛（`:136`）；真空白点 = 离所有图钉 > 90 px（`:160`）、pointerdown 前复核（`:176`）；空白处拖动取消选中（`:198`）；标签上拖动不误选（`:231`）。

**`_probe_road_lod.mjs`**（公路 LOD）

各视角 visible set 与期望一致（`:133`）、ink 与可见性一致（`:134`）、两帧墨迹差 = 0 自稳（`:135`）、**`motorway continuity hit2 >= 0.97`**（`:140`）、LOD off 时四级全画（`:148`）。

**`_probe_mask_south.mjs`**（遮罩南缘）

A1 范围外陆地 alpha = 0（海域豁免）（`:202`）、A2 范围内 alpha = 255（`:207`）、A3 遮罩区颜色与画布背景逐像素差 ≤ 3（`:213`）、A4 圈内颜色与背景明显不同（`:219`）；B1 丽水/台州南缘在 5 小时范围内（实测南界以北 0.03°）（`:222`）、B2 图幅底边范围内像素 = 0（`:225`）、B3 南界不是水平线（最南纬度极差 ≥ 0.5°）（`:227`）、B4 全景视角下范围最南点在视口内（`:230`）。

**`_probe_water_topdown.mjs`**（水系 + 俯视）

水系资产已注入（`:106`）、**湖泊 ≥ 20**（`:107`）、**河流 ≥ 25**（`:108`）；全景能画水系名且只放 rank0（`:112-113`）；主要湖泊/河流都在资产里（`:119-120`）；推近放开 rank1/rank2（`:132`）；关开关 drawn = 0（`:142`）；**俯视 pitch ≈ π/2（误差 < 0.03）**（`:158`）、按钮变「恢复视角」（`:159`）；俯视中点图钉仍是正俯视（target 误差 < 0.001、cur < 0.05）（`:178`）、确实选中了景点（`:180`）；右键拖后仍正俯视且 bearing 变化 > 0.05（`:191-192`）；恢复视角回原角度（误差 < 0.01）、锁定解除（`:202-203`）。

**`_probe_r87_fold.mjs`**（折叠按钮一致性）

判据：所有 `.fold-btn` 的尺寸 / 圆角 / 底色 / 描边 / 字号一致；字形只允许 `‹ › ▴ ▾ ✕`（`build/_probe_r87_fold.mjs:67-70`）。

**`_gate_r86_south.py`**（遮罩南缘 4 条，python）

① 救援带里没有大陆延伸；② 道路救援段两端都接可见陆地、且不碰被遮罩陆地；③ 温州南部遮罩区救援道路 0 px、大陆延伸 0 px；④ 救援带陆地组件（≥200 px）外圈不碰被遮大陆。
输出 `build/logs/gate_r86_south.log`，末行 `CHECKS=n FAILS=m`，有 FAIL 则 `exit 1`（`build/_gate_r86_south.py:199-207`）。

### 8.4 门禁读法与坑

- **判据读法**：看日志正文的 PASS/FAIL 行，**不看 exit code**（探针失败时 exit 1，`build/_run_gates_r92.ps1:3`）。不要用「行内含 PASS/FAIL」的方式计数，会造出假 FAIL。
- **日志编码**：UTF-8 **with BOM** ⇒ Python 读要 `encoding='utf-8-sig'`。
- **汇总完整性**：末行必须是 `ALLDONE`（`build/_run_gates_r92.ps1:34`），否则说明脚本被中断。
- r92 终值：15 步合计 **PASS 264 / FAIL 0**；r92 探针 PASS 20 / FAIL 0，`pageErrors=0`、`consoleErrors=0`（`docs/handoff-2026-12-18f.md` §6）。
- **软件 GL 限制**：所有视觉判据都来自无头 Edge + SwiftShader，**没有肉眼观感复核**（见 §10.2）。

---

## 9. 部署

- `build/deploy_aiec.py`：复制到 `E:\办公文件\L1网站\tripmap\index.html` → SFTP 上传 `/var/www/wordpress/tripmap/index.html` → **远端回读 sha256 比对，不一致 `exit 1`**；凭证读 `E:\办公文件\L1网站\.vscode\sftp.json`（不硬编码、不打印）；`--dry` 只复制本地。
- `build/_purge_cf.py`：从 `E:\办公文件\L1网站\.claude\purge_all.py` 正则取 `CF_API_KEY/CF_ZONE_ID/CF_EMAIL`，POST `https://api.cloudflare.com/client/v4/zones/{zone}/purge_cache`，URLs = `https://www.aiec.fun/tripmap/` 与 `/tripmap/index.html`。
- 编排器 `build/_r92_run_all.py`：重建 → 探针 → 15 步门禁 → **仅全绿才部署** → 清 CDN → 线上回读 → `_r92_final_report.txt`。
- 线上校验口径：剔除 Jetpack `<link rel="EditURI">` + Cloudflare beacon 后，线上内容与本地 sha256 一致（r92 判定 True，`docs/handoff-2026-12-18f.md` §6）。

---

## 10. 可迁移参数清单

### 10.1 A 组：可直接迁移（换地区时**照抄即可**）

| # | 参数 | 精确值 | 来源行号 |
| --- | --- | --- | --- |
| 1 | 地球常量 | `R_EARTH = 6371.0`，`EARTH_CIRC = 40030.173`（km） | `build/app.js:20` |
| 2 | 相机 | `PerspectiveCamera(45, 1, 1.5, 9000)` | `build/app.js:87` |
| 3 | 俯视常量 | `TOP_PITCH = Math.PI/2`，`TOP_EPS = 0.02` | `build/app.js:90-91` |
| 4 | 缩放档位 | `ZOOM_STEPS = [0.5, 1, 1.5, 2, 3, 5, 8]`；`dist` 夹取 `[26, 1700]`；滚轮 `exp(clamp(deltaY, ±220)·0.0011)` | `build/app.js:124,1749` |
| 5 | 等级色 | 5A `#ffd23f` / 4A `#ff6b5e` / 3A `#4cc9f0` / 2A `#9fb3c8` / 1A `#7d8b99` | `build/app.js:1432-1436`；`build/app.css:260-264` |
| 6 | 等级闸门 | `LV_GATE = [1e9,1e9,900,620,420,420]`，`NAME_GATE = [380,380,300,250,210,210]` | `build/app.js:2268,2298` |
| 7 | 去重阈值 | `DUP_PX=60`、`DUP_M_SAME=8000`、`DUP_M_NEAR=2500`、`DUP_M_SUB=2000` | `build/app.js:2394`（**单位口径需先统一**） |
| 8 | 标签落位 | 上下 14 px、左右 12 px、`LBL_GAP=2` | `build/app.js:2315,2319-2324` |
| 9 | 地形夸张 | `uVex = 24.0`、`uTint = 0.80`、`uShade = 1.0`、`uBias = -0.85` | `build/app.js:106` |
| 10 | 太阳 / 雾 | `uSun = (-0.45, 0.62, 0.65)`、`uFog = 0x16354b`、`uFogDensity = 0.00009` | `build/app.js:145,147` |
| 11 | 等高线 | 细线 100 m、粗线 500 m（`uContour` ×5） | `build/app.js:148,285-286` |
| 12 | 公路色与线宽 | motorway `#ff4b3e`/`#fff0ea` w2.6 双线；trunk `#ff9f1c` w1.45；primary `#ffe066` w1.1；secondary `#f2f6fa` w0.8 | `build/app.js:525-528` |
| 13 | 公路 LOD | trunk `{far:660,near:580}`、primary `{far:470,near:400}`、secondary `{far:330,near:265}` | `build/app.js:539-541` |
| 14 | 公路线宽自适应 | `ROAD_MIN_HALF_PX=1.3`、`FLOOR=0.9`、`ZOOM_FAR=1080`、`ZOOM_NEAR=300`、`ZOOM_MIN=0.45` | `build/app.js:548,556-558` |
| 15 | 地名样式 | lv1 17/700 `#ffe9a8`…lv4 11/500 `#d3e2f2`，halo `rgba(6,16,28,.92→.80)` | `build/app.js:723-728` |
| 16 | 地名候选位 | 省/市 13 个 `PLACE_OFFS`；县/镇 `[[0,0]]` | `build/app.js:738,742-744` |
| 17 | 路名样式 | 13.5/700 `#fff6dc` … 11.5/600 `#eaf0f8`；`ROADLABEL_HALO_W=3.8` | `build/app.js:863-869` |
| 18 | 标签配色 | `.lbl` 12px/`#e8f1f8`/`rgba(9,20,32,.74)`；`.peakname` 12/700 `#eaffd8`/`rgba(6,26,14,.92)`；`.watername.lake` `#eaf9ff`/`rgba(16,104,152,.9)`；`.river` `#d8f2ff`/`rgba(12,74,130,.86)`；`.edge` 10.5/700 | `build/app.css:141-145,207-220,228-229` |
| 19 | z-index 层级 | 图钉标签 `LV_Z=[500,400,300,200,150,100]`；选中 900；水系 1；边缘 4；山名 6；悬停 999 | `build/app.js:2269,2305,986,1210`；`build/app.css:168,229` |
| 20 | 图钉几何 | cone `(0.34,0.9,16)`、ball `(0.30,20,14)`、ring `(0.85,1.12,40)`、ring2 `(1.38,1.66,48)`、disc `(0.62,24)`、beam `(0.12,0.30,1,12,1,true)` | `build/app.js:1496-1501` |
| 21 | 图钉缩放 | `s = dist/150`；高度 `tier.height·(dist/150)` | `build/app.js:1619,2280` |
| 22 | 交互常量 | 拖动旋转 `bearing -= dx·0.0042`；俯仰 `clamp(pitch+dy·0.0035, 0.16, TOP_PITCH)`；拾取半径 26 px | `build/app.js:1700,1702,1784` |
| 23 | 列表分片 | `listLimit = 150`，每次 +150 | `build/app.js:114,2101-2102` |
| 24 | 导览 | 间隔 6500 ms；`focusSpot` dist `{A:62,B:92,C:128,D:168}`、pitch 0.95 | `build/app.js:2005-2007,1990-1991` |
| 25 | 快捷键 | Space / ArrowRight / ArrowLeft / Escape | `build/app.js:2118-2124` |
| 26 | 设计 token | `--bg1:#0b1a2b --bg2:#123047 --bg3:#2b4b63 --panel:rgba(13,26,40,.86) --txt:#eaf2f8 --txt2:#9fb3c4 --txt3:#6f879b --a:#f4a261 --b:#2a9d8f --c:#4d8fce --d:#9a6fb8` | `build/app.css:2-7` |
| 27 | 面板尺寸/层级 | 侧栏 326 px/z25；详情 z26；图例 z24；收起钮 z27；导览条 z26；顶栏 z30；loading z60 | `build/app.css:47-49,92,175,232,237,29,244` |
| 28 | 门禁环境 | Edge 路径 + `--use-gl=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`；视口 1440×900；等 `window.__READY` | `build/_probe_r87_fold.mjs:9,14-21` |
| 29 | 构建占位符 | `/*CSS*/` `/*DATA*/` `/*THREE*/` `/*APP*/` | `build/index_template.html:8,135-137`；`build/build_html.py:131` |
| 30 | 遮罩/救援参数 | `dOpenKm=4.0, dSeaKm=14.0, gradLoKm=45.0, gradHiKm=130.0, gateDilatePx=2, rescueInKm=12.0, rescueSeaKm=30.0`；`roadmask rescueKm=150.0, dilatePx=3` | `build/assets/sea.json`、`build/assets/mask.json`、`build/assets/roadmask.json` |

### 10.2 B 组：**不可照搬，必须重新测**

| # | 量 | 本仓库的值 | 为什么不能照搬 | 来源 |
| --- | --- | --- | --- | --- |
| 1 | **遮罩范围比例** | `outsideRatio = 0.5685 ± 0.002` | 取决于该区域的行政区划形状，换地区必变 | `build/_probe_r90.mjs:158`；`build/assets/mask.json` |
| 2 | **写死的地名/景点断言** | 黄山 > 800 m、外滩 < 60 m | 是本区域的真实高程 | `build/verify_iso.mjs:461-462` |
| 3 | 同上 | 安吉龙王山 URL = `https://you.ctrip.com/sight/anji686/55798.html` | 该景点在本区域的 ID | `build/_probe_r89.mjs:119` |
| 4 | 同上 | 齐云山 1 条、桃花岛/普陀山 ≤ 1 | 本区域景点数据的结果 | `build/_probe_r89.mjs:99`、`build/_probe_r92.mjs:113,234` |
| 5 | 同上 | 路名资产含 **G2 / G60 / G15** | 本区域国道编号 | `build/verify_roadlabels.mjs:154` |
| 6 | 同上 | 丽水/台州南缘、铜陵、池州、安庆飞地 | 本区域行政区 | `build/_probe_mask_south.mjs:222`、`build/_probe_r90.mjs:152-156` |
| 7 | 同上 | 假山名「径山寺/莫干山北野萤火虫/寒山湖」、真山名「黄山/三清山」 | 本区域山名 | `build/_probe_r91.mjs:200-201` |
| 8 | **地名体量** | `total = 4666`；省 9 / 市 48 / 县 359 / 镇 4250 | 新区域行政区划体量不同 | `build/verify_layers.mjs:250-251` |
| 9 | **干净底图尺寸** | `5632 × 6656` | 由瓦片范围与 z 级决定 | `build/verify_basemap.mjs:174` |
| 10 | **高程分档边界** | 2/50/150/300/500/800/1100/1400 m 与 8 个 hex | 取决于该区域高程分布 | `build/app.js:234-241`；`build/index_template.html:92-95` |
| 11 | **车程模型** | `driveMin = 46.358 + 0.6666·km`（R²=0.9815, n=1005） | 拥堵/路网/换乘不同 | `build/merge_spots.py:147-162` |
| 12 | **车程分档计数** | A 268 / B 969 / C 907 / D 434 | 新数据必变 | `data/spots.json` |
| 13 | **携程覆盖率** | 1679/2578 = 65.1%，判据 ≥60% | 依赖当地携程数据丰度 | `build/_probe_r89.mjs:124` |
| 14 | **默认全景距离** | `PANO_DIST = 1200`、`PANO_DLAT = -0.6` | 取决于图幅长宽比，须用 `0.828·dist` 公式重算 | `build/app.js:92,98-100` |
| 15 | **缩放基准** | `ZOOM_REF = PANO_DIST` | 随 14 一起变 | `build/app.js:123` |
| 16 | **公路 LOD 绝对阈值** | far 660/470/330 km | 取决于区域路网密度与屏幕观感 | `build/app.js:539-541` |
| 17 | **帧时上限** | 软件 GL 下 `msOn < 2500` | 取决于新机器与新底图尺寸 | `build/verify_layers.mjs:161` |
| 18 | **软件 GL 判定** | SwiftShader 无头 Edge 下的像素/亮度判据 | 真实 GPU 上阈值应更严；本仓库**没有真机观感复核** | `build/_probe_r87_fold.mjs:17` |
| 19 | **水系体量** | 湖泊 ≥ 20、河流 ≥ 25 | 取决于该区域水系密度 | `build/_probe_water_topdown.mjs:107-108` |
| 20 | **地名称重** | 省/市 13 候选位 | 取决于该区域图钉密度 | `build/app.js:739-744` |
| 21 | **山名阈值** | 局部极大值 ≥ 700 m、山系 9 km、海拔标签避让 14 km、最多 8 条 | 取决于该区域山地密度 | `build/app.js:1338,1359,1369` |
| 22 | **水系 LOD** | dist>620→rank0、>260→rank1 | 依赖视角尺度 | `build/app.js:963` |
| 23 | **判据非空项** | `maskedOut > 0`（范围外地名存在） | 若新区域 5 小时范围覆盖全部行政区，这项会 FAIL，需改成别的非空判据 | `build/verify_layers.mjs:255` |
| 24 | **繁简归一** | r92 补在 `_r92_merge_dupes.py:128-130`，**`dedupe_spots_pass2.py` 未补** | 重跑名录管线 ⇒ 繁体名回来 ⇒ `繁体残留标签 = 0` 判据失败 | `build/_r92_merge_dupes.py:128-130`；`build/_probe_r92.mjs:237` |
| 25 | **数据层重复** | 仍有 64 组坐标完全相同（133 条）、324 簇 / 795 条近重复 | 去重只做了 13 组显式配对（`dedupe_spots_final.py`），不是全自动 | `build/dedupe_spots_final.py` |
| 26 | **山名层级** | 基础 z-index 6 < 图钉 100–500 | 常态收不到 `:hover`，靠 `.pkhover` 兜底；建议新项目直接给 ≥100 | `build/app.js:1210`、`build/app.css:213` |
| 27 | **`src` 命名** | `prov_浙江` 与 `prov_zhejiang` 等两套写法并存 | 新项目应在管线末端统一省名枚举 | `data/spots.json` |
| 28 | **`q` 字段** | 数据层写了但 `queryHit` 不用 | 新项目要么启用（改 `build/app.js:1864`）要么删除字段，别留死字段 | `build/app.js:1864` |

### 10.3 换地区时的替换清单（逐项执行）

1. **地理范围**：重跑 `fetch_tiles.py` → 新的 `elev.json`（`lon_left/lon_right/lat_top/lat_bot`、`grid_w/grid_h/scale`）；`app.js:30-31` 自动跟随，**无需改代码**。
2. **底图**：`make_cleanbase.py` + `make_basemaps.py` → 新 `atlas_clean.jpg` / `atlas_sat.jpg`，并把 `build/build_html.py` 里写死的尺寸/裁剪参数改成新范围。
3. **遮罩与海域**：`make_region.py`（新行政区）+ `make_sea.py`（新阈值）→ `region.json`/`mask.png`/`roadmask.png`/`sea.png`。
4. **矢量层**：`make_layers.py`（新 z 级瓦片 + 新 bbox）、`make_road_labels.py`、`make_water_labels.py`、`make_water_region.py`。
5. **景点数据**：重跑 `merge_*.py` / `add_missing_spots.py` / `dedupe_*.py` / `merge_levels.py`，重算 `meta.origin`（新城市中心）与 `driveModel`（重新拟合 a/b）。
6. **车程分档**：改 `data/spots.json.tiers` 的区间/文案/高度，并同步 `build/app.css:6` 的 4 个颜色。
7. **外链**：`make_ctrip_poi.py` / `make_ctrip_links.py` 换城市；兜底 URL 的城市 slug（如 `shanghai2`）必须换。
8. **海拔分档**：按新区域高程直方图重划 8 档，同时改 `build/app.js:234-241` 与 `build/index_template.html:92-95`。
9. **相机默认**：按 §3.6 的 `0.828·dist` 公式重算 `PANO_DIST`/`PANO_DLAT`（`build/app.js:92`）。
10. **地名/山名/水系的中文正则**：`PROVINCES`/`NAME_SUFFIX`/`GENERIC_ONLY`/`ADMIN_RE`/`MOUNTAIN_SUFFIX` 全按新地区语言重写（`build/app.js:1226,1236,1242,1243,1274`）。
11. **门禁**：把 §10.2 里所有写死地名与数值的断言全部替换为新区域的等效断言，再跑 15 步链。
12. **部署**：`deploy_aiec.py` 的目标路径、域名、CDN 清理 URL 换掉。

---

## 附：本文件的已知缺口

- `build/vendor/three.min.js` 的**版本号未找到**（压缩产物里 `REVISION` 是导出别名，取不到版本字符串）——`build/vendor/three.min.js:6`。
- `build/app.js` 与 `build/index_template.html` 的**个别行号在 r93 改动后已偏移**；本文所有行号均以 2026-12-18 本次读取的磁盘内容为准。若后续再改代码，行号需重新核对。
- 本文**没有**肉眼观感复核结论：所有视觉判据均来自无头 Edge + SwiftShader 自动探针（见 §10.2 第 18 项）。
- `build/app.js:535` 关于「默认全景 dist≈760」的注释是**过期注释**（默认 dist 已是 1200），引用时勿当事实。
- `data/spots.json` 的 `src` 两套省名写法、各资产体积等元数据均以本文记录的实测值为准，源文件变更后需重取。
