# Handoff · 2026-12-22 · N23 全国总览完整居中 / 等级渐进显示 / 提交·推送·部署

> 自包含交接文档。本轮完成：① 修正全国地图初始/全景取景，使陆地边界完整落在 UI 可见区并居中；② 省级视图恢复「全景只显 5A、推近逐级放出全部景区标签」的渐进规则，港澳台无评级不受约束；③ 全量回归后按白名单 commit / push / 部署 aiec.fun 并线上验收。

## 0. 接力 prompt（仅当需要新开会话时复制）

```text
请先完整阅读以下四份文档（均为完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-22-n23-framing-and-deploy.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/gmap-source-assessment-2026-12-22.md`，充分掌握项目背景、当前进度与下一阶段计划后，按 handoff §6 的建议推进下一层；未经授权不得 commit / push / 部署，提交范围与约束以 handoff 为准。
```

## 1. 全国总览：从「裁切」到「完整居中」

- **根因**：N22 把图幅 bbox 南延到赤道后，`all` 视图仍沿用旧口径 —— 用「大陆 + 南海诸岛」并集按宽度拟合（`width_only=True`），且假定整块 1600×950 画布都可见。实测旧相机 `lon 104.299 / lat 31.9513 / dist 5304` 下：陆地边界投影 `x[47,1540] × y[-246,870]`，**最北端在屏幕上方 246px 之外**；西侧又被 326px 景点栏 + 图层栏遮挡。
- **方案**（`build_cn/make_cn_assets.py::gen_views`）：
  - 新增 UI 可见区常量 `VIEW_W/H=1600/950`、`UI_PAD_L/R/T/B=330/16/56/64`，拟合区域 `x[330,1584] × y[56,886]`。
  - 取 `lat≥17.5°` 的省级外环（`ALL_LAND_MIN_LAT`）作为主图 fit 边界，南海诸岛与九段线继续由右下角插图完整呈现（否则大陆会被压到约 57% 宽、上下留白过大）。
  - 距离取宽/高两项较大者 ×1.06，向上取整到 50 km；视点西移补偿左侧 UI（`dx=157px`），纵向用实测 `ALL_LAT_ADJ=-0.7312` 平衡上下留白。
  - 终值 `all.view = {lon:95.1925, lat:37.21, dist:7400, pitch:π/2}`；`region.json` 的 `panoDist` / `viewCity` 同步（N21 顶栏「全国」按钮读该值）。
- **实测**（`n23_probe`，无头 Edge 1600×950）：陆地块 `x[421.6,1487.7] × y[69.1,848.7]`，完整落在可见区内；中心 `(955,459)` 对可见区中心 `(957,471)` 偏差 12 px。海南 `y≈830`，未碰底部导览条；台湾、黑龙江、新疆均完整可见。截图 `reports/n23_all.png`。

## 2. 等级渐进显示：全景只 5A，推近逐级放出

- **问题**：全国配置 `regions/cn/region.json` 的 `lvGate=[1e9,1e9,3600,3600,3600,900]` 让 4A/3A/2A/1A 在全景就全部露出，`nameGate[0..1]=1200` 又让 5A/4A 名称同时显示，河南 / 上海周边全景标签过密（上海周边全景 65 个 5A + 大量 4A/3A 名称）。
- **方案**（`shared/app.js`）：
  - 新增 `LV_FRAC=[Infinity,0.78,0.58,0.42,0.30,0.20]` 与 `LV_UNRATED_VIEWS=['xianggang','aomen','taiwan']`。
  - `applyView()` 在写入 `state.viewDist` 后按视图默认距离计算 `state.gateNow / state.nameGateNow`；港澳台闸门全为 `Infinity`，无评级景点全景即全部可见；全国总览态不画图钉，退化为配置值。
  - `tick()` 用 `state.gateNow / nameGateNow` 替换原来的 `CFG.lvGate / nameGate`，放出的景点同时显示名称。单省模式（`sh`/`henan` 独立产物）仍用 `CFG` 静态闸门，行为不变。
  - 新增探针接口 `__app.pinVis()`（当前可见图钉及名称显示状态）与 `__app.gate()`（当前闸门与 `viewDist`）。
- **实测**：河南全景 17 个图钉全部 5A（14 个名称显示）；上海周边全景 65 个全部 5A。推到 75% 放出 4A（河南 187 / 上海 519）、55% 放出 3A（167 / 734）；2A/1A/未评级闸门按 0.42/0.30/0.20 递减，最终全部可显示。港澳全景 13 个、澳门 7 个、台湾 27 个无评级景点全部可见。

## 3. 验收（2026-12-22，干净全量回归）

- **新增** `reports/n23_probe.mjs` **17/17 PASS**（ready ≈6.6 s）：全国相机终值、陆地块完整性与居中、两省全景只 5A、逐级放出、港澳台豁免、console error 0；截图 `reports/n23_{all,henan_pano,sh_pano}.png`。
- **数据门禁 13/13**：`check_n7/n8/n9/n10/n11/n12/n13/n14/n15/n17/n18/n19/n20` 全 PASS（日志 `reports/_n23_regress/`）。
- **浏览器探针 23/23 全绿**：`n0` 31/31、`n1` 29/29、`n1_regress` 20/20、`n2` 33/33、`n3` 40/40、`n4` 22/22、`n6` 28/28、`n7` 32/32、`n8` 12/12、`n9` 14/14、`n10` 18/18、`n11` 12/12、`n12` 9/9、`n13` 9/9、`n14` 9/9、`n16` 9/9、`n17` 10/10、`n18` 11/11、`n19` 16/16、`n20` 29/29、`n21` 10/10、`n22` 40/40、`n23` 17/17。
- **线上验收（部署前）**：`online_verify` 39/39（读线上旧壳，动态相机口径仍自洽）。部署后回执见 §5。

## 4. 本轮改动文件

- `build_cn/make_cn_assets.py`（UI-aware 全国拟合；`views.json` / `region.json` 重生成）
- `shared/app.js`（动态等级闸门 + `pinVis` / `gate` 探针接口）
- `regions/cn/views.json`、`regions/cn/region.json`
- `dist/cn/index.html`、`dist/cn/data/region.js`
- `reports/n23_probe.mjs`（新增）、`docs/plan-national-map-2026-12-20.md`、`docs/naming-convention.md`、本文件、`.workbuddy-ai/memory/2026-12-22.md`
- 不入库：`reports/_n23_regress/**`、`build/logs/**`、截图、`build_cn/cache/**`

## 5. 提交 / 推送 / 部署 / 线上验收回执

- **提交**：`71b8be1` — `feat(cn): add high-res water/sea field, South China Sea features, fix HK boundary, national framing and progressive spot labels (N22-N23)`，93 文件（+2034 / −96）。按白名单显式 `git add`，未纳入 `reports/**`、`build/logs/**`、`build/verify/**`、`build/smoke/**`、`build_cn/cache/**`、`build_hn/**`、`.workbuddy-ai/`。
- **推送**：`git push origin main` → `b7bf56c..71b8be1  main -> main`（`https://github.com/kizemo/Flux-3Dtripmap.git`）。
- **部署**：`py -3 build/deploy_aiec.py --region cn`。首页 + **45 个 data 文件**（含 `extra.js` 与 31 个 `vdetail_*.js`）全部上传至 `/var/www/wordpress/tripmap/cn/`，逐文件 sha256 远端一致（例：`index.html` 936598 B / `646b6542…`，`region.js` 430776 B / `dd1fa0a9…`）。
- **线上资源门禁**：`py -3 -u reports/online_cn_check.py` → `SAME 14/14`（原始字节一致 13/14；`index.html` 线上多 472 B 为宿主注入 Jetpack EditURI + Cloudflare Beacon，属平台行为）；脚本版本参数与 N21 壳标记齐全。
- **线上浏览器验收**：`node reports/online_verify.mjs` → **39/39 PASS**，`__READY` 17306 ms、console error 0，含顶栏「全国」、河南→全国相机 `95.1925 / 37.21 / 7400`、香港/上海/麦理浩径/榜单等既有功能。
  - 过程中修正一处**探针口径**：香港 detail 纹理断言由旧 1024×727 改为 N22 细化后的 1024×798（`reports/online_verify.mjs`，不入库）。一次重跑出现 83.9 s 首屏耗时离群值，随后复跑回到 17.3 s，判定为线上网络抖动。
- **线上专项复核**：`TARGET_URL=https://www.aiec.fun/tripmap/cn/index.html node reports/n22_probe.mjs` → **40/40 PASS**（海域场、港澳台边界、31 省 detail/遮罩、南海数据/绘制/插图/点击）；同法 `n23_probe.mjs` → **17/17 PASS**（全国取景 `x[421.6,1487.7] × y[69.1,848.7]`、中心偏差 12 px；河南/上海全景仅 5A，推近逐级放出；港澳台全显）。两探针均新增 `TARGET_URL` 环境变量支持（探针不入库）。
- **地址**：线上 `https://www.aiec.fun/tripmap/cn/index.html`；本地 `F:/soft/00selfmade/Flux_3Dtripmap/dist/cn/index.html`。
- 本回执回填后单独提交文档修订并推送（不触发重新部署，页面内容未变）。

### N24 同步上线回执（2026-12-22 21:30）
- 代码提交 `e3b3dca`（10 文件）+ 文档修订 `574f415`，已推送 `main`。
- 部署 `py -3 build/deploy_aiec.py --region cn`：首页 + **46 个 data 文件**（新增 `vdetail_shanghai.js`）远端 sha256 全部一致。
- 线上验收：`online_cn_check` SAME 14/14、`online_verify` 39/39（ready 19.9s）、`n24_probe` 16/16、`n23_probe` 17/17、`n22_probe` 40/40（首次网络抖动 ready 70s 导致 detail 分片未就绪，复跑 16.4s 全绿）。
- 线上地址不变：<https://www.aiec.fun/tripmap/cn/index.html>。

## 6. 下一棒建议

1. 真机 GPU 帧率复测（N22+N23 新增 31 张 detail 纹理、1536² 海域纹理、2D 九段线描边、动态闸门逐帧判定）。
2. 目录页登记 `cn`（需改 `regions/catalog.json` + 重跑 `shared/build_index.py`）。
3. 港澳路名标注（z14 `transportation_name`）、台湾详细矢量路网。
4. 若希望南海诸岛也在主图完整呈现（而非插图），可在 `all` 视图增加「陆地块 / 全领土」切换按钮，分别用本轮 fit 与全 bbox fit 两套相机。

## 7. 踩坑

- 无头 Edge 下上海周边视图单帧较慢，`pinVis` 断言需等 ≥1.2 s，否则读到上一级闸门的旧状态（非功能 bug）。
- `Infinity` 经 Playwright 序列化为 `null`，探针判据用 `!Number.isFinite(x)` 而非 `x===null`。
- 全国 fit 只取 `lat≥17.5°` 陆地；南海诸岛由插图承载，若改回全 bbox 会让大陆缩到约 57%。
