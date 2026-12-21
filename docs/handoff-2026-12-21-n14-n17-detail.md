# Handoff · 2026-12-21 · N14–N17 铁路名称 / 水山加密 / 港澳台景点 / 港澳高细节底图

> 自包含交接文档。读本文件即可掌握 N14–N17 的背景、数据源结论、本轮改动、验收证据、未验证项与下一棒。**本轮已全部落盘并通过全量回归，并已按用户授权完成 commit / push / 部署 / 线上验收（回执见 §9，提交 `fce7843`，线上 24/24 PASS）**。N13 及之前已上线（N13 提交 `a989d56`、线上 18/18 PASS，回执见 `docs/handoff-2026-12-21-n13-rail-hsr.md` §9）。

**一句话接力 prompt（新开会话直接复制）**：请先完整阅读 `F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n14-n17-detail.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md` 与 `F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`（三份均为完整路径），自行掌握项目背景、目标、当前进度与下一阶段计划后，按计划推进下一层；未经授权不得 commit / push / 部署，提交只 `git add` 对应 handoff §5 白名单文件。

## 1. 背景与用户目标

- 用户在 N13 上线后明确要求继续推进四组需求：① 给铁路也标上名称；② 补充更多水系 / 山系名称；③ 香港、澳门、台湾景点少（不用大陆 A 级标准），补充三区域景点；④ 港澳面积小，制作这两个区域局部更高细节地图。
- 用户就第 ④ 项拍板采用**「全国图内高细节视图」**：不新建独立区域，而是在 `cn` 全国图内为 `xianggang` / `aomen` 视图叠加 z14 局部底图。
- 所有改动只动 `regions/cn/` 与共享产物；`dist/sh` / `dist/henan` 未重打包（与 N13 惯例相同）。

## 2. 本轮改动

### 2.1 N14 铁路名称标注

- **新增生成器** `build_cn/make_cn_rail_labels.py`（8,996 B，`575ba9d0`）：输入 `build_cn/cache/hsr/hsr_graph.json`（N13 的 CoMuNeLab 派生数据，含 191 条中文线路名 / 632 个中文站名）+ `regions/cn/assets/railways_hsr.json` 的几何点。
  - 建点网格后按 `nearest_km` 把线路名 / 站名吸附到最近的铁路顶点；同名按类别独立抽稀（`SAME_MIN = {hsr_line:1.5, hsr_station:0.6}` km、`ANY_MIN = {hsr_line:0.5, hsr_station:0.12}` km）。
  - `clean_line_name()` + `LINE_NOISE` 过滤「站台/道/轨道交通/地铁/货场/走行线/动车段/专用线」等噪声，只保留京沪高速铁路、陇海线、京广线、沪昆线等正经线路名。
  - 输出 `regions/cn/assets/rail_labels.json`（19,731 B，`7b2db049`）：`classes=["hsr_line","hsr_station"]`、`counts={hsr_line:84,hsr_station:509}`、`unique_names=593`，items 格式同 `road_labels.json` `[clsIdx,lon,lat,text]`。
- **构建**：`shared/build.py` 读取 `rail_labels.json` 注入 `window.__RAILABELS`，首屏分片 `dist/cn/data/railabels.js`（19,753 B，`830cd5e8`）。
- **运行时** `shared/app.js`：新增独立 `RLA` 铁路名称系统（`railLabelStats`、`RAILLABEL_STYLE`、`drawRailLabels()`、`setRailName()`），`state.railNameOn` 与概览态联动，`#lyRailName` 开关（见 `shared/index_template.html`），导出 `__app.layers.railLabels`。设计思想复用 N12 路名但完全独立，避免与公路标注互相干扰。
- **门禁**：`reports/check_n14_rail_labels.py` **19/19 PASS**；`reports/n14_probe.mjs` **9/9 PASS**（ready 6,939 ms，河南视图 cand=27 / drawn=4，绘制样例「郑渝高速线 / 扶沟南 / 商丘东 / 界首南」），截图 `reports/n14_henan_railnames.png`。

### 2.2 N15 水系 / 山系名称加密

- **新增生成器** `build_cn/make_cn_water_ranges_dense.py`（12,178 B，`76a724ff`）：从人工整理清单追加现有资产中缺失的条目，按 name 去重、幂等，并同步更新 `meta.total` / `rankCounts` / `kindCounts` / `note`。
- **结果**：
  - `regions/cn/assets/water_labels.json`（15,621 B，`dc5782a8`）：水系 **61 → 137**（+76，新增金沙江、大渡河、洪湖、色林错、三峡水库等）。
  - `regions/cn/assets/ranges.json`（19,552 B，`7776ec5a`）：山系 **59 → 106**（+47，新增南岳衡山、普陀山、九华山、玉山、阿里山、太鲁阁、日月潭等）。
- **注意**：最初追加了王屋山 / 白云山 / 老君山（河南），导致 `n2_probe` 河南视图断言失败（山系数 9→12 且「伏牛山」被避让）；已从备份恢复并移除这三条，**河南仍保持原 9 条**。
- **旧探针放宽**：`reports/n3_probe.mjs` 水系计数改为 ≥61、`rank1/2` 改为 ≥25；`reports/n2_probe.mjs` 山系计数改为 ≥59。现 `n3` 40/40、`n2` 33/33 PASS。
- **门禁**：`reports/check_n15_dense.py` **17/17 PASS**。

### 2.3 N16 港澳台景点补充

- **新增生成器** `build_cn/make_cn_hkmo_tw_spots.py`（12,839 B，`71c23539`）：
  - 数据源：OpenFreeMap z14 `poi` 层（缓存 `build_cn/cache/hkmo_tw/`，© OSM/ODbL）+ 香港官方 CSV `build_cn/cache/hkmo/hk_attractions_sc.csv` + 人工整理澳门 / 台湾知名景点。
  - **关键坑**：`mvt.decode_tile()` 的 feature 用 `parts` 而非 `geometry`，需 `part2ll()` 从 MVT extent 坐标反算经纬度；z12/z13 的 attraction 为 0，必须用 z14。
  - 港澳台不套用大陆 A 级：`level=""`、`lvConf="low"`、`prov` 分别为 `xianggang`/`aomen`/`taiwan`，来源说明写入 `tag`/`spot`/`tips`，城市填真实名称（香港/澳门/台湾最近城市）。
  - 输出 `regions/cn/assets/hkmo_tw_spots.json`（398,575 B，`bbbb73bb`，770 条原始候选）。
- **新增合并器** `build_cn/merge_hkmo_tw_spots.py`（2,894 B，`b588f1db`）：先移除 `prov in (xianggang,aomen,taiwan)` 旧条目，噪声名过滤 + 同区域 ≤0.6 km 近邻去重，写入 `meta.hkmoTw`。
- **结果** `regions/cn/spots.json`（5,235,283 B，`2e5c1724`）：总景点 **7,521 → 7,772**（HK 61 / MO 24 / TW 166 条有效景点），城市 378 → 390、省级行政区 31 → 34。
- **运行时** `shared/app.js`：城市统计加 `.filter(Boolean)`（避免空字符串被当作城市）；`n16_probe` 9/9（ready 5,743 ms，三视图 filter 正确）；截图 `reports/n16_hongkong.png`、`reports/n16_taiwan.png`。
- **旧探针放宽**：`reports/n1_probe.mjs`、`reports/n4_probe.mjs`、`reports/n6_probe.mjs`、`reports/online_verify.mjs` 的 7,521 / 378 / 31 硬编码已改为 ≥ 或新值。

### 2.4 N17 港澳局部高细节底图

- **方案**：用户确认「全国图内高细节视图」。全国底图在香港/澳门仅约 25×20 px，推近发糊；切到对应视图时在 bbox 范围内改采样 z14 局部底图（与 `atlas_clean` 同配色，无路无字）。
- **新增瓦片补齐器** `build_cn/fetch_hkmo_detail_tiles.py`（3,471 B，`ae809700`）：从 OpenFreeMap tilejson 下载港澳 bbox 所需 z14 瓦片（12 线程、带重试、只下缺失）。本次补下 **635 块**（原有 137 块多不在 bbox 内）。缓存不入库。
- **新增生成器** `build_cn/make_cn_hk_detail.py`（5,592 B，`a238de4f`）：复用 `make_cleanbase.py` 配色（LAND/WATER/LANDCOVER/LANDUSE/PARK），渲染 bbox 内全部 z14 瓦片。
  - HK：`regions/cn/assets/hk_detail.json`（202,088 B，`84d9532d`），1024×727，bbox `[113.80,22.16,114.44,22.58]`。
  - MO：`regions/cn/assets/mo_detail.json`（68,103 B，`f0b72357`），640×898，bbox `[113.52,22.10,113.62,22.23]`。
  - `png` 字段是完整 `data:image/png;base64,...` data URL（生成器已修，运行时亦有纯 base64 兼容）。
- **构建** `shared/build.py`：`details_js` 同时注入单文件 `data_js` 与全国分片 `base.js`，产物 `dist/cn/data/base.js`（3,167,977 B，`6072dca7`）含 `window.__DETAILS`（HK + MO 两区）。
- **运行时** `shared/app.js`：
  - 新增 uniform `uDetail` / `uDetailRect` / `uDetailOn`；片元着色器在 `uDetailOn > 0.5` 且 `vUv` 落在 bbox 的 UV 范围内时，用 `texture2D(uDetail, dv).rgb` 替换全局 `uMap` 采样。
  - `applyDetail(code)`：纹理懒加载（首次切到视图时 `new Image()` + `THREE.Texture`，`flipY=false` 与 `makeBaseTexture` 一致），带视图切换竞态保护；`applyView()` 中对 `xianggang`/`aomen` 启用，其他视图（含 `taiwan`/`all`）立即关闭。
  - **关键坑**：UV 必须与 `uvOfLonLat` 同口径（**墨卡托**），不是线性纬度。初版用线性纬度算出 `v≈0.85`，采样窗口落到地图北边，detail 完全无效（截图哈希与 N16 一致）；改用 `latToV` 后 `v≈0.875`，截图哈希才变化。
  - 导出 `__app.layers.details`（`present/codes/active/code/rect/tex/size`）。
- **视图拟合**：`regions/cn/views.json`（10,465 B，`6fffde4c`）澳门视图 `dist` 从 120 → **30**（原视野 444× 下澳门 bbox 仅占 107×150 px；改后约 430×604 px）。香港保持 120（bbox 投影 681×483 px，合适）。
- **门禁**：`reports/check_n17_detail.py` **31/31 PASS**；`reports/n17_probe.mjs` **11/11 PASS**（ready 5,793 ms，两区纹理真实加载 1024×727 / 640×898，rect 与 bbox 墨卡托换算一致，台湾/全国视图关闭，console error 0）。截图 `reports/n17_hongkong_detail.png`、`reports/n17_macao_detail.png` 肉眼复核，海岸线 / 岛屿 / 建成区细节明显提升。

## 3. 验收证据（2026-12-21 定稿后干净全量回归）

- **浏览器探针 17/17 全绿**：`n0_probe`、`n1_probe` 29/29、`n1_regress` 20/20、`n2_probe` 33/33、`n3_probe` 40/40、`n4_probe` 22/22、`n6_probe` 27/27、`n7_probe` 31/31、`n8_probe` 12/12、`n9_probe` 14/14、`n10_probe` 18/18、`n11_probe` 12/12、`n12_probe` 9/9、`n13_probe` 9/9、`n14_probe` 9/9、`n16_probe` 9/9、`n17_probe` 11/11，全部 EXIT=0（日志 `build/logs/final/*.log`）。
- **数据门禁全绿**：`check_n10_roads`、`check_n11_rail`、`check_n12_road_labels`、`check_n13_rail_hsr`、`check_n14_rail_labels` 19/19、`check_n15_dense` 17/17、`check_n17_detail` 31/31，全部 EXIT=0。
- **产物体积**：`dist/cn/index.html` 853,958 B（0.85 MB）、`data/` 11 文件合计约 20.74 MB，最大单层仍 `roads_low.js` 6.81 MB（≤8 MB），首屏合计 ≤30 MB，均达标。
- **未做**：真机 GPU 帧率未重测；`dist/sh` / `dist/henan` 未重打包；目录页 `dist/index.html` / `dist/regions.json` 未登记 `cn`（需授权）；**未 commit / push / deploy / 线上验收**（本轮无授权）。

## 4. 数据权属与局限

- N14：线路 / 站名来自 CoMuNeLab 中国高铁网络（派生自 OSM/ODbL，缓存不入库）；线路名为研究数据集标签，未逐段核对 OSM `name`。
- N15：水系 / 山系为人工整理清单（基于 OSM 与公开地理资料），rank/kind 为显示优先级，非权威分级。
- N16：港澳台景点来自 OpenFreeMap z14 POI（© OSM contributors, ODbL）、香港官方 CSV、人工整理；**不套用大陆 A 级标准**，`level` 留空、`lvConf="low"`，清单里「无评级」不等于低质量。澳门/台湾部分小景点可能未被 z14 POI 覆盖。
- N17：局部底图来自 OpenFreeMap z14（© OSM contributors, ODbL），仅渲染 landcover/landuse/water/waterway/park，**不含道路与文字**（与全国 clean 底图一致，道路仍由矢量图层提供）；bbox 边缘外仍用全国底图，切换视图时有一帧纹理加载延迟（实测 <100 ms）。

## 5. 提交白名单（**本轮尚未提交**；后续授权后只 `git add` 以下文件，禁止 `git add -A`）

**新增（`??`）**：
- `build_cn/make_cn_rail_labels.py`（8,996 B，`575ba9d0`）
- `regions/cn/assets/rail_labels.json`（19,731 B，`7b2db049`）
- `dist/cn/data/railabels.js`（19,753 B，`830cd5e8`）
- `build_cn/make_cn_water_ranges_dense.py`（12,178 B，`76a724ff`）
- `build_cn/make_cn_hkmo_tw_spots.py`（12,839 B，`71c23539`）
- `regions/cn/assets/hkmo_tw_spots.json`（398,575 B，`bbbb73bb`）
- `build_cn/merge_hkmo_tw_spots.py`（2,894 B，`b588f1db`）
- `build_cn/make_cn_hk_detail.py`（5,592 B，`a238de4f`）
- `build_cn/fetch_hkmo_detail_tiles.py`（3,471 B，`ae809700`）
- `regions/cn/assets/hk_detail.json`（202,088 B，`84d9532d`）
- `regions/cn/assets/mo_detail.json`（68,103 B，`f0b72357`）
- `docs/handoff-2026-12-21-n14-n17-detail.md`（本文件）

**修改（`M`）**：
- `shared/app.js`（192,094 B，`5400ff41`；N14–N17 运行时全部改动）
- `shared/build.py`（20,811 B，`b6f30a6f`；`__RAILABELS` + `__DETAILS` 注入）
- `shared/index_template.html`（8,044 B，`e903d155`；`#lyRailName` 开关）
- `regions/cn/assets/water_labels.json`（15,621 B，`dc5782a8`）
- `regions/cn/assets/ranges.json`（19,552 B，`7776ec5a`）
- `regions/cn/spots.json`（5,235,283 B，`2e5c1724`）
- `regions/cn/views.json`（10,465 B，`6fffde4c`；澳门 dist 120→30）
- `dist/cn/index.html`（853,958 B，`0d7180ad`）
- `dist/cn/data/base.js`（3,167,977 B，`6072dca7`）
- `dist/cn/data/ranges.js`（19,126 B，`d64d3076`）
- `dist/cn/data/spots.js`（5,233,264 B，`84b8b1af`）
- `dist/cn/data/waterlabels.js`（15,645 B，`31a210e3`）
- `docs/plan-national-map-2026-12-20.md`（58,321 B，`31757bbb`；§6/§9/§10 加 N14–N17）
- `docs/naming-convention.md`（10,446 B，`d2b42d4f`；N14–N17 条目）

**禁止纳入**：`reports/**`（含全部 check/probe 脚本、JSON、截图、日志）、`build/logs/**`、`build/verify/**`、`build/smoke/**`、`build_cn/cache/**`（z14 瓦片与 hsr 缓存，数百 MB，不入库）、`build_hn/**`、`.workbuddy-ai/`、`regions/cn/assets/railways.json`（N11 回退资产，零改动）。

**注意**：提交前逐一核对上述文件大小与 sha256[:8]；若 `shared/app.js` / `shared/build.py` 哈希与本文不符，先查是否有他人改动再 add。文档哈希在本次文档更新后会变，以 `git status` 与实际文件为准。

## 6. 下一棒建议

1. **提交 / 推送 / 部署 / 线上验收（需用户授权）**：按 §5 白名单显式 `git add`（禁止 `git add -A`），提交后推送；用 `build/deploy_aiec.py --region cn` 部署；更新 `reports/online_cn_check.py` 的 cb 参数并回读哈希，跑 `reports/online_verify.mjs`，补 N14–N17 断言（`__RAILABELS` 593 条、`__DETAILS` 两区、7,772 站、390 城、水系 137 / 山系 106）。注意 `git push` 可能遇 `schannel` 握手错误，重试一次通常成功（见 N13 handoff §9）。
2. **线上验收脚本不入库**：`online_verify.mjs` / `online_cn_check.py` 的改动只在本地，不影响 §5 白名单。
3. **下一层候选**：① 台湾也做局部高细节底图（用户本轮只要求港澳）；② 港澳矢量公路网 / 地名补充（detail 底图本身无路无字，港澳矢量路网目前稀疏）；③ 目录页登记 `cn`；④ 真机 GPU 帧率复测（新增铁路名称 + detail 纹理采样）。
4. **不要在回归期间重建 `dist`**：探针读 `dist/cn/index.html`，中途重建会让不同探针对应不同产物（N14 回归曾因此出现 `railFade=0` 假阴性）。

## 7. 本轮工具坑与决策（避免重踩）

- **UV 口径**：地形 UV 与所有数据定位都是墨卡托（`uvOfLonLat` → `latToV`），任何按 bbox 换算 UV 的新功能都必须用 `latToV`/`lonToU`，**不要用线性纬度**。N17 初版因此 detail 完全无效且截图哈希不变。
- **detail 资产 png 必须是 data URL**：生成器初版只写纯 base64，`img.src` 加载失败；已修生成器并给运行时加纯 base64 兼容。
- **瓦片完整性**：`make_cn_hk_detail.py` 对缺失瓦片是 `continue`（静默跳过），缓存不全时底图只剩默认陆地色。**先跑 `fetch_hkmo_detail_tiles.py` 补齐再生成**，并用 `draw stat` 与 PNG 颜色数 >3 核验。
- **Overpass 公共端点全故障**：超时 / 502 / open64 错误，勿重试；改用本地缓存瓦片 + 官方 CSV + 人工整理。
- **OpenFreeMap POI 几何**：`mvt.decode_tile()` feature 用 `parts`，不是 `geometry`；低 zoom 无 attraction，必须 z14。
- **N14 噪声**：线路名要过滤站台 / 股道 / 地铁 / 动车段 / 走行线，同类抽稀要按 class 独立，否则站点名会被线路名阈值全部吃掉（初版 items=0）。
- **N15 河南山系**：不要新增王屋山 / 白云山 / 老君山到河南，会破坏 `n2_probe` 的河南 9 条断言与「伏牛山」显示。
- **港澳台城市名**：必须填真实城市（香港/澳门/台湾最近城市），否则城市统计会把空字符串算进去（379 → 390）。
- **澳门视图 dist**：澳门 bbox 比香港小约 6 倍，共用 dist=120 时 detail 只占屏幕 107×150 px；已改 30。若未来改 bbox，需同步复核 dist。

## 8. 接力提示

下一会话请先读（完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-21-n14-n17-detail.md`（本文件）、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`。本文件顶部「一句话接力 prompt」可直接复制使用。N14–N17 已完成代码、数据、门禁、全量回归与视觉验证，并已按用户授权完成 commit / push / deploy / 线上验收（提交 `fce7843`，回执见 §9）；后续任何提交仍需当轮用户授权。

## 9. 提交 / 推送 / 部署 / 线上验收回执（2026-12-22，用户授权「commit / push / 部署 / 上线」后执行）

- **提交**：提交前逐一核对 §5 全部 26 个文件大小与 sha256[:8]，除本 handoff 自身外均与记录一致；显式 `git add` §5 白名单 **26 文件**（12 新增 + 14 修改，未用 `git add -A`），`git diff --cached --stat` 复核恰为 26 项（1,623 insertions / 2,271 deletions）。提交 `fce7843`（全 SHA `fce7843dc440d4933f69e42bd902ad9595f3e108`），标题 `feat(cn): add rail name labels, dense water/range names, HK/MO/TW spots and HK/MO detail basemap (N14-N17)`。`reports/**`、`build/verify/**`、`build/logs/**`、`build/smoke/**`、`build_cn/cache/**`、`build_hn/**`、`.workbuddy-ai/` 均未入库。
- **推送**：`git push origin main` 一次成功 `8c10845..fce7843 main -> main`；`git ls-remote origin refs/heads/main` 回读 `fce7843dc440d4933f69e42bd902ad9595f3e108`，与本地 HEAD 一致。
- **部署**：`C:/Python314/python.exe -X utf8 build/deploy_aiec.py --region cn`（日志 `build/logs/n14_n17_deploy.log`）递归收集 `dist/cn/**` 共 **12 文件全部「远端 sha256 => OK」**：`index.html` 853,958 B `0d7180ad…`；`base.js` 3,167,977 B `6072dca7…`；`elev.js` 400,477 B `2da30cc4…`；`rail.js` 666,104 B `794b4c33…`；**`railabels.js` 19,753 B `830cd5e8…`（新增首屏分片）**；`ranges.js` 19,126 B `d64d3076…`；`region.js` 350,690 B `0dfc8dad…`；`roadlabels.js` 49,525 B `7725d278…`；`roads.js` 4,003,822 B `723819fc…`；`roads_low.js` 6,814,619 B `280d1091…`；`spots.js` 5,233,264 B `84b8b1af…`；`waterlabels.js` 15,645 B `31a210e3…`。
- **线上资源回读**（`reports/online_cn_check.py`，cb 更新为 `20261222n17`，日志 `build/logs/n14_n17_online_cn_check.log`）：`base.js` / `spots.js` / `roads.js` / `roads_low.js` / `rail.js` / `roadlabels.js` / `railabels.js` / `ranges.js` / `waterlabels.js` 九件线上字节数与 sha256 均与本地一致；线上 `index.html` 854,430 B vs 本地 853,958 B，差 472 B 为托管平台注入（Jetpack RSD + Cloudflare beacon，与 N11/N13 同现象）；首屏 8 个数据脚本带 `?v=`（含 `railabels.js?v=8acd631f`），无 `rail.js` / `roads.js`（懒加载）；`spots.js` 含 `xianggang`/`aomen`/`taiwan`；`base.js` 含 `__DETAILS`。
- **线上验收**（`reports/online_verify.mjs`，日志 `build/logs/n14_n17_online_verify.log`）：**24/24 PASS**（首屏 `__READY` 17,111 ms，console error 0）。新增 6 条 N14–N17 断言全过——首屏加载 `railabels.js?v=8acd631f`、铁路名称 API 就绪（593 条 = 84 线路 + 509 站、unique 593）、水系 137 / 山系 106、含港澳台景点、`__DETAILS` 两区、线上切到香港视图 detail 启用且纹理 1024×727；原有 N1–N13 断言（7,772 站、390 城市、路名 1,439、`__ROADS_META` 四类、`__RAIL_META` 两类 17820/5524/12296 等）保持全绿。
- **未做 / 已知项**：真机 GPU 帧率未重测（N14 铁路名称 + N17 detail 纹理采样）；`dist/sh` / `dist/henan` 未重打包；目录页 `dist/index.html` / `dist/regions.json` 未登记 `cn`（需另授权）；本 §9 回执为 docs-only 收尾提交，与功能提交同轮推送。
