# handoff-2026-12-24-n30-sketch-round5.md

> **N30「手绘底图视图」round5 调参 · 完整交接（自带全文，新会话无需回翻派工书）**
> 状态：**已构建 / 已打包 / 门禁全绿；本轮末尾按白名单提交并推送；未部署**（部署须当轮授权）。
> 线上 aiec.fun **仍是 round4**。round4 终态见 `docs/handoff-2026-12-24-n30-sketch-final.md`（顶部已加「被 round5 取代」横幅）。

## 1. 背景与本轮目标

N30 在「地图 / 卫星」之外新增第三底图模式「手绘」，round1–round4 已完成并上线（暖黄羊皮纸 + 深墨线等高线 + 赭石/土黄/褐/雪白色带，图钉与标签一并手绘化）。

round5 的输入 = 用户问卷 `ask_a51440d924890775cd03f496` 的三项反馈（用户选「都差不多」⇒ 全国总览 / 省级 / 地市四个视图统一改，不做视图特判）：

1. 纸张肌理不够、像纯色平涂 ⇒ 加强纸纹；
2. 标签和图钉还不够手绘 ⇒ 标签随机小角度倾斜 + 纸片明暗 + 不规则圆角；图钉加墨线外壳、压掉高光；
3. 路网太密、太像数字地图 ⇒ 手绘下降密。

用户**未选**「墨线等高线不明显」⇒ 等高线墨线本轮不动。

## 2. 本轮结论

- 三项全部实施完成，全部挂在 `body.sketch-mode` / `uSketch > 0.5` / `state.mapMode === 'sketch'` 之下，**map / sat 像素与配色零改动**（K2 / K4 / K5 / K6 + E1 / E2 / E3 + style 探针 R1–R7 断言）。
- 门禁：`reports/n30_probe.mjs` **26/26**（round4 为 20 项，本轮新增 K1–K6）、`reports/n30_style_probe.mjs` **21/21**；回归 n28 20/20、n27 29/29、n25 23/23、n7 32/32、n0 TOTAL=31 FAIL=0。
- 本轮唯一红项 K6 已定位并修复：**根因是探针取样时机，不是应用缺陷**（详见 §5）。
- 产物已重建（§6）；**本轮末尾按白名单提交并推送，未部署**（§7）。

## 3. 代码改动（`shared/app.js` 279,126 B / `shared/app.css` 26,435 B）

一次性补丁脚本 `reports/patch_n30_round5.py`（锚点命中数断言通过）。

### 3.1 纸张肌理（`shared/app.js:516-547`，着色器 sketch 分支）

- 细颗粒（屏幕锚定）：`g1`(2px) 0.110 + `g0`(1px，本轮新增) 0.050 + 横向纤维 `g4` 0.090 + 纵向纤维 `g5`（新增）0.065 ⇒ 最坏 ±0.1575。
- 色晕：`g2`(世界 `gp/22`) 0.115 / `g3`(`gp/90`) 0.140 / `g6`(`gp/300`，新增) 0.125 + **屏幕锚定 `s1`(`sc/48`) 0.095 / `s2`(`sc/190`) 0.125** ⇒ 最坏 ±0.30。
  - **屏幕锚定层是本轮的结构性改动**：round4 的色晕只挂世界坐标，推近后一个噪声胞覆盖整屏 ⇒ 观感退化成平涂；加屏幕锚定后任何缩放都看得到纸面不匀。
- 纸面斑点：深点 `1-0.15*smoothstep(0.80,0.94,skNoise(sc/2.7))`、亮点 `1+0.06*smoothstep(0.84,0.96,skNoise(sc/3.9+31.0))`。
- 渍痕：`stn = s2*0.62 + s1*0.38` 的 0.50 等值线画 4.5% 深边（`1-0.045*(1-smoothstep(0,0.030,|stn-0.50|))`）。
- 暖色偏：`clamp((g3-0.5)*1.5 + (s2-0.5)*1.2 + 0.35, 0, 1)` 乘 `vec3(1.07,0.99,0.86)`（只拉开冷暖，不改均值方向）。
- 等高线墨线未动：`contourBandW(hw, uContour, 3.0)` / `contourBandW(hw, uContour*5.0, 4.6)`，抖动 `skNoise(gp/34)`。

### 3.2 标签手绘（`shared/app.css:324-329` / `:340-341` + `shared/app.js`）

- CSS `body.sketch-mode .lbl`：`background-color` **保持** `rgba(247,238,212,.93)`（门禁 S4 读的是 `backgroundColor`），新增 `background-image: linear-gradient(172deg, …)` 纸片明暗、`border-radius: var(--sk-r,4px)` 不规则圆角、`box-shadow: 2px 3px 0 rgba(58,36,18,.6), inset 0 0 0 1px rgba(255,250,232,.45)`、`text-shadow: 0 0 .8px rgba(58,36,18,.32)`；border 仍 `1.5px solid #5b3a1e`（避免 `offsetWidth` 变化影响居中缓存）。`.lv` 用固定不规则圆角 `6px 3px 7px 3px / 3px 7px 3px 6px` + `text-shadow:none`。
- JS `shared/app.js:4333-4343` 新增 `skHashStr` / `skLabelVars` / `skRot`；`placeLabel`（`:4321`）与 `placeLabelMode`（`:4345`）在 inline transform 串尾追加 `skRot(el)`。
  - 手绘模式追加 ` rotate(-1.6°..+1.6°)`，角度与 `--sk-r` 四角半径按**文字哈希**取 ⇒ 跨帧稳定、同一标签每次角度一致；
  - 地图 / 卫星模式返回 `''`（零改动）；
  - **不能用 CSS `rotate` 属性**：inline `transform` 承载定位，CSS `rotate` 会与 matrix 顺序叠加，导致绕容器原点旋转。

### 3.3 图钉手绘（`buildPins` / `applyPinSketchStyle`）

- 新增共享 `inkMat = MeshBasicMaterial(0x2a1606, BackSide)` 与反向外壳 `headInk`（球 ×1.20）/ `coneInk`（锥 ×1.16、y ×1.02），默认 `visible=false`；`pins.push` 增加 `headInk, coneInk`。
- `applyPinSketchStyle` 按模式开关外壳；手绘下把 head / cone 的 `specular` 置 0、`shininess` 置 1（保存原值，切回还原）。
- 外壳共享材质 ⇒ 不新增 per-pin 材质编译负担。

### 3.4 手绘路网降密（`shared/app.js:1849-1875`）

- `SKETCH_ROAD_HIDE = { secondary, tertiary, minor }` ⇒ 手绘下 `roadLodFade` 返回 0：县道 / 港澳支路 / 街巷不画，`roads_low` 不再按需加载，路名标注同步消失。
- `SKETCH_ROAD_LOD = { trunk: {far:520, near:440}, primary: {far:330, near:260} }`；地图模式仍 `ROAD_LOD` trunk 660/580、primary 470/400、secondary 330/265（K2 锁死）。
- 新增 `roadStyleOf(cls)`：手绘线宽 motorway 2.3 / trunk 1.25 / primary 0.95（地图仍 2.6 / 1.45 / 1.1）；tick 的 `roadMeshes` / `hkmoRoadMeshes` 改用它；hkmo 网格在手绘下隐藏被隐藏等级。
- 图例：手绘下过滤这些等级的行，提示改为「手绘视图只画高速 / 国道 / 省道（县道与支路不画），推近后依次淡入」。
- `roadLodOn=false` 仍返回 1（探针口径不变）。

## 4. 门禁与回归（round5 构建，本地 file://；数字均为盘上回读）

| 门禁 | 结果 | 证据 |
|---|---|---|
| `reports/n30_probe.mjs` | **26/26 PASS** | `reports/_n30_r5_probe3.txt` |
| `reports/n30_style_probe.mjs` | **21/21 PASS** | `reports/_n30_r5_style.txt` |
| `reports/n28_probe.mjs` | 20/20（ready 5784ms） | `reports/_r5_reg.txt` |
| `reports/n27_probe.mjs` | 29/29（5920ms） | 同上 |
| `reports/n25_probe.mjs` | 23/23（5758ms） | 同上 |
| `reports/n7_probe.mjs` | 32/32（5817ms） | 同上 |
| `reports/n0_probe.mjs` | TOTAL=31 FAIL=0 | 同上 |

n30 关键实测（26 项）：C1 手绘中心区 `r128.1 / g108.4 / b79.7`（round4 为 129.7/109.6/80.5 ⇒ 纹理零均值、均值未漂）；C2 手绘 vs 地图 `dist=24.4`；C3 手绘 vs 卫星 `dist=64.7`；C4 地图 vs 卫星 `dist=50.9`；D1 手绘 motorway 芯色 `#fff3d4`；E1 / E2 切回地图还原；E3 切回后与基线 `dist=0.00`；F1 开封深链 32 图钉；G1 `7809 站 · 390 城市`；G2 全国陆地 `litFrac 0.236 / r139.3 g114.6 b84.6 / warmFrac 0.823`；H1 console error = 0。

**新增 K1–K6（round5 判别性断言，探针 20 → 26 项）**

- K1 手绘：县道 / 支路 / 街巷不画（fade `{motorway:1, trunk:0, primary:0, secondary:0}`，无可见次要网格）；
- K2 地图模式分级表未改（`trunk 660/580, primary 470/400, secondary 330/265`）；
- K3 手绘国道 / 省道淡入不比地图更早；
- K4 手绘线宽 `[2.3,1.25,0.95]` vs 地图 `[2.6,1.45,1.1]`；
- K5 图钉墨线外壳：手绘 `{head:true, cone:true}` / 地图 `{false,false}`；
- K6 标签倾斜：手绘 `63/63`（计算矩阵 63） / 地图 `0/63`（计算矩阵 0）。

观感量化（`reports/_n30_texture_stats.py`，**只有 round5 绝对值，无 round4 基线**）：henan_sketch `hf 29.3957 / dark_frac 0.0945 / lum_mean 142.91`；kaifeng_sketch `hf 14.0295 / 0.0949 / 146.02`；national_sketch `hf 26.2228 / 0.0438 / 118.59`。

## 5. 本轮唯一红项 K6：根因与修法（重要教训）

- 现象：首跑 K6 `FAIL`，地图模式下 63/63 可见 `.lbl` 的 inline transform 仍含 `rotate(`。
- 排查（系统化调试）：
  1. 读落位路径 —— 所有标签 transform 只由 `placeLabel` / `placeLabelMode` 写（各一处），`skRot` 在非手绘模式返回 `''`，`setBaseMode` 确实复位 `state.mapMode`；路名 / 铁路名是 canvas 绘制，不属于 DOM `.lbl`；
  2. 写诊断探针 `reports/_n30_k6_diag.mjs` 三态取样 —— 全新地图 `0/63`、手绘 `63/63`、切回地图 +400ms / +1900ms / 相机微动后均 `0/63` ⇒ **应用无缺陷**。
- 根因：探针在 `kind()==='clean'` 后只 `sleep(400)` 就取样；SwiftShader + 1600×950 + 手绘着色器下单帧可能 >400ms，取到的是手绘帧留下的旧 transform。
- 修法（`reports/patch_n30_k6.py`，**只改探针，未改应用代码**）：新增 `frames(page, n)` 等 n 个 `requestAnimationFrame`（真实渲染帧），`kSk` / `kMap` 取样前各等 3 帧；`kSnap` 增加 `lblRotCss`（按 `getComputedStyle().transform` 矩阵的 b/c 分量判真旋转），K6 同时断言 inline 与计算矩阵。复跑 **26/26 PASS**。
- 教训：**E3 / `centerAvg` 是「中心区平均色」比对，对小标签旋转完全不敏感**（E3=0.00 与 K6 失败可以同时成立），不能把 E3 当作「map 零改动」的证据；SwiftShader 下探针取样必须等真实帧，不能靠墙钟 sleep。

## 6. 产物（盘上回读，2026-12-24）

- `dist/cn/index.html` **992,520 B**（22:08:36）+ `dist/cn/data/` **80** 分片。
- APP：`app/dist/cn` **81** 文件与 `dist/cn` sha256 全一致；绿色版 `app/Flux-3Dtripmap-Portable-1.0.0.0.zip` **15,692,399 B**（83 条目，testzip OK，22:11:43）；NSIS 安装器 `app/Flux-3Dtripmap-Setup-1.0.0.0.exe` **13,111,688 B**（22:12:06）。
- round5 截图备份：`reports/n30_r5_shots/{henan_map,henan_sat,henan_sketch,kaifeng_sketch,national_sketch}.png`。
- **K6 修复只改探针 ⇒ `shared/*` 未变 ⇒ dist 与 APP 包无需重建。**

## 7. 未部署 / 待授权

- **未部署**：线上 aiec.fun 仍是 round4。部署 = 对外发布，须当轮授权。
- **已提交 / 已推送**（本轮末尾，用户授权「只提交推送，暂不部署」；父提交为 round4 `1d0430d`）。部署未做。
- 白名单（显式 `git add`，禁 `git add -A` / `git add .`）：`shared/app.js`、`shared/app.css`、`dist/cn/index.html`、`reports/n30_probe.mjs`、`reports/n30_probe.json`、`reports/n30_style_probe.json`、`docs/plan-national-map-2026-12-20.md`、`docs/handoff-2026-12-24-n30-sketch-round5.md`、`docs/handoff-2026-12-24-n30-sketch-final.md`（含横幅 + 一行既有部署措辞改动）。
  不入库：`build/verify/**`（探针脏产物）、`app/dist/**`、zip、安装器、`reports/patch_n30_*.py`、`reports/_n30_*`、`reports/n30_r5_shots/`、`.workbuddy-ai/`。
- 部署 / 验收命令（授权后）：`py -3 -X utf8 build/deploy_aiec.py --region cn` → `py -3 -X utf8 build/_purge_cf.py` → `$env:TARGET_URL='https://www.aiec.fun/tripmap/cn/index.html?cb=<ts>'; node reports\n30_probe.mjs`（线上 K1/K4/K5/K6 预期全过；**在 round4 线上跑 K4/K5/K6 会失败，正好证明断言有判别力**）→ `$env:TARGET_URL=''` 回落本地。

## 8. 已知差距 / 风险 / 待用户拍板

- **最终观感需用户看图拍板**（模型不能看图；图像理解工具对字体 / 颜色判断已被证伪不可信）。截图见 §6。
- 纸纹 / 路网「变强 / 变稀」只有着色器幅度 + 探针断言支撑，**无 round4 before/after 像素比对**（round4 截图已被 round5 探针覆盖；线上仍是 round4，需要基线可对线上跑一次 n30）。
- 字体依赖：手绘标签实际渲染 STKaiti（本机 CDP `CSS.getPlatformFontsForNode` 证实非回退），公开访问者无楷体时回退仿宋 / 宋体，手绘感打折。
- 港澳详细路网（`hkmoRoadGroup`）无 LOD 分级，降密只能靠按等级隐藏（已做）。
- 缺 3D 手绘地标模型（用户未要求）。
- 屏幕空间纸纹固定在屏幕上，镜头移动时不随图移动（已知取舍；round5 新增的 `s1`/`s2` 屏幕锚定层同理）。

## 9. 下一阶段候选（均需用户授权）

1. 部署 round5 + 线上验收（须当轮授权；白名单提交推送已完成）。
2. 手绘路网进一步抽稀 / 简化（用户若仍嫌密）。
3. 3D 手绘地标模型。
4. 纸纹改世界空间 UV，随镜头移动。
5. 真机 GPU 帧率复测（round5 纸纹层数增加后的开销）。

## 10. 证据路径

- 补丁：`reports/patch_n30_round5.py`（应用）、`reports/patch_n30_k6.py`（探针）
- 探针：`reports/n30_probe.mjs`（26 项）、`reports/n30_style_probe.mjs`（21 项）、`reports/_n30_k6_diag.mjs`（K6 诊断）
- 输出：`reports/_n30_r5_probe3.txt`、`reports/_n30_r5_style.txt`、`reports/_r5_reg.txt`、`reports/_n30_k6_diag.txt`、`reports/n30_probe.json`、`reports/n30_style_probe.json`
- 截图：`reports/n30_r5_shots/`（round5 备份）、`reports/n30_shots/`（探针每次运行覆盖）
- 文档：`docs/handoff-2026-12-24-n30-sketch-round5.md`（本文）、`docs/plan-national-map-2026-12-20.md` §10 第 31 条

## 11. 工具坑（本轮新增 / 沿用）

- **SwiftShader 下探针取样必须等真实帧**（`frames()`），固定 `sleep` 会在「下一帧还没重排标签」时取样（本轮 K6 误报 63/63）。
- **平均色比对（`centerAvg` / E3 / style R7）对小标签旋转不敏感**，不能当作「map 零改动」证据。
- 标签旋转必须追加在 inline `transform` 串尾；用 CSS `rotate` 属性会绕容器原点旋转。
- 探针必须用 `createRequire(path.join(ROOT,'build','package.json'))` + `require('playwright-core')`（仓库根无 `node_modules/playwright`）；Edge `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`；args `['--allow-file-access-from-files','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars','--force-device-scale-factor=1']`；viewport 1600×950。
- 回归与 n30 探针要串行（并发两个 Edge 探针会互相拖慢 / flaky）。
- bash 中 `cd` 后重定向写文件、`Remove-Item`（含 `Remove-Item Env:\X`）会被本地安全策略拦；清环境变量用 `$env:VAR = ''`。
- 正确文件名是 `n7_probe.mjs` / `n0_probe.mjs`（不是 `7_probe.mjs` / `0_probe.mjs`）。
- 字体核查要**先筛可见节点**再 `CSS.getPlatformFontsForNode`（隐藏节点不布局，返回空数组）。
