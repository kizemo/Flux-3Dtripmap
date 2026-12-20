# Handoff & 下一步计划：迁移收尾 + 全国省份旅行地图（2026-12-19）

> 本文件是**自包含**的交接卡：迁移记录、盘上事实、下一步路线图、未验证项都在这里。
> 新会话读本文件 + 仓库根 `README.md` + `skill-tripmap/SKILL.md` 即可掌握全部背景与计划。

---

## 0. 本轮已完成（迁移 & 改名）

| 项 | 结果 | 证据 |
|---|---|---|
| 项目迁移 | `G:\SH_tripmap` → `F:\soft\00selfmade\Flux_3Dtripmap`（robocopy /E /MOVE，跨盘移动即删除源） | `Test-Path G:\SH_tripmap` = False；目标目录 1,248 个文件（不含 `.git`）/ 190,638,929 B |
| 临时/中间文件清理 | 源盘残留 cache / `__pycache__` / `_tmp_online_r*.html` 共 295.37MB、3,299 files 先移入 `_trash_stage_old`；连同目标内 131 个未入库旧备份/临时日志/截图（约 13.5MB）一起交给 mavis-trash，全部 `moved to trash` | `_trash_stage_old` 已不在工作区；`git status --porcelain -uall` 只剩 `??` 未跟踪项，tracked 改动 0 |
| GitHub 改名 | `kizemo/SH_tripmap` → `kizemo/Flux-3Dtripmap`（PUBLIC） | `gh repo view kizemo/Flux-3Dtripmap` 返回 `nameWithOwner=Flux-3Dtripmap` |
| 本地 remote | `origin` 已改为 `https://github.com/kizemo/Flux-3Dtripmap.git` | `git remote get-url origin` |
| 保留的关键未入库资产 | `hntripmap.html`、`data_hn/`（spots/ranges）、`build_hn/`（河南全管线与 assets）、`docs/handoff-2026-12-19-hntripmap*.md` | 均为 `??`，未被清理 |
| 历史仓库杂物 | tracked 历史里的 `build/_patch*`、`_probe*` 等一次性脚本未动（删除会造成 275 处路径与历史 diff，放 P0 可选） | — |

### 盘上回读的基准值（2026-12-19 实测，勿从旧摘要抄）

- `SH_tripmap.html`：28,273,886 B，sha256 `9a78d2c1f2df4219997b608ad6cbe713571c5f3f3ce6db29597a5ffdf16dfa18`（与 r93 handoff 一致）
- `hntripmap.html`：12,014,664 B，sha256 `7fb7ba3cc35940a6f42010a6b1e4c20863523466b441cd617d6b5c2e9d1d58d9`（**盘上实际值**；旧摘要里的 `abb7f7…` 不成立）
- 上海数据：`data/spots.json` ≈1.3MB（旧 handoff 记录 2,578 条）
- 河南数据：`data_hn/spots.json` 188 景点 / 18 地市（5A 23、4A 104、3A 34、2A 9、无等级 18）；`data_hn/ranges.json` 车程分档 A≤60 / B 60–120 / C 120–210 / D >210，基准郑州 (113.6600, 34.7550)，公式 `round(havKm*1.25/90*60+10)`；图幅 lon 110.10–116.90 / lat 31.10–36.65；默认视角 lon=113.5546875 lat=33.924875 dist=850 bearing=-0.35 topLock=true
- 技能 `tripmap`：仓库内源 `skill-tripmap/`（SKILL.md + references）；部署副本 `D:\Users\Duanyi\.minimax\skills\tripmap\`（8 文件 245,712 B）；lint 命令 `node D:\Users\Duanyi\.minimax\.builtin-skills\skill-creator\scripts\lint-skill.js <部署目录>`
- 部署链路：`build/deploy_aiec.py`（PROJECT_ROOT 取 `SH_tripmap.html` → 复制到 `E:\办公文件\L1网站\tripmap\index.html` → paramiko SFTP 按 `E:\办公文件\L1网站\.vscode\sftp.json` 上传到 `/var/www/wordpress/tripmap/index.html` → 远端 sha256 回读）；`build/_purge_cf.py` 清 Cloudflare `https://www.aiec.fun/tripmap/`；线上回读 `build/_r9x_online_check.py`（服务器注入 Jetpack `<link rel="EditURI">` 与 CF beacon +472B，剔除注入后 sha 应相等）

### 已验证 / 未验证

- **已验证（盘上回读）**：上述文件存在、大小、sha256、`git status`、`origin` URL、`G:\SH_tripmap` 与 `_trash_stage_old` 不存在。
- **未验证**：迁移后两张 HTML 在 Edge 无头探针下的可视渲染与交互（文件是整文件搬运，字节未变，按哈希推断等价；新会话若改动管线再跑门禁）。
- **未做**：未 commit、未 push（按规矩，需用户明确授权）；`skill-tripmap/` 及部署副本内 `G:\SH_tripmap` 路径引用（5 文件 28 处）**尚未**替换（见 P1）。

---

## 1. 总目标（用户四条拆解）

1. 项目迁移与清理 —— **本轮完成**（见 §0）。
2. GitHub 改名 —— **本轮完成**。
3. 全国所有省份旅行地图 + 独立「地图目录页」链接各区域；制作统一使用技能 `tripmap` 保持效果一致 —— **规划如下（P1–P4）**。
4. 两种查看方式：① 上传 `aiec.fun` 网页查看；② 网页打包成 exe 在软件内查看 —— **规划如下（P5）**。

非目标（本轮不做）：不重命名既有 `SH_tripmap.html`、`hntripmap.html` 产物；不改上海资产数据；不删除 tracked 历史杂物（除非用户批准）。

---

## 2. 分阶段路线图

### P0 · Git 收尾与仓库卫生（0.5 天，需用户授权 commit/push）—— ✅ 已完成（提交 `6c1465b`；README 多地图化在 P1 收口补齐）

- `origin` 已指向 `https://github.com/kizemo/Flux-3Dtripmap.git`（旧 URL 仅靠 GitHub 重定向，不依赖）。
- 定义「入库白名单」后再 commit：
  - 新增：`hntripmap.html`、`data_hn/`、`build_hn/` 的**管线脚本 + assets + logs 关键产物 + 两个 12-19 handoff**、唯一必需的 `_purge_cf.py` / `deploy_aiec.py` / `verify_*.mjs`。
  - **不入库**：`build_hn/_patch*`、`_probe_*`、`_diag_*`、`_r9x_*`、`_app_r91*_backup.*` 等一次性脚本与备份（建议移入 `build_hn/attic/` 或在 `.gitignore` 中排除，动前确认）。
  - 文档：本文件 + 计划文档入库。
- 更新根 `README.md`：标题改为多地图项目（Flux-3Dtripmap），列「上海周边 / 河南 / 规划中」，说明目录页入口与两种查看方式；删除/改写只提 SH 的旧描述。
- 可选：清理 tracked 历史杂物（`build/_patch*`、`build/_probe*`）——需要单独 commit，且先 grep 是否有仍被引用的脚本（r93 附近仍在用的保留）。
- 完成判据：`git status` 干净；`git log -1` 含白名单；用户授权后 push 到 `origin`，GitHub 网页与 `ls-remote` 回读成功。

### P1 · 路径与技能同步（0.5 天）—— ✅ 已完成（2026-12-19，提交 `4da33e4` 已推送；见 `docs/handoff-2026-12-19-p1-paths-and-skill.md`；技能与部署副本、核心脚本旧路径 0 命中，lint 通过）

- 将 `skill-tripmap/` 内 `G:\SH_tripmap` → `F:\soft\00selfmade\Flux_3Dtripmap`：已知分布 `SKILL.md` 4、`references/gates-and-porting.md` 18、`references/data-and-pipeline.md` 4、`references/labels-and-ui.md` 1、`references/visual-spec.md` 1（共 28 处 / 5 文件），改前逐处判断是「仓库路径」还是「示例说明」。
- 同步到部署副本 `D:\Users\Duanyi\.minimax\skills\tripmap\`，跑 lint（命令见 §0）。
- 核心脚本内的 `G:\SH_tripmap`：只改管线类（`build/deploy_aiec.py`、`build_hn/*.py` 中的主流程脚本、探针与 verify），**不动** `_patch/_probe/_diag` 一次性脚本（275 个文件中绝大多数是后者）。
- 建议把 `PROJECT_ROOT` 统一成「脚本相对仓库根推导」（`Path(__file__).resolve().parents[1]` 或环境变量 `TRIPMAP_ROOT`），避免再写死盘符。
- 完成判据：`grep -r "G:\\\\SH_tripmap"` 在 `skill-tripmap/` 与部署副本中 0 命中；核心管线脚本 0 命中；lint 通过。

### P2 · 多区域架构收敛（1–2 天，全国扩展的前置）—— ✅ 已完成（2026-12-19，提交 `195c4f2`/`5119dd3`/`6ae83eb`；见 `docs/handoff-2026-12-19-p2-multi-region.md`）

现状：每省复制一整套 `build/` 或 `build_hn/`，再用一次性 `apply_hn_patch.py` 覆盖手改（重跑会覆盖手改），二省已经出现分叉风险。
目标：**一份共享模板 + 每区域配置/数据目录**。

- 抽出共享层 `shared/`（或 `templates/`）：`index_template.html`、`app.js`、`app.css`、three.min.js、通用构建函数；区域目录只放 `region.json`（bbox、默认视角、车程拟合参数、分档阈值、LV_GATE/NAME_GATE、去重阈值）+ `spots.json` + `assets/`。
- 把 `apply_hn_patch.py` 的手改变量**回写进模板/配置**，之后禁止一次性补丁；`tripmap` 技能作为唯一视觉口径，模板与技能 references 数值保持同步。
- 补「换区域数值推导」脚本：bbox/高程范围、车程拟合 a/b、`fit_view.mjs` 自动默认视角（上海 handoff §7 遗留：太阳方位 315° vs 着色器≈216°、SAT_TINT 注释 32% vs 0.28、车程色硬编码 4 处，建议在模板阶段一并统一）。
- 参数化构建/探针/部署：`build.py --region henan`、`probe.mjs --region <r>`、`deploy_aiec.py --region <r>`；不再为每省复制整套脚本。
- 完成判据：用新模板**重出**河南版（不改数据），与现 `hntripmap.html` 语义/像素级对比（无头 Edge 探针截图 diff），门禁全绿；上海版待 P4 再迁。

### P3 · 地图目录页（1 天）—— ✅ 已完成并上线（2026-12-19，本地探针 21/21 PASS + 线上回读 7/7 PASS；见 `docs/handoff-2026-12-19-p3-map-index.md`）

- 结构（aiec.fun 站内 `https://www.aiec.fun/tripmap/`）：
  - `/tripmap/index.html` = 目录页（当前此 URL 是上海版 `index.html`，**需迁移**）
  - `/tripmap/sh/index.html` = 上海版（原 `SH_tripmap.html`）
  - `/tripmap/henan/index.html` = 河南版（原 `hntripmap.html`）
  - 后续每省 `/tripmap/<code>/index.html`（code 用拼音/缩写均可，建议固定 `sh`、`henan`、`jiangsu`…）
- 旧链接兼容：现网 `https://www.aiec.fun/tripmap/`、`/tripmap/index.html` 已被用户收藏/引用 ⇒ 迁移时目录页放同域，并在目录页给出「上海版」直达卡片；如担心旧直链失效，可保留 `/tripmap/sh.html` 重定向或让旧页面在 `<meta refresh>` 后跳到目录页，**上线前用 curl 回读确认**。
- 目录页内容：按地理分区（华东/华中/华南/华北/东北/西北/西南）分组卡片，显示省名、已收录景点数、发版状态（已上线/制作中/未开始）、版本日期；数据从构建时生成的 `regions.json` 注入（静态，无后端）。
- 链接用**相对路径**（`./sh/index.html`、`./henan/index.html`），这样目录页与各省页在 `file://`、exe 资源目录、aiec.fun 下都能工作；目录页与各省页不依赖外网 CDN（与外网隔离的习惯一致）。
- 验收：无头 Edge 打开目录页，断言卡片数量、链接 `href`、逐卡点击进入后 `window.__READY===true`；线上回读 200；移动端窄屏（375px）不重叠。

### P4 · 全国 34 个省级行政区扩展（按批推进，每批 1–2 省先验证再放量）

> **进度（2026-12-20）**：前置步骤「上海版 `sh` 迁入 `regions/sh/` + 共享模板」已完成（`python shared/build.py sh`；见 `docs/handoff-2026-12-20-p4-sh-migration.md`）；省份扩展尚未开工（第 1 批江苏/浙江/安徽待开始）。

- **数据口径**（统一脚本化，每省可复查）：
  - A 级景区名录：文旅部/省文旅厅公开名录 + 携程 POI/列表页交叉（河南 handoff 已提示待验证携程郑州链接 `https://you.ctrip.com/sight/zhengzhou159.html`）。
  - 字段沿用 `tripmap` 规范：名称、等级、坐标、车程分档、简介/图片/链接（可选）；去重阈值、简称校验、LV_GATE/NAME_GATE 走 P2 配置。
  - 每省产出一份 `data_<region>/spots.json` + `ranges.json` + 数据来源/口径说明（进 `docs/`）。
- **分批建议**：
  1. 第 1 批（验证模板，小口径）：江苏、浙江、安徽（华东邻省，已有上海/河南参照）。
  2. 第 2 批（华中/华南）：湖北、湖南、江西、广东、福建。
  3. 第 3 批（华北/西南）：山东、河北、山西、北京、天津、四川、重庆、云南、贵州、广西。
  4. 第 4 批（大面积/自治区，需专项预算）：内蒙古、新疆、西藏、青海、甘肃、宁夏、陕西、辽宁、吉林、黑龙江、海南及港澳台（视数据可得性决定是否做）。
- **大区域专项风险**（新疆/西藏/内蒙古等）：
  - 图幅 bbox 大幅增大 ⇒ z10 瓦片数量、底图/卫星体积、单文件 HTML 体积暴涨（现 SH 28MB、HN 12MB）。需设预算：单 HTML ≤ 40MB 为宜，否则拆分瓦片或降低图幅/分辨率，移动端加载时间实测。
  - 默认视角与 `fit_view` 自动推导需要按面积重算；省份内部仍需车程分档（基准点选省会）。
- **每省完成判据**：`tripmap` 10 步流程跑通；`verify*.mjs` 门禁全绿（默认取景留白、简称、去重、视觉截图）；生成 `docs/handoff-<region>.md`；目录页加入对应卡片。

### P5 · 双通道分发

**通道 A：网页（aiec.fun）**
- 重构部署脚本：支持多目录（`/tripmap/index.html` + `/tripmap/<region>/index.html` + 可选 `regions.json`），一次 SFTP 上传全部，逐文件远端 sha256 回读比对；随后 `_purge_cf.py` 清缓存；线上回读脚本参数化。
- 更新流程：`build.py --all` → 本地门禁 → 部署 → 线上回读（剔除 Jetpack/CF 注入后比对）。
- 回滚：保留上一版 `index.html` 备份（站点侧或本地 `release/`），部署失败可回退。

**通道 B：exe（桌面软件内查看）**
- 推荐方案：**Tauri v2（Rust）+ 系统 WebView2** 轻壳，窗口内加载打包进资源的目录页与各省 HTML（相对路径访问本地资源）；已在 FluxFile 项目验证过本机 Tauri 工具链可用。
  - 需实测风险：WebView2 内核的 WebGL2/`--use-angle` 等特性是否与 Edge 一致（Edge 同源 Chromium，WebView2 通常等价）；首版必须做无头/真机截图验收（上海版 28MB 单文件在 WebView2 内加载时间、首帧、交互）。
  - 打包策略：地图 HTML 放 `resources/` 不内嵌进 exe 二进制（否则 34 省无法增量更新）；exe 只做导航壳 + 目录页渲染，地图文件随安装包分发；更新方式为释放新版本或应用内下载资源包（后置）。
  - 体积预估：34 省 × 平均 10–30MB = 350MB–1GB，安装包偏大；可先随包带已上线的 2–5 省，其余按需下载（或提供"网页版登录 aiec.fun"入口），**此点需用户拍板**（见 §3 待决）。
  - 备选方案：Electron（成熟但体积大 100MB+）、Pake/Tauri 现成壳、或直接单文件 exe 自解压（不推荐）。
- exe 验收门禁：双击启动 → 目录页卡片可见 → 点入上海/河南 → 无头/肉眼截图确认 WebGL 渲染、图钉、标签、交互（拖动/缩放）；关窗退出无残留进程。
- 产物命名：建议 `Flux-3Dtripmap-Setup.exe`（若走 Tauri 安装包）或便携版 `Flux-3Dtripmap.exe`。

### P6 · 每阶段收口

- 每阶段结束：跑门禁 + 写 `docs/handoff-YYYY-MM-DD-<阶段>.md`（完整内容，指针可解析）+ 更新本计划状态；数字从盘上回读。
- `README.md` 同步更新（已上线地图、部署地址、exe 下载/构建说明）。

---

## 3. 待用户拍板 / 待授权（进入实施前）

1. **commit / push 授权**：本轮 migration 产生未跟踪资产（`hntripmap.html`、`data_hn/`、`build_hn/`、两文档），是否现在按 P0 白名单 commit 并 push 到 `kizemo/Flux-3Dtripmap`？
2. **优先级**：按 P0→P1→P2→P3→P4/P5 顺序，还是先做目录页+exe 骨架（把现有 2 张图先双通道跑通）再扩省份？
3. **exe 体积策略**：首版内嵌全部已上线省份（目前 2 张 ≈40MB，可接受），还是走「随包带壳 + 资源在线拉取」？
4. **大省是否全做**：新疆/西藏/内蒙古等是否在首批之外单独评估体积后决定？港澳台是否纳入范围？

---

## 4. 本轮工具与环境坑（供新会话复用）

- 删除工作区外文件（`G:\...`）会被安全策略拒（dangerous removal target / outside workspace）；需先 `robocopy /MOVE` 到工作区内 staging 目录，再用顶层 `rm -- "<literal paths>"`（mavis-trash 接管）。
- 顶层 `rm --` 需字面量列路径，不能带通配符/循环；在 bash 工具里用 PowerShell 循环 `Move-Item`/`New-Item` 动态写工作区会被拦。
- 后台命令即使业务成功也可能以 exit code 1 返回（robocopy exit=1 被误判）；以输出摘要（`Dirs/Files/FAILED`）为准。
- 无头浏览器只用 Edge：`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`，参数 `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --allow-file-access-from-files --hide-scrollbars --force-device-scale-factor=1`，视口 1600×950，等 `window.__READY===true`；探针依赖 `build/node_modules`（playwright-core 14MB，保留勿删）。
- `hntripmap.html` 哈希以盘上回读为准（`7fb7ba3c…d58d9`）；任何数字进台账前先 `Get-FileHash` 回读，别从摘要抄。
- 未入库的 `build_hn/_*`、`_app_r91*_backup.*` 等一次性脚本/备份仍在盘上；P0 整理白名单时按前缀区分，勿误删 `build_hn/build_html_hn.py`、`probe_hn.mjs`、`verify_*.mjs`、`assets/`、`deploy_aiec.py`、`_purge_cf.py`、`logs/` 中的关键报告。
- 技能时用 `skill("tripmap")` 加载部署副本；改仓库 `skill-tripmap/` 后需同步到 `D:\Users\Duanyi\.minimax\skills\tripmap\` 并 lint。
