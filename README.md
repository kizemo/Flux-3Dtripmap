# Flux-3Dtripmap · 3D 旅行地图集

把中国各区域的 A 级景区放在真实地形上，做成**单文件、离线可用**的 3D WebGL 地图。
每张地图双击 `.html` 就能打开，不用联网，不用安装。

## 已收录地图

| 区域 | 代码 | 产物 | 内容 | 状态 |
| --- | --- | --- | --- | --- |
| 上海周边（5 小时自驾圈） | `sh` | `dist/sh/index.html` | 2,578 个景点 · 31 个城市 · 约 28 MB | 已上线：<https://www.aiec.fun/tripmap/sh/> |
| 河南 | `henan` | `dist/henan/index.html` | 245 个景点 · 18 个地市 · 9 条山系 · 约 12 MB | 已上线：<https://www.aiec.fun/tripmap/henan/> |
| 全国统一图（N1 景点 + N2 山系 + N3 水系层） | `cn` | `dist/cn/index.html` + `dist/cn/data/*.js` | 35 个区域视图（全国 + 34 省/区域）· 区域遮罩 · 左上角下拉切换 · 2,822 个景点 · 49 城市 · 覆盖沪苏浙皖赣豫 · 59 条山系名称 + 61 条水系名称（按视图收窄） | 本地已构建（门禁通过），未上线 |

区域代码与目录命名规范见 [`docs/naming-convention.md`](docs/naming-convention.md)：每个区域一个
`regions/<code>/`（`region.json` 区域参数 + `spots.json` 景点 + `assets/` 资产），用
`python shared/build.py <code>` 打包成单文件 `dist/<code>/index.html`。

**地图目录页**：`dist/index.html`（同目录 `dist/regions.json`），按七大分区索引 34 个省级行政区，
卡片链接均为相对路径（`file://` 与线上通用）；由 `python shared/build_index.py` 生成，目录元数据在
`regions/catalog.json`。已上线：<https://www.aiec.fun/tripmap/>（旧直链现为目录页，各区域在
`/tripmap/<code>/`）。全国省份扩展路线图见
[`docs/handoff-2026-12-19-migration-and-plan.md`](docs/handoff-2026-12-19-migration-and-plan.md)。

## 它能帮你决定什么

- **周末只有半天，去哪儿。** 景点按车程分成四档，图钉越高越近（上海按出发地 5 小时自驾圈；河南以郑州市中心为基准）。
- **只想看 5A。** 侧栏点一下等级，地图、清单、导览一起收窄。
- **想找某一类地方。** 搜「古镇」「梯田」「嵩山」或城市名，地图上只留下匹配的结果。
- **这地方值不值得去。** 点图钉看主要看点、游玩提示、车程和里程；无配图的景点给文字介绍与外部链接。
- **去完这里还能顺路去哪。** 详情里列出直线距离最近的 5 个景点，点一下跳过去。
- **不想一个个点。** 按空格开始自动导览，从最近的一站一路飞到最远的。

## 地图本身

- **地形是真的。** 山有多高、谷有多深按真实高程抬起来，配等高线和分层设色。
- **两种底图。** 「地图」是干净的矢量底图，「卫星」是真实影像；顶栏随时切换。
- **图层自己开关。** 公路网、地名、路名标注、山名都能单独关掉，图面干净不打架。
- **超出范围的地方不画**，只剩深色背景，一眼看出哪儿出圈。
- **放大不糊。** 公路和文字都是独立图层，全景只看得到高速和等级徽标，推近后才补出国道、省道和景区名。
- **分享。** 选中景点后地址栏会带上它的编号，复制链接或刷新后还是这一站。

## 怎么操作

| 想做的事 | 操作 |
| --- | --- |
| 平移 | 左键拖动 |
| 转动视角 / 调俯仰 | Ctrl + 左键，或右键拖动 |
| 缩放 | 滚轮；或点顶栏「缩放」逐级放大 |
| 看详情 | 点图钉，或点左侧清单 |
| 换一站 | ← / → |
| 自动导览 | 空格开 / 关 |
| 回到全景 | 顶栏「全景」 |
| 收起侧栏 | 侧栏右缘的 ☰ |

顶栏右侧可以调地形夸张倍数和日照方向。

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `shared/` | 多区域共享层：`index_template.html`、`build.py`（区域打包器）、`build_index.py`（目录页生成器）、`app.js`、`app.css`、`vendor/three.min.js`；目录页探针 `probe_index.mjs` |
| `regions/<code>/` | 每个区域一份数据：`region.json`（区域参数）、`spots.json`（景点）、`assets/`（高程、底图、路网、遮罩等）。`regions/cn/` 是全国统一图：`region.json`（`mode:"national"`）、`views.json`（35 个视图预设）、`assets/`（行政区边界、高程、底图、山系 `ranges.json`、水系 `water_labels.json`），脚本在 `build_cn/make_cn_assets.py`、`build_cn/make_cn_ranges.py` 与 `build_cn/make_cn_water.py` |
| `regions/catalog.json` | 地图目录元数据：七大分区、34 个省级行政区的展示名 / 状态 / 版本日期 |
| `dist/index.html`、`dist/regions.json` | 地图目录页与目录数据（由 `python shared/build_index.py` 生成） |
| `dist/<code>/index.html` | 各区域产物（单文件、自包含）：`dist/sh/index.html`（上海周边）、`dist/henan/index.html`（河南）；全国图 `dist/cn/index.html` 为壳页 + `dist/cn/data/*.js` 分片数据包（`python shared/build.py cn`，`--single` 可单文件） |
| `build/`、`build_hn/` | 上海周边版 / 河南版的取数与生成脚本（只写 `regions/<code>/assets/` 与 `regions/<code>/spots.json`）；多区域部署脚本 `build/deploy_aiec.py` |
| `skill-tripmap/` | 把任意区域做成同规格地图的制作标准（技能 `tripmap`） |
| `docs/` | 各阶段交接文档、路线图与命名规范（`naming-convention.md`） |

## 需要知道的边界

- **车程是估算。** 按高速里程折算并留了拥堵余量，不是实时路况。
- **范围是行政区划近似。** 范围取景点所在设区市的边界并集，不是真实路网等时圈，所以边界是县域形状而不是平滑曲线。
- **等级来自公开名录。** 少数景点的等级口径与官方名录可能有出入。
- **文字介绍质量不一。** 手工整理的景点有具体看点和建议；批量导入的景点只有概要。
- **河南版照片。** 当前 245 个景点暂未配实拍图，详情页为文字介绍；山系标签（嵩山、太行山等）高度为常识值，未逐条联网核验。

## 数据来源与版权

| 内容 | 来源 |
| --- | --- |
| 地形高程 | AWS terrain-tiles / Mapzen terrarium（CC-BY） |
| 地图底图、公路、路名 | OpenFreeMap 矢量瓦片（© OpenStreetMap contributors，ODbL） |
| 卫星影像 | © Esri World Imagery |
| 行政区划、地名 | 阿里云 DataV GeoAtlas |
| 景点名录 | 公开 A 级景区名录（roam 官方名录、china-scenic-atlas）与手工整理 |
| 景点照片（上海版） | 网络检索所得实拍照片，详情页逐张标注来源；版权归原作者与来源平台所有 |
| 山系 / 水系名称 | 公开地理资料人工整理（锚点坐标为常识值，未逐条联网核验） |

## License

代码以 [MIT](./LICENSE) 发布。地图与影像数据的版权与许可见上表，不随 MIT 许可转移。
