# Handoff · 2026-12-22 · N20 区域全景 / 上海周边收窄 / 港澳全景榜单 / 麦理浩径

> 自包含交接文档。读本文件即可掌握 N20 的背景、数据源结论、本轮改动、验收证据、未验证项与下一棒。**本轮已全部落盘并通过全量回归（20 探针 + 13 数据门禁全绿），但尚未 commit / push / 部署（用户本轮未授权）**。N14–N17 已上线（提交 `fce7843`、docs 收尾 `66a4728`）；**N18–N19 与 N20 均未提交**，`git status` 里两轮改动叠加（白名单见 §5）。

## 0. 接力 prompt（新开会话直接复制，一整句）

```text
请先完整阅读以下三份文档（均为完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n20-region-pano-sh-rankings-maclehose.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`，充分掌握项目背景、目标、当前进度与下一阶段计划后，按 handoff §6 的建议推进下一层；未经授权不得 commit / push / 部署，提交范围与约束以 handoff 为准。
```

三份文档分工：handoff（本文件）= 当前进度、本轮改动、验收证据、提交白名单、下一棒与踩坑；`plan-national-map-2026-12-20.md` = 项目缘起、用户指示、全国统一地图的目标形态与 N0–N20 逐层计划；`naming-convention.md` = 区域代码、资产 / 分片 / 门禁 / 视图过滤等命名与口径约定。N18–N19 的细节见 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`（本文件 §5 已合并其提交白名单，通常无需再读）。

## 1. 背景与用户目标

用户（2026-12-22）在区域地图上提出 4 条需求（即本轮 N20 范围）：

1. **「全景」按钮**：当前在区域地图界面点击顶栏「全景」会切回全国地图；正确行为是回到**该区域 / 省份自己的全景**（相机飞回该视图默认取景、遮罩不变、视图不变）。
2. **上海周边显示区域外景点**：上海周边视图（遮罩 = 沪苏浙皖 + 上饶市 361100）仍会列出江西其余 10 市的景点（164 站，如赣州、九江、南昌）。
3. **港澳全景太密集**：港澳景点（N16 OSM POI 为主，香港 61 / 澳门 24）在全景状态全显过于密集且缺少必打卡地标；希望像携程「香港必打卡景点榜」那样提供榜单，全景只显示榜单内景点，镜头放大后再显示全部景点。
4. **补充麦理浩径**：香港麦理浩径是亚洲十大徒步线路之一，既是景点也是路线 —— 需要景点条目 + 地图上的路线图层。

约束：所有改动只动 `regions/cn/`、`shared/`、`build_cn/`、`docs/`；`dist/sh` / `dist/henan` 未重打包；目录页 `dist/index.html` / `dist/regions.json` 未改；未 commit / push / deploy（本轮无授权）。

## 2. 本轮改动

### 2.1 需求 1：「全景」按钮回到当前区域全景

- **根因**：`shared/app.js` `bindUI()` 中 `#viewAll` 点击写死 `if (NATIONAL) { applyView('all', {}); return; }`，区域视图下点「全景」被强制切回 `all`。
- **修复**：改为 `applyView(currentView ? currentView.code : 'all', {})` —— 区域视图下重新应用**当前视图**（相机补间飞回该视图默认 `view`、`topLock` / pitch 复位、榜单复位为默认榜、`applyFilters` 重新收窄），只有本来就在 `all`（全国总览）时才留在全国。
- 模板 `shared/index_template.html`：`#viewAll` 的 `title` 改为「回到当前区域 / 省份视图的全景视角（相机飞回该视图默认取景；全国视图下为全国总览）」。
- **旧门禁适配**：`reports/n6_probe.mjs` §5 由「河南 → all」改为「河南 → 河南（相机 = views.json 河南取景）」，并改用 `#regionSel` 下拉切回 `all` 验证全国总览（28/28）；`reports/n7_probe.mjs` §7 由「sh 点全景 → all」改为「sh 点全景 → 仍在 sh + 相机回 1354」，再用下拉切 `all` 验证 overview / 图层回落 / 省界重绘 35（32/32）。

### 2.2 需求 2：上海周边只保留遮罩内的上饶（江西其余 10 市不显示）

- **根因**：`sh` 视图 `filter.provinces` 含 `jiangxi`（为了上饶市 361100），但 `viewHit()` 只按省过滤，江西 217 站全部可见，其中 164 站在遮罩外（非上饶 10 市）。
- **数据/口径**：
  - `regions/cn/views.json` 的 `sh` 视图 `filter` 追加 `"provCities": {"jiangxi": ["上饶"]}`；`build_cn/make_cn_assets.py` 的 `gen_views` 同步写入（防止重跑漂移）。
  - `shared/app.js` `viewHit(s)` 增加 `filter.provCities` 判断：先校 `provinces`，再校 `provCities[s.prov]` 是否包含 `s.city`（城市名口径与 `spots.json` 的 `city` 一致，江西上饶为 `上饶` 53 站）。
- **效果**：上海周边可见 **3,036 → 2,872**（减少 164 站）；江西只剩上饶 53 站。仍落在简化遮罩外的 27 站全部是五省市域内海岛 / 边界点（舟山普陀山、朱家尖、嵊泗枸杞岛、崇明东平、连云港秦山岛、衢州浮盖山、上饶鄱阳湖湿地等），**非区域外景点**，保留显示。
- **旧门禁适配**：`reports/n1_probe.mjs` 上海周边可见 3,036 → 2,872、全国总数 7,772 → 7,797。

### 2.3 需求 3：港澳全景榜单（全景只看榜单，放大自动全显）

- **新增资产生成器** `build_cn/make_cn_hkmo_rankings.py`（20,065 B）→ `regions/cn/assets/hkmo_rankings.json`（21,814 B）：
  - 结构 `{meta, rankings, spots}`；`meta.zoomAllFactor=0.62`、`defaults={xianggang:"hk-must", aomen:"mo-must"}`。
  - **4 个榜单**：`hk-must` 香港必打卡景点榜 16 站（太平山顶、维多利亚港、香港迪士尼、海洋公园、昂坪360、天坛大佛、黄大仙祠、香港故宫、M+、庙街、兰桂坊、中环摩天轮、星光大道、浅水湾、麦理浩径、赤柱…）、`hk-family` 香港亲子游榜 8 站、`hk-outdoor` 香港户外徒步榜 8 站、`mo-must` 澳门必打卡景点榜 12 站（大三巴牌坊、妈阁庙、议事亭前地、东望洋灯塔、澳门旅游塔、威尼斯人、巴黎人、官也街、龙环葡韵、黑沙海滩、渔人码头、澳门科学馆）。
  - **28 条精选景点**（香港 19 条 `hk-201`–`hk-219`，澳门 9 条 `mo-201`–`mo-209`）：字段同 N16 口径（`level:""`、`lvConf:"low"`、`tier:"A"`、`driveMin:0`、`srcRegion:"hkmo_rank"`、`src:"curated"`、`tag:"香港必打卡景点"/"澳门必打卡景点"`），`q` 含别名（如麦理浩径：麦里浩径 / 麥理浩徑 / MacLehose Trail / 徒步 / 远足）。
  - 榜单名称与入选口径参考携程「香港必打卡景点榜」等公开榜单，**人工整理、未抓取携程页面/接口**；坐标经 OpenStreetMap（© OSM contributors, ODbL 1.0）校核。
- **并入脚本** `build_cn/merge_hkmo_rankings.py`（4,898 B，幂等）：先删所有 `srcRegion=="hkmo_rank"` 条目再追加；与精选同址（≤0.1 km）的旧 OSM 条目视为被替代（当前 3 条：`hk-007 九龍公眾碼頭 → hk-202 维多利亚港`、`hk-056 凌霄閣觀景點 → hk-201 太平山顶`、`mo-001 上海珍珍 → mo-205 官也街`），记入 `meta.hkmoRank.superseded`；`meta.note` 去重（顺手修掉历史重复的 N16 句）。`spots.json` **7,772 → 7,797**（香港 61→78、澳门 24→32）。
- **构建** `shared/build.py`：壳内注入 `window.__HKMO_RANKINGS`（只含 `meta + rankings`，不含景点明细，单文件 / 分片两路）。
- **运行时** `shared/app.js`：
  - `state.rankProv`（港澳视图代码）/ `state.rankFilter`（榜单 id 或 `'all'`）/ `state.rankZoomAll`；`RANK_ALL_FACTOR = meta.zoomAllFactor`。
  - `rankActive()`：仅港澳视图且**未放大**（`rankZoomAll=false`）时返回当前榜单；`rankHit(s)` 只影响 `spotVisible`（`viewHit` 不变）；当前选中景点（`state.active`）始终可见（深链 / 搜索定位不被榜单藏掉）。
  - `applyView()`：港澳视图默认 `rankFilter = defaults[code]`，离开港澳清空；`tick()` 每帧检查 `dist <= state.viewDist * 0.62`（香港 120×0.62=74.4，澳门 30×0.62=18.6），跨阈值时自动 `applyFilters + updateStat + updateRankUI`（放大 → 显示全部；缩回全景 → 收窄回所选榜单）。
  - 侧栏（`shared/index_template.html` + `shared/app.css`）：`.sb-head` 内新增 `#rankRow`（`全景榜单` 标签 + `#rankSel` 下拉 + `#rankHint` 提示），仅港澳视图显示；选项 = 该省榜单 +「全部景点（不筛选）」；切榜立即重算图钉 / 列表 / 统计。
  - `updateStat()`：榜单生效时显示 `16 站 · 1 城市 · 香港 · 3D 旅行地图（榜单「香港必打卡景点榜」· 放大看全部 78 站）`；放大后回普通口径 `78 站 · 1 城市 · …（全国共 7,797 站）`。
  - 接口 `window.__app.rankings`：`present/total/list/prov/current/active/zoomAll/zoomAllFactor/defaults/set/visible/visibleCount/ui`。
- **效果**：香港全景默认 16 站（放大 78 站）、澳门全景默认 12 站（放大 32 站）；切 `hk-outdoor` 8 站（含麦理浩径）；切 `all` 78 站。

### 2.4 需求 4：麦理浩径（景点 + 路线图层）

- **路线数据** `build_cn/make_cn_hk_trails.py`（9,663 B）→ `regions/cn/assets/hk_trails.json`（22,857 B）：
  - 数据源：OpenStreetMap `route=hiking` 关系（10 个 relation，nwn 网络），Overpass API `https://overpass.openstreetmap.fr/api/interpreter` 抓取并缓存 `build_cn/cache/hk_trails/maclehose_overpass.json`（**不入库**；`--refetch` 重抓）。瓦片缓存 `transportation_name` 层缺第 9 段，因此改走 Overpass 关系。
  - 每段 way 链按首尾 <0.15 km 相接（必要时反转）拼接，Douglas-Peucker `TOL=0.00012`，量化 `QUANT=100000`；**10 段 1,087 点**；官方分段里程合计 **100.0 km**，几何里程 **100.98 km**；起点北潭涌 (114.3238, 22.4000)、终点屯门 (113.9779, 22.3952)；bbox 经度 113.978–114.38、纬度 22.348–22.429。
  - 结构：`{meta:{generatedBy,source,fetched,quant,tol,count,lengthKm,geomKm,sections,points,trails}, trails:[{id:"maclehose",name:"麦理浩径",nameEn:"MacLehose Trail",nameZhHant:"麥理浩徑",prov:"xianggang",spotId:"hk-217",lengthKm:100.0,sections:[{no,name,nameZh,from,to,lengthKm,geomKm,chains:[[lon,lat,...]]}]}]}`。
- **景点**：`hk-217 麦理浩径`（由 `make_cn_hkmo_rankings.py` 生成，经 `merge_hkmo_rankings.py` 并入 `spots.json`），`q` 含 `麦里浩径`（用户写法）/`麥理浩徑`/`MacLehose Trail`/`徒步`；属于 `hk-must` 与 `hk-outdoor` 榜单。
- **构建** `shared/build.py`：
  - national 读 `hk_trails.json`；构造 `__TRAILS_META`（每段 `no/nameZh/from/to/lengthKm/geomKm`，**不含 chains**，壳内 ~1 KB）；几何独立懒加载分片 `dist/cn/data/trails.js`（`window.__TRAILS`，22,876 B，`?v=3ccd8377`），`LAZY` 追加 `"trails.js"`，首屏 8 个脚本不变；单文件模式内联 `__TRAILS` + `__TRAILS_META`。
- **运行时** `shared/app.js`：
  - `ROAD_STYLE.trail = {color:'#0b6b3a', color2:'#8dffb4', w:2.0, double:true}`（深绿边 + 亮绿芯双线，复用公路屏幕空间 ribbon / 遮罩裁剪）。
  - 独立分组 `trailGroup` / `trailMeshes` / `trailSamples` / `trailProvs`；`buildTrails()`（每段 chains 作为一条折线，另把每段首链中点压入抽样，共 11 个样本）、`ensureTrails()`（进香港视图懒加载）、`setTrail(on)`。
  - `applyView()`：`hasTrail = NATIONAL && TRAILS_META && trailProvs.has(code)` → 懒加载 + 图例行 `#lyTrailRow` 显隐；`tick()`：`trailShow = state.trailOn && trailMeshes.length && currentView && trailProvs.has(currentView.code)`，选中对应景点（`spotId === state.active`）时线宽 ×1.8 高亮。
  - 图例（模板）：`#lyTrailRow` + `#lyTrail`（「徒步路线（麦理浩径 · 10 段 100 km）」，色标双线），`#lgAll` 全部显示时一并打开。
  - 详情面板 `renderDetail()`：`trailForSpot(id)` 命中时插入「路线分段（10 段 · 官方全程 100 km）」表格（第1段 北潭涌 → 浪茄 10.6 km … 第10段 田夫仔 → 屯门 15.6 km）+ 说明（绿色双线为全程走向，图层栏可开关，选中本景点加粗）。
  - `focusSpot()`：路线景点取 `0.32 × viewDist`（香港 120 → 38.4 → clamp 40 km）「看得见整条线路」取景，而非 0.18× 的街道级特写。
  - 接口 `window.__app.layers.trails`：`present/loading/meta/provs/on/set/load/meshes/samples/group/highlight/rowShown/style`。
- **验证**：路线网格 1 个（maclehose）三角面 2,130，香港视图可见；图例行仅香港视图显示；选中 `hk-217` 高亮 `maclehose`；详情 10 行分段；图层开关可关闭/恢复；切河南后路线组 / 图例行 / 榜单选择器全部隐藏。

### 2.5 文档与文案

- `regions/cn/region.json` 的 `about` 追加「图层补充（N14–N20）」段落（铁路名称、山系水系加密、港澳台景点 + 必打卡榜单、港澳台局部底图、港澳详细路网、麦理浩径，含 OSM ODbL 署名与榜单口径说明）；`build_cn/make_cn_assets.py` 的 `cfg.about` 同步追加同段（防止 `gen_views` 重跑丢失）。
- `docs/plan-national-map-2026-12-20.md` 追加 N20 条目（第 21 条）；`docs/naming-convention.md` 追加 N20 三条（港澳全景榜单 / 徒步路线 / 区域视图过滤 provCities）并更新懒加载分片清单为 5 个。

## 3. 验收证据（2026-12-22 定稿后干净全量回归）

- **数据门禁 13/13 全绿**（日志 `build/logs/final_n20/check_*.log`，汇总 `build/logs/final_n20/gates.txt`，全部 EXIT=0）：`check_n7_roads` PASS 5/5、`check_n8_roads` PASS 5/5、`check_n9_roads` PASS、`check_n10_roads` PASS、`check_n11_rail` PASS、`check_n12_road_labels` ALL PASS、`check_n13_rail_hsr` ALL PASS、`check_n14_rail_labels` 19/19、`check_n15_dense` 17/17、`check_n17_detail` 31/31、`check_n18_tw_detail` 25/25、`check_n19_hkmo_roads` 40/40、**`check_n20` 45/45**。
  - 注：`check_n17_detail.py` / `check_n18_tw_detail.py` 依赖 Pillow，本机默认 `python` 无 PIL，需用 `py -3`（有 PIL）运行。
- **浏览器探针 20/20 全绿**（日志 `build/logs/final_n20/*.log`，汇总 `build/logs/final_n20/summary.txt`，全部 EXIT=0）：
  `n0_probe` 31/31（TOTAL=31 FAIL=0）、`n1_regress` 20/20、`n1_probe` 29/29、`n2_probe` 33/33、`n3_probe` 40/40、`n4_probe` 22/22、`n6_probe` 28/28、`n7_probe` 32/32、`n8_probe` 12/12、`n9_probe` 14/14、`n10_probe` 18/18、`n11_probe` 12/12、`n12_probe` 9/9、`n13_probe` 9/9、`n14_probe` 9/9、`n16_probe` 9/9、`n17_probe` 11/11、`n18_probe` 12/12、`n19_probe` 16/16、**`n20_probe` 29/29（ready 9,290 ms，console error 0）**。
- **`n20_probe` 关键断言**（`reports/n20_probe.mjs`，截图 `reports/n20_*.png`）：
  - 首屏全国总览 7,797 站 / 390 城市；`__HKMO_RANKINGS` 4 榜单、选择器隐藏；`__TRAILS_META` 10 段、`trails.js` 未加载且不在首屏脚本、`__TRAILS_URL=data/trails.js?v=3ccd8377`。
  - 河南点「全景」：view/hash/sel 仍为 henan、overview=false、相机 = 河南默认取景（113.5021 / 33.9098 / 870）；上海周边点「全景」留在 sh（1354）；全国总览点「全景」保持 all / overview / 7,797。
  - 上海周边可见 2,872；`filter.provCities={jiangxi:["上饶"]}`；江西仅上饶 53 站、赣州不可见、上饶可见；遮罩外仅 27 站且全在五省市域内。
  - 香港：默认 `hk-must` 16 站（太平山顶 / 麦理浩径可见，天际100 不可见），列表计数 16 站，统计含榜单名与「放大看全部 78 站」；切 `hk-outdoor` 8 站（含 hk-217）；切 `all` 78 站；`dist=60`（≤74.4）自动全显 78 站、提示「已放大…」；缩回 `dist=120` 恢复 16 站。
  - 麦理浩径：`trails.js` 懒加载后 1 网格 2,130 三角面可见；11 个抽样点全在香港 bbox 且经度 114.06–114.37；图例行仅香港显示；选中 hk-217 高亮 `maclehose`、详情 10 行分段（北潭涌→浪茄 … 田夫仔→屯门）；`focus` 取景 dist=40 且进入全显；图层开关关闭/恢复；切河南后路线组 / 图例行 / 榜单选择器隐藏、可见 337。
  - 澳门：默认 `mo-must` 12 站（选择器 2 项）；`dist=18`（≤18.6）全显 32 站；不显示香港徒步路线行。
- **产物体积**：`dist/cn/index.html` 882,135 B（0.88 MB）；`dist/cn/data/` 13 文件合计 **22,829,030 B（约 22.83 MB）**；首屏 8 个脚本合计 **9,786,874 B（约 9.79 MB）**；最大单层仍 `roads_low.js` 6.81 MB（≤8 MB）；新增 `trails.js` 22,876 B 仅香港视图懒加载；`spots.js` 5,251,426 B（较 N19 +29,232 B）。
- **未做**：真机 GPU 帧率未重测（新增 1 个路线网格 2,130 三角面，量级可忽略）；`dist/sh` / `dist/henan` 未重打包；目录页 `dist/index.html` / `dist/regions.json` 未登记 `cn`；**未 commit / push / deploy / 线上验收**（本轮无授权）。`reports/online_verify.mjs` 仍停留在 N17 断言（`detailsCodes.length === 2`），部署前必须更新（见 §6）。

## 4. 数据权属与局限

- **港澳榜单**：榜单名称与入选口径参考携程「香港必打卡景点榜」等公开榜单，**人工整理、未抓取携程数据**；坐标校核来自 OpenStreetMap（© OSM contributors, ODbL 1.0）。28 条精选景点为人工撰写看点 / tips；`level` 留空、`lvConf=low`（与 N16 港澳台口径一致）。替代的 3 条旧 OSM 条目（hk-007 九龍公眾碼頭 / hk-056 凌霄閣觀景點 / mo-001 上海珍珍）已从 `spots.json` 移除并记录在 `meta.hkmoRank.superseded`，未丢景点语义（分别并入维多利亚港 / 太平山顶 / 官也街）。
- **麦理浩径**：几何来自 OpenStreetMap `route=hiking` 关系（© OSM contributors, ODbL 1.0），10 段官方分段里程合计 100.0 km、OSM 几何 100.98 km；Douglas-Peucker 容差 0.00012°（≈13 m），局部弯折被平滑；第 9 段在 z14 瓦片缓存缺失，改走 Overpass 关系抓取（缓存 `build_cn/cache/hk_trails/` 不入库）。路线为示意走向，不用于导航。
- **榜单显示口径**：榜单只影响 `spotVisible`（图钉 / 列表 / 导览顺序 / 统计），不改变 `viewHit`（区域归属）与遮罩；`state.active` 选中景点始终可见；放大阈值 `zoomAllFactor=0.62` 可按视图默认距离等比理解（香港 74.4、澳门 18.6）。若后续新增港澳榜单，只需在 `make_cn_hkmo_rankings.py` 追加并重跑 `merge_hkmo_rankings.py` + `build.py cn`。
- **上海周边**：`provCities` 是按城市名收窄（不是按遮罩多边形裁剪），所以遮罩外但属五省市域内的 27 个海岛 / 边界点仍会显示（含舟山普陀山、朱家尖、嵊泗枸杞岛等热门目的地）；若未来要按遮罩硬裁剪，应在 `spotVisible` 接入 `maskAtGeo`，但会同时影响所有视图的计数与门禁。

## 5. 提交白名单（**本轮尚未提交**；N18–N19 亦未提交，合并列出；后续授权后只 `git add` 以下文件，禁止 `git add -A`）

**N20 新增（`??`）**：
- `build_cn/make_cn_hk_trails.py`（9,663 B，`ed230414`）
- `build_cn/make_cn_hkmo_rankings.py`（20,065 B，`a4b11f7d`）
- `build_cn/merge_hkmo_rankings.py`（4,898 B，`ae6371fc`）
- `regions/cn/assets/hk_trails.json`（22,857 B，`08a4e47d`）
- `regions/cn/assets/hkmo_rankings.json`（21,814 B，`f1b2a508`）
- `dist/cn/data/trails.js`（22,876 B，`52da28c5`）
- `docs/handoff-2026-12-22-n20-region-pano-sh-rankings-maclehose.md`（本文件）

**N20 修改（`M`）**：
- `shared/app.js`（211,119 B，`00644658`；全景按钮 / viewHit provCities / 榜单 / 徒步路线）
- `shared/build.py`（24,524 B，`2775cb96`；`__HKMO_RANKINGS` + `__TRAILS_META/__TRAILS_URL` + `trails.js` 分片与 LAZY）
- `shared/app.css`（22,468 B，`ef690d18`；`.sb-rank*` + `.d-trail*`）
- `shared/index_template.html`（8,847 B，`feb9fab2`；`#viewAll` title / `#rankRow` / `#lyTrailRow`）
- `build_cn/make_cn_assets.py`（36,015 B，`aa4318da`；sh provCities + about 段落）
- `regions/cn/views.json`（10,532 B，`3c08771d`；sh `filter.provCities`）
- `regions/cn/region.json`（8,096 B，`9fd36a94`；about 追加 N14–N20 段）
- `regions/cn/spots.json`（5,254,599 B，`75c78893`；7,772→7,797，替代 3 条 + 28 条）
- `dist/cn/index.html`（882,135 B，`2d20b33c`）
- `dist/cn/data/spots.js`（5,251,426 B，`c8033196`）
- `docs/plan-national-map-2026-12-20.md`（第 21 条 N20）
- `docs/naming-convention.md`（N20 条目 + 懒加载分片清单）

**N18–N19 仍未提交（沿用上一份 handoff §5）**：
- 新增：`build_cn/make_cn_hkmo_roads.py`（8,617 B，`67ed4240`）、`regions/cn/assets/tw_detail.json`（512,897 B，`2d062d73`）、`regions/cn/assets/roads_hkmo.json`（1,534,712 B，`e98af85f`）、`dist/cn/data/roads_hkmo.js`（1,534,735 B，`88028ba4`）、`docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`（22,377 B，`58544765`）。
- 修改：`build_cn/fetch_hkmo_detail_tiles.py`（4,156 B，`05dc4580`）、`build_cn/make_cn_hk_detail.py`（6,682 B，`c706b154`）、`regions/cn/assets/hk_detail.json`（201,408 B，`20bc16c1`）、`regions/cn/assets/mo_detail.json`（68,131 B，`3e42b014`）、`dist/cn/data/base.js`（3,680,232 B，`f988c831`）；`shared/app.js`、`shared/build.py`、`dist/cn/index.html`、`docs/plan-national-map-2026-12-20.md`、`docs/naming-convention.md` 与 N20 共用（以最终文件为准）。

**禁止纳入**：`reports/**`（含全部 check/probe 脚本、JSON、截图、日志，如 `n20_*.png`、`_n20_*.mjs`、`_patch_docs_n20.py`）、`build/logs/**`（含 `build/logs/final_n20/`、`build/logs/n20/`）、`build/verify/**`、`build/smoke/**`、`build_cn/cache/**`（含 `build_cn/cache/hk_trails/`、`hkmo_tw/` 瓦片）、`build_hn/**`、`.workbuddy-ai/`、`regions/cn/assets/railways.json`、`dist/cn/data/` 其余未变动分片。

**注意**：提交前逐一核对上述文件大小与 sha256[:8]；文档哈希在本轮文档写入后会变化，以 `git status` 与实际文件为准；若 `shared/app.js` / `shared/build.py` / 产物哈希与本文不符，先查是否有他人改动再 add。

## 6. 下一棒建议

1. **提交 / 推送 / 部署 / 线上验收（需当轮用户授权）**：按 §5 白名单显式 `git add`（禁止 `git add -A`），N18–N20 可一次提交（3 轮叠加在同一批共享文件上），也可分两次（先 N18/N19 再 N20，但共享文件已被 N20 覆盖，实际只能一次提交最终状态）。部署前先更新线上验收脚本：
   - `reports/online_verify.mjs`：`detailsCodes` 改为 3 区（`xianggang/aomen/taiwan`）；新增 N19 断言（`__ROADS_HKMO_URL` 带 `?v=`、首屏不加载 `roads_hkmo.js`、香港视图 `hkmoActive()` 且 `groups.hkmo===true/roads===false`）；新增 N20 断言（全国 7,797 站；`__TRAILS_URL` 带 `?v=`、首屏不加载 `trails.js`；香港视图默认 16 站 + 放大全显 78 站；麦理浩径网格可见 + `hk-217` 详情 10 段；上海周边 2,872 站；区域视图点「全景」仍留本视图）。
   - `reports/online_cn_check.py`：本地/线上比对清单加入 `data/trails.js`，更新 `index.html` / `spots.js` 哈希。
   - 用 `build/deploy_aiec.py --region cn` 部署（`dist/cn/**` 共 **14 文件**：index.html + 13 个 data 分片，新增 `trails.js`），回读哈希后跑 `online_verify.mjs`。
2. **线上验收脚本不入库**：`online_verify.mjs` / `online_cn_check.py` 改动只在本地，不影响 §5 白名单。
3. **下一层候选**：① **港澳路名标注**（z14 瓦片 `transportation_name` 层，补足港澳 0 覆盖）；② 台湾详细矢量路网（当前台湾仍只有全国 z6/z7/z9 概览路网）；③ 目录页登记 `cn`；④ 真机 GPU 帧率复测；⑤ 港澳榜单扩充（如「香港夜景榜」「澳门美食榜」，只需改 `make_cn_hkmo_rankings.py` 并重跑 3 个脚本）；⑥ 上海周边 27 个海岛点是否按遮罩硬裁剪（需用户拍板，影响多视图计数）。
4. **不要在回归期间重建 `dist`**：探针读 `dist/cn/index.html`，中途重建会让不同探针对应不同产物。

## 7. 本轮工具坑与决策（避免重踩）

- **Overpass 镜像**：`overpass-api.de` 对 Python 返回 406 / 超时、`kumi.systems` / `private.coffee` 数据库错误、`osm.ch` 空结果；可用的是 `https://overpass.openstreetmap.fr/api/interpreter`。带大 `|` 正则的查询在 Bash 下会超时，拆成小批量 + `timeout`。
- **第 9 段缺失**：港澳 z14 瓦片缓存 `transportation_name` 层有麦理浩径第 1–8、10 段（`path/track`），**缺第 9 段**；不要用瓦片拼路线，改走 Overpass 关系（10 个 relation id 已记录在 `make_cn_hk_trails.py` 的 `REL_IDS`）。
- **合并脚本幂等**：`merge_hkmo_rankings.py` 的「被替代条目」在第二次运行时会因旧条目已删除而变空；需沿用上次 `meta.hkmoRank.superseded`（本轮已实现）。另外 `meta.note` 历史遗留重复 N16 句，已改为按句去重。
- **`viewAll` 旧断言**：N6/N7 探针把「全景」当成「回全国」；N20 改语义后必须同步改写（本轮已改），否则会误报。
- **榜单必须走 `spotVisible` 而非 `viewHit`**：`viewHit` 还用于 `updateStat` 的可见总数、详情面板选中校验与 `applyView` 的 keepSpot；若把榜单塞进 `viewHit`，放大后统计与深链都会算错。`rankActive()` 依赖 `state.rankZoomAll`，由 `tick()` 在跨阈值时触发 `applyFilters + updateStat + updateRankUI`（不要在 `spotVisible` 里直接读相机距离，否则列表/统计不会随缩放刷新）。
- **`applyView` 内 `updateRankUI()` 调用时机**：必须在 `state.viewFilter = v.filter` 之后调用，否则提示文案里的「全部 N 站」用的是上一个视图的过滤结果（本轮初版踩过，已挪后）。
- **路线图层分组显隐**：`trailShow` 必须同时判断 `trailProvs.has(currentView.code)`，否则切到其他省份后 `trailGroup.visible` 仍为 true（本轮初版踩过，已补）。
- **路线抽样**：`roadRibbonGeometry` 每 97 段取一个样本，10 段路线只会有 1 个样本；`buildTrails()` 另按「每段首链中点」压样本（共 11 个），探针按中点经度 114.06–114.37 断言东西覆盖。
- **Headless 低帧率**：SwiftShader 下 500 ms 内可能跑不到下一帧，涉及 `tick()` 派生状态（如 `mesh.visible`、`zoomAll`）的断言要用 `waitForFunction` 而不是固定 `waitForTimeout`（本轮两处已改）；同理 `n7_probe` §7 的「点全景后 200 ms 仍在补间」在慢帧下会已收敛，断言改为「正在补间 **或** 已收敛到目标取景」（本轮已改）。
- **PIL 依赖**：`check_n17_detail.py` / `check_n18_tw_detail.py` 需 Pillow；本机 `python` 无 PIL，用 `py -3` 跑。
- **全量探针耗时**：20 个 Edge 探针顺序跑约 16 分钟（每枚约 40–60 s），属正常；日志在 `build/logs/final_n20/`。

## 8. 接力提示

- **新开会话**：直接复制 §0 的接力 prompt 即可；核心必读为 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n20-region-pano-sh-rankings-maclehose.md`（本文件）、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`（均为完整路径）。N18–N19 细节按需查 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`。
- **当前状态**：N20 已完成代码、数据、门禁、全量回归与视觉验证，**尚未 commit / push / deploy / 线上验收**；工作区里 N18–N20 三轮改动叠加未提交（`git status` 的 34 个已跟踪改动中仅 17 个在白名单内，新增白名单 12 个）。
- **第一件事**：向用户确认是否授权提交 / 推送 / 部署；获授权后按 §5 白名单显式 `git add`（禁止 `git add -A`），先更新 `reports/online_verify.mjs` / `reports/online_cn_check.py` 再 `build/deploy_aiec.py --region cn`（详见 §6 第 1 条）。
- **不授权时的推进方式**：按 §6 第 3 条挑一个下一层候选（港澳路名标注 / 台湾详细路网 / 港澳榜单扩充等）先做本地实现与门禁，保持「改动只落 `regions/cn/`、`shared/`、`build_cn/`、`docs/`」的边界；任何提交仍需当轮用户授权，且只 `git add` 对应 handoff §5 白名单文件。
