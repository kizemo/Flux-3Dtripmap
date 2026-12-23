# 交接：N27 省级视图地市边界 + 悬停高亮 + 点击进入地市全景（2026-12-23）

> 上一棒：`docs/handoff-2026-12-23-n25-n26-places-compliance.md`（N25 地名 / N26 合规声明）。
> 本轮按用户新增需求实现 N27；**未授权 commit / push / 部署，全部改动仅在本地工作区**（`dist/` 已重建）。

## 1. 用户需求（原话语义）

- 省级地图能**清晰显示不同地、市的边界**；
- 鼠标**悬停**对应市县有交互（类似全国总览悬停省级行政区的高亮）；
- **点击可进入对应地市**（点击非景点 / 山 / 水标签的空白位置，避免点击景点标签跳转）；
- 跳转后**全景显示对应地市，适应屏幕大小**。

## 2. 本轮改动文件

| 文件 | 说明 |
| --- | --- |
| `build_cn/make_cn_cities.py`（新增） | 从本地 `build_cn/cache/admin/<provAdcode>_full.json` 生成 `regions/cn/assets/city_region.json`（离线，不联网） |
| `regions/cn/assets/city_region.json`（新增，3.22 MB） | 475 地市单元 + `spotCity` 景点归属；需随 N27 白名单入库 |
| `shared/build.py` | 按 `parent` 拆 33 个懒加载分片 `data/city_<code>.js`；壳内注入 `__CITY_META` / `__CITY_URLS`；`--single` 内联 `__CITY`；`LAZY` 追加 `city_*.js` |
| `shared/app.js` | 地市索引 / 懒加载 / 边界绘制 / 悬停 / 点击进入地市 / 地市视图状态与 hash / 顶栏返回按钮 / `__app.cities` 探针接口 |
| `shared/index_template.html` | 顶栏新增 `#cityBack`（「← 返回全省」，仅地市视图显示）；修正操作提示并补充地市交互说明 |
| `shared/app.css` | `#cityBack` 样式 |
| `reports/n27_probe.mjs`（新增） | N27 门禁探针 29 项 |
| `docs/naming-convention.md`、`docs/plan-national-map-2026-12-20.md` | 追加 N27 命名 / 条目 |

产物：`dist/cn/index.html`（0.97 MB）+ `dist/cn/data/` **80 文件 / 31.27 MB**（原 47 + 33 个 `city_<code>.js`），首屏脚本仍为 10 分片（`check_n20` 断言通过）。

## 3. 数据口径（`city_region.json`）

- 来源：DataV GeoAtlas `areas_v3/bound/<prov>_full.json` 的地级要素（普通省份 = 地级市 / 自治州 / 盟 / 地区；直辖市与港澳 = 区 / 堂区）。台湾 `710000` 无下级要素，跳过并记入 `meta.skipped`。
- 几何：只取外环，Douglas-Peucker 简化 **`TOL=0.0012°`**（约 0.13 km；原 0.003° 会把上海各区压到每区约 60 点，地市 14 km 视图边界明显折线化），面积 `<1e-5 deg²` 小岛剔除；共 **155,872 点**。
- 代码：`<省级视图代码>-<拼音>`，全小写 ASCII，长度上限 **26**（`heilongjiang-shuangyashan` = 25）；冲突追加 adcode；多音字表 `PY_FIX`（漯河 / 锡林郭勒 / 克孜勒苏 / 阿勒泰 / 六安 / 台州）。
- 注记名 `disp`：区级（`level=district`）保留全名（东城区 / 黄浦区 / 中西区）；自治州 `short+"州"`（恩施州 / 海南州）；其余去行政后缀（洛阳 / 郑州 / 神农架 / 大兴安岭）。`strip_ethnic` 对单字民族名要求带「族」才剥离（避免彭水→peng、陵水→ling 误剥）。
- 视图 `view`：`fit_city_view()` 与 N24 `fit_view_visible` 同口径 —— 按 UI 可见区 `x[330,1584]×y[56,886]` 完整拟合地市 bbox，`CITY_MARGIN=1.10`、`CITY_DIST_MIN=14`（与运行时 `DIST_MIN` 一致），俯视 `pitch=π/2`。
- 景点归属 `spotCity`（`spotId → adcode`）：同省别名（`name` / `short` 唯一）→ 点面归属 → 最近中心；结果 **7,631 站**（alias 6,952 / geom 666 / nearest 13），166 站为台湾（无地市数据），23 个地市无景点（三沙、临高、白沙、昌江、乐东、屯门、元朗、北区、大埔、河东、宝坻、宁河、果洛、石河子、图木舒克、五家渠、北屯、铁门关、双河、可克达拉、昆玉、胡杨河、城口）。

## 4. 运行时设计（`shared/app.js`）

- 常量：`CITY_META = window.__CITY_META`（`{code:{count,points,bbox,spots}}`）、`CITY_URLS = window.__CITY_URLS`（`{code:"data/city_<code>.js?v=<sha8>"}`）。
- `ensureCity(code)`：已有 `window.__CITY[code]`（`--single` 内联）直接用；否则动态插 `<script>` 拉当前省分片（Promise 去重，失败仅 warn 不抛错），`buildCityIndex()` 把经纬度预投影为世界坐标（与 `buildProvIndex` 同口径）。切换视图（`applyView`）时自动 `ensureCity(v.code)`，台湾等无 `CITY_META` 的视图直接跳过。
- `drawCities(w,h)`：在 `tick()` 中 `drawPlaces → drawProvinces → drawCities → drawSouthSea` 顺序绘制到 `#geo`（同帧清屏后叠加）。仅 `NATIONAL && !state.overview && currentView` 且该省分片已加载时绘制：
  - 普通地市：深色暗底 `rgba(6,16,26,0.62)` 4.4px + 亮白 `rgba(240,247,255,0.92)` 1.55px；
  - 悬停地市：浅金填充 `rgba(255,224,102,0.20)` + 暗底 5.2px + 金 `rgba(255,210,72,0.98)` 3.2px + 白芯 `#fff7d6` 1.2px；地市名注记金色 15px 加粗（带深色描边）；
  - 选中地市（地市视图）：填充 0.12 + 金 3.0px + 白芯 1.15px；其余地市边界降为 0.55 透明度；
  - 注记：悬停 / 选中必显；其余地市仅在未被地名层（`placeStats.names/boxes`）覆盖且无同名核心词时补标（因此直辖市辖区在默认「市」级地名下也能显示区名：北京 16 区实测 15 个注记）。
- 悬停：`pointermove`（未拖动）中 `pick()` 未命中时，总览 → `provinceAtScreen`（原逻辑不变），省级视图 → `cityAtScreen()` → `state.hoverCity`，光标 `pointer`；`canvas pointerleave` 清除悬停。`state.hoverCity` 驱动 `drawCities` 高亮。
- 点击进入地市（`endDrag`，`moved < 6`）：
  - `dragStartLabel != null` → 选中景点（景点 `.lbl` 原有行为，不跳地市）；
  - 山名 / 山系标签 `pointerdown` 置 `dragStartOnLabel = true` → 不跳地市；
  - 水系名 / 海拔 / 边缘名标签为 `pointer-events:none`（点击穿透到画布）→ `labelAtScreen()` 按可见 `.lbl` 矩形命中检测 → 不跳地市；
  - 否则 `cityAtScreen()` 命中 → `applyCityView(city)`；点当前选中地市空白 → `clearSelection()`；地市视图下点省级遮罩外（省外）→ `applyView(省)` 返回全省。
- `applyCityView(city, opts)`：
  - 相机 1.1s 补间到 `city.view`（`instant` 直落），`topLock=true`；
  - `state.viewDist = city.view.dist`，按 N23 `LV_FRAC` 重算 `gateNow/nameGateNow`（推近后逐步放出低等级景点；路网 LOD `k=viewDist/760` 同步缩放）；
  - `state.cityView = city`；`viewHit()` 追加 `spotCity` 过滤（`cityHasSpots[prov]` 为真时要求 `spotCity[spot.id] === adcode`），图钉 / 列表 / 统计 / 导览顺序随之收窄；`rankActive()` 在地市视图返回 null（港澳地市视图显示本市全部景点）；
  - 省级遮罩与 z9 底图**保持不变**（周边地市可见，可继续点击切换）；
  - hash `#/region=<省>/city=<adcode>[/spot=<id>]`；`parseViewHash()` 兼容 `city=` 段；`selectSpot()` 的 hash 同步保留 `/city=`；`onRegionHashChange()` / `boot()` 支持 `city=` 深链（等分片加载后直进地市，`instant`）；
  - 顶栏 `#cityBack` 显示；`updateStat()` 标题追加地市名（如「河南 · 3D 旅行地图 · 洛阳」）。
- 按钮语义：`#viewAll` 全景在地市视图 = 重新完整适配本地市（仍在地市）；`#viewSH` 全国 = `applyView('all')` 退出地市；`#regionSel` 切换省份 / `#cityBack` = 回省级视图（`applyView` 清空 `state.cityView`）。
- 探针接口 `window.__app.cities`：`meta/metaOf/urls/loaded/prov/ensure/total/list/atGeo/atScreen/hover/current/active/enter/back/stats/spotCity/visible/backShown`。

## 5. 验收结果（本机无头 Edge + SwiftShader，viewport 1600×950）

```
node reports/n27_probe.mjs            → 29/29 PASS（ready ≈ 6.0s，console error 0）
py -3 -X utf8 reports/check_n20.py    → 45/45 PASS（首屏仍 10 分片）
node reports/n7_probe.mjs             → 32/32 PASS
node reports/n22_probe.mjs            → 40/40 PASS
node reports/n23_probe.mjs            → 17/17 PASS
node reports/n24_probe.mjs            → 16/16 PASS
node reports/n25_probe.mjs            → 23/23 PASS
```

`n27_probe` 关键实测：
- 河南视图绘制 18 市边界（6,468/6,468 点），仅懒加载 `city_henan.js` 1 个分片；首屏 0 个 `city_*` 脚本；
- 悬停洛阳：`hoverCity=410300`、`stats.hover=410300`、cursor=pointer、注记「洛阳」；
- 点击景点标签「5A太昊陵」→ 选中 `hn-taihao-mausoleum`，不进入地市；点击山名标签「嵩山」→ 不进入地市；
- 点击洛阳空白 → `henan-luoyang`、hash `#/region=henan/city=410300`、相机 `lon 111.6838 / lat 34.3144 / dist 307`、边界屏幕包围盒 `[558,85,1368,875]`（UI 可见区 `[330,1584]×[56,886]` 内，中心 `[963,480]`，fillH 0.95）、可见景点 42/42（河南全省 337）；
- 地市视图「全景」回 307；「← 返回全省」回 `#/region=henan`、dist 870、337 站；点郑州空白切 `henan-zhengzhou`；「全国」回 `all` 且地市绘制清零；
- 北京 16 区边界 + 15 条区级注记；台湾 `total=0/drawn=0/ensure=0` 无报错；深链 `#/region=henan/city=410300` 直进洛阳（dist 307、返回按钮显示、42 站）。

截图（不入库）：`reports/_n27_henan_hover.png`、`reports/_n27_luoyang.png`、`reports/_n27_beijing.png`。

## 6. 已知限制 / 注意

- 地市边界来自 DataV 地级要素，原始几何较粗（约 1 km 点距）；极端放大到区级（dist 14 km）时边界仍有折线感，属数据源限制。
- 悬停 / 选中金色与省道 `#ffe066` 颜色接近，但地市边界带深色暗底 + 白芯 + 浅金填充，实机可辨；若后续觉得混淆可整体换色（`drawCities` 中三处色值）。
- 省级视图下地图左侧 `#legend` 面板（`left:340px; bottom:66px`）会遮挡部分地图，点击面板区域不会触发地市跳转（DOM 面板吞事件）；这是既有布局。
- 地市视图保留省级遮罩，因此地市外仍可见本省其他地市（用于点击切换）；若未来想要「仅地市遮罩」需另建遮罩纹理，本轮未做。
- `spotCity` 依赖景点别名与几何；23 个地市无景点属正常（多为人口稀少 / 面积小 / 港澳小区）。
- 台湾无地市数据：视图仍正常，无地市边界 / 不可点击进入地市。
- APP 侧 `app/dist/cn/` 尚未同步本轮产物（`app/dist/**` 不入库，但重新打包 exe/zip 前需同步并重打包）。

## 7. 下一棒建议

1. **部署（需用户授权）**：N26 页面合规声明 + N27 尚未上线。N27 部署需上传 `index.html` + 80 个 data 文件（新增 33 个 `city_<code>.js`，删除旧文件不存在），Cloudflare 可能缓存旧 `index.html`（`max-age=7200`），必要时 `purge_cache`；随后跑 `reports/online_verify.mjs` / `reports/n27_probe.mjs`（`TARGET_URL` 指线上）。
2. **提交（需用户授权）**：白名单需包含 `build_cn/make_cn_cities.py`、`regions/cn/assets/city_region.json`（3.22 MB）、`reports/n27_probe.mjs`、`shared/{app.js,build.py,app.css,index_template.html}`、`docs/{plan-national-map-2026-12-20,naming-convention,handoff-2026-12-23-n27-cities}.md`，以及 `dist/cn/index.html` 与 33 个新增 `dist/cn/data/city_<code>.js`（`dist/cn` 为已跟踪产物，本轮其余 47 个 data 分片字节未变）；不要提交 `build/verify/*`、`build/logs/**`、`app/dist/**`、`*.zip/*.exe`、`reports/_n27_*.png`、`build_cn/cache/**`。
3. **单省版未重建**：`dist/henan`、`dist/sh` 仍为 N26 构建（N27 仅作用于 `mode:"national"`，行为不变；下次重建时会带上模板新增的隐藏 `#cityBack` 与修正后的操作提示）。`--single` 全国图已验证可构建（32.23 MB）且地市内联路径正常（河南 18 市、直进洛阳、0 报错）。
4. **handoff §7 遗留项**：README 合规小节（`docs/map-compliance-personal-site-2026-12-23.md` 待办）、目录页登记 `cn`、真机 GPU 复测（新增 33 个懒加载分片不增首屏体积，但地市边界每帧 5k–10k 点 Path2D 需真机看帧率）。
5. 可选优化：`drawCities` 只重算当前省边界路径缓存（相机不动时避免每帧重新投影 6k 点）；地市视图下 `#stat` / 侧栏可加地市切换下拉；地市视图遮罩可选「仅本地市」模式。
