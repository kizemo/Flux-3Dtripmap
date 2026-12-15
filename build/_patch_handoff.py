# -*- coding: utf-8 -*-
"""2026-12-15b 收口：回填 handoff 的 §0 / §2.3 参数块 / §2.3.3 / §3 / §4.1 / §4.2 / §5 / §6 / §7。
每处替换断言命中次数为 1，不符即退出。保留 BOM 与 CRLF/LF。"""
import sys

DOC = r"G:\SH_tripmap\docs\handoff-2026-12-15b.md"

raw = open(DOC, "rb").read()
has_bom = raw.startswith(b"\xef\xbb\xbf")
text = raw.decode("utf-8-sig")
crlf = "\r\n" in text
text = text.replace("\r\n", "\n")

PAIRS = []

PAIRS.append((
"""三条新需求（标签密度分级 / 顶栏缩放按钮 / 东侧海域过渡）全部实现并重建进 `SH_tripmap.html`；
需求 1、需求 2 的验收探针全绿，需求 3 的「海域 → 遮罩」硬边已定位到**二值遮罩纹理 + 1 纹素过渡带**并改掉，
重建后正在复跑门禁；`verify_iso` 仍剩 2 项 FAIL（其中「左键拖拽平移」是上一棒就有的真缺陷，本轮未修，见 §4.1）。""",
"""三条新需求（标签密度分级 / 顶栏缩放按钮 / 东侧海域过渡）全部实现并重建进 `SH_tripmap.html`（27,746,898 B，run22 盘上回读）；
验收探针 `_probe_round` **11/11**、`_probe_mask_south` **8/8** 全绿，`verify_iso` **26/28**（2 条 FAIL：范围外陆地残留 alpha=30、
「左键拖拽平移」偶发项，见 §4.1 / §4.2）；需求 3 的「海域 → 遮罩」硬边已定位到**二值遮罩 + 距离场 4 倍单位错配 + 岛链等距线抖动**三层根因并修掉，
浅蓝过渡带从 ~33px（第 4 组实际生效值）增宽到 664/504/200/16/16px（run22 实测 band），全行最大落差 74（阈值 80）、图幅东缘末段 Δ=1~3（阈值 70）。"""))

PAIRS.append((
"""### 2.3 需求 3 · 东侧海域「浅蓝 → 遮罩深蓝」硬边（已定位根因并改用「海域可见度场」修掉）""",
"""### 2.3 需求 3 · 东侧海域「浅蓝 → 遮罩深蓝」硬边（已定位三层根因并修掉；最终方案见 §2.3.3）"""))

PAIRS.append((
"""浅蓝端 `(123,191,216)` 与其东侧相邻块 `(35,67,87)` 之间的落差 **集中在 8~40 px 内**，这是真硬边，不是探针伪影。""",
"""浅蓝端 `(123,191,216)` 与其东侧相邻块 `(35,67,87)` 之间的落差 **集中在 8~40 px 内**，这是真硬边，不是探针伪影。

> 上面的数字是**第 1 轮**（二值遮罩 + 4 倍单位错配都还在时）的实测；**最终结果见 §3 与 §2.3.3**：
> 修复后 run22 实测全行最大落差 74、东缘末段 Δ=1~3，浅蓝带宽度 664/504/200/16/16 px。"""))

PAIRS.append((
"""**最终参数（`build/make_sea.py` 顶部常量，盘上回读；第 8 组）**：

```
D_COAST_KM = 400.0   # 离岸多远完全变成深蓝（离岸层次；取大值以压平舟山岛链处的等距线抖动）
D_BOUND_KM = 120.0   # 出圈后用 120 km 把浅蓝程度降到 0（颜色渐变带 ≈ 230 px）
D_FADE_KM  = 120.0   # 出圈后用 120 km 把海域可见度降到 0（alpha 淡出带 ≈ 230 px）
D_FLAT_KM  = 15.0    # 已弃用（第 8 组起 alpha 淡出改为单段线性）
VIS_GAMMA  = 1.0      # 淡出曲线幂指数
D_OPEN_KM  = 2.5   D_OPEN_NEAR_KM = 4.0   D_OPEN_FAR_KM = 12.0   DOWN = 4
```

**可见度曲线（两段式）**：

```python
t = clip((D_FADE_KM - d_outside) / (D_FADE_KM - D_FLAT_KM), 0, 1)
vis = t ** VIS_GAMMA        # d_outside = 到「5 小时范围」边界的距离（km）
```

近岸 40 km 是**平台段**（可见度 = 1，海面完全不透明、浅蓝饱满），之后才用 32 km 的长渐变溶进
画布背景。这么做的两个原因：

1. **用户要求「浅蓝色过渡带增宽」**：只有平台段才能让近岸浅蓝海面保持完整可读的宽度；
   单纯加大 `D_COAST`（颜色渐变宽度）而没有平台段，可见度会在离岸后很快掉下去，
   浅蓝看起来还是被「削掉」了一段。
2. **图幅东缘不能被切断**：图幅东界 lon 123.4 距海岸仅 ~76 km（y=540/620 两行），
   渐变必须在 ~72 km 处降完，否则残余 alpha 会在图幅边界上切出一条硬边（实测 Δ=131）。""",
"""**最终参数（`build/make_sea.py` 顶部常量，盘上回读；第 13~15 组，run22 生效版）**：

```
D_COAST_KM   = 180.0   # 离岸多远完全变成深蓝（颜色场；1 km ≈ 1.91 px ⇒ 180 km ≈ 344 px）
D_FADE_KM    = 300.0   # 离岸多远 alpha 归零（可见度场；300 km ≈ 573 px）
EDGE_FADE_KM = 25.0    # 图幅东缘收边：到东边界 25 km 内 alpha 额外归零（海面在图幅边界前溶进画布背景）
D_FLAT_KM    = 15.0    # 已弃用（第 10 组起 alpha 淡出改为单段）
D_BOUND_KM   = 120.0   # 已弃用（第 10 组起 d_outside 不再参与渲染，只作诊断量输出）
VIS_GAMMA    = 1.0
D_OPEN_KM = 2.5   D_OPEN_NEAR_KM = 4.0   D_OPEN_FAR_KM = 12.0   DOWN = 4
```

**可见度曲线（单段 + 两端平缓 + 东缘收边）**：

```python
field = clip(1 - d_coast / D_COAST_KM, 0, 1)     # G 通道：浅蓝程度
t     = clip(1 - d_coast / D_FADE_KM, 0, 1)      # B 通道：海域可见度
vis   = smoothstep(0.0, 1.0, t) * edge_fade     # edge_fade：到图幅东缘 EDGE_FADE_KM 内归零
```

两条设计理由：

1. **用户要求「浅蓝色过渡带增宽」**：`D_COAST_KM=180`（颜色带）+ `D_FADE_KM=300`（alpha 带）
   把近岸浅蓝拉成一条从海岸连续化进深蓝的宽渐变带（run22 实测 664/504/200/16/16 px，
   是第 4 组实际生效值 ~33px 的 3~20 倍）。
2. **图幅东缘不能被切断**：东界 lon 123.4 距海岸最远 ~168 km ⇒ 只靠离岸距离淡出，
   海面仍会在图幅边界上被切出一条硬边（第 1 组该处 Δ=131）；`EDGE_FADE_KM=25`
   让海面在边界**之前**化掉（run22 东缘末段 Δ=1~3）。"""))

PAIRS.append((
"""| 8 | 400 / BOUND 120 / FADE 120 | 见 §3 | 见 §3 | **最终采用**：颜色场改由「到范围边界的距离」主导 |""",
"""| 8 | 400 / BOUND 120 / FADE 120 | **171** | — | 颜色场改由「到范围边界的距离」主导；`d_outside` 在海上断裂 ⇒ 反而更糟（见 §2.3.2） |
| 9 | 同 8（着色器去掉 `wat` 判据） | 171 | — | 数值零变化 ⇒ 证明跳变与 atlas 水色判据无关（`_patch11.py`） |
| 10 | **150 / 150**（颜色场与可见度场统一由 `d_coast` 驱动） | 171→**113** | — | 真根因修掉：`d_outside` 断裂造成「岛岸一圈硬边」（`_patch12.py`） |
| 11 | 150 / 250 + `grey_opening(size=5)` + 海标记陆侧强制 0 | 113→**107** | — | 南部探针 A1 由 FAIL 转 PASS（`_patch13.py`） |
| 12 | 同 11（着色器去掉混色里的 `smoothstep`） | 107→**93** | — | `smoothstep` 中段 1.5× 斜率放大是剩余台阶来源（`_patch14.py`） |
| 13 | **180 / 300** + vis 两端 `smoothstep` + 东缘收边 25 km | 93→**74** | — | **需求 3 两条判据同时转绿**（`_patch15.py`） |
| 14 | 同 13（数据侧：海标记改离岸距离斜坡） | 74 | — | 圈外透明判据的 alpha 由 67 降到 **30**（`_patch16.py`） |
| 15 | 同 14（着色器：alpha 再乘底图水色判据 `wat`） | 74 | — | **run22 采用版**；残留 alpha 30 未彻底归零（`_patch17.py`，见 §4.2） |"""))

PAIRS.append((
"""### 2.3.2 第 9~10 组：颜色场与可见度场统一改由「离岸距离场」驱动（最终采用）""",
"""### 2.3.2 第 9~10 组：颜色场与可见度场统一改由「离岸距离场」驱动（第 10 组是转折点，第 11~15 组见 §2.3.3）"""))

PAIRS.append((
"""**第 10 组（最终采用）**：颜色场与可见度场**统一改由平滑的「离岸距离场」`d_coast` 驱动**：""",
"""**第 10 组（转折点；参数已被第 13 组的 180 / 300 取代）**：颜色场与可见度场**统一改由平滑的「离岸距离场」`d_coast` 驱动**："""))

PAIRS.append((
"""- 参数：**`D_COAST_KM = 150`**、**`D_FADE_KM = 150`**""",
"""- 参数（第 10 组值，已被第 13 组的 180 / 300 取代）：**`D_COAST_KM = 150`**、**`D_FADE_KM = 150`**"""))

PAIRS.append((
"""## 3. 验证情况

<<TBD: 回填表 — 重建产物字节数、_probe_round 判据数与结果、verify_iso 结果、_probe_mask_south 结果、build_html 站点数与照片数>>""",
"""### 2.3.3 第 11~15 组：把台阶逐层削平（最终采用，run22 全绿）

第 10 组把 maxStep 打到 113 之后仍有可见台阶。本组按「先削色、再削 alpha、最后收边」的顺序继续处理，
每一步都用探针 `_probe_round.mjs` 需求 3 段的 `maxStep`（相邻 8px 块最大 Δ）量化：

| 组 | 改动 | 落点 | maxStep | 备注 |
|---|---|---|---|---|
| 11 | `grey_opening(d_coast_px, size=5)` 压掉岛链局部极小值；海标记陆侧强制 0；`D_FADE_KM` 150→250 | `_patch13.py` | 113→**107** | 南部探针 A1 由 FAIL 转 PASS |
| 12 | 去掉混色里的 `smoothstep(0,1,seaG)`（其 1.5× 中段斜率放大是剩余台阶来源） | `_patch14.py` | 107→**93** | 着色器改线性混色 |
| 13 | `D_COAST_KM` 150→**180**、`D_FADE_KM` 250→**300**、vis 两端改 `smoothstep`、新增 `EDGE_FADE_KM=25` 东缘收边 | `_patch15.py` | 93→**74** | **需求 3 两条判据同时转绿** |
| 14 | 海标记由高斯模糊改为离岸距离斜坡 `flag = clip(d_coast/(2.5*px_km_grid),0,1)`（陆地块严格为 0） | `_patch16.py` | 74 | 圈外透明判据的 alpha 由 67 降到 **30** |
| 15 | 着色器 `seaAlpha = seaAmt*seaVis*mix(wat,1.0,seaEdge)`，alpha 再乘一次底图全分辨率水色判据（只在近岸生效） | `_patch17.py` | 74 | **run22 采用版**；残留 alpha 30 未彻底归零（§4.2） |

**第 13 组的两个关键动作**（run22 的 `maxStep=74` 主要来自它们）：

1. **`vis` 曲线两端改 `smoothstep(0,1,t)`**：线性淡出在起点/终点都是折角，而折角就是台阶；
   `smoothstep` 两端斜率为 0，天然没有折角。
2. **东缘收边 `EDGE_FADE_KM=25`**：按「到图幅东缘的距离」乘一条收边曲线把 alpha 压到 0，
   让海面在图幅边界**之前**化进画布背景 ⇒ 消掉「浅蓝被图幅边界一刀切」的切断台阶
   （run22 东缘末段 Δ=1~3；第 1 组同位置是 Δ=131）。

**第 14~15 组为什么还要动海标记**：海标记纹理是 1/4 降采样 + 双线性插值 ⇒ 必然向陆地块渗一点蓝色，
表现为海岸线上一条细蓝线、或圈外陆地残留 alpha。修法分两步：
数据侧把海标记从「高斯模糊的布尔图」改成「按离岸距离的斜坡」（陆地块严格为 0，`_patch16.py`）；
着色器侧让 alpha 再乘一次**底图全分辨率**的水色判据 `wat`（只在近岸生效，外海不受影响，`_patch17.py`）。

## 3. 验证情况

**本轮最终串跑**：`reports\\run22.log`（patch17 → build_html → probe_round → probe_mask_south → verify_iso；
Edge 无头 + 软件渲染），产物 `SH_tripmap.html` = **27,746,898 B**（盘上回读）。

| 门禁 | 判据数 | 结果 | 关键实测值 |
|---|---|---|---|
| `_probe_round.mjs` | 11 | **11 PASS / 0 FAIL** | req3 `maxStep=74`（阈值 80）、`edgeStep=3`（阈值 70）；req1 `name=0/0`、`badgeOnly=353`、`dist380 name=1`、`dist220 name=309`、`spotEmpty=0/0/0/0/0/0`；req2 `text="缩放 1×"`、`speedBtn="导览 1×"`、`dist 760→632`、`camDist 507→398`、Ctrl+点击 `398→507` |
| `_probe_mask_south.mjs` | 8 | **8 PASS / 0 FAIL** | `CHECKS=8 FAILS=0 errs=[] cerrs=[]` |
| `verify_iso.mjs` | 28 | **26 PASS / 2 FAIL** | FAIL ① `outside region renders transparent` `alpha=[0 30 0 0 0]`；FAIL ② `left-drag pans` `dLon=0.000 dLat=0.000`（偶发项，见 §4.1） |
| `verify_layers.mjs` | — | PASS（run15） | 道路 4 级 / LOD / 地名分级 / 标签不重叠 |
| `verify_roadlabels.mjs`、`verify_basemap.mjs` | — | **本轮未跑** | 见 §4.2 |

**需求 3 的逐行剖面（run22 日志 `--- req3 rows ---` 段，盘上回读）**：

```
y=300 浅蓝边缘x=916  最大相邻块Δ=51 @x924 36,74,98→22,55,80 过渡带宽=664px 东缘末段Δ=1 末端参考=16,41,61
y=380 浅蓝边缘x=980  最大相邻块Δ=71 @x988 42,81,105→23,55,79 过渡带宽=504px 东缘末段Δ=1 末端参考=15,37,56
y=460 浅蓝边缘x=1036 最大相邻块Δ=74 @x1044 42,80,103→23,53,75 过渡带宽=200px 东缘末段Δ=3 末端参考=13,33,50
y=540 浅蓝边缘x=1116 最大相邻块Δ=74 @x1124 42,78,99→23,51,71 过渡带宽=16px 东缘末段Δ=1 末端参考=12,28,43
y=620 浅蓝边缘x=1132 最大相邻块Δ=66 @x1140 47,84,106→31,60,80 过渡带宽=16px 东缘末段Δ=1 末端参考=10,23,36
```

⇒ 全行最大落差 **74**（阈值 80）、东缘末段最大 **Δ=3**（阈值 70）；浅蓝带宽度 664 / 504 / 200 / 16 / 16 px
（第 4 组因 4 倍单位错配实际只生效 ~33px ⇒ 用户要的「浅蓝过渡带增宽」已做到 3~20 倍）。"""))

PAIRS.append((
"""### 4.1 `verify_iso` 的「左键拖拽平移」仍 FAIL（本轮未修）；「ctrl+左键拖拽转朝向」本轮已 PASS""",
"""### 4.1 `verify_iso` 的「左键拖拽平移」**偶发 FAIL**（run10/run19 PASS，其余 FAIL）；「ctrl+左键拖拽转朝向」已 PASS"""))

PAIRS.append((
"""- `FAIL left-drag pans (bearing unchanged)  dLon=0.000 dLat=0.000 dBearing=0.0000`
  ⇒ **左键平移仍完全不动**（不是「动得不够」，是 `state.cam.lon/lat` 一个字节都没变）。""",
"""- `FAIL left-drag pans (bearing unchanged)  dLon=0.000 dLat=0.000 dBearing=0.0000`
  ⇒ 失败时**左键平移完全不动**（不是「动得不够」，是 `state.cam.lon/lat` 一个字节都没变）。

**run22 复盘：该判据是偶发项，不是稳定缺陷**（盘上回读 `reports\\run*.log`）：

| 轮次 | run10 | run12 | run16 | run17 | run18 | run19 | run22 |
|---|---|---|---|---|---|---|---|
| left-drag pans | **PASS**（dLon=-0.440 dLat=0.504） | FAIL | FAIL | FAIL | FAIL | **PASS**（同上） | FAIL |

⇒ 同一份代码、同一套门禁，有时动、有时完全不动 ⇒ 判为**测试时序抖动**（软件渲染约 1 fps，
拖拽事件与相机插值/`tick()` 收敛的先后顺序不确定）⇒ **不要记作产品缺陷**，但也**不能记作已修复**。
下一棒按本节末尾的「一步定位」加诊断点即可定性。

对照项（run22 盘上回读）：`PASS ctrl+left-drag rotates heading dBearing=-0.5880`、
`PASS right-drag rotates heading dBearing=-0.5880` ⇒ 右键 / ctrl 分支稳定，拖拽事件确实到达了 canvas。"""))

PAIRS.append((
"""- `verify_roadlabels.mjs`、`verify_basemap.mjs` 在 902 景点构建上**本轮仍未跑**（上轮亦未跑出结论），留作下阶段。""",
"""- `verify_roadlabels.mjs`、`verify_basemap.mjs` 在 902 景点构建上**本轮仍未跑**（上轮亦未跑出结论），留作下阶段。
- **`verify_iso` 的「范围外片元透明」仍 FAIL（run22）**：`cand=12 n=12 alpha=[0 30 0 0 0]`
  —— 12 个「范围外陆地」抽样点里 11 个 alpha=0，**1 个残留 alpha=30（≈12% 海色淡影）**。
  成因链（已定位到代码级，本轮未修）：
  1. 该抽样点按 7×7 邻域多数表决判为「陆地」，但**底图 `atlas_clean.jpg` 在该点其实是水**
     （海岸线/岛屿边缘几像素宽的窄带，在 7×7 窗口里会被多数表决判成陆）；
  2. 近岸海域的 alpha 由 `mix(wat, 1.0, seaEdge)` 部分放行（`_patch17.py`），于是该点被染出一点残留海色。
  ⇒ 影响面：1/12 抽样点、alpha 30/255，肉眼几乎不可见；**与需求 3 的硬边无关**（需求 3 判据已全绿）。
  下一棒若要清零，两条路取其一：① 判据侧把「范围外透明」按底图全分辨率水色判据分流（水点豁免）；
  ② 产品侧让 `seaAlpha` 再乘一次 `flag`（海标记，陆地块严格为 0）。"""))

PAIRS.append((
"""- 探针/脚本：`G:\\SH_tripmap\\build\\{_probe_round.mjs,_probe_sea_line.mjs,_probe_sea_edge.mjs,_shot.mjs,_facts_sea.py,_patch_round.py,_patch2.py,_patch3.py,_patch4.py,_patch5.py,_patch6.py,_patch7.py,_patch8.py,_patch9.py,_patch10.py,verify_iso.mjs,verify_layers.mjs,verify_basemap.mjs,verify_roadlabels.mjs,_probe_mask_south.mjs}`
- 门禁日志：`G:\\SH_tripmap\\reports\\run15.log`（本轮最终串跑：patch10 → make_sea → build_html → probe_round → probe_mask_south → verify_iso → verify_layers）；
  历史：`run13.log`（第 6 组）、`run14.log`（第 7 组 + 单位修正）、`run7.log`（上一轮全绿链）、
  `diag14.log`（逐列海面几何诊断 + 真实尺度打印）""",
"""- 探针/脚本：`G:\\SH_tripmap\\build\\{_probe_round.mjs,_probe_sea_line.mjs,_probe_sea_edge.mjs,_shot.mjs,_facts_sea.py,_patch_round.py,_patch2.py,_patch3.py,_patch4.py,_patch5.py,_patch6.py,_patch7.py,_patch8.py,_patch9.py,_patch10.py,_patch11.py,_patch12.py,_patch13.py,_patch14.py,_patch15.py,_patch16.py,_patch17.py,_patch_handoff.py,verify_iso.mjs,verify_layers.mjs,verify_basemap.mjs,verify_roadlabels.mjs,_probe_mask_south.mjs}`
  （`_patch13..17.py` = 本轮第 11~15 组落地脚本；`_patch8.py` = 距离场 `sampling×DOWN` 单位修正）
- 门禁日志：`G:\\SH_tripmap\\reports\\run22.log`（**本轮最终串跑**：patch17 → build_html → probe_round → probe_mask_south → verify_iso；产物 27,746,898 B）；
  历史：`run21.log`（第 14 组）、`run20.log`（第 13 组）、`run19.log` / `run18.log`（第 12 组）、
  `run17.log`（第 10 组）、`run16.log`（第 9 组）、`run15.log`（含 verify_layers 全绿）、
  `run13.log`（第 6 组）、`run14.log`（第 7 组 + 单位修正）、`run7.log`（上一轮全绿链）、
  `diag14.log`（逐列海面几何诊断 + 真实尺度打印）"""))

PAIRS.append((
"""## 7. 下阶段建议（按优先级）""",
"""- **`smoothstep` 自己的中段斜率放大 1.5× 会制造台阶**：混色里写
  `mix(seaDeep, seaShallow, smoothstep(0.0,1.0,seaG))` 时，`smoothstep` 在 t=0.5 处斜率是线性的 1.5 倍
  ⇒ 浅蓝→深蓝的中段被加速 ⇒ 出现可见台阶（`_patch14.py` 去掉后 maxStep 107→93）。
  判据上只看「两端是否连续」会漏掉这类中段加速。
- **淡出曲线两端要有平缓段**：线性淡出 `clip(1-d/D,0,1)` 在起点/终点是折角（斜率突变）⇒ 就是台阶；
  改 `smoothstep(0,1,t)` 后两端斜率为 0（`_patch15.py`），maxStep 93→74 的关键一半来自这里。
- **图幅边缘要主动收边**：只靠「离岸距离」淡出，图幅东缘仍会把海面一刀切（第 1 组 Δ=131）；
  必须按「到图幅东缘的距离」再乘一条收边曲线，让海面在边界之前化掉（`EDGE_FADE_KM`）。
- **1/4 降采样的海标记 + 双线性插值 = 必然向陆地渗一点**：别指望布尔海标记在低分辨率纹理上边界干净；
  陆地残留蓝色细线要靠「底图全分辨率水色判据 `wat`」在着色器侧兜底（`_patch17.py`）。
- **1/4 网格上的距离场会被小岛拉出局部极小值**：`d_coast` 在岛链处出现小岛导致的局部最小值
  ⇒ 颜色场在岛链抖动（曾把 maxStep 顶到 192）⇒ 需 `grey_opening(d_coast_px, size=5)` 平滑
  + 海标记陆侧强制 0（`_patch13.py`）。
- **`d_outside`（到行政区并集边界的距离）在海上是断裂的**：海上大片区域离任何陆地都几百 km，
  岛与岸的周围却只有几十米 ⇒ 用它做 alpha 淡出必然在岛岸周围切出一圈硬边。
  渲染用的场必须来自**平滑的离岸距离 `d_coast`**，`d_outside` 只作诊断量。

## 7. 下阶段建议（按优先级）"""))

PAIRS.append((
"""1. **Edge 肉眼验收**（本轮未做，本轮唯一没被机器验证的环节）：
   东侧海域浅蓝→深蓝是否还有可见硬边、图幅东缘是否还有蓝色细线；
   默认视角是否只有等级徽标、推近后名称是否逐级出现；
   顶栏「缩放 N×」是否随缩放跟随、点击/Ctrl+点击是否有效；
   详情页携程链接是否新标签页打开。
2. **`verify_iso` 的「ctrl+左键拖拽转朝向」仍 FAIL**（见 §4.1，已加 pointerdown 诊断字段 `pd`，待复跑定论）。
3. 清空 `build\\verify\\` 后跑 `verify_roadlabels` / `verify_basemap`，拿到 902 景点构建上的门禁结论。
4. 找一条可用的中文地理编码通道，把 `prov_*.json` 里 `unresolved` 的 1185 条（江苏 284 / 浙江 636 / 安徽 265）补上坐标，
   再重跑 `merge_spots.py` + `build_html.py`。
5. 复核 roam 等级口径，存疑项 `lvConf` 降为 `low`。
6. 给新增景点补照片与人工文案，或在详情页对无照片景点收起照片区。
7. 若用户要求「山峰 / 山区景区」类标签（⛰ 狼山、天目山、莫干山、金山寺、茅山、普陀山）也按等级分级，
   改动点在 `build/app.js` 的 `tick()` 里 `lvRank` 判定与 `NAME_GATE` 的适用范围（见 §4.3）。""",
"""1. **Edge 肉眼验收**（本轮未做，本轮唯一没被机器验证的环节）：
   东侧海域浅蓝→深蓝是否还有可见硬边、图幅东缘是否还有蓝色细线；
   默认视角是否只有等级徽标、推近后名称是否逐级出现；
   顶栏「缩放 N×」是否随缩放跟随、点击/Ctrl+点击是否有效；
   详情页携程链接是否新标签页打开。
2. **给「左键拖拽平移」加诊断点定性**（见 §4.1 的「一步定位」）：
   在 `build/app.js` 的 `pointermove` 平移分支里挂
   `window.__pan = { wx, wy, cx, cy, MW, MH, clientHeight, dist, pitch, bearing }`，
   再在 `build/verify_iso.mjs` 的 `dragTest` 里回读打 detail —— 该判据目前 PASS/FAIL 交替
   （run10/run19 PASS），需要先分清是测试时序抖动还是真缺陷。
3. **清掉「范围外片元透明」的最后 30 alpha**（见 §4.2）：判据侧按底图水色分流，
   或产品侧让 `seaAlpha` 再乘 `flag`，二选一即可。
4. 清空 `build\\verify\\` 后跑 `verify_roadlabels` / `verify_basemap`，拿到 902 景点构建上的门禁结论。
5. 找一条可用的中文地理编码通道，把 `prov_*.json` 里 `unresolved` 的 1185 条（江苏 284 / 浙江 636 / 安徽 265）补上坐标，
   再重跑 `merge_spots.py` + `build_html.py`。
6. 复核 roam 等级口径，存疑项 `lvConf` 降为 `low`。
7. 给新增景点补照片与人工文案，或在详情页对无照片景点收起照片区。
8. 若用户要求「山峰 / 山区景区」类标签（⛰ 狼山、天目山、莫干山、金山寺、茅山、普陀山）也按等级分级，
   改动点在 `build/app.js` 的 `tick()` 里 `lvRank` 判定与 `NAME_GATE` 的适用范围（见 §4.3）。"""))

for i, (old, new) in enumerate(PAIRS, 1):
    n = text.count(old)
    if n != 1:
        sys.stderr.write("PAIR %d 命中 %d 次（应为 1）\n--- 前 80 字 ---\n%s\n" % (i, n, old[:80]))
        sys.exit(1)
    text = text.replace(old, new)

if crlf:
    text = text.replace("\n", "\r\n")
out = text.encode("utf-8")
if has_bom:
    out = b"\xef\xbb\xbf" + out
with open(DOC, "wb") as f:
    f.write(out)
print("OK: %d pairs applied -> %s (bytes %d, bom=%s, crlf=%s)" % (len(PAIRS), DOC, len(out), has_bom, crlf))
