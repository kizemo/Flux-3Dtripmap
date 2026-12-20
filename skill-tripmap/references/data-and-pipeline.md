# tripmap 数据与管线规范（data-and-pipeline）

> **适用范围**：把本仓库 `SH_tripmap`（上海周边 5 小时自驾圈 3D 旅行地图）的**数据来源、字段口径、地理投影、数据处理流水线、构建与部署**固化成换一片区域重做时可照抄的标准。
> **事实来源**：全部数值取自 2026-12-18 磁盘上的 `build/_r93_skill_survey.md`（901 行调研）、`build/*.py`、`shared/app.js`、`regions/<code>/spots.json`、`regions/<code>/assets/*.json`；引用格式 `shared/app.js:1251`。
> **行号有效期**：以本文件成稿瞬间的磁盘内容为准；代码改动后需重新核对（调研原文亦如此声明）。**注意：`shared/app.js` 在本文件成稿期间被并发修改（`git status` 为 `M`），其行号与词表都可能已漂移**，换区域前请按符号名而非行号重新定位。
> **不在本文件范围**：渲染外观与配色（见同目录 `visual-spec.md`）、门禁脚本与探针细节（见调研 §8）。
>
> **多区域布局（2026-12-19 P2 起）**：下文 `shared/build.py` 仍是上海版（`sh`）的构建入口，产物已由仓库根 `SH_tripmap.html` 改为 `dist/sh/index.html`；新区域一律用共享打包器 `python shared/build.py <code>`（模板 `shared/index_template.html` + `shared/app.js` + `shared/app.css`，区域参数 `regions/<code>/region.json` → `window.__CFG`，景点 `regions/<code>/spots.json`，资产 `regions/<code>/assets/`），产物 `dist/<code>/index.html`。命名规范见 `docs/naming-convention.md`。

---

## 1. 产物形态：单文件 HTML 是怎么拼出来的

**结论：产物是 1 个自包含 HTML（当前盘上 28 273 886 字节），由「1 个模板 + 3 个源文件 + 19 个注入的全局变量」拼成；没有构建产物目录、没有服务端依赖，任何资产变更都必须重跑唯一构建脚本 `shared/build.py`。**

### 1.1 构建入口与 4 个占位符

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 构建脚本 | `shared/build.py`（142 行，唯一的构建入口） | `shared/build.py` |
| 模板 | `shared/index_template.html`（149 行） | `shared/build.py` |
| 样式源 | `shared/app.css`（279 行） | `shared/build.py` |
| 逻辑源 | `shared/app.js`（2 638 行，r93 工作态；成稿期间正被并发修改） | `shared/build.py` |
| three.js | `shared/vendor/three.min.js`（608 081 字节，版本号未找到） | `shared/build.py`；调研附注 |
| 占位符 `/*CSS*/` | 在 `<style>` 内 | `shared/index_template.html:8` |
| 占位符 `/*DATA*/` | 在第 1 个 `<script>` 内 | `shared/index_template.html:117` |
| 占位符 `/*THREE*/` | 在第 2 个 `<script>` 内 | `shared/index_template.html:118` |
| 占位符 `/*APP*/` | 在第 3 个 `<script>` 内 | `shared/index_template.html:119` |
| 替换动作 | 一次 `str.replace` 串起 4 个占位符 | `shared/build.py` |
| 输出 | `dist/sh/index.html`，UTF-8，无 BOM | `shared/build.py-134` |
| 产物大小（当前盘上） | 28 273 886 字节（2026-12-18 23:12 构建） | 盘上回读 |
| 产物大小（r92 收口记录） | 28 272 836 字节，sha256 `4ea1ed0321b63d71b7234a8824d70e5e4411acf9a64de04f480191227d99b34b` | `docs/handoff-2026-12-18f.md` §6 |

> 换区域时：模板、样式、逻辑、three.js 四个源**只换数据不动代码**；占位符位置不能改，改了构建就静默产出坏页面（`replace` 找不到占位符时不报错，直接原样输出）。

### 1.2 注入的 19 个全局变量

**结论：19 个全局变量分成 5 组 —— 景点数据 3 个、地理资产 5 个、文字图层 4 个、二进制底图/遮罩 4 个、携程外链 2 个；其中 6 个是 base64 dataURL，1 个（`__ATLAS`）是「指向干净底图」的别名而不是独立资产。**

| # | 全局 | 内容 | 注入位置 |
| --- | --- | --- | --- |
| 1 | `__SPOTS` | 景点数组（紧凑 JSON） | `shared/build.py` |
| 2 | `__TIERS` | 车程分档定义（来自 `spots.json.tiers`） | `shared/build.py` |
| 3 | `__PHOTOS` | 照片索引：`{spotId:{data,source,sourceUrl,title,w,h}}`，`data` 为 base64 JPEG | `shared/build.py-112,119` |
| 4 | `__ATLAS` | **地图模式当前底图**；有 `atlas_clean.jpg` 时它指向干净底图（不是 OSM 栅格底图） | `shared/build.py`，注释 `shared/build.py-87` |
| 5 | `__ATLAS_CLEAN` | 干净底图（无路无字），base64 JPEG | `shared/build.py` |
| 6 | `__ATLAS_SAT` | 卫星底图（Esri World Imagery），base64 JPEG | `shared/build.py` |
| 7 | `__ELEV` | 高程网格 `{grid_w,grid_h,scale,lat_top,lat_bot,lon_left,lon_right,data}` | `shared/build.py` |
| 8 | `__REGION` | 行政区遮罩源 `{meta,units:[{name,adcode,polygons}]}` | `shared/build.py` |
| 9 | `__ROADS` | 公路矢量 `{meta,data(base64 量化点)}` | `shared/build.py` |
| 10 | `__PLACES` | 地名点 `{meta,items:[lv,lon,lat,name,rank]}` | `shared/build.py` |
| 11 | `__ROADLABELS` | 路名标注 `{meta,items:[clsIdx,lon,lat,text]}` | `shared/build.py` |
| 12 | `__WATERLABELS` | 水系标注 `{source,items:[kind,lon,lat,name,rank]}` | `shared/build.py` |
| 13 | `__WATERREGION` | 水系圈内代表点 `{items:[kind,name,lon,lat]}` | `shared/build.py` |
| 14 | `__SEA` | 海域闸门 PNG，base64 dataURL | `shared/build.py` |
| 15 | `__MASK` | 范围遮罩 PNG（255 = 范围外），base64 dataURL | `shared/build.py` |
| 16 | `__MASKMETA` | 遮罩元数据 `{size,holeFilled,outsideRatio,rescuePx,...}` | `shared/build.py` |
| 17 | `__ROADMASK` | 道路专用遮罩 PNG（255 = 道路不可见），base64 dataURL | `shared/build.py` |
| 18 | `__CTRIPPOI` | 携程 POI 明细 `{spotId:{url,poiId,businessId,...}}` | `shared/build.py` |
| 19 | `__CTRIP` | 城市级携程兜底链接 `{城市名:url}` | `shared/build.py` |

**不注入构建的遗留资产**（换区域时别照搬）：`isochrone.json`、`hole.png`、`rescue.png`、`atlas_noroads.jpg`、`atlas_sat_noroads.jpg`、`ctrip_area.json`、`county_city_map.json`、`admin_*.csv` —— 调研 §1.5。

### 1.3 体积量级与代价

**结论：28 MB 产物的 96% 是 base64 后的二进制底图与矢量资产；base64 让二进制膨胀 33%，任何一张底图改动都要重跑构建并重新上传 28 MB。**

| 资产 | 盘上字节 | 注入形态 | 备注 |
| --- | --- | --- | --- |
| `regions/<code>/assets/atlas_sat.jpg` | 5 508 411 | base64 → `__ATLAS_SAT` | 卫星模式，最大头 |
| `regions/<code>/assets/roads.json` | 3 777 011 | JSON 文本 → `__ROADS` | 12 万段 / 46.7 万点（量化后 base64） |
| `regions/<code>/assets/atlas_clean.jpg` | 2 873 785 | base64 → `__ATLAS` + `__ATLAS_CLEAN` | 同一份数据注入两次（同一字符串，不重复占体积） |
| `regions/<code>/assets/atlas.jpg` | 6 835 230 | **不注入** | OSM 栅格底图，仅在缺 `atlas_clean.jpg` 时作回退 |
| `regions/<code>/assets/ctrip_poi.json` | 480 008 | JSON 文本 | 1 679 条 |
| `regions/<code>/assets/elev.json` | 237 609 | JSON 文本 | 420×424 网格 |
| `regions/<code>/assets/sea.png` | 205 363 | base64 | 1 408×1 664 |
| `regions/<code>/assets/places.json` | 168 571 | JSON 文本 | 4 666 条地名 |
| `regions/<code>/assets/region.json` | 78 098 | JSON 文本 | 46 单元 / 110 环 |
| `regions/<code>/assets/photos.json` + 76 张 JPEG | 21 791 + 76×~30 KB | base64 → `__PHOTOS` | 每张 640 px 宽 |
| `regions/<code>/assets/mask.png` / `roadmask.png` | 45 010 / 45 015 | base64 | 均 4 096×4 096 |
| `shared/vendor/three.min.js` | 608 081 | 原文 → `/*THREE*/` | 唯一可外部化的依赖 |
| `regions/<code>/spots.json` | 1 352 069（缩进版） | 紧凑 JSON → `__SPOTS` | 2 578 条 |

代价清单：
1. **base64 膨胀 33%**：2 873 785 字节的干净底图注入后约 3.83 MB 文本。
2. **改一图要重建全量**：底图变了必须重跑 `build_html.py`（约几十秒）→ 重跑 15 步门禁 → 重传 28 MB。
3. **浏览器一次解析 28 MB**：页面打开有一次性解析成本；`file:///` 直开可用（探针 `build/_probe_r87_fold.mjs:10` 走 `file:///`）。
4. **收益**：拷走即用、无服务端、无 CORS/路径依赖。

---

## 2. 数据来源与字段口径

**结论：景点主数据是 `regions/<code>/spots.json`（2 578 条），由「官方名录 + 携程 POI + 公开数据集」三路合并再四轮去重而来；其余 11 类资产（地名/公路/路名/水系/高程/底图/遮罩/照片/等级/携程链接）是各脚本独立生成的旁路资产，各有各的坐标口径与缓存目录。**

### 2.1 `regions/<code>/spots.json` 总体

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 根结构 | `{meta, tiers, spots}`（根是 dict，不是数组） | 盘上回读 |
| `spots` 条数 | 2 578 | 盘上回读 |
| `meta.origin` | `{name:"上海市中心（人民广场）", lat:31.2304, lon:121.4737}` | 车程原点 + 遮罩原点 |
| `meta.merge.generatedBy` | `build/merge_expanded.py` | 增量合并的最后一个写入者 |
| `meta.merge.added / upgraded / total` | 1 613 / 3 / 2 618 | 合并当时的口径（去重后降至 2 578） |
| `meta.merge.driveModel` | `{a:46.358, b:0.6666, r2:0.9815, n:1005}` | 车程模型，见 §4.4 |
| `meta.merge.sources` | `ctrip_unrated, prov_上海, prov_安徽, prov_江苏, prov_浙江` | 该次合并新增的来源 |

### 2.2 字段口径表（覆盖率 = 该字段存在的条数 / 2 578）

| 字段 | 覆盖 | 含义 | 备注 |
| --- | --- | --- | --- |
| `id` | 2 578 | 稳定主键，`s` + md5 前 8 位 | 见 §4.6 撞号规则 |
| `name` | 2 578 | 中文全名（含行政前缀） | 展示层再清洗 |
| `en` | 2 578 | 英文名 | **仅 76 条非空** ⇒ 国际化不能靠它 |
| `lat` / `lon` | 2 578 | WGS84 度，5 位小数 | 已做 GCJ-02/BD09 转换 |
| `city` | 2 578 | 地级市名（31 个） | |
| `level` | 2 578 | `5A/4A/3A/2A/1A` 或 `null` | **null 1 173 条（45.5%）是多数** |
| `area` | 2 578 | 区县或片区名 | |
| `lvConf` | 2 578 | 名录可信度 `high/medium/low` | |
| `tier` | 2 578 | 车程分档 `A/B/C/D` | 由 `driveMin` 推得 |
| `driveMin` | 2 578 | 车程（分钟） | 范围 25 – 383.4 |
| `tag` | 2 578 | 关键词标签 | 模板标签 vs 手写看点标签（去重时择优） |
| `spot` | 2 578 | 一句话描述 | |
| `tips` | 2 578 | 出行提示 | 多为同一句模板文案 |
| `q` | 2 578 | 检索关键词数组 | 183 条长度 > 1；**前端不用 ⇒ 死字段** |
| `src` | 2 506 | 数据来源 | **72 条缺失** |
| `ctripBiz` | 153 | 携程 businessId | |

### 2.3 `src` 枚举与「省名两套写法」的坑

| `src` | 条数 | `src` | 条数 |
| --- | --- | --- | --- |
| `ctrip_unrated` | 1 027 | `ctrip` | 139 |
| `prov_浙江` | 331 | `atlas` | 148 |
| `prov_jiangsu` | 193 | `roam` | 272 |
| `prov_江苏` | 95 | `ctrip_missing` | 80 |
| `prov_安徽` | 74 | `ctrip_area` | 14 |
| `prov_zhejiang` | 82 | `roam+prov_上海` | 2 |
| `prov_anhui` | 27 | （无 `src`） | 72 |
| `prov_上海` | 22 | | |

**坑（必须在新项目修掉）**：省名有两套写法并存 —— `prov_浙江`(331) 与 `prov_zhejiang`(82)、`prov_江苏`(95) 与 `prov_jiangsu`(193)、`prov_安徽`(74) 与 `prov_anhui`(27)。按 `src` 做统计/过滤/回溯会漏掉一半。成因：`merge_expanded.py` 新写的是 `prov_<省名>`（`build/merge_expanded.py:10`），而 `merge_spots.py` 直接用文件名前缀（`build/merge_spots.py:220` 的 `fn[:-5]`），文件名是拼音。**修法：在管线末端（去重之后）统一省名枚举，并把省名→拼音映射写成一张表。**

### 2.4 等级 / 可信度 / 车程分档的分布

| 维度 | 分布 | 含义 |
| --- | --- | --- |
| `level` | `4A` 711、`3A` 454、`5A` 153、`2A` 86、`1A` 1、`null` 1 173 | 无等级是多数 ⇒ 图钉分层必须兜住 null |
| `lvConf` | `high` 967、`low` 1 033、`medium` 578 | `low` 最多 ⇒ 名录可信度整体不高 |
| `tier` | `A` 268、`B` 969、`C` 907、`D` 434 | 按 `driveMin` 90/180/270 分档 |
| `city` | 31 个 | |

车程分档定义（在数据层 `spots.json.tiers`，前端同时读它）：

| 档 | `name` | 区间 | `color` | `height` | `desc` |
| --- | --- | --- | --- | --- | --- |
| A | 近程 · ≤1.5h | ≤90 min | `#f4a261` | 3.4 | 上海及近郊，半日可达 |
| B | 中程 · 1.5–3h | 90–180 min | `#2a9d8f` | 2.6 | 苏锡常·嘉兴·杭州北线 |
| C | 远程 · 3–4.5h | 180–270 min | `#4d8fce` | 2.0 | 南京·扬州·宁波·浙西 |
| D | 极限 · 4.5–5h | 270–300 min | `#9a6fb8` | 1.5 | 皖南·浙南·苏北边界 |

> 坑：4 个色值同时写死在 CSS 变量 `--a/--b/--c/--d`（`shared/app.css:6`）⇒ 换区域改 `tiers` 必须同步改 CSS。

### 2.5 官方 A 级景区名录 `levels.json` 的来源与用法

**结论：`levels.json` 只是「76 个人工策划条目」的官方等级补丁，不是全量名录；全量 3A/2A/1A 来自 `prov_*` 名录被合并进 `spots.json` 的 `level` 字段。**

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 文件 | `regions/<code>/assets/levels.json`（15 944 字节） | 构建期输入，**不注入运行时** |
| `meta.source` | `文化和旅游部 / 各省文旅厅 A 级旅游景区名录` | |
| `meta.count` / `meta.generated` | 76 / `2026-12-12` | |
| 结构 | `{meta, levels:{spotId:{level, area, source, confidence}}}` | `source` 是官方名单页 URL |
| `level` 分布 | `5A` 38、`4A` 30、`3A` 1、`null` 7 | 只有 7 条是「未评级（原因）」 |
| `confidence` 分布 | `high` 58、`medium` 12、`low` 6 | |
| 覆盖率 | 76 / 2 578 ≈ 2.9% | 其余条目的等级来自名录合并 |
| 合入脚本 | `build/merge_levels.py`（幂等） | 写入 `level` / `area` / `lvConf` 三个字段 |

用法：`python build\merge_levels.py`；未命中名录的条目 `area` 写成「未评级（原因）」，`lvConf` 取 `low`/`medium`（口径见 `build/merge_levels.py:1-10`）。

### 2.6 携程 POI 抓取链路与坐标转换

**结论：携程链是「抓卡片 → 区域全量采集 → 离线建链接库」三段；携程返回的坐标是 BD09，必须经 BD09→GCJ02→WGS84 两步转换；外链必须是详情页形态，禁止 `?keyword=` 搜索页。**

| 段 | 脚本 | 产出 | 关键口径 |
| --- | --- | --- | --- |
| ① 抓卡片 | `build/fetch_ctrip_harvest.py` | `build/cache/ctrip_harvest/<districtId>.json`（163 个分区） | 携程 REST `getAttractionList`，**每查询上限 300 条**；空关键词翻页；再按 `districtId` 下钻县级分区 |
| ② 建 POI 库 | `build/make_ctrip_poi.py` | `regions/<code>/assets/ctrip_poi.json`、`regions/<code>/assets/ctrip_area.json` | 走 `m.ctrip.com/restapi/soa2/18109/json/getAttractionList`（直连 `you.ctrip.com` 被 WAF 拦，返回 432） |
| ③ 离线重建 | `build/make_ctrip_links.py` | 重建 `ctrip_poi.json` + `build/reports/ctrip_links.{json,txt}` | **离线优先**：候选池来自本地已抓卡片（3 840 条区域卡片） |

坐标转换（`build/make_ctrip_poi.py:103-109`）：

```
BD09 → GCJ02：x=lon-0.0065, y=lat-0.006
             z=√(x²+y²)-0.00002·sin(y·π·3000/180)
             th=atan2(y,x)-0.000003·cos(x·π·3000/180)
GCJ02 → WGS84：gcj2wgs(z·cos th, z·sin th)      # 标准反解，见 build/merge_spots.py:51-60
```

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| `ctrip_poi.json` 条数 | 1 679 | 覆盖率 1 679 / 2 578 = **65.1%** |
| 单条 schema | `{url,poiId,businessId,districtId,name,level,match,score,nameScore,districtBonus,km,src,districtName}` | |
| `ctrip.json` | 36 个城市 → `https://you.ctrip.com/sight/<slug><id>.html` | 城市级兜底，覆盖剩余 34.9% |
| 兜底顺序 | `__CTRIPPOI[id].url` → `__CTRIP[city]` → `https://you.ctrip.com/sight/shanghai2.html` | `shared/app.js:1937-1911` |
| URL 形态 | `https://you.ctrip.com/sight/{分区拼音}{分区id}/{businessId}.html`，**不带任何查询串** | `shared/app.js:1924-1895` |
| 硬判据 | 不得出现 `?keyword=`；全部详情页形态；详情页覆盖率 ≥60% | `build/_probe_r89.mjs:121-124` |

### 2.7 其余资产的来源 / schema / 规模 / 脚本 / 缓存

| 资产 | 来源 | schema | 规模 | 生成脚本 | 缓存目录 |
| --- | --- | --- | --- | --- | --- |
| `places.json`（地名） | 省/市/县：阿里云 DataV GeoAtlas `areas_v3/bound/{adcode}_full.json`；镇：OpenFreeMap 瓦片 `place=town` | `{meta:{source,levels:[省,市,县,镇]}, items:[lv,lon,lat,name,rank]}` | **4 666** 条：lv1 省 9 / lv2 市 48 / lv3 县 359 / lv4 镇 4 250 | `build/make_layers.py` | `build/cache/mvt/`（z10 `.pbf`）、`build/cache/admin/`（22 个 `_full.json`） |
| `roads.json`（公路） | OpenFreeMap 矢量瓦片（OpenMapTiles `transportation` 层，z10） | `{meta:{source,classes,labels,quant,tol,segments,points,counts,bbox}, data(base64)}` | 120 408 段 / 467 286 点；secondary 35 034、motorway 28 528、primary 30 810、trunk 26 036；`quant=10000`、`tol=0.0006` | `build/make_layers.py` | `build/cache/mvt/`（503 个 `10_x_y.pbf` + `_tilejson.json`） |
| `road_labels.json`（路名） | 同源瓦片 `transportation_name` 层 | `{meta:{source,classes,spacing_deg,same_min_deg,any_min_deg,counts}, items:[clsIdx,lon,lat,text]}` | **491** 条：motorway 318、trunk 173；`SPACING=0.32°`、`MIN_RUN=0.12°`、`SAME_MIN=0.55°`、`ANY_MIN=0.14°`、`MAX_ITEMS=4000` | `build/make_road_labels.py` | 只读 `build/cache/mvt/`（不联网） |
| `water_labels.json`（水系名） | OpenFreeMap `water_name`（锚点）+ `water`（多边形）+ `waterway`（河线），z10 全网格 + z12 对 30 个重点位置补采 3×3 | `{source, items:[kind,lon,lat,name,rank]}`，kind 0=湖 / 1=河 | **465** 条：湖 205 / 河 260 | `build/make_water_labels.py` | `build/cache/mvt/`（z12 补采瓦片**当前不在盘上**，需重下） |
| `water_region.json`（圈内代表点） | 同上，按与 `maskAt` 一致的口径挑圈内点 | `{items:[kind,name,lon,lat]}` | 19 条 | `build/make_water_region.py` | `build/cache/mvt/` |
| `elev.json`（高程） | AWS terrain-tiles **terrarium** PNG | `{grid_w,grid_h,scale,lat_top,lat_bot,lon_left,lon_right,data(base64 字节)}` | `grid_w=420`、`grid_h=424`、`scale=16.0` | `build/fetch_tiles.py` + `build/fix_assets.py` | `build/cache/basemap_z10/`、`build/cache/elev_z10/`（**当前不在盘上**） |
| `atlas.jpg`（OSM 栅格底图） | OSM 标准瓦片（多镜像轮询，失败回退 Esri World Topo） | JPEG 图集 | 22×26 = 572 块瓦片 → 5 632×6 656 px，6 835 230 字节 | `build/fetch_tiles.py` + `build/fix_assets.py` | 同上 |
| `atlas_clean.jpg`（干净底图） | 矢量重渲染：只画 `water` / `waterway` / `landcover` / `landuse` / `park`，**不画路、不画字** | JPEG | 5 632×6 656 px，2 873 785 字节 | `build/make_cleanbase.py`（依赖 cv2/numpy/PIL） | `build/cache/mvt/` |
| `atlas_sat.jpg`（卫星底图） | Esri World Imagery | JPEG | 同范围同分辨率，5 508 411 字节 | `build/make_basemaps.py` | 同上 |
| `sea.png` / `sea.json`（海域） | 开放水域核心 ∪ 核心外 14 km 水面 | PNG（R=海域闸门，G=浅蓝档）+ `{size,down,dOpenKm,dSeaKm,coreMinFrac,gradLoKm,gradHiKm,gateDilatePx,rescueInKm,rescueSeaKm,kmPerPx,waterFrac,seaFrac,gateFrac,coreFrac,coreComps,coreKept}` | 1 408×1 664（`down=4`，即全分辨率 5 632×6 656 的 1/4）；`dOpenKm=4.0`、`dSeaKm=14.0`、`gradLoKm=45.0`、`gradHiKm=130.0` | `build/make_sea.py` | — |
| `mask.png` / `mask.json`（范围遮罩） | 行政区并集 ∪ 填洞 ∪ 海岸带陆地救援 | PNG（255=范围外）+ `{size,holeFilled,outsideRatio,rescuePx,rescueInKm,rescueSeaKm}` | 4 096×4 096；`outsideRatio=0.5685`、`holeFilled=115 208`、`rescueInKm=12.0`、`rescueSeaKm=30.0` | `build/make_sea.py` | — |
| `roadmask.png` / `roadmask.json`（道路遮罩） | 跨海公路救援 | PNG（255=道路不可见）+ `{size,rescueKm,dilatePx,polylines,connected,rescuePx,stretches,keptStretches,droppedHiddenLand,droppedSingleAnchor}` | 4 096×4 096；`rescueKm=150.0`、`dilatePx=3`、`keptStretches=1` | `build/make_sea.py` | — |
| `region.json`（行政区） | 阿里云 DataV GeoAtlas；范围 = 景点覆盖的设区市 + 5 h 内可达设区市的边界并集 | `{meta:{source,method,units[46],countyCitySkipped,extraCities,extraCounties,countyGroups,simplifyTolDeg}, units:[{name,adcode,polygons}]}` | 46 单元 / 110 环；`simplifyTolDeg=0.012` | `build/make_region.py` | `build/cache/admin/` |
| `photos.json` + `photos/<id>.jpg` | Bing 图片搜索 → 下载 → 校验 → 缩放 | `{spotId:{file,w,h,source,sourceUrl,title,query}}`（**dict，不是数组**） | 76 张 640 px 宽 JPEG | `build/fetch_photos.py` | — |
| `ctrip_poi.json` / `ctrip.json` | 见 §2.6 | 见 §2.6 | 1 679 / 36 | `build/make_ctrip_links.py` | `build/cache/ctrip_harvest/` |

**缓存目录总览**（盘上实测）：`build/cache/` 下只有 `admin`(22 文件)、`attractions`(4)、`ctrip_harvest`(163)、`mvt`(1 816)、`overpass`(0)、`rosters`(51)。**底图/高程瓦片缓存 `basemap_z10`、`elev_z10`、`tiles_z9/z10` 当前不在盘上** ⇒ 换区域重跑 `fetch_tiles.py` / `fix_assets.py` 必须重新联网下载，且 z10 瓦片缓存只有 503 个（完整网格需 572 个），也需重下。

---

## 3. 地理与投影模型

**结论：整条换算链是「经纬度 → 归一化墨卡托 u/v → 裁剪到图幅 → 世界坐标(km) → 屏幕像素」，世界坐标 x/y/z 全部是 km；源码里唯一与这套口径冲突的地方是去重阈值常量。**

### 3.1 墨卡托换算（可直接复制）

```
R_EARTH    = 6371.0        // km      shared/app.js:44
EARTH_CIRC = 40030.173     // km      shared/app.js:44
mercY(lat)  = ln(tan(π/4 + lat·π/360))        shared/app.js:45
lonToU(lon) = (lon + 180) / 360               shared/app.js:47
latToV(lat) = 0.5 - mercY(lat) / (2π)         shared/app.js:48
```

- `mercY` 是**归一化**墨卡托（分母 2π），所以 `latToV` 直接给出 v∈[0,1] 且 **v=0 在北**。
- 反解 `latFromMercY(m) = (2·atan(exp m) - π/2)·180/π`（`shared/app.js:46`）。

### 3.2 图幅范围与 u/v 裁剪

```
LON0 = ELEV.lon_left, LON1 = ELEV.lon_right          shared/app.js:54
LAT_TOP = ELEV.lat_top, LAT_BOT = ELEV.lat_bot       shared/app.js:55
U0 = lonToU(LON0), U1 = lonToU(LON1)                  shared/app.js:58
V0 = latToV(LAT_TOP), V1 = latToV(LAT_BOT)            shared/app.js:59
uvOfSpot / uvOfLonLat:
    u = (lonToU(lon) - U0) / (U1 - U0)
    v = (latToV(lat) - V0) / (V1 - V0)                shared/app.js:78-59
```

本区域实际值（盘上 `elev.json` 回读 + 按公式复算）：

| 量 | 值 |
| --- | --- |
| `LON0` / `LON1` | 115.6640625 / 123.3984375 |
| `LAT_TOP` / `LAT_BOT` | 35.17380831799958 / 27.371767300523036 |
| `U0` / `U1` | 0.8212890625 / 0.8427734375 |
| `V0` / `V1` | 0.3955078125 / 0.4208984375 |
| `MW`（图幅宽） | **860.0232 km** = `(LON1-LON0)/360·EARTH_CIRC`（`shared/app.js:56`） |
| `MH`（图幅高） | **1 016.3911 km** = `(mercY(LAT_TOP)-mercY(LAT_BOT))·R_EARTH`（`shared/app.js:57`） |

### 3.3 世界坐标与高程

```
elevAtU(u,v) = 双线性插值(elev 字节网格) × scale      shared/app.js:69-53   → 返回「米」
worldOfUV(u,v) = { x:(u-0.5)·MW,  y:(0.5-v)·MH,  z: elevAtU(u,v)/1000 }   shared/app.js:84-62
worldOfSpot(s) = 同上，入参用 uvOfSpot(s)            shared/app.js:87-66
```

- x/y 以**图幅中心**为原点、单位 **km**；z 是 **km**（米 ÷ 1000）。
- 高程网格第 0 行 = **最北**，与 `v=0 为北` 一致（`build/fix_assets.py:90-91`）。
- 高程字节 = `int(clamp(h/16, 0, 255))`，`scale=16.0` ⇒ 精度 16 m/级（`build/fix_assets.py:105-106`）。
- 原始高程公式（terrarium）：`elev = R·256 + G + B/256 - 32768`（`build/fix_assets.py:105`；调研 §1.4）。

### 3.4 世界坐标 → 像素

```
camera = new THREE.PerspectiveCamera(45, 1, 1.5, 9000)     shared/app.js:111
screenOf(world):
    v3.set(world.x, world.y, world.z).project(camera)
    x = (v3.x * 0.5 + 0.5) * canvas.clientWidth
    y = (-v3.y * 0.5 + 0.5) * canvas.clientHeight           shared/app.js:1699-1671
```

另有两条「像素」换算不要混淆：

| 目标 | 公式 | 来源 |
| --- | --- | --- |
| 遮罩 PNG 像素 | `px=floor(u·W)`, `py=floor(v·H)`，取值 `data[py·W+px]/255` | `shared/app.js:532-523`（W=H=4096） |
| 海闸门 PNG 像素 | `px=floor(u·seaState.W)`, `py=floor(v·seaState.H)` | `shared/app.js:2599-2569`（W=1408,H=1664） |
| 底图纹理 | 地形平面 UV 直接用图幅 u/v，`tex.flipY=false` ⇒ 底图像素 ≈ `(u·5632, v·6656)` | `shared/app.js:1124`；`regions/<code>/assets/atlas.json` |

`worldOfUV` 的 z 与地形夸张：地形顶点 `z = elevAtU/1000`（km），渲染时乘 `uVex = 24.0`（`shared/app.js:135,193-197`）；图钉光柱高度用 `tier.height · (dist/150)`（`shared/app.js:2316`）。

### 3.5 相机与 `dist` 的单位

| 量 | 含义 | 值 / 口径 |
| --- | --- | --- |
| FOV / near / far | `PerspectiveCamera(45, 1, 1.5, 9000)` | 45°；near 1.5、far 9 000 **世界单位=km** ⇒ 9000 km 远裁剪面 |
| `state.cur.dist` | 相机到目标的距离 | **km**（`shared/app.js:1741` 注释明示） |
| `pitch` | 俯仰角（rad），0=贴地，π/2=正俯视 | `TOP_PITCH=π/2`、`TOP_EPS=0.02`；夹取 `[0.16, π/2]` |
| `bearing` | 水平角（rad） | 右键/Ctrl+左键拖动改变：`bearing -= dx·0.0042` |
| 缩放夹取 | `dist ∈ [26, 1700]` km | 滚轮 `dist *= exp(clamp(deltaY,±220)·0.0011)` |
| 默认视角 | 全景取景 + 正俯视 | `PANO_DLAT=-0.6`、`PANO_DIST=1200`、`PANO_PITCH=0.74`、`bearing=-0.35`（`shared/app.js:116,94-108`） |
| 俯视可视范围 | `2·dist·tan(22.5°) ≈ 0.828·dist` | dist=1200 ⇒ **994 km**，对比 `MH=1016 km` ⇒ 看全 |

> 换区域必重算：图幅长宽比变了，`PANO_DIST` / `PANO_DLAT` 要按 `0.828·dist ≥ 图幅高` 重算，否则默认视角看不全。
> ⚠️ `shared/app.js:554` 的「默认全景 dist≈760」是 r92 时代的**过期注释**，实际是 1200。

### 3.6 单位口径陷阱（务必逐条对照）

**结论：本仓库同时存在「km」和「m」两套写法，且去重阈值那处是真实冲突 —— 阈值常量被当成米写、被当成公里用，导致地理闸门恒不触发。**

| 量 | 源码写的单位 | 实际单位 | 依据 / 后果 |
| --- | --- | --- | --- |
| `worldOfUV().x/y` | km | **km** | `MW/MH` 用 km 构造（`shared/app.js:56-33`） |
| `worldOfUV().z` | km | **km** | 米 ÷ 1000（`shared/app.js:85`） |
| `state.cur.dist` | km | **km** | `shared/app.js:1741` 注释 |
| `elevAtU()` 返回 | m | **m** | `shared/app.js:76` × `scale=16` |
| `DUP_M_SAME/NEAR/SUB` | **米**（注释「worldOfUV 的单位是米」） | **实际是 km** | 常量 `shared/app.js:2430`；距离 `m=hypot(dx,dy)` 取自 `worldOfUV` 与图钉 `g.position`（均 km），`shared/app.js:2460`。**后果**：阈值 8000/2500/2000 被当成 km，而图幅对角线只有 1 331 km ⇒ 三道地理闸门恒不触发，实际只剩 60 px 屏幕闸门生效 |
| 去重脚本阈值 | `DUP_KM=15.0`、`MAX_KM=0.30`（km） | **km** | `build/dedupe_spots.py:66`、`build/dedupe_spots_pass3.py:22`、`build/dedupe_spots_final.py:27` |
| 距离文本 | km | **km** | `kmText(min)=round(min·1.45)`（`shared/app.js:1840`），隐含平均车速 ≈ 87 km/h |

**新项目的硬要求**：先定死一套单位（建议全程 km + 高程米→km 处显式除 1000），把所有距离常量在注释里写清单位；本仓库正是在此处留下矛盾，换区域极易复现。

---

## 4. 数据处理流水线

**结论：景点数据是「抓取 → 合并 → 等级合入 → 四轮去重 → 携程链接重建」的增量脚本链，每个脚本都硬编码了本区域参数（原点、车程模型、经纬度粗筛框、省名表）；换区域必须逐个换掉，不能只改数据文件。**

### 4.1 脚本链总览（按执行顺序）

| # | 脚本 | 作用 | 写入 | 幂等 |
| --- | --- | --- | --- | --- |
| 1 | `build/fetch_attraction_datasets.py` | 经 gh-proxy 镜像拉公开数据集 | `build/cache/attractions/{roam_attractions.json, atlas_spots-4a.json, atlas_website-5a.json}` | 是（覆盖） |
| 2 | `build/fetch_ctrip_harvest.py` | 携程分区全量采集（每查询上限 300） | `build/cache/ctrip_harvest/<did>.json`（163 个）+ `build/reports/ctrip_harvest.json` | 是（断点续跑） |
| 3 | `build/merge_spots.py` | 首版合并：roam / atlas / `prov_*` 名录 → spots.json；**拟合车程模型** | `regions/<code>/spots.json` + `data/spots.backup-merge.json` | 否（增量） |
| 4 | `build/merge_expanded.py` | 官方 3A/2A/1A（`prov_<省>`）+ 携程未评级（`ctrip_unrated`）并入；**重新拟合 a/b**；命中已有条目则升级等级 | `regions/<code>/spots.json` + `data/spots.backup-expanded.json` | 否（增量） |
| 5 | `build/merge_area_spots.py` | 上饶片区补齐 + 全图遗漏检查 | `regions/<code>/spots.json` + `build/reports/ctrip_missing.json` + 重建 `ctrip_poi.json` | 否（增量） |
| 6 | `build/add_missing_spots.py` | 按 `ctrip_missing.json` 补录 | `regions/<code>/spots.json` + `ctrip_poi.json` | 否（增量） |
| 7 | `build/merge_levels.py` | 官方名录等级合入 `level/area/lvConf` | `regions/<code>/spots.json` | **是** |
| 8 | `build/dedupe_spots.py` | 去重 pass1 | `regions/<code>/spots.json` + `data/spots.backup-dedupe.json` + `build/reports/dedupe_report.json` | 是 |
| 9 | `build/dedupe_spots_pass2.py` | 去重 pass2（默认 dry-run，`--apply` 才写） | `regions/<code>/spots.json` + `photos.json` + `ctrip_poi.json` | 是（需 `--apply`） |
| 10 | `build/dedupe_spots_pass3.py` | 去重 pass3（自动「核心名」匹配，**最终未采用**） | dry-run 报告 | — |
| 11 | `build/dedupe_spots_final.py` | 去重 final（显式配对清单） | `regions/<code>/spots.json` + `build/reports/dedupe_final_report.json` | 是（读报告跳过已合并） |
| 12 | `build/merge_spots_r91.py` | 边缘县市缺口补齐，**只产候选不写数据** | `build/_r91_newspots.json` + `build/_r91_merge_report.txt` | 是 |
| 13 | `build/make_ctrip_links.py` | 离线重建携程详情页链接库 | `regions/<code>/assets/ctrip_poi.json` + `build/reports/ctrip_links.*` | 是 |

### 4.2 去重 4 阶段（判据与阈值）

| 阶段 | 脚本 | 判据 | 阈值 | 代表记录优先级 |
| --- | --- | --- | --- | --- |
| pass1 | `dedupe_spots.py` | 归一化名（复用 `merge_spots.norm_name`）+ 同城 + 近距 | **<15 km**（`DUP_KM=15.0`），`AREA_EVIDENCE_KM=15.0`，残余排查 `RESIDUAL_KM=1.0` | `src` 以 `prov_` 开头 > 等级更高 > 描述更长 |
| pass2 | `dedupe_spots_pass2.py` | 规则 A：显示名归一后相同且非纯通用词；规则 B2（`--mode B2`）：短名是长名子串，多余部分只含行政字/类型字 | 球面距离 **≤0.2 km**；网格 0.02° 取 3×3 邻域 | `prov` 来源 > 有等级 > 描述更长 > 名称更长 |
| pass3 | `dedupe_spots_pass3.py` | 核心名（剥行政前缀 + 剥类型后缀）相同 + 同城 + 核心名不是通用设施词 | **≤0.30 km**（`MAX_KM=0.30`） | 同上 |
| final | `dedupe_spots_final.py` | 显式 id 配对清单 `CURATED`，合并前按距离重验 | **≤0.30 km**（`MAX_KM=0.30`） | 同上 |

配套规则：

- **字段合并**：`spot` / `tips` / `tag` / `q` / `en` 取更长者；`level` / `lvConf` 补齐；`photos.json` 与 `ctrip_poi.json` 的键随代表 id 迁移（`build/dedupe_spots_pass2.py:249-267`）。
- **tag 择优**：模板标签（`4A 级景区` / `未评级景区`）让位给手写看点标签（`build/dedupe_spots.py:102-107`）。
- **坐标仲裁 S1**（`build/dedupe_spots.py:27-35`）：官方名录里 `coordSrc=search` 的坐标回填**实测偏差 16~340 km**（上海香朵开心农场被填到福建）⇒ 用同 area 邻域证据 / 带照片条目反证。
- **留档防误合**：`KEEP_ASIS` 4 组「只差行政区」的通用设施不合并（淳安县博物馆 / 临安区博物馆 / 温岭市博物馆 / 路桥区博物馆 / 台州市博物馆）。
- **已知单位矛盾**：这 4 个脚本的阈值都以 km 计（`DUP_KM`、`MAX_KM`），但前端同族常量 `DUP_M_*` 的注释写「单位是米」（见 §3.6）⇒ 同一套语义在两个地方写法相反。
- **去重不是全自动**：最终数据层仍有 **64 组坐标完全相同（133 条）、324 簇 / 795 条近重复**（调研 §10.2 第 25 条）；final 阶段改为人工配对清单，说明自动匹配在本区域覆盖率不够。

### 4.3 车程模型拟合（换城市必须重做）

**结论：`driveMin = a + b × 直线距离(km)` 是最小二乘拟合，本区 `a=46.358`、`b=0.6666`、`R²=0.9815`、`n=1005`；`a` 是 46 分钟的固定项（拥堵/换乘/停车），换城市必须重新拟合。**

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 拟合代码 | `xs=hav_km(ORIGIN,spot)`、`ys=driveMin`，最小二乘 `b=sxy/sxx`、`a=my-b·mx`、`R²=1-ss_res/ss_tot` | `build/merge_spots.py:147-159` |
| 距离函数 | haversine，`R=6371.0 km` | `build/merge_spots.py:63-66` |
| 本区模型 | `driveMin = 46.358 + 0.6666 × km`；R²=0.9815；n=1005 | `regions/<code>/spots.json` 的 `meta.merge.driveModel` |
| 斜率含义 | 0.6666 min/km ⇒ 等效 ≈ 90 km/h 的直线折算，不是实际路网速度 | 调研 §2.4 |
| 距离上限 | `MAX_MIN = 300`（5 小时），超出丢弃 | `build/merge_spots.py:27,232` |
| 分档阈值 | ≤90 A / ≤180 B / ≤270 C / else D | `build/merge_spots.py:286` |
| 公里文本 | `kmText(min) = round(min·1.45)` | `shared/app.js:1840` |

**口径不一致（必须一起改）**：`build/add_missing_spots.py:30` 与 `build/merge_area_spots.py:34` 把车程模型**硬编码**为 `DRIVE_A, DRIVE_B = 46.366, 0.6665`，与 `meta.merge` 里的 `46.358 / 0.6666` 不同 ⇒ 全仓库实际存在三套写法。拟合脚本每次重跑会重新算 a/b（样本变了就变），硬编码的那两处不会跟着变。

### 4.4 简称清洗规则（`cleanName`）

**结论：产品口径 `cleanName` 是「剥壳」而不是「改名」—— 依次剥括号、剥省名、剥通用行政前缀、剥通用类型后缀；剥不动就回退原名；`GENERIC_ONLY` 是「纯通用词」判定词，不是要剥的后缀。**

执行顺序（`shared/app.js:1267-1317`）：

| 步 | 动作 | 关键常量 / 行号 |
| --- | --- | --- |
| 1 | 剥括号内容 | `/[（(].*?[)）]/g`（`shared/app.js:1269`） |
| 2 | 剥**全称**省名（含 `area` 本身与 `PROVINCES` 列表） | `PROVINCES`（`shared/app.js:1258-1242`） |
| 3 | 剥**通用**行政前缀 + 单字行政字 | `ADMIN_RE = /^[\u4e00-\u9fa5]{2,4}(省\|市\|区\|县)/`（`shared/app.js:1297`） |
| 4 | 剥裸城市名 / 裸省名（长→短，最多 6 轮） | `shared/app.js:1275-1262`（护栏 `1263-1267`） |
| 5 | 剥通用**类型后缀**（可多轮，剥完 <2 字即回退） | `NAME_SUFFIX`（`shared/app.js:1264`） |
| 6 | 纯通用词判定（命中即判否、不剥） | `GENERIC_ONLY`（`shared/app.js:1265`），判据点 `shared/app.js:1280-1267` |
| 7 | 单条特例映射 | `NAME_FIX = {'宁海湾横山岛':'海湾横山岛'}`（`shared/app.js:1266`） |
| 8 | 行政前缀与专名连写的兜底 | `shared/app.js:1330-1315` |

**要剥掉的通用后缀表**（`NAME_SUFFIX`，`shared/app.js:1264`，可选前缀 `国家级|省级|市级|国家` + 下列类型词）：

| 类别 | 词条 |
| --- | --- |
| 综合景区 | 旅游度假区、风景旅游区、风景名胜区、旅游景区、自然风景区、风景区、景区、旅游区、度假区 |
| 公园类 | 国家森林公园、森林公园、国家湿地公园、湿地公园、国家地质公园、地质公园、国家矿山公园、矿山公园、国家水利风景区、水利风景区、国家考古遗址公园、考古遗址公园、遗址公园、生态旅游区、国家生态旅游示范区、文化产业园、度假村 |

**必须保留的后缀**：`保护区`。
理由（源码注释，`shared/app.js:1260-1246`）：旧规则把「保护区」当通用后缀，于是「XX国家级自然保护区」被剥成「XX国家级自然」（截坏名）；「保护区」是法定地名用词，剥掉就认不出是哪座保护区 ⇒ r93 起不剥。

**`GENERIC_ONLY` 的真实语义**：它是**整串匹配**的「纯通用词」判定表（命中 ⇒ 这条名字本身没有区分度，不能被当成「剥完剩下的有效专名」），**不是**要剥离的后缀表。表内 72 个词：
乐园、公园、中心、大厦、广场、景区、风景区、度假区、度假村、旅游区、保护区、旅游景区、风景旅游区、风景名胜区、旅游度假区、生态旅游区、文化产业园、海洋公园、动物园、植物园、游乐园、影视城、步行街、历史文化街区、遗址公园、森林公园、湿地公园、地质公园、矿山公园、水利风景区、考古遗址公园、国家森林公园、国家湿地公园、国家地质公园、国家矿山公园、国家水利风景区、国家考古遗址公园、国家生态旅游示范区、观光厅、展示馆、陈列馆、规划馆、科技馆、美术馆、纪念馆、博物馆、图书馆、体育馆、体育场、滑雪场、高尔夫球场、度假酒店、温泉、水世界、古城、古镇、古城墙、城墙、老街、街区、新区、开发区、高新区、保税区、自贸区、大学、学院、医院、车站、码头、机场、港口（`shared/app.js:1265`）。

**五处「剥后缀」实现并存，口径已漂移**（换区域必须同步维护，否则去重与展示会打架）：

| 实现 | 位置 | 与产品口径的差异 |
| --- | --- | --- |
| 产品口径 | `shared/app.js:1264-1248` | 基准（26 类后缀 + 72 词通用表） |
| 数据层归一 | `build/merge_spots.py:108-109` `SUFFIX`（14 项） | 有「国家公园」「文化园」，**无**「文化产业园」「国家生态旅游示范区」「自然风景区」；剥 1 轮不叠多轮 |
| pass2 移植 | `build/dedupe_spots_pass2.py:38-50` | `NAME_SUFFIX` 26 类（与 app.js 一致，含「自然风景区」）；`GENERIC_ONLY` 71 词（= 产品口径 72 词减去「国家考古遗址公园」）；`PROVINCES` 16 项（与 app.js 一致） |
| pass3 核心名 | `build/dedupe_spots_pass3.py:27-35` | `TYPE_SUF` 12 项（含「自然保护区」，产品口径没有）；`GENERIC` 31 词；`PROVINCES` 16 项（产品口径去掉「山西省」、增加「云南省」） |
| r92 一次性脚本 | `build/_r92_merge_dupes.py:41-42` | `SUF` 26 类（= 产品口径 26 类去掉「自然风景区」、加上「保护区」，仍是 r93 之前的旧规则）；`GEN` 35 词（= 产品口径 72 词中保留 33 词，另加「展览馆」「烈士陵园」） |

### 4.5 繁简归一缺口（`q` 字段与 pass2 未补 T2S）

**结论：繁→简归一只在一次性脚本 `_r92_merge_dupes.py` 里做过，四个去重脚本一个都没做；重跑名录管线会把繁体名带回来，门禁「繁体残留标签 = 0」会失败。**

| 项 | 事实 | 来源 |
| --- | --- | --- |
| T2S 实现 | Windows `kernel32.LCMapStringEx('zh-CN', LCMAP_SIMPLIFIED_CHINESE)`，**不依赖 opencc** | `build/_r92_merge_dupes.py:27-35` |
| 生效范围 | 只在 `name` / `q` / `spot` 三个字段上 | `build/_r92_merge_dupes.py:120-139` |
| 生效位置 | **仅** `build/_r92_merge_dupes.py` | 盘上 grep |
| 缺口 | `build/dedupe_spots*.py` 四个脚本**全部无 t2s**（grep `t2s|opencc|繁体|繁简` 0 命中） | 盘上 grep |
| 后果 | 重跑名录管线 ⇒ 繁体名回来 ⇒ `繁体残留标签 = 0` 判据失败 | `build/_probe_r92.mjs:237`；调研 §10.2 第 24 条 |
| 修法 | 把 T2S 放进**管线末端**（去重之后）统一做一次，而不是留在 r92 一次性脚本里 | — |

### 4.6 其它必须知道的管线口径

| 坑 | 事实 | 来源 |
| --- | --- | --- |
| id 生成与撞号 | `'s' + md5(name + '%.4f%.4f' % (lon,lat))[:8]`，撞号时追加 `1`、`2`… ⇒ 同名同坐标会产生 `sxxxxxxxx` 与 `sxxxxxxxx1` 两条几乎相同的记录（这正是 pass1 存在的原因） | `build/merge_spots.py:290-296` |
| 经纬度粗筛框 | `if not (115 < lon < 124 and 26 < lat < 35): return` —— **写死本区域**，换区域不改会把新区域的候选全丢 | `build/merge_spots.py:172` |
| `q` 是死字段 | 数据层写 `q`（`merge_spots.py:314`、`merge_area_spots.py:217`、`add_missing_spots.py:97`），但前端 `queryHit` 只匹配 `name+en+city+tag+area+spot`，**不含 `q`** | `shared/app.js:1897-1870`；调研 §2.6 |
| `q` 的多关键词 | 2 578 条全部非空，其中 183 条是 3 条式 `[name, 区县+name, "name 门票"]` | 盘上回读 |
| 黑名单 | 乐园\|欢乐\|海洋世界\|野生动物世界\|温泉\|影视基地\|博物院\|博物馆\|府署\|温室花园\|皮革城\|嘉乐比\|奇幻\|游乐\|童话\|购物\|商贸\|市场 | `build/add_missing_spots.py:1-12` |
| 名录坐标来源 | `roam` / `atlas` 是 GCJ-02（需 `gcj2wgs`）；`prov_*.json` 是 WGS84（直用） | `build/merge_spots.py:170-171,220` |
| 等级映射 | 数字 1–5 → `1A`–`5A`；字符串先 `upper().replace('级','').replace('A','')` | `build/merge_spots.py:130-139` |
| 城市归一 | 结尾 `市`/`地区`/`自治州` 剥掉 | `build/merge_spots.py:121-127` |

---

## 5. 构建与部署命令链

**结论：标准链路是「构建 → 探针 → 15 步门禁 → （仅全绿才）部署 → 清 CDN → 线上回读比对 sha256」；编排器 `build/_r92_run_all.py` 把这 6 段串成一条命令，门禁不全绿就不部署。**

### 5.1 命令链

| 段 | 命令 | 产物 / 判据 |
| --- | --- | --- |
| 1 重建 | `python shared/build.py` | `dist/sh/index.html`；stdout 打印 `written: … MB | spots N | photos N | base MB | elev MB`（`shared/build.py-138`） |
| 2 探针 | `node build\_probe_r92.mjs` | 日志 `build/_r92_probes.log`；`pageErrors=0`、`consoleErrors=0` |
| 3 门禁 | `powershell -NoProfile -ExecutionPolicy Bypass -File build\_run_gates_r92.ps1` | 15 步，日志在 `build/logs/gates_r92/`，汇总 `build/_gates_r92_summary.txt`，**末行必须是 `ALLDONE`** |
| 4 部署 | `python build\deploy_aiec.py` | 见 §5.2 |
| 5 清缓存 | `python build\_purge_cf.py` | 打印 `PURGE_SUCCESS=… ERRORS=…` |
| 6 线上回读 | `python build\_r92_online_check.py` | 打印 `MATCH_LOCAL (剔除注入后) = True/False`；退出码 0=一致 / 1=不一致 / 2=回读失败 |
| 一键 | `python build\_r92_run_all.py` | 重建→探针→门禁→**仅全绿才部署**→清 CDN→回读→`build/_r92_final_report.txt` |

门禁读法（换区域照抄）：**看日志正文的 PASS/FAIL 行，不看 exit code**；日志是 UTF-8 **with BOM**，Python 读要用 `encoding='utf-8-sig'`；汇总末行无 `ALLDONE` 说明脚本被中断。

### 5.2 部署细节（`build/deploy_aiec.py`）

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 源 | `dist/sh/index.html` | `build/deploy_aiec.py:28` |
| 本地站点根 | `E:\办公文件\L1网站` → 复制到 `tripmap\index.html` | `build/deploy_aiec.py:26,60-63` |
| 远端路径 | `<sftp.json>.remotePath` + `/tripmap/index.html`（当前 `/var/www/wordpress/tripmap/index.html`） | `build/deploy_aiec.py:29,58,83` |
| 凭证 | `E:\办公文件\L1网站\.vscode\sftp.json`（**不硬编码、不打印**） | `build/deploy_aiec.py:25,57` |
| 传输 | `paramiko` SFTP，`sftp.put(..., confirm=True)`，自动 `mkdir` 远程目录 | `build/deploy_aiec.py:72-86` |
| 校验 | 远端回读 sha256 **与大小**双比对，不一致 `exit 1` | `build/deploy_aiec.py:89-98` |
| 干跑 | `--dry` 只复制本地不上传 | `build/deploy_aiec.py:68-70` |

### 5.3 CDN 清缓存（`build/_purge_cf.py`）

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 凭证来源 | 从 `E:\办公文件\L1网站\.claude\purge_all.py` 正则提取 `CF_API_KEY` / `CF_ZONE_ID` / `CF_EMAIL`（不落本仓库） | `build/_purge_cf.py:9-12` |
| 接口 | `POST https://api.cloudflare.com/client/v4/zones/{zone}/purge_cache` | `build/_purge_cf.py:15-20` |
| URLs | `https://www.aiec.fun/tripmap/`、`https://www.aiec.fun/tripmap/index.html` | `build/_purge_cf.py:7` |

### 5.4 线上回读校验口径（`build/_r92_online_check.py`）

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 回读 URL | `https://www.aiec.fun/tripmap/` | `build/_r92_online_check.py:20` |
| 读取方式 | 分块流式（1 MB/块）+ `timeout=300` s + 重试 3 次（间隔 15 s）—— 28 MB 一次性 `read()` 会超时 | `build/_r92_online_check.py:6,38-49` |
| 剔除注入 1 | Jetpack RSD：`<link rel="EditURI"[^>]*/>` | `build/_r92_online_check.py:25` |
| 剔除注入 2 | Cloudflare beacon：`<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/…" …></script>` | `build/_r92_online_check.py:26` |
| 判定 | 剔除后 sha256 **必须等于**本地；`RAW SHA MATCH` 预期 `False`（含服务器注入） | `build/_r92_online_check.py:75-89` |
| 退出码 | 0 = 一致 / 1 = 不一致 / 2 = 回读失败 | `build/_r92_online_check.py:110` |

---

## 6. 迁移到新区域必须重算 / 替换的量

**结论：下面 24 项里，前 12 项是「重跑脚本即可自动跟着变」，后 12 项必须人工重算或改代码；照搬旧值会得到一张能跑但不对的图。**

| 量 | 本区域值 | 换区域怎么算 |
| --- | --- | --- |
| 地理范围 `LON0/LON1/LAT_TOP/LAT_BOT` | 115.6640625 / 123.3984375 / 35.17380832 / 27.37176730 | 重跑 `fetch_tiles.py` + `fix_assets.py` 生成新 `elev.json`；`shared/app.js:54-31` 自动跟随，**不改代码** |
| `MW` / `MH`（图幅宽高，km） | 860.0232 / 1016.3911 | 随范围自动重算（`shared/app.js:56-33`） |
| 高程网格 `grid_w/grid_h/scale` | 420 / 424 / 16.0 | `GRID_W=420` 固定，`grid_h` 由纬度跨度自动算；`scale=16` 是精度（16 m/级），高山区可调小 |
| 底图图集尺寸 | 5 632 × 6 656 px（22×26 块 z10 瓦片） | 随瓦片范围变；`build/fix_assets.py:26` 的 `OUT_W=5632` 要改 |
| 车程模型 `a` / `b` | 46.358 / 0.6666（R²=0.9815，n=1005） | **必须重新拟合**：在目标城市已有车程样本上跑最小二乘（`build/merge_spots.py:147-159`）；同时改 `add_missing_spots.py:30`、`merge_area_spots.py:34` 两处硬编码 |
| 车程原点 `meta.origin` | 上海市中心（人民广场）31.2304/121.4737 | 换成新城市市中心；同时决定遮罩与 `kmText` 的基准 |
| 5 小时范围（行政区并集） | 46 个单元 / 110 环，`outsideRatio=0.5685` | 重跑 `make_region.py`（新 adcode 名单）+ `make_sea.py`（新阈值）；`outsideRatio` 是门禁断言，换区必变 |
| 海域闸门阈值 | `dOpenKm=4.0`、`dSeaKm=14.0`、`coreMinFrac=0.02`、`gradLoKm=45.0`、`gradHiKm=130.0` | 按新图幅的海陆分布重调（内陆城市可能根本没有海 ⇒ `coreKept=0`） |
| 遮罩救援参数 | `rescueInKm=12.0`、`rescueSeaKm=30.0`、路网 `rescueKm=150.0` | 按新海岸线形态重调 |
| 底图与卫星图 | OSM 栅格 + Esri World Imagery | 重跑 `fetch_tiles.py` / `make_cleanbase.py` / `make_basemaps.py`；`make_cleanbase.py` 依赖 cv2/numpy/PIL |
| 地名体量 | 4 666 条（省 9 / 市 48 / 县 359 / 镇 4 250） | 重跑 `make_layers.py`；门禁里的 `total === 4666` 与分布断言要改成新值 |
| 公路体量与 LOD | 120 408 段；LOD far 660/470/330 km | 重跑 `make_layers.py`；LOD 绝对阈值按新路网密度重调 |
| 路名资产 | 491 条（motorway 318 / trunk 173），含 G2/G60/G15 | 重跑 `make_road_labels.py`；门禁里写死的国道编号要换成新区域的 |
| 水系体量 | 465 条（湖 205 / 河 260）；圈内代表点 19 条 | 重跑 `make_water_labels.py`（**z12 补采瓦片当前不在盘上，要重下**）+ `make_water_region.py`；门禁「湖泊 ≥20、河流 ≥25」按新区域改 |
| 山名阈值 | 局部极大值 ≥700 m、山系 9 km、海拔标签避让 14 km、最多 8 条 | 按新区域山地密度重调（`shared/app.js:1355,1342-1343,1364,1367`） |
| 默认相机 | `PANO_DIST=1200`、`PANO_DLAT=-0.6`、`ZOOM_REF=PANO_DIST` | 按 `0.828·dist ≥ 图幅高` 重算（`shared/app.js:116,98-101`） |
| 缩放夹取 | `dist ∈ [26, 1700]` km | 新图幅尺度不同则重调（`shared/app.js:1785,1766,1780`） |
| 海拔分档 | 2/50/150/300/500/800/1100/1400 m 共 8 档 | 按新区域**高程直方图**重划，并同步改 `shared/app.js:258-241` 与 `shared/index_template.html:84-95` |
| 车程分档 | A 268 / B 969 / C 907 / D 434；色 `#f4a261/#2a9d8f/#4d8fce/#9a6fb8` | 改 `regions/<code>/spots.json.tiers` 的区间/文案/高度 + **同步改** `shared/app.css:6` 的 4 个 CSS 变量 |
| 中文正则 | `PROVINCES`(16) / `NAME_SUFFIX`(26 类) / `GENERIC_ONLY`(72 词) / `ADMIN_RE` / `MOUNTAIN_SUFFIX` | 非中文地区**整块替换**；中文区也要换成本省省名表 |
| 携程外链 | `ctrip_poi` 1 679 条（覆盖 65.1%）、`ctrip.json` 36 城市 | 重跑 `make_ctrip_links.py`；兜底 URL 的城市 slug（如 `shanghai2`）必须换 |
| 繁简归一 | 仅 `_r92_merge_dupes.py` 有 T2S | 移进管线末端；4 个去重脚本补 T2S |
| 门禁写死断言 | 黄山 >800 m、外滩 <60 m、安吉龙王山 URL、丽水/台州南缘、假山名名单 | 全部换成新区域等效断言（调研 §10.2 逐条列出） |

---

## 7. 本文件的未验证项

**结论：本文件的每个数字都来自 2026-12-18 的盘上回读，但以下 9 项未做运行时验证 —— 它们要么需要联网/凭据，要么需要人工观感判断。**

| # | 未验证项 | 原因 |
| --- | --- | --- |
| 1 | 底图/高程/卫星图的实际生成（`fetch_tiles.py` / `fix_assets.py` / `make_basemaps.py`） | 瓦片缓存 `basemap_z10` / `elev_z10` / `tiles_z*` **当前不在盘上**，本轮未联网重下，未复跑生成脚本 |
| 2 | z12 水系补采瓦片 | `build/cache/mvt/` 内只有 503 个 z10 `.pbf`（完整网格需 572），z12 补采瓦片不在盘上；`make_water_labels.py` 的 465 条结果未重新生成核对 |
| 3 | `make_sea.py` / `make_region.py` 重跑结果 | 需要新行政区划与新底图；本轮只读了盘上已有的 `sea.json` / `mask.json` / `roadmask.json` / `region.json` |
| 4 | 部署与线上回读 | 需要 `E:\办公文件\L1网站` 下的站点文件、SFTP 凭据与 Cloudflare key；本轮只读了脚本，未执行 |
| 5 | 门禁链实际通过 | 本轮未跑 `build/_run_gates_r92.ps1`；r92 终值 PASS 264 / FAIL 0 引自 `docs/handoff-2026-12-18f.md` §6 |
| 6 | 画面观感 | 所有视觉判据都来自无头 Edge + SwiftShader 自动探针，**没有肉眼复核**（调研 §10.2 第 18 条） |
| 7 | 产物 sha256 | 本轮只回读了字节数（28 273 886）；r92 的 sha256 `4ea1ed03…` 来自交接文档，与当前 r93 产物**不一致**（r93 重新构建过） |
| 8 | three.js 版本号 | 压缩产物里 `REVISION` 是导出别名，取不到版本字符串（调研附注） |
| 9 | `shared/app.js` 的当前状态 | 本文件成稿期间 `shared/app.js` 被**并发修改**（`git status` 显示 `M`，mtime 2026-12-18 23:12，diff +37/-15 行），`NAME_SUFFIX` 期间新增了「自然风景区」（25→26 类）。本文件引用的是成稿瞬间的行号 |

另外三条**已确认的数据不一致**，只报告未修改：

1. `build/dedupe_spots_final.py` 的文件头写「合计 13 组」，但代码里的 `CURATED` 清单实际是 **15 组**（`build/dedupe_spots_final.py:30-46`）；调研 §10.2 第 25 条沿用了「13 组」的口径。
2. 车程模型有三套值：`meta.merge` 的 `46.358/0.6666`、`add_missing_spots.py:30` 与 `merge_area_spots.py:34` 的 `46.366/0.6665`；且 `merge_spots.py` / `merge_expanded.py` 每次重跑都会用当时的样本重新拟合，样本一变 a/b 就变。
3. 调研 §2.7 把 `photos.json` 写成数组 `[{file,w,h,…}]`，盘上实际是 **dict**（`{spotId:{file,w,h,source,sourceUrl,title,query}}`）；`build_html.py:101-112` 按 dict 读取并另建 `__PHOTOS`。
