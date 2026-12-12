<div align="center">

# 🗺️ SH_tripmap · 上海周边 3D 旅行地图

**5 小时自驾圈 · 76 个景点 · 真实地形 · 双底图（街道 / 卫星）**

一个双击就能打开的单文件 WebGL 应用：把上海出发 5 小时车程内的 76 个景点，
按车程分层插在真实高程地形上，支持自动导览、图层开关、卫星影像底图。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
![单文件离线可用](https://img.shields.io/badge/离线-单文件%20HTML-2ea44f)
![WebGL](https://img.shields.io/badge/WebGL-地形%20%2B%20晕渲-blue)
![景点](https://img.shields.io/badge/景点-76-orange)

</div>

---

## ✨ 这是什么

普通的旅行地图是平的。这个不是——它用真实高程数据把长三角和周边山区抬成了立体地形，
再把景点按「从上海开过去要多久」分成四档插在山上，配合自动导览，像飞着看一遍行程。

- **真实地形**：AWS Terrain Tiles 高程 + 分层设色 + 晕渲 + 100 m / 500 m 等高线，山有多高一眼可见。
- **双底图模式**：🗺 地图（OSM 街道底图）/ 🛰 卫星（Esri World Imagery 影像 + 强晕渲 + 坡度压暗，立体感更强）。
- **关掉公路网就真的没有公路**：这是很多地图的通病——矢量图层关了，栅格底图里的路还在。
  这里在地图模式下会自动切到一张**构建期去掉公路的无路底图**，图上不再残留任何道路。
- **山区景区标名字，不标海拔**：山区景点在图上标「⛰ 黄山」「⛰ 天目山」，而不是一串冷冰冰的「▲ 1536 m」；
  只有没有主峰可归属的地点才保留海拔数字。
- **自动导览**：按车程排序，一站一站飞过去；空格开/关，←/→ 切站。
- **完全离线**：所有瓦片、照片、矢量数据都内联进一个 `SH_tripmap.html`，无外部依赖、无后端、无 CDN。

## 🚀 快速开始

```bash
# 直接双击打开（推荐）
SH_tripmap.html
```

需要支持 WebGL2 的浏览器（Edge / Chrome / Firefox 均可）。文件约 33 MB，首次加载要解内联数据，耐心几秒。

| 操作 | 方式 |
| --- | --- |
| 平移 | 左键长按拖动 |
| 转水平角度 / 调俯仰 | Ctrl + 左键，或右键长按拖动 |
| 缩放 | 滚轮 |
| 景点详情 | 点击图钉 |
| 自动导览 | 空格开/关，← / → 上一站/下一站 |

右上角可调 **地形夸张倍数** 与 **日照方向**，左侧面板可开关地名层级、底图影像、公路网、图钉层级。

## 🧭 景点分层

| 层级 | 车程 | 图钉 |
| --- | --- | --- |
| 近程 | ≤ 1.5 h | 最高 |
| 中程 | 1.5 – 3 h | 次高 |
| 远程 | 3 – 4.5 h | 较矮 |
| 极限 | 4.5 – 5 h | 最矮 |

5 小时范围的定义：76 个景点所覆盖的各设区市行政区划边界并集（不画边界线，范围外统一渲染为深蓝）。
它是**行政区划近似**，不是真实路网等时圈；车程按高速里程折算并含拥堵缓冲，非实时路况。

## 🗂️ 仓库结构

```
SH_tripmap.html          ← 交付物：单文件应用（约 33 MB）
build/
  app.js / app.css       ← 前端逻辑与样式（WebGL 地形 shader、图层、标签、导览）
  index_template.html    ← 页面骨架
  build_html.py          ← 把数据与模板内联成单文件
  make_basemaps.py       ← 生成卫星底图图集 + 无公路底图图集
  fetch_tiles.py         ← 抓取并拼接底图瓦片
  measure_noroads.py     ← 离线测量无公路底图的公路色像素残存
  verify_basemap.mjs     ← 双底图 / 无公路 / 山区景区名 专项验收
  verify_layers.mjs      ← 图层开关验收
  assets/                ← 图集、高程、等时/范围、公路、照片
docs/                    ← 交接文档与设计记录
```

重新构建：

```bash
python build/make_basemaps.py sat       # 卫星图集（下载 Esri 瓦片到 build/cache/）
python build/make_basemaps.py noroads   # 无公路底图
python build/build_html.py              # 生成 SH_tripmap.html
node build/verify_basemap.mjs           # 验收（headless Edge）
```

## ✅ 验收

`node build/verify_basemap.mjs` 用 headless Edge + SwiftShader 真实点击顶栏控件并读回画布像素，14 项判据全绿，覆盖：

- 默认地图模式 → 点击切卫星模式（纹理、`uSat`、画面亮度差异）
- 卫星模式关公路网：矢量层确实关闭、底图不被换走
- 地图模式关公路网：底图自动换成 `noroads`，公路抽样窗口内画面大面积改变
- 山区景区标签：`⛰ 景区名` 全部到位、附近不再出现海拔标签
- 全程无 `pageerror` / `console.error`

构建期另有资产级判据：`build/measure_noroads.py` 用与构建脚本同口径统计，
无公路底图的公路色像素从 1,007,051 降到 19,502（**残存 1.9%**）。

## 📚 数据与图片来源

| 内容 | 来源 |
| --- | --- |
| 地形高程 | AWS terrain-tiles / Mapzen terrarium（CC-BY） |
| 地图模式底图 | © OpenStreetMap contributors（本地缓存瓦片） |
| 卫星模式底图 | © Esri World Imagery（本地缓存瓦片） |
| 公路网图层 | OpenFreeMap 矢量瓦片（© OpenStreetMap contributors，ODbL），仅 motorway / trunk / primary / secondary 四级 |
| 行政区划边界 | 阿里云 DataV GeoAtlas |
| 景点照片 | 网络图片检索所得实拍照片，详情页逐张标注来源站点与原文链接；版权归原作者与来源平台所有，仅供个人旅行规划参考 |

## 📄 License

代码以 [MIT](./LICENSE) 发布。地图与影像数据的版权与许可见上表，不随本仓库的 MIT 许可转移。
