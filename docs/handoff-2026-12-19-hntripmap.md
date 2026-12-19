# Handoff · 河南省 3D 旅游地图（hntripmap.html）

- 日期：2026-12-19（会话 `mvs_6a94ebedbfb845f5b11f55c69686fbf9`）
- 目标：按 skill-tripmap 标准，参考上海版 `G:\SH_tripmap\SH_tripmap.html`，产出**单文件**河南省 3D 旅行地图 `G:\SH_tripmap\hntripmap.html`。
- 状态：**首版已交付并通过验收**（数据/资产/构建/探针/简称校验全绿，仅余 2 项「未联网/未实测」的尾部项，见 §7）。
- 上海资产未改动：`SH_tripmap.html`、`build/`、`data/` 保持原样；河南全部新增在 `build_hn/`、`data_hn/`、根目录 `hntripmap.html`。

---

## 1. 最终产物（盘上回读值）

| 项 | 值 |
|---|---|
| 文件 | `G:\SH_tripmap\hntripmap.html` |
| 字节数 | 11,986,608（11.99 MB） |
| mtime | 2026-12-19T02:38:35 |
| sha256 | `abb7f74c2f34abfb0e68d50eb91a5f75bb6c61f3252fcf2b7574c04f1f15e308` |
| 结构 | 单自包含 HTML：内联 CSS / three.js / 全部 JSON / base64 位图；4 占位符 `/*CSS*/ /*DATA*/ /*THREE*/ /*APP*/` |

## 2. 数据口径（`data_hn/spots.json`，盘上回读）

- 总数 **188**，覆盖 **18** 个地市/示范区；纬度 31.48543–36.36432，经度 110.92182–116.51105。
- 等级：5A 23 / 4A 104 / 3A 34 / 2A 9 / 无等级 18。
- 车程分档：A 15 / B 76 / C 69 / D 28。
  - 基准点：郑州市中心 113.6600,34.7550（WGS84）；公式 `driveMin = round(havKm * 1.25 / 90 * 60 + 10)`。
  - 分档：A ≤60 / B 60–120 / C 120–210 / D >210；色值沿用 A `#f4a261` / B `#2a9d8f` / C `#4d8fce` / D `#9a6fb8`（CSS/模板/数据一致）。
- 来源：roam 官方 A 级名录（162 候选，等级权威，含 5A）+ 高德/Atlas 4A 补充（57 条）+ 手工补 12 条；坐标统一 gcj→wgs84；去重等级高者胜。
- 5A 名单（23）：清明上河园、少林寺、云台山、宝泉、青天河、神农山、八里沟、龙门石窟、龙潭大峡谷、中原大佛、太昊陵、太行大峡谷、殷墟、尧山、红旗渠、嵖岈山、白云山、老界岭、老君山、鸡冠洞、西峡恐龙遗迹园、芒砀山、鸡公山。
- 简称清洗：`cleanName()` 剥通用后缀、保留「保护区」；`check_shortnames.py` 结果 **VERDICT = OK（应剥未剥 0 / 剥坏了 0 / 该保留被剥了 0）**。
  - `hn-118` 原名「滑县森林公园」会被剥成纯通用名「森林公园」→ 数据侧按官方/当地别称改名 **`龙虎森林公园`**（滑县国营林场，见 §9 来源），页面展示经 `NAME_FIX['龙虎']='龙虎森林公园'` 保留全名。
  - 通用修复：`app.js cleanName()` 的 `fullAdmin` 精确行政前缀循环补上 `canStrip()` 护栏（与 `bareCity` 循环一致）。

## 3. 地图参数（河南版，不照搬上海）

- 图幅 BBOX：经度 110.10–116.90，纬度 31.10–36.65；z10 瓦片 x=825..844，y=399..418（400 块）；mosaic 5120×5120；`elev` grid 480×377（scale 16）。
- 默认视角（`probe_hn.json` 实测）：`lon=113.5546875, lat=33.924875, dist=850, pitch=π/2(1.5708), bearing=-0.35, topLock=true`。
  - `PANO_DLAT=0.0499`（景点纬度中点 33.924875 − 图幅中点 33.875），`PANO_DIST=850`（fit_view 推荐 815 → ≥24px 留白外推 ≈833 → 向上取 50 倍数），`ROAD_ZOOM_FAR=850 / ROAD_ZOOM_NEAR=220`，`ZOOM_REF=850`，`vex=20.0`。
  - `fit_view.mjs`（`build_hn/logs/fit_view.log`）：网格最佳 `lon=113.716435 lat=33.924875 dist=925`（out=0 留白 62.8px）；包围盒反推中心 `lon=113.713322 lat=33.931691`；推荐距离 `815 km`；复核 `x[357,1238.1] y[8.3,930.3] out=0`；`VERDICT = OK`。
  - 回填后实测（`probe_hn.json`）：`marginsOut=0, marginsNotVis=0`，最差留白 **26 px**（红旗渠 x=829 y=26），次差 40 px（许世友将军故里 y=910）。四边留白 ≥24px 达标。
- 高程：terrarium z10；8 档着色阈值 `0/100/250/400/600/900/1300/1800+`；`uTint 0.80 / uShade 1.0 / uContour 100&500m / 太阳方位 315°`。
- 遮罩：`region.units=18, rings=25, labels=34, outsideRatio=0.5850713517930772, holeFilled=0`；语义 255=省界外（透明）；实测 `maskMaxSpot` 中原福塔 0，北京 1，郑州 0。
- 公路：OpenFreeMap z10 仅 `motorway/trunk/primary/secondary`，共 53,742 段 / 254,895 顶点 / 4 mesh（motorway 17858 / trunk 8369 / primary 11862 / secondary 15653）。
- 注记：地名 3,851（省 9 / 市 18 / 县 156 / 镇 3668）；路名 447（motorway 287 + trunk 160）；水系名 166（r0 4：黄河、淮河、丹江口水库、南湾湖；r1 162）；山峰 26（named 26 / 8 档海拔）。
- 底图：构建期 OpenFreeMap MVT 渲染的干净底图 `atlas_clean.jpg`（1.85 MB；lum_min 199.881 / lum_mean 231.54 / roadish_px 0 / dark_px 0 / water_frac 0.0507）+ Esri World Imagery 卫星 `atlas_sat.jpg`（2.74 MB）；构建警告仅缺 mask/clean/sat 时报错。
- 无海域层（内陆省，`sea=false`，app 自动关闭）；照片 `photos={}`（0 张）；携程/携程 POI 为占位 JSON 注入。

## 4. 脚本与管线（`build_hn/`，全部可重跑）

| 脚本 | 作用 | 关键产物 |
|---|---|---|
| `prep_henan.py` | 拉 roam 名录 / atlas 4A / DataV 行政区 | `build_hn/cache/...`、`logs/henan_candidates.txt` |
| `make_spots_hn.py` | 合并去重、车程分档、名称清洗、`NAME_OVERRIDES`（含 滑县森林公园→龙虎森林公园） | `data_hn/spots.json` |
| `fetch_hn_assets.py` | 下载 elev / sat / mvt（用法 `all\|mvt`） | `build_hn/assets/{elev.json,atlas_sat.jpg,atlas.jpg,atlas.json}` |
| `make_region_hn.py` | 18 地市边界并集 → region/mask/roadmask（3072×3072） | `assets/{region.json,mask.png,roadmask.png,mask.json}` |
| `make_layers_hn.py` | 公路 / 地名 | `assets/{roads.json,places.json}` |
| `make_cleanbase.py`（沿用上海） | 无路无字干净底图 | `assets/atlas_clean.jpg` |
| `make_road_labels.py`（沿用上海） | 高速/国道路名 | `assets/road_labels.json` |
| `make_water_labels_hn.py` | 水系名（河南版 r0/r1 清单） | `assets/water_labels.json` |
| `apply_hn_patch.py` | **一次性**对上海模板/app.js 打 38 处河南化替换（已执行；后续直接改 `build_hn/` 内文件，不要重跑） | `build_hn/index_template.html`、`build_hn/app.js` |
| `build_html_hn.py` | 内联拼装单文件 | `G:\SH_tripmap\hntripmap.html` |
| `probe_hn.mjs` | Edge 无头专项验收（视角/留白/遮罩/资产/DOM 禁词/交互/截图） | `logs/probe_hn.json`、`hn_default.png`、`hn_default_sat.png` |

复现命令（PowerShell 7，工作目录 `G:\SH_tripmap`）：
```powershell
python -X utf8 build_hn\make_spots_hn.py
python -X utf8 D:\Users\Duanyi\.minimax\skills\tripmap\scripts\check_shortnames.py --spots data_hn/spots.json --out build_hn\logs\shortnames.log
python -X utf8 build_hn\build_html_hn.py
node build_hn\probe_hn.mjs
node D:\Users\Duanyi\.minimax\skills\tripmap\scripts\probe_smoke.mjs --html file:///G:/SH_tripmap/hntripmap.html --out build_hn\logs\probe_smoke.log
```

## 5. 验收证据（全部盘上回读）

- `build_hn/logs/probe_smoke.log`：**PASS 7 / FAIL 0，ALL PASS**；默认相机 `lon=113.5546875 lat=33.924875 dist=850 bearing=-0.35 pitch=1.5707963267948966`；图层面板 4/4 开关；`#lvLegend` 5 行 5 勾选框；`projectGeo` 5/5 成功。
- `build_hn/logs/probe_hn.json`（1600×950，Edge headless + swiftshader）：
  - `ready=true`，`consoleErrors=[]`，`pageErrors=[]`，`failedReq=[]`；耗时约 19.8 s。
  - `spots=188, cities=18`；`region.units=18`。
  - `forbidHits=[]`，`mustMiss=[]`，`title="河南 3D 旅行地图 · 全域景点"`，`stat="188 景点 · 18 城市 · 河南全域"`，tier chips 色值与 `__TIERS` 一致（A/B/C/D 4 条）。
  - `assets`：clean/sat/mask/roadmask/elev/region/roads/places/roadLabels/waterLabels/ctrip/ctripPoi 全 true，sea false（预期）。
  - `pinsVisible=109, pinsHidden=79`。
  - 交互：`#isoBtn` 切换 maskOn `true→false→true`；`#viewSH` → `lon=113.6254 lat=34.7466 dist=150 topLock=false`（郑州市区）；`#baseSeg` 切卫星 `mode=sat uSat=1` 并截图后切回。
  - 注：`inter.viewAll` 记录到 `lat=34.1665` 是点击后**动画途中**采样，初始/默认相机 `lat=33.924875` 正确，不是缺陷。
- `build_hn/logs/shortnames.log`：VERDICT = OK（0/0/0）。
- 截图（已人工查看，底图方向/省界/地形色带/注记/卫星切换均正常）：
  - `build_hn/logs/hn_default.png`（1,076,769 B）默认俯视矢量化底图。
  - `build_hn/logs/hn_default_sat.png`（1,297,597 B）卫星底图。
- 其他日志：`fit_view.log`、`make_cleanbase.log`、`make_layers_hn.log`、`make_region_hn.log`、`make_road_labels.log`、`make_water_labels_hn.log`、`fetch_hn_assets.log`、`fetch_hn_mvt.log`、`prep_henan.log`。

## 6. 河南化改动要点（相对上海版）

- 文案：标题/描述/brand「河南 · 3D 旅行地图」；`viewSH` 仍为 DOM id 但文案「郑州市区」；`#isoBtn`「◍ 河南范围」（显示/隐藏河南范围说明）；分档 chips「近程 ≤1h / 中程 1–2h / 远程 2–3.5h / 极限 3.5h+」；`vex 20×`；图例说明「超出 河南范围 = 画布背景色」；about 段改为河南省 18 地市（含济源示范区）行政区划并集 + 无照片/携程退回说明 + WGS84。
- 逻辑：`PANO_DLAT=0.0499 / PANO_DIST=850 / ROAD_ZOOM_FAR=850 / ROAD_ZOOM_NEAR=220`；`hypo()` 8 档海拔阈值重设；`viewSH` 点击 → 郑州市区 `lon=113.6254 lat=34.7466 dist=150 pitch=1.02`；`LV_GATE=[1e9,1e9,650,500,380,380]`；`NAME_GATE=[380,380,300,250,210,210]`；ctrip fallback `https://you.ctrip.com/sight/zhengzhou159.html`（**未联网验证**）；无图详情占位句「暂无配图 · 文字介绍来自公开名录」。
- `NAME_FIX = {'宁海湾横山岛':'海湾横山岛', '龙虎':'龙虎森林公园'}`；`cleanName()` `fullAdmin` 循环加 `canStrip` 护栏。

## 7. 未验证 / 已知尾部项（如实列出，未做）

1. **携程回退链接** `https://you.ctrip.com/sight/zhengzhou159.html` 未联网抓取验证可用性（仅作为无详情链接时的降级）。
2. **无照片资产**：`photos={}`，全部 188 条详情走占位卡；数据说明已如实写「暂未配图」。
3. 未在**真机交互窗口**做人工拖动/搜索/播放漫游点击测试（只跑了 Edge 无头探针 + 两张截图；无头环境用 swiftshader 软件渲染）。
4. 窄屏/移动端布局未测（上海版同样只在 1600×950 验收）。
5. `apply_hn_patch.py` 为一次性补丁脚本，已执行且带断言；后续直接改 `build_hn/app.js` / `index_template.html`，**重跑该脚本会覆盖手改**。
6. 济源示范区 `419001_full.json` 404（DataV 无该代码下辖区县）→ 日志有一行 `!! 地级下辖取失败 419001 HTTP Error 404`，不影响 18 市边界与县名（DataV `410000_full.json` 已含 18 features）。

## 8. 工具坑（本轮踩过的，供下一会话避坑）

- `fetch_hn_assets.py` 里 `mvt` 不能交给 PIL：现已按 `kind in ("elev","mvt")` 写原始字节；OpenFreeMap tilejson `https://tiles.openfreemap.org/planet` 无 Chrome UA 会 403，模板实测为 `https://tiles.openfreemap.org/planet/20261214_190122_pt/{z}/{x}/{y}.pbf`。
- 景点「灵山风景区」原始坐标 114.320,31.720 在省界外 → 已改 `114.223,31.897`（地图源 灵山寺 GPS 31.897,114.2225），现 188/188 全在省界内。
- `fit_view.mjs` 的「推荐中心」是景点包围盒反推，而 `defaultView()` 固定用**图幅经度中点 + 景点纬度中点**（`PANO_DLAT` 修正）→ 回填只能改 `PANO_DLAT/PANO_DIST`，不能改 lon 逻辑；`PANO_DIST` 按 ≥24px 留白从 815 外推到 850。
- 「滑县森林公园」触发 `check_shortnames` 唯一 ISSUE（fullAdmin 无护栏剥成「森林公园」）→ 数据侧改别名 + app.js 护栏 + NAME_FIX，校验转 OK。
- 探针禁词「实拍照片」原命中详情占位句「暂无实拍照片」→ 文案改「暂无配图」后 `forbidHits=[]`。
- 遮罩语义：`app.js` `m=smoothstep(0.47,0.53,uMask.r)`，`gl_FragColor.a=(1-m)*(1-seaAmt)` ⇒ **255=省界外（透明）、0=范围内**；`mask.png`/`roadmask.png` 均按此生成。
- Windows PowerShell 7：`Set-Location G:\SH_tripmap; ... > file` 会被安全检查拒绝，用 `Tee-Object -FilePath` 或 python 内写文件；后台长任务用 `Tee-Object` 落日志。
- Edge 无头（不用 Chrome）：`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` + `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --allow-file-access-from-files --hide-scrollbars --force-device-scale-factor=1`；playwright-core 从 `build/package.json` via `createRequire` 解析。
- **禁止读取跨项目交接卡** `D:\Users\Duanyi\.minimax\maintenance\task-state\LATEST.md`（属别的项目）；结论只写本仓库 `docs/`。

## 9. 本轮新增外部引用的来源

- 滑县森林公园改名依据：滑县文化广电体育旅游局 2024-12-11 公告（3A 景区含「滑县森林公园」，澎湃转载 `https://thepaper.cn/newsDetail_forward_29635292`、大象网 `https://www.hntv.tv/news/0/1866740427939971074`）；当地报道称其为「龙虎省级森林公园」（前身 1953 年国营滑县林场，1994 年设省级森林公园，`https://www.52hrtt.com/sg/n/w/info/ifm2026060200545018459`）。

## 10. 下一步（可选）

- 若要继续打磨：① 联网验证/替换携程郑州列表页链接；② 补 5A/4A 代表景点实拍图（当前照片管线为空）；③ 在真机窗口做人工交互验收与窄屏适配；④ 如需提交仓库，只新增 `hntripmap.html`、`build_hn/`、`data_hn/`、`docs/handoff-2026-12-19-hntripmap.md`，不要动上海资产。
