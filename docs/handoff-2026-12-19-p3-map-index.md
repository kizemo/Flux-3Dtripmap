# Handoff · P3 地图目录页（2026-12-19）

> 自包含交接卡。上一阶段：`docs/handoff-2026-12-19-p2-multi-region.md`（P2 多区域架构收敛）。
> 计划全文：`docs/handoff-2026-12-19-migration-and-plan.md`（P0–P6 路线图 + 待用户拍板项）。
> 本轮完成 **P3 地图目录页**（`regions/catalog.json` + `shared/build_index.py` → `dist/index.html` + `dist/regions.json`），补了无头 Edge 验收探针 `shared/probe_index.mjs`（21/21 PASS），把 `build/deploy_aiec.py` 重写为多区域布局；并按用户授权**已部署 aiec.fun**（4 文件上传远端 sha256 全 OK、Cloudflare 清缓存成功、线上回读 7/7 PASS）。P4–P6 未开始。
> **P3 提交回执**：实现+文档提交 `4f779c8be94bcd03901ff32936e3a11c2077b2a7`（`feat(p3): add map directory page, catalog and multi-region deploy script`，10 文件）+ 回执文档提交 `7e3d3da9296383b26acdc828207b4de703016ef8`（`docs(p3): record commit and push receipts in handoff`），均已 push 到 `origin/main`；部署收口（本文件更新 + `_purge_cf.py` + `online_check_p3.py`）提交见 `git log -- docs/handoff-2026-12-19-p3-map-index.md` 最新一条。

## 1. 背景与目标

- 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`（GitHub `kizemo/Flux-3Dtripmap`，分支 `main`）；上一阶段远端 main = `6ae83eb`（P2 收口）。
- 用户目标：按计划文档 P0→P6 推进，下一步是 **P3 地图目录页**：`dist/index.html` 按七大分区列出 34 个省级行政区卡片（省名、景点数、发版状态、版本日期），数据由构建时生成的 `regions.json` 注入；链接一律相对路径 `./<code>/index.html`（`file://`、exe、aiec.fun 三处通用）；验收 = 无头 Edge 断言卡片数 / `href` / 逐卡进入后 `window.__READY===true` / 375px 窄屏不重叠。
- 约束沿用：不改上海/河南地图的共享运行时与数据；不改历史 handoff 文档；不迁 `_`/`dbg_`/`diag_`/`patch_`/`apply_` 一次性脚本；**不部署**（未授权）。

## 2. 本轮新增 / 改动文件（盘上回读，2026-12-19）

| 路径 | 大小 | sha256 | 说明 |
|---|---|---|---|
| `regions/catalog.json` | 4,212 B | `E97F4EFC5D5D…` | 目录元数据：7 大分区 + 34 个省级行政区的展示名/省级全称/状态/版本日期 |
| `shared/build_index.py` | 13,105 B | `7B7D1CE29F1A…` | 目录页生成器（内含静态 HTML/CSS 模板）：`python shared/build_index.py` → `dist/index.html` + `dist/regions.json` |
| `shared/probe_index.mjs` | 8,459 B | `76D7DA22AC4C…` | 目录页无头 Edge 验收探针（21 项断言） |
| `dist/index.html` | 23,732 B | `760D2709B0C1…`（全量 `760D2709B0C17DB70740E26FA5163F6C5190FB31A91565806A8176FEEFF4476C`） | 地图目录页（static HTML + 内联 `window.__REGIONS`，无外网依赖） |
| `dist/regions.json` | 11,692 B | `CDB8EB5FECAC…` | 目录数据（与内联 `window.__REGIONS` 同构） |
| `build/deploy_aiec.py` | 6,090 B | `1991EA742569…` | 重写为多区域部署脚本：默认部署目录页 + `regions.json` + 全部 `dist/<code>/index.html`；支持 `--index`、`--region <code>`、`--dry`、`--list`；远端逐文件 sha256 回读 |
| `README.md` | — | — | 更新目录结构表；订正上海版口径为 `2,578 个景点 · 31 个城市 · 约 28 MB`（原 `1005 / 33 / 约 27 MB` 是 r85 基线旧值） |
| `docs/naming-convention.md` | — | — | 增补 `regions/catalog.json`、目录页生成命令、探针与状态约定 |
| `build/_purge_cf.py` | — | — | 清缓存 URL 列表由 2 条扩为 7 条（目录页、`regions.json`、`sh`/`henan` 的目录与 `index.html`） |
| `build/online_check_p3.py` | 5,267 B | — | P3 线上回读：7 个 URL 流式拉取 + 剔除 Jetpack/CF 注入后与 `dist/` 比 sha256，报告写 `build/logs/online_check_p3.json` |
| `docs/handoff-2026-12-19-migration-and-plan.md` | — | — | P2 标 ✅、P3 标 ✅（已上线，线上回读 7/7 PASS） |

## 3. 本轮改动详情

### 3.1 `regions/catalog.json`
- `groups`：7 个分区（顺序：华东 8 / 华中 3 / 华南 5 / 华北 5 / 东北 3 / 西北 5 / 西南 5，合计 34 个省级行政区，代码与 `docs/naming-convention.md` 34 省表一致）。
- `regions`：每个代码给 `name` / `province` / `status` / `date`；状态取值 `online`（已上线）、`ready`（待上线，产物已生成）、`wip`（制作中）、`planned`（未开始），显示文案分别为 已上线 / 待上线 / 制作中 / 未开始。
- 当前状态：`sh` = `online`（date `2026-12-19`）；`henan` = `ready`（date `2026-12-19`）；其余 32 个 = `planned`。`sh` 的 province 写作「上海市 · 周边 5 小时自驾圈」。

### 3.2 `shared/build_index.py`
- 校验 catalog 一致性：分组内代码必须在 `regions` 定义、不得重复、`regions` 全部归入分组、状态合法；`online`/`ready` 区域缺 `dist/<code>/index.html` 直接 `sys.exit` 报错。
- 由 `dist/<code>/index.html` 解析 `window.__SPOTS=`（`json.JSONDecoder.raw_decode`）得到**产物实际载入**的景点数与城市数，而不是读 `data/spots.json` 原始条数；同时算产物体积 MB。
- 卡片排序：组内按状态优先级（online → ready → wip → planned），同状态按 catalog 顺序。可点击卡片 = `<a class="card avail" href="./<code>/index.html" data-code=… data-status=…>`；未开始卡片 = 不可点击 `<div class="card">`。
- 目录页：深色主题沿用 `shared/app.css` 色板（`#0b1a2b/#123047/#f4a261/#37c989` 等），无外链字体/CDN；顶部统计（若已收录 / 省级行政区 / 景点数）、分组标题（`N 个省级行政区 · M 张已收录`）、卡片（省名 + 状态徽标 + 省级全称 + 景点数/城市数 + 版本日期/体积/「进入地图 →」）、页脚；≤480px 单列布局。
- 产出 `dist/regions.json`（`generated` / `summary` / `groups[].regions[]`，每张卡片含 `code,name,province,status,statusLabel,date,spots,cities,sizeMB,href`）。
- 注：Windows 下 `open(..., "w", encoding="utf-8")` 默认 CRLF 换行，`dist/index.html` 实际 23,732 B（脚本日志打印的是字符层 UTF-8 字节数 23,566 B，以盘上 `Get-FileHash`/Length 为准）。

### 3.3 `shared/probe_index.mjs`
- `node shared/probe_index.mjs [--html file-url] [--out report.json] [--shot-dir dir]`；默认读取 `dist/index.html`，报告写 `build_hn/logs/probe_p3_index.json`，截图写 `build_hn/logs/p3_index.png`、`p3_index_375.png`、`p3_enter_sh.png`、`p3_enter_henan.png`。
- 断言 21 项：标题、34 张卡片、7 个分组、`window.__REGIONS` 注册数 34、2 个可点击链接（`./sh/index.html`、`./henan/index.html`）、链接目标文件存在、桌面端无横向溢出、`dist/regions.json` 存在且 34 区域 / 7 分组；逐卡点击进入后 `window.__READY===true`、URL 指向 `./<code>/index.html`、无页面异常；375px 窄屏无横向溢出 / 卡片无重叠 / 卡片均在视口内 / 仍渲染 34 张卡片；无 JS 错误、无 console error。

### 3.4 `build/deploy_aiec.py`（重写，未上传）
- 目标布局：`/tripmap/index.html`（目录页）、`/tripmap/regions.json`、`/tripmap/<code>/index.html`（各区域）；本地镜像 `E:\办公文件\L1网站\tripmap\` 同布局。
- 模式：默认全部（目录页 + regions.json + 所有 `dist/<code>/index.html`）；`--index` 只部署目录页 + regions.json；`--region <code>` 只部署某区域；`--dry` 只复制到本地镜像不上传；`--list` 只列待部署文件不写盘不上传（`python build\deploy_aiec.py --list` 已实测，列出 4 项，exit 0）。
- 上传流程：`paramiko` SFTP 建远程子目录 → 逐文件 `put` → `stat` + 远端 sha256 回读与本地比对，任一失败 exit 1。`--help`/`--list` 不依赖 `paramiko` 连接。
- 注意：**尚未实际执行 `--dry` 或上传**（`E:\办公文件` 与远程均未触碰）；上线后旧直链 `https://www.aiec.fun/tripmap/` 会变成目录页，上海版地址变为 `/tripmap/sh/index.html`。

### 3.5 上海版本数据口径订正
- 盘上实证：`dist/sh/index.html` 的 `window.__SPOTS` = **2578 条**、`tier` 分布 A 268 / B 969 / C 907 / D 434、`city` 31 个；`data/spots.json` 同为 2578 条（`meta.merge.added=1613`、`merge.total=2618`、`driveModel.n=1005` 是拟合样本数）。r92 合并去重后为 2578 条（见 `docs/handoff-2026-12-18f.md`）。
- 因此 README 原先的「1005 个景点 · 33 个城市 · 约 27 MB」是扩展前 r85 基线旧值，本轮已订正为「2,578 个景点 · 31 个城市 · 约 28 MB」；河南 245 景点 / 18 地市不变。
- 目录页汇总景点数 = 2578 + 245 = **2,823**。

## 4. 验收证据（盘上回读）

| 项 | 结果 |
|---|---|
| 生成命令 | `python shared\build_index.py` → exit 0；输出 `written: …\dist\index.html 23566 bytes(字符层) \| index.html \| regions.json \| groups 7 \| provinces 34 \| available 2 \| spots 2823`；`华东: sh(online)`、`华中: henan(ready)` |
| 产物回读 | `dist/index.html` 23,732 B / `760D2709B0C17DB70740E26FA5163F6C5190FB31A91565806A8176FEEFF4476C`；`dist/regions.json` 11,692 B / `CDB8EB5FECAC778795E8F66F41C0B4D034F1C32A069A7AD02F83E916C546F969` |
| 目录页探针 | `node shared\probe_index.mjs` → **21/21 PASS**，`ALLDONE`，exit 0，`elapsedMs=79886`；报告 `build_hn/logs/probe_p3_index.json`（`ok=true, checks=21`） |
| 探针桌面断言 | 标题 `Flux-3Dtripmap · 3D 旅行地图集`；卡片 34；分组 7：华东 8 / 华中 3 / 华南 5 / 华北 5 / 东北 3 / 西北 5 / 西南 5；状态计数 online 1 / ready 1 / planned 32；统计 `2 张地图已收录 / 34 个省级行政区 / 2,823 个景点`；`overflowX=0`；两链接 `./sh/index.html`、`./henan/index.html` 目标文件均存在 |
| 探针逐卡进入 | 点击 sh → 标题 `上海周边 3D 旅行地图 · 5 小时自驾圈`，`__READY===true`，`__SPOTS` 2578，consoleErrors 0 / pageErrors 0；点击 henan → 标题 `河南 3D 旅行地图 · 全域景点`，`__READY===true`，`__SPOTS` 245，consoleErrors 0 / pageErrors 0 |
| 探针 375px 窄屏 | `innerWidth=375`，`scrollWidth=375`，`overflowX=0`，`overlaps=0`，`outside=0`，`cards=34`，`cardWidths=[351,351]` |
| 探针异常计数 | `consoleErrors=[]`、`pageErrors=[]`、`failedReq=[]` |
| 截图 | `build_hn/logs/p3_index.png`、`p3_index_375.png`、`p3_enter_sh.png`、`p3_enter_henan.png` |
| 语法/脚本检查 | `python -m py_compile build\deploy_aiec.py shared\build_index.py` → exit 0；`python build\deploy_aiec.py --list` → 列出 `/tripmap/index.html`(23,732 B)、`/tripmap/regions.json`(11,692 B)、`/tripmap/henan/index.html`(12,019,341 B)、`/tripmap/sh/index.html`(28,273,886 B)，exit 0 |
| 部署上传（`python build\deploy_aiec.py`，用户授权后执行） | 4 文件本地镜像 `E:\办公文件\L1网站\tripmap\` 就位并 SFTP 上传 `/var/www/wordpress/tripmap/`，远端 sha256 全部 OK，exit 0：`index.html` 23,732 B / `760d2709b0c17db7…`（0.1s）；`regions.json` 11,692 B / `cdb8eb5fecac7787…`（0.1s）；`henan/index.html` 12,019,341 B / `c04e4d1c99e9f1b8…`（7.5s）；`sh/index.html` 28,273,886 B / `9a78d2c1f2df4219…`（18.0s） |
| 清 CF 缓存（`python build\_purge_cf.py`） | `PURGE_SUCCESS= True ERRORS= []`，exit 0（7 个 URL 一次 purge） |
| 线上回读（`python build\online_check_p3.py`） | **7/7 PASS**，mismatched=0 / fetch_failed=0，exit 0，报告 `build/logs/online_check_p3.json`；全部 200：`/tripmap/` 与 `/tripmap/index.html` 24,204 B（delta +472，剔除 Jetpack link + CF beacon 后 23,732 B = 本地 `760d2709b0c17db7…`，raw `6426186f7e19a20b…`）；`/tripmap/regions.json` 11,692 B（delta 0 = `cdb8eb5fecac7787…`）；`/tripmap/sh/` 与 `/tripmap/sh/index.html` 28,274,358 B（delta +472 → 28,273,886 B = `9a78d2c1f2df4219…`，raw `eb15700bccf4cab5…`）；`/tripmap/henan/` 与 `/tripmap/henan/index.html` 12,019,813 B（delta +472 → 12,019,341 B = `c04e4d1c99e9f1b8…`，raw `fbbe327457916c97…`） |

## 5. 未做 / 未验证

- **已上线**（用户授权后完成）：`https://www.aiec.fun/tripmap/` 现为目录页（旧直链不再直达上海版），上海版 `https://www.aiec.fun/tripmap/sh/`、河南版 `https://www.aiec.fun/tripmap/henan/`、`https://www.aiec.fun/tripmap/regions.json` 均 200 且剔除服务器注入后与本地 sha256 一致。未在**线上 URL** 上跑浏览器点击测试（线上剔除注入后与本地逐字节相同，本地探针 21/21 已覆盖）；未保留旧线上文件的显式备份（远端原 `index.html` 被目录页覆盖；本地上海产物仍为 `dist/sh/index.html`）；`--dry` 模式未单独实跑（因为 `--dry` 会写站点本地镜像，直接跑了默认全量上传）。
- **P2 遗留项仍有 3 项未做**：`shared/probe.mjs --region <code>` 统一探针（仍是河南专用 `build_hn/probe_hn.mjs`）；`fit_view.mjs` 自动默认视角推导接入；模板统一（太阳方位 315° vs 着色器≈216°、`SAT_TINT` 注释 32% vs 0.28、车程色硬编码 4 处）。P2 遗留中的 `deploy_aiec.py` 多项参数化本轮已完成。
- 目录页只跑了无头 Edge + SwiftShader 数值/结构断言与截图，**未肉眼复核**桌面与 375px 截图；未在真机移动浏览器实测。
- `skill-tripmap/` 与部署副本 `D:\Users\Duanyi\.minimax\skills\tripmap\` 本轮未改（共享地图模板/运行时代码未变，技能内容仍准确）。
- P4（上海迁 `regions/sh/` + 共享模板、首批省份扩展）、P5（双通道分发 + Tauri exe）、P6 收口未开始。
- P2 的 `dist/sh/index.html`「仅改名移动未重建」状态未变。

## 6. 下阶段建议

1. **P3 已上线**（2026-12-19）：`https://www.aiec.fun/tripmap/` 目录页 + `/tripmap/sh/` + `/tripmap/henan/` + `/tripmap/regions.json` 回读 200 且剔注入后 sha 与本地一致。后续每次部署：`python build\deploy_aiec.py`（全部）或 `--region <code>`（单区域）→ `python build\_purge_cf.py` → `python build\online_check_p3.py`；注意 `online_check_p3.py` 的 `TARGETS` 与 `_purge_cf.py` 的 `URLS` 目前写死 P3 这批路径，新增区域时同步追加。
2. **P2 遗留收口**：`shared/probe.mjs --region <code>` 统一探针；`fit_view.mjs` 接入推导；模板统一太阳方位/`SAT_TINT`/车程色硬编码。
3. **P4**：上海版迁入 `regions/sh/` + 共享模板（同时 `dist/sh/index.html` 由 `shared/build.py sh` 产出）；按批扩展江苏/浙江/安徽；每新增一省更新 `regions/catalog.json`（改状态/日期）并重跑 `python shared\build_index.py`。
4. **P5**：通道 A 多文件部署（`deploy_aiec.py` 已具备多区域骨架，补备份/回滚与 `_purge_cf.py` + 线上回读参数化）；通道 B Tauri v2 壳加载 `dist/` 目录页；待用户拍板项见计划 §3（exe 体积策略、大省范围、港澳台）。
5. **P6**：每阶段更新计划状态 + README + handoff。

## 7. 本轮工具坑（供复用）

- **禁止 `git add -A`**：`build_hn/` 下有大量未跟踪的一次性脚本与 `logs/`/`cache/`；本轮显式 `git add` 以下 10 个文件：`README.md docs/naming-convention.md docs/handoff-2026-12-19-migration-and-plan.md docs/handoff-2026-12-19-p3-map-index.md regions/catalog.json shared/build_index.py shared/probe_index.mjs dist/index.html dist/regions.json build/deploy_aiec.py`。探针报告/截图留在 `build_hn/logs/` 未入库（与 P2 一致）。
- 目录页景点数/城市数必须从 `dist/<code>/index.html` 的 `window.__SPOTS` 解析：上海 `data/spots.json` 有 2578 条（不是旧摘要/README 的 1005），产物内也是 2578 条；若误读旧文档或 `driveModel.n=1005` 会得到错误卡片数字。
- Windows Python 文本写默认 CRLF：`len(html.encode())` 与盘上文件大小会差换行数（本轮 23,566 vs 23,732）；台账数字一律用 `Get-FileHash` / `Length` 回读。
- `node shared\probe_index.mjs` 一次约 80s（大头是点击进入上海版 28MB 页面并等 `__READY`）；在 bash 里会被自动转后台，用 `task_output` 等终态即可。
- 探针里 `page.click('a.card[data-code="sh"]')` 会等待导航 load，随后 `waitForFunction('window.__READY === true')`；SH 版与河南版都暴露了 `window.__READY` 与 `window.__SPOTS`。
- `python build\deploy_aiec.py --list` 是只读安全自检（不写 `E:\办公文件`、不连 SFTP）；不要随便跑 `--dry`（会写站点本地镜像）。
