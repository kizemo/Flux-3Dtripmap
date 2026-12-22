# Handoff · 2026-12-22 · N21 顶栏「全国」按钮 / N18–N20 提交与上线 / G 盘地图源评估

> 自包含交接文档。本轮完成三件事：① 全国图顶栏原「上海周边」按钮改为「全国」，点击跳转全国地图界面（N21）；② 把 N18（台湾局部底图）、N19（港澳详细路网）、N20（区域全景 / 上海周边收窄 / 港澳榜单 / 麦理浩径）与 N21 一并按白名单提交、推送、部署到 aiec.fun 并完成线上验收；③ 评估 `G:\高清中国地图\` 能否用于修正海域线 / 水系边界（结论：不能直接使用，详见 `docs/gmap-source-assessment-2026-12-22.md`）。全量回归 21 探针 + 13 数据门禁全绿。

## 0. 接力 prompt（新开会话直接复制）

```text
请先完整阅读以下四份文档（均为完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n21-home-button-deploy.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/gmap-source-assessment-2026-12-22.md`，充分掌握项目背景、当前进度与下一阶段计划后，按 handoff §6 的建议推进下一层；未经授权不得 commit / push / 部署，提交范围与约束以 handoff 为准。
```

## 1. N21：顶栏「上海周边」→「全国」

- **需求**：顶栏的「上海周边」按钮去除，改为「全国」，点击跳转全国地图界面。
- **根因**：模板 `shared/index_template.html` 的 `#viewSH` 按钮文案取 `{{VIEW_CITY_LABEL}}`（来自 `regions/cn/region.json` 的 `viewCity.label`，原值「上海周边」）；`shared/app.js` 的 `#viewSH` 点击在 `NATIONAL` 下写死 `applyView('sh', {})`。
- **改动**：
  - `shared/index_template.html`：`#viewSH` 增加 `title="{{VIEW_CITY_TITLE}}"`；DOM id 保留 `viewSH`（单省探针 `build_hn/probe_hn.mjs` 仍按该 id 点击）。
  - `shared/build.py` `render_template()`：`mode=="national"` 时 `VIEW_CITY_LABEL="全国"`、`VIEW_CITY_TITLE="跳转到全国地图界面（全国总览视角 + 全国省级行政区遮罩）"`；单省模式保持 `viewCity.label` 与「回到 X 全景（相机飞回默认取景）」。
  - `shared/app.js` `bindUI()`：`#viewSH` 点击在 `NATIONAL` 下改为 `applyView('all', {})`（相机补间 1.1s → 全国默认取景 `lon 104.299 / lat 31.9513 / dist 5304`，遮罩切到全国省级并集、概览态隐藏公路/水系/山系/铁路标签与路网）；单省模式逻辑不变。
  - `regions/cn/region.json` 与 `build_cn/make_cn_assets.py`：`viewCity.label` 同步改为「全国」（防止 `gen_views` 重跑漂移）。
- **效果**：全国图顶栏依次为「缩放 1× · 全景 · 全国 · ⤒ 恢复视角 · 🛣 公路网 · 地图/卫星…」；在任意区域/省份视图点「全国」→ 切到 `all`（`#/region=all`、下拉=全国、`overview=true`、可见 7,797 站）；全国总览再点「全国」保持 `all`；「全景」按钮语义仍为 N20 的「回到当前视图全景」。
- **门禁**：新增 `reports/n21_probe.mjs` **10/10 PASS**（按钮文案/无「上海周边」/title/河南点全国→all/相机收敛/7797/默认隐藏图层/总览再点保持/console 0；截图 `reports/n21_topbar_all.png`）；`reports/check_n20.py` 的「app.js 全景按钮不写死 all」断言改为只看 `viewAll` 处理块（`viewSH` 现在合法使用 `applyView('all')`），`check_n20` 45/45 复跑通过；单省构建冒烟 `python shared/build.py sh --out build/logs/gmap/sh_test.html` 输出按钮「上海市区」title「回到上海市区全景（相机飞回默认取景）」。

## 2. G:\高清中国地图\ 评估（摘要）

完整报告见 `docs/gmap-source-assessment-2026-12-22.md`（含逐文件页框/矢量指令/图层/元数据表与预览核对）。核心结论：

- **矢量地图（19 个 .ai / 4 个 .pdf / 37 个 .eps / 10 个 .cdr）全部是印刷/设计美术稿**：pypdf 检查无 CRS / 投影 / 经纬度 / XMP 地理字段，坐标是页面 pt；图层名是设计分层（「图层 1/2」「地域色块 / 河流+湖泊 / 地名 / 图例」），不是 GIS 要素类；多为「素材模板 / 会员版 / 伊影文化」商业稿，无开放许可、无审图号。400 万政区 PDF 画面完整（省界、经纬网、河湖、南海诸岛插图、九段线）但为单层扁平稿（仅 `/MC0`，533,861 条路径指令、0 文字），需自行拟合圆锥投影并猜图层，不可靠。
- **GeoTIFF（5 个）**：BIGEMAP 下载的 z8–z9 瓦片拼接（EPSG:3857 / EPSG:3395，305–611 m/px，含烘焙路网与注记），不是可拆分的矢量边界数据，版权归属不明。
- **唯一有审图号的**是 `5/中国地图1比6000万 有邻国.tif`（审图号 GS(2016)1593号，国家测绘地理信息局监制），1451×1772 px 栅格，只能作南海诸岛 / 九段线表现口径的视觉参考。
- **当前地图问题的真实根因**（不是 G 盘文件能修的）：① `atlas_clean.jpg` 来自 OpenFreeMap MVT **z6**（3072×2304，约 0.022°/px ≈ 2.2 km/px），放大后湖河块状；② 全国图没有 `sea.png` 海域场（`__SEA` 未注入）⇒ 海洋与内陆湖河都走 `alpha=0` 显示成画布背景色「破洞」；③ bbox 纬度下限 18°N，南海诸岛与九段线在取景之外。
- **下一层建议**：用本地已有 `build_cn/cache/mvt9`（7,654 块，234 MB，OpenFreeMap/OSM ODbL）重建 z9 水系 + 按 `class=ocean` 生成 `sea.png`（单省版同款机制），再按标准地图口径处理南海诸岛/九段线。

## 3. 验收证据（2026-12-22，干净全量回归）

- **数据门禁 13/13 全绿**（日志 `build/logs/final_n21/check_*.log`，汇总 `build/logs/final_n21/gates.txt`，全部 EXIT=0）：`check_n7_roads` 5/5、`check_n8_roads` 5/5、`check_n9_roads` PASS、`check_n10_roads` PASS、`check_n11_rail` PASS、`check_n12_road_labels` ALL PASS、`check_n13_rail_hsr` ALL PASS、`check_n14_rail_labels` 19/19、`check_n15_dense` 17/17、`check_n17_detail` 31/31、`check_n18_tw_detail` 25/25、`check_n19_hkmo_roads` 40/40、`check_n20` 45/45。
- **浏览器探针 21/21 全绿**（日志 `build/logs/final_n21/*.log`，汇总 `build/logs/final_n21/summary.txt`，全部 EXIT=0，顺序跑约 14 分钟）：
  `n0_probe` 31/31、`n1_regress` 20/20、`n1_probe` 29/29、`n2_probe` 33/33、`n3_probe` 40/40、`n4_probe` 22/22、`n6_probe` 28/28、`n7_probe` 32/32、`n8_probe` 12/12、`n9_probe` 14/14、`n10_probe` 18/18、`n11_probe` 12/12、`n12_probe` 9/9、`n13_probe` 9/9、`n14_probe` 9/9、`n16_probe` 9/9、`n17_probe` 11/11、`n18_probe` 12/12、`n19_probe` 16/16、`n20_probe` 29/29、**`n21_probe` 10/10（ready 6,949 ms，console error 0）**。
- **产物体积**：`dist/cn/index.html` 882,443 B（0.88 MB，较 N20 +308 B：按钮 title token）；`dist/cn/data/` 13 文件合计 22,829,030 B（约 22.83 MB，分片内容逐字节不变）；首屏 8 脚本合计 9,786,874 B；最大单层 `roads_low.js` 6.81 MB。
- **单省回归**：`n1_regress` 20/20（`sh` 2,578 站 / `henan` 245 站、旧深链、console 0）；未覆盖 `dist/sh`、`dist/henan`。

## 4. 提交白名单（本轮已提交；N18–N21 合并一次提交）

**新增（`A`）**：
- `build_cn/make_cn_hkmo_roads.py`（8,617 B，`67ed4240`）
- `build_cn/make_cn_hk_trails.py`（9,663 B，`ed230414`）
- `build_cn/make_cn_hkmo_rankings.py`（20,065 B，`a4b11f7d`）
- `build_cn/merge_hkmo_rankings.py`（4,898 B，`ae6371fc`）
- `regions/cn/assets/tw_detail.json`（512,897 B，`2d062d73`）
- `regions/cn/assets/roads_hkmo.json`（1,534,712 B，`e98af85f`）
- `regions/cn/assets/hk_trails.json`（22,857 B，`08a4e47d`）
- `regions/cn/assets/hkmo_rankings.json`（21,814 B，`f1b2a508`）
- `dist/cn/data/roads_hkmo.js`（1,534,735 B，`88028ba4`）
- `dist/cn/data/trails.js`（22,876 B，`52da28c5`）
- `docs/handoff-2026-12-22-n18-n19-tw-detail-hkmo-roads.md`
- `docs/handoff-2026-12-22-n20-region-pano-sh-rankings-maclehose.md`
- `docs/handoff-2026-12-22-n21-home-button-deploy.md`（本文件）
- `docs/gmap-source-assessment-2026-12-22.md`

**修改（`M`）**：
- `shared/app.js`（211,347 B，`433d4231`；N18–N20 + N21 `viewSH→applyView('all')`）
- `shared/build.py`（25,101 B，`e034b8a8`；N18–N20 + N21 `VIEW_CITY_LABEL/VIEW_CITY_TITLE`）
- `shared/app.css`（22,468 B，`ef690d18`）
- `shared/index_template.html`（8,875 B，`4fe7e6ab`）
- `build_cn/fetch_hkmo_detail_tiles.py`（4,156 B，`05dc4580`）
- `build_cn/make_cn_hk_detail.py`（6,682 B，`c706b154`）
- `build_cn/make_cn_assets.py`（36,133 B，`b974cad5`；N20 provCities/about + N21 viewCity.label）
- `regions/cn/region.json`（8,090 B，`8f2a849b`；about N14–N20 + viewCity.label 全国）
- `regions/cn/views.json`（10,532 B，`3c08771d`）
- `regions/cn/spots.json`（5,254,599 B，`75c78893`）
- `regions/cn/assets/hk_detail.json`（201,408 B，`20bc16c1`）
- `regions/cn/assets/mo_detail.json`（68,131 B，`3e42b014`）
- `dist/cn/index.html`（882,443 B，`8ada6770`）
- `dist/cn/data/base.js`（3,680,232 B，`f988c831`）
- `dist/cn/data/spots.js`（5,251,426 B，`c8033196`）
- `docs/plan-national-map-2026-12-20.md`（第 22 条 N21 + §9 现状）
- `docs/naming-convention.md`（N21 顶栏「全国」按钮条目）

**禁止纳入（未入库）**：`reports/**`（含新增 `n21_probe.mjs`、`check_n20.py` 改动、`online_verify.mjs` / `online_cn_check.py` 改动、截图与日志）、`build/logs/**`（含 `final_n21/`、`gmap/`）、`build/verify/**`、`build/smoke/**`、`build_cn/cache/**`、`build_hn/**`、`.workbuddy-ai/`、`regions/cn/assets/railways.json`、`dist/cn/data/` 其余未变动分片。

## 5. 提交 / 推送 / 部署 / 线上验收回执

**提交（N18–N21 合并一次）**
- `git add` 按 §4 白名单显式列出 31 个文件（14 `A` + 17 `M`），`git diff --cached --name-status` 核对无禁止路径（`reports/` `build/logs/` `build/verify/` `build/smoke/` `build_cn/cache/` `build_hn/` `.workbuddy-ai/` `railways.json` 均未暂存）；提交前逐文件复核大小与 sha8，与 §4 表一致。
- commit `56c45c5`（完整 `56c45c55e6ca51ac3893224f406bf2e703a1f7a3`）：`feat(cn): add TW detail, HK/MO detailed roads, region pano, SH scope, HK/MO rankings, MacLehose trail and national topbar button (N18-N21)`；`31 files changed, 2177 insertions(+), 92 deletions(-)`，14 个新文件（4 脚本 + 4 资产 + 2 分片 + 4 文档）。
- 工作区仍有未暂存改动：`build/verify/*`（回归产物，长期未入库）、`build/verify_layers.log`、以及 `reports/**` / `build/logs/**` / `build_hn/**` / `build_cn/cache/**` / `.workbuddy-ai/` 等未跟踪文件，按约定不入库。

**推送**
- `git push origin main` → `66a4728..56c45c5  main -> main`（`https://github.com/kizemo/Flux-3Dtripmap.git`），本地 `main` 与 `origin/main` 同步于 `56c45c5`。

**部署（aiec.fun）**
- `py -3 build/deploy_aiec.py --region cn` → EXIT=0，14/14 文件上传远端 sha256 与本地一致（日志 `build/logs/final_n21/deploy.log`）：
  `cn/index.html` 882,443 B `8ada6770`；`data/base.js` 3,680,232 `f988c831`；`elev.js` 400,477 `2da30cc4`；`rail.js` 666,104 `794b4c33`；`railabels.js` 19,753 `830cd5e8`；`ranges.js` 19,126 `d64d3076`；`region.js` 350,690 `0dfc8dad`；`roadlabels.js` 49,525 `7725d278`；`roads.js` 4,003,822 `723819fc`；`roads_hkmo.js` 1,534,735 `88028ba4`；`roads_low.js` 6,814,619 `280d1091`；`spots.js` 5,251,426 `c8033196`；`trails.js` 22,876 `52da28c5`；`waterlabels.js` 15,645 `31a210e3`。
- 远端落盘 `/var/www/wordpress/tripmap/cn/`；可访问地址：全国图 `https://www.aiec.fun/tripmap/cn/index.html`、目录页 `https://www.aiec.fun/tripmap/`、本地发布件 `F:/soft/00selfmade/Flux_3Dtripmap/dist/cn/index.html`。

**线上验收**
- `py -3 -u reports/online_cn_check.py` → EXIT=0，**SAME 14/14**（日志 `build/logs/final_n21/online_cn_check.log`）：13 个 data 分片线上与本地产物**逐字节一致**；`index.html` 线上比本地多 472 B，经逐行比对确认为宿主层注入（WordPress/Jetpack 在 `<head>` 后插入 `EditURI` link 105 B；Cloudflare Web Analytics 在 `</body>` 前插入 `beacon.min.js` module 脚本 367 B 且额外追加一个 `\n`），剥除两段注入后与本地**逐字节一致**；壳内标记 `全国地图界面` / `__TRAILS_URL` / `__ROADS_HKMO_URL` / `__HKMO_RANKINGS` / `__TRAILS_META` / `id="viewSH"` 全 True；懒加载 URL 均带 `?v=`（`roads.js?v=af59318d`、`roads_low.js?v=4805a35d`、`roads_hkmo.js?v=7190b850`、`rail.js?v=8c74c53e`、`trails.js?v=3ccd8377`）。
- `node reports/online_verify.mjs` → EXIT=0，**39/39 PASS**（ready 16,596 ms，日志 `build/logs/final_n21/online_verify.log`）：含 N18–N21 全部断言——三区 `__DETAILS`、香港 detail 1024×727、香港 hkmo 6 网格 / 189,374 三角面、hk-must 16 站 ↔ 放大 78 站 ↔ 缩回 16 站、麦理浩径 1 路线 2,130 三角面 + `hk-217` 高亮 10 段、上海周边 2,872 站（江西仅上饶 53）、上海周边点「全景」留 `sh`、**顶栏按钮=全国（无「上海周边」）+ title 正确**、**河南点「全国」→ `all` / `#/region=all` / 相机 `lon 104.299, lat 31.9513, dist 5304` / 可见 7,797 站**、console error 0。

**收尾提交**：§5 回填单独一次 docs 提交（仅 `docs/handoff-2026-12-22-n21-home-button-deploy.md`），推送 `origin main`，见本节顶部 commit 之后的下一条 `docs(n18-n21)` 提交。

## 6. 下一棒建议

1. **高清水系 + 海域场（推荐，零新增联网）**：用本地 `build_cn/cache/mvt9`（7,654 块）重建 z9 级 `water`/`waterway`，按 `class=ocean` 生成 `regions/cn/assets/sea.png`（R=海域闸门 / G=海→内陆渐变，复用单省版 `uSea` 着色器逻辑），解决放大后湖河块状与「湖河=破洞」问题；需新增资产生成脚本、`build.py` 注入、`app.js` 着色器/探针适配。
2. **南海诸岛 / 九段线**：按自然资源部标准地图服务（带审图号）口径增加插图面板或扩展 bbox（lat_min 18°N → 约 3.5°N）；会改动所有视图取景与多个门禁，需单独一层。
3. **目录页登记 `cn`**：`dist/index.html` / `dist/regions.json` 仍未登记全国图（需用户授权后改 `regions/catalog.json` 并重跑 `shared/build_index.py`）。
4. **港澳路名标注**（z14 `transportation_name`）、**台湾详细矢量路网**（当前台湾仍只有全国 z6/z7/z9 概览路网）、**港澳榜单扩充**、**真机 GPU 帧率复测**（N18–N21 新增台湾 2048×2845 纹理、港澳 189,374 三角面路网、麦理浩径 2,130 三角面，未在有头 GPU 上复测）。
5. **不要在回归期间重建 `dist`**：探针读 `dist/cn/index.html`。

## 7. 本轮踩坑

- **`check_n20.py` 源码断言过宽**：原断言「`if (NATIONAL) { applyView('all', {}); return; }` 不在 app.js 中」用于防止 `viewAll` 写死回全国；N21 的 `viewSH` 合法使用同一行导致误报，已改为只检查 `viewAll` 处理块（`viewAll` → `viewSH` 之间）。
- **G 盘矢量 PDF 预览**：本机无 PyMuPDF/Ghostscript，`pip install pymupdf` 超时；改用 `pypdf` 读内容流 + 自写 PIL 光栅器（`build/logs/gmap/render_pdf_vec.py`）出预览；CorelDRAW 导出的 `.pdf/.ai` 使用了 CMYK/`sc` 色彩空间，预览不完整但足以判性质。中文路径下 `cv2.imread` 失败，需 `np.fromfile + cv2.imdecode`；超大 TIFF（>2 亿像素）解码易 OOM。
- **单省探针依赖 `#viewSH` id**：`build_hn/probe_hn.mjs` 直接 `getElementById('viewSH').click()`，所以只改文案与 NATIONAL 分支行为，不改 id。
- **线上 `index.html` 必然比本地多 ~472 B**：WordPress/Jetpack 注入 `EditURI` link（105 B）+ Cloudflare Web Analytics 注入 `beacon.min.js` module 脚本（367 B，含尾部 `\n`），仅浏览器 UA 触发（curl 只拿到 Jetpack 那段）。旧版 `online_cn_check.py` 直接逐字节比 index.html 会假红；现已改为剥除两段已知注入后比较，并打印注入片段留档。
- **aiec.fun 大文件分片读取偶发 30 s 超时**：旧脚本单次 `urlopen(timeout=30)` 无重试，`data/elev.js` 等会 `TimeoutError: read operation timed out`；现脚本改为 `timeout=120` + 最多 4 次退避重试 + `Accept-Encoding: identity` + `py -3 -u` 无缓冲输出。
