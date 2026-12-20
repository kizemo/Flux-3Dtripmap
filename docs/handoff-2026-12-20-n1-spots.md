# Handoff · 2026-12-20 · N1 全国景点合入（sh 2,578 + 河南 245 → 全国 2,822）

> 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`（分支 `main`，origin `https://github.com/kizemo/Flux-3Dtripmap.git`）
> 上游规划：`docs/plan-national-map-2026-12-20.md` · 命名：`docs/naming-convention.md` · 上一棒：`docs/handoff-2026-12-20-n0-skeleton.md`
> 本文件自包含：背景、目标、裁决、已完成、盘上数字、证据路径、未完成、已知项、工具坑、下一棒计划。

## 0. 当前状态（2026-12-20 盘上复核）

- **本会话阶段任务已完成**：N1（全国景点合入 + 视图按省过滤 + 全国尺度阈值）落地；N1 探针 **29/29 PASS**、旧路径回归 **20/20 PASS**（详见 §3.4）。
- **git**：本轮改动**已提交并推送** —— 提交 `c71656c`（`feat(n1): merge 2822 national spots into cn map with province-scoped filtering`）；`git ls-remote origin refs/heads/main` 回读 `c71656c00f226cecf3d446d9a6204d7a4233a8ab`，与本地 HEAD 一致。提交按白名单显式 `git add`（禁止 `git add -A`），共 11 个文件。
- **未做 / 待授权**：① 部署 aiec.fun 未获授权，线上与 `dist/cn/` 均未上传；② `dist/sh/index.html`、`dist/henan/index.html` 未用新共享运行时重打包（本轮回归用的是 `build/smoke/n1_regress_*.html` 临时副本，正式产物未被覆盖）；③ **N2（山系名称）未开始**。
- **下阶段入口**：按本文 §7 与 `docs/plan-national-map-2026-12-20.md` §6 从 N2 开始（全国山系名称层）。

## 1. 背景与目标

- 2026-12-20 用户指示：放弃分省地图，统一做**一份全国 3D 旅行地图**；区域 = 视图预设 + 区域遮罩；左上角下拉切换；逐层推进顺序：区域遮罩 → 景点 → 山系 → 水系 → 5A → 4A → … → 高速 → 国道 → 省道。
- 上一棒已完成 N0（全国骨架 + 区域遮罩 + 下拉 + hash 深链），`regions/cn/spots.json` 不存在。
- 本轮任务：执行 **N1** —— 把 `regions/sh/spots.json`（2,578）与 `regions/henan/spots.json`（245）去重合并进 `regions/cn/spots.json`；按视图（省份）收窄图钉 / 清单 / 导览；按全国尺度重调 `lvGate` / `nameGate`；抽样站门禁 + 旧路径回归。**部署未授权前不得动线上；commit/push 仅白名单，禁止 `git add -A`。**

## 2. 裁决（本轮做定的事）

1. **去重口径**：同名 + 同城市 + 直线距离 ≤ 25 km ⇒ 同一处，保留信息更全的一条（等级 > 介绍 > 提示 > 关键词 > 区域字段）；跨源同名 + ≤ 15 km ⇒ 同一处。实际命中 **1 条**：合肥「巢湖市博物馆」两条（相距 20.42 km），保留带 3A 等级的 `sd11d31d9`，丢弃无等级的 `s01bcd49e`。
2. **prov（省份归属）**：由景点 `city` 映射到 `regions/catalog.json` 的省级代码；上海周边沿用历史特例代码 `sh`。映射表在 `build_cn/merge_cn_spots.py` 的 `CITY_PROV`。**0 个城市未映射**（`unknownCities` 为空）。
3. **tier 全国统一重算**：原 sh 分档（基准上海，≤1.5h/1.5–3h/3–4.5h/4.5–5h）与河南分档（基准郑州，≤1h/1–2h/2–3.5h/3.5h+）口径不同，不可直接合并 ⇒ 按 `driveMin` 统一重算：A ≤60 min、B ≤120 min、C ≤210 min、D >210 min；原值保留在 `srcTier`。**1,460 站的 tier 被重算**。`driveMin` 仍相对各自基准点（上海 / 郑州），两套基准互不可直接比较 —— 已写进 `meta.note`。
4. **视图过滤口径**：视图 `filter.provinces` 命中的省份景点才可见。`sh` 视图的 filter 由 `["sh","shanghai"]` 改为 `["sh","jiangsu","zhejiang","anhui","jiangxi"]`，与其遮罩单元（沪苏浙皖 + 上饶）对齐 —— 否则上海周边视图只能看到 226 个上海本地站，看不到苏浙皖的 2,351 个站。
5. **全国尺度阈值**：`lvGate` 由分省口径 `[1e9,1e9,650,500,380,380]` 放宽到 `[1e9,1e9,1200,1000,900,900]`，`nameGate` 由 `[380,380,300,250,210,210]` 放宽到 `[1200,1200,900,700,600,600]`。依据：全国视图相机距离 ≈ 5304，省视图 ≈ 540–690；原阈值下全国视图只能显示 5A/4A 且不显示名称，省视图下 3A/2A 全部被闸门挡掉。
6. **全国模式聚焦口径**：`focusSpot` 原本用固定 `dist` 62/92/128/168（分省尺度），全国模式下改为 `当前视图 dist × 0.18`（夹在 40–DIST_MAX），否则在全国图上点击景点会飞到过近的位置。

## 3. 已完成

### 3.1 合并脚本与数据（新增）

| 文件 | 字节 | 说明 |
| --- | ---: | --- |
| `build_cn/merge_cn_spots.py` | 9,599 → 实际见盘 | 合并 + 去重 + 分档重算 + 报告生成；`python build_cn\merge_cn_spots.py` 幂等可重跑（0.1 s） |
| `regions/cn/spots.json` | 1,657,563 | 全国景点层（2,822 站） |
| `reports/n1_merge_report.json` | — | 合并报告：去重明细 / 分省 / 分级 / 分档统计 |

**盘上回读的关键数字**（`reports/n1_merge_report.json`）：
- 输入 2,823（sh 2,578 + henan 245）→ **输出 2,822**（去重 1 条）。
- 分省：`zhejiang` 1,207 / `jiangsu` 799 / `anhui` 312 / `henan` 245 / `sh` 226 / `jiangxi` 33。
- 分级：5A 176 / 4A 861 / 3A 488 / 2A 95 / 1A 1 / 未评级 1,201。
- 分档（重算后）：D 1,091 / C 1,065 / B 538 / A 128。
- 来源：sh 2,577 + henan 245；城市数 49；`tierChanged` 1,460；`unknownCities` 空；`idRenamed` 空。

### 3.2 运行时改造（`shared/app.js`，补丁脚本 `reports/patch_n1.py`）

- 新增 `viewHit(s)`：`state.viewFilter.provinces` 命中 `s.prov` 才可见；非全国模式恒真。
- `spotVisible` = 车程档 + 景区等级 + `viewHit` ⇒ 图钉 / 清单 / 导览顺序 / 等级图例全部随视图收窄。
- 新增 `updateStat()`：顶栏统计在��国模式显示「当前视图可见站数 · 城市数 · 视图名（全国共 N 站）」；分省模式保持原样。`applyView` 与 `boot` 均调用。
- `focusSpot`：全国模式按当前视图距离等比拉近（见 §2 裁决 6）。
- `applyView` 的 hash 重写：仅当 `opts.keepSpot` 且该景点仍在新视图范围内时保留 `/spot=` 段；否则丢弃（避免深链指向外省站点）。
- **修复深链 bug**：`boot()` 里 `applyView` 的 `replaceState` 会抹掉 hash 的 `/spot=` 段，导致 `#/region=henan/spot=hn-131` 冷启动后选不中景点。修复方式：boot 中在 `applyView` 之前捕获 `bootHash`，选景点时用它而非重新解析。
- **修复跨视图残留 bug**：切换区域后原选中景点若不在新视图范围内 ⇒ 清掉 `state.active` 并关闭详情面板（原先会留着外省站点的详情）。
- `window.__app` 新增出口：`spots / tiers / cfg / spotVisible / viewHit / updateStat`（供探针断言）。
- BOM + CRLF 保持不变（`app.js` 151,348 B，bom=True，CRLF 行尾、0 裸 LF）。

### 3.3 配置与产物

- `build_cn/make_cn_assets.py`：`gen_views` 的 `sh` filter 改为 5 省码（见 §2 裁决 4）；`region.json` 的 `lvGate` / `nameGate` 放宽（见 §2 裁决 5）；`about` 文案更新到 N1 口径。重跑 `python build_cn\make_cn_assets.py views` 产出 `regions/cn/views.json`（10,460 B / 35 视图 / missing=[]）与 `regions/cn/region.json`（3,913 B）。
- 产物 `python shared/build.py cn`（`dist/cn/`）：
  - `index.html` **801,974 B**（壳 ≤ 2 MB 达标）
  - `data/base.js` 2,897,743 B + `data/elev.js` 400,477 B + `data/region.js` 350,690 B + `data/spots.js` 1,656,948 B（4 文件合计 **5,305,858 B ≈ 5.31 MB**，单层 ≤ 8 MB 达标；全国首屏层总量 ≈ 5.31 MB ≤ 30 MB 达标）
  - 构建输出：`written (national split): ... dist\cn\index.html 0.8 MB | data 4 files 5.31 MB | views 35 | regions 35 | clean True | sat True`

### 3.4 门禁证据

1. **N1 探针** `reports/n1_probe.mjs` → `reports/n1_probe.json`：**29/29 PASS**，`console error = 0`。覆盖：
   - 全国：`SPOTS=2822`、城市 49、图钉数 = 景点数、统计文本「2822 站 · 49 城市」。
   - 视图过滤：河南视图可见 245 且省份集合仅 `henan`、清单「245 站」、图钉未隐藏 245、遮罩开；上海周边视图可见 2,577 且命中 5 个省码（`anhui,jiangsu,jiangxi,sh,zhejiang`）；浙江视图可见 1,207 且仅 `zhejiang`；回全国恢复 2,822 且不遮罩。
   - 阈值：`lvGate` / `nameGate` 已是全国尺度。
   - 抽样站（10 站，分层覆盖 5A/4A/3A/2A/未评级 × 浙苏皖豫沪赣）：详情面板全部可用、active 正确、hash 含 `spot=`。
   - 深链冷启动 `#/region=henan/spot=hn-131`：视图 = henan、选中 = hn-131、过滤 245、遮罩开、console error 0。
   - 裸 `#henan` 深链仍可用。
2. **旧路径回归** `reports/n1_regress.mjs` → `reports/n1_regress.json`：**20/20 PASS**。用 `python shared/build.py sh|henan --out build/smoke/n1_regress_*.html` 构建的临时副本（**未覆盖 `dist/sh`、`dist/henan`**）：
   - sh：2,578 站 / 31 城 / 遮罩开 / 下拉隐藏 / 品牌标题可见 / 旧 `#bund` 深链仍选中 / console error 0。
   - henan：245 站 / 18 城 / 其余同上 / 旧 `#hn-189` 深链仍选中 / console error 0。
3. **截图肉眼复核**：`reports/n1_all.png`（全国：只见 5A/4A 徽标，按闸门收敛，底图/地形/水系可见）、`reports/n1_henan.png`（河南 9.8×，245 站名称与徽标可见，省外暗背景）、`reports/n1_sh.png`（上海周边 7.7×，2,577 站标签密度与旧版接近）、`reports/n1_deeplink.png`（深链落点）。

## 4. 本轮未完成 / 未验证

- **部署未授权**：未动 aiec.fun；`dist/cn/` 未上传；旧 `dist/index.html`、`dist/sh/`、`dist/henan/` 未改。
- **正式分省产物未重打包**：`dist/sh/index.html`（28 MB）与 `dist/henan/index.html`（12 MB）仍是旧共享运行时产物。本轮对 `shared/app.js` 的改动对分省路径无行为影响（回归 20/20 已证），但**正式产物不含本轮运行时改动**；若要发布需用户授权后重跑 `python shared/build.py sh` / `henan`。
- **N2 未开始**：`regions/cn/assets/ranges.json` 不存在（`Test-Path` = False），山系名称层未落地。
- **观感仅无头 Edge + SwiftShader 截图**，未人工真机 / 线上验证。
- **景点无照片**：`regions/cn/assets/photos.json` 不存在 ⇒ 全国图详情页全为无图占位卡（沿用河南版策略，规划 §1 已定：全国图不内嵌照片）。

## 5. 已知项与风险（下一棒注意）

1. **driveMin 双基准不可比**：上海站以人民广场、豫站以二七广场为基准，两套数值横向比较无意义。侧栏「按车程排序」在跨省视图下是**各自区域内的相对顺序**，不是全国统一距离排序。若要全国口径排序，需另立「距全国基准点」字段（N4+ 再定）。
2. **tier 语义已改**：全国图 tier 是「按统一分钟阈值重算」，与 sh / henan 旧分档含义不同（图例文案已同步为「≤1h / 1–2h / 2–3.5h / >3.5h」）。旧图不受影响。
3. **未评级占比高**：2,822 站里 1,201 站未评级（占 42.6%），主要来自 sh 的携程全量池。N4/N5 采集 5A/4A 名录后此比例会下降，届时需重跑本探针确认等级图例与 `lvGate` 仍适配。
4. **`panoPitch=π/2` 未改**：N0 遗留项，「恢复视角」仍为正俯视（只解锁 `topLock`）。若要倾斜全景需改 `regions/cn/region.json` 的 `panoPitch` 并同步 `views.json` 各视图 `pitch`。
5. **遮罩 `outsideRatio` 语义**：来自 `buildMaskTexture`（纹理内非范围比例），不是面积占比；断言遮罩请用 `__app.maskAtGeo(lon,lat)`。
6. **无 `mask.png`**：构建时打印 `!! 缺 mask.png：退回运行时按行政区多边形生成遮罩`，属预期（全国图为动态遮罩）。

## 6. 本轮工具坑 / 可复用命令

- PowerShell 命令行内嵌 python 时，`\"` 转义会被 pwsh 解析吃掉 —— 改用 `edit` 工具或 `reports/patch_*.py` 脚本改文件，别在命令行里堆转义。
- `app.js` / `make_cn_assets.py` 都是 **UTF-8 BOM + CRLF**；补丁脚本按 `\r\n` 自动适配（`reports/patch_n1.py` 的 `sub()` 已做换行归一）。
- 探针脚本放 `reports\`，用 `createRequire(path.join(ROOT,'build','package.json'))` 加载 `playwright-core`（仓库根无 node_modules）；Edge 参数 `--allow-file-access-from-files --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars --force-device-scale-factor=1`，视口 1600×950，等 `window.__READY===true`。
- `node reports\n1_probe.mjs` / `node reports\n1_regress.mjs`。两个探针输出用 `Select-Object -Last N` 会缓冲，**长跑请后台执行**（本轮两次都是后台跑）。
- `python shared\build.py cn` 构建全国图；`python build_cn\make_cn_assets.py views` 重生成 views/region；`python build_cn\merge_cn_spots.py` 重跑合并（幂等）。

## 7. 下一棒计划

1. **N2（山系名称）**：把 `regions/henan/assets/ranges.json`（9 条河南山系）并入 `regions/cn/assets/ranges.json`，再补全国主要山系（太行山、秦岭、燕山、天山、昆仑山、喜马拉雅、嵩山等）；确认 `build.py` 会把 `ranges.js` 落到 `dist/cn/data/`（代码已有 `("ranges.js", bool(ranges), ...)` 分支，但 `regions/cn/assets/ranges.json` 缺失 ⇒ 本轮 `dist/cn/data/` 只有 4 个文件，**ranges.js 未生成**）；运行时 `buildPeakLabels` 需要能按视图收窄。
2. **N3（水系名称）**：`regions/cn/assets/water_labels.json`（长江、黄河、珠江、黑龙江、塔里木河、鄱阳湖、太湖、青海湖等）。注意全国图幅下 `buildWaterLabels` 的 LOD 阈值要按全国尺度调（参照 N1 对 `lvGate` 的做法）。
3. **N4（全国 5A 名录）**：采集全国 5A 名录（约 350 家量级）并入 `regions/cn/spots.json`，补齐当前仅 176 站（其中含未在名录中的手工点）覆盖的省份空白；采集完重跑 `build_cn/merge_cn_spots.py` 的**扩展版**（需把新名录并入合并流程，并同步 N4 的 `level` / `prov` / 坐标口径）。
4. **体积监控**：`dist/cn/data/spots.js` 现 1.66 MB；N4 5A + N5 4A 之后可能到 3–5 MB，仍在 8 MB 单层预算内，但需按 plan §6 要求在 N4 收口时记录「单层体积 / 首屏时间实测」。
5. **待用户授权的两件事**（不要自行动）：① 重打包 `dist/sh` / `dist/henan` 让共享运行时改动进正式产物；② 部署 `dist/cn/` 到 aiec.fun。

## 8. 交接速查

- 规划：`docs/plan-national-map-2026-12-20.md`（§6 N0–N9 路线图、§7 预算、§9 现状、§10 下一棒）
- 命名：`docs/naming-convention.md`（`cn` 特例、视图代码、分片打包）
- 上一棒：`docs/handoff-2026-12-20-n0-skeleton.md`
- 合并脚本：`build_cn/merge_cn_spots.py`；资产脚本 `build_cn/make_cn_assets.py`；补丁脚本 `reports/patch_n1.py`
- 探针：`reports/n1_probe.mjs`（29/29）、`reports/n1_regress.mjs`（20/20）；报告 `reports/n1_probe.json`、`reports/n1_regress.json`、`reports/n1_merge_report.json`
- 运行时：`shared/app.js`（national 分支）、`shared/index_template.html`、`shared/app.css`、`shared/build.py`
- 产物：`dist/cn/index.html` + `dist/cn/data/{base,elev,region,spots}.js`
- 截图：`reports/n1_all.png`、`n1_henan.png`、`n1_sh.png`、`n1_deeplink.png`
