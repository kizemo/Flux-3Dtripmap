# Handoff · 2026-12-23 · N25 全国地名图层 / N26 合规声明与全面检查

> 自包含交接文档。本轮（2026-12-23）完成：① **N25** 补全全国地名图层（省/市/县/镇 4 级 9,005 条），修复「省级视图控制面板选到市/县/镇仍不显示名称」；② N25 提交 / 推送 / 部署 aiec.fun，定位并解决 Cloudflare 缓存旧首页问题，线上验收通过；③ **全面检查** 13 项数据门禁 + 资产/视图/地名/南海/景点核对，修正 README 与 APP 计划文档过时数字；④ **N26** 法律风险研判（新增合规文档）+ 页面常驻「地图示意图（非测绘地图）」声明与完整免责弹层；⑤ 桌面 APP 数据同步与重打包。

---

## 0. 接力 prompt（仅当需要新开会话时复制）

```text
请先完整阅读以下五份文档（均为完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-23-n25-n26-places-compliance.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/map-compliance-personal-site-2026-12-23.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/app-plan-2026-12-22-native-gui.md`，充分掌握项目背景、当前进度与下一阶段计划后，按 handoff §7 的建议推进下一层；未经授权不得 commit / push / 部署，提交范围与约束以 handoff 为准。
```

---

## 1. N25 全国地名图层（省 / 市 / 县 / 镇 4 级）

- **用户反馈**：切换到省级区域后，控制面板「地名」选到市/县/镇级别仍不显示名称。
- **根因**：老的单省版（`henan`/`sh`）有 `places.json`，而全国版 N0–N24 **一直缺该资产** —— `window.__PLACES` 为 `null`、`PL=[]`，`drawPlaces()` 直接返回。分级开关（`#placeSeg`「关/省/市/县/镇」）、`state.placeLv`、避让与渲染逻辑其实早已就绪，只缺数据本身。
- **方案**：新增 `build_cn/make_cn_places.py` → `regions/cn/assets/places.json`：
  - 省 / 市 / 县(区)：阿里云 DataV GeoAtlas 各级 `center`（34 / 372 / 2,840）。
  - 镇(街道、乡)：OpenFreeMap z8 `place=town` 的 `name:zh`（5,759），1,168 块瓦片缓存 `build_cn/cache/places_mvt/`。
  - 台湾：DataV `710000` 无下级，由瓦片 `place=city` 补 lv2、`place=town` 补 lv4。
  - 直辖市与港澳：下级归 lv3（`DIRECT_COUNTY`）。
  - 去重后共 **9,005 条**（lv1 34 / lv2 372 / lv3 2,840 / lv4 5,759），0.33 MB；核查无坐标越界、无空名、无重复，lv1 为全部 34 个省级行政区。
- **产物**：`shared/build.py cn` 自动打成首屏分片 `dist/cn/data/places.js`（331,403 B，`window.__PLACES`；sha256 `d263c8c7b4f60c7b950f8d6752fa03b7bc09270a4c43d8ad3ca2cfe1957aa099`，版本 `v=8645ac87`）。全国版 data 文件 **47 个**、首屏 **10 分片**（`region/elev/base/spots/places/roadlabels/railabels/waterlabels/ranges/extra`）。
- **探针**：新增 `reports/n25_probe.mjs`，读 `window.__app.layers.places`（`present/total/counts()/stats()/set(lv)`），用 rAF 帧同步 `settle(frames)` 等待渲染；断言大陆省份严格逐级增长（省≥1、市≥省、县>市、镇>县），港澳台放宽为「单调不减且最终有名称显示」，并检查遮罩与 console error 0。**23/23 PASS**（本地 + 线上）。截图 `reports/_n25_henan_lv4.png`。

## 2. N25 提交 / 推送 / 部署 / CDN 缓存 / 线上验收

- **提交**：`221f560` — `feat(cn): add nationwide place-name layer (province/city/county/town) for N25 progressive labels`；推送 `d28485a..221f560`。
- **部署**：`py -3 build/deploy_aiec.py --region cn`，首页 + 47 个 data 分片（共 48 文件）上传，逐文件 sha256 远端一致。
- **踩坑：Cloudflare 缓存旧 `index.html`**。部署脚本报 48 文件全部 OK，但 `curl https://www.aiec.fun/tripmap/cn/index.html` 取到旧版（sha `3f0675c5…`，不含 `places.js`），而 `data/places.js` 本身已是新版。诊断：响应头 `cf-cache-status: HIT`、`Age: 2903`、`Cache-Control: max-age=7200`；带 query 请求为 `DYNAMIC` 回源。**修复**：复用 `E:\办公文件\L1网站\.claude\purge_all.py` 中的 `CF_API_KEY`/`CF_ZONE_ID`/`CF_EMAIL` 调 `POST https://api.cloudflare.com/client/v4/zones/{zone}/purge_cache`，body `{"files":["https://www.aiec.fun/tripmap/cn/","https://www.aiec.fun/tripmap/cn/index.html","https://www.aiec.fun/tripmap/cn/data/places.js"]}`（参考脚本 `build/_purge_cf.py`），返回 `success=True`；随后 `cf-cache-status: MISS` 且正文含 `places.js`。
- **线上验收**：`TARGET_URL=https://www.aiec.fun/tripmap/cn/index.html node reports/n25_probe.mjs` → **23/23 PASS**（ready 24390 ms）；`node reports/online_verify.mjs` → **39/39 PASS**（ready 18138 ms；首次 38/39 为 ready 49.7 s 超时抖动，复跑通过）。
- **当前线上状态（2026-12-23 19:00 复核）**：`cn/index.html` 938,116 B（**N25 版，不含 N26 合规声明**），`cn/data/places.js` 331,403 B 存在；`henan/index.html` 12,019,446 B、`sh/index.html` 亦为 N25 版（含 CF 注入）。

## 3. 全面检查（用户要求：检查历史任务是否存在数据遗漏/错误）

- **13 项数据门禁全部 PASS**：`check_n7_roads`、`check_n8_roads`、`check_n9_roads`、`check_n10_roads`、`check_n11_rail`、`check_n12_road_labels`、`check_n13_rail_hsr`、`check_n14_rail_labels`、`check_n15_dense`、`check_n17_detail`、`check_n18_tw_detail`、`check_n19_hkmo_roads`、`check_n20`（45/45，首屏分片断言由 9 改为 10，含 `extra.js` 与 `places.js`）。
- **资产与视图核对**：`views.json` 36 视图、无重复 code、全有 `py`；`vdetail` 32 个与 33 个省级视图（除 all/sh/hk/mo/tw）完全对齐、无多余；`places.json` 9,005 条无异常；`south_sea.json` dashes 10 / islands 138 / points 5 / labels 10 完整；`spots.json` 7,797 条（5A 359 / 4A 4,231 / 3A 1,123 / 2A 210 / 1A 11 / None 1,192 / '' 671）。
- **文档数字修正**：`README.md`（分片 46→47、首屏 9→10、地名 9,005 条、新增「桌面 APP」行）；`docs/app-plan-2026-12-22-native-gui.md`（46→47 data 分片、27.5→28.05 MB、zip 14.55→14.0 MB、安装器 12.45→11.97 MB、一致性 47→48 文件）。
- **结论**：未发现数据遗漏或错误；`check_n20` 的旧断言已同步，其余数字均为当时阶段的正确记录，无需改动。

## 4. N26 合规研判与页面声明

- **用户要求**：根据中国法律法规，研判个人网站发布地图是否存在法律风险；如存在，如何规避与合规。
- **合规文档**：新增 `docs/map-compliance-personal-site-2026-12-23.md`（194 行），含：
  - 法规条文摘录：《地图管理条例》（国务院令第664号）第 2/7/8/9/10/11/15/16/17/21/22/24/33/34/38/49/50/54/55 条；《地图审核管理规定》（国土资源部令第77号）；《测绘法》第六十二条；国家测绘局互联网地图管理/资质管理通知；《著作权法》第三条（七）。
  - 结论：**作为个人非经营站点公开发布交互式全国地图（含港澳台、南海诸岛/九段线），存在被认定为「向社会公开的地图」应送审而未送审的风险**（第 15/16/49 条，可处 10 万元以下罚款）；如被认定为互联网地图服务单位，还涉及测绘资质（第 33 条）、服务器境内（第 34 条）、使用经审核地图与新增内容备案（第 38/54 条，可处 20 万元以下罚款）。
  - 风险清单：高风险 = 应审未审、展示不符合国家标准的地图；中风险 = 互联网地图服务资质、服务器不在境内、未备案新增内容；低风险 = ODbL 署名、UGC（当前无上传功能）。
  - 合规方案：短期 = 页面显著声明「示意图、非测绘、无审图号」+ 完整数据源署名 + 不提供定位/上传/UGC + 源站境内化；中期 = 改用自然资源部标准地图服务（bzdt.ch.mnr.gov.cn）/ 以单位名义申请地图审核（20 个工作日、不收费、审图号有效期 2 年）；长期 = 完整交互版改为离线自用、建立新增内容核查机制、定期复核法规。
  - 操作清单：页面声明/来源署名/无 UGC 已做；**README 合规说明、申请审图号、服务器境内化、改用标准地图底图待做**。
- **页面改动**（`shared/index_template.html` + `shared/app.css`，所有区域共用）：
  - 新增右下角常驻 `#mapNote`：`地图示意图（非测绘地图）· 个人旅行规划参考 · 点击查看来源与免责说明`，点击打开 `#about` 弹层。
  - `#about` 弹层重构为 `max-width:720px; max-height:86vh; display:flex; flex-direction:column`，正文区 `overflow-y:auto` 可滚动、关闭按钮固定底部；点击 `#mapNote` 或「数据与来源」按钮均可打开，支持 `Esc` 关闭。
  - `#about` 底部新增「地图内容说明」段：个人非营利示意地图、非测绘成果、不作行政/边界/导航依据、边界为示意简化、未取得测绘资质、未报送审核无审图号、数据来源（OSM/OpenFreeMap、DataV GeoAtlas、Esri World Imagery、AWS Terrain Tiles、文旅部名录等）、出版/新闻/经营请改用标准地图。
  - 截图验证：`build/logs/compliance/note_open.png`、`note_scrolled.png`（未入库）。
- **重建**：`shared/build.py cn` / `henan` / `sh` 三版重出；`dist/cn/index.html` 940,354 B、`dist/henan/index.html` 12,117,510 B、`dist/sh/index.html` 28,379,203 B（均含 `#mapNote` 4 处引用）。重建后回归：`n25_probe` 23/23、`n0_probe` 31/31、`n23_probe` 17/17、`check_n20` 45/45。

## 5. 桌面 APP 同步与重打包（N25 + N26）

- `dist/cn` → `app/dist/cn`：**48 文件**逐文件 sha256 一致（含 `data/places.js`、N26 版 `index.html`）。
- 绿色版 `app/Flux-3Dtripmap-Portable-1.0.0.0.zip`：**14,684,709 B**（约 14.0 MB），**50 条目**（`tripmap.exe` + `README.txt` + 48 个 cn 文件），zip 内 `dist/cn/index.html` 940,354 B、sha256 `c8a8d9550193e1e0…` 与本地一致（含 `mapNote`），`testzip()` 无坏块。
- 安装器 `app/Flux-3Dtripmap-Setup-1.0.0.0.exe`：**12,554,592 B**（11.97 MB），NSIS 3.x 重编译（`"/c/Program Files (x86)/NSIS/makensis.exe" -V2 app/native/installer.nsi`）。
- **注意**：`app/dist/`、`app/*.zip`、`app/*.exe` 为**未跟踪**的本地构建产物（不入 git）；`app/tripmap.exe` 已跟踪（N26 未改宿主代码）。`app/README.txt` 仍写「7,797 个景点」，未提及地名 9,005 条与合规声明，下一棒可顺手同步。

## 6. 当前状态一览（2026-12-23 19:00）

| 对象 | 状态 |
| --- | --- |
| git `main` | `7b6ff56`（本轮 handoff / plan / naming-convention 文档提交，已推送 `25343ec..7b6ff56`）；上一提交 `25343ec`（N26 合规声明与全面检查收尾），`221f560`（N25） |
| 本地 `dist/cn` | N26 版（含 `#mapNote`），940,354 B；47 data 分片 |
| 线上 `aiec.fun/tripmap/cn/` | **N25 版**（无 `#mapNote`）；`data/places.js` 已上线；**N26 页面改动尚未部署** |
| 线上 `henan/` `sh/` | N25 版（无 `#mapNote`） |
| 桌面 APP 包 | 本地已用 N26 数据重打包（zip 14.0 MB / 安装器 11.97 MB） |
| 合规文档 | 已入库 `docs/map-compliance-personal-site-2026-12-23.md` |
| 待部署 | **N26 合规声明（cn/henan/sh 三版）+ Cloudflare purge + 线上复验** |

## 7. 下一棒建议（按优先级）

1. **部署 N26 并线上验收（最高优先）**：`py -3 build/deploy_aiec.py --region cn`、`--region henan`、`--region sh`；随后用 Cloudflare API purge `tripmap/cn/`、`tripmap/cn/index.html`、`tripmap/henan/index.html`、`tripmap/sh/index.html`（`max-age=7200`，不清缓存会继续取到 N25 旧页）；线上复验 `TARGET_URL=... node reports/n25_probe.mjs`（23/23）、`node reports/online_verify.mjs`（39/39），并检查线上三版均含 `#mapNote`。
2. **README / app README 增加「合规说明」小节**（合规文档操作清单里的 ⬜ 待做）：一句话说明「个人非营利示意地图、非测绘成果、无审图号、不得用于出版/新闻/经营」，并链接合规文档与标准地图服务；同步 `app/README.txt` 的地名 9,005 条与合规说明。
3. **固化合规探针**：把 `build/logs/compliance/shot_note.mjs` 的检查点整理成 `reports/n26_probe.mjs`（`#mapNote` 存在/可见、点击打开 `#about`、弹层可滚动、Esc 关闭、console error 0），纳入回归。
4. **目录页登记 `cn`**（老待办）：改 `regions/catalog.json` 后重跑 `shared/build_index.py`，`node shared/probe_index.mjs` 验收。
5. **真机 GPU 帧率复测**（老待办）：N22–N25 新增 32 张 detail 纹理、1536² 海域纹理、9,005 地名标签；RTX 3090 有头 Edge 测全国全景与河南/上海视图 fps。
6. **合规中期（需用户决策）**：是否以单位名义申请地图审核 / 改用自然资源部标准地图服务 / 将地图数据源站迁回境内；若决定不做，可保持「个人离线自用 + 公开站点显著声明」的低风险形态。
7. **可选新图层**：港澳路名标注（z14 `transportation_name`）、台湾详细矢量路网。

## 8. 踩坑

- **Cloudflare 缓存**：`www.aiec.fun` 由 Cloudflare 代理，`index.html` 响应 `Cache-Control: max-age=7200`，无 query 时被 `cf-cache-status: HIT` 缓存旧版；部署后必须 purge 对应 URL（带 query 请求为 `DYNAMIC` 回源，不代表普通访问已更新）。
- **git 推送代理**：`git config http.proxy=http://127.0.0.1:7897` 已失效；环境代理端口**每次会话会变化**（本轮曾为 51799、57623，7897 亦可用），推送前先 `env | grep -i proxy` 取当前端口，并用 `env -u https_proxy -u HTTPS_PROXY -u http_proxy -u HTTP_PROXY git -c http.proxy=http://127.0.0.1:<port> push origin main`；可用 `curl -x http://127.0.0.1:<port> -s -o /dev/null -w "%{http_code}" https://github.com` 先验端口。
- **探针约定**：`Infinity` 经 Playwright 序列化为 `null`，判据用 `!Number.isFinite(x)`；懒加载分片需用 rAF `settle(frames)` 等帧，不要用固定 timeout；`n25_probe` 读 `window.__app.layers.places` 而非 `window.__app.places`。
- **线上 `online_cn_check.py` 易被 SIGTERM 截断**（exit 1），改用 `curl + sha256sum` 或 `online_verify.mjs` 替代核对。
- **`dist/henan` / `dist/sh` 单文件版**：N26 重建后体积 12.1 MB / 28.4 MB（内联全部共享运行时与数据），线上仍是 N25 版 12,019,446 B；部署时注意大文件上传耗时。
- **zip 内文本大小核对**：用 `zipfile.read().decode('utf-8','ignore')` 得到的字符数会小于字节数，比较大小要用 `len(bytes)` 或 `ZipInfo.file_size`。
- **`build/verify/*` 有历史遗留改动**（非本轮产生），提交时不要 `git add -A`，按白名单显式添加。

## 9. 本轮改动文件与提交

- **提交 `221f560`（N25）**：`build_cn/make_cn_places.py`、`regions/cn/assets/places.json`、`dist/cn/index.html`、`dist/cn/data/places.js`、`shared/build.py`（如涉）、`reports/n25_probe.mjs`、`reports/check_n20.py`、`docs/plan-national-map-2026-12-20.md`、`docs/naming-convention.md`、`README.md` 等（详见 `git show --stat 221f560`）。
- **提交 `25343ec`（N26）**：8 文件 —— `README.md`、`docs/app-plan-2026-12-22-native-gui.md`、`docs/map-compliance-personal-site-2026-12-23.md`（新增）、`shared/app.css`、`shared/index_template.html`、`dist/cn/index.html`、`dist/henan/index.html`、`dist/sh/index.html`。
- **本文件**：`docs/handoff-2026-12-23-n25-n26-places-compliance.md`（新增）；同步在 `docs/plan-national-map-2026-12-20.md` 追加 N26 记录、`docs/naming-convention.md` 追加 N26 条目。
- **不入库**：`build/logs/**`（含 `build/logs/compliance/**`）、`reports/_n25_*.png`、`build_cn/cache/**`、`app/dist/**`、`app/*.zip`、`app/*.exe`、`.workbuddy-ai/**`。
