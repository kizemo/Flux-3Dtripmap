# Handoff · P1 路径与技能同步（2026-12-19）

> 自包含交接卡。上一阶段：`docs/handoff-2026-12-19-migration-and-plan.md`（迁移收尾 + 全国路线图，含 P0–P6 全文）。
> 本轮完成 **P1**，并补齐 P0 遗留的根 `README.md` 多地图化（P6 收口项）。P2–P5 未开始。

## 1. 背景与目标

- 仓库已从 `G:\SH_tripmap` 迁到 `F:\soft\00selfmade\Flux_3Dtripmap`（GitHub `kizemo/Flux-3Dtripmap`）。
- P0 的提交已于上一轮落在 `6c1465b`（feat(henan): add Henan tripmap, pipeline assets and migration plan），白名单外的一次性 `_` 脚本仍以未跟踪状态留在 `build_hn/`。
- P1 目标：清理仓库内旧盘符路径 `G:\SH_tripmap`（技能文档、核心管线/探针脚本），同步部署副本 `D:\Users\Duanyi\.minimax\skills\tripmap\` 并 lint 通过。
- **P1 提交回执**：`4da33e4 chore(p1): derive repo paths from script location and sync tripmap skill`（36 文件，+220/-91，含本 handoff 与 README），已 push 到 `origin/main`（`6c1465b..4da33e4`）。

## 2. 本轮改动（P1）

### 2.1 技能文档（路径直改为当前仓库绝对路径）
- `skill-tripmap/SKILL.md`：4 处 `G:\SH_tripmap` → `F:\soft\00selfmade\Flux_3Dtripmap`。
- `skill-tripmap/references/gates-and-porting.md`：18 处旧路径（15 处反斜杠写法 + 3 处 `G:/SH_tripmap` 正斜杠写法，含 1 处 JS 字符串双反斜杠 `G:\\SH_tripmap`）→ 新路径对应写法。
- 其余 reference（`data-and-pipeline.md` / `labels-and-ui.md` / `visual-spec.md`）不含盘符路径，只保留产品名 `SH_tripmap` 的叙述，未改。
- 同步：`skill-tripmap/` → `D:\Users\Duanyi\.minimax\skills\tripmap\` 全量覆盖（8 文件，246,114 B，比之前 245,712 B 多 402 B，来自路径变长）。

### 2.2 探针 / 校验脚本改为「按脚本位置推导仓库根」（12 个 ESM + 1 个 HN 探针）
- `build/verify.mjs`、`verify_iso.mjs`、`verify_layers.mjs`、`verify_basemap.mjs`、`verify_roadlabels.mjs`、`smoke_iso.mjs` 及 `build_hn/` 同名 6 个副本：
  - 删除 `const ROOT = 'G:\\SH_tripmap'` 与 `const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html'`；
  - 改为 `ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')`、`PAGE = pathToFileURL(path.join(ROOT, 'SH_tripmap.html')).href`；
  - `OUT` 常量（build/verify、build/smoke）改为 `path.join(ROOT, ...)`。
  - 文件内其余 `ROOT + '\\build\\...'` 写法不变（ROOT 仍为反斜杠绝对路径，保持兼容）。
- `build_hn/probe_hn.mjs`：`--html` 默认值改为 `pathToFileURL(path.join(ROOT, 'hntripmap.html')).href`；用法注释同步。
- 注：`build_hn/verify*.mjs` 是 SH 校验脚本的历史副本（指向 `SH_tripmap.html`），本轮只做路径去硬编码，未改其语义。

### 2.3 Python 数据脚本（`build/` 与 `build_hn/` 同名旧副本共 16 个文件）
- `dedupe_spots_final.py` / `dedupe_spots_pass2.py` / `dedupe_spots_pass3.py` / `merge_spots_r91b.py`（build 4 个 + build_hn 4 个）：`ROOT = r'G:\SH_tripmap'` → `ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))`。
- `fix_spots.py`（2 个）：`p` 改为 `os.path.join(仓库根, "data", "spots.json")`，顶部补 `import os`。
- `summarize_report.py`（2 个）：`OUT` 改为 `os.path.join(os.path.dirname(os.path.abspath(__file__)), 'verify')`。
- `probe_mvt.py`（2 个）：`build/` 副本 `sys.path.insert(0, 脚本所在 build 目录)`；`build_hn/probe_mvt.py` 仍指向仓库根 `build/`（build_hn 无 `mvt.py`）。
- `make_ctrip.py`（2 个）：仅用法注释去盘符。
- `build/run_gates_2026_12_13g.ps1`、`run_gates2/3/4_...ps1`：`$R = 'G:/SH_tripmap/build'` → `$R = $PSScriptRoot`。

### 2.4 一次性修复脚本（未入库，审计留痕）
- `build_hn/_p1_fix_paths.py`（幂等：已干净文件 SKIP）。保留原文件 BOM 与换行符。
- `build_hn/logs/probe_hn.json` 因本轮复跑探针更新（`html` 字段变为新路径 `file:///F:/soft/00selfmade/Flux_3Dtripmap/hntripmap.html`）。

### 2.5 README（P0 遗留项补做）
- 根 `README.md` 由「上海周边 3D 旅行地图」改写为多地图项目 `Flux-3Dtripmap`：已收录地图表（上海周边 / 河南）、路线图指针、通用操作、目录结构、数据来源。

## 3. 验收证据（盘上回读）

| 项 | 结果 |
|---|---|
| 技能仓库旧路径扫描（`skill-tripmap/`） | **0 命中**（`G:[\\/]+SH_tripmap`） |
| 部署副本旧路径扫描（`D:\Users\Duanyi\.minimax\skills\tripmap\`） | **0 命中** |
| 技能 lint（`lint-skill.js` 对部署目录） | **✓ All checks passed**（LINT_EXIT=0；SKILL.md 151 行、4 个 reference 链接可解析） |
| 部署副本 | 8 文件 246,114 B |
| 核心脚本残留扫描（build + build_hn，非 `_` 前缀、非 dbg_/diag_/patch_，103 个文件） | **0 命中** |
| `python -m py_compile` 本轮改过的 16 个 py | 全部通过（EXIT=0） |
| 河南探针 `node build_hn/probe_hn.mjs`（默认路径推导，无 `--html` 参数） | **ALLDONE**，EXIT=0，elapsedMs=22984；`html=file:///F:/soft/00selfmade/Flux_3Dtripmap/hntripmap.html`；ready=true，spots=245，cities=18，consoleErrors=0 / pageErrors=0 / failedReq=0，forbidHits=[]，mustMiss=[]，pinsVisible=149 / pinsHidden=96，marginsOut=1 / marginsNotVis=0（红旗渠 y=20 为既有限制），layers.peaks={mountains:45,named:51,alt:8,ranges:9}；交互 maskOff/maskBack/viewSH/viewAll/sat 均通过 |
| 产物哈希未变（HTML 未改） | `hntripmap.html` 12,014,664 B sha256 `7fb7ba3cc35940a6f42010a6b1e4c20863523466b441cd617d6b5c2e9d1d58d9`；`SH_tripmap.html` 28,273,886 B sha256 `9a78d2c1f2df4219997b608ad6cbe713571c5f3f3ce6db29597a5ffdf16dfa18` |

## 4. 未做 / 未验证

- **未逐一执行**修改过的 `verify_*.mjs` / `smoke_iso.mjs` 全量门禁（本轮只做了语法改写 + 河南探针复跑；SH 版 verify 脚本若要回归需按需跑，均会生成截图与 report 到 `build/verify`）。
- `build/` 与 `build_hn/` 内以 `_` 前缀、`dbg_*`、`diag_*`、`patch_*` 开头的一次性脚本未改（按计划保留，仍含旧盘符路径）。
- 历史交接文档 `docs/handoff-2026-12-1*.md` 中的 `G:\SH_tripmap` 为历史记录，未改写。
- 未部署（aiec.fun 仍是上海版 `index.html`）；未做 P2–P5。
- 未重新肉眼复核渲染（产物字节未变，按哈希等价推断）。

## 5. 下阶段建议（按计划 P2 → P6）

1. **P2 多区域架构收敛**（计划 §P2，1–2 天）：
   - 抽共享层 `shared/`（`index_template.html`、`app.js`、`app.css`、three.min.js、通用构建/探针/部署函数），区域目录只留 `region.json`（bbox、默认视角、车程拟合参数、分档阈值、LV_GATE/NAME_GATE、去重阈值）+ `spots.json` + `assets/`；
   - 把 `build_hn/apply_hn_patch.py` 与 `_patch_spots_ranges.py` 的手改变量回写进模板/配置，禁一次性补丁；
   - 补 `fit_view.mjs` 自动默认视角与换区域数值推导；`build.py --region henan`、`probe.mjs --region`、`deploy_aiec.py --region`；
   - 完成判据：新模板重出河南版，与现 `hntripmap.html` 语义/像素对比 + 门禁全绿。上海版留 P4 再迁。
2. **P3 地图目录页**、**P4 全国 34 省扩展**、**P5 双通道分发（网页 aiec.fun + Tauri v2 exe）** 见计划文档 §P3–P5（待用户拍板项仍列在计划 §3）。
3. P6 收口：每阶段落 handoff + 更新计划状态 + README。

## 6. 本轮工具坑

- 本轮 bash 工具中「`cd` 后再写文件/复制」被安全策略拦（`write/delete targets cannot be verified safely after a command working directory change`）→ 用绝对路径代替 `cd`。
- PowerShell 向 python 传正则时反斜杠转义易走样（`\\\\` 经 pwsh 双引号）；扫描/改写建议写成独立的 `.py` 脚本文件执行。
- 一次性改写脚本要幂等：第二次运行时对已干净文件直接 SKIP，否则断言会中断。
