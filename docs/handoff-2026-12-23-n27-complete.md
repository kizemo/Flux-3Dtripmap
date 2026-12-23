# Handoff · 2026-12-23 · N27 省级地市边界 + 悬停高亮 + 点击进入地市全景（完整交接）

> 自包含交接文档。本轮完成：① **N27 实现** — 省级地图清晰显示地市边界、鼠标悬停高亮、点击空白处进入地市全景；② **提交 / 推送 / 部署** — `497e3a0` 已 push，`cn/index.html` + 80 个 data 分片已上线 aiec.fun，Cloudflare purge 缓存；③ **APP 同步与重打包** — `app/dist/cn/` 80 文件同步，绿色版 zip 15.0 MB / NSIS 安装器 12.5 MB；④ **遗留项完成** — README 合规小节、目录页登记 `cn`、APP README 更新。

---

## 0. 接力 prompt（仅当需要新开会话时复制）

```text
请先完整阅读以下五份文档（均为完整路径）：`F:/soft/00selfmade/Flux_3Dtripmap/docs/handoff-2026-12-23-n27-complete.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/plan-national-map-2026-12-20.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/naming-convention.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/map-compliance-personal-site-2026-12-23.md`、`F:/soft/00selfmade/Flux_3Dtripmap/docs/app-plan-2026-12-22-native-gui.md`，充分掌握项目背景、目标、进度和下阶段计划后，按 handoff §8 的建议推进下一层。未经授权不得 commit / push / 部署，提交范围与约束以 handoff 白名单为准。
```

---

## 1. 用户需求（原话语义）

- 省级地图能**清晰显示不同地、市的边界**；
- 鼠标**悬停**对应市县有交互（类似全国总览悬停省级行政区的高亮）；
- **点击可进入对应地市**（点击非景点 / 山 / 水标签的空白位置，避免点击景点标签跳转）；
- 跳转后**全景显示对应地市，适应屏幕大小**。

---

## 2. 本轮改动文件与白名单

| 文件 | 说明 |
| --- | --- |
| `build_cn/make_cn_cities.py`（新增） | 从本地 `build_cn/cache/admin/<provAdcode>_full.json` 生成 `regions/cn/assets/city_region.json`（离线，不联网） |
| `regions/cn/assets/city_region.json`（新增，3.22 MB） | 475 地市单元 + `spotCity` 景点归属；需随 N27 白名单入库 |
| `shared/build.py` | 按 `parent` 拆 33 个懒加载分片 `data/city_<code>.js`；壳内注入 `__CITY_META` / `__CITY_URLS`；`--single` 内联 `__CITY`；`LAZY` 追加 `city_*.js` |
| `shared/app.js` | 地市索引 / 懒加载 / 边界绘制 / 悬停 / 点击进入地市 / 地市视图状态与 hash / 顶栏返回按钮 / `__app.cities` 探针接口 |
| `shared/index_template.html` | 顶栏新增 `#cityBack`（「← 返回全省」，仅地市视图显示）；修正操作提示并补充地市交互说明 |
| `shared/app.css` | `#cityBack` 样式 |
| `reports/n27_probe.mjs`（新增） | N27 门禁探针 29 项 |
| `docs/naming-convention.md`、`docs/plan-national-map-2026-12-20.md` | 追加 N27 命名 / 条目 |
| `README.md` | 新增合规说明小节 + 分片数字 80 |
| `app/README.txt` | 更新地名 9005 条、地市交互、合规说明 |
| `regions/catalog.json` | 登记 `cn` 为 online |
| `dist/index.html`、`dist/regions.json` | 重建目录页（含 cn） |

**不入库（白名单排除）**：`build/verify/*`、`build/logs/**`、`app/dist/**`、`*.zip/*.exe`、`reports/_n27_*.png`、`build_cn/cache/**`、`.workbuddy-ai/**`。

---

## 3. 数据口径（`city_region.json`）

- **来源**：DataV GeoAtlas `areas_v3/bound/<prov>_full.json` 的地级要素（普通省份 = 地级市 / 自治州 / 盟 / 地区；直辖市与港澳 = 区 / 堂区）。台湾 `710000` 无下级要素，跳过并记入 `meta.skipped`。
- **几何**：只取外环，Douglas-Peucker 简化 **`TOL=0.0012°`**（约 0.13 km）；面积 `<1e-5 deg²` 小岛剔除；共 **155,872 点**。
- **代码**：`<省级视图代码>-<拼音>`，全小写 ASCII，长度上限 **26**；冲突追加 adcode；多音字表 `PY_FIX`（漯河 / 锡林郭勒 / 克孜勒苏 / 阿勒泰 / 六安 / 台州）。
- **注记名 `disp`**：区级保留全名；自治州 `short+"州"`；其余去行政后缀。`strip_ethnic` 对单字民族名要求带「族」才剥离。
- **视图 `view`**：`fit_city_view()` 与 N24 `fit_view_visible` 同口径 —— 按 UI 可见区 `x[330,1584]×y[56,886]` 完整拟合地市 bbox，`CITY_MARGIN=1.10`、`CITY_DIST_MIN=14`。
- **景点归属 `spotCity`**：同省别名 → 点面归属 → 最近中心；结果 **7,631 站**（alias 6,952 / geom 666 / nearest 13），166 站为台湾（无地市数据），23 个地市无景点。

---

## 4. 运行时设计（`shared/app.js`）

- **常量**：`CITY_META = window.__CITY_META`、`CITY_URLS = window.__CITY_URLS`。
- **`ensureCity(code)`**：已有 `window.__CITY[code]`（`--single` 内联）直接用；否则动态插 `<script>` 拉当前省分片；`buildCityIndex()` 把经纬度预投影为世界坐标。
- **`drawCities(w,h)`**：在 `tick()` 中 `drawPlaces → drawProvinces → drawCities → drawSouthSea` 顺序绘制：
  - 普通地市：暗底 `rgba(6,16,26,0.62)` 4.4px + 亮白 `rgba(240,247,255,0.92)` 1.55px；
  - 悬停地市：浅金填充 `rgba(255,224,102,0.20)` + 暗底 5.2px + 金 `rgba(255,210,72,0.98)` 3.2px + 白芯 1.2px + 金色注记 15px 加粗；
  - 选中地市（地市视图）：填充 0.12 + 金 3.0px + 白芯 1.15px；其余地市边界降为 0.55 透明度。
- **悬停**：`pointermove`（未拖动）中 `pick()` 未命中时，总览 → `provinceAtScreen`，省级视图 → `cityAtScreen()` → `state.hoverCity`，光标 `pointer`。
- **点击进入地市（`endDrag`，`moved < 6`）**：
  - `dragStartLabel != null` → 选中景点（不跳地市）；
  - 山名 / 山系标签 → 不跳地市；
  - 水系名 / 海拔 / 边缘名标签为 `pointer-events:none` → 不跳地市；
  - 否则 `cityAtScreen()` 命中 → `applyCityView(city)`。
- **`applyCityView(city, opts)`**：相机飞 `city.view`、等级闸门/路网 LOD 按地市 dist、`viewHit` 按 `spotCity` 收窄、hash `#/region=<省>/city=<adcode>`、`#cityBack` 返回；`#viewAll` 在地市视图重适配本地市、`#viewSH` 全国退出。
- **探针接口**：`window.__app.cities`：`meta/metaOf/urls/loaded/prov/ensure/total/list/atGeo/atScreen/hover/current/active/enter/back/stats/spotCity/visible/backShown`。

---

## 5. 验收结果

```
node reports/n27_probe.mjs            → 29/29 PASS（ready ≈ 6.0s，console error 0）
py -3 -X utf8 reports/check_n20.py    → 45/45 PASS（首屏仍 10 分片）
node reports/n7_probe.mjs             → 32/32 PASS
node reports/n22_probe.mjs            → 40/40 PASS
node reports/n23_probe.mjs            → 17/17 PASS
node reports/n24_probe.mjs            → 16/16 PASS
node reports/n25_probe.mjs            → 23/23 PASS
```

**关键实测**：
- 河南视图绘制 18 市边界（6,468/6,468 点），仅懒加载 `city_henan.js` 1 个分片；首屏 0 个 `city_*` 脚本；
- 悬停洛阳：`hoverCity=410300`、`stats.hover=410300`、cursor=pointer、注记「洛阳」；
- 点击景点标签「5A太昊陵」→ 选中 `hn-taihao-mausoleum`，不进入地市；点击山名标签「嵩山」→ 不进入地市；
- 点击洛阳空白 → `henan-luoyang`、hash `#/region=henan/city=410300`、相机 `lon 111.6838 / lat 34.3144 / dist 307`、边界屏幕包围盒 `[558,85,1368,875]`（UI 可见区 `[330,1584]×[56,886]` 内，中心 `[963,480]`，fillH 0.95）、可见景点 42/42（河南全省 337）；
- 地市视图「全景」回 307；「← 返回全省」回 `#/region=henan`、dist 870、337 站；点郑州空白切 `henan-zhengzhou`；「全国」回 `all` 且地市绘制清零；
- 北京 16 区边界 + 15 条区级注记；台湾 `total=0/drawn=0/ensure=0` 无报错；深链 `#/region=henan/city=410300` 直进洛阳。

---

## 6. 提交 / 推送 / 部署记录

- **提交** `497e3a0` — "N27: 省级地市边界 + 悬停高亮 + 点击进入地市全景"，44 文件，已 push 到 `github.com/kizemo/Flux-3Dtripmap`。
- **遗留项提交** `5318744` — README 合规小节 + 目录页登记 cn + APP README 更新，5 文件，已 push。
- **部署**：`py -3 build/deploy_aiec.py --region cn`，80 文件上传，sha256 远端一致。
- **Cloudflare purge**：`tripmap/cn/`、`index.html`、`data/places.js` 等 10 个 URL；凭据：`CF_API_KEY=00e39e7fa4d42c53090cb9800199cb9f5836b`，`CF_EMAIL=kizemo@163.com`，`CF_ZONE_ID=f686751b049e4270d1a4a1bcb4849852`。
- **线上可访问**：`https://www.aiec.fun/tripmap/cn/`（N27 版）、`https://www.aiec.fun/tripmap/`（目录页含 cn）。
- **APP 同步**：`dist/cn/` → `app/dist/cn/` 80 文件。
- **APP 重打包**：绿色版 zip 15,689,813 B（83 条目）；NSIS 安装器 13,103,101 B。

---

## 7. 已知限制 / 注意

- 地市边界来自 DataV 地级要素，原始几何较粗（约 1 km 点距）；极端放大到区级时边界仍有折线感，属数据源限制。
- 悬停 / 选中金色与省道 `#ffe066` 颜色接近，但地市边界带深色暗底 + 白芯 + 浅金填充，实机可辨。
- 省级视图下地图左侧 `#legend` 面板会遮挡部分地图，点击面板区域不会触发地市跳转。
- 地市视图保留省级遮罩，因此地市外仍可见本省其他地市（用于点击切换）。
- `spotCity` 依赖景点别名与几何；23 个地市无景点属正常（多为人口稀少 / 面积小 / 港澳小区）。
- 台湾无地市数据：视图仍正常，无地市边界 / 不可点击进入地市。
- `app/dist/`、`app/*.zip`、`app/*.exe` 为未跟踪的本地构建产物（不入 git）。

---

## 8. 下一棒建议

1. **真机 GPU 帧率复测（最高优先）**：N27 新增地市边界每帧 5k–10k 点 Path2D 渲染负载；RTX 3090 有头 Edge 测全国全景与河南/上海/地市视图 fps，确认帧率达标（≥30 fps）。
2. **N28 可选新图层**：港澳路名标注（z14 `transportation_name`）、台湾详细矢量路网、省级路名标注。
3. **N29 性能优化**：`drawCities` 只重算当前省边界路径缓存（相机不动时避免每帧重新投影 6k 点）；地市视图下 `#stat` / 侧栏可加地市切换下拉。
4. **N30 合规中期**：是否以单位名义申请地图审核 / 改用自然资源部标准地图服务 / 将地图数据源站迁回境内；若决定不做，保持「个人离线自用 + 公开站点显著声明」的低风险形态。
5. **可选新地图**：按现有标准复制单省地图（如江苏、浙江），使用 `skill-tripmap/` 技能快速复刻。

---

## 9. 当前状态一览（2026-12-23 20:30）

| 对象 | 状态 |
| --- | --- |
| git `main` | `5318744`（N27 遗留项提交）→ `497e3a0`（N27 主体提交），均已 push |
| 本地 `dist/cn` | N27 版（含 `#cityBack`），`index.html` 965,586 B，80 data 分片 |
| 线上 `aiec.fun/tripmap/cn/` | **N27 版已上线**；`data/places.js` + 33 个 `city_*.js` 已上线；Cloudflare purge 完成 |
| 线上 `aiec.fun/tripmap/` | 目录页已更新，含 `cn` 卡片 |
| 线上 `henan/` `sh/` | N25 版（无 N27，单省版不受影响） |
| 桌面 APP 包 | 本地已用 N27 数据重打包（zip 15.0 MB / 安装器 12.5 MB），未更新线上 |
| 合规文档 | 已入库 `docs/map-compliance-personal-site-2026-12-23.md`；README 合规小节已更新 |
| 待部署 | 无（N27 全链路已完成） |
| 待真机测试 | GPU 帧率复测 |
| 待决策 | 合规中期方案（申请审图号 / 改用标准地图 / 保持现状） |

---

## 10. 踩坑

- **Cloudflare 缓存**：`www.aiec.fun` 由 Cloudflare 代理，`index.html` 响应 `Cache-Control: max-age=7200`，无 query 时被 `cf-cache-status: HIT` 缓存旧版；部署后必须 purge 对应 URL。
- **git 推送代理**：代理端口**每次会话会变化**；推送前 `env | grep -i proxy` 取当前端口，用 `-c http.proxy=http://127.0.0.1:<port>`。
- **探针约定**：`Infinity` 经 Playwright 序列化为 `null`，判据用 `!Number.isFinite(x)`；懒加载分片需用 rAF `settle(frames)` 等帧。
- **`dist/henan` / `dist/sh` 单文件版**：N27 不影响单省版行为；下次重建时会带上模板新增的 `#cityBack`。
- **zip 内文本大小核对**：用 `zipfile.read().decode('utf-8','ignore')` 得到的字符数会小于字节数，比较大小要用 `len(bytes)`。
