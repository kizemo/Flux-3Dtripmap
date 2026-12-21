# Handoff · 2026-12-21 · N9 全国省道（primary）

> 自包含交接文档。读本文件即可掌握 N9 的背景、目标、本轮改动、验收证据、未验证项与下一棒（N10）。本轮**未 commit / 未 push / 未部署**（用户指示：「暂不提交，先推进 N9」）。

## 1. 背景与目标

- 全国旅行地图（`dist/cn/`，national split）按 `docs/plan-national-map-2026-12-20.md` §0/§6 的顺序逐层加图层：N7 高速（motorway）→ N8 国道（trunk）→ **N9 省道（primary）** → N10 县道（secondary，如继续）。
- N8 已落地：`roads_motorway.json`（z6）+ `roads_trunk.json`（z6）由 `shared/build.py::_merge_roads` 合并成单一 `roads` 对象、单一懒加载 `dist/cn/data/roads.js`；`shared/app.js` 的 `roadLodFade` 按 `k = state.viewDist / 760` 缩放 `ROAD_LOD`。
- N9 目标：新增 `regions/cn/assets/roads_primary.json`（仅 `class=primary`），构建期合并为三类 `roads`，不改运行时结构；补数据校验 / 无头探针 / 回归，更新文档。

## 2. 本轮改动

### 2.1 新增生成器 `build_cn/make_cn_roads_primary.py`（8,702 B，sha256[:8] `45f17ba1`）

- 复制 `make_cn_roads_trunk.py`，差异：`ROAD_CLASSES=["primary"]`、`ROAD_LABEL={"primary":"省道"}`、过滤 `cls != "primary"`、`cnt={"primary":len(roads)}`、输出 `roads_primary.json`。
- **缩放级别 Z=7**（trunk 版是 z6），缓存目录 `build_cn/cache/mvt7`，UA 注明 N9 primary。`POINT_BUDGET=520000`、`TOL_STEPS=[0.004,0.006,0.008,0.010,0.016,0.024,0.036]`。
- **关键发现**：OpenFreeMap（OpenMapTiles）z6 瓦片的 `transportation` 层只有 `motorway` / `trunk`（另有 ferry、*_construction），**没有任何 `primary`**（首跑 0 段）；z7 起出现 `primary`（抽样河南 z7 瓦片 primary 1,073 顶点）。所以 N9 需要联网补齐 z7 瓦片。
- 运行：`python -X utf8 build_cn\make_cn_roads_primary.py`（缺瓦片自动联网补齐；`--offline` 可复用已缓存）。本轮补齐 506 块 z7 瓦片（bbox 73.5/3.82/135.1/53.56，x=90..112 y=41..62，约 65 s），解码后 tol 0.004° 即达标：**62,118 段 / 291,047 顶点 / blob 1.66 MB**（日志 `build/logs/n9_gen_primary.log`）。

### 2.2 构建 `shared/build.py`

- national 且无 `roads.json` 时的 `parts` 列表追加 `roads_primary.json`（`_merge_roads` 通用，无需改）；注释更新为 N7/N8/N9。
- 重建：`python -X utf8 shared\build.py cn` 成功；合并结果（盘上回读）：`classes=["motorway","trunk","primary"]`、`labels={motorway:高速, trunk:国道, primary:省道}`、`counts={motorway:13540, trunk:20706, primary:62118}`、`segments=96364`、`points=557860`、`tol=0.004`、`source` 为三段拼接（z6 motorway + z6 trunk + z7 primary）。

### 2.3 运行时 `shared/app.js`

- **无需改动**：`ROAD_STYLE.primary={color:'#ffe066', w:1.1}`、`ROAD_LOD.primary={far:470,near:400}`、`buildRoads()`/`buildRoadLegend()`/`bindRoadClassUI()`/`setRoadClass()` 均按 `ROADS.meta.classes` 自动扩展；`roadLodFade` 的 `k=viewDist/760` 对 primary 同样生效。
- 河南 `viewDist=870` ⇒ k=1.1447 ⇒ primary far=538.0 / near=457.9：dist 870 → 0 隐藏；500 → 0.475 部分淡入；440 → 1 完全显示（探针实测）。

### 2.4 新增验收脚本

- `reports/check_n9_roads.py`（5,448 B）：解码 `roads_primary.json` 校验 segments/points/counts/classes/bbox；35/35 省级单元 bbox 内均有省道点；用 `build_cn/cache/mvt7` 原始 z7 primary 顶点（4,141 个抽样）验证简化误差上界：最坏 **0.0040°** ≤ tol+量化 0.0060°。
- `reports/n9_probe.mjs`（9,141 B）：14 项，见 §3。
- `reports/n8_probe.mjs` 小幅调整：合并元数据/图例断言从硬编码「34246 段 / 266813 点 / 2 行」改为「motorway 13540 + trunk 20706 计数 + segments≥34246 + legendRows≥2」，使 N8 门禁在追加等级后仍成立；N8 行为断言（LOD 870/720/620、trunk 勾选开关、懒加载）未动。

## 3. 验收门禁（2026-12-21 实测）

| 门禁 | 结果 | 说明 |
|---|---|---|
| `python -X utf8 reports\check_n9_roads.py`（新） | **PASS** | 2.22 MB；62,118 段 / 291,047 点与 meta 一致；范围 lon 73.503..135.095 / lat 3.825..53.563；35/35 省级单元有省道点；化简误差 worst 0.0040° ≤ 0.0060°（4,141 抽样） |
| `node reports\n9_probe.mjs`（新） | **14/14 PASS**，首屏 `__READY=6402 ms` | 首屏不加载 roads.js（URL `?v=75d1942f`）；进入河南懒加载 present + 1 个脚本标签；合并元数据 96364 段 / 557860 点 / tol 0.004 / 三类计数；三类网格 tris：motorway 128458、trunk 336676、primary 457858（均 >0）；图例 3 行「省道 62118 段 / 国道 20706 段 / 高速 13540 段」；LOD 870→trunk 0 primary 0 motorway 1；720→trunk 0.388 primary 0；620→trunk 1 primary 0；500→primary 0.475；440→primary 1 可见；`setClass('primary',false)`→fade 0 不可见且国道不受影响，重勾→fade 1 可见；console error=0 |
| `node reports\n8_probe.mjs`（回归，已兼容多等级） | 见 §3.1 | — |
| `node reports\n7_probe.mjs`（回归） | 见 §3.1 | — |
| `node reports\n0_probe.mjs`（回归） | 见 §3.1 | — |
| 旧门禁 n6/n4/n3/n2/n1/n1_regress | 见 §3.1 | — |

- 日志：`build/logs/n9_gen_primary.log`、`build/logs/n9_check_roads.log`、`build/logs/n9_probe.log`、`build/logs/n9_regress_*.log`；探针 JSON：`reports/n9_probe.json`；截图：`reports/n9_henan_roads.png`（probe 在 dist=440、省道全显时截取）。

### 3.1 回归门禁

本轮改动 `regions/cn/assets/roads_primary.json`、`shared/build.py`（parts 追加 primary）并重建 `dist/cn/data/roads.js` 与 `dist/cn/index.html` 后，在 `dist/cn` 上重跑回归，全部通过：

| 门禁 | 结果 | 关键读数 |
|---|---|---|
| `node reports\n8_probe.mjs`（已改为计数式断言） | **12/12 PASS** | `__READY=5926 ms`，合并元数据满足 motorway 13540 + trunk 20706 + segments≥34246 + points≥266813 + tol 0.004，图例 ≥2 行且含「高速 13540 段 / 国道 20706 段」 |
| `node reports\n7_probe.mjs` | **31/31 PASS** | `__READY=5860 ms` |
| `node reports\n0_probe.mjs` | **TOTAL=31 FAIL=0** | EXIT=0 |
| `node reports\n6_probe.mjs` | **27/27 PASS** | `__READY=6463 ms` |
| `node reports\n4_probe.mjs` | **22/22 PASS** | `__READY=5841 ms` |
| `node reports\n3_probe.mjs` | **40/40 PASS** | — |
| `node reports\n2_probe.mjs` | **33/33 PASS** | — |
| `node reports\n1_probe.mjs` | **29/29 PASS** | 深链视图=henan、过滤=337、遮罩开启、console error=0 |
| `node reports\n1_regress.mjs` | **20/20 PASS** | henan 245 站、旧深链 `#hn-189` 选中、console error=0 |

- 日志：`build/logs/n9_regress_n8_probe.log`、`n9_regress_n7_probe.log`、`n9_regress_n0_probe.log`、`n9_regress_n6_probe.log`、`n9_regress_n4_probe.log`、`n9_regress_n3_probe.log`、`n9_regress_n2_probe.log`、`n9_regress_n1_probe.log`、`n9_regress_n1_regress.log`（全部 EXIT=0）。
- 说明：仓库内没有 `reports\0_probe.mjs`，实际上对应文件是 `reports\n0_probe.mjs`；首轮循环里 `0_probe` 项因 MODULE_NOT_FOUND 退出（`build/logs/n9_regress_0_probe.log` → Node.js v26.13.0），随后单独补跑 `n0_probe.mjs` 得到 `TOTAL=31 FAIL=0`（`build/logs/n9_regress_n0_probe.log`）。

## 4. 关键设计与依据

1. **为何不用 z6**：z6 瓦片（N7/N8 缓存 `build_cn/cache/mvt6`）只有 motorway/trunk；primary 从 z7 出现。z7 全国 506 块（约 z6 144 块的 3.5 倍），下载 ~65 s、本地缓存可复用；z8/z9 会进一步膨胀且 primary 在 z7 已完整（N10 的 secondary 在 z8 抽样中未出现、z9 才出现，见 §6）。
2. **体积**：primary 62,118 段 / 291,047 点 / JSON 2.22 MB；合并后 `roads.js` 4,003,727 B ≈ 3.82 MiB，低于单层 8 MB 预算；`dist/cn` 合计 13,610,433 B ≈ 12.98 MiB，远低于 80 MB；roads.js 懒加载，不进首屏（首屏 `__READY` 6402 ms，与 N8 6002 ms 同档）。
3. **为何 tol 0.004 就停**：291,047 点 ≤ `POINT_BUDGET` 520000，无需放宽；数据校验证明简化误差 ≤ 0.004°。
4. **运行时零改动**：N8 的 `_merge_roads` 与 `meta.classes` 驱动设计已为多等级预留。图例按 classes 反转显示（省道在最上、高速在最下），底部文案「默认只画高速；放大后依次显示国道 / 省道 / 县道」与现状一致。
5. **`n8_probe` 兼容**：避免 N9 让 N8 历史门禁误报；改用计数断言替代合并总数硬编码，N9 的精确总数由 `n9_probe` 断言。

## 5. 提交白名单（待用户授权；只 `git add` 这些文件）

N8 遗留（仍未提交）：
- `shared/app.js`、`shared/build.py`、`dist/cn/index.html`、`dist/cn/data/roads.js`、`regions/cn/assets/roads_trunk.json`、`build_cn/make_cn_roads_trunk.py`、`docs/handoff-2026-12-21-n8-trunk.md`
- `docs/plan-national-map-2026-12-20.md`（N8+N9 均改过）

N9 追加：
- `regions/cn/assets/roads_primary.json`（新，2,215,145 B）
- `build_cn/make_cn_roads_primary.py`（新，8,702 B）
- `docs/handoff-2026-12-21-n9-primary.md`（新，本文件）
- `shared/build.py`（本轮追加 `roads_primary.json` 到合并列表）
- `dist/cn/data/roads.js`（4,003,727 B）、`dist/cn/index.html`（831,672 B，`?v=75d1942f`）

`git status` 白名单内当前变动：`M dist/cn/data/roads.js`、`M dist/cn/index.html`、`M shared/app.js`、`M shared/build.py`、`M docs/plan-national-map-2026-12-20.md`、`?? build_cn/make_cn_roads_trunk.py`、`?? build_cn/make_cn_roads_primary.py`、`?? regions/cn/assets/roads_trunk.json`、`?? regions/cn/assets/roads_primary.json`、`?? docs/handoff-2026-12-21-n8-trunk.md`、`?? docs/handoff-2026-12-21-n9-primary.md`。
**禁止纳入**：`build/verify/*`、`build/logs/*`、`build_cn/cache/**`（含 `mvt7/`）、`build_hn/**`、`reports/**`（探针/截图/日志均不入库）、`build/smoke/*`。
**注意**：N7 的 `shared/index_template.html`、`regions/cn/assets/roads_motorway.json`、`build_cn/make_cn_roads_motorway.py`、`docs/handoff-2026-12-21-n7-overview.md` 在 N8 handoff 中列为 N7 遗留；本轮 `git status` 里它们已不在未提交列表（说明已随某次提交入库或原本已提交），提交前用 `git status` 再确认。

## 6. 下一棒建议：N10 县道（secondary）

1. 复制 `build_cn/make_cn_roads_primary.py` → `make_cn_roads_secondary.py`：`ROAD_CLASSES=["secondary"]`、`ROAD_LABEL={"secondary":"县道"}`、过滤与计数相应替换、输出 `regions/cn/assets/roads_secondary.json`、缓存目录 `mvt9`、`Z=9`（z8 抽样未见 secondary，z9 才有；z9 全国瓦片约 4 倍于 z7 ≈ 2,000 块，先抽样确认 national bbox 的 z9 瓦片数与下载耗时）。
2. 先评估规模：secondary 数量远大于 primary（z9 单块抽样 632 顶点 vs primary 471），tol 0.004 可能数百万点。必要时放宽 `TOL_STEPS`（如上限加到 0.048）或降 `Z`（实验 z8.5 不可行 → 只能 z9/z10）；**必须先确认合并后 `roads.js ≤ 8 MB`**（当前 4.00 MB，余量约 4 MB；若 secondary JSON blob 超过 ~2.8 MB 就会超预算 ⇒ 需考虑：(a) 更大容差；(b) 把 roads.js 拆成 `roads_high.js`（motorway+trunk）与 `roads_low.js`（primary+secondary）两个懒加载分片并按 LOD 按需加载；(c) 只收录 `motorway∈?` 无。优先试 (a)，不行再评估 (b)，(b) 需要改 `shared/app.js` 的 `ensureRoads` 与 build.py 分片逻辑）。
3. `shared/build.py` 的 `parts` 追加 `roads_secondary.json`；运行时 `ROAD_STYLE.secondary={color:'#f2f6fa', w:0.8}`、`ROAD_LOD.secondary={far:330,near:265}` 已存在；注意河南 viewDist=870 ⇒ far=377.8/near=303.4，推近到 ~370 才淡入、≤300 全显。
4. 新增 `reports/check_n10_roads.py`（仿 check_n9_roads，含 mvt9 原始顶点化简误差 + 省级覆盖）与 `reports/n10_probe.mjs`（仿 n9_probe，图例 4 行、四类网格、LOD 370/330/300 档、secondary 开关）；`n9_probe`/`n8_probe` 的合并总数/图例行数断言需同步兼容（n9_probe 现在硬编码 96364/557860/3 行，追加等级后会失败，照 N8→N9 的做法改成计数 + `>=`）。
5. 回归 n9/n8/n7/n0 与旧门禁；更新 plan §9/§10 与本 handoff 命名规则（`docs/handoff-2026-12-21-n10-*.md`）。

## 7. 未验证 / 已知项

- **已提交 / 已推送 / 已部署**（2026-12-21 用户授权后执行，回执见 §11）：提交 `70e8973`、推送 `0e571fa..70e8973`；线上已为 N9 版（`https://www.aiec.fun/tripmap/cn/index.html`）。
- **单省构建未重跑**：`shared/build.py` 改动只在 national 且无 `roads.json` 时触发。
- **真机观感/FPS 未复核**：省道网格 457,858 三角形，仅在推近后显示；SwiftShader 下无头功能门禁未断言帧率，真实显卡下的性能与标签遮挡需人工确认。
- **数据覆盖以 OSM 为准**：仅取 `class=primary`；OSM 中国省道可能部分标为 secondary/tertiary 或 trunk，因此省道线网有少量间断；35 个省级单元 bbox 均有省道点，但未逐条对照官方 S 编号。
- **图例文案**：「默认只画高速；放大后依次显示国道 / 省道 / 县道」——前两级已实现，县道未做。
- `build_cn/cache/mvt7/`（506 块瓦片）为新增缓存，不入库；新会话重跑生成器需要网络或复用此缓存。

## 8. 本轮工具坑（避免重踩）

- **z6 无 primary**：直接拿 N8 的 z6 缓存跑 primary 会得到 0 段；先抽样统计各 class 再定 Z。
- 瓦片下载：`make_cn_roads_primary.py` 不带 `--offline` 即联网补齐缺失瓦片（8 线程，506 块约 65 s），已下载的自动跳过；先 `Tee-Object` 落日志再 `Select-Object -Last 25`，避免长输出回灌对话。
- 校验脚本用原始瓦片顶点比简化折线时，要先按资产 `bbox` 过滤原始顶点（瓦片边界超出 bbox 的顶点会被裁剪，否则最近距会得到 31622° 伪失败）。
- PowerShell 里 `python -X utf8 -c` 的长 here-string 若被权限闸门拦截（含疑似删除模式），改用 `edit`/`write` 工具。
- 探针进程会启动无头 Edge；不要用 `--headless` 以外的参数变更；N8/N9 探针脚本写法一致，复制后改断言即可。

## 9. 数据回读清单（盘上实测，2026-12-21）

| 路径 | 字节 | sha256[:8] | 备注 |
|---|---|---|---|
| `regions/cn/assets/roads_primary.json` | 2,215,145 | `98f214a2` | 62,118 段 / 291,047 点 / tol 0.004 / z7 |
| `regions/cn/assets/roads_trunk.json` | 1,229,393 | `ec6888df` | 20,706 段 / 189,044 点（未变） |
| `regions/cn/assets/roads_motorway.json` | 559,500 | `50266010` | 13,540 段 / 77,769 点（未变） |
| `dist/cn/data/roads.js` | 4,003,727 | `61e678ab` | 合并 96,364 段 / 557,860 点；URL `?v=75d1942f` |
| `dist/cn/index.html` | 831,672 | `0c27176c` | 壳 + `__ROADS_URL` |
| `dist/cn/data/` 合计 | 12,778,761 | — | 7 文件（base 2,897,743 / elev 400,477 / ranges 14,915 / region 350,690 / roads 4,003,727 / spots 5,102,022 / waterlabels 9,187） |
| `dist/cn/` 合计 | 13,610,433 | — | ≤80 MB |
| `build_cn/make_cn_roads_primary.py` | 8,702 | `45f17ba1` | Z=7，mvt7 缓存 506 块 |
| `reports/check_n9_roads.py` | 5,448 | `4d5f6f99` | PASS |
| `reports/n9_probe.mjs` | 9,141 | `15f71d32` | 14/14 PASS |
| git HEAD（feat 提交） | `70e8973` | — | `feat(cn): add national trunk and primary road layers (N8, N9)`；回执见 §11 |

## 10. 接力提示

下一会话请先读：`docs/handoff-2026-12-21-n9-primary.md`（本文件）、`docs/plan-national-map-2026-12-20.md`、`docs/naming-convention.md`；N8+N9 已获授权提交/推送/部署（回执见 §11），下一步按 §6 推进 N10 县道（secondary）；后续任何新的提交/推送/部署仍需当轮用户授权，提交只 `git add` 本文件 §5 白名单文件。

## 11. 提交 / 推送 / 部署回执（2026-12-21，用户授权「授权提交、推送并部署」后执行）

- **提交**：白名单 11 文件 `git add`（`shared/app.js`、`shared/build.py`、`dist/cn/index.html`、`dist/cn/data/roads.js`、`regions/cn/assets/roads_trunk.json`、`regions/cn/assets/roads_primary.json`、`build_cn/make_cn_roads_trunk.py`、`build_cn/make_cn_roads_primary.py`、`docs/handoff-2026-12-21-n8-trunk.md`、`docs/handoff-2026-12-21-n9-primary.md`、`docs/plan-national-map-2026-12-20.md`；`build/verify/*`、`build/logs/*`、`build_cn/cache/**`、`build_hn/**`、`reports/**`、`build/smoke/*` 均未入库）→ 提交 `70e8973`（全 SHA `70e8973ca844d284d136f0a6aec44fbe8e971b4b`），标题 `feat(cn): add national trunk and primary road layers (N8, N9)`（11 files changed, 877 insertions(+), 13 deletions(-)）。
- **推送**：首次 `git push origin main` 因本地代理 `127.0.0.1:7897` 的 TLS 握手失败（`schannel: failed to receive handshake`）；绕过代理 `git -c http.proxy= -c https.proxy= push origin main` 成功 `0e571fa..70e8973 main -> main`，`git ls-remote origin refs/heads/main` 回读一致（`70e8973ca844d284d136f0a6aec44fbe8e971b4b`）。
- **部署**：`python -X utf8 build\deploy_aiec.py --region cn`，8 文件全部「远端 sha256 => OK」（日志 `reports/deploy_n9_cn.log`）：index.html 831,672 B `0c27176c…`；base.js 2,897,743 B `469b478f…`；elev.js 400,477 B `2da30cc4…`；ranges.js 14,915 B `f5ab6aff…`；region.js 350,690 B `0dfc8dad…`；roads.js 4,003,727 B `61e678ab…`；spots.js 5,102,022 B `84120598…`；waterlabels.js 9,187 B `fd1ab35a…`。
- **线上回读**（`reports/online_cn_check.py`，日志 `build/logs/online_check_n9.log`）：线上 `index.html` 832,144 B（本地 831,672 B，差 472 B 为 Cloudflare beacon 注入）；`roads.js` 4,003,727 B sha256[:8] `61e678ab`、`spots.js` 5,102,022 B sha256[:8] `84120598` 均与本地一致；首屏 6 个数据脚本带 `?v=`。
- **部署后线上验收**（`reports/online_verify.mjs`，无头 Edge + SwiftShader，1600×950）：**10/10 PASS**，首屏 `__READY` 13826 ms；页头 `7521 站 · 378 城市 · 中国 · 3D 旅行地图`；SPOTS/pins 7521；默认全国全景；首屏未加载 roads.js；`__ROADS_URL='data/roads.js?v=75d1942f'`（与本地 N9 壳一致）；console error=0；日志 `build/logs/online_verify_n9.log`。
- **未做**：线上有头 GPU 帧率与省道观感未复核（本地探针只断言功能与网格）；`dist/index.html`、`dist/regions.json` 未改（目录页未登记 cn）；`dist/sh` / `dist/henan` 未重打包；N10 县道未开始。
- 本轮部署/回读日志 `reports/deploy_n9_cn.log`、`build/logs/online_check_n9.log`、`build/logs/online_verify_n9.log` 及补丁脚本为本地未跟踪文件，不入库。
