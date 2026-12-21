# Handoff · N7 全国高速路网（懒加载）+ 全国默认全景态 + 省界悬停/点击跳转 + 去遮罩按钮 + 区域平滑切换（2026-12-21）

> 自包含交接文档。下一棒读完本文件即可接手；规划/命名口径见 `docs/plan-national-map-2026-12-20.md` 与 `docs/naming-convention.md`。
> 路径约定：所有相对路径以仓库根 `F:\soft\00selfmade\Flux_3Dtripmap` 为基。
> 上一棒：`docs/handoff-2026-12-20-n6-321a.md`（HEAD=`cd73a9d`，N6 收口状态）。

## 0. 当前状态（2026-12-21 盘上回读）

- **未 commit / 未 push / 未部署**（本轮无授权）。
- 工作树相对 HEAD=`cd73a9d` 本轮改动/新增（其余 `build/verify/**`、`build_hn/**`、`reports/**`、`build_cn/cache/**`、`build/smoke/**`、`build/logs/**` 等均为既有本地未跟踪产物，**不得提交**）：
  - `M shared/app.js` — **171,805 B / 3,300 行**（HEAD 版 161,489 B / 3,004 行；保留 UTF-8 BOM）
  - `M shared/build.py` — **13,306 B**
  - `M shared/index_template.html` — **7,866 B**（删 `#isoBtn`，操作提示加「全国视图点击省份=进入该区域地图」）
  - `M dist/cn/index.html` — **829,533 B**（由 `python -X utf8 shared\build.py cn` 重建）
  - `?? dist/cn/data/roads.js` — **559,518 B**（新分片，懒加载，不进首屏 `<script>`）
  - `?? regions/cn/assets/roads_motorway.json` — **559,500 B**（N7 高速概览资产）
  - `?? build_cn/make_cn_roads_motorway.py` — **8,581 B**（N7 生成器）
  - 本地未跟踪（`reports/**` 被 git 忽略/未跟踪）：`reports/patch_n7.py`、`reports/fix_patch_n7.py`、`reports/n7_probe.mjs`、`reports/check_n7_roads.py`、`reports/n7_probe.json`、截图 `reports/n7_overview.png / n7_hover.png / n7_henan.png / n7_overview_back.png`
- `dist/cn/data/`（7 文件，合计 **9,334,552 B**）：`base.js` 2,897,743 / `elev.js` 400,477 / `ranges.js` 14,915 / `region.js` 350,690 / `roads.js` **559,518** / `spots.js` 5,102,022 / `waterlabels.js` 9,187。
  - **首屏体积**（不含懒加载 `roads.js`）= 829,533 + 8,775,034 = **9,604,567 B ≈ 9.16 MiB**（预算 ≤30 MB）；`roads.js` 进入该区域后懒加载 +559,518 B（≈0.53 MiB），全量合计 **10,164,085 B ≈ 9.69 MiB**。
- `regions/cn/assets/roads_motorway.json`（盘上回读）：`meta.segments=13540`、`meta.points=77769`、`meta.tol=0.004`（度）、`meta.quant=10000`、`classes=["motorway"]`、`labels={"motorway":"高速"}`、`counts={"motorway":13540}`；bbox=(73.5, 3.82, 135.1, 53.56)。数据源 OpenFreeMap 矢量瓦片 z6（144 块，缓存 `build_cn/cache/mvt6/`）。
- `regions/cn/spots.json` / `views.json` / `region.json` 本轮**未改**（N7 只新增资产与运行时；N6 数字保持：7,521 站 / 35 视图）。
- `docs/handoff-2026-12-20-n5-4a.md`、`n6-321a` 等旧文档未改。

## 1. 背景与目标

1. **N7 高速路网层**（`docs/handoff-2026-12-20-n6-321a.md` §7 第 1 条）：为全国图加全国高速概览层，数据源 OpenFreeMap MVT z6、只取 `motorway`、大容差简化，验收 = 抽样 5 条干线连通 + 全国视角可读 + 体积达预算。
2. **用户补充要求 1（全国默认全景态）**：进入全国地图默认全景显示全国；默认**不显示**景区标签、水系标签、山系标签，**不显示路**；显示全部省份/直辖市的区域边界与名称；鼠标悬停省份要高亮交互；点击省份进入该区域地图（相机聚焦、遮罩切到该区域、地图标题变化）。
3. **用户补充要求 2（去遮罩按钮）**：删除顶栏 `#isoBtn`「区域遮罩」按钮；切换不同区域时自动遮罩该区域以外的部分。
4. **用户补充要求 3（平滑切换）**：区域/视图切换要有平滑过渡（相机补间 + 遮罩交叉淡入）。

## 2. 裁决（本轮做定的事）

- **打包方案 A**：壳 `dist/cn/index.html` + `dist/cn/data/*.js` 分片；`roads.js` 不写进首屏 `<script>`，由 `window.__ROADS_URL='data/roads.js'` 指向、进入需要公路的视图或打开公路图层时动态 `<script>` 懒加载。
- **全国视图遮罩恒开**：`applyView` 中 `maskOn` 恒为 true；删 `#isoBtn` DOM 与绑定，保留 `window.__app.setMask(on)` 调试 API（不再操作 isoBtn）。切换区域时遮罩纹理交叉淡入 900 ms（非首帧/instant）。
- **overview 判定**：`view.code === 'all'` ⇒ `state.overview = true`。进入 overview 时 `applyView` 默认把 `roadOn/roadNameOn/waterNameOn/peakNameOn` 关掉；`tick` 里对 `isoLabels` 与全部图钉硬门控隐藏（`if (vis && state.overview) vis = false;`、图钉 `hide()`）；同时仍允许用户手动在顶栏/图例把公路/水系等图层打开（user 要求是默认态，非禁用）。
- **省界与省名**：Canvas 2D 覆盖层 `drawProvinces(w,h)`，只在 overview 绘制；数据来自 `REGION.units`（35 个省级单元，18,586 点）经 `uvOfLonLat/worldOfUV` 预投影 + 每帧 `Vector3.project(camera)`；省名做包围盒避让，35 个边界全画、省名实际画 33 个。
- **悬停/点击命中**：`geoAtScreen(cx,cy)` 用 `THREE.Raycaster` 与 `z=elev*vex` 水平面迭代 3 次求交反算经纬度；`unitAtLonLat` 先 bbox 粗筛再 `pointInRing`，**有单省视图的单元优先**（上饶 361100 无单省视图，落在江西境内时回退命中 360000 → 视图 `jiangxi`）。悬停更新 `state.hoverUnit` + canvas cursor=pointer + 金色填充/描边；点按（`moved<6px`）在 overview 中调用 `applyView(pu.view, {})`。
- **平滑切换**：相机 1100 ms `easeInOutCubic` 补间（`camTween`，距离按对数插值、角度线性）；遮罩 900 ms 交叉淡入（`maskTween` 写 `uni.uMaskMix`，terrain / skirt / road 三个 shader 均按 `uMaskPrev/uMaskMix` 混合）；用户主动操作（pointerdown / wheel / 双指捏合 / `zoomBtn` / `focusSpot`）取消相机补间（拖动类 `snap` 到当前画面位置，避免跳变）。
- **N7 数据口径**：复用 `build/mvt.py`（`decode_tile` / `tile_xy_to_lonlat` / `LINESTRING`），z6 全国 bbox 144 瓦片，仅 `class==='motorway'`，DP 容差首档 0.004° 即达标（77,769 点 ≤ 预算 220,000），输出格式与 `build/make_layers.py` 的 `roads.json` 完全一致（`<HHii` 段头 + `<hh` 差分 int16 + base64），`app.js` 的 `buildRoads/roadMaterial` 原样可读。
- 明显缺陷/实现路径由执行者按推荐直接落地，未发问卷。

## 3. 已完成

### 3.1 数据生成器与资产
- 新建 `build_cn/make_cn_roads_motorway.py`：支持 `--offline` 只用缓存重建；瓦片缓存 `build_cn/cache/mvt6/{z}_{x}_{y}.pbf`（144 块已抓齐）。
- 生成 `regions/cn/assets/roads_motorway.json`：0.56 MB，13,540 段 / 77,769 顶点 / tol 0.004°，`classes=["motorway"]`、`labels={"motorway":"高速"}`、`counts={"motorway":13540}`。
- 抽样检查 `reports/check_n7_roads.py`（解码后对 5 条干线 47 个途经坐标求最近顶点距离，阈值 ≤0.12°）：**5/5 PASS** — G4 京港澳 max 0.098° / G60 沪昆 max 0.115° / G30 连霍 max 0.090° / G15 沈海 max 0.096° / G6 京藏 max 0.074°。

### 3.2 模板与构建
- `shared/index_template.html`：删除 `#isoBtn` 一行；操作提示追加「· 全国视图点击省份=进入该区域地图」。
- `shared/build.py`：`tiles` 删除 `RANGE_LABEL`/`RANGE_TITLE` 两键；`roads` 读取 `roads.json` 失败且为 national 时回退 `roads_motorway.json`；national split 的 `meta_js_split` 在存在 roads 时追加 `window.__ROADS_URL='data/roads.js';`；`<script src>` 列表排除 `roads.js`（`if fn != "roads.js"`）。
- 产物 `dist/cn/index.html` 已重建（829,533 B），`dist/cn/data/roads.js` 新生成（559,518 B）。

### 3.3 运行时（`shared/app.js`）
- `const ROADS` → `let ROADS`；新增 `camTween/maskTween`；`state` 加 `overview/hoverUnit`；`uni` 加 `uMaskPrev/uMaskMix`。
- 地形/侧裙/公路 3 个片元着色器加入 `uMaskPrev/uMaskMix` 交叉混合；`buildMaskTexture` 首帧初始化 `uMaskPrev`。
- `applyView` 重写：记录 `prevMaskTex`、遮罩恒开、非 instant 交叉淡入、overview 图层默认回落/恢复、instant 快路径、`reg.overview = ov`。
- 新增 `easeInOutCubic / cancelCamTween / setMaskInstant` + 省界模块 `buildProvIndex / pointInRing / unitAtLonLat / geoAtScreen / provinceAtScreen / drawProvinces`。
- 新增 `ensureRoads(cb) / bindRoadClassUI()`：动态加载 `window.__ROADS_URL` → `ROADS=window.__ROADS` → `buildRoads()` + `buildRoadLegend()` + 公路等级 UI 绑定；`setRoad` 打开时触发 `ensureRoads()`；`buildRoads` 防重复（`|| roadMeshes.length`）。
- 交互接线：`pointerdown`/滚轮/捏合/缩放按钮/`focusSpot` 取消补间；`pointermove` 非拖动时算 `provinceAtScreen` 更新 hover 与 cursor；`endDrag` `moved<6` 在 overview 且命中省份时 `applyView(pu.view,{})`；`#roadCls` 绑定改走 `bindRoadClassUI()`；`lgAll` 先 `ensureRoads()`。
- `tick`：相机补间/遮罩补间驱动；overview 隐藏 isoLabels 与图钉；`drawPlaces` 后调用 `drawProvinces(w,h)`。
- `window.__app`：`layers.roads` 的 `present/segments/points/tol` 改 getter、新增 `loading/load`；新增 `geoAtScreen / isOverview / maskMix / camTweening / maskTweening / provinces{total,stats,atScreen,atGeo,hover,views,overview}`。

### 3.4 探针与证据
- N7 探针 `reports/n7_probe.mjs`（无头 Edge + SwiftShader，1600×950）覆盖 31 项断言：
  - 首屏默认：`all` 视图 / `overview=true` / `maskOn=true` / `#isoBtn` 不存在 / 路·路名·水系名·山系名全关 / 水系·山系标签 0 · 图钉可见 0 / 首屏无 `roads.js` 脚本标签且 `__ROADS_URL=data/roads.js`。
  - 省界：35/35 单元绘制、省名 33、`atGeo` 命中河南/上海/北京且境外=null、上饶落入江西回退、视图映射覆盖 35。
  - 悬停河南：`hoverUnit=410000`、`atScreen` 命中 410000、cursor=pointer（截图 `reports/n7_hover.png` 可见河南金色高亮）。
  - 点击河南：视图/哈希 `#/region=henan`/下拉/标题「河南 · 3D 旅行地图」、退出 overview、`camTweening=true`+`maskTweening=true` 且画面未瞬移（cur 仍 5304、目标 870）、收敛后 tween 结束 + `maskMix=1` + 相机 lon≈113.5 / dist=870、四图层恢复开、省界不画、遮罩河南=0 / 北京=1 / `maskOn=true`。
  - 懒加载：进入河南后 `roads.js` 仅 1 个脚本标签、`present=true`、segments=13540、points=77769、tol=0.004、motorway 网格 tris=128,458。
  - 下拉切上海：真实帧观测到 `camTweening=true`+`maskTweening=true`+`maskMix≈0.0002`（0<mix<1）；收敛后上海=0 / 郑州=1 / 北京=1 / 无 isoBtn。
  - 回全国（`#viewAll`）：overview=true、平滑启动、公路/水系回落关；收敛后省界重绘 35、图钉 0、maskOn。
  - 首屏 `__READY=4031 ms`（≤20 s）、console error=0。
  - **最终结果（第 3 次运行，后台任务 `bg_91cb4c7e` 终端输出）：`=== N7 PROBE: 31/31 PASS (ready 4031ms) ===`，逐项 31 PASS、0 FAIL**。其中 `maskMix≈0.000188`（下拉切上海真实帧）、`camTweening=true/maskTweening=true/cur 5304→870`、`provinces 35/33`、`segments 13540/points 77769/tol 0.004`、`motorway tris 128458` 全部命中。
- 截图证据：`reports/n7_overview.png`（全国默认全景：省界+省名、无景区/水系/山系标签、无路）、`reports/n7_hover.png`（悬停河南金色高亮）、`reports/n7_henan.png`（点击进入河南：放大 6.1x、337 站、高速路网 13,540 段 + 图例「高速 13540 段」）、`reports/n7_overview_back.png`。
- 数据证据：`reports/check_n7_roads.py` 输出 `RESULT: PASS (5/5 干线抽样点全部贴近路网)`。

### 3.5 旧门禁状态
- `reports/n0_probe.mjs`（区域切换/哈希/遮罩/下拉/深链）已在收口时重跑（同后台任务 `bg_91cb4c7e`）：**`TOTAL=31 FAIL=0`**（31 项全 PASS，含 initial view all / henan·sh·all 遮罩与相机 / 下拉 / 深链 `#/region=sh` / hashchange / console errors=[]）。
- `n1/n2/n3/n4/n6_probe.mjs` **本轮未重跑**。其中 n2（山系标签）、n3（水系标签）等断言写的是「全国视图默认可见标签」，与本次「全国默认不显示标签」需求**有意冲突**，下一棒须按新口径重标（可改为在 `henan` 视图断言，或先手动 `layers.*.set(true)`）。

## 4. 本轮未完成 / 未验证

- 未 `git add` / commit / push；未部署到 `https://www.aiec.fun/tripmap/`（均无授权）。
- **真机 GPU 动效未验证**：无头 SwiftShader 单帧可 >1.1 s（补间按墙钟推进，一帧内可走完），所以探针改为「点击后同步读：tween 已挂起且 cur 未瞬移」+「下拉切上海真实帧观察到 0<maskMix<1」；60 fps 真机上的过渡手感与 `drawProvinces` 帧率未测。
- 全国视图**打开公路图层**（点顶栏/图例 `#roadBtn`）在 overview 下未单独断言（in-henan 自动加载已验证）。
- 非 national 目标（`sh` / `henan` 单文件 smoke 构建）未重跑；`shared/index_template.html` 删了 `RANGE_*` 且 `build.py` 去掉两键，需确认 `python -X utf8 shared\build.py sh --out build\smoke\n1_regress_sh.html` 与 henan 仍能构建。
- 旧门禁 n1/n2/n3/n4/n6 与 `n1_regress.mjs` 未重跑（见 §3.5）。
- 触屏/移动端无 hover；点击省外空域/境外不动作（`provinceAtScreen` 返回 null），属预期行为但未另写断言。
- 全国视图左侧景点清单列表仍显示（`#sideList` DOM），只隐藏了**地图上的**图钉/标签，符合本轮需求字面；若产品希望清单同步隐藏需另行确认。

## 5. 已知项与风险（下一棒注意）

- `drawProvinces` 每帧对 35 单元约 18,586 点做 `Vector3.project` + Path2D；真机若帧率不足，可在相机静止时缓存 Path2D / 每 2 帧重投影。
- `setMaskInstant()` 会 `dispose()` 上一张旧遮罩纹理，注意 `buildMaskTexture` 每次新纹理（applyView 触发）与 dispose 时序；若真机出现 WebGL 警告优先查这里。
- 补丁脚本 `reports/patch_n7.py` 已幂等化（`rep_skip`），重跑不会重复应用；但 `fix_patch_n7.py` 是一次性修正脚本，勿再跑。
- 提交白名单建议（**需用户授权**）：`shared/app.js`、`shared/build.py`、`shared/index_template.html`、`dist/cn/index.html`、`dist/cn/data/roads.js`、`regions/cn/assets/roads_motorway.json`、`build_cn/make_cn_roads_motorway.py`、`docs/handoff-2026-12-21-n7-overview.md`。禁止 `git add -A`。
- `shared/app.js` 有 UTF-8 BOM；编辑/写回用 `io.open(..., encoding='utf-8')`，避免丢掉 `\ufeff`。
- 重生成顺序：`make_cn_roads_motorway.py` → `shared/build.py cn`（其它 cn 资产生成器本轮未跑）。

## 6. 本轮工具坑 / 可复用命令

- `shared/app.js` 中 `        float m = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r) * uMaskOn;` 在**地形片元（行 340）与侧裙片元（行 394 附近）各出现 1 次**，单行锚点会 `expected 1 got 2`；用上方两行注释组成三行唯一块定位。
- PowerShell 会话下 `ls -la` 报错改用 `ls`；`2>$null` 重定向会被 bash 安全策略拦（提示 working directory change 无法验证）→ 不要用重定向。
- 无头 SwiftShader 单帧可 >1.1 s：对**按墙钟推进的 tween** 不能用固定 `waitForTimeout` 采中段；要么 click 后立即同步 `page.evaluate` 读「已挂起、cur 未动」，要么在下拉切换（画面更轻）后的真实帧里采 `0<maskMix<1`。
- 语法门：`node --check shared\app.js`（无输出 = 通过）。
- 常用命令：
  - `python -X utf8 build_cn\make_cn_roads_motorway.py`（`--offline` 可用缓存重建）
  - `python -X utf8 reports\check_n7_roads.py`
  - `python -X utf8 shared\build.py cn`
  - `node reports\n7_probe.mjs`（约 60–90 s，超 60 s 自动转后台）
  - `node reports\n0_probe.mjs`
  - `node --check shared\app.js`
- `python` 一律带 `-X utf8`，避免控制台中文乱码。

## 7. 下一棒建议

1. 重跑并重标旧门禁（n1/n2/n3/n4/n6 + `n1_regress` + sh/henan smoke 构建），把 n2/n3 的「全国默认可见标签」断言改成新默认态或切到 `henan` 断言；跑一次完整门禁记录数字。
2. 真机/带 GPU 的 Edge 上确认：全国默认全景观感、省界与省名清晰度、悬停高亮、点击跳转、过渡手感、`drawProvinces` 帧率；必要时加相机静止 Path2D 缓存。
3. 如需更完整的 N7：补 `trunk` 级干线或高速路名标注（当前 roads_motorway 只有线、没有高速编号/名称标签）；评估 `roads.js` 559 KB 懒加载耗时。
4. 需用户确认：全国视图左侧景点清单是否也要隐藏；是否授权 commit/push 白名单文件；是否授权部署。
5. 提交只 `git add` 白名单文件，禁止 `git add -A`，`build/**`、`build_hn/**`、`reports/**`、`build_cn/cache/**` 不入库。

## 8. 关键路径清单

- 本棒交接：`docs/handoff-2026-12-21-n7-overview.md`（本文件）
- 上一棒交接：`docs/handoff-2026-12-20-n6-321a.md`；规划：`docs/plan-national-map-2026-12-20.md`；命名：`docs/naming-convention.md`
- 运行时：`shared/app.js`、`shared/build.py`、`shared/index_template.html`、`shared/app.css`
- 数据生成器：`build_cn/make_cn_roads_motorway.py`、`build/mvt.py`、`build/make_layers.py`
- 数据资产：`regions/cn/assets/roads_motorway.json`、`regions/cn/region.json`、`regions/cn/views.json`、`regions/cn/spots.json`、`regions/cn/assets/admin_region.json`
- 产物：`dist/cn/index.html`、`dist/cn/data/*.js`（含 `roads.js`）
- 本地探针/证据（未跟踪）：`reports/n7_probe.mjs`、`reports/n7_probe.json`、`reports/n7_overview.png`、`reports/n7_hover.png`、`reports/n7_henan.png`、`reports/n7_overview_back.png`、`reports/check_n7_roads.py`、`reports/patch_n7.py`、`reports/fix_patch_n7.py`

## 9. 提交回执

- 未提交（无授权）。工作树保留本轮改动；白名单见 §5。

## 10. 2026-12-21 补做：线上部署 + 真机 Edge 验收（用户反馈默认全国页仍为旧版后）

- **根因**：用户打开的默认全国页是线上 `https://www.aiec.fun/tripmap/cn/index.html`，该页此前仍为 N5 版本（无 `drawProvinces` / `__ROADS_URL` / `state.overview`，有 `#isoBtn`），所以线上仍显示非中国区域与景区标签。本地 `dist/cn/index.html` 已是 N7 产物。
- **部署**：`python -X utf8 build\deploy_aiec.py --region cn` 上传 8 文件（index.html + data/base,elev,ranges,region,roads,spots,waterlabels.js），远端 sha256 逐文件 OK（index.html 829,533 B sha256 `d6ecff7cb53ff9b4`；roads.js 559,518 B sha256 `9b2cf232ef2ba3ce`）。仍**未 commit / 未 push**。
- **线上回读**：`https://www.aiec.fun/tripmap/cn/index.html?v=202612210809` HTTP 200，`drawProvinces/__ROADS_URL/state.overview/provinceAtScreen` 均存在、`isoBtn` 为 False；`cn/data/roads.js` HTTP 200。
- **真机 Edge（有 GPU，2035×1111）打开线上页实测**：`view=all`、`overview=true`、`maskOn=true`、`#isoBtn` 不存在、`visiblePins=0`、`isoVisible=0`、`roadOn=false`、`roadsPresent=false`（懒加载未触发）、首屏无 `roads.js` 标签且 `__ROADS_URL` 指向 `data/roads.js`；`provinces.stats` = `drawn 35 / names 33`；`atGeo(113.6,34.7)`→410000 河南省 view=henan，`atGeo(121.47,31.23)`→310000 上海市 view=sh，`atGeo(139.7,35.7)`→null（境外不命中）；页头统计 6761 站（线上实读）。
- **截图观感（真机 Edge）**：全国页只显示中国境内地形 + 省界 + 省名（33），境外为深蓝背景；无景区图钉/标签、无公路、无掩膜按钮；左侧景点清单 DOM 仍显示（与原口径一致）。
- **smoke 构建**：`shared/build.py sh --out build\smoke\n1_regress_sh.html` → exit 0（28.31 MB，spots 2578）；`shared/build.py henan --out build\smoke\n1_regress_henan.html` → exit 0（12.05 MB，spots 245，ranges 9）。
- **仍未做**：旧门禁 n1/n2/n3/n4/n6、n1_regress 尚未重跑/重标；`reports/n7_probe.mjs` 的 GPU 帧率（drawProvinces fps）未单独测量；未 commit/push；在线目录页 `dist/index.html` 尚未登记 cn 卡片。
- **后续**：以上旧门禁重标重跑与 GPU 帧率量化已在 §11 完成；未 commit/push/未再部署。

## 11. 2026-12-21 补做：旧门禁重标重跑 + 真机 GPU 帧率量化（本轮，无 commit/push/部署）

### 11.1 探针重标（只改 n2/n3 的全国总览断言）
- `reports/n2_probe.mjs`：`snap()` 增加 `overview/peakCb` 字段；第 2 节「全国总览（默认 all 视图）」旧断言（可见山系全部 rank1、≥6 条、含喜马拉雅/昆仑山/天山/秦岭/太行山、不显嵩山、DOM=visible、不重叠）**改为 N7 新默认态 6 项**：`currentView=all`、`maskOn=true`、`overview=true`、`layers.ranges.visible().length=0`、DOM `.lbl.range` 可见数=0、`#lyPeakName.checked=false`。河南/陕西/四川视图（标签可见性、provs 收窄、避让不重叠）、`#lyPeakName` 开关、`peaks.labels` 元数据、console error 原样保留。断言数 35 → **33**。
- `reports/n3_probe.mjs`：`snap()` 增加 `overview/waterCb` 字段；第 2 节旧断言（可见水系全 rank0、≥7 条、含长江/黄河/珠江/塔里木河/雅鲁藏布江、DOM=visible、带水滴图标、不重叠）**改为 N7 新默认态 6 项**：`currentView=all`、`maskOn=true`、`overview=true`、`layers.waterLabels.visible().length=0`、DOM `.lbl.watername` 可见数=0、`#lyWaterName.checked=false`。黑龙江/河南/湖北/青海视图、`#lyWaterName` 开关、console error 原样保留。断言数 42 → **40**。
- `n1_probe.mjs` / `n4_probe.mjs` / `n6_probe.mjs` / `n1_regress.mjs` **未改一行**直接重跑。

### 11.2 旧门禁重跑结果（无头 Edge + SwiftShader，1600×950；`reports/run_old_gates.ps1` 顺序执行）
| 探针 | 结果 | 首屏 `__READY` | 日志 |
|---|---|---|---|
| `reports/n1_probe.mjs` | **29/29 PASS** | — | `build/logs/gate_n1_probe.log` |
| `reports/n2_probe.mjs` | **33/33 PASS** | — | `build/logs/gate_n2_probe.log` |
| `reports/n3_probe.mjs` | **40/40 PASS** | — | `build/logs/gate_n3_probe.log` |
| `reports/n4_probe.mjs` | **22/22 PASS** | 7291 ms | `build/logs/gate_n4_probe.log` |
| `reports/n6_probe.mjs` | **27/27 PASS** | 7467 ms | `build/logs/gate_n6_probe.log` |
| `reports/n1_regress.mjs` | **20/20 PASS** | — | `build/logs/gate_n1_regress.log` |

- 汇总文件 `build/logs/old_gates_summary.txt`（逐项 EXIT=0，console error 均为 0）；全部 171 项断言 0 FAIL。
- `n0_probe.mjs` 本轮未再跑（上一轮收口已跑 `TOTAL=31 FAIL=0`，见 §3.5）。
- sh/henan smoke 构建上一轮已补做成功（§10）；`n1_regress.mjs` 使用这两份 smoke 产物通过 20/20。

### 11.3 真机 GPU 帧率量化（有头 Edge，非 SwiftShader）
- 脚本 `reports/n7_gpu_fps.mjs`（`headless:false`，无 swiftshader 参数）→ 证据 `reports/n7_gpu_fps.json`（`ok=true`、`consoleErrors=[]`）、`build/logs/n7_gpu_fps.log`，任务 EXIT=0；打开本地 `file:///F:/soft/00selfmade/Flux_3Dtripmap/dist/cn/index.html`（与已部署产物同版），视口 1600×950。
- 环境：WebGL vendor `Google Inc. (NVIDIA)`，renderer `ANGLE (NVIDIA, NVIDIA GeForce RTX 3090 (0x00002204) Direct3D11 vs_5_0 ps_5_0, D3D11)`；`devicePixelRatio=1`，绘图缓冲 2400×1425；`view=all / overview=true / maskOn=true / provinces drawn=35 names=33 / pinsVisible=0`。
- 全国全景 rAF（300 帧）：总时长 12,018.3 ms → **平均 24.88 fps**；帧间隔 avg 40.19 ms / p50 33.4 / p90 50.1 / p95 66.7 / p99 83.4 / max 100.0 ms；>33.4 ms 共 134/299 帧，>50 ms 42 帧，>100 ms 0 帧。
- CDP CPU Profiler（250 µs 采样，5 秒，期间 144 帧 / 5,468.3 ms）：
  - `drawProvinces` 函数自耗时 3.2 ms（0.06%，≈0.022 ms/帧）；
  - 其 Canvas 2D 调用合计：`lineTo` 54.1 + `closePath` 38.8 + `stroke` 27.7 + `measureText` 7.0 + `strokeText` 5.3 + `fillText` 3.4 + `clearRect` 2.8 = **139.1 ms / 144 帧 ≈ 0.97 ms/帧**（约占 38 ms 帧墙钟的 2.5%）；
  - 主要热点：`updateMatrixWorld` 2051.4 ms（37.51%）、`(anonymous)@index.html` 1428.6 ms（26.12%）、`hideLabel` 604.6 ms（11.06%）、`tick` 274.0 ms（5.01%）、`multiplyMatrices` 239.5 ms（4.38%）；`render` 内部自耗时仅 1.0 ms。
- 对照（河南区域视图，等补间/roads 加载后 180 帧）：**平均 14.28 fps**（p50 66.7 / p95 100 / p99 133.3 / max 133.4 ms），`roadsPresent=true`、`pinsVisible=244`。
- 结论：**`drawProvinces` 不是帧率瓶颈**（省界投影+Path2D+描边+省名合计约 1 ms/帧）；全国全景掉到 ~25 fps 的主因在每帧对 7,521 个图钉做整表排序/遍历并逐个 `hideLabel` + Three.js 全场景 `updateMatrixWorld`（`shared/app.js:2880-2887` 的 `pins.slice().sort(...)` 与 `if (state.overview) return hide();`，图钉只是逐个 `visible=false`，仍每帧参与排序、label 隐藏与矩阵更新）。相机静止 Path2D 缓存**暂不需要**。
- 建议下一棒（未改代码，仅测量）：overview 时直接跳过图钉排序/遍历（一次性隐藏整组图钉与标签，或提前 return 并跳过 `ordered` 构造），同口径复测看能否把全景拉到 50–60 fps；另外河南视图 244 个可见图钉+路网 14.3 fps，可在图钉稳定后跳过排序（缓存 `ordered`）继续优化。
- 测量局限：单次运行；有头 Edge 窗口在本机前台；`renderer` pixelRatio 1.5（canvas 2400×1425 / CSS 1600×950）；CDP 采样本身有约毫秒级开销。

### 11.4 线上 `spots.js` 复核与遗留疑点
- 回读线上 `https://www.aiec.fun/tripmap/cn/data/spots.js`：**5,102,022 B，sha256 前 16 位 `841205989b67c44f`**，与本地 `dist/cn/data/spots.js` 完全一致（含 7,521 站口径），排除「线上还是 N5 分片」。
- §10 记录的真机线上页头「6761 站」与 7,521 差异**仍未查明**：`regions/cn/views.json` 的 `all` 视图 `filter=null`，按 `updateStat()` 理论应显示 7521；本轮未复测线上页头，留待下一棒在有头 Edge 复核。
- 本轮**未 commit / 未 push / 未部署**；在线目录页 `dist/index.html` 与 `dist/regions.json` 仍未登记 cn（未授权不动）。
- 本轮新增/修改的本地未跟踪文件（不得入库）：`reports/run_old_gates.ps1`、`reports/run_gpu_fps_after_gates.ps1`、`reports/n7_gpu_fps.mjs`、`reports/n7_gpu_fps.json`、`reports/n2_probe.mjs`（改）、`reports/n3_probe.mjs`（改）、`build/logs/gate_*.log`、`build/logs/old_gates_summary.txt`、`build/logs/n7_gpu_fps.log`。
- 提交白名单维持 §5（需用户授权后才 `git add` 这些已跟踪/新增交付文件，且把本 handoff 一并列入）；禁止 `git add -A`。

## 12. 续棒记录（2026-12-21，性能优化 + 缓存击穿修复；未 commit / 未 push / 未部署）

### 12.1 背景与目标
- 承接 §11.3「全国全景 ~25 fps 主因每帧 7,521 图钉排序 / hideLabel / 矩阵更新」与 §11.4「线上页头 6761 vs 7521 疑点」。

### 12.2 全景性能优化（`shared/app.js` 171,805 → 173,344 B，BOM 保留 / LF，`node --check` 通过）
1. `hideLabel(el)` 幂等：仅 `el.style.display !== 'none'` 时才写 `none` 并置 `_dirty=true`，不再每帧对已隐藏标签反复写 DOM。
2. 新增模块级 `overviewPinsHidden`、`pinsBaseOrder` / `pinsOrderCache` 与 `orderedPins(lvRank, tierRank)`：静态排序缓存，active 变化时只把当前站挪到最前，不再每帧 `pins.slice().sort(...)`。
3. `tick()` 图钉段：`state.overview` 时一次性 `p.visible=false` + `hideLabel` + `scene.remove(pinGroup)`，跳过排序与逐帧遍历；离开全景时 `scene.add(pinGroup)` 并复用缓存顺序。
4. 高亮循环改为 `if (!state.overview) pins.forEach(...)`。
- 补丁脚本（本地未跟踪，不得入库）：`reports/patch_n7_perf.py`。

### 12.3 同口径复测（有头 Edge，RTX 3090 ANGLE D3D11，1600×950，`reports/n7_gpu_fps.mjs`）
- 全国全景 rAF 300 帧：**24.88 → 59.99 fps**（总 4,984 ms，avg 16.67 ms，p50 16.7 / p95 16.8 / p99 16.9 / max 17.0 ms，>33 ms 帧 0）。
- CPU Profiler（5 s）：`(idle) 72.36%`、`updateMatrixWorld 2.1 ms`（原 2051.4 ms）、`hideLabel 98 ms`（原 604.6 ms）、`tick 17.4 ms`、`drawProvinces 5.8 ms`、`renderSelf 0.5 ms`。
- 河南区域视图 180 帧：**14.28 → 21.10 fps**（p50 50 / p95 66.6 ms，`roadsPresent=true`、`pinsVisible=244`）；仍为后续优化空间（可考虑只遍历有 `lv` 的图钉 / 隐藏图钉不参与矩阵更新），本轮未继续。
- env：view=all / overview=true / maskOn=true / provinces drawn 35 / names 33 / pinsVisible 0；日志 `build/logs/perf_n7_gpu_fps.log`，结果 `reports/n7_gpu_fps.json`（ok=true、consoleErrors=[]）。

### 12.4 线上「6761 站」疑点：根因与修复
- 复核脚本 `reports/online_cn_check.py`：线上 `https://www.aiec.fun/tripmap/cn/data/spots.js` 5,102,022 B、sha256 前 16 位 `841205989b67c44f`，与本地一致（7,521 站）；`roads.js` 559,518 B sha `9b2cf232ef2ba3ce` 一致；线上 `index.html` 830,005 B（与本地不同，疑 Cloudflare 注入）。
- 根因：`data/*.js` 响应头 `Cache-Control: max-age=2592000`（30 天）且 `<script src="data/xxx.js">` 无版本参数 ⇒ 老访客「新壳 + 缓存中的旧 `spots.js`（N5=6,761 站）」。
- 修复 `shared/build.py`（12,723 → 13,693 B）：national split 为每个分片 URL 追加 `?v=<sha256 前 8 位>`，并令 `window.__ROADS_URL='data/roads.js?v=<sha8>'`；单文件模式不受影响。补丁脚本 `reports/patch_n7_cachebust.py`。
- 重建后 `dist/cn/index.html` **831,181 B**（sha256 前 8 位 `1DC42C12`）：`__ROADS_URL='data/roads.js?v=4aff063f'`、`region.js?v=a93d21f3`、`elev.js?v=93d38352`、`base.js?v=101013fc`、`spots.js?v=ebb44e85`、`waterlabels.js?v=3d90a8bc`、`ranges.js?v=40168891`；`data/*.js` 内容哈希未变。
- `reports/n7_probe.mjs` 懒加载断言正则放宽为 `/data\/roads\.js(\?v=[0-9a-f]+)?$/`（14,804 → 16,012 B）。

### 12.5 门禁（优化后 + 缓存参数生效后）
- `node reports\n7_probe.mjs`：**31/31 PASS**，首屏 `__READY=5109ms`（日志 `build/logs/perf_n7_probe.log`）。
- `node reports\n0_probe.mjs`：**TOTAL=31 FAIL=0**（日志 `build/logs/perf_n0_probe.log`）。
- 缓存参数生效后复跑：n7 **31/31 PASS**（首屏 5579 ms）、n0 **TOTAL=31 FAIL=0**，二者 exit=0。
- 本轮未重跑 N1–N6 旧门禁（上一轮 §11.1 已全部通过；改动只涉及全景图钉分支、标签幂等写与构建 URL query）。

### 12.6 未做 / 待授权
- **未 commit / 未 push / 未部署**（本轮无授权）；线上仍为 N7 旧版（7,521 站数据已在线上，但无性能补丁、无 `?v=` 参数），部署后需真机复核页头应显示 7,521 站。
- 未动 `dist/index.html`、`dist/regions.json`；未重打包 `dist/sh` / `dist/henan`。
- 河南视图 21.1 fps 未继续优化。
- 探针运行波及已跟踪文件 `build/verify/*`、`build/verify_layers.log`（探针副产物），**不得纳入提交白名单**。
- 提交白名单（§5 基础上本轮追加）：`shared/app.js`、`shared/build.py`、`dist/cn/index.html`、`docs/handoff-2026-12-21-n7-overview.md`、`docs/plan-national-map-2026-12-20.md`；前轮白名单仍含 `shared/index_template.html`、`dist/cn/data/roads.js`、`regions/cn/assets/roads_motorway.json`、`build_cn/make_cn_roads_motorway.py`。本轮未跟踪辅助文件 `reports/patch_n7_perf.py`、`reports/patch_n7_cachebust.py`、`reports/online_cn_check.py`、`build/logs/perf_*.log`、`reports/n7_gpu_fps.json`（及 `reports/n7_probe.mjs` 若为未跟踪）不得入库。

### 12.7 提交 / 推送 / 部署回执（2026-12-21，用户授权「提交白名单并部署」后执行）
- **提交**：白名单 9 文件 `git add`（`shared/app.js`、`shared/build.py`、`shared/index_template.html`、`dist/cn/index.html`、`dist/cn/data/roads.js`、`regions/cn/assets/roads_motorway.json`、`build_cn/make_cn_roads_motorway.py`、`docs/handoff-2026-12-21-n7-overview.md`、`docs/plan-national-map-2026-12-20.md`；`build/verify/*` 等探针副产物未入库）→ 提交 `41ba603`（全 SHA `41ba603672c7a408870b0adc1de4b60816ac3cd3`），标题 `feat(cn): add national motorway layer and overview mode (N7), speed up overview pins and bust data cache`；推送 `cd73a9d..41ba603 HEAD -> main`，`git ls-remote origin refs/heads/main` 回读一致（`41ba603672c7a408870b0adc1de4b60816ac3cd3`）。
- **部署**：`python -X utf8 build\deploy_aiec.py --region cn`，上传 8 文件全部「远端 sha256 => OK」：index.html 831,181 B `1dc42c12c2f7a052`；base.js 2,897,743 B `469b478f0473aaad`；elev.js 400,477 B `2da30cc43076f0b7`；ranges.js 14,915 B `f5ab6aff383a7e2e`；region.js 350,690 B `0dfc8dadd8f0e691`；roads.js 559,518 B `9b2cf232ef2ba3ce`；spots.js 5,102,022 B `841205989b67c44f`；waterlabels.js 9,187 B `fd1ab35ae18b98bb`。
- **线上回读**（`reports/online_cn_check.py`）：线上 `index.html` 831,653 B（本地 831,181 B，差 472 B 为 Cloudflare beacon 注入），首屏 6 个数据脚本全部 `?v=`（region a93d21f3 / elev 93d38352 / base 101013fc / spots ebb44e85 / waterlabels 3d90a8bc / ranges 40168891）；`spots.js`、`roads.js` 哈希与本地一致。
- **部署后线上验收**（`reports/online_verify.mjs`，无头 Edge + SwiftShader，1600×950，URL 带 `?cb=` 时间戳）：**10/10 PASS**，首屏 `__READY` 20478 ms（公网 + 软件渲染；本地无头 5.1–5.6 s）；页头 `7521 站 · 378 城市 · 中国 · 3D 旅行地图`（§11.4「6761 站」疑点关闭）；SPOTS 长度 7521、pins 7521、含 cn5a/cn3a/cn2a；默认全国全景；首屏未加载 `roads.js`；`__ROADS_URL='data/roads.js?v=4aff063f'`；console error=0；日志 `build/logs/online_verify.log`。
- **未做**：线上有头 GPU 帧率未复测（同一份文件本地 RTX 3090 实测全景 59.99 fps）；`dist/index.html` 与 `dist/regions.json` 未改（目录页未登记 cn）；`dist/sh` / `dist/henan` 未重打包；河南视图 21.10 fps 未继续优化。
- 本轮辅助脚本 `reports/online_verify.mjs`、`reports/append_handoff_s12.py`、`reports/append_handoff_s12_7.py`、`build/logs/online_verify.log` 为本地未跟踪文件，不入库。
