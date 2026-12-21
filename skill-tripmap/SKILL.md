---
name: tripmap
description: "为任意指定区域快速复刻一张单文件 WebGL 旅行地图的完整制作标准：数据来源与字段口径、墨卡托与世界坐标模型、渲染分层、配色、标签与注记、图钉与 UI 布局、验收门禁、部署上线。当用户要求做旅行地图 / 把某地区景区做成地图 / 复用移植旅行地图 / 给新区域复刻 tripmap 时 use this skill。"
---

# tripmap —— 旅行地图制作标准（单文件 WebGL）

本 skill 是 `F:\soft\00selfmade\Flux_3Dtripmap`（上海及周边旅行地图，产物 = 一个自包含 HTML）的**可迁移标准**。
目标是：在**换一个区域**时，按同一套口径快速复刻出规格一致、门禁可过、可直接上线的旅行地图。

> 事实来源：本仓库 `F:\soft\00selfmade\Flux_3Dtripmap` 的**当前代码与数据**，逐条带 `文件:行号`。
> 所有视觉结论均来自**无头 Edge + SwiftShader 渲染**，**未经肉眼观感复核**——换区域后请补一次人工看图。

> **多区域仓库布局（2026-12-19 P2 起）**：共享层 `shared/`（`index_template.html`、`build.py`、`app.js`、`app.css`、`vendor/three.min.js`）；每个区域一个 `regions/<code>/`（`region.json` 区域参数 + `spots.json` 景点 + `assets/` 资产）；产物 `dist/<code>/index.html`；打包命令 `python shared\build.py <code>`。区域代码命名规范见 `docs/naming-convention.md`（现有：`sh` = 上海周边、`henan` = 河南）。下文出现的 `build/*` 仅指上海版的数据抓取/生成脚本（输出 `regions/sh/assets/` 与 `regions/sh/spots.json`；运行时与构建已统一到 `shared/`）；**新区域一律走 `shared/` + `regions/<code>/`**，区域差异写进 `regions/<code>/region.json`（注入为 `window.__CFG`），不要在 `shared/app.js` 写死常量。

## 0. 先读这 4 个 reference（按需深入，不要凭记忆写）

| 文件 | 什么时候读 |
| --- | --- |
| `references/data-and-pipeline.md` | 拉数据、定字段口径、写合并/去重/车程拟合脚本、算坐标范围 |
| `references/visual-spec.md` | 调渲染层、分层设色、晕渲、等高线、图钉造型与配色 |
| `references/labels-and-ui.md` | 做地名/水系/山名/路名注记、等级闸门、图层面板与顶栏、交互手势 |
| `references/gates-and-porting.md` | 建验收门禁、部署上线、以及**换区域必须重算的量**总表 |

配套脚本（在本 skill 目录 `scripts/` 下）：

| 脚本 | 用途 |
| --- | --- |
| `scripts/fit_view.mjs` | 给新区搜「正俯视且所有景点都在视口内」的默认相机（lon/lat/dist/bearing） |
| `scripts/check_shortnames.py` | 校验景区简称规则：该剥的通用后缀剥了没、该保留的（`保护区`）保留没、有没有被截坏 |
| `scripts/probe_smoke.mjs` | 冒烟验收：页面能开、无 JS 异常、图层面板与等级图例结构完整、默认相机可读 |

## 1. 产物形态（不可改）

- **一个自包含 HTML**：`index.html` 内联 CSS + three.js + 全部 JSON 数据 + base64 位图，双击即用、无服务端。
- 体积量级：本区域 28.27 MB（其中 base64 底图 2.87 MB、高程 0.24 MB、照片 76 张）。换区域后照片与矢量数据决定体积。
- 构建方式：模板占位符替换 —— `/*CSS*/` `/*DATA*/` `/*THREE*/` `/*APP*/`。多区域仓库里由 `python shared\build.py <code>` 完成（模板 `shared/index_template.html`，运行时 `shared/app.js` + `shared/app.css`，区域参数 `regions/<code>/region.json` 注入为 `window.__CFG`）。
- 依赖：**只有 three.js**（内联）。探针用 `playwright-core` 驱动**无头 Edge**（不要用 Chrome）。

## 2. 执行顺序（10 步，每步都有验收判据）

### 第 1 步 定区域边界与内容范围
- 先确定「图幅范围」（瓦片 bbox）→ 高程网格的 `lon_left/lon_right/lat_top/lat_bot` 就是全局坐标系原点与边界。
- 再确定「内容范围」（实际有景点的经纬度包围盒）→ 两者**不一致**，默认取景必须按**内容范围**居中。
- 判据：`regions/<code>/assets/elev.json` 的 4 个边界值与 `regions/<code>/spots.json` 里景点经纬度的 min/max 都要落盘。

### 第 2 步 拉数据（来源见 `references/data-and-pipeline.md` §2）
| 数据 | 来源 | 产物 |
| --- | --- | --- |
| 高程 | AWS terrain-tiles terrarium（`elev = R*256+G+B/256-32768`） | `assets/elev.json`（base64 网格） |
| 底图 | Esri World Imagery（卫星）+ 自制无路无字矢量底图 | `atlas.jpg` / `atlas_clean.jpg` / `atlas_sat.jpg` |
| 公路 | OpenFreeMap transportation 层 z10（secondary/primary/trunk/motorway） | `assets/roads.json` |
| 地名 | 阿里云 DataV GeoAtlas（省/市/县）+ OpenFreeMap place=town（镇） | `assets/places.json` |
| 路名/水系名 | 由上述矢量派生（路名 spacing 0.32°；水系 z10 全网格 + z12 重点补采） | `assets/road_labels.json`、`assets/water_labels.json` |
| 景区名录 | 文旅部/省文旅厅 A 级名录 + 携程 POI（BD09→WGS84） | `regions/<code>/spots.json`、`assets/ctrip_poi.json` |

### 第 3 步 数据管线（合并 → 等级 → 去重 → 车程 → 简称）
1. **合并**：多来源合并到 `regions/<code>/spots.json`（根是 dict：`meta` / `tiers` / `spots`）。
2. **等级合入**：官方名录给 `level`，其余为 `null`（**无等级是多数**，UI 必须兜住 null）。
3. **去重**：4 阶段（初筛 / 归一 / 近邻 / 最终），阈值口径见 reference §6.7。
4. **车程拟合**：`driveMin = a + b × 直线距离(km)`，**必须在新区域重新拟合**（本区域 a=46.358、b=0.6666、R²=0.9815、n=1005）。固定项 a 是拥堵/换乘经验值，直接搬会整体偏移。
5. **车程分档** `tiers`：A/B/C/D 四档，区间与文案按新区域改；**色值要三处同步**（数据层 `tiers` + CSS 变量 `--a/--b/--c/--d` + 图例文案）。
6. **简称清洗**：剥通用后缀（`景区/风景区/风景名胜区/旅游景区/…`），**但 `保护区` 必须保留**（`上海崇明东滩鸟类国家级自然保护区` 只能剥成完整名，不能截成「…国家级自然」）。改完用 `scripts/check_shortnames.py` 复核。

### 第 4 步 坐标与投影（照抄公式，别改单位）
```
R_EARTH = 6371.0 km        EARTH_CIRC = 40030.173 km
mercY(lat)   = ln(tan(π/4 + lat·π/360))
lonToU(lon)  = (lon+180)/360            latToV(lat) = 0.5 - mercY(lat)/(2π)
MW = (LON1-LON0)/360 · EARTH_CIRC       MH = (mercY(LAT_TOP)-mercY(LAT_BOT)) · R_EARTH
worldOfUV(u,v) = { x:(u-0.5)·MW,  y:(0.5-v)·MH,  z: elev/1000 }     ← 单位 km
camera = PerspectiveCamera(45, 1, 1.5, 9000)   ← FOV 45°，far 9000 km
state.cur.dist = 相机到目标的距离，单位 km
```
- **`dist` 与世界坐标同为 km**，但去重阈值那段历史代码把世界坐标当**米**用（`DUP_M_*`）——这是本仓已知的口径矛盾，新项目要**在注释里写死一套单位**。

### 第 5 步 默认取景（开页即「俯视 + 全景」）
- `pitch = π/2`（正俯视）时地面可视高度 ≈ `2·dist·tan(22.5°) = 0.828·dist`；可视宽度 = 高 × 视口宽高比。
- **默认距离**：取到「所有景点都在视口内且四边留白 ≥ 24px」的最小 `dist`，向上取整到 50 km 倍数；本区域 = **1200 km**。
- **默认中心**：经度取图幅经度中点；纬度取**内容纬度范围中点**（不是图幅中点偏置——按图幅中心取会把最北景点切出视口）。
  - 口径提示：`scripts/fit_view.mjs` 反推的是**内容**包围盒中心（经度+纬度都按内容算），与这里「经度按图幅、纬度按内容」差 0.3~0.5°。两者都能把全图装进视口；本项目取图幅经度中点，是为了让默认视角与「全景」按钮保持一致。
- **默认锁定**：`topLock = true`（俯视锁定开，右键拖动不破坏正俯视），顶栏按钮显示「⤒ 恢复视角」。
- 换区域**必须重跑** `scripts/fit_view.mjs` 求这组值，不要照搬 1200 / 30.67。
- 缩放按钮的 `1×` 必须等于默认视角距离：`ZOOM_REF = 默认 dist`。

### 第 6 步 渲染与视觉
照 `references/visual-spec.md`：地形网格 → 底图 → 分层设色（8 档色带，`uTint` 0.80）→ 晕渲（`uShade` 1.0，太阳方位 315°）→ 等高线（100/500 m）→ 垂直夸张（`uVex` 24）→ 区域遮罩 → 公路网 → 标签层 → 图钉层。**色值改一处就要同步三处。**

### 第 7 步 标签与注记
照 `references/labels-and-ui.md`：四类文字图层 + 景区名称标签层；等级闸门 `LV_GATE`、名称闸门 `NAME_GATE`、z-index 序 `LV_Z`、四向避让与遮挡隐藏规则。

### 第 8 步 图钉与 UI
图钉 = 底盘 + 光锥 + 头球 + 光晕 + 环（5A 双环）+ 光柱；高度按车程分档、颜色按景区等级。UI：顶栏按钮 + 右侧图层面板（底图模式分段 / 地名分级 / 4 个图层开关 / 景区等级图例 / 海拔分档 / 图钉层级）+ 侧栏列表 + 详情面板。

### 第 9 步 打包与冒烟
`python shared\build.py <code>`（默认输出 `dist/<code>/index.html`；上海版 `sh` 自 P4 2026-12-20 起同样走此命令）→ 单文件 HTML → 立刻跑区域探针（河南：`node build_hn\probe_hn.mjs`；通用冒烟：`scripts/probe_smoke.mjs`）确认能开、无异常。

### 第 10 步 门禁与上线
照 `references/gates-and-porting.md`：先跑专项探针，再跑全量门禁（每步一个探针，日志分目录落盘，末尾 `ALLDONE` 标记），**全绿**才部署。

## 3. 验收门禁（判据怎么写）

- 探针 = `playwright-core` 驱动**无头 Edge**：`file:///` 加载产物 → 等 `window.__READY === true` → 用 `page.evaluate` 读 `window.__app.*` 取真实状态 → 输出 `[PASS]/[FAIL]` 明细到文件。
- **判据读法**：看日志正文 PASS/FAIL 计数，**不看 exit code**（探针失败时故意 exit 1）。
- 每轮至少要有：**专项探针（本次改动的需求）** + **全量门禁（既有回归）**。
- 可用的 `window.__app` 接口：`state.cam/cur`、`view.isTopDown()/locked()`、`screenOf`、`projectGeo(lon,lat)`、`pinScreen(id)`、`worldOfSpot`、`layers.*`、`select(id)`。
  - **`projectGeo` 与 `pin.screen` 的区别**：`pin.screen` 受**等级闸门 `LV_GATE`** 影响（默认全景距离下只有 5A/4A 图钉有坐标），判「取景是否看全」必须用 `projectGeo` 投影**全部景点**。
  - 页面内探针**不能引用模块作用域变量**（`pins` / `SPOTS` 不在 `window` 上），要用 `window.__app.*`。
  - `document.elementsFromPoint()` 返回该点下全部元素，`elementFromPoint()` 只返回最上层。

## 4. Windows (win32) 平台说明
- Shell = PowerShell 7；用 `$env:TEMP`，**不要** `/tmp`；Python 用 `py` 或 `python`，**不要** `python3`。
- 探针固定用 Edge：`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`（**不要用 Chrome**）。
- 无头渲染参数：`--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --allow-file-access-from-files --hide-scrollbars --force-device-scale-factor=1`；视口 1600×950。
- 大 JSON（高程 base64、地名、spots）**不要整行进上下文**；用 Python 只取需要的键。

## 5. 部署到 MCode / WorkBuddy（skill 自身）

- 本 skill 源目录：`F:\soft\00selfmade\Flux_3Dtripmap\skill-tripmap\`（`SKILL.md` + `references/` + `scripts/`）。
- Minimax（MCode）部署目录：`D:\Users\Duanyi\.minimax\skills\tripmap\`（**目录名必须 = frontmatter 的 `name`** = `tripmap`；源目录名 `skill-tripmap` 是仓库内的存放名，故意与技能 id 不同）。
- WorkBuddy 部署目录（2026-12-21 起）：`C:\Users\Duanyi\.workbuddy-ai\skills\tripmap\`（同样目录名 = `tripmap`；从源目录整目录复制，新会话启动后生效；与 Minimax 部署副本保持同步）。
- 校验：`node D:\Users\Duanyi\.minimax\.builtin-skills\skill-creator\scripts\lint-skill.js D:\Users\Duanyi\.minimax\skills\tripmap`（**在部署目录上跑**；源目录名不匹配会报 name≠dir）。
- 地图产物上线：`python build\deploy_aiec.py` → `python build\_purge_cf.py` → 线上回读比 sha256（剔除 Jetpack `<link rel="EditURI">` 与 Cloudflare beacon）。
- **路径口径**：reference 与脚本里出现的 `F:\soft\00selfmade\Flux_3Dtripmap\...` 是**本仓库的落盘位置**；换区域或换仓库时把仓库根替换掉即可（脚本对输入文件都是参数化的，没有硬编码）。

## 6. 换区域必须重算的量（**别照搬**）

| 量 | 本区域值 | 换区域怎么办 |
| --- | --- | --- |
| 图幅 bbox / 高程网格 | lon 115.664–123.398, lat 27.372–35.174 | 重拉瓦片重算 |
| 车程模型 a / b | 46.358 / 0.6666 min per km | **重新最小二乘拟合** |
| 默认视角 dist / 纬度中心 | 1200 km / 内容纬度中点 | 跑 `scripts/fit_view.mjs` |
| 车程分档区间与文案 | ≤1.5h / 1.5–3h / 3–4.5h / 4.5h+ | 按当地交通重划 |
| 等级闸门 `LV_GATE` / `NAME_GATE` | `[1e9,1e9,900,620,420,420]` / `[380,380,300,250,210,210]` | 按图幅大小与密度重调 |
| 去重阈值 | 250 m / 同名 / 归一名 | 按数据密度重调 |
| 图钉分档高度、等级色 | A 3.4 / B 2.6 / C 2.0 / D 1.5；5A `#ffd23f` 等 | 保留结构，色值可调 |
| 简称后缀表 | 剥 16 类通用后缀，**保留 `保护区`** | 通用表可复用 |

## 7. 已知坑（踩过的，别再踩）

1. **`q` 字段是死字段**：数据层写了检索关键词，但前端 `queryHit` 只匹配 `name/en/city/tag/area/spot`；要用就改 `queryHit` 一处。
2. **单位口径矛盾**：世界坐标是 km，去重阈值那段按 m 写。
3. **默认视角按图幅中心取景会切掉最北/最南景点**：必须按内容范围居中 + 算 dist。
4. **全景距离下只显示 5A/4A 图钉**（`LV_GATE`），这是渐进显示的设计，不是 bug；判「看全」要用 `projectGeo`。
5. **高程网格曾出现南北镜像 / 底图与高程不同批瓦片 / `lon_right` 取错边界**——拉完必须抽检四角与一条经线。
6. **省名有两套写法**（`prov_浙江` 与 `prov_zhejiang` 并存）——按 `src` 统计会漏，新管线在末端统一枚举。
7. **重跑名录管线会让繁体名回来**：繁简归一（`q` 字段那步）没补到 `dedupe_spots_pass2.py`。
8. **无头渲染 ≠ 肉眼观感**：判据全绿也要人眼看一遍俯视全景与近景。

## 8. 交付物清单（一次完整交付应有）

- [ ] 单文件 HTML 产物 + 构建脚本
- [ ] 数据层 `spots.json`（含 meta/tiers/spots）+ 各资产 JSON
- [ ] 专项探针 + 全量门禁脚本 + **本轮门禁日志**（分目录落盘）
- [ ] 简称规则校验输出、车程拟合参数与 R²
- [ ] 部署后**线上回读** sha256 比对记录
- [ ] 一份 handoff 文档（背景 / 目标 / 进度 / 裁决 / 验证终值 / 下阶段建议，数值盘上回读）+ 一句话接力 prompt
