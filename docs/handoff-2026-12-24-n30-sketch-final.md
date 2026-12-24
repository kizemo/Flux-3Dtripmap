# handoff-2026-12-24-n30-sketch-final.md

> **本文档已被 round5 取代（2026-12-24 晚）**：round5 在此基础上按用户问卷改了纸纹 / 标签 / 图钉 / 手绘路网降密，
> 终态见 `docs/handoff-2026-12-24-n30-sketch-round5.md`。
> **线上 aiec.fun 仍是本文档（round4）**；round5 已构建 / 已打包 / 门禁全绿，已提交推送、**未部署**。

## 1. 本轮结论（N30 手绘底图视图 · 全链收口）

**N30 已完成并上线。** 在「地图 / 卫星」之外新增第三底图模式「手绘」，已完成 构建 → 调参（round1–round4）→ 门禁 → 回归 → APP 重打包 → 部署 aiec.fun → 线上验收；本轮末尾按白名单提交并推送。

- **验收标准（用户拍板）**：底图级手绘（暖黄羊皮纸 + 深墨线等高线 + 赭石/土黄/褐/雪白色带），且**图钉与标签一并手绘化**。
- **作用域约束（已守住）**：手绘改动全部挂在 `body.sketch-mode` / `uSketch > 0.5` / `state.mapMode === 'sketch'` 之下，map / sat 像素与配色零改动；探针实测「切回地图后与基线色差 dist=0.00」。
- **边界与合规**：边界线几何与颜色未动；免责弹层补一句「手绘视图为风格化示意图（暖色纸感 + 墨线描边），其边界、地名与色带均为示意，不代表任何标准画法或高程数据」。

## 2. 终态实现

### 2.1 着色器与运行时（`shared/app.js`，274,140 B）

- `uSketch` uniform：`:297` 声明、`:358` 片段着色器 uniform 行、`:618` / `:621` 遮罩材质（`:627` `mix(uColor, uColorSk, uSketch)`）。
- 手绘观感参数（`:360-362`，仅 `uSketch=1` 生效，全部按 `uSketch` 加权混合）：`SK_PAPER = vec3(0.760, 0.690, 0.545)`、`SK_SAT = 0.70`。
- 手绘分支：底图染纸 `:444-445`、色带/晕渲 `:470` / `:484` / `:488` / `:500`、海域 `:538` / `:545`、**距离雾去蓝 `:564-568`**。
- **round3**：屏幕空间纸纹 + 手绘抖动墨线。
- **round4**：sketch 分支内把深蓝距离雾 `mix(col, uFog, clamp(fog, 0, 0.55))` 换成 `mix(col, vec3(0.86, 0.78, 0.62), clamp(fog * 0.22, 0.0, 0.22))`（`:568`）；map / sat 仍走原 else 分支。
- 运行时：`makeSketchTexture()` `:2679`、`desiredBaseKind()` `:2720`、`applyBaseTexture()` `:2725`（`:2734` 惰性建手绘纹理）、`setBaseMode()` `:2813`（`:2820` 置 `uSketch`）。
- 路网：`SKETCH_ROAD_STYLE` `:1782`，在 `:1928` / `:2965` / `:2993` / `:4862` 按 sketch 模式切换；rail / hsr / trail 沿用原色。
- 探针接口：`__app.layers.base` `:4954-4959`（`mode / kind / want / sat / sketch / pinSketch / sketchAsset / settle`）。

### 2.2 色带与配色（`regions/cn/region.json`，8,649 B）

- `elevSketchColor = [0.6, 0.5, 0.31]`（`:121-125`）。
- `elevSketchBands` 共 7 段（`:126` 起）：200–500 `[0.8,0.69,0.42]`、500–1000 `[0.78,0.58,0.32]`、1000–2000 `[0.64,0.43,0.24]`、2000–3000 `[0.5,0.31,0.18]`、3000–4000 `[0.41,0.26,0.19]`、4000–5000 `[0.62,0.56,0.5]`、5000–6500 `[0.94,…]`（雪白）。

### 2.3 图钉与标签手绘化

- `shared/app.css`（26,146 B）：`body.sketch-mode #app / #topbar` 背景 `:18-19`；`body.sketch-mode .lbl / .lv` `:324-342` —— 楷体系统字体栈（`STKaiti / KaiTi / 楷体 / FangSong / 仿宋 / Songti SC / serif`，离线可用）、羊皮纸标签底、深棕墨边、暖色等级徽章。
- `shared/index_template.html`（11,721 B）：`#baseSeg` 三按钮 `:27-28`（`🗺 地图 / 🛰 卫星 / 🖌 手绘`）；免责段 `:127` 补手绘说明。

## 3. 调参历程与被证伪的方向

- round1 / round2：色带权重与 `elevSketchColor` 调整（把偏绿地形拉回暖黄）。
- round3：屏幕空间纸纹 + 手绘抖动墨线。
- round4：全国总览手绘发暗。根因 = 着色器末尾深蓝距离雾 `uFog`（全国视图雾量大）叠加手绘雾把羊皮纸压成灰青；改法见 §2.1，map / sat 不变。
- **开工交接 `docs/handoff-2026-12-24-n30-sketch-base.md` 建议的「降 `uBase` / 调 `SK_PAPER` / 调 `SK_SAT`」方向经核实不成立**，已在该文档顶部加「已过时」横幅；真正杠杆 = 色带权重、`elevSketchColor`、墨线/纸纹、距离雾。
- 撤销过一次计划内改动：不改 `elevSketchBands[0][2]` / `[1][2]`（会抹掉色带分层）。

## 4. 门禁与回归

| 门禁 | 结果 |
|---|---|
| `reports/n30_probe.mjs`（线上 aiec.fun） | **20/20 PASS** |
| `reports/n30_probe.mjs`（本地 file://） | **20/20 PASS** |
| `reports/n30_style_probe.mjs`（手绘观感独立门禁） | **21/21 PASS** |
| `reports/n28_probe.mjs` | 20/20 |
| `reports/n27_probe.mjs` | 29/29 |
| `reports/n25_probe.mjs` | 23/23 |
| `reports/n7_probe.mjs` | 32/32 |
| `reports/n0_probe.mjs` | TOTAL=31 FAIL=0 |
| `reports/online_verify.mjs`（线上） | 39/39 |

n30 关键实测值：A1 三按钮 `["map","sat","sketch"]`；B1 地图基线 `kind=clean / uSketch=0`；B0 基线稳定 `d=0.00`；B3 手绘 `uSketch=1 / kind=sketch`；B4 `body.sketch-mode` + 按钮高亮；C1 手绘中心区 `r129.7 / g109.6 / b80.5`；C2 手绘 vs 地图 `dist=24.1`；C3 手绘 vs 卫星 `dist=63.0`；C4 地图 vs 卫星 `dist=50.9`；D1 手绘 motorway 芯色 `#fff3d4`；E1 切回地图 `uSketch=0 / body 类清除 / kind=clean`；E2 公路恢复 `#fff0ea`；**E3 切回后与基线 `dist=0.00`**；F1 深链 `#/region=henan/city=410200` 手绘仍生效（开封 32 图钉）；G1 全国总览手绘生效（`7809 站 · 390 城市`）；G2 全国陆地仍是羊皮纸 `litFrac 0.249 / r138.3 g113.5 b83.5 / warmFrac 0.83`；H1 console error = 0。

style 探针关键实测（21/21）：P1 基线标签未套楷体（地图模式零改动前提，字体栈 `PingFang SC / Microsoft YaHei / …`）；S2 手绘标签字体切楷体栈 `STKaiti, KaiTi, 楷体, FangSong, 仿宋, "Songti SC", serif`；S3 文字墨色 `rgb(58,36,18)`；S4 标签羊皮纸底 `rgba(247,238,212,.93)`；S5 墨线描边 `rgb(91,58,30)`；S6 等级徽标同步楷体；S7 图钉头色 `8a3f1c`（地图模式 `4d8fce`）；S9 canvas 注记补丁已安装（patched=2）；S10 免责弹层含「手绘视图为风格化示意图」；S11 同一标签区域手绘前后像素色差 `12.2`；R1–R7 切回地图后模式 / body 类 / 字体 / 标签底色 / 文字色 / 图钉头色 / 徽标字体全部还原，标签区域像素 `dist=0.00`；X1 console error = 0。

## 5. 探针改动（复现要点）

- 新增 **G2「全国总览手绘陆地仍是羊皮纸」**（亮部 `R>B+25` 且暖色占比 > 0.6；取样 x 0.30–0.72 / y 0.18–0.82，亮度 < 70 视为遮罩外/海域）。
- 线上首跑 E3 失败（`dist=19.25`，本地 0.00）。根因 = **线上懒加载分片（省级 detail / 地市分片 / 地名）陆续到达，基线拍早**，把「数据到达」误判成「模式切换残留」；E1 / E2 当时全过即已说明状态恢复正确。
- 修法：`page.goto` 超时 30 s → 120000、`__READY` 180000；基线前与回切后各加 `waitForLoadState('networkidle', { timeout: 20000 })`；新增 **B0「基线画面已稳定」**（连续两次中心色差 < 0.5 才认基线，最多 10 次 × 2 s），回切后同款稳定截图再比对。修后线上 E3 = 0.00，探针 19 → **20 项**。
- 探针与补丁解耦：手绘观感门禁独立为 `reports/n30_style_probe.mjs`（21 项），`n30_probe.mjs` 只做加法。
- 探针启动配置（沿用）：`createRequire(path.join(ROOT,'build','package.json'))` + `require('playwright-core')`；Edge `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`；args `['--allow-file-access-from-files','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars','--force-device-scale-factor=1']`；viewport 1600×950。

## 6. 产物与部署

- `dist/cn/index.html` **987,181 B**；`dist/cn/data/` **80** 个分片。
- APP：`app/dist/cn` **81** 文件与 `dist/cn` sha256 全一致；绿色版 `app/Flux-3Dtripmap-Portable-1.0.0.0.zip` **15,690,450 B**（83 条目，testzip OK）；NSIS 安装器 `app/Flux-3Dtripmap-Setup-1.0.0.0.exe` **13,111,611 B**（`makensis.exe -V2 app\native\installer.nsi`，EXIT=0）。
- 部署：`py -3 -X utf8 build/deploy_aiec.py --region cn` 上传 **81** 文件到 `/var/www/wordpress/tripmap/cn/`，部署脚本自检回执 `DEPLOY_EXIT=0`、远端 sha256 全部一致；`py -3 -X utf8 build/_purge_cf.py` 清 Cloudflare 缓存成功（`PURGE_SUCCESS=True`）。
- 线上验收：`reports/online_verify.mjs` **39/39 PASS**；线上 `reports/n30_probe.mjs` **20/20**。
- 文档小改：`README.md`（9,588 B，「两种底图」→「三种底图」含手绘说明、景点规模 7,809）、`app/README.txt`（3,168 B）。

## 7. 已知差距 / 未做 / 待用户拍板

- **最终观感需用户看图拍板**：本轮模型不能看图。`mcode-tools` 图像理解对最终截图判「看不到深墨线等高线、纯色平涂无纸纹、标签像现代黑体」，与程序化实测（楷体栈 + 羊皮纸标签底 + 像素变化）矛盾，该模型对字体/颜色等细节判断不可信；截图在 `reports/n30_shots/`、`reports/n30_style_shots/`（未入库）。
- 手绘模式下路网仍偏密，破坏写意感（未处理）。
- 缺 3D 手绘地标模型（用户未要求，未动）。
- 屏幕空间纸纹固定在屏幕上，镜头移动时不随图移动（已知取舍）。
- 未入库（与既往一致）：`app/dist/**`、zip、安装器、`reports/patch_n30_*.py`、`reports/n30_shots/`、`reports/n30_style_shots/`、`build/verify/**`（跑探针产生的脏文件）、`.workbuddy-ai/memory/*.md`。

## 8. 提交与推送

- 白名单（显式 `git add`，未用 `git add -A` / `git add .`）：`shared/app.js`、`shared/app.css`、`shared/index_template.html`、`regions/cn/region.json`、`dist/cn/index.html`、`README.md`、`app/README.txt`、`reports/n30_probe.mjs`、`reports/n30_probe.json`、`reports/n30_style_probe.mjs`、`reports/n30_style_probe.json`、`reports/pack_app.py`、`docs/plan-national-map-2026-12-20.md`、`docs/handoff-2026-12-24-n29-kaifeng-heritage.md`、`docs/handoff-2026-12-24-n30-sketch-base.md`（仅加过时横幅）、`docs/handoff-2026-12-24-n30-sketch-final.md`（本文）。
- 提交信息：`N30: 手绘底图视图（第三底图模式）——着色器/标签/图钉手绘化 + 门禁 20/20 + APP 重打包 + 部署`；提交后推送 origin（hash 见 `git log -1`）。

## 9. 下一阶段候选（均需用户授权）

1. 手绘模式路网降密 / 抽稀，提升写意感。
2. 3D 手绘地标模型（参考图为 3D 地标 + 金边标签）。
3. 纸纹改为世界空间 UV，随镜头移动。
4. 真机 GPU 帧率复测（手绘纹理 + 抖动墨线开销）。
5. 目录页登记 `cn`；`build/verify/**` 脏文件的入库或清理策略。
