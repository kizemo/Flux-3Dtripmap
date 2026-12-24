# handoff-2026-12-24-n31-round6-sketch-default.md

> **N31「手绘版默认视图 + 手绘路网 + 省级高速名 + 5A 手绘图标」round6 · 完整交接（自带全文，新会话无需回翻派工书）**
> 状态：**代码已改完 / 构建已完成 / 门禁待最终确认；本轮末尾按白名单提交并推送并部署**（部署已获当轮授权）。
> 上一棒：`docs/handoff-2026-12-24-n30-sketch-round5.md`（N30 round5 手绘调参，已上线 round4/round5 之前的版本）。

## 1. 背景与本轮目标

用户 2026-12-24 晚给出 5 条修改意见（针对 N30 round5 的线上版本）：

1. 省级地图不要显示高速公路的名称，改显示「高速」；
2. 手绘版里路线（路网）也要改成手绘风格；
3. 切到市级地图后，5A 级景区按目的地最有代表性的照片绘制手绘景点图标，替代原图标；
4. 默认显示手绘版视图（手绘按钮调整到第一位）；
5. 改完后 commit / push / 部署，并优化 GitHub README，插入有代表性的截图。

本轮对应内部编号 **N31 round6**（接在 N30 round5 之后）。

## 2. 本轮结论（逐条对应用户意见）

| 用户意见 | 实现 | 证据 |
| --- | --- | --- |
| ① 省级地图高速只写「高速」 | `roadLabelGenericMode()`：全国模式下「省级视图且非地市视图」时，所有 `motorway` 路名文本替换为「高速」；国道 / 省道 / 全国总览 / 地市视图仍显示真实路名 | 探针 L2（省级视图 motorway 路名集合 == {「高速」}） |
| ② 手绘版路网改手绘风 | 路网着色器新增 `uSketch` 开关：手绘模式下沿路法向做低频值噪声抖动（幅度按屏幕像素折算，任何缩放下观感一致）+ 线宽随噪声起伏；地图 / 卫星模式 `uSketch=0` ⇒ 像素零改动 | 探针 L3 / L3b（手绘全为 1、地图全为 0） |
| ③ 地市视图 5A 手绘景点图标 | 新增 359 张手绘图标（按地物类型分类绘制：山 / 塔 / 寺 / 湖 / 湿地 / 沙漠 / 长城 / 桥 / 博物馆 …，右下角一枚朱红印章写代表字），进地市视图时按需加载 `data/spoticons.js`，用 DOM 叠层贴在景点真实位置，替代原 3D 图钉 | 探针 L4（图标已加载 + 地市视图内显示数 > 0） |
| ④ 默认手绘视图 | `regions/cn/region.json` 新增 `"baseMode": "sketch"` ⇒ 启动即手绘；顶栏按钮顺序改为「手绘 / 地图 / 卫星」，默认高亮手绘 | 探针 A1（按钮顺序 sketch,map,sat）、A3 / L1（初始高亮 + 模式 = sketch） |
| ⑤ 提交 / 推送 / 部署 + README 截图 | 白名单显式 `git add`（禁 `git add -A`）提交推送；`build/deploy_aiec.py --region cn` 部署；README 加「截图」区（全国手绘 / 省级手绘 / 地市 5A 图标 / 地图对照）并更新功能描述、数据来源与边界说明 | `docs/img/*.jpg`、本文 §7 |

## 3. 代码改动清单

### 3.1 `shared/app.js`（289,533 B）

- **默认底图**：`state.mapMode` 初始值 = `CFG.baseMode === 'sketch' ? 'sketch' : 'map'`（只有全国图 `region.json` 设了 `baseMode`，上海 / 河南单省版不变，仍默认「地图」）。
- **手绘路网抖动**（着色器）：`roadMaterial()` 新增 uniform `uSketch` / `uWobblePx`(1.15) / `uWobbleLenPx`(78)；顶点着色器加值噪声 `skHash21` / `skVNoise`，手绘模式下
  `p.xy += nUnit * ((n1-0.5) * amp)`（amp = 目标像素 × 每像素世界单位），线宽乘 `wVar = 0.78 + 0.44*n2`；`applyRoadPalette()` 切模式时同步 `uSketch`。
- **省级高速名**：`roadLabelGenericMode()` + `drawRoadLabels()` 内 `txt` 变量（高速 → 「高速」）。
- **5A 手绘图标**：
  - `build_cn/make_cn_spot_icons.py` 生成 → `regions/cn/assets/spot_icons.json`（359 张 72×72 PNG，base64 内联，2,714,791 B）；
  - 运行时 `data/spoticons.js` 懒加载分片（`window.__SPOTICONS_URL` / `window.__SPOTICONS_META`），`ensureSpotIcons()` 在进入地市视图时触发；
  - 渲染：**DOM 叠层**（`#spotIcons` 容器 + `<img>`，与标签同一套 `screenOf()` 定位，屏幕恒定 40 px，下移 12 px 避开文字标签）；同时保留 3D 精灵路径作兜底；
  - `updateSpotIcons()` 逐帧更新可见性 / 尺寸，并在地市视图内隐藏 5A 原 3D 图钉（head / cone / 墨线外壳）。
- **探针接口**：`__app.layers.spotIcons`（present / meta / count / sprites / ensure / cityActive / visible / spriteVisible / debug）+ `window.__n31`（mapMode / roadLabelGeneric / sketchRoads / wobblePx）。

### 3.2 `shared/index_template.html`

顶栏底图按钮顺序改为 `<button data-mode="sketch" class="on">🖌 手绘</button><button data-mode="map">🗺 地图</button><button data-mode="sat">🛰 卫星</button>`。

### 3.3 `shared/build.py`（31,384 B）

- 读取 `regions/cn/assets/spot_icons.json`（仅 national 模式）；
- 分片模式新增懒加载分片 `data/spoticons.js`（加入 `LAZY` 列表，带 `?v=<sha8>` 内容哈希），壳内写 `window.__SPOTICONS_META` / `window.__SPOTICONS_URL`；
- 单文件模式把 `window.__SPOTICONS` 内联进壳。

### 3.4 配置与生成器

- `regions/cn/region.json`：新增 `"baseMode": "sketch"`；
- `build_cn/make_cn_assets.py`：`gen_views()` 写 region.json 前补 `cfg["baseMode"] = "sketch"`（重新生成不会丢）。

### 3.5 新增资产

- `build_cn/make_cn_spot_icons.py`（47,181 B，worker 子会话产出，带 `--check` 自检）；
- `regions/cn/assets/spot_icons.json`（2,714,791 B，`{meta, icons}`，359 张）；
- `dist/cn/data/spoticons.js`（2,714,813 B，构建产物）。

## 4. 门禁（构建后本地 file:// 无头 Edge；数字盘上回读）

| 门禁 | 结果 | 日志 |
| --- | --- | --- |
| `reports/n30_probe.mjs` | 见 §4.1（新增 L1–L4 四项判别性断言） | `reports/_n31_logs/n30_probe.txt` |
| `reports/n30_style_probe.mjs` | 见 §4.1 | `reports/_n31_logs/n30_style_probe.txt` |
| 回归 n28 / n27 / n25 / n12 / n7 / n0 | 见 §4.1 | `reports/_n31_logs/*.txt` |

### 4.1 门禁结果（盘上回读，2026-12-24 23:45）

| 门禁 | 结果 | 日志 |
| --- | --- | --- |
| `reports/n30_probe.mjs` | **32/32 PASS** | `reports/_n31_logs/n30_probe.txt` |
| `reports/n30_style_probe.mjs` | **21/21 PASS** | `reports/_n31_logs/n30_style_probe.txt` |
| `reports/n28_probe.mjs` | **20/20 PASS**（ready 7978 ms） | `reports/_n31_logs/n28_probe.txt` |
| `reports/n27_probe.mjs` | **29/29 PASS**（ready 8231 ms） | `reports/_n31_logs/n27_probe.txt` |
| `reports/n25_probe.mjs` | **23/23 PASS**（ready 7865 ms） | `reports/_n31_logs/n25_probe.txt` |
| `reports/n12_probe.mjs` | **9/9 PASS**（ready 7982 ms） | `reports/_n31_logs/n12_probe.txt` |
| `reports/n7_probe.mjs` | **32/32 PASS**（ready 7846 ms） | `reports/_n31_logs/n7_probe.txt` |
| `reports/n0_probe.mjs` | **TOTAL=31 FAIL=0** | `reports/_n31_logs/n0_probe.txt` |

新增判别性断言（`n30_probe.mjs` 20 → 32 项）：

- **A1** 底图按钮顺序 = `sketch,map,sat`（手绘在第一位）；**A3** 初始高亮 = sketch；
- **L1** 启动默认底图 = 手绘（`mode/kind/sketch=1` + `body.sketch-mode`）；
- **L2** 省级视图高速路名集合 == {「高速」}（`roadLabelGenericMode()===true` 且 motorway 路名全部为「高速」）；
- **L3** 手绘模式路网 `uSketch` 全为 1；**L3b** 地图模式全为 0（地图 / 卫星像素零改动）；
- **F2** 深链地市视图生效（开封市 410200）；**L4** 地市视图 5A 手绘图标已加载（359 张）且显示数 > 0；
- 原有 K1–K6 / C1–C4 / E1–E3 / G1–G2 / H1 全部保持通过（切回地图后与基线色差 0.00，console error = 0）。

回归要求：探针**串行**跑（并发会 flaky）；执行器 `reports/run_n31_gates.py`。

## 5. 产物（盘上回读，2026-12-24）

- `dist/cn/index.html` 1,003,712 B；`dist/cn/data/` 81 个分片 / 34.0 MB（含新增 `spoticons.js` 2.71 MB，懒加载不进首屏）。
- `regions/cn/assets/spot_icons.json` 2,714,791 B（359 张，72×72 RGBA，PNG 3,967–8,588 B / 平均 5,642 B）。
- 图标原型分布：mountain 79 / town 41 / lake 37 / canyon 26 / museum 19 / river 18 / island 17 / pagoda 14 / garden 14 / forest 11 / temple 11 / tomb 10 / grotto 9 / wall 7 / desert 6 / gate 6 / generic 5 / yardang 5 / wetland 4 / karst 4 / panda 3 / desertfort 3 / waterfall 3 / glacier 2 / spring 2 / bridge 1 / canal 1 / volcano 1。

## 6. 与用户原话的一处偏差（重要，需知悉）

用户第 3 条要求「根据目的地**最有代表性的照片**绘制手绘景点图标」。本机 **无法访问照片来源**（实测 `commons.wikimedia.org` / `zh.wikipedia.org` / `pypi.org` 全部握手超时，只有 `www.aiec.fun` 可达），且全国图数据里 **没有照片资产**（`regions/cn/` 无 `photos.json`，详情卡为无图占位卡）。因此本轮实现的是：

- **按目的地地物类型**（名称 / 区域 / 标签关键词 → 29 类原型）逐张程序生成的手绘图标，右下角朱红印章写该景点的代表字（如 黄山→山、龙门石窟→窟、西湖→湖、故宫博物院→宫）；
- 属于「手绘风格化演绎」，**不是实拍照片的描摹**；
- 生成器 `build_cn/make_cn_spot_icons.py` 已按「有照片则用照片」的方向留好接口雏形（`Ctx` 绘制层），若将来能取到照片，可在同一管线里替换原型层。

README「需要知道的边界」已如实写明这一点。

## 7. 提交 / 推送 / 部署

- 白名单（显式 `git add`，禁 `git add -A` / `git add .`）：
  `shared/app.js`、`shared/index_template.html`、`shared/build.py`、`regions/cn/region.json`、`regions/cn/assets/spot_icons.json`、`build_cn/make_cn_spot_icons.py`、`build_cn/make_cn_assets.py`、`dist/cn/index.html`、`dist/cn/data/spoticons.js`、`reports/n30_probe.mjs`、`reports/n30_probe.json`、`reports/n30_style_probe.mjs`、`docs/img/*.jpg`、`docs/handoff-2026-12-24-n31-round6-sketch-default.md`、`docs/plan-national-map-2026-12-20.md`（§10 第 32 条）。
- 不入库：`build/verify/**`、`build/logs/**`、`app/dist/**`、zip / 安装器、`reports/patch_n31_*.py`、`reports/_n31*`、`reports/n30_shots/`、`.workbuddy-ai/`。
- **提交 / 推送回执（盘上回读）**：
  - `3e9c6fb`（18 文件：代码 / 资产 / dist / 探针 / 文档 / docs/img）→ 推送 `a0aa1d8..3e9c6fb main -> main`。
  - `a8cd0d6`（`README.md`，16 insertions / 2 deletions）→ 推送 `3e9c6fb..a8cd0d6 main -> main`。
  - `e9cd450`（`reports/n30_probe.mjs`，L4 断言改条件等待）→ 推送 `a8cd0d6..e9cd450 main -> main`。
- **部署回执**：`py -3 -X utf8 build\deploy_aiec.py --region cn` 退出码 0，逐文件「本地 sha256 == 远端 sha256 => OK」；线上地址 `https://www.aiec.fun/tripmap/cn/index.html`；随后 `py -3 -X utf8 build\_purge_cf.py` → `PURGE_SUCCESS= True ERRORS= []`。
- **线上验收回执**（`TARGET_URL=https://www.aiec.fun/tripmap/cn/index.html?cb=<ts>` + `node reports\n30_probe.mjs`）：
  - 第一次 **31/32**，唯一红项 `L4 地市视图 5A 手绘图标已加载并显示`（`count=0`）。
  - 根因 = **探针固定 `sleep(3500)` 不够**，不是应用缺陷：图标分片 `data/spoticons.js?v=271abc93` 线上可取（HTTP 200，2,714,813 B，内容与本地逐字节一致），但线上 2.7 MB 懒加载慢于 3.5 s。
  - 修法 = 只改探针：`reports/n30_probe.mjs` 的 L4 由固定 sleep 改为 `waitForFunction(count() > 0, timeout 180000)`，应用代码与 dist 未动 ⇒ 无需重新部署。
  - 复跑：**本地 32/32 PASS、线上 32/32 PASS**（L4 `count=359 / sprites=359 / visible=1 / city=true`）。

## 8. 已知差距 / 风险 / 下一步

- 桌面 APP（`app/dist/cn`、zip、NSIS 安装器）**未重新打包** ⇒ 装机的 exe 仍是旧版（无手绘默认 / 无 5A 图标）。下一步需 `npm run tauri:build` 或项目既有打包脚本重打。
- 手绘图标只在地市视图出现（用户要求如此）；省级 / 全国视图仍是 DOM 标签 + 等级徽标。
- 图标用 DOM 叠层，359 个 `<img>` 在地市视图常驻（内存约 359×40×40×4 ≈ 2.3 MB，可接受）。
- 纸纹 / 路网仍无 round5 → round6 的 before/after 像素比对（round5 截图被覆盖）。
- 真机 GPU 帧率未复测（手绘路网新增了顶点噪声）。
- 手绘标签依赖本机楷体；公开访问者无楷体时回退仿宋 / 宋体。

## 9. 工具坑（本轮新增，重要）

- **`shared/app.js` 整体包在 `(function () { 'use strict'; ... })();` 里**：往文件末尾追加代码会落在 IIFE **外面** ⇒ 访问不到 `roadLabelGenericMode` / `pins` / `state`（页面端报 `ReferenceError`）。新代码必须插在 IIFE 内部（锚点用 `/* ---------- 标签 DOM ---------- */` 等中间标记）。
- **`window.__app` 是在 `boot()` 里创建的**（`window.__app = {...}`），脚本解析期还不存在 ⇒ 往 `__app.layers` 挂图层必须在 `boot()` 里（`window.__READY = true;` 之前）挂，或用「先定义对象、boot 里再挂载」。
- **`orderedPins()` 返回的是 pin 快照副本** ⇒ 在遍历里读 `p.iconSpr` 取不到运行时才挂上的图标；要按 `p.spot.id` 查表。
- 3D Sprite 图标在 WebGL 里几乎看不见（图钉几何在世界尺度下只有零点几像素），**改用 DOM 叠层**才可靠。
- 探针取样必须等真实渲染帧（`frames()`），不能只靠 `sleep`。
- 探针与回归要**串行**跑（并发两个 Edge 探针会互相拖慢 / flaky）。
- 默认底图改手绘后，**所有假设「默认是地图模式」的探针都要显式先切地图**（本轮改了 `n30_probe.mjs` 与 `n30_style_probe.mjs`）。
- 探针脚本里用 `createRequire(path.join(ROOT,'build','package.json'))` + `require('playwright-core')`（仓库根无 `node_modules/playwright`）；Edge 路径 `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`；viewport 1600×950。

## 10. 证据路径

- 补丁脚本：`reports/patch_n31_round6.py` … `reports/patch_n31_round6_r.py`（逐个幂等、带锚点命中数断言）
- 门禁执行器：`reports/run_n31_gates.py`（串行跑探针、落日志到 `reports/_n31_logs/`）
- 调试脚本：`reports/_n31_icon_debug.mjs`（图标层级诊断）+ `reports/_n31_dbg/kaifeng_dbg.png`
- 图标生成：`build_cn/make_cn_spot_icons.py`（`--check` 自检）、`build_cn/_sample_spot_icons/`（人工复核样张）
- 截图：`reports/n30_shots/`（探针每次运行覆盖）、`docs/img/`（README 用）
- 文档：本文、`docs/plan-national-map-2026-12-20.md` §10 第 32 条
