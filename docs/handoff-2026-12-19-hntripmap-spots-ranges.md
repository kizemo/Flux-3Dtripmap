# 河南 3D 旅行地图 · 景区与山系补充 handoff（2026-12-19）

> 本文件自洽：新会话读完本文件即可掌握背景、目标、改动、验证结果与未核验项。
> 上一阶段交接：`G:\SH_tripmap\docs\handoff-2026-12-19-hntripmap.md`（首版 188 条景区、18 地市）。
> 项目根：`G:\SH_tripmap`（win32，PowerShell 7）；技能规范：`D:\Users\Duanyi\.minimax\skills\tripmap\SKILL.md`。

## 1. 背景与目标

用户反馈：河南地图上找不到**中岳嵩山**标记，要求对**景区、山系**做补充。

根因（已核实）：
1. 景点数据里只有「少林寺」（来源 `嵩山少林景区` 在 `make_spots_hn.py` 的 `NAME_OVERRIDES` 中被改名），**没有任何名为「嵩山」的景点条目**；
2. 地图**没有独立的山系数据层/标签层**。山名标签唯一来源是 `build_hn/app.js` 的 `buildPeakLabels()`：只从显示名以 `/[山峰岭岗崖尖嶂崮岫]$/` 结尾的景区生成 `.lbl.peakname` 标签，所以纯山系（嵩山、太行山、伏牛山…）永远不会出现；
3. 原始景区源覆盖不足：`roam_attractions_henan.json` 162 条 + `atlas_spots-4a_henan.json` 57 条，大量河南知名 4A/博物馆缺失；
4. 高程网格（`build_hn/assets/elev.json`，480×377，scale 16）实测高程明显偏低失真（老君山仅 464 m、嵩山中心 128 m、候选窗口最大约 1776 m），**不可用于山系/山峰坐标定位**，已放弃用高程网格 snapping。

## 2. 本轮已完成改动

### 2.1 新增数据文件（均落在河南侧，不动上海 `build/` `data/` `SH_tripmap.html`）
- `G:\SH_tripmap\build_hn\extra_hn_spots.json`（17,156 B，sha256 `032906e3…a2a6e1`）：**57 条手工补充景区/博物馆**，字段 `{name,city,area,lon,lat,level,tag,spot,tips}`，覆盖 16 个地市（郑州 4、开封 1、洛阳 7、平顶山 4、安阳 2、鹤壁 2、新乡 6、焦作 1、许昌 3、三门峡 6、南阳 9、商丘 2、信阳 4、周口 1、驻马店 2、济源 3；濮阳/漯河无新增）。
  - 坐标为**人工地理知识估计的 WGS84 近似坐标**（km 级精度），非来源数据转换；
  - `level` 为 null 的 11 条：三皇寨、怪坡、天平山、百泉、跑马岭、春秋楼、紫云山、娘娘山、五道幢、坐禅谷、应天书院；其余标 4A。**等级未联网逐条核验**。
- `G:\SH_tripmap\data_hn\ranges.json`（3,044 B，sha256 `10201d03…621f1`）：`meta` + **9 条山系**，字段 `{name,alias,lon,lat,peak,elev,city,desc}`：
  嵩山(中岳嵩山，113.02,34.505，峻极峰 1492 m)、太行山(南太行，113.62,35.82)、伏牛山(111.70,33.70，主峰群老君山/白云山/尧山 2217 m)、桐柏山(113.40,32.36，太白顶 1140)、大别山(115.02,31.62，金刚台 1584)、崤山(111.45,34.30)、熊耳山(111.50,34.05，全宝山 2094)、外方山(112.45,33.95)、小秦岭(110.65,34.45，老鸦岔垴 2414，河南最高峰)。邙山因低丘且洛阳/郑州标签密集已放弃。

### 2.2 代码改动（通过一次性补丁 `build_hn/_patch_spots_ranges.py` 应用，已执行，勿重跑）
- `build_hn\make_spots_hn.py`（22,110 B，sha256 `71fb3231…85ef`）
  - 新增 `EXTRA = build_hn/extra_hn_spots.json` 与 `EXTRA` 合并循环：`source="extra"`、`lvConf="high" if level else "low"`、名称直接用原名不经 `clean_name`（防「南阳府衙」被剥成「府衙」）、坐标不做 GCJ→WGS 转换（已是 WGS84）；
  - `add(rec, near_only=False)`：`near_only` 记录只在**同名**或「**同城且 <8 km 且两侧 norm_key 都 ≥3 字的包含关系**」时判重，解决两类误杀：跨城子串（「古灵山」被信阳「灵山」拦）、norm_key 剥掉「博物馆」后变成 2 字城市名（「洛阳博物馆」→「洛阳」被同城其它「洛阳…」拦）；
  - `meta.merge.sources` 追加 extra 来源说明。
- `build_hn\build_html_hn.py`（6,705 B，sha256 `a2e42f87…ea72`）：读取 `data_hn/ranges.json` 注入 `window.__RANGES=`，打印 `| ranges N`。
- `build_hn\app.js`（142,707 B，sha256 `76f3a5e6…fc51`，BOM+CRLF 原样保留）：
  - 顶部新增 `const RANGES = window.__RANGES || [];`；
  - `addIsoLabel(kind,text,u,v,icon,opts)` 支持 `opts.cls` / `opts.title`；`range` 标签 `zIndex=7`（普通山名 6）；
  - `buildPeakLabels()` 开头遍历 `RANGES`：`uvOfLonLat` → `maskAt>0.5` 跳过 → 以 `kind='peakname'`、`cls='range'`、`title=别名 · 主峰/海拔 · 说明` 生成标签；`peakLabelStats` 新增 `ranges` 计数；
  - `NAME_FIX` 增加运行时显示名兜底：`'府衙':'南阳府衙'`、`'北湖':'睢县北湖'`、`'龙湖':'淮阳龙湖'`、`'博物院':'河南博物院'`；
  - `window.__app.layers` 新增 `ranges {present,total,on,list}`，`peaks.labels()` 返回增加 `cls`。
- `build_hn\app.css`（20,778 B）：新增 `.lbl.peakname.range{font-size:13px;letter-spacing:2px;padding:3px 10px;…}`（比山名景区标签略大更醒目；悬停/去重/开关沿用 `.lbl.peakname` 机制）。
- `build_hn\index_template.html`（11,961 B）：图层面板「山名标签」说明改为「嵩山 / 太行山 / 伏牛山 等山系，及老君山 / 白云山 等山岳景区名」。
- 辅助脚本（一次性，留作审计证据）：`build_hn\_patch_spots_ranges.py`、`build_hn\_check_songshan.mjs`。

## 3. 构建产物与验收结果（数值均从盘上回读）

- `G:\SH_tripmap\hntripmap.html`：**12,014,664 B**，sha256 `7fb7ba3cc35940a6f42010a6b1e4c20863523466b441cd617d6b5c2e9d1d58d9`；仍是单文件自包含 HTML（占位符 `/*CSS*/ /*DATA*/ /*THREE*/ /*APP*/`），依赖仅 three.js。
- `G:\SH_tripmap\data_hn\spots.json`：**122,552 B**，sha256 `46820c5f…9651`；**245 条景区**（188 + 57 全部合并，0 丢失），18 地市，等级 5A 23 / 4A 150 / 3A 34 / 2A 9 / 无 29；tier A18 / B93 / C96 / D38。
- 简称校验：`build_hn\logs\shortnames.log` → 总景点 245，应剥未剥 0 / 剥坏了 0 / 该保留被剥 0，**VERDICT = OK**。
- 河南探针：`node build_hn\probe_hn.mjs` → READY true，spots 245，cities 18，pinsVisible 149，consoleErrors 0 / pageErrors 0；`layers.peaks = {mountains:45, named:51, alt:8, ranges:9}`；`layers.ranges = {present:true, total:9}`；`forbid [] | mustMiss []`；截图 `build_hn\logs\hn_default.png`、`hn_default_sat.png`。
- 冒烟探针：`build_hn\logs\probe_smoke.log` → **PASS 7 / FAIL 0，ALL PASS**（四个图层开关、#lvLegend、默认相机、projectGeo 投影 5/5）。
- 山系标签专项核对：`build_hn\logs\songshan_check.json` + `build_hn\logs\hn_songshan_check.png` → DOM 中 9 个 `.lbl.peakname.range` 全部 `display:block / visibility:visible / opacity:1 / z-index:7`，**「嵩山」标签存在**（`title`: 中岳嵩山 · 主峰 峻极峰 · 1492 m · 五岳之中岳…；rect x=685,y=326,69×25）。开关 `#lyPeakName` 在 `tick()` 中按 `l.kind === 'peakname' && !state.peakNameOn` 隐藏，山系与山名共用同一开关（`set(false)` 后下一帧生效；一次性脚本里未等帧所以读到 block，属检测时序，不是失效）。

## 4. 已知事实 / 未核验项

- 山系标签与山名景区标签自动参与 `dedupeLabels` 去重（peakname rank 0 优先），默认全景视图 51 条 named 中含 9 条山系；pinsHidden 96 是全景缩放下的既有隐藏行为。
- 探针 `marginsOut: 1`（红旗渠 y=20，margin 20）为本轮改动之前就存在的既有限制，未处理。
- **未核验**：57 条新增景区坐标与 A 级等级为手工整理，未联网逐条核实；9 条山系主峰海拔来自常识（峻极峰 1492、老鸦岔垴 2414、全宝山 2094、金刚台 1584、太白顶 1140、老君山 2217 等），未联网核验；未做肉眼观感复核（仅无头 Edge + SwiftShader 截图）。
- 未提交、未推送、未部署。git HEAD 仍为 `3633cd9`；`build_hn/`、`data_hn/`、`hntripmap.html`、`docs/` 均未跟踪。
- `build_hn/apply_hn_patch.py` 与 `build_hn/_patch_spots_ranges.py` 均为一次性补丁，后续直接改 `build_hn/app.js`、`app.css`、`index_template.html`、`make_spots_hn.py`、`build_html_hn.py`。

## 5. 复现命令（工作目录 `G:\SH_tripmap`，PowerShell 7）

```powershell
python -X utf8 build_hn\make_spots_hn.py
python -X utf8 D:\Users\Duanyi\.minimax\skills\tripmap\scripts\check_shortnames.py --spots data_hn/spots.json --out build_hn\logs\shortnames.log
python -X utf8 build_hn\build_html_hn.py
node build_hn\probe_hn.mjs
node D:\Users\Duanyi\.minimax\skills\tripmap\scripts\probe_smoke.mjs --html file:///G:/SH_tripmap/hntripmap.html --out build_hn\logs\probe_smoke.log
node build_hn\_check_songshan.mjs
```

## 6. 下一步建议

1. 如需继续补充景区：优先从官方 A 级名录重新采集（当前仅 162+57 条来源），可把新增条目并入 `extra_hn_spots.json` 或新建采集脚本；
2. 对 `extra_hn_spots.json` 与 `ranges.json` 的坐标/海拔/等级做在线来源核验；
3. 如需山系更醒目：可在 `app.css` 的 `.lbl.peakname.range` 调整配色/字号，或按缩放级别分级显示；
4. 如需交付：再跑一次全链验证后提交 `build_hn/` `data_hn/` `hntripmap.html` `docs/`（未获用户要求前不提交、不部署）。
