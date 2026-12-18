# tripmap skill —— 第 1 轮 eval 对比裁决（with-skill vs baseline）

- 日期：2026-12-18（r93）
- eval prompt：给**四川省**做一张同款单文件 WebGL 旅行地图，要一份可照抄执行的制作方案（数据来源/字段口径/坐标投影公式/渲染分层顺序/配色数值/标签与避让规则/图钉高度与等级色/默认视角算法/门禁写法/换区域必须重算的量）。
- 产物：`%TEMP%\eval-tripmap\with-skill.md`（71,105 B / 1156 行）、`%TEMP%\eval-tripmap\baseline.md`（42,207 B / 763 行）。

## 1. with-skill 明显更好吗？—— 是（明确结论）

限定在「复刻 SH_tripmap 这类**单文件 3D 旅行地图**」的目标下，with-skill 产出显著优于 baseline。

依据（同一份 eval prompt 的两份产出）：

| 指标 | with-skill | baseline |
| --- | --- | --- |
| 篇幅 | 1156 行 / 71 KB | 763 行 / 42 KB |
| 命中本项目专有 token `LV_GATE` / `NAME_GATE` / `uVex` / `fit_view` / `40030` / `#ffd23f` | 8 / 6 / 8 / 6 / 1 / 1 | 0 / 0 / 0 / 0 / 0 / 0 |
| 提到 `SwiftShader`（无头验收纪律） | 3 | 0 |
| 给出的「必须改的数」 | 12 个，逐个带**实测/推导依据**（表） | 无量化表 |
| 未验证项与风险清单 | 10 条 | 无 |

关键差异不在篇幅而在**可抄性**：with-skill 直接给出「照抄」与「必须重算」的分栏表（例如 `uVex 24 → 14`、`PANO_DIST 1200 → 1400`、`ZOOM_REF` 同步、缩放夹取 `[26,1700] → [26,3200]`、图钉缩放分母 `dist/150 → dist/175`），每行都标了【实测】/【推导】；baseline 走的是另一条技术路线（OSM + tippecanoe + 矢量瓦片 + 2D 渲染），没有地形设色、晕渲、垂直夸张、等级闸门、图钉五件套、门禁判据这些本项目的核心口径。

## 2. 好在哪（具体到步骤 / 产出契约）

1. **步骤层面**：with-skill 走的是 skill 的 10 步（定边界 → 拉数据 → 管线 → 坐标投影 → 默认取景 → 渲染 → 标签 → 图钉 UI → 打包冒烟 → 门禁上线），每步都能对应到一个可执行动作；baseline 是一份架构综述。
2. **数值层面**：with-skill 回源核对了 `app.js` 的 `PANO_DIST/ZOOM_REF/LV_GATE/NAME_GATE/LV_Z/defaultView/zoomRatio`、着色器 `hypo()/band()/relief` 原文、`ROAD_STYLE/ROAD_LOD`、`fix_assets.py` 的 `GRID_W/OUT_W/grid_h` 公式、`index_template.html` 的 `#zoomBtn` 初始文案与 `#baseSeg` 分段，**并声明「全部与 reference 记载一致」** —— 这正是 skill 设计的核心价值（消除记忆漂移）。
3. **纪律层面**：with-skill 发现四川省政府官网「东经 92°21′~108°12°」与同段「东西长 1075 余千米」自相矛盾，改用 DataV GeoAtlas 多边形实测 bbox（lon 97.350096~108.546488 / lat 26.045865~34.312446），并指出 `510000_full.json` 的 `features[0]` 是成都市而非省界。baseline 直接照抄官方口径。
4. **风险层面**：with-skill 单列「未验证项与风险」10 条（4A 数量只是量级估计、面积近似误差 16%、z10 分辨率 6.5 km/px、图钉遮挡密度未实测、无头渲染≠肉眼观感、携程 WAF 432 需走 m.ctrip.com restapi 且外链必须是详情页形态 …）。

## 3. 若有不足 / 更差之处

1. **产出偏长**：1156 行对「照着做」是好事，但**第一遍读不完**；SKILL.md 缺少「先读哪 30 行」的入口指引。
2. **skill 缺一个推导脚本**：with-skill 自己临时写了 `calc_sc.py` / `calc_sc2.py`（墨卡托换算、图幅 MW/MH、z10 瓦片数、含 bearing 的整幅装入判据、缩放档位反算、图钉缩放分母、雾浓度、相机 far 余量）。这说明 skill 现有 3 个脚本不够用，**这些确定性推导应该固化成脚本**，而不是每次由模型临时手写。
3. **对「官方口径不可信」的纪律只在 reference 里隐含**，产出里是被模型自己想到的（它读了 reference 才警惕）—— 应提升为 SKILL.md 显式条目。
4. **baseline 并非全无价值**：它提供了 OSM/tippecanoe 的**替代数据路线**（当某省 OSM 覆盖更好、或不想拉高程瓦片时）。这是 skill 现在的空白：skill 只讲「照抄本项目管线」，没讲「什么时候该换路线」。

## 4. 改进建议（下一轮改 SKILL.md / references）

1. **加 `scripts/derive_region_params.py`**：把墨卡托换算、图幅 MW/MH、z10 瓦片数与拼图尺寸、elev 网格、含 bearing 的装入判据、缩放档位与夹取、图钉缩放分母一次算完并输出 JSON（消灭临时 calc_sc.py）。
2. **SKILL.md 加「换区域 3 脚本顺序」小节**：`derive_region_params.py` → `fit_view.mjs` → `check_shortnames.py` → `probe_smoke.mjs`，并说明每个脚本的输出该喂给哪一步（现在脚本清单与执行顺序是分开的）。
3. **SKILL.md 加显式纪律条目**：「官方公布的地理口径（经纬度跨度/面积）必须与实测多边形 bbox 交叉验证；矛盾时以实测为准并记录」。
4. **SKILL.md 加「何时换技术路线」**：何时用 OSM+tippecanoe 矢量路线替代「高程瓦片 + 矢量底图」管线（避免 skill 被当成唯一解）。
5. **`probe_smoke.mjs` 增判据**：加「默认视角下全部景点都在视口内」的覆盖度检查（用 `projectGeo`，不要用 `pin.screen` —— 受 `LV_GATE` 影响），这样冒烟就能挡住「取景看不全」类回归。

## 5. 是否该捆绑脚本？—— 该（且还不够）

- 现有 3 个脚本（`fit_view.mjs` / `check_shortnames.py` / `probe_smoke.mjs`）**都被实际用上了**：with-skill 读了三者并在方案中引用 `fit_view` 的用法；`check_shortnames.py` 自测 VERDICT = OK；`probe_smoke.mjs` 自测 PASS 7 / FAIL 0。
- 但 eval 暴露出**第 4 个必需脚本**（参数推导，见改进建议 1）。with-skill 的 token 消耗约为 baseline 的 1.7 倍（产出行数 1.5 倍、且读了 4 个大 reference ≈ 180 KB），但**质量增益明显**（可抄的数值 + 风险清单 + 纪律），不构成「2× token 无质量收益」的情况。
- 结论：**保留并扩充脚本层**，不把确定性计算退回给模型手写。
