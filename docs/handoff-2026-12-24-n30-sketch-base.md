# handoff-2026-12-24-n30-sketch-base.md

> **已过时（2026-12-24 晚）**：本文是 N30 开工交接，其「待调参方向」（降 `uBase` / 调 `SK_PAPER` / 调 `SK_SAT`）经核实不成立；真正杠杆是色带权重、`elevSketchColor`、墨线/纸纹与距离雾。N30 终态（round4 着色器、门禁、APP 重打包、部署、线上验收）见 `docs/handoff-2026-12-24-n30-sketch-final.md`，请勿按本文继续调参。

## 1. 本轮变更概述

**N30：手绘底图视图（在「地图」「卫星」之外新增第三底图模式）。**

用户要求：在「地图」「卫星」视图之外增加「手绘」视图，参考风格为暖黄羊皮纸地形 + 深色墨线等高线 + 立体景点感的旅游插画风格。

- **已改代码（4 文件，未提交 / 未构建 / 未部署）**：
  - `shared/index_template.html`：`#baseSeg` 增加 `data-mode="sketch"` 按钮 + 操作提示更新
  - `shared/app.js`：着色器新增 `uSketch` uniform + `HYPO_SKETCH_GLSL` 手绘色带；`setBaseMode`/`desiredBaseKind`/`applyBaseTexture` 扩展；路网新增 `SKETCH_ROAD_STYLE`；`layers.base` 暴露 `sketch()`/`color2()`；`setBaseMode` 触发 `buildRoadLegend()`
  - `shared/app.css`：手绘模式 `body` 背景色切换
  - `regions/cn/region.json`：新增 `elevSketchColor` + `elevSketchBands`（赭石→土黄→褐→雪白，低海青绿）
- **新增文件（已创建，未提交）**：
  - `reports/n30_probe.mjs`：手绘视图门禁（15 项：baseSeg 按钮、mapMode/sketch、uSketch uniform、uBase 降低、色调对比、road color2、layers.base、背景色、探针 15/15）

## 2. 实现思路与关键设计

### 2.1 三模式架构

| 模式 | `state.mapMode` | `desiredBaseKind()` | 底图 | `uSat` | `uSketch` |
|------|---|---|---|---|---|
| 地图 | `'map'` | `'clean'` | `atlas_clean.jpg`（矢量渲染） | 0 | 0 |
| 卫星 | `'sat'` | `'sat'` | `atlas_sat.jpg`（Esri 影像） | 1 | 0 |
| 手绘 | `'sketch'` | `'sketch'` | `atlas_clean.jpg`（运行时调色） | 0 | 1 |

手绘模式复用 `atlas_clean.jpg` 作为素材，运行时通过 `uSketch` 着色器实时处理为手绘风格。

### 2.2 着色器处理链（uSketch=1 时）

1. **底图调色**：base 降饱和 + 染暖 → 暖调羊皮纸效果（`mix(vec3(lum), base, SK_SAT) * SK_PAPER * 1.28`）
2. **手绘色带替换**：`hypoS(h)` 用赭石/土黄/褐/雪白色带替换原 green 系 `elevBands`
3. **晕渲调整**：光源方向不变，但 `shLo/shHi` 改用 `SK_SHADE_LO/HI`，背光面偏冷蓝（0.74/0.78/0.86），受光面偏暖黄（SK_LAND_R/G/B）
4. **墨线等高线**：等高线加粗 + 深色墨线（`vec3(0.33, 0.21, 0.11)`），海岸线加粗加深
5. **手绘遮罩**：遮罩层颜色切换为暖棕系（`uColorSk`）
6. **路网配色**：`SKETCH_ROAD_STYLE` 深棕/奶油芯替换默认配色
7. **海域色调**：浅蓝 → 手绘青绿（`vec3(SK_SEA_R, SK_SEA_G, SK_SEA_B)`）
8. **纸纹**：`makeBaseTexture` 手绘路径叠加极低频色晕 + 纤维颗粒

### 2.3 手绘色带（region.json）

```json
"elevSketchColor": [0.44, 0.62, 0.42],  // 低海拔：淡青绿
"elevSketchBands": [
  [阈值, 阈值, [0.80, 0.69, 0.42]],  // 200-500 暖黄
  [阈值, 阈值, [0.78, 0.58, 0.32]],  // 500-1000 土黄
  [阈值, 阈值, [0.64, 0.43, 0.24]],  // 1000-2000 赭石
  [阈值, 阈值, [0.50, 0.31, 0.18]],  // 2000-3000 深褐
  [阈值, 阈值, [0.41, 0.26, 0.19]],  // 3000-4000
  [阈值, 阈值, [0.62, 0.56, 0.50]],  // 4000-5000 灰褐
  [阈值, 阈值, [0.94, 0.92, 0.88]]   // 5000+ 雪白
]
```

### 2.4 路网手绘配色

`SKETCH_ROAD_STYLE` 在 `ROAD_STYLE` 基础上，每条路类型覆盖为深棕/奶油芯：
- 高速：`#5C3C28` 深棕 → `#F5E8C8` 奶油芯
- 国道：`#6B4C38` 棕 → `#F5E8C8` 奶油芯
- 省道：`#7B5C48` 褐 → `#F5E8C8` 奶油芯
- 铁路：`#8B4C58` 暗紫棕 → `#E8D0B0` 米色芯

## 3. 当前状态

- **代码已改**：4 文件（`index_template.html`、`app.js`、`app.css`、`region.json`）+ `reports/n30_probe.mjs`
- **未完成**：
  1. 构建：`py -3 -X utf8 shared/build.py cn`
  2. 运行探针：`node reports/n30_probe.mjs`
  3. 目检截图：手绘风格对比（当前视觉对比度仅 15.5，地形色偏绿非暖黄，需调优 `uBase`、`hypoS` 混合比例、`SK_PAPER`、`SK_SAT` 参数）
  4. 回归：跑 n28、n27、n25、n7、n0 等探针
  5. 同步 APP：`dist/cn` → `app/dist/cn`，重打包 zip/exe
  6. 提交/推送/部署/线上验收

## 4. 已确认的问题（需调优）

当前手绘模式下地形仍偏绿色（clean 底图的绿色被 `uBase` 大值压制，导致 `hypoS` 色带被叠在绿色 base 上而非覆盖）。关键调参方向：

1. **降低 `uBase` 在 sketch 模式下的值**：让手绘色带完全覆盖 base，不混入绿色。
2. **调高 `SK_PAPER`**：增强羊皮纸暖调。
3. **调低 `SK_SAT`**：降低降饱和比例，让暖黄更鲜艳。
4. **等高线墨线加粗**：当前 0.55/0.85 混合系数可微调。
5. **海域色调切换**：确保手绘模式下海域变为青绿/淡青而非深蓝。
6. **纸纹纹理**：当前 `makeBaseTexture` 中纸纹叠加逻辑可能需要增强对比。

## 5. 下一步操作顺序

1. **构建**：`py -3 -X utf8 shared/build.py cn`
2. **目检**：在本地 Edge 打开 `dist/cn/index.html`，切到「手绘」视图，目检效果
3. **调参**：根据目检结果调整 `SK_PAPER`、`SK_SAT`、`uBase` 混合、墨线系数
4. **运行探针**：`node reports/n30_probe.mjs`，确认 15/15
5. **回归**：`node reports/n28_probe.mjs`、`n27_probe.mjs`、`n25_probe.mjs`、`n7_probe.mjs`、`n0_probe.mjs`
6. **APP 重打包**：`dist/cn` → `app/dist/cn`，zip + exe
7. **提交/推送/部署**：按白名单 git add → commit → push → deploy_aiec.py → online_verify
8. **写回 plan**：`docs/plan-national-map-2026-12-20.md` 追加 N30 条目

## 6. 参考文档

- 参考图：`C:\Users\Duanyi\.workbuddy-ai\clipboard-images\clipboard-2026-12-23T13-13-14-190Z-b603fdc3.jpg`（手绘风格：暖黄羊皮纸地形、深色墨线、立体景点）
- N29 handoff：`docs/handoff-2026-12-24-n29-kaifeng-heritage.md`
- 全国地图规划：`docs/plan-national-map-2026-12-20.md`
- 命名约定：`docs/naming-convention.md`
- 合规声明：`docs/map-compliance-personal-site-2026-12-23.md`
- APP 计划：`docs/app-plan-2026-12-22-native-gui.md`
