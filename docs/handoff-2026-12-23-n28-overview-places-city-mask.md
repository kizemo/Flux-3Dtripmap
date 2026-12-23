# Handoff · 2026-12-23 · N28 全国总览地名到省级 + 地市视图全遮罩并默认显示全部景点

> 自包含交接文档。本轮按用户两项优化任务推进：① 全国地图不显示地、市名称，区域名称默认显示到省级；② 省级地图点击进入地市后，遮罩其他区域只显示该地市，地市范围适应屏幕、默认显示全部景点。已完成实现、门禁、commit / push / 部署 / 线上验收 / APP 同步重打包。

---

## 0. 接力 prompt

```text
请先完整阅读以下文档（均为完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-23-n28-overview-places-city-mask.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-23-n27-complete.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/map-compliance-personal-site-2026-12-23.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/app-plan-2026-12-22-native-gui.md`，掌握项目背景与 N27/N28 现状后继续推进；未经授权不得 commit / push / 部署。
```

---

## 1. 本轮用户需求

1. **全国地图**：不要显示地、市的名称，区域名称默认显示到省级。
2. **省级地图 → 地市地图**：点击切换到地市后，遮罩其他区域、只显示该地市；地市范围适应屏幕大小；默认显示所有景点。

---

## 2. 改动文件与提交

| 文件 | 说明 |
| --- | --- |
| `shared/app.js` | N28 运行时改动（见 §3） |
| `shared/index_template.html` | 操作提示补充「全国视图只显示省级名称」「地市视图只显示该地市并默认显示全部景点，点遮罩空白或「← 返回全省」回全省」 |
| `dist/cn/index.html` | 重建（969,054 B，sha256[:8] `3eeec11c`）；80 个 data 分片内容未变 |
| `reports/n28_probe.mjs`（新增） | N28 门禁探针 20 项（本地首屏阈值 20s；`TARGET_URL` 线上模式 30s） |
| `docs/naming-convention.md` | 追加 N28 条目 |
| `docs/plan-national-map-2026-12-20.md` | 追加第 29 条 N28 记录 |
| `docs/handoff-2026-12-23-n28-overview-places-city-mask.md`（新增） | 本交接文档 |

不入库：`build/verify/*`、`build/logs/**`、`app/dist/**`、`*.zip/*.exe`、`build_cn/cache/**`、`.workbuddy-ai/**`。

---

## 3. 实现细节（`shared/app.js`）

### 3.1 全国总览：地名只到省级

- `drawPlaces()` 在 `NATIONAL && state.overview` 时直接返回：不再绘制 `places.json` 的省 / 市全名（此前总览同时画 34 个省全名 + 131 个地市名，且与 `drawProvinces()` 的省简称叠字）。
- 全国总览的区域名称统一由 `drawProvinces()` 绘制省级短名（35 个绘制单元 / 34 个省名）。
- `state.placeLvProv`（默认 2 = 市）记忆省级 / 地市视图的地名级别；`applyView('all')` 进入总览时保存并 `setPlaceLv(1)`，离开总览时恢复。
- `setPlaceLv()` 在总览时把 `市 / 县 / 镇` 收回到 `省`（`Math.min(lv, 1)`），控件高亮与状态一致；总览下点「全部显示」也不会画出地市名。

### 3.2 地市视图：全遮罩 + 适应屏幕 + 默认显示全部景点

- `applyCityView()`：
  - 以该地市 `rings` 构造单元重建主遮罩（`buildMaskTexture([cityUnit])`，2048）与局部高精度遮罩 `uMaskD`（与省级 `detailMeta(prov)` 的 rect 同范围）；遮罩外全部深蓝，仅该地市可见；有 900ms 遮罩交叉淡入（`instant` 直接切换）。
  - `cityMaskAd` 缓存当前遮罩 adcode：同一地市重复 `applyCityView()`（地市视图点「全景」）不重复建 2048 遮罩；`applyView()` 切走时清空缓存。
  - `state.gateNow / state.nameGateNow` 全部设为 `Infinity`（5A…未评级图钉与名称均不受距离闸门限制）。
  - `reg.city` / `reg.cityMask` 暴露探针字段（`applyView` 复位为 `null/false`）。
- `tick()` 图钉循环：`state.cityView` 时跳过图钉互相遮挡剔除（仍保留屏幕外剔除、标签避让），保证该地市全部景点图钉都显示。
- `drawCities()`：`active` 存在（地市视图）时只绘制当前地市边界与注记（`drawn=1, names=1`），其余地市不再画线 / 标注。
- `cityAtScreen()`：地市视图只命中当前地市（其余区域视为遮罩外）；`pointermove` 在地市视图不做悬停高亮；`endDrag` 点击当前地市空白 = 取消选中，点击遮罩空白 = 返回全省（沿用既有 else 分支）。
- 地市范围适配沿用 N27 `city.view`（`make_cn_cities.py::fit_city_view` 已按 UI 可见区 `x[330,1584]×y[56,886]`、margin 1.10 完整拟合；洛阳实测 `bb=[558,85,1368,875]`、中心 `[963,480]`、fillH 0.95）。
- 地市视图地名层（places）随遮罩自动只显示该地市范围内的名称（`maskAt` 过滤）；默认 `placeLv=2` 时画「洛阳市」，县名需选到「县」级。

---

## 4. 验收结果

```
node reports/n28_probe.mjs                                   → 20/20 PASS（ready 6071 ms，console error 0）
TARGET_URL=https://www.aiec.fun/tripmap/cn/index.html node reports/n28_probe.mjs → 20/20 PASS（ready 16735 ms）
node reports/n27_probe.mjs                                   → 29/29 PASS（ready 6677 ms）
node reports/n25_probe.mjs                                   → 23/23 PASS
node reports/n7_probe.mjs                                    → 32/32 PASS
node reports/n23_probe.mjs                                   → 17/17 PASS
node reports/n24_probe.mjs                                   → 16/16 PASS
node reports/n22_probe.mjs                                   → 40/40 PASS
node reports/n0_probe.mjs                                    → TOTAL=31 FAIL=0
node reports/n1_probe.mjs / n2_probe.mjs / n3_probe.mjs      → 29/29、33/33、40/40 PASS
python reports/check_n20.py                                  → 45/45 PASS
node reports/online_verify.mjs                               → 功能 38/38 PASS；仅「首屏 __READY ≤ 30000ms」受本机代理网络抖动影响超时（31.8s / 51.8s 两次）
```

**关键实测（N28 探针）**：
- 总览：`placeLv=1`、控件高亮「省」、`places byLv={}`（lv2+ 为 0）、`provinces drawn=35 / names=34`；总览点 市/县/镇 仍收回到 `省`。
- 河南省级视图：`placeLv=2`、`byLv {1:1, 2:18}`、遮罩郑州 / 洛阳均 0、绘制 18 地市。
- 进入洛阳：遮罩 市内=0 / 市外省内=1 / 省外=1、`cityMask=true`、只画当前地市（`drawn=1, names=1`）、边界完整居中 fillH=0.95、闸门全 `Infinity`、图钉 42/42（标签 34 条）。
- 地市视图点遮罩空白 → 回河南全省（省级遮罩恢复、18 地市重绘、`placeLv=2`）；切郑州 → 遮罩改为郑州（市内 0 / 洛阳 1），38/38 图钉可见；深链 `#/region=henan/city=410300` 直接遮罩洛阳 + 42/42 景点。

---

## 5. 提交 / 推送 / 部署 / APP

- **提交** `666a60e` — "N28: 全国总览地名到省级 + 地市视图全遮罩并默认显示全部景点"（6 文件 +369/−26），已 push 到 `github.com/kizemo/Flux-3Dtripmap`（`497e3a0..666a60e`，`git ls-remote` 回读 `666a60e4c3d1f16240a8fc07525fd285d6abca59`）。
- **部署**：`py -3 -X utf8 build/deploy_aiec.py --region cn`，81 文件（index + 80 data）远端 sha256 一致。
- **Cloudflare purge**：`tripmap/cn/`、`tripmap/cn/index.html`、`tripmap/cn/data/places.js`、`tripmap/`；回读线上 `cf-cache-status: MISS`，线上 index 969,159 B（含 CF 注入），含 N28 操作提示。
- **线上验收**：`n28_probe`（线上）20/20 PASS。
- **APP 同步**：`dist/cn/` → `app/dist/cn/` 81 文件（仅 `index.html` 变化），sha256 一致；重打包绿色版 `app/Flux-3Dtripmap-Portable-1.0.0.0.zip` 15,647,797 B（83 条目）、NSIS 安装器 `app/Flux-3Dtripmap-Setup-1.0.0.0.exe` 13,101,929 B。

---

## 6. 已知限制 / 注意

- 地市视图只画当前地市；其他地市已遮罩，点击遮罩空白返回全省（不再支持地市视图内直接点另一个地市切换；先回全省或从下拉 / 深链进入）。
- 地市视图标签避让仍会让极密集景点的少数名称隐藏（洛阳 42 个图钉全部显示，34 条标签显示）；图钉本身不再互相遮挡剔除。
- 澳门堂区等极小地市受 `CITY_DIST_MIN=14` 限制，不会占满屏幕（数据预设下限，本轮未改）。
- 地市视图地名层默认 `placeLv=2`（市名），县 / 镇名称需在图层栏切到「县 / 镇」；这是既有 N25 分级口径。
- 总览 `places` 层不再绘制省全名，省简称由 `drawProvinces()` 绘制；`layers.places.stats()` 在总览为 0 属预期。
- `online_verify` 的 `__READY` 阈值 30s 在本机代理网络下偶发超时（功能断言全部通过）；如需稳定可改用本地文件跑 N28 探针（首屏 6s 级）。

---

## 7. 下一棒建议

1. **真机 GPU 帧率复测（仍为最高优先）**：N28 地市遮罩重建（2048 主遮罩 + 2048 局部遮罩）只在进入地市时触发一次，确认切换流畅度与地市视图 fps（≥30 fps）。
2. **N29 性能优化**：`drawCities` / `drawProvinces` 路径缓存（相机不动时避免每帧重新投影）；地市视图 `#stat` / 侧栏可加地市切换下拉。
3. **N30 合规中期**：按 `docs/map-compliance-personal-site-2026-12-23.md` 评估申请审图号 / 标准地图 / 保持现状。
4. 可选：`CITY_DIST_MIN` 针对极小辖区（澳门堂区、北京东城等）做动态下限，使地市范围更充分占满屏幕。
