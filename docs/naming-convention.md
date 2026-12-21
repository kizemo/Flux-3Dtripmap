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
- 铁路分片（N11 起，N13 细分）：资产 `regions/cn/assets/railways_hsr.json`（N13，`classes=["rail","hsr"]` 普速/高铁，精细几何沿用 N11 的 z8 `railways.json` + 高铁走廊掩膜分类；回退资产 `railways.json` 仅 `class=rail`），产物 `dist/cn/data/rail.js`（`window.__RAIL`，进入区域视图时懒加载）；壳内 `window.__RAIL_META` 为铁路元数据（含两类 classes/labels/counts）、`window.__RAIL_URL` 为带 `?v=` 的分片地址。运行时接口 `window.__app.layers.rail`；高铁样式 `ROAD_STYLE.hsr`（品红），普速 `ROAD_STYLE.rail`（蓝）；图例单一 `lyRail` 开关 + 两类色标行。生成脚本 `build_cn/make_cn_rail_hsr.py`（只读本地缓存 `build_cn/cache/hsr/hsr_graph.json`，派生自 OSM/ODbL）。
- 公路名称标注（N12 起）：资产 `regions/cn/assets/road_labels.json`（`transportation_name` 层，z6 高速 / z8 国道，按省界多边形裁剪），产物 `dist/cn/data/roadlabels.js`（`window.__ROADLABELS`，首屏分片、带 `?v=`）；沿用单省版数据格式与运行时 `RL`/`drawRoadLabels`，接口 `window.__app.layers.roadLabels`。
- 铁路名称标注（N14 起）：资产 `regions/cn/assets/rail_labels.json`（`classes=["hsr_line","hsr_station"]`，items `[clsIdx,lon,lat,text]`，格式同 `road_labels.json`），产物 `dist/cn/data/railabels.js`（`window.__RAILABELS`，首屏分片、带 `?v=`）；运行时独立 `RLA`/`drawRailLabels()`/`setRailName()`，开关 `#lyRailName`，接口 `window.__app.layers.railLabels`；生成脚本 `build_cn/make_cn_rail_labels.py`（派生自 `build_cn/cache/hsr/hsr_graph.json` + `railways_hsr.json`，线路名需过滤站台/地铁/专用线噪声）。
- 水系/山系加密（N15 起）：资产 `regions/cn/assets/water_labels.json`（137 条）与 `regions/cn/assets/ranges.json`（106 条），沿用原分片 `dist/cn/data/waterlabels.js` / `ranges.js`；生成脚本 `build_cn/make_cn_water_ranges_dense.py`（幂等按 name 去重）；河南山系保持 9 条，勿新增王屋山/白云山/老君山（会破坏 n2 断言）。
- 港澳台景点（N16 起）：源资产 `regions/cn/assets/hkmo_tw_spots.json`（770 条候选），合并脚本 `build_cn/merge_hkmo_tw_spots.py` 幂等并入 `regions/cn/spots.json`（7,772 站）；`prov` 分别为 `xianggang`/`aomen`/`taiwan`，**不套用大陆 A 级**：`level=""`、`lvConf="low"`，`tag`/`spot`/`tips` 写来源说明，城市填真实名称；生成脚本 `build_cn/make_cn_hkmo_tw_spots.py`（z14 POI 用 `parts` 反算经纬度，非 `geometry`）。
- 港澳局部高细节底图（N17 起）：资产 `regions/cn/assets/hk_detail.json` / `mo_detail.json`（`{bbox:[lon0,lat0,lon1,lat1],width,height,png:dataURL}`，z14 无路无字底图，© OSM/ODbL），由 `shared/build.py` 注入 `window.__DETAILS` 到 `base.js`；运行时 uniform `uDetail`/`uDetailRect`/`uDetailOn` + `applyDetail()`，仅 `xianggang`/`aomen` 视图启用，接口 `window.__app.layers.details`。**bbox→UV 换算必须用墨卡托 `latToV`/`lonToU`，不可用线性纬度**。生成脚本 `build_cn/make_cn_hk_detail.py`（生成前先跑 `build_cn/fetch_hkmo_detail_tiles.py` 补齐 z14 瓦片，缺失瓦片会被静默跳过）；澳门视图 `dist=30`、香港 `dist=120`。
- 资产：`regions/cn/assets/`（`admin_region.json` 35 units、`elev.json`、`atlas_clean.jpg`、`atlas_sat.jpg`）；生成脚本 `build_cn/make_cn_assets.py`（缓存 `build_cn/cache/` 不入库）。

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
