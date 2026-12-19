# Handoff · P2 多区域架构收敛 + 命名规范（2026-12-19）

> 自包含交接卡。上一阶段：`docs/handoff-2026-12-19-p1-paths-and-skill.md`（P1 路径与技能同步）。
> 计划全文：`docs/handoff-2026-12-19-migration-and-plan.md`（P0–P6 路线图 + 待用户拍板项）。
> 本轮完成 **P2 多区域架构收敛**（共享层 `shared/` + 区域目录 `regions/<code>/` + 统一打包器 `shared/build.py`）与**区域命名规范**（`docs/naming-convention.md`），两张已产出地图改名到统一目录 `dist/<code>/index.html`。P3–P5 未开始。
> **P2 提交回执**：`195c4f2 refactor(p2): extract shared runtime, add region dirs and naming convention`（52 文件，+699/-393，含本 handoff 与命名规范）；已 push 到 `origin/main`（`de09940..5119dd3`，远端 main 回读 `5119dd3068aa43a553d81b2d9f9352e66ae07220`）。

## 1. 背景与目标

- 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`（GitHub `kizemo/Flux-3Dtripmap`，分支 `main`）。P1 停在 `de09940`。
- 问题：上海版与河南版各带一整套 `build/` / `build_hn/`，河南版靠一次性 `apply_hn_patch.py` 覆盖手改，二省已出现分叉风险；产物散在仓库根 `SH_tripmap.html` / `hntripmap.html`，无统一命名。
- 本轮目标（计划 §2 P2）：抽共享层、区域只留配置/数据/资产；手改变量回写模板/配置；补统一构建器；用共享模板重出河南版并与旧版做语义/像素对比；制定命名规范并改名已有两张产物。
- 约束沿用：不改上海资产数据；不改历史 handoff 文档；不迁 `_`、`dbg_`、`diag_`、`patch_`、`apply_` 一次性脚本；不部署（未授权）。

## 2. 当前目录结构（盘上回读，2026-12-19）

| 路径 | 大小 / sha256 前缀 | 说明 |
|---|---|---|
| `shared/index_template.html` | 7,708 B / `400A2BF24BA3` | 共享 HTML 模板（只含 `{{TOKEN}}` 占位符） |
| `shared/build.py` | 9,215 B / `2996B3843E56` | 统一打包器：`python shared/build.py <code>` |
| `shared/app.js` | 143,039 B / `55D4BB8B103B` | 共享运行时，区域差异走 `window.__CFG` |
| `shared/app.css` | 20,778 B / `FCE4802024A6` | 共享样式 |
| `shared/vendor/three.min.js` | 608,081 B / `8A5F7249903B` | three.js（与旧版逐字相同） |
| `regions/henan/region.json` | 5,272 B / `702F2602A2DE` | 河南配置：文案、默认视角、地形夸张、色带、车程分档阈值、`lvGate`/`nameGate`/`nameFix` 等 |
| `regions/henan/spots.json` | 122,552 B / `46820C5FC002` | `{meta, tiers, spots}`，245 景点 / 18 城市 |
| `regions/henan/assets/` | 18 个文件 | `admin_region.json`（126,017 B；旧名 `region.json`）、`ranges.json`（3,044 B）、`elev.json`、`atlas*.jpg`、`mask.*`、`roadmask.png`、`roads.json`、`places.json`、`*_labels.json`、`ctrip*.json`、`photos.json`、`water_region.json` |
| `dist/sh/index.html` | 28,273,886 B / `9A78D2C1F2DF` | 上海版；由根 `SH_tripmap.html` **直接改名移动**，未重建（sha 与原 9a78d2c1… 一致） |
| `dist/henan/index.html` | 12,019,341 B / `C04E4D1C99E9` | 河南版；由 `python shared/build.py henan` 用共享模板重出 |
| `docs/naming-convention.md` | 4,237 B / `74DF17CDA194` | 区域代码与文件命名规范（含 34 省级代码表） |
| `build/` + `build_hn/` | — | 各区域**数据生成**脚本（河南为 `build_hn/`，上海为 `build/`），不参与打包 |
| `skill-tripmap/` | — | 技能源；部署副本 `D:\Users\Duanyi\.minimax\skills\tripmap\` |

仓库根现在只有 `.gitignore`、`LICENSE`、`README.md`；`SH_tripmap.html`、`hntripmap.html`、`data_hn/`、`build_hn/apply_hn_patch.py` 均已不存在（已删/已迁）。

## 3. 本轮改动

### 3.1 共享层与区域目录
- 从 `build_hn/` 提出 `app.js`、`app.css`、`vendor/three.min.js`、`index_template.html` 到 `shared/`；`build_hn/` 内对应文件删除。
- `build_hn/assets/*` → `regions/henan/assets/`，其中行政区边界 `assets/region.json` 改名 `assets/admin_region.json`（注入名 `window.__REGION` 不变）；`ranges.json` 一并进 `assets/`。
- `build_hn/build_html_hn.py`、`build_hn/apply_hn_patch.py` 删除；`data_hn/` 删除（数据已并入 `regions/henan/`）。
- 河南配置集中在 `regions/henan/region.json`，打包时注入 `window.__CFG`（521 B，本轮新增的唯一数据块差异）。

### 3.2 共享打包器 `shared/build.py`
- 契约：`regions/<code>/` 只放 `region.json` + `spots.json` + `assets/`；校验 `region.json` 的 `code` 与目录名一致；缺资产按默认/空处理（沿海 `sea.png` 可选）。
- 产物：`dist/<code>/index.html`（单文件自包含）。实测构建输出：`spots 245 | photos 0 | regions 18 | roads True | places True | rlab True | wlab True | clean True | sat True | mask True | sea False | ranges 9`。
- 区域差异全部参数化进 `app.js`（脚本正文 diff 共 17 处）：`__CFG` 定义、`HYPO_GLSL` 运行期插值、`PANO`/`vex`/`ROAD_ZOOM`/`NAME_FIX`/`ctripFallback`/`noPhotoNote`/`viewCity`/`LV_GATE`/`NAME_GATE`/`statSuffix` 等；模板/CSS 骨架仅 `chips`/`lg-bands` 换行格式差异，无样式改动；three.js 与 ready 脚本逐字相同。

### 3.3 活跃脚本路径更新
- `build_hn/`：`make_spots_hn.py`、`make_region_hn.py`、`make_water_labels_hn.py`、`make_cleanbase.py`、`make_road_labels.py`、`make_water_region.py`、`fetch_hn_assets.py`、`make_layers.py`（`A = <repo>/regions/henan/assets`）、`probe_hn.mjs`（默认 `--html` 指向 `dist/henan/index.html`，默认输出 `build_hn/logs/probe_hn.json`）。
- `build/`：`build_html.py`（输出 `dist/sh/index.html`）、`deploy_aiec.py`（文档串改指 `dist/sh/index.html`）、`smoke_iso.mjs`、`verify.mjs`、`verify_iso.mjs`、`verify_layers.mjs`、`verify_basemap.mjs`、`verify_roadlabels.mjs`（`ROOT/dist/sh/index.html`）。
- 未改：`build_hn/` 内陈旧 SH 副本（`build_html.py`、`deploy_aiec.py`、`make_ctrip*.py`、`dbg_*` 等，仍指 `G:/SH_tripmap` 或 `build/assets`）与所有 `_*`/`dbg_*`/`diag_*`/`patch_*` 一次性脚本。

### 3.4 命名规范 `docs/naming-convention.md`
- 区域代码 `<code>`：`^[a-z][a-z0-9]*(-[a-z0-9]+)*$`，总长 ≤ 24；省级用小写全拼（附 34 省级代码表，`shanxi`/`shaanxi` 区分）；派生区域 `<主代码>-<子区域>`。
- 特例 `sh` = 上海周边 5 小时自驾圈（历史已上线地址，不再改）；代码上线后不得再改。
- 产物 `dist/<code>/index.html`；目录页（P3）`dist/index.html`；生成脚本 `build_<code>/`；共享运行时 `shared/`。
- 上海版过渡状态：本轮只改名产物（`SH_tripmap.html` → `dist/sh/index.html`），`python build/build_html.py` 输出到新路径；P4 再迁到 `regions/sh/` + 共享模板。

### 3.5 文档与技能同步
- `README.md`：已收录地图表加「代码 / 产物」列（`sh` → `dist/sh/index.html`，`henan` → `dist/henan/index.html`），加命名规范链接与 `python shared/build.py <code>` 说明；目录结构表改为 `shared/`、`regions/<code>/`、`dist/<code>/index.html` 等。
- `skill-tripmap/SKILL.md`：开头加「多区域仓库布局（2026-12-19 P2 起）」引用块；§1 构建设明 `shared/build.py`；第 9 步命令改为 `python shared\build.py <code>`（上海旧管线 `python build\build_html.py` → `dist/sh/index.html`；河南探针 `node build_hn\probe_hn.mjs`）。
- `skill-tripmap/references/data-and-pipeline.md`：`SH_tripmap.html` → `dist/sh/index.html`（3 处）；加多区域布局引用块。
- `skill-tripmap/references/gates-and-porting.md`：产物行改 `dist\sh\index.html`；加多区域布局引用块；`SH_tripmap.html` → `dist/sh/index.html`（5 处）。
- 部署副本 `D:\Users\Duanyi\.minimax\skills\tripmap\` 已同步（SKILL.md + references/*.md）；lint 通过：SKILL.md 存在 / frontmatter 解析 / name 匹配目录 / description 含触发词 / 无禁用 frontmatter 键 / body 153 行 / 无禁用文件 / 4 个 references/*.md 链接可解析 → `✓ All checks passed`。源与副本 sha 前缀一致：SKILL.md `34F9C3C5F71E`、data-and-pipeline `8E670B5C2A0A`、gates-and-porting `B3197438F878`。

### 3.6 清理
- 经 `mavis-trash` 删除：根 `hntripmap.html`（旧基线）、`build_hn/_p2_refactor.py`、`build_hn/_p2_cmp.py`、`build_hn/_p2_sat_diag.mjs`、`build_hn/_p2_canvas_diag.mjs`（均移入回收站；盘上复核不存在）。

## 4. 验收证据（盘上回读）

| 项 | 结果 |
|---|---|
| 共享模板重出河南版 | `python shared\build.py henan` 成功；`dist/henan/index.html` 12,019,341 B / `C04E4D1C99E9` |
| 河南探针（新产物） | `node build_hn\probe_hn.mjs --out build_hn\logs\probe_p2_new.json --shot build_hn\logs\p2_new.png` → exit 0，**ALLDONE**；`forbid [] \| mustMiss [] \| pinsVis 149 \| stat 245 景点 · 18 城市 · 河南全域`；`consoleErrors 0 \| pageErrors 0`；`layers.peaks {mountains:45,named:51,alt:8,ranges:9}`；`waterLabels 166`；`roadLabels 447`；`roads segments 53742`；交互 `maskOff/back`、`viewSH lon113.6254 lat34.7466 dist150 topLock false`、`viewAll lon113.5546875 lat34.16652877326387 dist850`、`sat mode/kind sat uSat 1` 全部通过 |
| 新旧产物探针结果 diff | `probe_p2_new.json` vs `probe_p2_old.json`（旧 `hntripmap.html`）仅 `.elapsedMs`、`.html`、`.res.geo.ts` 3 项差异 |
| 旧基线复跑对照 | 重跑旧版 → `probe_p2_old2.json`；与新版 `res` 仅差 `.geo.ts`（时间戳）1 项 |
| 卫星截图 diff | 旧2 vs 新：621 px（mean 0.0）；新版重复跑 `p2_new2_sat.png` vs `p2_new_sat.png`：704 px（自一致）。最初 `p2_old_sat.png` 与新版差 619,533 px 经复核为一次性离群（瞬时渲染状态），重跑后不成立，**不判为回归** |
| 默认视角截图 diff | 旧基线与新版约 439~459 px；新版重复跑 453 px（自一致） |
| 画布诊断 | 新旧在同流程下画布像素差 831 px；卫星时刻 `camAtShot` 相同（lon 113.5546875, lat 34.16652877326387, dist 850, pitch 0.74）；173 个 `.lbl` 标注矩形完全一致；两 canvas `#gl`/`#geo` 1600×950 相同 |
| 嵌入数据块哈希比对（旧 `hntripmap.html` vs 新 `dist/henan/index.html`） | `__ATLAS/__ATLAS_CLEAN/__ATLAS_SAT/__ELEV/__MASK/__MASKMETA/__PLACES/__RANGES/__REGION/__ROADLABELS/__ROADMASK/__ROADS/__SPOTS/__THREE__/__TIERS/__WATERLABELS/__WATERREGION/__CTRIP/__CTRIPPOI/__PHOTOS/__READY` 全部 SAME；仅新增 `__CFG`（521 B） |
| 脚本/模板 diff | `app` 脚本仅 17 处参数化（`${HYPO_GLSL}` 在 JS 模板字符串内运行期插值，合法）；three.js 与 ready 脚本逐字相同；模板/CSS 仅 `chips`/`lg-bands` 换行格式差异 |
| 上海产物 | `dist/sh/index.html` 28,273,886 B / `9A78D2C1F2DF`（= 原 `SH_tripmap.html` sha `9a78d2c1…`，未重建） |
| 语法检查 | `make_layers.py`、`shared/build.py` `py_compile` ok |
| 技能 lint | `✓ All checks passed`（见 §3.5） |

证据文件（未入库，位于 `build_hn/logs/`）：`probe_p2_new.json`、`probe_p2_new2.json`、`probe_p2_old.json`、`probe_p2_old2.json`、`probe_p2_sat_diag.json`、`p2_new.png`、`p2_new_sat.png`、`p2_new2.png`、`p2_new2_sat.png`、`p2_old.png`、`p2_old_sat.png`、`p2_old2.png`、`p2_old2_sat.png`、`p2_c_old.png`、`p2_c_new.png`、`p2_sat_crop.png`、`p2_sat_diff.png`、`p2_script.diff`、`p2_appscript.diff`。

## 5. 未做 / 未验证

- **上海版未迁入共享模板**：`dist/sh/index.html` 仅改名移动（未重建）；`regions/sh/` 未建；按计划放到 P4。
- **P2 计划内尚未完成项**：`fit_view.mjs` 自动默认视角推导；统一 `probe.mjs --region <code>`（现仍是河南专用 `build_hn/probe_hn.mjs`）；`deploy_aiec.py --region <code>`；上海 handoff §7 遗留的模板统一项（太阳方位 315° vs 着色器≈216°、`SAT_TINT` 注释 32% vs 0.28、车程色硬编码 4 处）。
- `build_hn/` 内陈旧 SH 副本未迁；`_`/`dbg_`/`diag_`/`patch_*` 一次性脚本未动（按约束保留）。
- **未跑** `build/verify*.mjs`、`build/smoke_iso.mjs` 全套上海门禁（本轮只改路径常量；其 `PAGE` 已指向 `dist/sh/index.html`）。
- **未部署** aiec.fun（线上仍是旧 `https://www.aiec.fun/tripmap/index.html` 上海版）；**未 push**（本轮 commit 后待用户授权）。
- 渲染等价性以无头 Edge + SwiftShader 探针数值与像素 diff 为准，未肉眼复核。

## 6. 下阶段建议（P3 → P6，见计划文档 §2）

1. **P3 地图目录页**（1 天）：
   - `dist/index.html` 静态目录页（按华东/华中/华南/华北/东北/西北/西南分组卡片：省名、景点数、发版状态、版本日期）；构建时生成 `regions.json` 注入；
   - 部署布局 `/tripmap/index.html`（目录）+ `/tripmap/sh/index.html` + `/tripmap/henan/index.html`；链接一律相对路径（`file://`、exe、aiec.fun 三处通用）；
   - 旧直链兼容（`/tripmap/` 现是上海版，上线前用 curl 回读确认）；
   - 验收：无头 Edge 打开目录页断言卡片数/`href`/逐卡点入后 `window.__READY===true`；线上回读 200；375px 窄屏不重叠。
2. **P2 遗留收口**（可与 P3 同轮）：`probe.mjs --region <code>` 统一探针、`deploy_aiec.py --region <code>`、`fit_view.mjs`、模板统一太阳方位/`SAT_TINT`/车程色硬编码。
3. **P4**：上海版迁入 `regions/sh/` + 共享模板；按批扩展省份（江苏/浙江/安徽首批），命名走 `docs/naming-convention.md`。
4. **P5**：双通道分发（aiec.fun 多文件部署 + Tauri v2 exe 壳）；待用户拍板项见计划 §3（exe 体积策略、大省范围、港澳台是否纳入）。
5. **P6**：每阶段收口更新计划状态 + README。

## 7. 本轮工具坑（供复用）

- `write` 工具落盘脚本后再用 `python <绝对路径>` 执行；不要在同一 bash 调用里 `Set-Location` + 重定向写文件（会被安全策略拦）。
- 顶层 `rm -- "<绝对路径>" ...` 必须单独一条命令、不带 `Set-Location`、不带通配符/循环；经 `mavis-trash` 移交回收站。
- **禁止 `git add -A`**：`build_hn/` 有大量未跟踪的一次性脚本与 `logs/`/`cache/`；用 `git add -u` + 显式路径 `shared regions dist docs/naming-convention.md docs/handoff-2026-12-19-p2-multi-region.md`。
- 探针：`#baseSeg [data-base="sat"]` 可能为 null，需 `/卫星/` 文本兜底；canvas 用 `#gl`/`#geo`（id）而非 `canvas.gl`/`canvas.geo`。
- 无头 Edge 截图存在偶发瞬时离群（同一流程重复跑才能判定）：至少跑两次新版对照，再决定是否回归。
- 每轮收口前台账/文档里的数字（字节数、sha、文件数、行数）一律盘上回读；本轮 `regions/henan/assets/` 实际 18 个文件（旧摘要曾写 17）。
