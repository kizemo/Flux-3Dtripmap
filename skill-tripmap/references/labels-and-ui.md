# 标签与注记 · UI 布局 · 交互手势（可迁移标准）

> 事实来源：`build/_r93_skill_survey.md`（2026-12-18 调研）+ 只读回查 `build/app.js`（2633 行）、`build/app.css`（279 行）、`build/index_template.html`（151 行）。
> 本文件所有数值均为**本仓库 SH_tripmap 的实测值**，行号以 2026-12-18 磁盘内容为准；源码里查不到的一律写「未找到」，不做推断式补全。

---

## 1. 四类文字图层总览

**结论：本实现的四类文字（地名 / 路名 / 水系名 / 山峰名）分属两条绘制通道，且「层级」有两套含义 —— Canvas 层靠 DOM 顺序、DOM 标签层靠 inline z-index；真正的「谁让谁」由每帧的占位框计算顺序决定，与 z-index 无关。**

| 通道 | 载体 | 承载哪两类 | 能否 hover / 点击 | 层级机制 |
| --- | --- | --- | --- | --- |
| A. Canvas 2D | `canvas#geo`（`build/index_template.html:13`） | 地名、路名 | **不能**（`pointer-events:none`，`build/app.css:268`） | DOM 顺序：`#gl` → `#geo` → `#labels`（`build/index_template.html:12-14`） |
| B. DOM `.lbl` | `div#labels`（`build/index_template.html:14`） | 水系名、山名 / 海拔、图钉标签 | 水系名 / 海拔 `pointer-events:none`；山名、图钉标签 `auto` | inline `z-index` + `isolation:isolate`（`build/app.css:24`） |
| C. WebGL | 网格 / ribbon / 几何 | （不含文字） | raycaster | `renderOrder` |

### 1.1 标签层容器

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 容器 id | `#labels` | `build/index_template.html:14`；JS 常量 `labelHost`（`build/app.js:1558`） |
| 定位 | `position:absolute;inset:0` | `build/app.css:24` |
| 指针 | `pointer-events:none;overflow:hidden` | `build/app.css:24`（子标签自己开 `auto`） |
| 层级 | `z-index:10;isolation:isolate` | `build/app.css:24`；注释 `build/app.css:21-23` |
| 文字禁用选中 | `user-select:none` 作用于 `#gl`/`#labels`/`.lbl` 及其子元素 | `build/app.css:20` |
| 面板层级对比 | 顶栏 30 / 详情 26 / 导览条 26 / 侧栏 25 / 图层栏 24 **全部高于标签层 10** | `build/app.css:29,92,237,47-49,175` |

> `isolation:isolate` 是关键：它让标签内部 inline z-index（100–900、hover 999）只在标签层内比较，不会盖住顶栏 / 面板。判据 `build/_probe_r80_ui.mjs:59,61`。

### 1.2 四类图层的横向对比

| 图层 | 数据来源 | 载体 | 字号 / 字重 | 字色 | 描边 / halo | 底色 | 层级 | 显示开关 | 默认 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 地名（省/市/县/镇） | `__PLACES` ← `build/assets/places.json`（`build/build_html.py:124`） | Canvas `#geo` | 省 17/700 · 市 14/700 · 县 12.5/600 · 镇 11/500 | `#ffe9a8` / `#ffffff` / `#e6f1ff` / `#d3e2f2` | `strokeText` + `lineWidth:3`，halo `rgba(6,16,28,.92→.80)` | 无 | DOM 顺序（在 `#geo`） | `state.placeLv` 0–4，图层面板 `#placeSeg` | `placeLv = 2`（市）`build/app.js:107` |
| 路名 | `__ROADLABELS` ← `build/assets/road_labels.json`（`build/build_html.py:125`） | Canvas `#geo` | 高速 13.5/700 · 国道 12.5/700 · 主干 12/600 · 县道 11.5/600 | `#fff6dc` / `#ffeec8` / `#f6f8fc` / `#eaf0f8` | `lineWidth:3.8`，halo `rgba(40,8,4,.94)` 等 | 无 | DOM 顺序（在 `#geo`） | `state.roadNameOn`（`#lyRoadName`）+ 公路网总开关 `state.roadOn` | 开 |
| 水系名 | `__WATERLABELS` + `__WATERREGION`（`build/build_html.py:126-127`） | DOM `.lbl.watername` | 12 / 700，`letter-spacing:.5px` | 湖 `#eaf9ff` / 河 `#d8f2ff` | 1px 边框 `rgba(150,228,255,.8)` / `rgba(118,205,255,.66)` | `rgba(16,104,152,.9)` / `rgba(12,74,130,.86)` | inline `z-index:1` | `state.waterNameOn`（`#lyWaterName`） | 开 |
| 山峰名 / 海拔 | 景点（`SPOTS`）+ `__ELEV` 高程网格 | DOM `.lbl.peakname` / `.lbl.peak` | 山名 12/700 · 海拔 10 | `#eaffd8` / `#ffd9ae` | 1px 边框 `rgba(150,220,140,.62)` / `rgba(255,200,140,.45)` | `rgba(6,26,14,.92)` / `rgba(26,16,6,.74)` | 山名 inline `z-index:6`；海拔无 inline z-index | 山名 `state.peakNameOn`（`#lyPeakName`）；**海拔不受该开关影响** | 开 |

### 1.3 彼此优先级（每帧占位框的推进顺序）

**结论：优先级 = 谁先占住「占位框」，谁先拿到位置。真实顺序是 地名(省/市) > 图钉标签 > 山名/海拔 > 水系名 ≈ 路名；DOM z-index 只影响绘制压盖，不影响谁能占位。**

| 序 | 阶段 | 代码位置 | 避让对象 |
| --- | --- | --- | --- |
| 1 | 边界 / 山名 / 海拔标签定位，产出 `isoBoxes` | `build/app.js:2242-2256` | — |
| 2 | 图钉标签占位（`isoBoxes` + 图钉遮挡圆） | `build/app.js:2314,2316-2341` | 山名、海拔、已占位图钉标签 |
| 3 | 地名注记占位（`drawPlaces`） | `build/app.js:796-849` | 图钉标签、山名（第 2 轮允许压住山名，山名让位） |
| 4 | 同屏重名消解（`dedupeLabels`） | `build/app.js:2379,2396-2446` | 不新增占位框，只 `display:none` |
| 5 | 水系名占位（`layoutWaterLabels`） | `build/app.js:996-1067` | 地名框、图钉标签框、山名框 |
| 6 | 路名占位（`drawRoadLabels`） | `build/app.js:872-928` | 地名框、图钉标签框、山名框 |

> 同一条框会被多个图层同时引用：`drawPlaces` 用 `placeStats.boxes`（`build/app.js:847`），水系与路名各自 `slice()` 一份（`build/app.js:1006`、`882`）。

---

## 2. 地名图层（省 / 市 / 县 / 镇）

**结论：地名是「底图骨架」，画在 Canvas 上、**不可点**；省/市有 13 个候选位且必须画出来（必要时让山名标签隐藏），县/镇只占原位、撞上就消失。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 资产 | `__PLACES`，`build/assets/places.json`，本区域 4666 条（省 9 / 市 48 / 县 359 / 镇 4250） | `build/build_html.py:124`；体量见调研 §2.7 |
| 记录结构 | `items:[lv,lon,lat,name,rank]` | 同上 |
| 样式表 | `PLACE_STYLE`（lv 1–4） | `build/app.js:723-728` |
| 字体栈 | `"PingFang SC","Microsoft YaHei","Hiragino Sans GB",system-ui,sans-serif` | `build/app.js:736`（CSS 站点字体见 `build/app.css:11`） |
| halo 描边 | `lineWidth:3` + `strokeText`，halo 色按 lv 从 `.92` 递减到 `.80` | `build/app.js:838-842` |
| 文本基线 | `textAlign:'center'`、`textBaseline:'alphabetic'` | `build/app.js:762-763` |
| 候选位（省/市） | `PLACE_OFFS` 13 个：原位 / 上 24 / 下 24 / 左 38 / 右 38 / 4 个斜向 ±28±20 / 上下 46 / 左右 64 | `build/app.js:742-744` |
| 候选位（县/镇） | `PLACE_OFFS0 = [[0,0]]` | `build/app.js:738`（选取逻辑 `build/app.js:801`） |
| 占位半宽 | `hw = textWidth/2 + st.pad`（pad 4/3/2/1） | `build/app.js:798-800` |
| 占位框 | `[x-hw, y-size-1, x+hw, y+3]` | `build/app.js:828` |
| 排序 | `lv` 升序 → `rank` 升序（省 > 市 > 县 > 镇） | `build/app.js:776` |
| 遮挡剔除 | 遮罩开且 `maskAt(u,v) > 0.5` ⇒ 圈外不标 | `build/app.js:770` |
| 视口剔除 | `s.z<1 && x∈(-60, w+60) && y∈(70, h+30)`（顶栏 56px 之下） | `build/app.js:772` |
| DPR | `min(devicePixelRatio, 2)` | `build/app.js:748` |
| 开关 | `state.placeLv` 0–4，面板 `#placeSeg` 5 段按钮「关/省/市/县/镇」 | `build/app.js:107,320`；`build/index_template.html:75-77` |
| 默认层级 | 2（市） | `build/app.js:107`；判据 `build/verify_layers.mjs:254` |

### 2.1 两轮落位算法

**结论：省/市用两轮落位 —— 第 1 轮谁都不碰；第 2 轮允许压住山名标签（山名让位），但仍不允许压住图钉标签；县/镇只走第 1 轮。**

| 轮次 | 适用 | 避让集合 | 结果 | 代码 |
| --- | --- | --- | --- | --- |
| 第 1 轮 | 省/市/县/镇 | 图钉标签框 + 山名标签框（`peakB`） | 命中则换下一个候选位 | `build/app.js:810-817` |
| 第 2 轮 | 仅 `lv<=2` | 只避让图钉标签框 | 落位并把重叠的山名标签 `display:none`（山名让位） | `build/app.js:818-836` |
| 放弃 | 全部候选位都冲突 | — | 该条地名不画（不计入 `placeStats.drawn`） | `build/app.js:827` |

> 设计意图见 `build/app.js:784-786`：省/市是骨架，山名是可关的装饰层，撞上就让山名让位。

---

## 3. 路名图层

**结论：路名是纯 Canvas 文本层，**只有原位一个候选**（不像地名有 13 个偏移），撞上就整条不画；公路网关掉时路名一并消失。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 资产 | `__ROADLABELS`，`build/assets/road_labels.json`（491 条） | `build/build_html.py:125` |
| 记录结构 | `items:[clsIdx,lon,lat,text]`，`meta.classes=[motorway,trunk,primary,secondary]` | 同上 |
| 样式表 | `ROADLABEL_STYLE` | `build/app.js:863-868` |
| halo 线宽 | `ROADLABEL_HALO_W = 3.8` | `build/app.js:869` |
| 字体栈 | 同地名 | `build/app.js:870` |
| 总开关 | `!state.roadOn \|\| !state.roadNameOn` ⇒ 直接返回 | `build/app.js:877` |
| 等级联动 | 该等级此刻不画（`roadFadeNow[cls] < 0.5`）⇒ 路名也不标 | `build/app.js:897` |
| 遮挡剔除 | 遮罩开且圈外 ⇒ 不标 | `build/app.js:898` |
| 视口剔除 | `x∈(-40,w+40)`、`y∈(70,h+20)` | `build/app.js:900` |
| 占位半宽 | `textWidth/2 + 4` | `build/app.js:909` |
| 冲突判定 | 与地名框 / 图钉标签框 / 山名框相交 ⇒ `continue`（不画） | `build/app.js:912-917` |
| 绘制顺序 | `strokeText`（halo）→ `fillText`（字色） | `build/app.js:920-924` |
| 硬判据 | 路名不得与地名重叠；5 小时范围外不画 | `build/verify_roadlabels.mjs:138,147` |

---

## 4. 水系名图层（湖 / 河）

**结论：水系名是 DOM 标签，与山名同级；用 rank 做缩放分级（远景只放 rank0 地标），且 5 小时遮罩对**全部** rank 生效 —— 锚点在圈外时改用圈内的「代表点」重投影。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 资产 | `__WATERLABELS`（465 条，kind 0=湖 / 1=河）+ `__WATERREGION`（19 条圈内代表点） | `build/build_html.py:126-127` |
| DOM 结构 | `<div class="lbl watername lake\|river">` + 内联 SVG `WATER_ICON_SVG`（水滴）+ 文本节点 | `build/app.js:978-991`；图标常量 `build/app.js:974` |
| 图标尺寸 | `.wicon` 11×11 px，`margin-right:4px` | `build/app.css:222` |
| rank 默认 | 2（注意：`rank=0` 是地标级，不能用 `it[4] \|\| 2` 会被降级） | `build/app.js:944` |
| 缩放分级 | `waterRankLimit(dist)`：`>620→0`；`>260→1`；否则 2 | `build/app.js:963-967` |
| 排序 | `rank` 升序（rank0 先占位） | `build/app.js:1041` |
| 遮罩处理 | 锚点圈外 ⇒ 查代表点；无代表点或代表点仍圈外 ⇒ 整条隐藏（rank0 不豁免） | `build/app.js:1026-1033` |
| 落位 | 唯一候选：文字底边压在锚点上方（`top = py-hh-2`，`bot = py+4`） | `build/app.js:1052-1053` |
| 占位半宽 | `_w/2 + 3` | `build/app.js:1050` |
| 冲突判定 | 与地名框 / 图钉标签框 / 山名框相交 ⇒ `hideLabel` | `build/app.js:1054-1059` |
| z-index | inline `1` | `build/app.js:986` |
| 指针 | `pointer-events:none`（纯装饰，不参与交互） | `build/app.css:154,217` |
| 开关 | `state.waterNameOn` / `#lyWaterName` | `build/app.js:1069-1073`；`build/index_template.html:81` |
| 判据 | 湖 ≥ 20、河流 ≥ 25；遮罩开则圈外无水系名、关则出现 | `build/_probe_water_topdown.mjs:107-108`；`build/_probe_r89.mjs:174,182` |

> ⚠️ 源码注释矛盾：`build/app.js:986` 注「z-index=1 低于图钉标签，**高于山峰名**」，但山名 z-index 是 6（`build/app.js:1210`），实际 1 < 6 ⇒ 水系名**低于**山名。以 `build/app.js:1210` 的注释为准。

---

## 5. 山峰名与海拔图层

**结论：山名与海拔是**两套独立标签**，`state.peakNameOn` 只管山名；山名判据是「显示名以山/峰/岭等结尾」，海拔标签要避开山系 14 km 且最多 8 条。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 山名判据 | `MOUNTAIN_SUFFIX = /[山峰岭岗崖尖嶂崮岫]$/`，作用于 `shortName`（= `cleanName` 结果） | `build/app.js:1226,1228` |
| 局部极大值门槛 | `≥ 700 m`，且 `u,v ∈ [0.05, 0.95]`，圈外不标 | `build/app.js:1329-1332` |
| 山系取点半径 | `R = 9 / (EARTH_CIRC/360) ≈ 0.081°`（9 km）内取最高点 | `build/app.js:1338` |
| 兜底 | 9 km 内无独立峰 ⇒ 标在景区自身坐标 | `build/app.js:1352-1354` |
| 海拔标签避让 | `R2 = 14 / (EARTH_CIRC/360)`（14 km）内已有山系 ⇒ 不标海拔 | `build/app.js:1359,1363-1367` |
| 海拔条数上限 | 8 | `build/app.js:1362` |
| DOM 结构 | 山名 `<div class="lbl peakname">` + `MOUNTAIN_ICON_SVG`（圆角三角山形 + 白色雪线）；海拔 `<div class="lbl peak">` + `ELEV_ICON_SVG`（纯色圆角三角） | `build/app.js:1194-1218`；常量 `build/app.js:1186,1190` |
| 图标尺寸 | `.micon` 13×13；`.lbl.peak .micon` 9×9 | `build/app.css:224-225` |
| 山名 z-index | inline `6`（高于水系名 1 / 边缘名 4，低于图钉标签 100+） | `build/app.js:1210` |
| 占位半宽 | `isoHalfWidth(l)`：实测文字宽 `max(12, w/2+2)`；取不到时回退 山名 46 / 其他 34 | `build/app.js:384-388` |
| 占位框 | `[sx-hw, sy-28, sx+hw, sy-4]` | `build/app.js:2254` |
| 占位性质 | 山名 = **软占位**（第 2 轮可被省/市注记压住并隐藏） | `build/app.js:784,831-835` |
| 指针 | 山名 `pointer-events:auto` 且显式把 `pointerdown` 转发给画布；海拔 `none` | `build/app.css:154,208`；`build/app.js:1211-1216` |
| 悬停提层兜底 | JS 几何判定打 `.pkhover`（`z-index:999!important`），因山名基础层级 6 低于图钉标签 | `build/app.js:1383-1412`；`build/app.css:211,213` |
| 开关 | `state.peakNameOn` / `#lyPeakName`；**不影响海拔标签** | `build/app.js:1075-1079`；判据 `build/_probe_r91.mjs:168-170` |
| 关闭后行为 | `tick()` 中 `l.kind==='peakname' && !state.peakNameOn` ⇒ `vis=false` 并 `hideLabel` | `build/app.js:2249,2255` |

> **已知缺陷（写进 skill 的坑）**：山名基础层级 6 < 图钉标签 100–500 ⇒ 常态收不到 CSS `:hover`，靠 `.pkhover` 几何兜底强制置顶（`build/_probe_r92.mjs:166`）。新项目直接给山名 ≥100 即可。

---

## 6. 景区名称标签（DOM 标签层核心）

**结论：图钉标签是「一标签一景点」：DOM 结构 = 等级徽标 + 名称 span；是否显示名称由 `NAME_GATE` 决定，是否显示图钉由 `LV_GATE` 决定；落位失败就**隐藏**而不是叠放。**

### 6.1 DOM 结构与生命周期

| 阶段 | 动作 | 代码 |
| --- | --- | --- |
| 构建（一次性） | `buildLabels()` 为每个 pin 建 `<div class="lbl">`，内含可选 `<i class="lv lvN">` + `<span class="nm">`（文本 = `cleanName(spot)`） | `build/app.js:1559-1572` |
| 构建 | `buildPeakLabels()` 建山名 / 海拔标签；`buildWaterLabels()` 建水系标签 | `build/app.js:2505-2506` |
| 每帧 | `tick()` 内：iso 标签定位 → 图钉可见性/闸门 → 标签 class + z-index → 标签落位 → `drawPlaces` → `dedupeLabels` → `layoutWaterLabels` → `drawRoadLabels` → `renderer.render` | `build/app.js:2242-2382` |
| 每帧刷新 | 尺寸用 `offsetWidth/offsetHeight` 实测；class 变化时置 `_dirty` 重测 | `build/app.js:2309-2312`；`build/app.js:2206-2210` |
| 静止吸附 | 相机不动时坐标取整（文字最锐利），运动时用小数像素 | `build/app.js:2212-2214`；`isCamMoving` `build/app.js:2199-2204` |
| 指针转发 | 标签 `pointerdown` → `onCanvasPointerDown(e)`（左键 / 右键都转，中键不参与） | `build/app.js:1579-1588` |
| 点击判定 | 拖动位移 `< 6 px` 且起点在标签上 ⇒ 选中该景点 | `build/app.js:1734-1735`；`dragStartLabel` `build/app.js:1680,1586` |
| 标签底色 | `.lbl` 基础：`font-size:12px`、`padding:2px 8px`、`border-radius:20px`、`background:rgba(9,20,32,.74)`、`border:1px solid rgba(255,255,255,.2)`、`color:#e8f1f8`、`text-shadow:0 1px 3px rgba(0,0,0,.85)` | `build/app.css:141-145` |

### 6.2 z-index 序 `LV_Z`

| 等级序 | 等级 | `LV_Z` | 说明 |
| --- | --- | --- | --- |
| 0 | 5A | 500 | 最高 |
| 1 | 4A | 400 | |
| 2 | 3A | 300 | |
| 3 | 2A | 200 | |
| 4 | 1A | 150 | |
| 5 | 未评级 | 100 | 最低 |
| — | 选中态 | 900 | inline 覆盖，`build/app.js:2305` |
| — | 悬停 | 999!important | CSS 覆盖 inline，`build/app.css:157,211` |
| — | 水系名 | 1 | `build/app.js:986` |
| — | 山名 | 6 | `build/app.js:1210` |
| — | 边缘名 `.lbl.edge` | 4 | `build/app.css:229`（本版**未创建**任何 edge 标签，见 §12） |

> `LV_Z` 常量：`build/app.js:2269`。`lvRank` 映射：`5A=0,4A=1,3A=2,2A=3,1A=4,无=5`（`build/app.js:2267`）。

### 6.3 标签状态 class

| class | 触发条件 | 效果 | 来源 |
| --- | --- | --- | --- |
| `.act` | `p.spot.id === state.active` | 12.5px/700、字 `#1a1005`、底 `rgba(244,162,97,.95)`、描边 `#ffd9ae`、`box-shadow:0 0 16px rgba(244,162,97,.75)` | `build/app.css:167-168`；写入 `build/app.js:2302` |
| `.tiny` | 非选中且 `dist > 300` | 11px、`padding:1px 6px`、`opacity:.85` | `build/app.css:158`；写入 `build/app.js:2303` |
| `.lvlonly` | 名称被 `NAME_GATE` 拦下**且**该景点有等级徽标 | 常态隐藏 `.nm` 只留等级徽标；`:hover` 时 `.nm` 重新显示并放大到 12px | `build/app.css:160-166`；写入 `build/app.js:2304` |
| （无 class） | 名称被拦下**且**无等级徽标 | `p.hideLbl = true` ⇒ 标签整体 `display:none` | `build/app.js:2306-2307` |
| opacity | 选中 1 / 未选中 0.92 | | `build/app.js:2339` |

### 6.4 避让算法

**结论：每个图钉标签有 4 个候选方位（上 14 / 下 14 / 右 12 / 左 12 px），依次试探；碰撞盒 = 山名框 ∪ 图钉遮挡圆方框 ∪ 已放置标签框，统一外扩 `LBL_GAP = 2` px；四个候选全被占 ⇒ **隐藏标签**，不做叠放。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 候选方位 | `up` / `down` / `right` / `left`，顺序固定 | `build/app.js:2319-2324` |
| 上下偏移 | 14 px（`up`: `y-14-lh → y-14`；`down`: `y+14 → y+14+lh`） | 同上 |
| 左右偏移 | 12 px（`right`: `x+12 → x+12+lw`；`left`: `x-12-lw → x-12`） | 同上 |
| `LBL_GAP` | 2 px | `build/app.js:2315` |
| 初始碰撞集 | `isoBoxes`（山名/海拔框）∪ 图钉遮挡圆的外接方框 | `build/app.js:2314` |
| 碰撞判据 | `b[3]+GAP > o[1] && b[1]-GAP < o[3] && b[4]+GAP > o[2] && b[2]-GAP < o[0]` | `build/app.js:2331` |
| 标签尺寸 | `offsetWidth/offsetHeight` 实测 | `build/app.js:2311` |
| 放置 | 命中候选即 `placeLabelMode(el, x, y, mode)`，并把该框 push 进 `boxes` | `build/app.js:2336-2340` |
| 全占 | `hideLabel(el)`，`p.lbox=null`，**不叠放** | `build/app.js:2335` |
| 硬判据 | 地名零重叠 `overlap === 0`；路名不与地名重叠 | `build/verify_layers.mjs:309`；`build/verify_roadlabels.mjs:138` |

### 6.5 重叠时的取舍优先级链

**结论：图钉标签按「当前站 > 5A > 4A > 3A > 2A > 1A > 未评级 > 车程分档(A→D) > 车程近」排序后依次占位；先到先得，后来者让位。**

| 序 | 键 | 判据 | 来源 |
| --- | --- | --- | --- |
| 1 | 当前站 | `a.spot.id === state.active` 排最前 | `build/app.js:2272` |
| 2 | 景区等级 | `lvRank`：5A 0 / 4A 1 / 3A 2 / 2A 3 / 1A 4 / 未评级 5 | `build/app.js:2267,2273` |
| 3 | 车程分档 | `tierRank`：A 0 / B 1 / C 2 / D 3 / 其他 9 | `build/app.js:2270,2274` |
| 4 | 车程近 | `a.spot.driveMin - b.spot.driveMin` | `build/app.js:2275` |

> 注意：1A 与未评级在**排序链**里是两级（4 > 5），但共用同一组闸门值（`LV_GATE[4]=LV_GATE[5]=420`，`NAME_GATE[4]=NAME_GATE[5]=210`）；`LV_Z` 也不同（150 vs 100）。

### 6.6 同屏重名消解 `dedupeLabels`

**结论：重名消解只「隐藏」不「回收占位框」，因此不影响地名数量；优先级是山名标签 > 图钉标签。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 常量 | `DUP_PX=60`、`DUP_M_SAME=8000`、`DUP_M_NEAR=2500`、`DUP_M_SUB=2000` | `build/app.js:2394` |
| 执行时机 | `drawPlaces()` 之后（山名让位省/市的结果已确定） | `build/app.js:2379,2392` |
| 完全同名 | 地理距离 ≤ 8 km ⇒ 判重；> 2.5 km 时还需屏幕横纵都 ≤ 60 px | `build/app.js:2425-2431` |
| 互为子串 | 屏幕横纵都 ≤ 60 px **且** ≤ 2 km | `build/app.js:2432-2436` |
| 优先级 | 山名标签（rank 0）先于图钉标签（rank 1） | `build/app.js:2403,2411,2413` |
| 处理 | 只 `el.style.display='none'`，**不回收占位框** | `build/app.js:2439,2393` |
| 实测基线 | r92 前全景「完全重名」可见标签 62 组；r92 后同屏重叠重名组 = 0 | `build/app.js:2385`；`build/_probe_r92.mjs:97` |

> ⚠️ **单位矛盾（真实缺陷）**：`build/app.js:2394` 注释写「worldOfUV 的单位是米」，但 `MW/MH` 是 **km**（`build/app.js:32-33`）。新项目必须先定死单位再定阈值，否则 8000 这个数会差 1000 倍。

---

## 7. 等级闸门 `LV_GATE` 与名称闸门 `NAME_GATE`

**结论：两个闸门都是「镜头距离 dist（km）上限」，数组下标 = 等级序；`LV_GATE` 管图钉出不出现，`NAME_GATE` 管名称显不显示 —— 勾选与「推近才显名」是两件独立的事。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| `LV_GATE` | `[1e9, 1e9, 900, 620, 420, 420]` | `build/app.js:2268` |
| `NAME_GATE` | `[380, 380, 300, 250, 210, 210]` | `build/app.js:2298` |
| 下标序 | `[5A, 4A, 3A, 2A, 1A, 无等级]` | `lvRank` `build/app.js:2267` |
| 语义 | 元素「出现的最大镜头距离 dist（km）」 | 注释 `build/app.js:2262,2296-2297` |
| 图钉判定 | `dist > LV_GATE[lvRank]` ⇒ `hide()`（图钉与标签一起隐藏） | `build/app.js:2278` |
| 名称判定 | `nameOn = act \|\| dist <= NAME_GATE[lvRank]`；不满足且有等级 ⇒ `.lvlonly`；不满足且无等级 ⇒ 整个标签隐藏 | `build/app.js:2301,2304-2307` |
| 与勾选的关系 | `state.lvFilter` 只影响「是否勾选这一档」，**不改** `LV_GATE`/`NAME_GATE` | 注释 `build/app.js:1468`；`build/app.js:1467-1475` |

### 7.1 各等级的显隐阈值表

| 等级 | 图钉出现上限 `LV_GATE`（km） | 名称出现上限 `NAME_GATE`（km） | 远处表现 |
| --- | --- | --- | --- |
| 5A | 1e9（永远） | 380 | 远处只有 5A 图钉 + 徽标 |
| 4A | 1e9（永远） | 380 | 同上 |
| 3A | 900 | 300 | 900 km 外不出现 |
| 2A | 620 | 250 | |
| 1A | 420 | 210 | |
| 未评级 | 420 | 210 | |

### 7.2 「推近后低等级景区陆续补出来」的预期行为

**结论：推近镜头 = `dist` 变小 ⇒ 闸门逐级放开；同时图钉在屏幕上散开、遮挡圆不再重叠 ⇒ 被挡住的低等级景区会**陆续补出来**，这是设计预期而不是 bug。**

| 机制 | 触发 | 效果 | 来源 |
| --- | --- | --- | --- |
| 闸门放开 | `dist` 降到 `LV_GATE[lvRank]` 以下 | 该等级的图钉开始出现 | `build/app.js:2278` |
| 名称放开 | `dist` 降到 `NAME_GATE[lvRank]` 以下 | 标签从「只有徽标」变成「徽标 + 名称」 | `build/app.js:2301-2304` |
| 遮挡解除 | 屏幕间距变大，遮挡圆不再相交 | 被整根隐藏的图钉重新出现 | `build/app.js:2288-2291`；注释 `build/app.js:2264` |
| 标签散开 | 四向候选位有空间 | 原本「四向全占 ⇒ 隐藏」的标签重新落位 | `build/app.js:2319-2335` |
| 实测判据 | 缩放闸门保留 | `_probe_r91.mjs:134`；`verify_layers.mjs:112-123`（公路 LOD 同类闸门） | |

---

## 8. 图钉遮挡与避让

**结论：图钉之间用「屏幕圆」做遮挡判定 —— 半径由图钉头球在屏幕上的**投影宽度**反推，圆心距 < (r1+r2)×1.1 时，后来者**整根隐藏**（图钉 + 标签 + 光环全灭）。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 头球半径系数 | `hr = 0.30 × (lv ? lv.head : 1)` | `build/app.js:2285`（`lv.head` 见 §9 等级表） |
| 半径公式 | `r = min(40, max(4, |s2.x - s.x|))`，其中 `s2 = screenOf({x: wp.x + hr, ...})` | `build/app.js:2286-2287` |
| 半径含义 | 把「世界 x 方向偏移 hr」投到屏幕，用其像素宽近似图钉头的屏幕半径 | 同上 |
| 夹取范围 | 下限 4 px（远处不误杀），上限 40 px（近景不无限膨胀） | 同上 |
| 遮挡判据 | `dx² + dy² < rr²`，其中 `rr = (r + o[2]) × 1.1`（1.1 = 安全边距） | `build/app.js:2289-2290` |
| 命中处理 | `return hide()` —— **整根隐藏**：图钉 `visible=false`、标签隐藏、`p.screen.vis=false`、`p.lbox=null` | `build/app.js:2277,2290` |
| 占位框 | `pinBoxes.push([s.x, s.y, r])`；进入标签避让时转成外接方框 `[x-r, y-r, x+r, y+r]` | `build/app.js:2292,2314` |
| 顺序 | 按 §6.5 优先级链排序后依次判定 ⇒ 高等级先占圆，低等级被挤掉 | `build/app.js:2271-2276` |
| 视口剔除 | `s.z<1 && x∈(-80,w+80) && y∈(-40,h+40)` | `build/app.js:2282` |
| 悬浮高度 | `hz = wp.z + tier.height × (dist/150)` | `build/app.js:2280`；图钉整体缩放 `s = dist/150`（`build/app.js:1619`） |

---

## 9. UI 布局规范

**结论：全站只有**深色**主题、单页无路由；布局由 7 个绝对定位区块组成 —— 顶栏（z30）、侧栏（z25）、图层面板（z24）、详情面板（z26）、导览条（z26）、加载层（z60）、关于层（z70）。**

### 9.1 顶栏 `#topbar`

**结论：顶栏高 56 px、`z-index:30`、左右全宽、背景为自上而下的透明渐变；内部元素各自 `pointer-events:auto`。**

| 元素 | id / class | 文案 | 位置 | 行为 |
| --- | --- | --- | --- | --- |
| 品牌 | `.brand` | `<b>上海周边 · 3D 旅行地图</b>` + `<span id="stat">` | 最左 | `#stat` 运行时写入 `${SPOTS.length} 景点 · ${城市数} 城市 · 5 小时范围`（`build/app.js:2516`） |
| 分隔线 | `.sep` ×3 | — | — | `build/app.css:39` |
| 缩放 | `#zoomBtn` `.tbtn` | 初始「缩放 1×」，运行时「缩放 N×」 | — | 点击逐级放大；Ctrl/Shift+点击逐级缩小；`ZOOM_STEPS=[0.5,1,1.5,2,3,5,8]`，`dist = clamp(ZOOM_REF/target, 26, 1700)`（`build/app.js:2033-2041`） |
| 全景 | `#viewAll` `.tbtn` | 「全景」 | — | `panoramaView()` + `clearTopLock()` + `bearing=-0.35`（`build/app.js:2063-2069`） |
| 市区 | `#viewSH` `.tbtn` | 「上海市区」 | — | 硬编码 `lon 121.47, lat 31.23, dist 78, pitch 1.02` + `clearTopLock()`（`build/app.js:2070-2074`）——**换区域必须改文案与坐标** |
| 俯视 | `#topBtn` `.tbtn` | 「⤓ 俯视」⇄「⤒ 恢复视角」 | — | `setTopDown(!topLocked())`；文案由 `syncTopBtn()` 切换（`build/app.js:1638-1646,2075-2076`） |
| 范围 | `#isoBtn` `.tbtn` | 「◍ 5h 范围」 | — | 切换 `state.maskOn` / `uni.uMaskOn`（`build/app.js:2051-2058`） |
| 公路网 | `#roadBtn` `.tbtn` | 「🛣 公路网」 | — | 切换 `state.roadOn`，class `.on` 表示开（`build/app.js:2125-2129`） |
| 底图分段 | `#baseSeg` `.seg.topseg` | 「🗺 地图」/「🛰 卫星」 | — | `data-mode="map\|sat"`；`setBaseMode()`（`build/app.js:2136-2139`；`build/index_template.html:26-28`） |
| 地形夸张 | `#vex` range + `#vexv` | 「地形夸张」/「24.0×」 | — | `min 1 max 60 step 0.5 value 24`（`build/index_template.html:29`） |
| 日照 | `#sunaz` range | 「日照」 | — | `min 0 max 360 step 1 value 315`（`build/index_template.html:30`） |
| 计数 | `#cnt` `.pill` | 「0 站」 | — | 筛选后 `${arr.length} 站`（`build/app.js:1849`） |
| 来源说明 | `#aboutBtn` `.tbtn` | 「来源说明」 | 最右 | 打开 `#about` 覆盖层（`build/index_template.html:140-143`） |

### 9.2 图层面板 `#legend`

**结论：图层面板在 `#legend`，`z-index:24`，`font-size:11px`，`max-width:280px`，可折叠；**定位是 `left:340px`（贴在 326 px 侧栏右侧）而不是屏幕右缘** —— 屏幕右缘是详情面板。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 定位 | `left:340px; bottom:66px` | `build/app.css:174` |
| 折叠态定位 | `#sidebar.collapsed ~ #legend { left:14px }` | `build/app.css:177` |
| 层级 | `z-index:24`（低于侧栏 25 / 详情 26 / 顶栏 30） | `build/app.css:175` |
| 尺寸 | `max-width:280px; max-height:calc(100% - 160px); overflow-y:auto` | `build/app.css:176` |
| 头部 | `#lgHead` > `<h5>图层</h5>` + `#lgBtns` > `#lgFold`（`.fold-btn`，▴/▾）+ `#lgAll`（「全部显示」） | `build/index_template.html:69-72` |
| 折叠行为 | `.collapsed` ⇒ 只保留 `#lgHead`，其余子元素 `display:none`；`#lgFold` 文案 ▴⇄▾ | `build/app.css:193-194`；`build/app.js:2167-2170` |
| 公路网分级 | `#roadCls` 由 JS 生成 4 个 `.ly-row`，含 `input[data-cls]` + `.lg-bar` + 名称 + `.ly-n`「N 段」；末尾追加「默认只画高速；放大后依次显示国道 / 省道 / 县道」 | `build/app.js:1165-1181` |
| 地名分级 | `.ly-row` + `#placeSeg`（`.seg`）：「关 / 省 / 市 / 县 / 镇」5 段，`data-lv=0..4` | `build/index_template.html:74-78` |
| 底图开关 | `#lyBase` checkbox，默认 checked；文案「底图影像（关掉后只剩地形设色 + 公路网 + 地名）」 | `build/index_template.html:79` |
| 路名开关 | `#lyRoadName` checkbox，默认 checked | `build/index_template.html:80` |
| 水系开关 | `#lyWaterName` checkbox，默认 checked | `build/index_template.html:81` |
| 山名开关 | `#lyPeakName` checkbox，默认 checked | `build/index_template.html:82` |
| 图钉层级图例 | 4 行 `.lg-row` + `.lg-bar`：近程 ≤1.5h（图钉最高）/ 中程 1.5–3h / 远程 3–4.5h / 极限 4.5h+（图钉最矮） | `build/index_template.html:83-87` |
| 景区等级图例 | `#lvLegend`，JS 生成 `.lg-row.lvrow[data-lv]`：勾选框 `input.lvchk[data-lv]` + 徽标 + 「N 级景区 · N 处」（5A 额外「· 双环」）+ 未评级行 | `build/app.js:1442-1453`；`build/index_template.html:88-89` |
| 海拔分档设色 | `<h5>海拔分档设色（米）</h5>` + `.lg-bands`（8 个 `<i>`，色 `#4f8547 #8bb963 #d1ce6b #eebd58 #de914d #ba6542 #8a4a3e #efece9`）+ `.lg-scale`（0/50/150/300/500/800/1100/1400+） | `build/index_template.html:90-95` |
| 海拔着色滑杆 | `#tint` range（0–1 step 0.05 value 0.8）+ `#tintv`「80%」 | `build/index_template.html:96` |
| 等高线说明 | `.lg-row`「等高线 100 m · 粗线 500 m」 | `build/index_template.html:97` |
| 范围说明 | `.lg-row`「超出 5 小时范围 = 画布背景色（与画布同色，无边界 · 按设区市行政区划）」 | `build/index_template.html:98` |
| 操作说明 | `.hint`（操作 / 景区标签 / 快捷键 / 俯视模式四段） | `build/index_template.html:99-105` |
| 勾选主色 | 公路 / 图层 `#f4a261`（`build/app.css:270`）；等级勾选 `#7cc35a`（`build/app.css:197`） | — |

> **「全部显示」行为**（`build/app.js:2172-2191`）：公路 4 级全勾 + `setPlaceLv(4)` + 底图开 + 路名开 + 等级全开 + `setRoad(true)` + `listLimit` 重置 150 + `applyFilters()`。

### 9.3 侧栏景点列表 `#sidebar`

**结论：侧栏在左，宽 326 px，`top:56px`，可收起（`translateX(-100%)`）；列表**分片加载**，首屏 150 条、滚到底再 +150。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 定位 / 尺寸 | `left:0; top:56px; bottom:0; width:326px; z-index:25` | `build/app.css:47-49` |
| 收起 | `.collapsed` ⇒ `transform:translateX(-100%)`，过渡 `.32s cubic-bezier(.4,0,.2,1)` | `build/app.css:50` |
| 收起按钮 | `#sideToggle` `.fold-btn`，`left:338px; top:66px; z-index:27`；收起态 `left:12px` | `build/app.css:232-234`；`build/index_template.html:64` |
| 头部 | `.sb-head` > `.sb-title`（「景点清单」+ `.pill`「按车程排序」）+ `.sb-sub`「上海出发 · 单程 5 小时自驾半径」 | `build/index_template.html:37-39` |
| 搜索框 | `#q`，placeholder「搜索景点 / 城市 / 标签…」 | `build/index_template.html:41` |
| 排序下拉 | `#sort`，`drive`（按车程）/ `tier`（按层级）/ `city`（按城市） | `build/index_template.html:42-46` |
| 车程档 chip | `.chips` 内 4 个 `.chip[data-tier=A\|B\|C\|D]`，各带 `<i>` 色点 | `build/index_template.html:50-53` |
| 等级 chip | `.chips.lvchips` 内 5 个 `.chip.lvchip[data-lv=5A\|4A\|3A\|2A\|无]` | `build/index_template.html:56-60` |
| 列表容器 | `#list`（`flex:1; overflow-y:auto`），滚动条宽 7 px | `build/app.css:73-75` |
| 分组头 | `.grp`（`text-transform:uppercase`），内容 = `TIERS[s.tier].name` | `build/app.js:1822-1828`；`build/app.css:76` |
| 条目 | `.item`（选中加 `.on`）= `.dot`（档位色点）+ `.nm`（`<b>` 徽标+名称 / `<span>` 城市·标签）+ `.dr`（`XhYYm` + `Nkm`） | `build/app.js:1829-1836`；`build/app.css:77-87` |
| 分片 | `state.listLimit = 150`，滚动到底（阈值 −240 px）再 +150；筛选/排序/搜索变更时重置 150 | `build/app.js:114,2098-2104,2095-2096` |
| 距离文本 | `driveText(min)` → `XhYYm`；`kmText(min) = round(min×1.45)` | `build/app.js:1800-1804` |
| 三处状态同步 | 侧栏 chip / 图例等级行 / 图层勾选框共用 `state.lvFilter`，由 `syncLvChips()` 同步 | `build/app.js:1477-1481`；判据 `build/_probe_r91.mjs:106` |

### 9.4 详情面板 `#detail`

**结论：详情面板在**右侧** `right:14px`，宽 352 px，`z-index:26`，内容由 `renderDetail(s)` 整体 `innerHTML` 重建。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 定位 / 尺寸 | `top:66px; right:14px; width:352px; max-height:calc(100% - 86px); overflow-y:auto` | `build/app.css:90-92` |
| 隐藏态 | `.hidden` ⇒ `opacity:0; transform:translateX(18px); pointer-events:none` | `build/app.css:93` |
| 背景 / 阴影 | `var(--panel2)` + `backdrop-filter:blur(16px)` + `var(--shadow)` | `build/app.css:91-92` |
| 关闭按钮 | `.fold-btn.d-close#closeDetail`「✕」，`position:absolute; top:9px; right:9px` | `build/app.js:1929`；`build/app.css:103` |
| 照片区 | `.d-photo`（`aspect-ratio:3/2`）> `img` + `.d-cap`（渐变遮罩 + 来源链接） | `build/app.js:1914-1916`；`build/app.css:104-108` |
| 无照片占位卡 | `.d-nophoto`（`--tc` = 档位色）> `.d-np-lv` / `.d-np-name` / `.d-np-meta` / `.d-np-note` | `build/app.js:1917-1922`；`build/app.css:110-115` |
| 标题区 | `.d-body` > `.d-hd` > `h2`（全名 `s.name`）+ `.d-en`（英文名）+ `.d-badge`（档位徽标，内联色） | `build/app.js:1932-1938`；`build/app.css:125-128` |
| 元信息行 | `.d-meta` 内若干 `<span>`：📍城市+经纬度 / 🚗车程+公里 / 海拔（`ELEV_ICON_SVG`）/ 🏷tag / 🏞等级·area / ⚠`lvConf==='low'` 提示 | `build/app.js:1939-1945`；`build/app.css:129-130,227` |
| 携程外链 | `.d-links` > `a.d-link`，文案「🧭 携程旅行 · 攻略·景点 ↗」，内联样式（CSS **无** `.d-link` 规则） | `build/app.js:1946-1947` |
| 正文段 | `.d-sec`（主要看点 `s.spot`）、`.d-sec.tips`（`s.tips`，标题色 `#57c7b5`）、`.d-sec`（周边还有） | `build/app.js:1948-1950`；`build/app.css:131-135` |
| 周边推荐 | `.d-nears` > `button.d-near[data-id]`（`.nm` 徽标+名称 / `.km` 城市·距离），直线距离最近 5 处、过滤同名近邻 | `build/app.js:1923-1927,1875-1889`；`build/app.css:117-123` |
| 操作条 | `.d-acts` > 3 个 `.tbtn`：`data-act="prev\|focus\|next"` | `build/app.js:1951-1955`；`build/app.css:136-137` |
| 版权行 | `.d-src`（虚线上边框） | `build/app.js:1956`；`build/app.css:138` |
| 深链 | 选中时 `history.replaceState(null,'','#'+id)`；启动读 `location.hash` | `build/app.js:1978,2518` |

### 9.5 导览条 `#tourbar` 与其他覆盖层

**结论：导览条在底部居中（`left:50%` + `translateX(-50%)`，`bottom:16px`，`z-index:26`）；加载层 z60、关于层 z70 覆盖全屏。**

| 元素 | id / class | 内容 | 来源 |
| --- | --- | --- | --- |
| 导览条 | `#tourbar` | 4 控件 + 进度条 | `build/app.css:235-237`；`build/index_template.html:108-115` |
| 上一站 | `#prevBtn` `.tbtn` | 「◀」 | `build/index_template.html:109` |
| 播放 | `#playBtn` `.tbtn.primary` | 「▶ 导览」 | `build/index_template.html:110` |
| 下一站 | `#nextBtn` `.tbtn` | 「⏭」 | `build/index_template.html:111` |
| 速度 | `#speedBtn` `.tbtn` | 「导览 1×」，循环 1×→2×→0.5× | `build/index_template.html:112`；`build/app.js:2028-2032` |
| 进度文本 | `#tourNow` | 「共 N 站」 | `build/index_template.html:113` |
| 进度条 | `#prog` > `i` | 宽 170 px，渐变 `#2a9d8f→#f4a261` | `build/index_template.html:114`；`build/app.css:239-240` |
| 加载层 | `#loading` | `.spin` + 「正在生成 3D 地形与实拍照片…」；`.hide` 过渡 `.5s` | `build/index_template.html:117`；`build/app.css:243-249` |
| 关于层 | `#about` | 内联样式定位 `inset:0; z-index:70` | `build/index_template.html:119-132` |

### 9.6 窄屏 / 移动端适配

**结论：全站只有**一条** media query（`max-width:980px`），只缩窄三块面板宽度；**没有任何**触屏手势 UI 适配（双指缩放之外），也没有真机触控验收记录。**

| 断点 | 变化 | 来源 |
| --- | --- | --- |
| `max-width:980px` | `#sidebar` 宽 326→280 px；`#sideToggle` `left:338`→`292` px；`#detail` 宽 352→300 px；`#legend` `max-width` 280→220 px、`left:340`→`294` px；`#sidebar.collapsed ~ #legend` 仍回 `left:14px` | `build/app.css:250-254` |
| 视口元信息 | `width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no`（禁用浏览器缩放） | `build/index_template.html:5` |
| 触屏 | 仅 `canvas#gl` 有 `touch-action:none`；双指缩放见 §10.3 | `build/app.css:16`；`build/app.js:1767-1779` |
| 断点缺失 | 980 px 以下无进一步规则；未找到任何 `matchMedia` / 移动端专用分支 | 全文件检索无匹配 |

---

## 10. 交互手势规范

**结论：左键拖 = 平移（**不改 bearing**），右键 / Ctrl+左键拖 = 改 bearing（俯视锁定时只改 bearing、不改 pitch）；滚轮与双指都是**指数缩放**，夹取 `[26, 1700]` km。**

### 10.1 指针手势

| 手势 | 判定 | 行为 | 来源 |
| --- | --- | --- | --- |
| 左键拖 | `e.button !== 2 && !e.ctrlKey` ⇒ `dragMode=0` | **平移**：`bearing` 不变 | `build/app.js:1686,1703-1718` |
| 右键 / Ctrl+左键拖 | `e.button === 2 \|\| e.ctrlKey` ⇒ `dragMode=1` | 改 `bearing`（+ 上下调 `pitch`） | `build/app.js:1686,1699-1702` |
| 中键 | `e.button === 1` | 不参与地图交互（标签层显式 return） | `build/app.js:1212,1583` |
| 悬停 | 未拖动时 | 光标在图钉上变 `pointer` | `build/app.js:1692-1695` |

### 10.2 平移与旋转公式

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 水平角 | `bearing -= dx × 0.0042`（rad/px） | `build/app.js:1700` |
| 俯仰 | `pitch = clamp(pitch + dy × 0.0035, 0.16, TOP_PITCH)` | `build/app.js:1702` |
| 俯仰范围 | 下限 0.16 rad，上限 `TOP_PITCH = π/2` | `build/app.js:1702,90` |
| 俯仰锁定例外 | `topLocked()` 为真时**只**改 bearing，不改 pitch | `build/app.js:1702`；注释 `build/app.js:1630` |
| 平移比例 | `ppk = canvas.clientHeight / (2 × dist × tan(45°/2))`（px/km） | `build/app.js:1707` |
| 方向向量 | `fx=-sin(b), fy=cos(b)`（屏幕上方 = 地面前方）；`rx=cos(b), ry=sin(b)`（屏幕右 = 地面右） | `build/app.js:1708-1709` |
| 纵向压缩补偿 | `sinP = max(0.28, sin(pitch))` | `build/app.js:1706` |
| 地面位移 | `wx = (-dx·rx + dy·fx/sinP) / ppk`；`wy = (-dx·ry + dy·fy/sinP) / ppk`（单位 km） | `build/app.js:1714-1715` |
| 目标点写回 | `setCamTargetWorld(c.x + wx, c.y + wy)`，u/v 夹取 `[-0.15, 1.15]` | `build/app.js:1716-1717`；`build/app.js:1673` |

> 单位陷阱：`state.cur.dist` 与世界坐标同为 **km**（注释 `build/app.js:1710-1713`）。曾误按「世界坐标是米」×1000，导致平移放大 1000 倍。

### 10.3 缩放

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 滚轮 | `dist = clamp(dist × exp(clamp(deltaY, ±220) × 0.0011), 26, 1700)` | `build/app.js:1749` |
| 滚轮兜底 | `#app` 上再挂一个 `wheel` 监听，排除 `#sidebar/#detail/#legend/#about/#tourbar/#topbar`；`e.target === canvas` 时跳过避免双缩放 | `build/app.js:1755-1763`（原因：DOM 标签吞滚轮，`build/app.js:1751-1754`） |
| 双指 | `dist = clamp(dist × (pinch/d), 26, 1700)`，`pinch` = 两指初始间距 | `build/app.js:1767-1779` |
| 夹取范围 | `[26, 1700]` km | `build/app.js:1749,1761,1775` |
| 缩放按钮档位 | `ZOOM_STEPS = [0.5, 1, 1.5, 2, 3, 5, 8]`；`ZOOM_REF = PANO_DIST`；`dist = clamp(ZOOM_REF/target, 26, 1700)` | `build/app.js:123-124,2041` |
| 缩放倍率显示 | `zoomRatio() = ZOOM_REF / max(1, dist)`；文案「缩放 N×」 | `build/app.js:125-135` |

### 10.4 俯视锁定 `topLock`

**结论：俯视是一个**状态锁**而不是一次性动作 —— 进入后点图钉、导览换站、右键拖动都不会把它带跑；只有显式换视角（全景 / 市区）或再点一次按钮才退出。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 常量 | `TOP_PITCH = Math.PI/2`；`TOP_EPS = 0.02` | `build/app.js:90-91` |
| 状态 | `state.topLock`（r93 起**默认 true**） | `build/app.js:108` |
| 正俯视判据 | `isTopDown() = state.cam.pitch >= TOP_PITCH - TOP_EPS` | `build/app.js:1626` |
| 进入 | `setTopDown(true)`：记 `pitchBeforeTop` ⇒ `pitch = TOP_PITCH` ⇒ `topLock = true` | `build/app.js:1647-1651` |
| 退出 | `setTopDown(false)`：`pitch = pitchBeforeTop ?? PANO_PITCH` ⇒ `topLock = false` | `build/app.js:1652-1656` |
| 按钮文案 | 锁定时「⤒ 恢复视角」，未锁「⤓ 俯视」；class `.on` | `build/app.js:1638-1646` |
| 锁被谁解除 | `clearTopLock()`：仅 `#viewAll` / `#viewSH` 显式调用 | `build/app.js:1633-1637,2065,2071` |
| 锁生效期间 | `focusSpot` 不改 pitch（`pitch = topLocked() ? TOP_PITCH : 0.95`）；右键拖只改 bearing | `build/app.js:1991,1702` |
| 默认视角 | `defaultView()` = 全景取景 + `bearing:-0.35` + `pitch:TOP_PITCH` | `build/app.js:101-104` |
| 实测判据 | 俯视 `pitch ≈ π/2`（误差 < 0.03）；俯视中点图钉仍正俯视；恢复视角误差 < 0.01 且解锁 | `build/_probe_water_topdown.mjs:158,178,202-203` |

### 10.5 点选与拾取

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 拾取半径 | `bd = 26` px（取最近命中者） | `build/app.js:1784` |
| 拾取对象 | 全部 `pins` 中 `p.screen.vis` 为真者 | `build/app.js:1785-1789` |
| 点击判定 | 累计位移 `moved < 6` px | `build/app.js:1734` |
| 标签上点击 | `dragStartLabel != null` ⇒ 选中该景点 | `build/app.js:1735,1586` |
| 空白点击 | 取消选中 + 清原生选区（`clearSelection`） | `build/app.js:1737,1722-1730` |
| 拖动后 | `moved ≥ 6` 且起点不在图钉上 ⇒ 取消选中 | `build/app.js:1738-1740` |
| 真空白点判据 | 离所有图钉 > 90 px | `build/_probe_r80_ui.mjs:160-176` |
| 标签 pointerdown | 显式转发 `onCanvasPointerDown(e)`，不置 `dragStartLabel`（避免误判点中） | `build/app.js:1211-1216` |
| 右键菜单 | 画布与标签都 `preventDefault` | `build/app.js:1746,1591,1216` |

### 10.6 搜索

**结论：搜索匹配 6 个字段（`name / en / city / tag / area / spot`），**不含数据层已有的 `q` 字段** —— `q` 是死字段。**

| 参数 | 值 | 来源/用途 |
| --- | --- | --- |
| 匹配字段 | `s.name + ' ' + s.en + ' ' + s.city + ' ' + s.tag + ' ' + (s.area \|\| '') + ' ' + (s.spot \|\| '')`，小写后 `includes(q)` | `build/app.js:1861-1865` |
| 死字段 | 数据层确实写了 `q`（关键词数组），但 `queryHit` **不用它** | `build/merge_spots.py:314`；`build/app.js:1864` |
| 触发 | `input` 事件即时过滤 + `listLimit` 重置 150 + `applyFilters(true)`（正在看的详情不跳走） | `build/app.js:2095` |
| 联动 | 地图图钉 `p.hidden`、导览顺序 `state.order`、侧栏列表一起收窄 | `build/app.js:1854-1859` |
| 快捷键 | `Space` 导览开/关 · `→/←` 上一站/下一站 · `Escape` 关详情；输入框内不触发 | `build/app.js:2118-2124` |
| 实测判据 | 搜「古镇」命中 `0 < hit < total`；清空回到全部 | `build/_probe_r85_ui.mjs:110-111` |

---

## 11. 迁移到新区域时必须重算/替换的量

**结论：照搬 §1–§10 的**结构与常量**（层级序、闸门语义、避让公式、DOM 结构）即可；必须重算的是**地理相关量**（范围、比例、车程、高程分档），必须替换的是**中文正则与本区域文案**。**

| 量 | 本区域值 | 换区域怎么办 |
| --- | --- | --- |
| 车程模型 | `driveMin = 46.358 + 0.6666 × 直线km`（R² 0.9815，n 1005） | **必须重新拟合** a/b（拥堵、高速密度、换乘不同） |
| 车程分档边界 | A ≤1.5 h / B 1.5–3 / C 3–4.5 / D 4.5–5 h | 按新区域路网重划区间与文案 |
| 车程分档色 | `#f4a261 / #2a9d8f / #4d8fce / #9a6fb8`（CSS 变量 `--a/--b/--c/--d`） | 若改色，**必须同时改** `data/spots.json.tiers` 与 `build/app.css:6` |
| 图钉高度 | A 3.4 / B 2.6 / C 2.0 / D 1.5 | 随新分档同步改 |
| 海拔分档 8 档 | 2/50/150/300/500/800/1100/1400 m，8 个 hex | 按新区域高程直方图重划（否则「全图一色」）；同步改 `build/app.js:234-241` 与 `build/index_template.html:92-95` |
| 默认全景 | `PANO_DIST = 1200`、`PANO_DLAT = -0.6`、`ZOOM_REF = PANO_DIST` | 用 `可视范围 ≈ 0.828 × dist` 重算；图幅长宽比不同就必须改 |
| 地名体量 | 4666（省 9 / 市 48 / 县 359 / 镇 4250） | 新区域行政区体量完全不同（门禁断言也要换） |
| 地名候选位 | 省/市 13 个 `PLACE_OFFS` | 起点照搬，再按新区域图钉密度调整（5 个曾致省名整条消失） |
| 山名阈值 | 局部极大值 ≥ 700 m、山系 9 km、海拔避让 14 km、最多 8 条 | 按新区域山地密度重测 |
| 水系 LOD | `dist>620→rank0`、`>260→rank1` | 随视角尺度重标 |
| 中文正则 | `PROVINCES` / `NAME_SUFFIX` / `GENERIC_ONLY` / `ADMIN_RE` / `MOUNTAIN_SUFFIX` | 非中文地区**整块替换**，不可沿用 |
| 去重阈值单位 | `DUP_M_SAME=8000` 等按「米」注释 | 先定死单位（km 还是 m）再定阈值 |
| 遮罩比例 | `outsideRatio = 0.5685 ± 0.002` | 随行政区形状变，门禁阈值重标 |
| 携程覆盖率 | 1679/2578 = 65.1%（判据 ≥60%） | 按新区域数据丰度重标 |
| 硬编码文案 / 坐标 | 「上海市区」按钮、`lon 121.47, lat 31.23, dist 78, pitch 1.02`；「5h 范围」「5 小时范围」「上海周边 · 3D 旅行地图」 | 全部换成新区域文案与中心点坐标 |
| 城市级外链兜底 | `https://you.ctrip.com/sight/shanghai2.html` | 换城市 slug |
| `q` 字段 | 数据层写了、前端不用（死字段） | 要么改 `queryHit` 一处启用，要么从管线里删掉 |
| 省名枚举 | `prov_浙江` 与 `prov_zhejiang` 两套并存 | 在管线末端统一省名枚举 |

---

## 12. 本文件的未验证项

**结论：以下 8 条**没有**在本轮得到实测确认**（本轮只做只读回查，未运行任何门禁探针、未做真机验收）；另附 4 条源码内互相矛盾、已如实记录但**未修改代码**的疑点。**

| # | 未验证项 | 原因 |
| --- | --- | --- |
| 1 | 所有数值的**运行时正确性** | 本轮只读源码，未运行 `build/_run_gates_r92.ps1` 的 15 步门禁 |
| 2 | **窄屏 / 移动端**表现 | 只有一条 `max-width:980px` media query；未找到真机触控验收记录（触屏只验证过双指缩放代码路径） |
| 3 | **行号精度** | 调研附录已声明 r93 改动后个别行号可能偏移；本文件行号以 2026-12-18 磁盘内容为准 |
| 4 | **肉眼观感** | 全部视觉判据来自无头 Edge + SwiftShader，无真机观感复核 |
| 5 | 侧栏 `.sb-title` 里的 `.pill` 文案「按车程排序」在切到「按层级/按城市」后**是否同步更新** | 代码里该 pill 是静态 HTML，未找到更新逻辑 —— 疑为文案与实际排序不一致 |
| 6 | `#zoomBtn` 初始文案「缩放 1×」与运行时 `zoomRatio()` 的换算 | 初始值硬编码在 HTML，运行时由 `syncZoomBtn()` 改写；未实测首次渲染是否立即刷新 |
| 7 | `.d-links` / `.d-link` 的样式归属 | 详情面板携程链接靠**内联样式**呈现，`build/app.css` 中**未找到** `.d-link` 规则 —— 换主题时会被漏改 |
| 8 | `#legend` 折叠态下的实际可点性 | `.collapsed` 只保留 `#lgHead`（`build/app.css:193-194`），未实测折叠后再展开是否完全复原 |

### 12.1 已发现但未修改的源码疑点（只报不改）

| # | 疑点 | 位置 |
| --- | --- | --- |
| 1 | `zIndex = 1` 的注释写「**高于山峰名**」，但山名是 6，实际 1 < 6 ⇒ 水系名低于山名 | `build/app.js:986` vs `build/app.js:1210` |
| 2 | 侧栏 chip 文案「极限 4.5h+」与 `data/spots.json.tiers` 的 D 档区间「4.5–5 h」不一致（上限到底有没有） | `build/index_template.html:53` vs `data/spots.json.tiers` |
| 3 | `.lbl.edge`（z-index 4）与 `addIsoLabel('edge', ...)` 路径存在，但本版**从未创建**任何 edge 标签 —— 属死代码路径 | `build/app.css:228-229`、`build/app.js:1196`（调用点仅 `peakname` / `peak`） |
| 4 | `#legend` 被称为「右侧图层面板」，实际 `left:340px`（贴在左侧栏右边），屏幕右缘是 `#detail` | `build/app.css:174` vs `build/app.css:90` |
