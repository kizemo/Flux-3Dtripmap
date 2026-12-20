# tripmap 视觉规范（visual-spec）

> **适用范围**：把本仓库 `SH_tripmap`（上海周边 5 小时自驾圈 3D 旅行地图）的渲染外观与配色，固化成**换一片区域重做时可直接照抄的参数表**。
> **事实来源**：全部数值取自共享层（P4 2026-12-20 迁入 `shared/`，行号已按差异重映射；原文写于 2026-12-18） `shared/app.js`（2633 行）、`shared/app.css`（279 行）、`shared/index_template.html`（151 行）、`shared/build.py`（142 行）、`regions/<code>/spots.json`；引用格式 `shared/app.js:1251`。
> **行号有效期**：以本次读取的磁盘内容为准；代码改动后需重新核对（调研原文亦如此声明）。
> **不在本文件范围**：数据生产管线、门禁脚本、部署流程（见调研 `build/_r93_skill_survey.md`）。

---

## 1. 渲染分层表

**结论：画面由 3 个平面对叠而成（WebGL 画布 → Canvas 2D 文字层 → DOM 标签层），WebGL 内部再按 `renderOrder` 分 4 档；用户可调的只有 8 组开关（含 4 个公路分级与 5 档地名层级），其余恒开。**

### 1.1 屏幕空间层序（自下而上）

| # | 层 | 载体 | 说明 |
| --- | --- | --- | --- |
| 0 | 页面背景 | CSS 径向渐变 `#1d4a6b → #123047 → #0a1622` | `shared/app.css:13-15`；遮罩外区域就是这层颜色 |
| 1 | WebGL 画布 `#gl` | `<canvas id="gl">` | `shared/index_template.html:12`；地形/侧裙/公路/图钉全在这一张里 |
| 2 | 文字画布 `#geo` | `<canvas id="geo">` | `shared/index_template.html:13`、`shared/app.css:270`；地名 + 路名，**压在图钉之上** |
| 3 | DOM 标签层 `#labels` | `<div id="labels">` | `shared/index_template.html:14`、`shared/app.css:24`；`z-index:10` + `isolation:isolate` |
| 4 | 面板 UI | 顶栏/侧栏/图层/详情/导览条/加载层 | `shared/app.css:29,47,175,92,237,244`；z-index 24–60 |

> 换区域时的坑：`#geo` 文字层与 `#labels` DOM 层都在 `#gl` 之上 ⇒ **地名/路名文字会盖住图钉的光晕与环**；想避免只能把图钉标签也放 DOM 层（当前实现没这么做）。

### 1.2 WebGL 内部层序（`renderOrder`）

| # | 层 | 实现方式 | 开关 / 状态变量 | 关键常量（行号） | 用户可关 |
| --- | --- | --- | --- | --- | --- |
| 1 | 地形网格 | `PlaneGeometry` 自建，`N=480` 网格，顶点 z = `elevAtU(u,v)/1000` | 恒开 | `N=480`（`shared/app.js:162`）；z=米/1000（`shared/app.js:188`） | ❌ |
| 2 | 侧裙（浮空板边） | 自建 skirt 几何 | 恒开 | `shared/app.js:386`（`renderOrder=-1.5`） | ❌ |
| 3 | 公路网 ribbon | 4 等级贴地 ribbon，屏幕空间等宽挤出 | `state.roadOn` + 每级 `roadClassOn[cls]` | `ROAD_STYLE`（`shared/app.js:538-529`）；`renderOrder=-1`（`shared/app.js:725`） | ✅（总开关 + 4 个分级） |
| 4 | 图钉组 | 锥/球/盘/环/光晕/光柱 | `state.lvFilter`（按等级）、`state.tierFilter`（按车程） | `shared/app.js:1525-1554`；光晕 sprite `renderOrder=0`（默认） | ✅（按等级/按车程勾选） |
| — | 地形着色器内部（一次绘制内自下而上） | 见 §3 | — | `shared/app.js:262-320` | 部分 |

### 1.3 着色器内部层序（单次 draw 内，底 → 顶）

| # | 层 | 关键代码（行号） | 开关 / 状态 | 用户可关 |
| --- | --- | --- | --- | --- |
| 1 | 底图纹理采样 | `texture2D(uMap, vUv, uBias)`（`shared/app.js:262`） | `uBase` ← `state.baseOn` | ✅ 图层面板「底图影像」（`shared/index_template.html:74`） |
| 2 | 卫星影像调色（仅 `uSat=1`） | `SAT_SATURATE/GAMMA/GAIN/DETAIL_*`（`shared/app.js:264-254`） | `uSat` ← `state.mapMode` | ✅ 顶栏分段按钮 |
| 3 | 水面判定（底图蓝度） | `wat`（`shared/app.js:272-259`） | 卫星模式下恒为 0（`(1.0-uSat)`） | ❌ |
| 4 | 分层设色 hypsometric | `hypo(h)` 8 档（`shared/app.js:257-243`） | `uTint` ← `state.tint`（滑杆 0–1） | ✅ 强度可调（0 = 只留底图） |
| 5 | 晕渲 hillshade | 法向 × `uSun`（`shared/app.js:281-280`） | `uShade` ← `state.shade` | ✅ 强度可调 |
| 6 | 坡度压暗（卫星模式） | `SAT_SLOPE_DARK`（`shared/app.js:296-283`） | 随 `uSat` | ❌ |
| 7 | 等高线 | 100 m 细线 + 500 m 粗线（`shared/app.js:299-289`） | `uContour=100`（`shared/app.js:172`） | ❌ 恒开 |
| 8 | 海域 / 海岸渐变 | `uSea.r` 闸门 + `uSea.g` 渐变档（`shared/app.js:311-308`） | 随底图 | ❌ |
| 9 | 雾 | `1-exp(-uFogDensity·d)`，上限 0.55（`shared/app.js:326-314`） | `uFogDensity` | ❌ |
| 10 | 遮罩 alpha | `alpha = (1-m)·(1-seaAmt)`（`shared/app.js:325,320`） | `uMaskOn` ← `state.maskOn` | ✅ 顶栏「◍ 5h 范围」（`shared/index_template.html:24`） |
| 11 | 板底压暗 | `gl_FrontFacing` 分支（`shared/app.js:322`） | — | ❌ |

### 1.4 文字/标签层（`#labels` 内的 z-index 序）

| 层 | z-index | 来源 |
| --- | --- | --- |
| 水系名 `.lbl.watername` | 1 | `shared/app.js:1000` |
| 边缘名 `.lbl.edge` | 4 | `shared/app.css:231` |
| 选中标签 `.lbl.act` | 5 | `shared/app.css:168` |
| 山名 `.lbl.peakname` | 6 | `shared/app.js:1227` |
| 图钉标签（按等级） | `LV_Z=[500,400,300,200,150,100]` | `shared/app.js:2300`（5A→未评级） |
| 选中图钉标签 | 900 | `shared/app.js:2336` |
| 悬停（!important） | 999 | `shared/app.css:157,211,213` |

> **已知缺陷**：山名基础层级 6 < 图钉标签 100–500 ⇒ 常态下图钉压住山名时收不到 `:hover`，靠 JS 几何兜底打 `.pkhover` 强制置顶（`shared/app.js:1414-1413`）。新项目建议山名直接给 ≥100。

### 1.5 用户可调开关总表（8 组）

| 开关 | 控件位置 | 状态变量 | 影响面 |
| --- | --- | --- | --- |
| 底图影像 | 图层面板 `lyBase`（`shared/index_template.html:74`） | `state.baseOn` → `uBase` | 关掉后只剩地形设色 + 公路网 + 地名 |
| 公路网（总） | 顶栏「🛣 公路网」`roadBtn`（`shared/index_template.html:25`） | `state.roadOn` | 同时关掉路名标注 |
| 公路 4 级 | 图层面板 `roadCls` 勾选（`shared/app.js:1179-1181`） | `roadClassOn[cls]` | 每级独立 |
| 地名层级 | 分段按钮 0–4（`shared/index_template.html:69-78`） | `state.placeLv` | 0 = 全关 |
| 路名标注 | 图层面板 `lyRoadName` | `state.roadNameOn` | — |
| 水系名称 | 图层面板 `lyWaterName` | `state.waterNameOn` | — |
| 山名标签 | 图层面板 `lyPeakName` | `state.peakNameOn` | **只管山名，不管海拔标签**（`shared/app.js:2279`） |
| 5h 范围 | 顶栏「◍ 5h 范围」`isoBtn`（`shared/index_template.html:24`） | `state.maskOn` → `uMaskOn` | 圈外 alpha=0 |

---

## 2. 配色规范

**结论：全站只有一套深色主题；颜色一共只有 4 个来源（CSS 变量 / 着色器常量 / 数据层 tiers / 模板内联），改任何一个都必须同步另外三处。**

### 2.1 UI 主题 token（`shared/app.css:2-7`）

| 变量 | 值 | 用途 |
| --- | --- | --- |
| `--bg1` | `#0b1a2b` | 深底 |
| `--bg2` | `#123047` | 中蓝底 |
| `--bg3` | `#2b4b63` | 浅蓝底 |
| `--panel` | `rgba(13,26,40,.86)` | 侧栏 / 图层栏 / 导览条底 |
| `--panel2` | `rgba(10,20,32,.94)` | 详情面板底 |
| `--line` | `rgba(255,255,255,.10)` | 常规描边 |
| `--line2` | `rgba(255,255,255,.18)` | 按钮描边 |
| `--txt` | `#eaf2f8` | 主文字 |
| `--txt2` | `#9fb3c4` | 次文字 |
| `--txt3` | `#6f879b` | 弱文字 |
| `--a` | `#f4a261` | 车程 A 档 + 主按钮色 + 强调 |
| `--b` | `#2a9d8f` | 车程 B 档 + 次按钮色 |
| `--c` | `#4d8fce` | 车程 C 档 |
| `--d` | `#9a6fb8` | 车程 D 档 |
| `--shadow` | `0 10px 34px rgba(0,0,0,.45)` | 面板投影 |

其他固定色（不在 token 里但同属 UI 语义）：页面底 `#0a1622`（`shared/app.css:10`）、顶栏渐变 `rgba(7,15,24,.92)→rgba(7,15,24,.35)`（`shared/app.css:28`）、主按钮 `linear-gradient(135deg,#f4a261,#e76f51)` + 文字 `#1b1206`（`shared/app.css:37`）、次按钮 `linear-gradient(135deg,#2a9d8f,#43aa8b)` + 文字 `#04211b`（`shared/app.css:38`）、图例激活 `rgba(244,162,97,.92)` + 文字 `#1a1005`（`shared/app.css:188`）、勾选框主色 `#f4a261`（`shared/app.css:41,270`）、图例等级勾选框 `#7cc35a`（`shared/app.css:197`）、详情小节标题 `#f4a261` / tips 标题 `#57c7b5`（`shared/app.css:132,134`）、折叠按钮底 `rgba(6,14,22,.72)` + 描边 `rgba(255,255,255,.22)` + 字 `#dce9f5`（`shared/app.css:98-99`）。

> 全站**只有深色主题**，无浅色主题（`shared/app.css:10-15`）。换区域若要做浅色主题 ⇒ 需重定义整张 token 表，不是局部替换。

### 2.2 分层设色 8 档（hypsometric）

**结论：8 档颜色由「着色器 RGB」和「图例 hex」两份手写定义，档位边界按本区域高程分布选定。**

| 档位 | 区间 | 着色器 RGB（`shared/app.js:258-241`） | 图例 hex（`shared/index_template.html:84-93`） | 刻度标注 |
| --- | --- | --- | --- | --- |
| 1 平原深绿 | 2–50 m | `vec3(0.310,0.522,0.278)` | `#4f8547` | 0 |
| 2 浅绿 | 50–150 m | `vec3(0.545,0.725,0.388)` | `#8bb963` | 50 |
| 3 黄绿 | 150–300 m | `vec3(0.820,0.808,0.420)` | `#d1ce6b` | 150 |
| 4 麦黄 | 300–500 m | `vec3(0.933,0.741,0.345)` | `#eebd58` | 300 |
| 5 橙棕 | 500–800 m | `vec3(0.871,0.569,0.302)` | `#de914d` | 500 |
| 6 棕红 | 800–1100 m | `vec3(0.729,0.396,0.259)` | `#ba6542` | 800 |
| 7 深棕红 | 1100–1400 m | `vec3(0.541,0.290,0.243)` | `#8a4a3e` | 1100 |
| 8 灰白 | >1400 m | `vec3(0.937,0.925,0.914)` | `#efece9` | 1400+ |

- 档间过渡：`smoothstep(lo-0.10·(hi-lo), lo+0.10·(hi-lo), h)`（`shared/app.js:254-232`）——过渡带只有档宽的 10%，保证「一眼分档」。
- 最底档起点：`hypo(max(h, 2.0))`（`shared/app.js:274`）——2 m 以下统一按 2 m 处理。
- 同步点：改色必须同时改 `shared/app.js:258-241`（着色器）+ `shared/index_template.html:84-93`（图例 swatch）+ `shared/index_template.html:84`（刻度数字）。**三处**。
- 换区域必须重划档位（照搬华东档界在西藏/内蒙会出现「全图一色」）。

### 2.3 车程分档 A/B/C/D

**结论：4 档色值与高度是数据层定义（`regions/<code>/spots.json.tiers`），但同一批 hex 在前端被硬编码了 3 次。**

| 档 | 名称 | 区间 | 色值 | 图钉高度（世界单位 = km） | 文案 | 数据层条数 |
| --- | --- | --- | --- | --- | --- | --- |
| A | 近程 | ≤1.5 h | `#f4a261` | 3.4 | 上海及近郊，半日可达 | 268 |
| B | 中程 | 1.5–3 h | `#2a9d8f` | 2.6 | 苏锡常·嘉兴·杭州北线 | 969 |
| C | 远程 | 3–4.5 h | `#4d8fce` | 2.0 | 南京·扬州·宁波·浙西 | 907 |
| D | 极限 | 4.5–5 h | `#9a6fb8` | 1.5 | 皖南·浙南·苏北边界 | 434 |

来源：`regions/<code>/spots.json` → `tiers`（注入为 `window.__TIERS`，`shared/build.py`；使用点 `shared/app.js:1535,1522`）。

**同步点（4 处，缺一即配色不一致）：**

| 位置 | 内容 |
| --- | --- |
| `regions/<code>/spots.json` → `tiers.{A,B,C,D}.color` | 数据层真值 |
| `shared/app.css:6` | `--a/--b/--c/--d` 四个 CSS 变量 |
| `shared/index_template.html:49-53` | 侧栏 chip 内联 `style="background:#…"` |
| `shared/index_template.html:79-87` | 图层栏「图钉层级」色条内联 `background:#…` |

### 2.4 景区等级色（5A–1A）+ 未评级

**结论：等级色只定义在两处（JS 渲染 + CSS 徽标），未评级没有独立颜色 —— 它直接继承车程色。**

| 等级 | 环/光晕色 | 头球大小系数 `head` | 光晕不透明度 `glow` | 双环 `ring2` | 徽标底色 | 徽标字色 |
| --- | --- | --- | --- | --- | --- | --- |
| 5A | `#ffd23f` | 1.45 | 0.34 | ✅ | `#ffd23f` | `#3a2a00` |
| 4A | `#ff6b5e` | 1.22 | 0.20 | — | `#ff6b5e` | `#fff` |
| 3A | `#4cc9f0` | 1.06 | 0.10 | — | `#4cc9f0` | `#05222e` |
| 2A | `#9fb3c8` | 1.00 | 0.00 | — | `#9fb3c8` | `#0d1520` |
| 1A | `#7d8b99` | 1.00 | 0.00 | — | `#7d8b99` | `#0d1520` |
| 未评级 | **无等级色** ⇒ 继承车程色 A/B/C/D | 1.00（不放大） | 0.00 | — | 图例用 `transparent` + `rgba(255,255,255,.35)` 虚边框（`shared/app.js:1483`） | — |

- 渲染侧：`shared/app.js:1462-1437`（`LEVELS` 表）；徽标 CSS：`shared/app.css:262-264`（`.lv5`–`.lv1`）。
- 徽标通用样式：10 px / 700 / `line-height:14px` / `padding:0 4px` / `border-radius:3px`（`shared/app.css:259-259`）。
- 5A 双环是**硬性验收项**（`build/verify_iso.mjs:574`），改等级体系时必须同步改这条断言。
- 同步点：`shared/app.js:1463-1436` + `shared/app.css:262-264`。**两处**。

### 2.5 图钉部件色

**结论：图钉没有独立色板 —— 锥/球/光柱用车程色，光晕/内环用「等级色优先、无等级用车程色」，底盘是纯黑半透明。**

| 部件 | 材质 | 颜色 | 透明度 | 位置 |
| --- | --- | --- | --- | --- |
| disc 底盘 | `MeshBasicMaterial` | `#000000` | 0.35（`depthWrite:false`） | y=0.05（`shared/app.js:1555-1527`） |
| cone 光锥 | `MeshPhongMaterial` | 车程色 ×0.92，emissive 车程色 ×0.16，shininess 40 | 1 | `shared/app.js:1544-1515` |
| head 头球 | `MeshPhongMaterial` | 车程色，emissive 车程色 ×0.45，shininess 120，specular `#ffffff` | 1 | `shared/app.js:1550-1521` |
| halo 光晕 | `Sprite` + `AdditiveBlending` | 等级色 or 车程色 | 见 §4.3 | `shared/app.js:1559-1532` |
| ring 内环 | `MeshBasicMaterial`，`DoubleSide` | 等级色 or 车程色 | 见 §4.3 | `shared/app.js:1564-1536` |
| ring2 外环（5A） | `MeshBasicMaterial`，`DoubleSide` | 等级色 | 见 §4.3 | `shared/app.js:1570-1543` |
| beam 光柱 | `MeshBasicMaterial` + `AdditiveBlending`，`DoubleSide` | 车程色 | 见 §4.3 | `shared/app.js:1575-1548` |

光晕贴图（`HALO_TEX`，128×128 径向渐变，`shared/app.js:1449-1428`）：中心 `rgba(255,255,255,1)` → 28% 处 `rgba(255,225,180,.75)` → 外缘 `rgba(255,190,120,0)`。加色混合 ⇒ 实际发光色 = 贴图色 × sprite 颜色。

场景灯光（只影响锥与头球的 Phong 高光）：`AmbientLight(0xbfd4e6, 1.05)` + `DirectionalLight(0xffffff, 1.15) @ (-260, 320, 420)`（`shared/app.js:1630-1602`）。

### 2.6 公路网配色

| 等级 | 边线色 | 芯线色 | 半宽系数 `w` | 双线 | 标签文字色 | 标签描边 |
| --- | --- | --- | --- | --- | --- | --- |
| motorway 高速 | `#ff4b3e` | `#fff0ea` | 2.6 | ✅ | `#fff6dc`（13.5/700） | `rgba(40,8,4,.94)` |
| trunk 国道/快速路 | `#ff9f1c` | — | 1.45 | — | `#ffeec8`（12.5/700） | `rgba(38,18,4,.94)` |
| primary 省道/主干道 | `#ffe066` | — | 1.1 | — | `#f6f8fc`（12/600） | `rgba(14,18,26,.92)` |
| secondary 县道 | `#f2f6fa` | — | 0.8 | — | `#eaf0f8`（11.5/600） | `rgba(14,18,26,.90)` |

来源：`ROAD_STYLE`（`shared/app.js:538-529`）；路名 `ROADLABEL_STYLE`（`shared/app.js:877-868`），描边线宽 `ROADLABEL_HALO_W=3.8`（`shared/app.js:883`）；公路整体不透明度 `uOpacity=0.96`（`shared/app.js:590`）。

### 2.7 标签配色（DOM 标签层）

**结论：三类标签底色必须彼此可区分 —— 山名=深绿、水系=亮青蓝、海拔=暖褐；验收硬判据是「水系底色亮度 > 山名、山名 G 通道最高、水系 B 通道最高」。**

| 标签 | 字号/字重 | 字色 | 底色 | 描边 | 其它 | 行号 |
| --- | --- | --- | --- | --- | --- | --- |
| `.lbl` 通用 | 12 px | `#e8f1f8` | `rgba(9,20,32,.74)` | `rgba(255,255,255,.2)` | `padding:2px 8px; border-radius:20px; text-shadow:0 1px 3px rgba(0,0,0,.85)` | `shared/app.css:141-145` |
| `.lbl:hover` | — | — | `rgba(9,20,32,.95)` | `rgba(255,255,255,.45)` | `z-index:999!important` | `shared/app.css:155-157` |
| `.lbl.tiny` | 11 px | — | — | — | `padding:1px 6px; opacity:.85` | `shared/app.css:158` |
| `.lbl.lvlonly` | 常态隐藏名称 | — | — | — | `padding:1px 5px`；hover 才显名 | `shared/app.css:160-166` |
| `.lbl.act` 选中 | 12.5 px / 700 | `#1a1005` | `rgba(244,162,97,.95)` | `#ffd9ae` | `box-shadow:0 0 16px rgba(244,162,97,.75); z-index:5` | `shared/app.css:167-168` |
| `.lbl.peak` 海拔 | 10 px | `#ffd9ae` | `rgba(26,16,6,.74)` | `rgba(255,200,140,.45)` | `padding:1px 6px` | `shared/app.css:207` |
| `.lbl.peakname` 山名 | 12 px / 700 | `#eaffd8` | `rgba(6,26,14,.92)` | `rgba(150,220,140,.62)` | `box-shadow:0 0 10px rgba(18,58,28,.45); letter-spacing:.5px` | `shared/app.css:208` |
| `.lbl.peakname:hover` / `.pkhover` | — | — | `rgba(12,48,24,.96)` | `rgba(196,255,180,.92)` | `box-shadow:0 0 18px rgba(120,220,130,.6); z-index:999!important` | `shared/app.css:213,213` |
| `.lbl.watername` 湖 | 12 px / 700 | `#eaf9ff` | `rgba(16,104,152,.9)` | `rgba(150,228,255,.8)` | `box-shadow:0 0 12px rgba(56,189,248,.5)` | `shared/app.css:221` |
| `.lbl.watername` 河 | 12 px / 700 | `#d8f2ff` | `rgba(12,74,130,.86)` | `rgba(118,205,255,.66)` | `box-shadow:0 0 9px rgba(56,189,248,.34)` | `shared/app.css:222` |
| `.lbl.edge` 边缘名 | 10.5 px / 700 | `#241505` | `rgba(255,179,71,.95)` | `#ffd9ae` | `box-shadow:0 0 14px rgba(255,179,71,.65); z-index:4` | `shared/app.css:230-229` |

标签图标（内联 SVG，颜色随 `currentColor` 或写死）：水滴 `.wicon` 11×11（`shared/app.css:224`，SVG 源 `shared/app.js:988-975`）；山形 `.micon` 13×13、海拔用 `.lbl.peak .micon` 9×9（`shared/app.css:226-225`，SVG 源 `shared/app.js:1200-1191`，山形填充 `#7cc35a` + 白雪线 `opacity:.92`）。

Canvas 2D 层的地名 / 路名配色（不进 DOM，故独立）：

| 类别 | 级别 | 字号/字重 | 字色 | halo | 行号 |
| --- | --- | --- | --- | --- | --- |
| 地名 | 1 省 | 17 / 700 | `#ffe9a8` | `rgba(6,16,28,.92)` | `shared/app.js:738` |
| 地名 | 2 市 | 14 / 700 | `#ffffff` | `rgba(6,16,28,.90)` | `shared/app.js:739` |
| 地名 | 3 县 | 12.5 / 600 | `#e6f1ff` | `rgba(6,16,28,.86)` | `shared/app.js:740` |
| 地名 | 4 镇 | 11 / 500 | `#d3e2f2` | `rgba(6,16,28,.80)` | `shared/app.js:741` |
| 路名 | motorway | 13.5 / 700 | `#fff6dc` | `rgba(40,8,4,.94)` | `shared/app.js:878` |
| 路名 | trunk | 12.5 / 700 | `#ffeec8` | `rgba(38,18,4,.94)` | `shared/app.js:879` |
| 路名 | primary | 12 / 600 | `#f6f8fc` | `rgba(14,18,26,.92)` | `shared/app.js:880` |
| 路名 | secondary | 11.5 / 600 | `#eaf0f8` | `rgba(14,18,26,.90)` | `shared/app.js:881` |

字体栈（地名 / 路名 / 全站）：`"PingFang SC","Microsoft YaHei","Hiragino Sans GB","Source Han Sans SC",system-ui,sans-serif`（`shared/app.css:11`、`shared/app.js:750,870`）。

### 2.8 「改这里就要同步改哪里」总表

| 色组 | 定义处 | 必须同步处 | 漏改后果 |
| --- | --- | --- | --- |
| 车程 A/B/C/D | `regions/<code>/spots.json.tiers` | `shared/app.css:6` + `shared/index_template.html:49-53` + `shared/index_template.html:79-87` | 图钉色 / 图例色 / chip 色 三者不一致 |
| 景区等级 5A–1A | `shared/app.js:1463-1436` | `shared/app.css:262-264` | 3D 环色与列表徽标色不一致 |
| 分层设色 8 档 | `shared/app.js:258-241` | `shared/index_template.html:84-93` + `shared/index_template.html:84` | 图例色块与实际渲染对不上 |
| 公路 4 级色 | `shared/app.js:538-529` | 图例条由 `shared/app.js:1183-1178` **从同一张表生成**（自动同步） | — |
| UI 主色 | `shared/app.css:2-7` | 模板/JS 里写死的同色值（如 `shared/app.css:37,38,188,197,270`） | 按钮与 token 轻微色差 |

---

## 3. 地形与光照参数

**结论：地形观感 = 「夸张度 ×24」+「设色 80%」+「晕渲 100%」三档滑杆，加固定 100/500 m 等高线与固定雾；其中只有夸张度和设色强度有 UI 控件。**

### 3.1 地形网格与夸张

| 参数 | 值 | 来源 / 用途 |
| --- | --- | --- |
| 网格分辨率 `N` | 480（(480+1)² 顶点） | `shared/app.js:162,154` |
| 顶点高程 | `elevAtU(u,v)/1000`（km） | `shared/app.js:188` |
| 垂直夸张 `uVex` | **24.0**（默认） | `shared/app.js:130`（`state.vex`） |
| 夸张滑杆范围 | 1 – 60，步长 0.5，默认 24 | `shared/index_template.html:29`；写入 `shared/app.js:2110-2083` |
| 夸张应用点 | 顶点着色器 `p.z *= uVex`；法向计算也乘 `uVex`；图钉贴地 `p.g.position.z = world.z * state.vex` | `shared/app.js:216,272`、`shared/app.js:1651` |
| 夸张度验收下限 | `uVex >= 10` | `build/verify_iso.mjs:447` |
| 地形起伏验收 | `terrain.zSpan > 0.5`（km） | `build/verify_iso.mjs:446` |

调参建议：平原区（最大高差 <300 m）用 8–15；丘陵区 15–25；本区域 24 是为「长三角平原 vs 皖南浙西高山」共存而选的。换区域先按高差重估，再在 1–60 滑杆内试。

### 3.2 设色 / 晕渲 / 等高线

| 参数 | 值 | 来源 / 用途 |
| --- | --- | --- |
| `uTint`（设色强度） | **0.80** | `shared/app.js:130`（`state.tint`）；滑杆 0–1 步长 0.05（`shared/index_template.html:85`） |
| `uShade`（晕渲强度） | **1.0** | `shared/app.js:130`（`state.shade`）；**无 UI 控件** |
| `uBias`（纹理 LOD 偏置） | **-0.85** | `shared/app.js:130,148`；采样底图时传负偏置 ⇒ 缩小时仍锐利（`shared/app.js:262`） |
| `uBase`（底图层开关） | 1（开） | `shared/app.js:172`；0 时完全用设色，`tinted` 不再被底图亮度调制（`shared/app.js:274,266`） |
| 晕渲立体门限 | `relief = smoothstep(2.0, 45.0, h)` | `shared/app.js:288`（低丘也出立体感） |
| 晕渲明度区间（地图模式） | `shLo=0.42`，`shHi=0.70` | `shared/app.js:290` |
| 受光/背光染色 | 背光 `vec3(0.86,0.92,1.05)` → 受光 `vec3(1.04,1.01,0.96)`，过渡 `smoothstep(0.25,0.75,lam)` | `shared/app.js:293`（冷背光 / 暖受光） |
| 等高线细线间隔 | 100 m（`uContour=100`） | `shared/app.js:172` |
| 等高线粗线间隔 | 500 m（`uContour*5`） | `shared/app.js:300` |
| 等高线线宽控制 | 按屏幕空间导数 `fwidth(f)` 自动变粗，抑制摩尔纹 | `shared/app.js:246-227` |
| 等高线强度 | 细线 `col *= 1-0.20·cM·cw`，粗线 `1-0.38·cX·cw`；`cw = smoothstep(5,45,h)`（低海拔不画等高线） | `shared/app.js:301-289` |
| 等高线可见高度门限 | `smoothstep(5.0, 45.0, h)` ⇒ 5–45 m 渐入 | `shared/app.js:301` |
| 等高线图例 | 色条 `#c9a15e` | `shared/index_template.html:86` |

### 3.3 太阳方位角与高度角

**结论：太阳方向是一个单位向量 `uSun`，由「日照方位角」滑杆换算；方位角 0°=正北、顺时针增加，高度角固定 ≈42.5°。**

| 项 | 值 | 来源 / 说明 |
| --- | --- | --- |
| 滑杆范围 | 0–360°，步长 1，默认 **315** | `shared/index_template.html:30` |
| 换算式 | `uSun = normalize(vec3(sin a·0.72, -cos a·0.72, 0.66))` | `shared/app.js:2115-2087` |
| 方位角约定 | `a=0` ⇒ 水平向量 (0,-0.72) = 正北；`a=90` ⇒ (0.72,0) = 正东；`a=180` = 正南；`a=270` = 正西 | 由换算式直接推出（`-cos a` 为北向分量） |
| 高度角 | `atan(0.66/0.72) = 42.5°`（水平分量 0.72、垂直 0.66 归一化后不变） | 同上 |
| 着色器内置初值 | `(-0.45, 0.62, 0.65).normalize()` ⇒ 方位角 ≈ **216°**、高度角 ≈ **40.3°** | `shared/app.js:169` |
| 光照用法 | `lam = max(dot(n, normalize(uSun)), 0)`，再乘 `uShade·relief` | `shared/app.js:287,277` |

> ⚠️ **不一致**：滑杆显示默认 315°，但滑杆只在 `input` 事件里写 `uSun` ⇒ **页面加载后、用户未拖动前，实际渲染用的是着色器内置的 ≈216°（偏南）**，与 UI 显示的 315°（西北）不是同一方向。观感以哪一个为准需真机确认（见 §7）。

调参建议：正北光（`a=315`–`0`）适合「山体阴影朝右下」的通用读法；正南光（`a=180`）适合北半球中纬度；想突出某一侧山脊，把方位角转到与山脊长轴垂直 90° 的位置。

### 3.4 雾

| 参数 | 值 | 来源 / 说明 |
| --- | --- | --- |
| 雾色 `uFog` | `0x16354b`（深蓝） | `shared/app.js:171` |
| 雾密度 `uFogDensity` | 0.00009（每世界单位） | `shared/app.js:171` |
| 雾公式 | `fog = 1 - exp(-uFogDensity · d)`，`d = length(vW - cameraPosition)` | `shared/app.js:326-313` |
| 雾上限 | `clamp(fog, 0.0, 0.55)` ⇒ 最远只混 55% | `shared/app.js:328` |

### 3.5 卫星模式观感参数（`uSat=1` 时生效）

| 常量 | 值 | 行号 | 作用 |
| --- | --- | --- | --- |
| `SAT_SATURATE` | 1.38 | `shared/app.js:231` | 饱和度倍率 |
| `SAT_GAMMA` | 0.88 | `shared/app.js:232` | <1 提亮暗部 |
| `SAT_GAIN` | 1.06 | `shared/app.js:233` | 整体增益 |
| `SAT_DETAIL_REF` | 0.62 | `shared/app.js:234` | 亮度调制参考值 |
| `SAT_DETAIL_LO` | 0.72 | `shared/app.js:235` | 调制下限 |
| `SAT_DETAIL_HI` | 1.12 | `shared/app.js:236` | 调制上限 |
| `SAT_TINT` | 0.28 | `shared/app.js:237` | 分层设色叠加比例（卫星下大幅压低） |
| `SAT_SHADE_LO` | 0.34 | `shared/app.js:238` | 晕渲暗面保留亮度（比地图 0.42 更暗 ⇒ 更立体） |
| `SAT_SHADE_HI` | 0.94 | `shared/app.js:239` | 晕渲亮面上限（地图为 0.70） |
| `SAT_SLOPE_DARK` | 0.14 | `shared/app.js:240` | 坡度压暗最大幅度 |
| `SAT_CONTOUR` | 0.35 | `shared/app.js:241` | 卫星下等高线不透明度系数 |

其它卫星专属：水色处理关闭 `(1.0-uSat)`（`shared/app.js:273`）；设色叠加强度 `uTint·mix(1, SAT_TINT, uSat)`（`shared/app.js:279`）。

> ⚠️ 注释与数值不一致：`shared/app.js:278` 写「卫星模式：分层设色只做 **32%** 的轻微叠色」，而实际常量 `SAT_TINT = 0.28`（28%）。以常量为准。

### 3.6 地形参数调参速查

| 想要的效果 | 调哪个 | 往哪调 | 范围 |
| --- | --- | --- | --- |
| 平原不呆板、山更立体 | `uVex` | ↑ | 1–60，默认 24 |
| 设色更浓 / 更淡 | `uTint`（滑杆） | ↑ / ↓ | 0–1，默认 0.80 |
| 晕渲更硬 / 更平 | `uShade`（代码常量） | ↑ / ↓ | 默认 1.0 |
| 底图更锐 / 更糊 | `uBias` | ↑（趋 0）/ ↓ | 默认 -0.85 |
| 等高线更疏 / 更密 | `uContour` | ↑ / ↓ | 默认 100（粗线 = ×5） |
| 远处更朦胧 | `uFogDensity` | ↑ | 默认 0.00009，上限 0.55 |
| 山体阴影方向 | 日照滑杆 | 0–360 | 默认显示 315 |

---

## 4. 图钉（pin）视觉规范

**结论：图钉是「贴地环组 + 竖向锥球 + 加色光晕/光柱」三层结构；整体随镜头距离线性放大（`s = dist/150`），高度按车程档分 4 档，等级只改头球大小与光强。**

### 4.1 部件几何表

| 部件 | 几何 | 参数 | 位置 | 行号 |
| --- | --- | --- | --- | --- |
| disc 底盘 | `CircleGeometry` | 半径 **0.62**，24 段 | y=0.05，绕 X 轴 -π/2 平贴 | `shared/app.js:1531,1524-1527` |
| cone 光锥 | `ConeGeometry` | 底半径 **0.34**，高 **0.9**，16 段；`scale.y = H/0.9`，`rotation.x = π`（尖端朝下） | y = H/2 | `shared/app.js:1527,1516-1518` |
| 头球 head | `SphereGeometry` | 半径 **0.30**，20×14 段；`scale.setScalar(lv.head)` | y = `tier.height` | `shared/app.js:1528,1522-1523` |
| halo 光晕 | `Sprite` + `HALO_TEX` | `scale.setScalar(lv ? 4.2·(0.9+0.1·lv.head) : 4.2)` | y = `tier.height` | `shared/app.js:1559-1532` |
| ring 内环 | `RingGeometry` | 内径 **0.85**，外径 **1.12**，40 段 | y=0.06，平铺 | `shared/app.js:1529,1533-1536` |
| ring2 外环（5A） | `RingGeometry` | 内径 **1.38**，外径 **1.66**，48 段 | y=0.07，平铺 | `shared/app.js:1530,1539-1543` |
| beam 光柱 | `CylinderGeometry` | 顶半径 **0.12**，底半径 **0.30**，高 1，12 段，**开口**（`openEnded=true`） | y = `tier.height/2`，`scale.y = tier.height` | `shared/app.js:1532,1544-1548,2353` |

**锥体实际高度**：`H = max(1.2, tier.height − 0.55)` ⇒ A=2.85、B=2.05、C=1.45、D=1.20（世界单位 km）。

**头球大小系数**（只对有等级的景区生效）：5A 1.45 / 4A 1.22 / 3A 1.06 / 2A 1.00 / 1A 1.00 / 未评级 1.00（`shared/app.js:1463-1436,1523`）。

**光晕尺寸系数**：有等级 = `4.2·(0.9+0.1·head)` ⇒ 5A **4.389**、4A **4.292**、3A **4.225**、2A/1A **4.200**；无等级 **4.200**。

### 4.2 随缩放变化的公式

| 量 | 公式 | 值示例 | 行号 |
| --- | --- | --- | --- |
| 图钉整体缩放 | `s = state.cur.dist / 150` | 全景 dist=1200 ⇒ **8×**；最近 dist=26 ⇒ 0.173× | `shared/app.js:1650-1620` |
| 贴地高度 | `p.g.position.z = p.world.z · state.vex` | 与地形夸张同步 | `shared/app.js:1651` |
| 头球世界高度 | `hz = wp.z + tier.height · (dist/150)` | 用于标签与遮挡的屏幕投影 | `shared/app.js:2311` |
| 标签落位候选 | 上 14 px / 下 14 px / 右 12 px / 左 12 px，间隙 `LBL_GAP=2` | 四候选全占 ⇒ 隐藏标签 | `shared/app.js:2346,2319-2324,2335` |
| 屏幕遮挡圆 | `r = min(40, max(4, abs(Δs.x)))`，判据 `(r+o[2])·1.1` | 密度高时自然只剩高等级 | `shared/app.js:2316-2292` |
| 标签尺寸 | `offsetWidth/offsetHeight` 实测 | — | `shared/app.js:2342` |

### 4.3 透明度 / 高亮公式

`pulse = 0.5 + 0.5·sin(performance.now()/380)`（`shared/app.js:2374`）。

| 部件 | 选中时 | 未选中时 | 可见性 | 行号 |
| --- | --- | --- | --- | --- |
| halo 光晕 | `0.55 + 0.45·pulse` | 等级 `glow`（5A .34 / 4A .20 / 3A .10 / 2A·1A·未评级 0） | 选中 or `glow>0` | `shared/app.js:2377-2347` |
| ring 内环 | `0.35 + 0.45·pulse` | 有等级 0.62；无等级 0 | 选中 or 有等级 | `shared/app.js:2379-2349` |
| ring2 外环 | `0.30 + 0.40·pulse` | 0.50 | 恒可见（仅 5A 有此件） | `shared/app.js:2381` |
| beam 光柱 | `0.16 + 0.14·pulse` | 0 | 仅选中 | `shared/app.js:2382-2352` |
| head 头球 emissive | `0.9 + 0.7·pulse` | 0.45 | — | `shared/app.js:2385` |
| 标签 opacity | 1 | 0.92 | — | `shared/app.js:2370` |

### 4.4 LOD 闸门（缩放分级）

| 数组 | 值（5A/4A/3A/2A/1A/未评级） | 含义 | 行号 |
| --- | --- | --- | --- |
| `LV_GATE` | `[1e9, 1e9, 900, 620, 420, 420]` | 各级**图钉本体**出现的最大镜头距离 | `shared/app.js:2299` |
| `NAME_GATE` | `[380, 380, 300, 250, 210, 210]` | 各级**名称**出现的最大镜头距离 | `shared/app.js:2329` |
| `LV_Z` | `[500, 400, 300, 200, 150, 100]` | 标签 z-index | `shared/app.js:2300` |

- 5A/4A 任何距离都出现；3A ≤900 km；2A ≤620 km；1A/未评级 ≤420 km。
- 名称另设更严闸门；未到闸门时若有等级徽标则只显徽标（`.lbl.lvlonly`），无等级则整个标签隐藏（`shared/app.js:2332-2307`）。
- 占位优先级：当前站 > 等级(5A→未评级) > 车程档(A→D) > 车程近（`shared/app.js:2302-2275`）。

### 4.5 车程分档高度系数

| 档 | `tier.height` | 锥高 `H` | 说明 |
| --- | --- | --- | --- |
| A | 3.4 | 2.85 | 图钉最高 |
| B | 2.6 | 2.05 | — |
| C | 2.0 | 1.45 | — |
| D | 1.5 | 1.20（下限 1.2 生效） | 图钉最矮 |

数据源：`regions/<code>/spots.json.tiers.*.height`（`shared/app.js:1535,1522,2280,2353`）。

---

## 5. 底图三态

**结论：代码里底图有 3 种 kind，但 UI 只有「地图 / 卫星」两态；地图态实际加载的是「干净底图」，只有当干净底图缺失时才退回带路带字的 OSM 栅格。**

| kind | 资产 | 内容 | UI 可见性 | 视觉差异 | 行号 |
| --- | --- | --- | --- | --- | --- |
| `clean`（**默认**） | `atlas_clean.jpg` → `window.__ATLAS_CLEAN` | 构建期用 OpenFreeMap 矢量瓦片重渲染，**只画 water / waterway / landcover / landuse / park，不画路、不画字** | 地图态默认 | 无路无字 ⇒ 公路网与路名完全来自矢量图层，可独立开关；设色可读性最高 | `shared/app.js:34,1116-1119`；生成 `build/make_cleanbase.py` |
| `map`（**兜底**） | `atlas.jpg` → `window.__ATLAS` | OSM 原始栅格，**自带道路与文字** | 仅当 `atlas_clean.jpg` 缺失时 | 与公路网图层重复（栅格路 + 矢量路双份），且文字烘焙进底图无法单独关 | `shared/app.js:33,1118,1125`；`shared/build.py-93` 打印告警 |
| `sat` | `atlas_sat.jpg` → `window.__ATLAS_SAT` | Esri World Imagery 原始影像，未经像素修补 | 顶栏「🛰 卫星」分段按钮 | 影像为主：饱和 1.38 / 增益 1.06 / 晕渲 0.34–0.94（比地图更立体）/ 设色仅叠 28% / 等高线减到 35% / 不做水色处理 | `shared/app.js:38,1135-1141`；参数 §3.5 |

补充事实：

- 同一时刻**只驻留一张底图纹理**，切换时 `dispose()` 旧的（`shared/app.js:1142-1130`）。
- 「底图影像」复选框（`shared/index_template.html:74`）控制的是 `uBase`（是否用底图参与着色），**不是**切换底图种类（`shared/app.js:1173-1164`）。
- 卫星模式关掉公路网，画面改动 <2%（影像自带路，且「抹除路网」方案已废弃，`regions/<code>/assets/atlas_sat_noroads.jpg` 不参与构建）；开公路网改动 >8%（`build/verify_basemap.mjs:209,220`）。
- 干净底图硬判据：`5632×6656`、无深色像素（`minLum > 150`）、OSM 栅格公路色占比 <0.05%（`build/verify_basemap.mjs:174-181`）。
- 矢量无路无字底图的**生成脚本**是 `build/make_cleanbase.py`（依赖 cv2/numpy/PIL）；卫星图 `build/make_basemaps.py`；OSM 栅格 `build/fetch_tiles.py`。

---

## 6. 迁移到新区域时必须重算 / 替换的量

**结论：地形、光照、图钉几何、UI 主题这四类可直接照搬；档位边界、车程模型、默认取景距离、标签阈值必须按新区域重算。**

| 量 | 本区域值 | 换区域怎么算 / 从哪取 |
| --- | --- | --- |
| 分层设色 8 档边界与 hex | 2/50/150/300/500/800/1100/1400 m，8 组 RGB+hex | 按新区域**高程直方图**重划（低平区档密、高山区档疏）；同步改 `shared/app.js:258-241` + `shared/index_template.html:84-93,95` |
| 车程分档区间/色/高度 | A≤1.5h `#f4a261` H3.4；B 1.5–3h `#2a9d8f` 2.6；C 3–4.5h `#4d8fce` 2.0；D 4.5–5h `#9a6fb8` 1.5 | 改 `regions/<code>/spots.json.tiers` 的区间/文案/高度/色，并同步 `shared/app.css:6` 与模板 `:50-53`、`:84-87`（共 4 处） |
| 车程模型 | `driveMin = 46.358 + 0.6666·km`（R²=0.9815, n=1005） | **重新最小二乘拟合** a/b（拥堵、高速密度、换乘方式都变）；拟合代码 `build/merge_spots.py:147-162`；写入 `meta.merge.driveModel` |
| 车程分档计数 | A 268 / B 969 / C 907 / D 434 | 新数据必变（仅影响文案与验收断言） |
| 默认取景距离 | `PANO_DIST=1200`，`PANO_DLAT=-0.6`，`PANO_PITCH=0.74` | 按 `可视范围 ≈ 0.828·dist` 重算，使俯视能看全；`shared/app.js:116,98-100`；`ZOOM_REF = PANO_DIST` 随之变 |
| 缩放距离夹取 | `[26, 1700]` km | 随图幅尺度调整；`shared/app.js:1780,1761` |
| 公路 LOD 绝对阈值 | trunk {660,580}、primary {470,400}、secondary {330,265} | 按新区域路网密度重标定（`shared/app.js:551-542`） |
| 公路线宽随缩放 | `ROAD_MIN_HALF_PX=1.3`、`FLOOR=0.9`、`ZOOM_FAR=1080`、`ZOOM_NEAR=300`、`ZOOM_MIN=0.45` | 屏幕像素类参数可照搬；但 `ZOOM_FAR/NEAR` 是绝对 km，需随图幅换算 |
| 垂直夸张 | `uVex=24` | 按新区域高差重估（平原 8–15 / 丘陵 15–25） |
| 山名判定与阈值 | 后缀正则 `[山峰岭岗崖尖嶂崮岫]$`；局部极大值 ≥700 m；山系 9 km 取最高；海拔标签避让 14 km；最多 8 条 | **整块重写为新地区语言的山名规则**；阈值按山地密度调（`shared/app.js:1243,1338,1359,1369`） |
| 水系 LOD | `dist>620→rank0`、`>260→rank1`、否则 rank2 | 按视角尺度重标（`shared/app.js:977-967`） |
| 名称精简正则 | `PROVINCES` / `NAME_SUFFIX` / `GENERIC_ONLY` / `ADMIN_RE` / `NAME_FIX` | 中文定制，非中文地区必须整块替换（`shared/app.js:1253,1242,1243,1244,1274`） |
| 地名体量与层级分布 | 4666 条；省 9 / 市 48 / 县 359 / 镇 4250 | 新区域行政区划体量不同（`build/verify_layers.mjs:250-251`） |
| 地名候选位 | 省/市 13 个 `PLACE_OFFS`；县/镇 `[[0,0]]` | 取决于新区域图钉密度（`shared/app.js:752-744`） |
| 遮罩范围比例 | `outsideRatio = 0.5685 ± 0.002` | 取决于行政区形状，换区必变（`build/_probe_r90.mjs:158`） |
| 遮罩/海域/道路救援阈值 | `dOpenKm=4.0, dSeaKm=14.0, gradLoKm=45.0, gradHiKm=130.0, gateDilatePx=2, rescueInKm=12.0, rescueSeaKm=30.0`；道路 `rescueKm=150.0, dilatePx=3` | 随新区域海岸线/路网重算（`regions/<code>/assets/sea.json`/`mask.json`/`roadmask.json`） |
| 底图尺寸 | 干净底图 5632×6656，22 块 z10 瓦片 | 由瓦片范围与 z 级决定（`build/verify_basemap.mjs:174`、`regions/<code>/assets/atlas.json`） |
| 景区等级体系与色 | 5A–1A（5A `#ffd23f`、4A `#ff6b5e`、3A `#4cc9f0`、2A `#9fb3c8`、1A `#7d8b99`），153/711/454/86/1 处，无等级 1173 | 新区域等级数量、命名（如「5A」体系是否适用）、色板可沿用但必须同步 `shared/app.js:1463-1436` 与 `shared/app.css:262-264` |
| 图钉头球系数 | 5A 1.45 / 4A 1.22 / 3A 1.06 / 2A·1A 1.00 | 可照搬；若新区域等级档位不同（如 5A/4A/3A 三档）需重排 |
| 5A 双环验收断言 | `ring2 === fiveA` | 等级体系变了必须改这条断言（`build/verify_iso.mjs:574`） |
| 太阳方位角默认 | 滑杆 315°，但初值 uSun ≈216°（见 §3.3） | 换区域后建议**统一成同一个值**再出图，别留两套 |
| 外链城市 slug | 兜底 `https://you.ctrip.com/sight/shanghai2.html` | 换城市 slug（`shared/app.js:1936`） |
| 单位口径 | 世界坐标 km，但去重阈值注释写「米」 | 新项目先定死一套单位再定阈值，否则 8000 会大 1000 倍（`shared/app.js:2425`） |
| 帧时上限 | 软件 GL 下 `msOn < 2500` ms | 取决于新机器与新底图尺寸（`build/verify_layers.mjs:161`） |
| 写死地名的断言 | 黄山>800 m、外滩<60 m、G2/G60/G15、齐云山 1 条、丽水/台州南缘等 | 全部替换为新区域的等效断言 |

**可直接照搬（无需重算）**：地球常量 `R_EARTH=6371.0`/`EARTH_CIRC=40030.173`（`shared/app.js:44`）；相机 `PerspectiveCamera(45,1,1.5,9000)`（`shared/app.js:111`）；`TOP_PITCH=π/2`/`TOP_EPS=0.02`（`shared/app.js:114-91`）；缩放档位 `[0.5,1,1.5,2,3,5,8]`；标签落位与去重阈值（`LBL_GAP=2`、上下 14 px/左右 12 px、`DUP_PX=60`）；图钉几何常量；UI 主题 token；公路 4 级配色；`LV_GATE`/`NAME_GATE`/`LV_Z`（若等级体系不变）。

---

## 7. 本文件的未验证项

**结论：以下内容只来自源码与无头浏览器像素判据，没有任何肉眼观感复核；新项目必须真机过一遍。**

1. **无肉眼复核**：本仓库所有视觉判据来自无头 Edge + SwiftShader（`--use-gl=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`，视口 1440×900，等 `window.__READY`），**没有真机观感结论**（调研 §10.2 第 18 项）。本文件的所有「视觉差异」描述都是从代码逻辑推出的，不是看到的。
2. **太阳方向不一致未裁决**：滑杆默认 315° vs 着色器初值 ≈216°（§3.3）。实际出图用哪个方向、观感如何，未验证。
3. **卫星模式注释与常量不符**：`shared/app.js:278` 写 32%，常量 `SAT_TINT=0.28`（§3.5）。以常量为准则，但观感未复核。
4. **分层设色 hex 是人工换算**：图例 hex（`shared/index_template.html:84-93`）与着色器 RGB（`shared/app.js:258-241`）是两份手写定义，逐档换算由本文件核对，**未经浏览器像素取样复核**是否完全一致。
5. **图钉几何的世界单位**：所有半径/高度（0.62 / 0.34 / 0.30 / 0.85–1.12 / 1.38–1.66 / 0.12–0.30）都以「世界单位 = km」参与缩放（`s = dist/150`），实际屏上尺寸随镜头变化，**未在真机上量过**实际像素直径。
6. **光晕/光柱的加色混合观感**：`AdditiveBlending` 的实际亮度依赖背景底图，未做不同底图下的对比复核。
7. **`uFogDensity=0.00009` 与上限 0.55** 的雾感强度未复核（雾几乎不可见还是明显，需真机）。
8. **`uShade=1.0` 无 UI 控件**：晕渲强度只能改代码，改动后的观感无历史验收数据。
9. **three.js 版本未找到**：压缩产物里 `REVISION` 是导出别名（调研附录）。本文件所有 WebGL 行为假定与仓库内那份一致。
10. **行号会漂移**：本文件行号以 2026-12-18 磁盘内容为准；`shared/app.js` 顶部注释显示 r93 工作态（非 r92 收口态），后续改动会使行号偏移。
11. **`shared/app.js:549` 是过期注释**（写「默认全景 dist≈760」，实际默认 1200），本文件未采用该值；引用时勿当事实。
12. **文字层压住图钉**（§1.1）未在真机上确认是否影响可读性。
13. **`.pkhover` 几何兜底**（山名 hover 提层）依赖像素重叠判定，`shared/app.js:1414-1413` 的阈值行为未做边界用例复核。
