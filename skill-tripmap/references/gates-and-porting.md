# gates-and-porting —— 验收门禁、部署回读与换区域迁移

> **结论句**：本项目的质量门禁是「**16 步无头探针链 + 每步一份日志 + 一份 `ALLDONE` 汇总**」，判据写死在探针里、读法只看日志正文；部署分「远端磁盘层（sha256）」与「线上表现层（剔除服务器注入后 sha256）」两层判据；换区域时**结构与常量照搬、数值与阈值必须重测**。
>
> **多区域布局（2026-12-19 P2 起）**：上海版产物路径已由 `dist/sh/index.html` 迁至 `dist/sh/index.html`；河南版为 `dist/henan/index.html`（`node build_hn/probe_hn.mjs`）；区域打包用 `python shared/build.py <code>`。下文行号/路径以 2026-12-18 上海版为基线，`_` 开头的一次性脚本未随迁；新区域按 `shared/` + `regions/<code>/` 对照执行。

---

## 0. 范围与前提

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 权威调研 | `build/_r93_skill_survey.md`（901 行） | 本文事实来源；行号以该文件记录的 2026-12-18 盘上内容为准 |
| 门禁编排 | `build/_run_gates_r93.ps1`（36 行，16 步） | 本文 §1 的唯一权威 |
| 产物 | `F:\soft\00selfmade\Flux_3Dtripmap\dist\sh\index.html`（单文件，自包含） | 探针用 `file:///` 加载；河南版 `dist\henan\index.html` |
| 探针依赖 | `build/package.json` → 仅 `playwright-core ^1.65.2` | 无 npm 打包链，探针直跑 node |
| 浏览器 | 无头 Edge（SwiftShader 软件 GL） | `build/_probe_r93.mjs:7,12-16` |
| 命令上下文 | PowerShell 7 / Windows，路径一律写全 | 下文命令可整段复制 |

> **本文件不覆盖**：数据生产管线（`make_*` / `merge_*`）、渲染分层细节、交互规范——那些在调研 §2–§7。本文件只管**门禁怎么跑、判据怎么读、线上怎么验、换区域怎么重测**。

---

## 1. 验收门禁体系

### 1.1 门禁链是怎么组织的

**结论句**：一条 `Step()` 循环把 16 个探针按固定顺序串跑，每步一个日志文件，一行汇总，最后两行 `ALLDONE` 是「跑完了」的唯一凭据。

`build/_run_gates_r93.ps1` 的骨架（引用 ≤ 3 行）：

```powershell
function Step($name, $exe, $argList, $log) {
  & $exe @argList 2>&1 | Out-File -FilePath $log -Encoding utf8
  $code = $LASTEXITCODE
```

| 环节 | 实现 | 行号 |
| --- | --- | --- |
| 探针目录 | `build\logs\gates_r93\`（`New-Item -Force` 幂等重建） | `build/_run_gates_r93.ps1:7-8` |
| 汇总文件 | `build\_gates_r93_summary.txt`（先写 `run started <ISO 时间>`） | `:6,9` |
| 单步执行 | `& $exe @argList 2>&1 \| Out-File -Encoding utf8`（stdout+stderr 合并落盘） | `:12` |
| 单步汇总行 | `"$name EXIT=$code :: $tail"`，`$tail` = 该日志**末 20 行**用 ` \| ` 连接 | `:13-15` |
| 结束标记 | 追加 `ALLDONE` 与 `ALLDONE <ISO 时间>` 两行 | `:35-36` |
| 继续策略 | `$ErrorActionPreference = 'Continue'` ⇒ **某步失败不中断后续步骤** | `:4` |
| 判据读法 | 脚本头注释明写「看日志正文里的 PASS/FAIL 计数，**不看 exit code**」 | `:3` |

**汇总完整性检查**（r93 应为 **19 行**）：

```powershell
Get-Content 'F:\soft\00selfmade\Flux_3Dtripmap\build\_gates_r93_summary.txt' -Encoding utf8 | Measure-Object -Line
Get-Content 'F:\soft\00selfmade\Flux_3Dtripmap\build\_gates_r93_summary.txt' -Encoding utf8 -Tail 2
```

r92 实测同构：18 行 = 1 头 + 15 步 + 2 行 `ALLDONE`（`build/_gates_r92_summary.txt`）。**r93 是 16 步 ⇒ 19 行**，少一行就说明少跑了一步。

**跑法**（PowerShell 7）：

```powershell
cd F:\soft\00selfmade\Flux_3Dtripmap
powershell -NoProfile -File .\build\_run_gates_r93.ps1
```

> ⚠️ 链是**串行**的，16 步里每步都要启一次无头 Edge 加载 28 MB 单文件，整链耗时以十分钟计。**不要用「汇总文件大小不再变化」当完成判据**——每步完成都会追加一行，文件大小会有平台期；唯一的完成凭据是末尾两行 `ALLDONE`（`build/_run_gates_r93.ps1:35-36`）。

### 1.2 16 步清单：各自验什么

**结论句**：16 步覆盖「需求专项 → 数据与资源 → 几何与图层 → 交互与视觉 → 遮罩算法」，每步只管一域，失败可定位到域而不是笼统的「不通过」。

| # | 步骤（脚本） | 验什么 | 关键判据（带值） | 来源 |
| --- | --- | --- | --- | --- |
| 1 | `_probe_r93.mjs` | r93 三需求：① 景区简称保留「保护区」；② 图层面板文案精简；③ 默认「俯视+全景」取景 | 加载后 `pitch≈π/2`、`isTopDown()=true`、顶栏按钮「⤒ 恢复视角」高亮、默认 `dist≥1200`、**全部景点投影落在视口内**、5A/4A 可见图钉 > 50、等级图例仍 6 行 × 6 勾选框、4 个图层开关仍在、详情文本含「自然保护区」、无「…国家级自然」截坏名、无 JS 异常 | `build/_probe_r93.mjs:88-108,130-133,155,191-200,216-219,259-260` |
| 2 | `_probe_r92.mjs` | 景区重复去重 + 山名标签悬停置顶 | 三视角「屏幕重叠完全重名组 = 0」「互含标签对 = 0」「桃花岛/普陀山可见实例 ≤ 1」；悬停后 `z-index=999`、`pointer-events=auto`、`:hover` 命中、底色 `12,48,24`；山名标签上右键拖动仍转视角；繁体残留标签 = 0 | `build/_probe_r92.mjs:97,108,113,166,188-191,207,237` |
| 3 | `_probe_r91.mjs` | 等级勾选联动 + 山名开关 + 山名真实性 + 语义配色 | 取消 5A ⇒ 5A 图钉与列表归零、4A 不受影响、**侧栏 chip / 图例行 / 面板勾选框三处状态同步**；缩放闸门保留；关山名不影响海拔；假山名消失、真山名仍在；**山名 G 通道最高 / 水系 B 通道最高 / 水系底色亮度更高** | `build/_probe_r91.mjs:78-80,103-106,134,153,168-170,197-201,217-223` |
| 4 | `_probe_r90.mjs` | 标签图标 + 飞地遮罩 + 遮罩比例 | 水系标签全带 `svg.wicon` 且有尺寸；山名/海拔带圆角三角 `svg.micon`、`stroke-linejoin=round`、文本不含 `⛰` 与海拔数字；安庆飞地全被遮、铜陵/池州仍在圈内；**遮罩范围比例 0.5685 ± 0.002** | `build/_probe_r90.mjs:77-83,113-118,152-156,158` |
| 5 | `_probe_r89.mjs` | 遮罩联动 + 标签层级 + 去重 + 携程外链 | 齐云山只留 1 条、同位置同名重复 = 0；携程链接为详情页形态（`.../55798.html`）、**无 `?keyword=` 搜索页链接**、外链表无孤儿键、**详情页覆盖率 ≥ 60%**；水系名是 `.lbl.watername` DOM 标签且挂在 `#labels` 内、DOM 数 = `stats.drawn`；遮罩开则圈外无水系名、关则出现 | `build/_probe_r89.mjs:99-101,119-124,141-146,174,182` |
| 6 | `_probe_water_topdown.mjs` | 水系资产 + 俯视相机 | 水系已注入、**湖泊 ≥ 20 / 河流 ≥ 25**；全景只放 rank0、推近放开 rank1/rank2、关开关 `drawn=0`；俯视 `pitch≈π/2`（误差 < 0.03）、按钮变「恢复视角」、俯视中点图钉仍正俯视、右键拖后 bearing 变化 > 0.05、恢复视角回原角度 | `build/_probe_water_topdown.mjs:106-108,112-113,132,142,158-159,178,191-192,202-203` |
| 7 | `verify_iso.mjs` | 几何 / 遮罩 / 地形 / 徽标 / 视角 | 无 page & console 错误；`region.present` 且 `units ≥ 20`；橙色边界带 = 0、边缘标签 = 0；**全部景点在遮罩内**；遮罩 == 区域 ∪ 界内飞地 ∪ 海岸救援带；圈内亮度 ≥ 40、圈外 alpha 中位数 = 0；`terrain.zSpan > 0.5` km、`uVex ≥ 10`、`uContour > 0`、`uMaskOn === 1`；**黄山 > 800 m、外滩 < 60 m**；12× vs 1× 夸张 `Δy ≥ 12 px`；高地暖色 ≥ 0.15 且绿 < 0.6、平原绿 ≥ 0.4；徽标/环/双环数 == 有等级景点数、5A 双环；左拖 bearing 不变、右键/Ctrl+拖 bearing 变化 > 0.05 且经度不变 | `build/verify_iso.mjs:84-85,91-92,104-105,112,359,415,427,446-449,461-462,496,530-533,572-575,656-662` |
| 8 | `verify_layers.mjs` | 公路网 + LOD + 地名 + 图层 | 公路资产存在、默认开、4 个 mesh 全可见、三角形数 == `(points-segments)·2`、图例 4 勾选框；**LOD 四档**（dist 760→仅 motorway / 600→+trunk / 430→+primary / 260→四级全出）；图例控件不与侧栏、导览条重叠；**软件 GL 帧时 `msOn < 2500`**；像素命中（motorway 开 ≥ 6、关 = 0；primary 开 ≥ 4）；取消某级不影响其它级；**地名总数 4666、省 9 / 市 48 / 县 359 / 镇 4250**；默认层级 `lv == 2`；范围外地名存在（`maskedOut > 0`）；层级 0→4 `drawn`/`ink` 严格递增；**地名零重叠**；圈外不画地名；底图默认开、关掉后设色更饱和 | `build/verify_layers.mjs:89-96,112-123,146-147,161,195-201,221,250-255,281-292,299,309,351-357` |
| 9 | `_probe_mask_south.mjs` | 遮罩南缘 A/B 组 | A1 范围外陆地 alpha = 0（海域豁免）；A2 范围内 alpha = 255；A3 遮罩区与画布背景逐像素差 ≤ 3；A4 圈内与背景明显不同；B1 丽水/台州南缘在 5 小时范围内（实测南界以北 0.03°）；B2 图幅底边范围内像素 = 0；B3 南界非水平线（最南纬度极差 ≥ 0.5°）；B4 全景下范围最南点在视口内 | `build/_probe_mask_south.mjs:202,207,213,219,222,225,227,230` |
| 10 | `_probe_road_lod.mjs` | 公路 LOD 自洽 | 各视角 visible set == 期望、ink 与可见性一致、**两帧墨迹差 = 0（自稳）**、**motorway 连通性 `hit2 ≥ 0.97`**、LOD off 时四级全画 | `build/_probe_road_lod.mjs:133-135,140,148` |
| 11 | `_probe_r80_ui.mjs` | 布局 + 空白点击 | 顶栏无导览按钮、导览条含 4 控件、旧重复按钮已删；**标签层 z-index 低于顶栏/清单/图层/详情**、`isolation:isolate`；图层栏可折叠；「全部显示」全开；详情标题 == 景点全名、携程链接形如 `/数字.html`；相机收敛；**真空白点 = 离所有图钉 > 90 px**；空白处拖动取消选中；标签上拖动不误选 | `build/_probe_r80_ui.mjs:47-50,59,61,76-77,87,104,106,136,160,176,198,231` |
| 12 | `_probe_r85_ui.mjs` | 侧栏 / 搜索 / 详情 | 5 个等级 chip；只看 5A 时图钉·导览顺序·计数同步收窄；取消筛选后计数 == 「总数 + ' 站'」；图例等级行与侧栏 chip 同步；清单可滚动、**首屏 150 → 300 → 450**；搜「古镇」命中 `0 < hit < total`、清空回到全部；详情列出最近 5 处周边且不列同名近邻；无照片景点有占位卡（高 > 100）；选中后地址栏写 `#id`；带 `#id` 打开落到该景点（相机经差 < 0.2°）；全程无 pageerror / console.error | `build/_probe_r85_ui.mjs:38,52,60,75,95-96,110-111,125-127,137,141,151,154-155` |
| 13 | `_probe_r87_fold.mjs` | 折叠按钮一致性 | 所有 `.fold-btn` 的尺寸 / 圆角 / 底色 / 描边 / 字号一致；字形只允许 `‹ › ▴ ▾ ✕` | `build/_probe_r87_fold.mjs:67-70` |
| 14 | `verify_basemap.mjs` | 底图切换 + 文本层 | 默认 `mode=map`、纹理 `clean`、`uSat=0`；**干净底图 5632 × 6656**、`asset.dark === 0` 且 `minLum > 150`、`roadFrac < 5e-4`；卫星模式 `uSat=1`、与地图亮度差 > 0.05；**卫星关公路网窗口改动 < 2%、开公路网 > 8%**；切回地图纹理 `clean`；地名文本层默认 > 0 且关掉后 WebGL 画面不变；山名标签带山形图标且不含海拔数字、**海拔标签数 < 山名标签数**；全景下山名可见数 > 0 | `build/verify_basemap.mjs:167,174-175,181,189-190,209,220,231,273-274,295-299,304` |
| 15 | `verify_roadlabels.mjs` | 路名 | 资产内联且 `total > 100`；地图模式也画路名、卫星模式生效；文字形态为 G/S+数字或中文路名；抽样窗口不透明像素 > 20；开关可逆；**公路网关 ⇒ 路名一并关**；**不与地名重叠**、5 小时范围外不画；资产含主干线编号 **G2 / G60 / G15** | `build/verify_roadlabels.mjs:78,82,90,94,101,108,113,119,138,147,154` |
| 16 | `_gate_r86_south.py` | 遮罩南缘算法（python） | ① 救援带里没有大陆延伸；② 道路救援段两端都接可见陆地且不碰被遮罩陆地；③ 温州南部遮罩区救援道路 0 px、大陆延伸 0 px；④ 救援带陆地组件（≥ 200 px）外圈不碰被遮大陆。输出 `build/logs/gate_r86_south.log`，**末行 `CHECKS=n FAILS=m`**，有 FAIL 则 `exit 1` | `build/_gate_r86_south.py:199-207` |

> **已知问题（第 10 步）**：`build/_run_gates_r93.ps1:28` 调用的是 `node $R\_probe_r80.mjs`，但 `build/` 下**只有** `_probe_r80_ui.mjs` 与 `_probe_r80_sel.mjs`，**没有 `_probe_r80.mjs`** ⇒ 该步会以「模块找不到」失败并产出空日志。r92 链跑的是 `_probe_r80_ui.mjs`（`build/_run_gates_r92.ps1:27`）。详见 §7。

### 1.3 专项探针的完整配方

**结论句**：新写一支专项探针 = 6 行环境常量 + 3 段样板（launch → 取数 → 判据输出），照抄下列骨架即可得到与既有 16 步同规格的门禁。

| 项 | 值 | 来源/用途 |
| --- | --- | --- |
| 可执行文件 | `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` | `build/_probe_r93.mjs:7` |
| 加载地址 | `file:///F:/soft/00selfmade/Flux_3Dtripmap/dist/sh/index.html` | `build/_probe_r93.mjs:8` |
| launch 参数 | `--allow-file-access-from-files --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars --force-device-scale-factor=1` | `build/_probe_r93.mjs:14-15`（同 `_probe_r92.mjs:12-13`、`_probe_r91.mjs` 等 12 支） |
| 视口 | `1600 × 950` | `build/_probe_r93.mjs:17`（`_probe_r87_fold.mjs:19` 例外，用 1440×900 + `--use-gl=swiftshader --ignore-gpu-blocklist`） |
| 加载等待 | `page.goto(PAGE, { waitUntil: 'load', timeout: 180000 })` | `build/_probe_r93.mjs:22` |
| 就绪等待 | `page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 })` | `build/_probe_r93.mjs:23`；`window.__READY = true` 由 `shared/app.js:2664` 置位 |
| 稳定等待 | `await page.waitForTimeout(2500)`（等首帧与底图落位） | `build/_probe_r93.mjs:24` |
| 帧同步 | `frames(n)`：先在页面装 `window.__probeFrames` 计数器，再用 `waitForFunction(([t0,k]) => …, [t,n])` 等 n 帧 | `build/_probe_r89.mjs:44-53` |
| 异常捕获 | `page.on('pageerror')` + `page.on('console', m => m.type()==='error')`，各截前 300 字符 | `build/_probe_r93.mjs:19-20` |
| 页面取值 | 一律走 `window.__app.*`（`state`/`pins`/`projectGeo`/`layers`/`view`/`region`/`pinScreen`/`select`/`focus`）与 `window.__SPOTS` | `shared/app.js:2571-2563`；`build/_probe_r89.mjs:59` |
| 判据输出 | 每条一行 `[PASS]/[FAIL] <断言句>  \| <细节值>`，写进日志文件 | `build/_probe_r93.mjs:33-36,266` |
| 结尾统计 | `==== 判据合计: PASS x / FAIL y ====` + `==== ALL PASS / HAS FAILURE ====` | `build/_probe_r93.mjs:263-264` |
| 退出码 | `process.exit(FAILED === 0 ? 0 : 1)` | `build/_probe_r93.mjs:269` |

**可直接复制的骨架**（新项目只需改 `EDGE` / `PAGE` / `OUT` 与判据体）：
> `PAGE` / `OUT` 里的 `F:/soft/00selfmade/Flux_3Dtripmap/...` 是**本仓库的落盘位置**，换仓库时替换仓库根即可。

```javascript
import { chromium } from 'playwright-core';
import fs from 'fs';
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///F:/soft/00selfmade/Flux_3Dtripmap/dist/sh/index.html';
const OUT   = 'F:\\soft\\00selfmade\\Flux_3Dtripmap\\build\\_rXX_probe.txt';
const browser = await chromium.launch({ executablePath: EDGE, headless: true, args: [/* 见上表 */] });
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 300)); });
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);
const L = []; let FAILED = 0, PASSED = 0;
const check = (name, cond, detail) => { L.push((cond ? '[PASS] ' : '[FAIL] ') + name + (detail ? '  | ' + detail : '')); cond ? PASSED++ : FAILED++; };
/* … page.evaluate(() => window.__app.projectGeo(lon, lat)) 取数 … */
L.push('==== 判据合计: PASS ' + PASSED + ' / FAIL ' + FAILED + ' ====');
fs.writeFileSync(OUT, L.join('\n'), 'utf8'); console.log(L.join('\n'));
await browser.close(); process.exit(FAILED === 0 ? 0 : 1);
```

**两种产物别搞混**：

| 产物 | 谁写 | 编码 | 用途 |
| --- | --- | --- | --- |
| `build\_r93_probe.txt` | 探针自己 `fs.writeFileSync(..., 'utf8')`（`build/_probe_r93.mjs:266`） | UTF-8 **无 BOM** | 专项细节全文 |
| `build\logs\gates_r93\_probe_r93.log` | 门禁链 `Out-File -Encoding utf8`（`build/_run_gates_r93.ps1:12`） | UTF-8 **有 BOM**（实测首字节 `EF BB BF`） | 门禁留档 |

### 1.4 判据写法规范

**结论句**：判据必须「一句话 + 一个可核对的细节值」，读法是**逐支探针按它自己的记法数**，绝不能用统一正则扫全部日志。

| 规范 | 要求 | 依据 |
| --- | --- | --- |
| 读法 | 看**日志正文**的 PASS/FAIL 计数，**不看 exit code**（探针失败即 exit 1，exit 1 不代表判据内容） | `build/_run_gates_r93.ps1:3`；`build/_r93_skill_survey.md:791` |
| 记法不统一 | 各支探据的 PASS 记法**不同**，必须按支数：`[PASS] `（`_probe_r92/_93`）、`PASS  `（`_probe_r89/_r91`）、`PASS: A1 …`（`_probe_mask_south`）、`PASS ⑧ …`（`_probe_r85_ui`）、`R80_CHECKS=20 FAILS=0`（`_probe_r80_ui`）、`CHECKS=8 FAILS=0`（`_probe_mask_south` / `_gate_r86_south`）、`==== 28/28 PASS, 0 FAIL ====`（`verify_iso`）、`==== verify_layers: 41/41 PASS ====`（`verify_layers`）、`21/21 PASS`（`verify_basemap`）、`14/14 PASS`（`verify_roadlabels`） | 实测 `build/logs/gates_r92/*.log` 末行 |
| 计数禁忌 | **不要**用「行内含 PASS/FAIL」计数：`FAILS=0` 这行本身含 "FAIL"，会让 r80/r87_fold/verify_iso/mask_south 各凭空多 1 个 FAIL | 实测：上述 4 支日志「含 FAIL 行 = 1」而真实 FAIL = 0 |
| 汇总禁忌 | **不要**在 `build\_gates_r93_summary.txt` 里数 PASS/FAIL：汇总每行只带该日志**末 20 行**，r92 实测汇总内 `[PASS]` 仅 7 个，而全链真实 264 条 | `build/_run_gates_r93.ps1:14`；实测 `build/_gates_r92_summary.txt` |
| 命名风格 | `<需求号> <一句话断言>` + 细节值；断言句要能独立读懂（禁止「test1」「check A」） | `build/_probe_r93.mjs:88,191,216` |
| 细节值 | 每条判据**必须**带细节值（数值、坐标、计数、错误摘要），否则 FAIL 无法定位 | `build/_probe_r93.mjs:34`（`detail ? '  | ' + detail : ''`） |
| 结尾统计 | 每支探针末尾给一行总计（`PASS x / FAIL y`），便于自动化读取 | `build/_probe_r93.mjs:263-264` |
| 失败退出 | 有 FAIL ⇒ `process.exit(1)`，让编排器记录非零 EXIT | `build/_probe_r93.mjs:269` |
| 日志编码 | 门禁链写出的日志是 **UTF-8 with BOM** ⇒ Python 读要 `encoding='utf-8-sig'`；PowerShell 读用 `-Encoding utf8` | 实测首字节 `EF BB BF`；`build/_r93_skill_survey.md:792` |

**单步计数的正确写法**：

```powershell
# PowerShell：按该支探针自己的记法数
$l = Get-Content 'F:\soft\00selfmade\Flux_3Dtripmap\build\logs\gates_r93\_probe_r92.log' -Encoding utf8
($l | Where-Object { $_ -match '^\[PASS\]' }).Count
($l | Where-Object { $_ -match '^\[FAIL\]' }).Count
```

```python
# Python：门禁日志带 BOM，必须 utf-8-sig
with open(r'F:\soft\00selfmade\Flux_3Dtripmap\build\logs\gates_r93\_probe_r92.log', encoding='utf-8-sig') as f:
    lines = f.read().splitlines()
p = sum(1 for x in lines if x.startswith('[PASS]'))
f_ = sum(1 for x in lines if x.startswith('[FAIL]'))
```

### 1.5 陷阱清单

**结论句**：这五处是本项目实际踩过并已修复的坑，新项目照抄时如果改写了对应机制，必须同步改探针。

| # | 陷阱 | 事实 | 后果 | 来源 |
| --- | --- | --- | --- | --- |
| T1 | **`projectGeo` ≠ `pin.screen`** | `projectGeo(lon,lat)` 只做几何投影并返回 `vis = s.z < 1`（在相机前方），**不受等级闸门影响**；`pins[i].screen.vis` 是渲染管线的产物：距离超 `LV_GATE[等级]`、被别的图钉遮挡、越界，**任一成立就置 false** | 用 `pin.screen` 判断「某景点是否在视口内」会漏判——低等级景点在全景下本就不可见；r93 的「看全整个区域」判据因此改用 `projectGeo` | `shared/app.js:2314-2298`（LV_GATE/遮挡）、`shared/app.js:2590-2562`（projectGeo）、`build/_probe_r93.mjs:110-133` |
| T2 | **页面里不能用 Node 侧变量** | `page.evaluate(fn, arg)` 的谓词函数被序列化到页面执行，闭包里的 Node 侧变量**在页面不可见** ⇒ 页面抛 `ReferenceError`，每次调用多一个 pageerror，表现为「探针无故 FAIL」 | 原写法 `frames(n)` 把 `n` 闭包进页面谓词；正解是把 `n` 作为**参数**传进去（`waitForFunction(([t0,k]) => …, [t,n])`） | `build/_probe_r89.mjs:8,49-53` |
| T3 | **模块作用域变量不是 API** | `const SPOTS = window.__SPOTS`（`shared/app.js:31`）、`const pins = []`（`shared/app.js:1453`）是内联经典脚本的**词法绑定**，不是 `window` 属性 ⇒ `window.pins` / `window.SPOTS` 均为 `undefined` | 探针只能走 `window.__app.pins` / `window.__SPOTS`；若新项目改成 `type="module"`，裸 `pins` 连页面可见性都没有 | `shared/app.js:31,1422`；`build/_probe_r89.mjs:59` |
| T4 | **`elementFromPoint` vs `elementsFromPoint`** | `elementFromPoint` 只返回**最上层**一个元素；`elementsFromPoint` 返回该点**全部**元素（含被压住的） | 被别的标签压住时，`elementFromPoint` 拿到的是压住它的那个 ⇒ 判「指针在山名标签上」会误判为否；产品侧因此用 `elementsFromPoint` 找 `.peakname`、用 `elementFromPoint` 判是否落在界面面板上 | `shared/app.js:1416-1400`；`build/_probe_r92.mjs:126-129` |
| T5 | **「文件大小稳定」不是完成判据** | 汇总文件每完成一步追加一行，大小会出现平台期 | 必须等末尾两行 `ALLDONE` 出现，且汇总行数 == 1 + 步数 + 2 | `build/_run_gates_r93.ps1:15,35-36` |

---

## 2. 部署与线上回读

### 2.1 三步命令

**结论句**：部署 = 上传（SFTP + 远端 sha 比对）→ 清 CDN 缓存 → 线上回读剔除注入后比 sha256，三步缺一不可。

```powershell
cd F:\soft\00selfmade\Flux_3Dtripmap
python .\build\deploy_aiec.py        # ① 上传（含远端 sha256 回读比对）
python .\_purge_cf.py                # ② 清 Cloudflare 边缘缓存
python .\build\_r92_online_check.py  # ③ 线上回读（剔除服务器注入后比 sha256）
```

> ⚠️ 第 ② 步的真实路径是 `build\_purge_cf.py`（在 `build\` 下），上面写 `._purge_cf.py` 是笔误，正确写法：`python .\build\_purge_cf.py`。

| 步 | 脚本 | 做什么 | 判据 | 来源 |
| --- | --- | --- | --- | --- |
| ① | `build/deploy_aiec.py` | 复制 `dist/sh/index.html` → `E:\办公文件\L1网站\tripmap\index.html` → SFTP 上传 `/var/www/wordpress/tripmap/index.html` → **远端回读 sha256 与字节数** | `sha256 本地 / 远端 => OK`（不一致 `exit 1`） | `build/deploy_aiec.py:63-66,83-98` |
| ① | 同上 | 凭证读 `E:\办公文件\L1网站\.vscode\sftp.json`（**不硬编码、不打印**）；`--dry` 只复制本地不上传 | `python build\deploy_aiec.py --dry` | `build/deploy_aiec.py:25,57,68-70` |
| ② | `build/_purge_cf.py` | 从站点既有脚本 `E:\办公文件\L1网站\.claude\purge_all.py` 正则取 `CF_API_KEY`/`CF_ZONE_ID`/`CF_EMAIL` → POST `https://api.cloudflare.com/client/v4/zones/{zone}/purge_cache` | 输出 `PURGE_SUCCESS= True ERRORS= []` | `build/_purge_cf.py:6-24` |
| ② | 同上 | 清理 URL = `https://www.aiec.fun/tripmap/` 与 `https://www.aiec.fun/tripmap/index.html` | 两个 URL 都在 | `build/_purge_cf.py:7` |
| ③ | `build/_r92_online_check.py` | 拉 `https://www.aiec.fun/tripmap/` → 剔除注入 → 与本地 `dist/sh/index.html` 比 sha256 | **`MATCH_LOCAL (剔除注入后) = True`**（不一致 `exit 1`，回读失败 `exit 2`） | `build/_r92_online_check.py:20,75-89,110` |

### 2.2 SFTP 回读的远端 sha 才是磁盘层判据

**结论句**：线上页面可能被 CDN 缓存、被服务器注入内容，两层判据要分开看——**磁盘层看 SFTP 回读的远端 sha256，表现层才看线上剔除注入后的 sha256**。

| 层 | 判据 | 谁产出 | 说明 |
| --- | --- | --- | --- |
| 磁盘层 | 远端 `/var/www/wordpress/tripmap/index.html` 的 **sha256 == 本地 sha256** 且 `st_size` 相同 | `build/deploy_aiec.py:89-91`（`remote_sha256()` 逐块读远端 + `sftp.stat`） | 这是「文件真的在服务器磁盘上且没坏」的唯一硬证据；不依赖网络缓存 |
| 表现层 | 线上内容**剔除注入后** sha256 == 本地 sha256 | `build/_r92_online_check.py:75-77` | 依赖 CDN 已清 + 服务器注入已剔除 |

> 换区域/换站点时，`deploy_aiec.py` 的 `SFTP_JSON` / `SITE_LOCAL_ROOT` / `REMOTE_SUBDIR` 三处要换；`_purge_cf.py` 的 `URLS` 要换；`_r92_online_check.py` 的 `URL` / `ROOT` / `LOCAL` 要换。

### 2.3 线上回读必须剔除的两处注入

**结论句**：线上字节与本地字节**必然不同**，`RAW SHA MATCH = False` 是预期结果；只有剔除两处服务器注入后才允许相等。

| 注入 | 正则 | 命中数期望 | 来源 |
| --- | --- | --- | --- |
| Jetpack `EditURI` | `<link rel="EditURI"[^>]*/>` | ≥ 1 | `build/_r92_online_check.py:25` |
| Cloudflare beacon | `<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/…">` | ≥ 1 | `build/_r92_online_check.py:26` |

其它工程细节：

| 项 | 值 | 来源 |
| --- | --- | --- |
| 回读方式 | 分块流式读取（1 MB chunk）+ `timeout=300` + **重试 3 次**（间隔 15 s） | `build/_r92_online_check.py:21-22,30-50` |
| 请求头 | `User-Agent: Mozilla/5.0 r92-check`、`Cache-Control: no-cache` | `:34-35` |
| 落地文件 | `build\_tmp_online_r92.html`（原始线上字节，便于事后复查） | `:19,69-70` |
| 额外标记核对 | 脚本还打印 `dedupeLabels` / `DUP_M_NEAR` / `.lbl.peakname:hover` / `initPeakHoverFallback` / `elementsFromPoint` / `pointer-events:auto` 等源码标记计数，以及繁体残留计数 | `:91-109` |
| 线上地址 | `https://www.aiec.fun/tripmap/` | `build/_r92_online_check.py:20`；`build/deploy_aiec.py:94` |

---

## 3. 可迁移参数清单

### 3.1 A 组：可照搬（结构/常量，直接复用）

**结论句**：这一组是**纯结构与常量**，与区域无关，换区域直接复制；改动它们只改观感与交互，不改判定逻辑。

| # | 参数 | 精确值 | 来源/用途 |
| --- | --- | --- | --- |
| A1 | 地球常量 | `R_EARTH = 6371.0`、`EARTH_CIRC = 40030.173`（km） | `shared/app.js:44` |
| A2 | 墨卡托换算 | `mercY/lonToU/latToV` 归一化墨卡托（分母 2π，v=0 在北） | `shared/app.js:45-24` |
| A3 | 相机 | `PerspectiveCamera(45, 1, 1.5, 9000)`（FOV 45°，far = km 量纲的 9000） | `shared/app.js:111` |
| A4 | 俯视常量 | `TOP_PITCH = Math.PI/2`、`TOP_EPS = 0.02` | `shared/app.js:114-91` |
| A5 | 缩放档位 | `ZOOM_STEPS = [0.5,1,1.5,2,3,5,8]`；`dist` 夹取 `[26,1700]`；滚轮 `exp(clamp(deltaY,±220)·0.0011)` | `shared/app.js:148,1749,1761` |
| A6 | 等级色 | 5A `#ffd23f` / 4A `#ff6b5e` / 3A `#4cc9f0` / 2A `#9fb3c8` / 1A `#7d8b99`（含头高 1.45/1.22/1.06/1.00/1.00） | `shared/app.js:1463-1436`；`shared/app.css:262-264` |
| A7 | 等级闸门 | `LV_GATE = [1e9,1e9,900,620,420,420]`；`NAME_GATE = [380,380,300,250,210,210]` | `shared/app.js:2304,2303` |
| A8 | 去重阈值 | `DUP_PX=60`、`DUP_M_SAME=8000`、`DUP_M_NEAR=2500`、`DUP_M_SUB=2000` | `shared/app.js:2425`（**单位口径须先统一**，见 B 组备注） |
| A9 | 标签落位 | 上/下 14 px、左/右 12 px、`LBL_GAP = 2`；四方位全占 ⇒ 隐藏 | `shared/app.js:2346,2319-2324,2335` |
| A10 | 图钉几何 | cone `(0.34,0.9,16)`、ball `(0.30,20,14)`、ring `(0.85,1.12,40)`、ring2 `(1.38,1.66,48)`、disc `(0.62,24)`、beam `(0.12,0.30,1,12,1,true)` | `shared/app.js:1527-1501` |
| A11 | 图钉缩放 | `s = dist/150`；悬浮高度 `tier.height·(dist/150)` | `shared/app.js:1650,2285` |
| A12 | 地形夸张 / 设色 / 晕渲 | `uVex = 24.0`、`uTint = 0.80`、`uShade = 1.0`、`uBias = -0.85` | `shared/app.js:130` |
| A13 | 太阳 / 雾 | `uSun = (-0.45,0.62,0.65)`、`uFog = 0x16354b`、`uFogDensity = 0.00009` | `shared/app.js:169,147` |
| A14 | 等高线 | 细线 100 m、粗线 500 m | `shared/app.js:172,285-286` |
| A15 | 公路色与线宽 | motorway `#ff4b3e`/`#fff0ea` w2.6 双线；trunk `#ff9f1c` w1.45；primary `#ffe066` w1.1；secondary `#f2f6fa` w0.8 | `shared/app.js:539-528` |
| A16 | 公路线宽自适应 | `ROAD_MIN_HALF_PX=1.3`、FLOOR `0.9`、`ZOOM_FAR=1080`、`ZOOM_NEAR=300`、`ZOOM_MIN=0.45` | `shared/app.js:562,556-558` |
| A17 | 地名样式 | lv1 17/700 `#ffe9a8` … lv4 11/500 `#d3e2f2`；halo `rgba(6,16,28,.92→.80)` | `shared/app.js:737-728` |
| A18 | 路名样式 | 13.5/700 `#fff6dc` … 11.5/600 `#eaf0f8`；`ROADLABEL_HALO_W = 3.8` | `shared/app.js:877-869` |
| A19 | 标签语义配色 | `.lbl` 12px `#e8f1f8`；`.peakname` 12/700 `#eaffd8`；`.watername.lake` `#eaf9ff`、`.river` `#d8f2ff`；`.edge` 10.5/700 | `shared/app.css:141-145,207-220,228-229` |
| A20 | z-index 层级 | 图钉标签 `LV_Z=[500,400,300,200,150,100]`；选中 900；水系 1；边缘 4；山名 6；悬停 999 | `shared/app.js:2305,2305,986,1210`；`shared/app.css:168,229` |
| A21 | 交互常量 | 旋转 `bearing -= dx·0.0042`；俯仰 `clamp(pitch+dy·0.0035, 0.16, TOP_PITCH)`；拾取半径 26 px；点击位移 < 6 px | `shared/app.js:1731,1702,1734,1784` |
| A22 | 列表分片 | 首屏 150，每次 +150 | `shared/app.js:138,2101-2102` |
| A23 | 导览 | 间隔 6500 ms；`focusSpot` dist `{A:62,B:92,C:128,D:168}`、pitch 0.95 | `shared/app.js:2021-1991,2005-2007` |
| A24 | 快捷键 | `Space` / `ArrowRight` / `ArrowLeft` / `Escape`（输入框内不触发） | `shared/app.js:2149-2124` |
| A25 | 设计 token | `--bg1:#0b1a2b --bg2:#123047 --bg3:#2b4b63 --panel:rgba(13,26,40,.86) --txt:#eaf2f8 --txt2:#9fb3c4 --txt3:#6f879b` | `shared/app.css:2-7` |
| A26 | 面板尺寸 / 层级 | 侧栏 326 px/z25；详情 z26；图例 z24；收起钮 z27；导览条 z26；顶栏 z30；loading z60 | `shared/app.css:47-49,92,175,232,237,29,244` |
| A27 | 构建占位符 | `/*CSS*/` `/*DATA*/` `/*THREE*/` `/*APP*/` | `shared/index_template.html:8,135-137`；`shared/build.py` |
| A28 | 测试 API 形状 | `window.__app.{state,pins,camera,scene,renderer,select,focus,step,screenOf,worldOfSpot,pinScreen,glow,tierColors,region,projectGeo,maskAtGeo,seaAtGeo,setMask,layers,view}` + `window.__tour` + `window.__READY` | `shared/app.js:2571-2563,2621-2625` |
| A29 | **门禁环境** | Edge 路径 + `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader`；视口 **1600×950**；`file:///` 加载；等 `window.__READY === true` | `build/_probe_r93.mjs:7,14-17,22-23` |
| A30 | **门禁骨架** | 16 步编排 + 每步一日志 + 汇总末行 `ALLDONE`；判据读法「看正文不看 exit code」 | `build/_run_gates_r93.ps1:3,11-16,18-33,35-36` |
| A31 | **部署三步** | `deploy_aiec.py` → `_purge_cf.py` → `_r92_online_check.py`；远端 sha + 剔除注入后 sha 双层判据 | `build/deploy_aiec.py:89-98`；`build/_purge_cf.py:7,24`；`build/_r92_online_check.py:24-27,89` |

### 3.2 B 组：必须重测 / 重算（数值/阈值，换区域必须重新测）

**结论句**：这一组全是**绑定在本区域数据或本机环境上的数值**，照搬会做出一张「能跑但不对」的图。

| # | 量 | 本仓库的值 | 为什么不能照搬 | 来源 |
| --- | --- | --- | --- | --- |
| B1 | **遮罩范围比例** | `outsideRatio = 0.5685 ± 0.002` | 取决于该区域行政区划形状 | `build/_probe_r90.mjs:158`；`regions/<code>/assets/mask.json` |
| B2 | **写死的景点高程断言** | 黄山 > 800 m、外滩 < 60 m | 是本区域的真实高程 | `build/verify_iso.mjs:461-462` |
| B3 | **写死的外链断言** | 安吉龙王山 → `https://you.ctrip.com/sight/anji686/55798.html` | 该景点在本区域的 ID | `build/_probe_r89.mjs:119` |
| B4 | **写死的重名断言** | 齐云山 1 条、桃花岛/普陀山 ≤ 1 | 本区域景点数据的结果 | `build/_probe_r89.mjs:99`；`build/_probe_r92.mjs:113,234` |
| B5 | **写死的路网编号** | G2 / G60 / G15 齐全 | 本区域国道编号 | `build/verify_roadlabels.mjs:154` |
| B6 | **写死的行政区断言** | 丽水/台州南缘、铜陵、池州、安庆飞地 | 本区域行政区 | `build/_probe_mask_south.mjs:222`；`build/_probe_r90.mjs:152-156` |
| B7 | **写死的山名断言** | 假山名「径山寺/莫干山北野萤火虫/寒山湖」消失、真山名「黄山/三清山」仍在 | 本区域山名 | `build/_probe_r91.mjs:200-201` |
| B8 | **地名体量** | `total = 4666`；省 9 / 市 48 / 县 359 / 镇 4250 | 新区域行政区划体量不同 | `build/verify_layers.mjs:250-251` |
| B9 | **干净底图尺寸** | `5632 × 6656` | 由瓦片范围与 z 级决定 | `build/verify_basemap.mjs:174` |
| B10 | **高程分档边界** | 2/50/150/300/500/800/1100/1400 m 与 8 个 hex | 取决于该区域高程分布 | `shared/app.js:258-241`；`shared/index_template.html:84-95` |
| B11 | **车程模型** | `driveMin = 46.358 + 0.6666·km`（R²=0.9815, n=1005） | 拥堵/路网/换乘不同 ⇒ 固定项与斜率都要重新最小二乘拟合 | `build/merge_spots.py:147-162` |
| B12 | **车程分档计数** | A 268 / B 969 / C 907 / D 434 | 新数据必变 | `regions/<code>/spots.json` |
| B13 | **携程覆盖率** | 1679/2578 = 65.1%，判据 ≥ 60% | 依赖当地携程数据丰度 | `build/_probe_r89.mjs:124` |
| B14 | **默认全景距离** | `PANO_DIST = 1200`、`PANO_DLAT = -0.6` | 取决于图幅长宽比 ⇒ 用 `0.828·dist` 公式重算（俯视可视范围 ≈ `2·dist·tan(22.5°)`） | `shared/app.js:116,98-100` |
| B15 | **缩放基准** | `ZOOM_REF = PANO_DIST` | 随 B14 一起变 | `shared/app.js:147` |
| B16 | **公路 LOD 绝对阈值** | motorway 常显；trunk far 660/near 580；primary 470/400；secondary 330/265 | 取决于路网密度与屏幕观感 | `shared/app.js:553-541` |
| B17 | **帧时上限** | 软件 GL 下 `msOn < 2500` | 取决于新机器与新底图尺寸 | `build/verify_layers.mjs:161` |
| B18 | **软件 GL 判定** | SwiftShader 无头 Edge 下的像素/亮度判据 | 真机 GPU 上阈值应更严；本仓库**没有真机观感复核** | `build/_probe_r87_fold.mjs:17` |
| B19 | **水系体量** | 湖泊 ≥ 20、河流 ≥ 25 | 取决于该区域水系密度 | `build/_probe_water_topdown.mjs:107-108` |
| B20 | **地名称重候选位** | 省/市 13 个 `PLACE_OFFS`；县/镇 `[[0,0]]` | 取决于该区域图钉密度 | `shared/app.js:753-744` |
| B21 | **山名阈值** | 局部极大值 ≥ 700 m、山系 9 km、海拔标签避让 14 km、最多 8 条 | 取决于该区域山地密度 | `shared/app.js:1368,1359,1369` |
| B22 | **水系 LOD** | `dist>620 → rank0`、`>260 → rank1` | 依赖视角尺度 | `shared/app.js:977` |
| B23 | **判据非空项** | `maskedOut > 0`（范围外地名存在） | 若新区域 5 小时范围覆盖全部行政区，这项恒 FAIL ⇒ 换成别的非空判据 | `build/verify_layers.mjs:255` |
| B24 | **繁简归一** | r92 补在 `build/_r92_merge_dupes.py:128-130`，但 `dedupe_spots_pass2.py` 未补 | 重跑名录管线 ⇒ 繁体名回来 ⇒ 「繁体残留标签 = 0」判据失败 | `build/_r92_merge_dupes.py:128-130`；`build/_probe_r92.mjs:237` |
| B25 | **数据层重复** | 仍有 64 组坐标完全相同（133 条）、324 簇 / 795 条近重复 | 去重只做了 13 组显式配对，不是全自动 ⇒ 新项目需完整去重管线 | `build/dedupe_spots_final.py` |
| B26 | **山名标签层级** | 基础 z-index 6 < 图钉 100–500 | 常态收不到 `:hover`，靠 `.pkhover` 几何兜底 ⇒ 新项目建议直接给 ≥ 100 | `shared/app.js:1227`；`shared/app.css:215` |
| B27 | **`src` 命名** | `prov_浙江` 与 `prov_zhejiang` 等两套写法并存 | 新项目应在管线末端统一省名枚举 | `regions/<code>/spots.json` |
| B28 | **`q` 字段** | 数据层写了但 `queryHit` 不用 | 要么启用（改 `shared/app.js:1895`）要么删掉，别留死字段 | `shared/app.js:1895` |
| B29 | **去重阈值的单位口径** | 源码注释写「worldOfUV 的单位是米」，而 `MW/MH` 是 km | **一处真实矛盾**，不先定死单位，8000 这个数会差 1000 倍 | `shared/app.js:2425`；`shared/app.js:56-33,1710` |
| B30 | **图幅地理范围** | `lon 115.664–123.398`、`lat 27.372–35.174`、`grid 420×424`、`scale 16.0` | 由新区域的瓦片范围决定；`app.js:30-31` 自动跟随但资产必须重生成 | `regions/<code>/assets/elev.json`；`shared/app.js:54-31` |
| B31 | **遮罩/救援参数** | `dOpenKm=4.0 dSeaKm=14.0 gradLoKm=45.0 gradHiKm=130.0 gateDilatePx=2 rescueInKm=12.0 rescueSeaKm=30.0`；roadmask `rescueKm=150.0 dilatePx=3` | 依赖新区域海岸与路网形态，需按新图重新标定 | `regions/<code>/assets/sea.json`、`regions/<code>/assets/mask.json`、`regions/<code>/assets/roadmask.json` |
| B32 | **中文正则整套** | `PROVINCES` / `NAME_SUFFIX` / `GENERIC_ONLY` / `ADMIN_RE` / `MOUNTAIN_SUFFIX` | 为中文景区名定制 ⇒ 非中文地区必须整块替换 | `shared/app.js:1243,1236,1242,1243,1274` |

---

## 4. 换区域的验收清单

**结论句**：换区域后按这 10 组逐条打勾——每条都写明「怎么验」与「判据是什么」，照做即可得到一份与本仓库同规格的验收。

### 4.1 数据口径

- [ ] **景点数据已重建**｜怎么验：`node -e` 或 python 读 `regions/<code>/spots.json`，打印 `spots.length`、`tiers`、`meta.origin`、`meta.merge.driveModel`｜判据：条数 > 0；`origin` 指向**新城市中心**；`driveModel.a / b` 是**本区域新拟合值**（不是 46.358/0.6666）
- [ ] **等级字段覆盖**｜怎么验：统计 `level` 非空比例、`src` 非空比例、`driveMin` 最小/最大值｜判据：`level` 非空比例、字段覆盖率与本区域体量相称（无等级是多数时图钉分层要兜住 `null`）；`driveMin` 无空值
- [ ] **省名枚举统一**｜怎么验：统计 `src` 的去重集合｜判据：**只有一套**省名写法（不出现 `prov_浙江` 与 `prov_zhejiang` 并存）
- [ ] **外链口径**｜怎么验：跑外链探针，统计详情页覆盖率｜判据：**无 `?keyword=` 搜索页链接**；覆盖率 ≥ 60%（按新区域数据丰度可调整阈值，但必须写成显式数值）

### 4.2 坐标投影

- [ ] **地理范围已换**｜怎么验：读 `regions/<code>/assets/elev.json` 的 `lon_left/right`、`lat_top/bot`、`grid_w/h`｜判据：数值落在**新区域**范围内；与 `shared/app.js:54-31` 的读取一致
- [ ] **投影自洽**｜怎么验：用探针里的墨卡托换算把一个已知地标投到屏幕，与页面 `projectGeo` 结果比对｜判据：两者差 < 0.01°（或 < 1 px）
- [ ] **单位口径写死**｜怎么验：通读去重阈值与投影常量处的注释｜判据：`worldOfUV` 的单位（km / m）**全项目一致且写在注释里**（本仓库此处矛盾，见 B29）

### 4.3 默认取景

- [ ] **默认视角已重算**｜怎么验：用 `0.828·dist` 公式算所需距离，再与 `PANO_DIST` 比｜判据：`0.828·PANO_DIST ≥ 图幅高 MH` 且覆盖**全部景点**的纬度跨度；`PANO_DLAT` 使内容落在视口中心
- [ ] **默认「俯视 + 全景」成立**｜怎么验：跑 `_probe_r93` 第 1 步同类判据：用 `projectGeo` 投影**全部景点**｜判据：**全部景点落在视口内且无 `vis=false`**；`pitch ≈ π/2`；`isTopDown()=true`；俯视锁定开启
- [ ] **俯视锁定生效**｜怎么验：无头 Edge 里右键拖动｜判据：拖动后 `pitch` 仍 ≈ π/2（误差 < 0.01），`bearing` 变化 > 0.05
- [ ] **缩放基准一致**｜怎么验：读 `ZOOM_REF`｜判据：`ZOOM_REF == PANO_DIST`，「缩放 1×」回到默认取景

### 4.4 渲染

- [ ] **高程分档已按新区域重划**｜怎么验：取新区域高程直方图，对照 8 档边界与图例刻度｜判据：平原有绿、峰顶有暖色/灰白，**不出现「全图一色」或「只有最高点有颜色」**
- [ ] **底图与高程同批**｜怎么验：比对瓦片范围与高程网格范围｜判据：范围一致，**无接缝错位**（`fix_assets.py` 修过的三类缺陷：南北镜像、异批瓦片、lon_right 取错）
- [ ] **干净底图合格**｜怎么验：跑底图判据｜判据：尺寸 == 新 `5632×6656` 等价值；`dark === 0`；`minLum > 150`；`roadFrac < 5e-4`
- [ ] **卫星模式可切**｜怎么验：切卫星→关公路网→开公路网｜判据：关时窗口改动 < 2%、开时 > 8%；切回地图纹理为 clean
- [ ] **遮罩正确**｜怎么验：跑遮罩判据 + 南缘判据｜判据：遮罩 == 区域 ∪ 界内飞地 ∪ 救援带；景点全在遮罩内；圈内亮度 ≥ 40；圈外 alpha 中位数 = 0；南缘非水平线；**范围比例**按新区域重标（B1）
- [ ] **夸张度与等高线**｜怎么验：读 `uVex` / `uContour`，量地形起伏｜判据：`uVex ≥ 10`；`terrain.zSpan > 0.5` km；12× vs 1× 投影差 ≥ 12 px

### 4.5 标签

- [ ] **地名体量已换**｜怎么验：跑 `verify_layers` 地名段｜判据：总数与**省/市/县/镇分布**按新区域重标（B8）；默认层级 = 市；层级 0→4 严格递增；**地名零重叠**；圈外不画
- [ ] **路名资产含本区域主干线**｜怎么验：跑路名判据，列出资产里的编号/路名｜判据：含**新区域**的国道/高速编号（替换掉 G2/G60/G15）；不与地名重叠；5 小时范围外不画
- [ ] **水系与山名**｜怎么验：跑水系/山名判据｜判据：湖 ≥ 20 / 河 ≥ 25（按新区域水系密度重标）；山名/海拔标签带各自图标、无 `⛰` 字符、**海拔标签数 < 山名标签数**；山名真实性断言换成新区域的山名
- [ ] **标签语义配色**｜怎么验：取山名与水系标签背景色比通道｜判据：**山名 G 通道最高、水系 B 通道最高、水系底色亮度更高**（三套语义配色必须区分开）
- [ ] **去重规则生效**｜怎么验：三视角下统计完全重名组与互含对｜判据：屏幕重叠的完全重名组 = 0、互含对 = 0；异地同名允许存在
- [ ] **悬停提层可用**｜怎么验：把鼠标移到山名标签中心｜判据：被压住时也能提层（`elementsFromPoint` 口径）、`z-index=999`、`pointer-events=auto`、`:hover` 命中、底色为该语义色

### 4.6 UI

- [ ] **布局层级**｜怎么验：量各面板 z-index 与 `isolation`｜判据：标签层低于顶栏/侧栏/图层/详情；标签层 `isolation:isolate`
- [ ] **侧栏与列表**｜怎么验：滚动清单｜判据：首屏 150 → 300 → 450；筛选 chip / 图例等级行 / 面板勾选框**三处状态同步**
- [ ] **搜索与详情**｜怎么验：搜一个本区域特有词、清空、点进详情｜判据：`0 < hit < total`、清空回全部；详情列出最近 5 处周边且不列同名近邻；无照片景点有占位卡；地址栏写 `#id`，带 `#id` 打开落到该景点（经差 < 0.2°）
- [ ] **无异常**｜怎么验：全程收集 `pageerror` / `console.error`｜判据：两者均为 0

### 4.7 打包

- [ ] **产物已重建**｜怎么验：`python shared/build.py`，看输出字节数与 sha256｜判据：产物存在、占位符全部被替换（不再出现 `/*CSS*/`/`/*DATA*/`/`/*THREE*/`/`/*APP*/`）
- [ ] **单文件自包含**｜怎么验：断网 / 换机后双击打开｜判据：无外部资源请求，离线可用

### 4.8 门禁

- [ ] **断言已换区域**｜怎么验：把 §3.2 B 组里所有写死地名与数值的判据逐条替换｜判据：B1–B8、B19、B23 无遗留本区域专有值
- [ ] **链跑完**｜怎么验：读 `build\_gates_r93_summary.txt`｜判据：**末两行是 `ALLDONE`**，行数 == 1 + 步数 + 2；逐支日志按各自记法数 PASS/FAIL，**FAIL = 0**
- [ ] **判定不靠 exit code**｜怎么验：对比汇总行的 `EXIT=` 与日志正文 FAIL 数｜判据：以日志正文为准；`EXIT=0` 但正文有 `[FAIL]` 仍算不通过
- [ ] **软件 GL 限制已记录**｜怎么验：确认是否做过真机观感复核｜判据：记录写明「所有视觉判据来自无头 Edge + SwiftShader，**无真机观感复核**」

### 4.9 部署

- [ ] **上传成功**｜怎么验：跑 `deploy_aiec.py`｜判据：`sha256 本地 / 远端 => OK`，远端字节数与本地相同（磁盘层判据）
- [ ] **CDN 已清**｜怎么验：跑 `_purge_cf.py`｜判据：`PURGE_SUCCESS= True ERRORS= []`，两个 URL 都已清理

### 4.10 线上回读

- [ ] **线上字节已拉全**｜怎么验：跑 `_r92_online_check.py`｜判据：重试 3 次内成功；落地文件 `build\_tmp_online_r92.html` 存在
- [ ] **两处注入已剔除**｜怎么验：看脚本打印的命中数｜判据：Jetpack `EditURI` 与 Cloudflare beacon **各命中 ≥ 1**；`RAW SHA MATCH = False`（预期）
- [ ] **剔除后相等**｜怎么验：看 `MATCH_LOCAL (剔除注入后)`｜判据：**True**；不一致 `exit 1`、回读失败 `exit 2`

---

## 5. 常见失败模式与排错

### 5.1 探针假 FAIL 的典型原因

**结论句**：探针 FAIL 里有一大类是「断言写错口径」而不是产品坏了——先怀疑口径，再怀疑代码。

| 现象 | 真正原因 | 排查动作 | 来源 |
| --- | --- | --- | --- |
| 明明在视口内的景点被判「没显示」 | 用了 `pin.screen.vis`——它受 `LV_GATE` 与图钉遮挡影响，低等级景点在全景下本就 `vis=false` | 改用 `projectGeo(lon,lat)`（只判几何在相机前方） | `shared/app.js:2314-2298,2559-2562`；`build/_probe_r93.mjs:110` |
| 探针无故多出一堆 pageerror | `page.evaluate` / `waitForFunction` 的谓词里闭包引用了 **Node 侧变量** | 把变量作为**参数**传入（`waitForFunction(fn, arg)`） | `build/_probe_r89.mjs:8,49-53` |
| 页面里 `pins` / `SPOTS` 是 `undefined` | 它们是内联脚本的词法绑定，不是 `window` 属性 | 走 `window.__app.pins` / `window.__SPOTS` | `shared/app.js:31,1422` |
| 悬停判据总说「没命中标签」 | 被别的标签压住时 `elementFromPoint` 只返回最上层那个 | 用 `elementsFromPoint` 取全栈再找目标标签 | `shared/app.js:1416,1400`；`build/_probe_r92.mjs:126-129` |
| 遮罩判据恒假 | 用了「开关后的 `maskAtGeo`」当圈外判据，或 `v > conv.outside`（`conv.outside = 1` ⇒ 恒假） | 口径应为：`maskAtGeo(lon,lat) > 0.5`（读遮罩贴图本身，与开关无关） | `build/_probe_r89.mjs:9-10` |
| 期望值是旧的（改完还 FAIL） | 判据里写死了旧区域的值（黄山高程、4666 个地名、G2/G60/G15） | 逐条对照 §3.2 B 组替换 | `build/verify_iso.mjs:461-462`；`build/verify_layers.mjs:250`；`build/verify_roadlabels.mjs:154` |
| 依赖了被闸门隐藏的元素 | 山名/海拔、图钉名称、`.lbl.lvlonly` 受 `NAME_GATE` / `LV_GATE` 控制，远处本就不可见 | 断言前先把相机推近到闸门内，或改用不受闸门影响的 API | `shared/app.js:2304,2303`；`build/_probe_r91.mjs:134` |
| 数出来一堆假 FAIL | 用「行内含 PASS/FAIL」统计（`FAILS=0` 这行含 "FAIL"） | 按该支探针自己的记法数（`^\[PASS\]` / `CHECKS=n FAILS=m` / `n/n PASS`） | 实测 `build/logs/gates_r92/*.log` |
| 繁体名又冒出来 | 重跑了名录管线，`dedupe_spots_pass2.py` 未补繁简归一 | 补 `build/_r92_merge_dupes.py:128-130` 的归一，或在管线末端统一 | `build/_r93_skill_survey.md:872`；`build/_probe_r92.mjs:237` |
| 门禁日志读出乱码 | 门禁日志是 UTF-8 **with BOM** | Python 读用 `encoding='utf-8-sig'`；PowerShell 用 `-Encoding utf8` | 实测首字节 `EF BB BF` |

### 5.2 门禁跑挂了怎么定位

**结论句**：定位顺序是「汇总 → 单步日志 → 判据细节值 → 环境」，每一步都有确定的落点。

| 步骤 | 命令 | 看什么 |
| --- | --- | --- |
| 1. 汇总完整性 | `Get-Content build\_gates_r93_summary.txt -Encoding utf8 -Tail 3` | 末两行是不是 `ALLDONE`；行数够不够（19 行 = 16 步齐） |
| 2. 哪一步炸了 | 逐行读汇总里的 `EXIT=` 与尾部 20 行 | `EXIT≠0` 且尾部是 node 报错 ⇒ 脚本/路径问题；`EXIT=0` 但正文有 FAIL ⇒ 判据问题 |
| 3. 看该步日志 | `Get-Content build\logs\gates_r93\<step>.log -Encoding utf8` | 找 `[FAIL]` / `FAIL ` / `CHECKS=n FAILS=m` 行；每条 FAIL 必须带细节值 |
| 4. 看细节值 | 同上，读 FAIL 行尾的 `\| detail` | 细节值给出坐标、计数、误差——据此定位是渲染问题还是断言问题 |
| 5. 环境类怀疑 | 看 `pageErrors=` / `consoleErrors=` | 非 0 ⇒ 先修异常，再谈判据 |
| 6. 单独重跑一步 | `node build\_probe_r93.mjs`（或 `python build\_gate_r86_south.py`） | 退出码 0/1 只作参考；输出文件（`_r93_probe.txt` 等）有全文 |
| 7. 看是否走了错误的脚本 | 核对 `build\_run_gates_r93.ps1:18-33` 的文件名与 `build\` 下实际文件 | r93 第 10 步引用的 `_probe_r80.mjs` **不存在**（见 §7） |

### 5.3 日志在哪

| 产物 | 路径 | 内容 |
| --- | --- | --- |
| 门禁汇总 | `F:\soft\00selfmade\Flux_3Dtripmap\build\_gates_r93_summary.txt` | 19 行：1 头 + 16 步（`name EXIT=code :: 末 20 行`）+ 2 行 `ALLDONE` |
| 单步日志 | `F:\soft\00selfmade\Flux_3Dtripmap\build\logs\gates_r93\*.log`（16 份） | 探针 stdout+stderr，UTF-8 **BOM** |
| 专项探针全文 | `F:\soft\00selfmade\Flux_3Dtripmap\build\_r93_probe.txt` 等 | 探针自己写的明细（UTF-8 无 BOM） |
| 遮罩南缘门禁 | `F:\soft\00selfmade\Flux_3Dtripmap\build\logs\gate_r86_south.log` | `_gate_r86_south.py` 的输出（末行 `CHECKS=n FAILS=m`） |
| 线上回读落地 | `F:\soft\00selfmade\Flux_3Dtripmap\build\_tmp_online_r92.html` | 线上原始字节（含服务器注入） |
| 历史批次 | `build\logs\gates_r92\`、`gates_r91\`、`gates_r90\`、`gates_r89\` 等 | 各批次留档，可做趋势对比 |

---

## 6. 换区域必须重测的量

**结论句**：以下是**离开本区域就失效**的量，全部有明确来源；照搬任意一项都会做出「能跑但不对」的图。

| 量 | 必须重做的动作 | 来源 |
| --- | --- | --- |
| 地理范围四至 + 网格 | 重跑 `fetch_tiles.py` 生成新 `elev.json` | `regions/<code>/assets/elev.json`；`shared/app.js:54-31` |
| 干净底图 / 卫星底图尺寸 | 重跑 `make_cleanbase.py`、`make_basemaps.py`，并改 `build_html.py` 里写死的裁剪参数 | `build/verify_basemap.mjs:174` |
| 遮罩比例与救援参数 | 重跑 `make_region.py`、`make_sea.py`；比例判据按新值重标 | `build/_probe_r90.mjs:158`；`regions/<code>/assets/mask.json` |
| 矢量层与注记 | 重跑 `make_layers.py`、`make_road_labels.py`、`make_water_labels.py`、`make_water_region.py` | `build/_r93_skill_survey.md:883` |
| 车程模型 a / b | 重新最小二乘拟合 `driveMin = a + b·km` | `build/merge_spots.py:147-162` |
| 车程分档区间与色 | 改 `regions/<code>/spots.json.tiers` + `shared/app.css:6` 的 4 个颜色（两处同步） | `shared/app.css:6`；`shared/app.js:2316` |
| 海拔 8 档边界 | 按新高程直方图重划，改 `shared/app.js:258-241` 与图例 | `shared/app.js:258-241`；`shared/index_template.html:84-95` |
| 默认取景距离 | 用 `0.828·dist` 重算 `PANO_DIST` / `PANO_DLAT` | `shared/app.js:116,98-100` |
| 公路 LOD 阈值 | 按新路网密度重标 far/near | `shared/app.js:553-541` |
| 帧时上限 | 在目标机器上重测 `msOn` | `build/verify_layers.mjs:161` |
| 水系体量 / 地名体量 / 山名阈值 | 按新区域密度重标 | `build/_probe_water_topdown.mjs:107-108`；`build/verify_layers.mjs:250-251`；`shared/app.js:1368,1359` |
| 中文正则整套 | 按新区域语言重写 `PROVINCES`/`NAME_SUFFIX`/`GENERIC_ONLY`/`ADMIN_RE`/`MOUNTAIN_SUFFIX` | `shared/app.js:1243,1236,1242,1243,1274` |
| 门禁里写死的地名与数值 | 全部替换成新区域等效断言 | `build/verify_iso.mjs:461-462`；`build/_probe_r89.mjs:119`；`build/verify_roadlabels.mjs:154` |
| 部署目标 | 改 `SFTP_JSON` / `SITE_LOCAL_ROOT` / `REMOTE_SUBDIR` / CDN URL / 线上 URL | `build/deploy_aiec.py:25-29`；`build/_purge_cf.py:7`；`build/_r92_online_check.py:20` |

---

## 7. 本文件的未验证项

**结论句**：以下条目在本次写作时**没有**被实际执行验证，仅依据源码与既有产物推断——新项目接手时必须自己跑一遍。

| # | 未验证项 | 说明 | 怎么补验 |
| --- | --- | --- | --- |
| U1 | **r93 门禁链的整体结果** | 写作时 `build\_gates_r93_summary.txt` 只有 1 行 `run started 2026-12-18T23:07:09`，`build\logs\gates_r93\` 正在生成中 ⇒ **16 步的 PASS/FAIL 合计未观测** | 等链跑完，读汇总末两行 + 逐支日志计数 |
| U2 | **第 10 步脚本缺失** | `build\_run_gates_r93.ps1:28` 调用 `_probe_r80.mjs`，而 `build/` 下只有 `_probe_r80_ui.mjs` / `_probe_r80_sel.mjs` ⇒ 该步必然失败并留空日志 | 确认是笔误还是待补脚本；r92 链跑的是 `_probe_r80_ui.mjs`（`build/_run_gates_r92.ps1:27`） |
| U3 | **16 步的逐项判据未逐一复核** | §1.2 表中的判据值取自调研 §8.3（r92 时代）+ 直接读源文件；r93 新增第 1 步的判据读自 `build/_probe_r93.mjs` | 换区域前逐支跑一次，对照表复核 |
| U4 | **汇总行数「19 行」** | 由 r92 的 18 行（1+15+2）推得，未实测 r93 | 链跑完后 `Measure-Object -Line` 确认 |
| U5 | **线上回读与部署** | 本次**未执行** `deploy_aiec.py` / `_purge_cf.py` / `_r92_online_check.py`（会写站点目录、上传、清 CDN） | 在有凭据的机器上按 §2.1 顺序跑一遍 |
| U6 | **真机观感** | 所有视觉判据均来自无头 Edge + SwiftShader，**没有**肉眼复核，也没有真 GPU 下的阈值 | 真机打开产物做一次观感复核，并记录真机阈值 |
| U7 | **行号时效** | 本文行号以 2026-12-18 盘上内容为准；`shared/app.js` 处于 r93 工作态，改动后行号会偏移 | 每次改代码后重新核对引用行号 |
| U8 | **单位矛盾（km vs m）** | `DUP_M_*` 注释写「米」而 `MW/MH` 是 km，本次**未**判定产品实际按哪个单位执行 | 读 `shared/app.js:2425-2435` 的实际算式，或用实测去重距离反推 |

---

*本文件只写「验收门禁 / 部署回读 / 迁移参数」三件事；渲染分层、交互、数据管线的细节见 `build/_r93_skill_survey.md`。*
