# Handoff · 2026-12-20 · N0 全国骨架（区域遮罩 + 左上角下拉 + hash 深链）

> 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`（分支 `main`，origin `https://github.com/kizemo/Flux-3Dtripmap.git`）
> 上游规划：`docs/plan-national-map-2026-12-20.md` · 命名：`docs/naming-convention.md` · 上一棒：`docs/handoff-2026-12-20-p4-sh-migration.md`
> 本文件自包含：背景、目标、裁决、已完成、盘上数字、证据路径、未完成、已知项、工具坑、下一棒计划。

## 0. 当前状态（2026-12-20 12:17 盘上复核）

- **本会话阶段任务已全部结束**：N0（全国骨架 + 区域遮罩 + 左上角下拉 + hash 深链）完成；第四次全量 `build/verify.mjs` 已 PASS（2578 站，`fails=[]`、`errors=[]`、`consoleErrors=[]`，11:04:17 完成，PID 230668 已退出）。
- **git**：HEAD `edab4de`（`docs(n0): record full verify PASS (2578 stations, fails 0)`），`origin/main` 回读 `edab4de1e2f43442ec3e6e6a11a3a6bb71e3d656`；白名单文件无未提交改动（`git status` 只剩历史遗留的 `build_hn/` 下未跟踪脚本等，与本轮无关）。
- **未做 / 待授权**：① 部署 aiec.fun 未获授权，线上与 `dist/cn/` 均未上传；② `dist/sh/index.html`、`dist/henan/index.html` 尚未用 N0 修改后的共享运行时重打包（当前已提交版本仍是旧共享运行时产物，verify 也是针对它跑的）；③ **N1（景点合入）尚未开始**，`regions/cn/spots.json` 不存在（`Test-Path` = False）。
- **下阶段入口**：按本文 §7 与 `docs/plan-national-map-2026-12-20.md` §6 从 N1 开始（合并 `regions/sh/spots.json` 2,578 + `regions/henan/spots.json` 245 进 `regions/cn/spots.json`，按视图过滤，按全国尺度重调图钉缩放与 `lvGate/nameGate`，抽样站门禁）。
- **进展汇报口径**：本会话在 N0 构建/探针/回归（9:2x）、verify 运行中（10:02、10:20、10:48）与 verify PASS（11:08）均按节点汇报并落盘；11:08 之后本会话无在途进程、N1 未开工，故无新增变化可报，直到 12:17 复核并补写本节。

## 1. 背景与目标

- 2026-12-20 用户指示：放弃分省地图，统一做**一份全国 3D 旅行地图**（`regions/cn/`，code `cn`，产物 `dist/cn/`）；省份/区域 = 视图预设（相机定位）+ 区域遮罩；左上角标题区域改为**下拉切换**；已完成工作不重复；逐层推进顺序：区域遮罩 → 景点 → 山系名称 → 水系名称 → 5A → 4A → … → 高速 → 国道 → 省道。
- 本轮任务：回收 PID 230668 全量 verify 结果；确认打包方案为「分片数据包 + 可选单文件」；按规划 §6 实施 **N0**（全国骨架、区域遮罩、左上角标题下拉、hash 深链）。部署未授权前不得动线上；commit/push 仅白名单，禁止 `git add -A`。

## 2. 裁决（沿用并确认）

1. **打包方案 A「分片数据包 + 可选单文件」**：`python shared/build.py cn` → `dist/cn/index.html` 壳（CSS+THREE+APP+`__CFG/__VIEWS` 内联）+ `dist/cn/data/*.js`（经典 `<script src>`，`file://` 可用）；`--single` 可全内联。旧 sh/henan 单文件路径不变。
2. **视图语义**：`all` = 全国，35 个遮罩单元全部参与建纹理但 `maskOn=false`（`uni.uMaskOn=0`）；34 个省/区域视图 `maskOn=true`，遮罩 = 对应 unit 外环并集（`fillEnclosedHoles` 回填飞地）。`sh` 视图 = 沪(310000)+苏(320000)+浙(330000)+皖(340000)+上饶市(361100)，`filter={"provinces":["sh","shanghai"]}`，共 5 个 unit。
3. **hash 约定**：`#/region=<code>`；带景点 `#/region=<code>/spot=<id>`；兼容裸 `#<code>`。旧单文件路径（非 national）仍用 `#<spotId>`，未改。

## 3. 已完成（N0 全部代码与资产已落盘）

### 3.1 数据资产 `regions/cn/`（由 `build_cn/make_cn_assets.py` 生成，脚本 25,179 B）

| 文件 | 字节 | 说明 |
| --- | ---: | --- |
| `regions/cn/region.json` | 3,748 | code `cn`、mode `national`、bbox 来自 elev 瓦片边界、elevScale 32、elevBands 200–6500、vex 20、roadZoomFar 5200、roadZoomNear 420、lvGate `[1e9,1e9,650,500,380,380]`、nameGate `[380,380,300,250,210,210]`、statSuffix `全国`、panoDist=all_view.dist、panoPitch=π/2 |
| `regions/cn/views.json` | 10,414 | **35 个视图**（`all` + 34 个 catalog codes，`missing=[]`）；每项含 `code/title/view{lon,lat,dist,pitch}/maskUnits/filter`；`all.view={lon:104.299,lat:31.9513,dist:5304,pitch:1.5707963267948966}`，`all.maskUnits="all"`、`filter=null` |
| `regions/cn/assets/admin_region.json` | 350,671 | units=35（34 省级 + 上饶市 361100），simplifyTolDeg 0.012 |
| `regions/cn/assets/elev.json` | 400,475 | grid 720×417，scale 32，maxq 225，missing=0，bounds lon 67.5..135.0 / lat 16.636..55.777（z6 瓦片 x44..55 × y20..28，108 片，mosaic 3072×2304） |
| `regions/cn/assets/atlas_clean.jpg` | 459,717 | OpenFreeMap z6 MVT 渲染（自检 lum_min≥150、roadish=0 通过） |
| `regions/cn/assets/atlas_sat.jpg` | 1,253,767 | Esri World Imagery z6，q72 |

缓存 `build_cn/cache/`（326 文件 / 23,462,998 B，未入库）。源：
- DataV `https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json` 与 `/361100.json`（9 段线无名字 feature `100000_JD` 必须跳过；361100 返回 FeatureCollection 要取 `features[0]`）
- AWS terrarium `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/6/{x}/{y}.png`
- Esri `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/6/{y}/{x}`
- OpenFreeMap 先 GET `https://tiles.openfreemap.org/planet` 取 `tiles[0]` 模板再拉瓦片（直接拼 `/planet/6/x/y.pbf` 返回空）

### 3.2 运行时与打包改造（`shared/`，补丁脚本 `reports/patch_n0.py` 25,603 B，保留 BOM/CRLF 逐条断言）

- `shared/app.js`：
  - `SPOTS/TIERS` 容错默认值；新增 `NATIONAL = CFG.mode==='national'`、`VIEWS`、`currentView`、`state.viewFilter`；`DIST_MIN=26`、`DIST_MAX=NATIONAL ? max(1700, PANO_DIST*1.25) : 1700`（全国为 6630），4 处 `clamp(...,26,1700)` 全部替换为 `clamp(...,DIST_MIN,DIST_MAX)`。
  - `buildMaskTexture(units)` 可传单元子集（默认 `REGION.units`）。
  - 新增 `parseViewHash()`、`applyView(code, opts)`、`onRegionHashChange()`、`initNationalUI()`：按 `maskUnits`（`'all'` 或 adcode 列表）筛 units → 建遮罩纹理 → 设 `maskOn/uni.uMaskOn/isoBtn` → 相机 `{lon,lat,dist,pitch}` + `bearing=-0.35` + `topLock=true` → `viewFilter` → 更新 `#regionSel`、`#brandTitle`、`document.title` → `history.replaceState('#/region='+code...)` → `applyFilters(true)` → 回写 `window.__app.region` 字段（`view/title/maskUnits/maskOn/activeUnits`）。
  - `initNationalUI()`：隐藏 `#brandTitle`，填充 `#regionSel`（option value=code、text=title），`sel.style.display='inline-block'`（注意 CSS `.region-sel` 默认 `display:none`，不能只清空内联样式），change→`applyView`，监听 `hashchange`。
  - `boot()`：NATIONAL 分支先 `initNationalUI()`，再读 hash 初始视图（无 hash 默认 `all`），用 `applyView(...,{initial:true,instant:true})` 替代 `loadMask()||buildMaskTexture()`；stat 无 SPOTS 时显示「35 个区域视图 · 全国」；深链在 NATIONAL 下仅处理 `/spot=`，不改相机。
  - `selectSpot` hash：NATIONAL 写 `#/region=<code>/spot=<id>`；非 national 原样 `#<id>`。
  - `viewAll` / `viewSH` 按钮在 NATIONAL 下改为 `applyView('all'|'sh')`。
  - `window.__app` 新增 `views`、`applyView`、`currentView()`、`viewFilter()`；`region{}` 新增 `view,title,maskUnits,maskOn,activeUnits`。
- `shared/index_template.html`：第 17 行改为 `<b id="brandTitle">{{BRAND}}</b><select id="regionSel" class="region-sel" title="切换区域视图（相机定位 + 区域遮罩）" style="display:none"></select><span id="stat">加载中…</span>`。
- `shared/app.css`：追加 `.region-sel` 样式（默认 `display:none`，`option{background:#10202f;color:var(--txt)}`）。
- `shared/build.py`：新增 `--single`；`national = cfg.mode=='national'` 时 `spots.json` 缺失用空结构、读 `views.json` 注入 `__VIEWS`；分片路径写 `dist/cn/data/region.js,elev.js,base.js`（`__REGION/__ELEV/__ATLAS*`）及可选 `spots/roads/places/...js`，清理 data 目录不在清单的旧 `.js`，把模板 `<script>/*DATA*/</script>` 整段替换为 `<script>meta_js</script>` + `<script src="data/xxx.js"></script>`；legacy 与非 national 路径保持原行为。

### 3.3 产物 `dist/cn/`（`python shared/build.py cn` 实测）

- `dist/cn/index.html` **798,602 B**（壳，< 2 MB 预算）
- `dist/cn/data/base.js` 2,897,743 B；`dist/cn/data/elev.js` 400,477 B；`dist/cn/data/region.js` 350,690 B（合计 3,648,910 B；首层 3 文件 3.65 MB，< 8 MB 预算）
- 构建输出：`written (national split): ... dist\cn\index.html 0.8 MB | data 3 files 3.65 MB | views 35 | regions 35 | clean True | sat True`

### 3.4 门禁证据（无头 Edge + SwiftShader，Edge `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`）

1. **N0 探针** `reports/n0_probe.mjs` → 日志 `reports/n0_probe.log`：**30/30 PASS**，`console errors = 0`。覆盖：
   - 初始：`__app.views.length=35`、`currentView='all'`、`state.maskOn=false`、`#regionSel` 可见 35 项且值 `all`、`#brandTitle` 隐藏、`document.title="中国 · 3D 旅行地图"`、`location.hash="#/region=all"`、相机等于 `all.view`。
   - `applyView('henan',{instant:true})`：相机=河南视图 `{lon:113.5021,lat:33.9098,dist:541,pitch:π/2}`、`maskOn=true`、`maskAtGeo(113.65,34.75)=0`（郑州区内）、`maskAtGeo(116.40,39.90)=1`（北京区外）、`document.title="河南 · 3D 旅行地图"`、hash `#/region=henan`、下拉值 `henan`、`activeUnits=1`。
   - `applyView('sh',{instant:true})`：上海/杭州/上饶=0，北京/广州=1，`activeUnits=5`，`holeFilled=694`，hash `#/region=sh`，下拉值 `sh`。
   - 回 `all`：`maskOn=false`、hash/下拉/标题恢复。
   - 下拉 change 触发 `applyView('henan')` 成功；`goto ...#/region=sh` 冷启动即 `sh`（深链）；`location.hash='#/region=henan'` 触发 hashchange 切到河南。
2. **旧路径回归** `reports/n0_regress.mjs` → 日志 `reports/n0_regress.log`：**10/10 PASS**。用 `python shared/build.py sh|henan --out build/smoke/xxx_regress.html` 构建临时副本（**未覆盖 `dist/sh`**）：
   - sh：`spots=2578`、region present 46 units、`maskOn=true`、下拉隐藏且 `#brandTitle` 可见、`views=0`、旧 `#bund` 深链仍选中 `bund`、无 console error。产物 28,287,791 B。
   - henan：`spots=245`、region present 18 units、`maskOn=true`、下拉隐藏、无 console error。产物 12,026,098 B。
3. **截图肉眼复核**：`reports/n0_all.png`（全国概览：左上角下拉「中国 · 3D 旅行地图」+「35 个区域视图 · 全国」，底图/地形/水系线/区域遮罩范围线可见）、`reports/n0_henan.png`（河南 9.8×，下拉「河南 · 3D 旅行地图」，省外暗背景）、`reports/n0_sh.png`（上海周边 7.7×，下拉「上海周边 · 3D 旅行地图」，沪苏浙皖+上饶遮罩内亮、区外暗）。当前无景点/公路/地名数据，图钉 0 站、清单空属 N0 预期。

## 4. 本轮未完成 / 未验证

- **第四次全量 verify 已结束并 PASS**（11:04:17 完成，PID 230668 已退出）：`reports/p4_gate5_verify.out.log` 末行 `stations checked: 2578 | fails: 0 | pageErrors: 0 | consoleErrors: 0`；`build/verify/report.json`（556,132 B，11:04:17 覆盖）回读：`stations=2578`、`fails=[]`、`errors=[]`、`consoleErrors=[]`；`extra`：`ready 10.3 s`、`cameraWait p50=1249 / p90=8751 / max=13505`、`flicker {maxDiff:765, maxChangedRatio:0.0145, meanChangedRatio:0.002, labelDriftPx:0}`、`flickerStableFrames=3`、`fps=2`（SwiftShader 参考）。注意日志里 `FAIL_lines=1` 若用不区分大小写匹配是匹配到摘要行 `fails: 0`，区分大小写 `FAIL` 为 0。
- **部署未授权**：未动 aiec.fun；`dist/cn/` 未上传；旧 `dist/sh/`、`dist/henan/`、`dist/index.html` 未改。
- **N1 未开始**：`regions/cn/spots.json` 尚未生成，`dist/cn` 当前 `SPOTS=[]`、图钉/清单/导览为空实现（空数组安全）。
- **旧路径回归只做了 smoke 副本**：`dist/sh/index.html` 与 `dist/henan/index.html` 仍是旧源码产物（未被本轮 shared 改动影响）；等 verify 结束后若要发布共享运行时改动，需要重跑正式 `python shared/build.py sh` / `henan`（会覆盖 dist 产物）。
- **观感仅无头 Edge + SwiftShader 截图**，未人工真机/线上验证。

## 5. 已知项与风险（下一棒注意）

1. **`panoPitch=π/2`**：`regions/cn/region.json` 的 `panoPitch` 设为 π/2 ⇒ 顶栏「恢复视角」走 `setTopDown(false)` 时 `pitch=PANO_PITCH=π/2`，视角仍是正俯视（只是解锁 `topLock` 可 Ctrl 拖动倾斜）。若想要倾斜全景，N1 里把 `panoPitch` 调成约 0.95 并同步 `views.json` 的 `pitch` 约定（当前所有视图 pitch 都是 π/2）。
2. **缩放基准**：`ZOOM_REF = PANO_DIST = all_view.dist = 5304`，故 `all` 显示 1×，henan 541 → 9.8×，sh 685 → 7.7×；`DIST_MAX = max(1700, 5304*1.25) = 6630`，相机 far=9000 够用。
3. **`lvGate` / `nameGate` 阈值**是 P4 分省口径直接搬入（`lvGate [1e9,1e9,650,500,380,380]`），N1/N4 引入全国景点后必须按全国尺度重调；图钉缩放（`dist/150`）也按分省尺度，需按全国视角重调。
4. **遮罩 `outsideRatio` 语义**：`applyView` 返回的 `ratio` 来自 `buildMaskTexture`（henan 0.994、sh 0.987、all 0.643），是纹理内「非范围」比例口径，不是面积占比；断言遮罩请用 `__app.maskAtGeo(lon,lat)`（0=区内，1=区外）。
5. 页面无 `mask.png` 时走运行时多边形遮罩（构建打印 `!! 缺 mask.png：退回运行时按行政区多边形生成遮罩`），属预期。
6. `initNationalUI` 必须 `sel.style.display='inline-block'`（CSS 默认 none），本轮曾因清空内联样式导致下拉不可见，已修并纳入探针断言。

## 6. 本轮工具坑 / 可复用命令

- PowerShell 命令不要 `cd` 后写相对输出路径（本地硬安全策略会拦）；直接在当前工作目录用绝对 `--out` 路径。
- 大日志/长输出落 `reports\`；探针脚本放 `reports\`，用 `createRequire(path.join(ROOT,'build','package.json'))` 加载 `playwright-core`（仓库根无 node_modules）。
- 探针脚本：`node reports\n0_probe.mjs`（Edge 参数 `--allow-file-access-from-files --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars --force-device-scale-factor=1`，视口 1600×950，等 `window.__READY===true`）；回归：`node reports\n0_regress.mjs`。
- 修改 `shared\app.js` 保留 UTF-8 BOM + CRLF（本轮用 `[System.IO.File]::ReadAllText/WriteAllText` + `UTF8Encoding($true)` 做单行替换）。
- 资产重建：`python build_cn\make_cn_assets.py all`（子命令 `admin|elev|sat|clean|views|all`；有缓存，全量约 77 s）。

## 7. 下一棒计划

1. 先回收 PID 230668 全量 verify：看进程是否结束、`reports/p4_gate5_verify.out.log` 末行与 FAIL 行数、`build/verify/report.json` 的 `fails/errors/consoleErrors`；把结论写回本 handoff 或新文档。
2. （若已获部署/重打包授权）重跑 `python shared/build.py sh`、`python shared/build.py henan` 让共享运行时改动进正式产物并复跑 smoke；否则保持现状。
3. 开始 **N1（景点合入）**：把 `regions/sh/spots.json`（2,578）与 `regions/henan/spots.json`（245）去重合并进 `regions/cn/spots.json`（盘上回读实数、冲突/重复清单落 `reports/`）；按 `state.viewFilter`（`provinces`）与遮罩在当前视图收窄图钉/清单/导览；验证全国视图图钉缩放与 `lvGate/nameGate` 阈值；抽样站门禁（按省分层，不全量扫）；遵守体积预算（全国首屏层 ≤ 30 MB）。
4. 之后按规划 §6 顺序 N2 山系 → N3 水系 → N4 5A → N5 4A → N7 高速 → N8 国道 → N9 省道。

## 8. 交接速查

- 规划：`docs/plan-national-map-2026-12-20.md`（§6 N0–N9 路线图、§7 预算、§9 现状）
- 命名：`docs/naming-convention.md`（已增补 `cn` 特例、视图代码、分片打包）
- 资产脚本：`build_cn/make_cn_assets.py`；补丁脚本：`reports/patch_n0.py`；探针：`reports/n0_probe.mjs`、`reports/n0_regress.mjs`
- 运行时：`shared/app.js`（national 分支）、`shared/index_template.html`、`shared/app.css`、`shared/build.py`
- 产物：`dist/cn/index.html` + `dist/cn/data/{base,elev,region}.js`
- verify：PID 230668、`reports/p4_gate5_verify.out.log`、`build/verify/report.json`

## 9. 提交回执（盘上回读）

- 主提交 `e86fef8`（`e86fef8c15bc75fc4347d300617d07d5c86d3314`）：`feat: N0 national map skeleton (region masks, view dropdown, hash deep links)`，19 files changed，5013 insertions(+)，37 deletions(-)。
- 白名单文件：`shared/{app.js,app.css,index_template.html,build.py}`、`build_cn/make_cn_assets.py`、`regions/cn/{region.json,views.json,assets/*}`、`dist/cn/{index.html,data/*}`、`docs/{handoff-2026-12-20-n0-skeleton.md,plan-national-map-2026-12-20.md,naming-convention.md}`、`README.md`。未入库：`build/verify/*`、`build/smoke/`、`reports/`、`build_cn/cache/`。
- 推送：`git push origin main` → `516a1f4..e86fef8  main -> main`（PUSH_EXIT=0）；`git ls-remote origin refs/heads/main` 回读 `e86fef8c15bc75fc4347d300617d07d5c86d3314`。
- 第四次全量 verify 最终结果（11:04:17，PID 230668 已退出）：**PASS** — `stations 2578 | fails 0 | pageErrors 0 | consoleErrors 0`；`report.json` 556,132 B（11:04:17），`fails=[]`、`errors=[]`、`consoleErrors=[]`；`ready 10.3 s`、`cameraWait p50 1249 / p90 8751 / max 13505 ms`、`flicker.maxChangedRatio 0.0145 / meanChangedRatio 0.002 / labelDriftPx 0`、`flickerStableFrames 3`、`fps 2`。日志 `p4_gate5_verify.err.log` 0 B。该轮跑的是**当前 `dist/sh/index.html`**（N0 改动后的共享运行时尚未重打进 `dist/sh`，故未受本轮 shared 修改影响）。部署未动。
