# N47 round27 交接文档 —— 定位权限申请不到授权框：页内弹窗讲清原因与开启方法

- 日期：2026-12-30
- 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`
- 上一棒：`docs/handoff-2026-12-30-n47-round26-auto-locate-gps-net.md`（N47 round26：打开页面即申请权限 + GPS/网络双模回退）
- 台账：`docs/plan-national-map-2026-12-20.md` 第 53 条（round26）→ 本轮追加第 54 条

---

## 1. 本轮用户反馈（原话）

> 点击定位按钮，页面提示"定位权限被拒绝"，如附图，但并没有弹出权限申请弹窗。请解决这个问题，或者在页面弹窗讲解获取权限的方法。

用户当轮同时指定：先完整阅读 `docs/handoff-2026-12-30-n47-round26-auto-locate-gps-net.md` 与 `docs/plan-national-map-2026-12-20.md`（第 53 条起），自行掌握背景、目标、进度、遗留与验证口径后再动手。

## 2. 背景（承接 round26 的状态）

round26 已实现「打开浏览器即申请一次定位权限 + 高精度失败自动回退网络定位」，改动 `shared/app.js`、`shared/index_template.html`、`shared/app.css`，重建三张产物；定位探针 33/33 PASS、全量门禁 12 步 EXIT=0（00:24:36 → 00:52:54）；**未部署、未 commit、未 push、未重建安装器**；round26 遗留未验证项正是「真实浏览器上的定位权限弹窗与真实 GPS/网络定位结果」。

本轮用户反馈的正是那个遗留项：**授权框没有出现**，页面却显示「定位权限被拒绝」。

## 3. 根因（已坐实）

`shared/app.js` 的 `geoContextOk()` 判定定位可用性的口径是 `window.isSecureContext`，而 Chrome / Edge 在 `file://` 页面上 `isSecureContext === true`。于是代码对 `file://` 页面照样发起定位请求，浏览器按安全策略**直接返回 `code 1 (PERMISSION_DENIED)` 且不弹任何授权框**；页面把 code 1 一律翻译成「定位权限被拒绝」，于是出现「提示被拒绝、却没有授权框」的矛盾现象。

「不弹框就拒绝」共三类根因，处置方式不同：

| 根因 | 现象 | 正确解法 |
| --- | --- | --- |
| ① 用 `file://` 本地文件打开 | Chrome / Edge 一律拒绝，**从不弹框**；改系统设置也没用 | 换 https 线上地址，或用 localhost 本机服务打开 |
| ② 非安全来源（普通 http 且非 localhost） | 同上，直接拒绝不弹框 | 换 https / localhost；桌面壳 `http://tripmap.local/` 属此类 |
| ③ 用户此前点过「拒绝 / 阻止」 | 浏览器记住该站点选择，后续立刻拒绝，不再弹框 | 在「网站设置 → 位置」改回允许后刷新 |

三者无法在页面端靠改代码消除授权框——**真正拿到授权只能换来源或改浏览器设置**。因此本轮采取的路线是：**保留请求、事后诊断**，在页面里把「为什么没弹框」和「怎么开启」讲清楚，并给可执行出口。

## 4. 目标

1. 点击顶栏「定位」被拒时，页面**必须弹窗**讲清：来源类型、浏览器、当前定位权限状态、错误码，以及分情形的开启步骤；
2. 给出可执行出口：打开线上版（https）、复制浏览器设置网址、系统定位设置、重新申请定位、手动选点；
3. 顺带修掉一个真 bug：指引里给出的 localhost 地址原本 404（见 §6.3）；
4. 不破坏既有门禁（尤其 N34 文字审计 T2「文字元素无 box-shadow」与像素门禁）。

## 5. 交互流程（改后的用户视角）

```
打开页面
  ├─ 自动申请权限（round26 既有）
  │    ├─ 允许 → 定位成功，出标记 + 飞镜头
  │    └─ 拒绝 → 提示条可点：「定位权限被拒绝 · 点此查看如何开启定位权限」（不自动弹窗，避免污染门禁截图）
  └─ 用户点顶栏「定位」
       ├─ 状态正常 → 发起定位请求
       ├─ 被拒且「还没看过指引」→ **自动弹出获取权限指引弹窗**（本轮新增）
       │      弹窗按来源分情形给步骤，并给 5 个出口：重新申请定位 / 打开线上版 / 系统定位设置 / 复制设置网址 / 手动选点
       ├─ 被拒且「已看过指引」→ 直接进入手动选点（省事路径）
       └─ 手动选点中再点按钮 → 取消选点
```

要点：**指引弹窗只在用户主动点击「定位」且被拒后弹**，页面加载期不自动弹（否则 N30/N34/N36/N37/N40 的页面截图会被遮罩污染、暖墨像素比例会掉，也会打扰 APP 桌面壳启动）。

## 6. 改动清单

### 6.1 `shared/app.js`（定位权限指引与流程）

新增区块「N47 round27：定位权限指引」：

- `geoGuideShown`（模块级 `let`）：是否已展示过指引；
- `GEO_ONLINE_BASE = 'https://www.aiec.fun/tripmap/'`；
- `geoOriginKind()`：来源分类 → `https` / `loopback` / `insecure` / `file` / `other`；
- `geoIsChromium()`、`geoDesktopShell()`（识别桌面壳 `http://tripmap.local/`）、`geoRegionCode()`（当前区域 cn/sh/henan）；
- `geoLocalUrl()`（本机服务地址）、`geoOnlineUrl()`（线上地址）、`geoSettingsUrl()`（`edge://settings/content/location` / `chrome://…` / `about:preferences#privacy`）；
- `geoPermState()`（Permissions API 读 `geolocation` 状态）、`geoPermLabel()`、`geoOriginLabel()`；
- `geoDeniedMessage()`：按来源给出不同的拒绝文案（本地文件 / 非安全来源 / 通用）；
- `geoGuideContent(kind, perm)`：**四套分情形步骤**（file:// / 非安全来源 / 权限已被记住拒绝 / 通用兜底）；
- `openGeoPermGuide()`、`closeGeoPermGuide()`、`openSystemLocationSettings()`（`ms-settings:privacy-location`）、`copyGeoSettingsUrl()`（剪贴板 + `execCommand` 兜底）、`initGeoPermDlg()`（按钮绑定 + Esc / 点背景关闭）。

流程与状态：

- `state.geo` 增加 `err`（错误码）；`GEO_STATUS_TEXT.denied` 改为「定位权限被拒绝 · 点此查看如何开启定位权限」；
- `geoFail(status, msg, errCode)` 记录错误码，且 `status === 'denied'` 时**重置 `geoGuideShown = false`**（新一次拒绝 ⇒ 下次点击重新给出指引）；
- `syncGeoUI()`：denied 态给 `#geoToast` 加 `act` 类（可点击）；被拒且未看过指引时按钮文案保持「定位」、title 改为「定位权限被拒绝 · 点击查看如何开启定位权限（看过指引后再点即手动选点）」，看过指引后按钮切「手动选点」；
- 顶栏按钮处理器：`s === 'denied' && !geoGuideShown` ⇒ **先弹指引并 return**；否则按原逻辑走手动选点；
- `geoLocate(fromUser)`：用户点击触发的定位被拒时 `setTimeout(openGeoPermGuide, 260)` 自动弹指引；加载期自动申请被拒只显示可点击提示条；
- `initGeoUI()`：提示条点击 ⇒ 打开指引；`initGeoPermDlg()` 绑定弹窗按钮；
- `__app.geo` 暴露 `origin()` / `permState()` / `guide()` / `guideOpen()`，`state()` 增加 `guideShown` / `err`（供探针断言）。

### 6.2 `shared/index_template.html`（弹窗骨架）

在 `#geoToast` 之后插入 `#geoPermDlg` 弹窗（`#geoPermCard` / `#geoPermWhy` / `#geoPermState` / `#geoPermSteps` / `#geoPermExtra` + 按钮 `geoPermRetry` / `geoPermOnline` / `geoPermSys` / `geoPermCopy` / `geoPermPick` / `geoPermClose`）。

**刻意不使用 box-shadow**（规避 N34 门禁 T2「文字元素无 box-shadow」），卡片用不透明底色 `#132030` 保证对比度（T3）。

### 6.3 `shared/app.css`（样式）

新增 `#geoToast.act{pointer-events:auto;cursor:pointer;white-space:normal;max-width:min(560px,88vw);text-align:center;line-height:1.5}`、`#geoPermSteps li` 间距与 `::marker` 色、`#geoPermCard h3` 字距。

### 6.4 `app/serve_local.cmd`（新建 + 本轮修 bug）

纯 ASCII、CRLF：在 `dist` 目录起 `py -3 -m http.server 8765 --bind 127.0.0.1` 并打开 `http://127.0.0.1:8765/cn/index.html`（localhost 属安全来源 ⇒ 浏览器**会**真的弹授权框）。

**本轮修掉的 bug**：初版脚本在**项目根**起服务，而页面在 `dist\cn\index.html`，导致指引里给出的 `http://127.0.0.1:8765/cn/index.html` 直接 404，用户按指引操作仍然失败。改为伺服 `dist` 目录后与 `geoLocalUrl()` 的口径完全一致（已实测 HTTP 200）。

### 6.5 `reports/n47_probe.mjs`（门禁同步）

- 新增 `CFG_NOAUTO` 注入（`geoAuto:false`），用于验证「用户点击后」这条路径；
- 新增 **I 组 8 项**：I1 拒绝后提示条可点且弹窗不自动弹；I2 指引命中 file:// 现状 + `serve_local.cmd` + `127.0.0.1:8765` + 权限状态行 + 无 emoji；I3~I6 弹窗按钮（手动选点 / Esc 取消 / 复制设置网址 / 关闭）；I7~I8 关自动申请后用户点击被拒 ⇒ 弹窗自动弹出；
- **B 组随新流程调整**：B1 改为断言按钮仍是「定位」且 title 含「定位权限被拒绝」；B2 改为「点击 #geoBtn ⇒ 弹指引且 `picking=false`」；新增 **B2b**「点 #geoPermPick ⇒ `picking=true`、cursor=crosshair、提示条含「点击地图选择当前位置」与「Esc」」；B3 / B4 保持（看过指引后再点按钮直接进选点）。

## 7. 验证口径

- **功能口径**：被拒 ⇒ 弹窗必弹；弹窗按来源分情形给步骤且步骤可执行；被拒路径不产生标记、不误飞镜头；手动选点与图层开关回归不受影响。
- **回归口径**：`reports/_n47_gates.ps1` 12 步（3 次构建 + n47_probe + n47_pixel_gate + n37_probe + n30_probe + n34_probe + n36_probe + n40_province_probe + pack_app + check_n44_app_package）全绿才算收口。
- **门禁结果**：见 §9（盘上回读）。
- **人工口径（未自动化，需用户）**：在 Edge 打开线上地址或 `http://127.0.0.1:8765/cn/index.html`，确认浏览器**真的弹出**定位授权框、选「允许」后出现「当前位置」标记并飞镜头；或在地址栏图标 → 网站设置 → 位置改回允许后刷新复验。

## 8. 未做 / 未验证 / 下一棒

- **未部署**（线上仍是 round23/round26 之前的状态）、**未 commit / 未 push**（本轮无当轮授权；且按项目规矩部署须当轮授权）。
- **未重建安装器**：NSIS `makensis` 不在 PATH ⇒ `app/Flux-3Dtripmap-Setup-1.0.0.0.exe` 沿用旧包体；便携 zip 由门禁 `pack_app` 步重新打包。
- **未验证（必须人工）**：真实浏览器里的授权框弹出与真实定位结果——这正是 round26 的遗留项，也是本轮用户反馈本身；页面端已把三种根因的解法都写进弹窗，但「用户实际处在哪种来源」只能由用户在真机确认。
- **下一棒候选**：① 用户授权后部署 + 白名单 commit/push；② 真机回填结论（允许后是否有标记、精度多少）；③ 若要发 APP 新版，先把 `makensis` 装上再重建安装器；④ 清理越界残留目录 `F:\soft\00selfmade\Flux_3Dtrimmap\`（属用户数据删除，需当轮授权）。

## 9. 本轮工具坑

1. 仓库文本为 **CRLF**：Python 补丁脚本必须先按 CRLF 归一化再做精确替换，否则多行替换 0 命中（本轮 `reports/_n47_r27_patch.py`、`reports/_n47_r27b_patch.py` 已按此实现，且每个 old 串必须**恰好命中 1 次**，否则 `PATCH_FAIL` 退出）。
2. **MCP 浏览器扩展禁止导航本地 `file://`**（`Navigating to local URL is not allowed`）⇒ 真机 file:// 场景须改用 Playwright 直接起 Edge。
3. `Set-Location` 后再 `*>` 重定向会被本地硬安全策略拦截 ⇒ 门禁日志改由 `.ps1` 脚本内 `Out-File -Encoding utf8` 写 `reports\_n47_gates.log`。
4. 全量门禁 12 步约 30 分钟（无头 Edge + SwiftShader 慢），**不可用 600s 命令上限前台跑**，必须后台执行并读日志。
5. 补丁脚本只能改磁盘文本，**改完必须重建三张产物**再跑门禁，否则探针测的是旧壳。

## 10. 门禁结果（盘上回读）

（本节数字全部从盘上产物与 `reports/_n47_gates.log` 回读，勿凭摘要抄写。）

**门禁实跑**（`reports/_n47_gates.ps1`，12 步，2026-12-30 09:42:50 → 10:17:17，日志 `reports/_n47_gates.log`）：**EXIT=0 共 12 步、非 0 共 0 步**。

| 步骤 | 结果 |
| --- | --- |
| `shared/build.py cn` / `sh` / `henan` | EXIT=0 ×3（cn 1.09 MB / sh 28.53 MB / henan 12.27 MB） |
| `reports/n47_probe.mjs` | **== N47 PROBE: 42/42 PASS, FAIL=0 ==**（round26 为 33 项；本轮 +I 组 8 项 +B2b） |
| `reports/n47_pixel_gate.mjs` | == N47 PIXEL GATE: 7/7 PASS, FAIL=0 ==（定位 UI 全在 DOM 层，WebGL 画布像素零改动） |
| `reports/n37_probe.mjs` | === N37 SUMMARY: PASS=22 FAIL=0 === |
| `reports/n30_probe.mjs` | === N30 SKETCH PROBE: 32/32 PASS === |
| `reports/n34_probe.mjs` | TOTAL=19 PASS=19 FAIL=0（文字审计；隐藏弹窗不触发 T2「文字元素无 box-shadow」） |
| `reports/n36_probe.mjs` | N36 TOTAL=20 PASS=20 FAIL=0 |
| `reports/n40_province_probe.mjs` | TOTAL=42 PASS=42 FAIL=0 |
| `reports/pack_app.py` | PACK OK（APP index.html 1,089,898 B，源 1,090,085 B） |
| `reports/check_n44_app_package.py` | === N44 APP PACKAGE CHECK: 10/10 PASS === |

**盘上回读的产物与源文件数字**：

| 文件 | 字节 | sha16 |
| --- | --- | --- |
| `shared/app.js` | 366,248 | `80DD7DD8249AF61C` |
| `shared/index_template.html` | 17,349 | `0093B271331CB53D` |
| `shared/app.css` | 35,666 | `3316C54A8102D382` |
| `app/serve_local.cmd` | 1,424 | `FE4BC628CA709B10` |
| `reports/n47_probe.mjs` | 40,386 | `145A82F5CD58D8C6` |
| `dist/cn/index.html` | 1,090,085 | `240AD59AFEAE145F` |
| `dist/sh/index.html` | 28,528,523 | `4052DBD56C72300E` |
| `dist/henan/index.html` | 12,266,829 | `EA3FE63D8B2B3832` |
| `app/Flux-3Dtripmap-Portable-1.0.0.0.zip` | 17,728,682 | `FF5B1EFAA5BB5739` |
| `app/Flux-3Dtripmap-Setup-1.0.0.0.exe` | 15,156,802 | `6B05E37C868B4137`（**未重建**，沿用旧包体） |

**本机 localhost 路径实测**：`app\serve_local.cmd` 在 `dist` 起服务后，`http://127.0.0.1:8765/cn/index.html` 返回 **HTTP 200 / 1,090,085 B**，内容含 `GEO_TITLE_DENIED`（即修 bug 后的正确路径）。

**体积核对**：`shared/app.js` 相对 HEAD（`de51919`，344,822 B）为 +21,426 B / +277 行 / −18 行（`git diff --numstat`），新增函数全部唯一（`openGeoPermGuide` / `geoLocate` / `syncGeoUI` / `geoFail` / `initGeoUI` / `startGeoPick` / `GEO_TITLE_DENIED` 各 ×1），无重复写入。

## 11. 部署 / 线上验收 / 提交推送回执

部署**分 4 步**执行（`--index` → `--region cn` → `--region sh` → `--region henan`；刻意分步是为避开 `dist/base_n34/` 历史残留目录被当成区域整包上传）；共上传 **171 个文件 / 123,317,441 字节**，远端校验一致 **171/171**（FAIL 0），步骤退出码 index=0、cn=0、sh=0、index=0、cn=0、sh=0、henan=0、henan-fix=0。其中 **6 个大文件（>4 MiB）按远端字节数校验**（远端 sha256 回读同样会被服务端掐断），字节级一致性由线上 HTTPS 逐字节比对（O1~O5）兜底。**追加修正（2026-12-30）**：三方比对（本地 / 服务器磁盘 / 线上 HTTPS）发现远端 `henan/index.html` 仍是 **round26 旧文件** —— 同名同尺寸 ⇒ 续传逻辑判定「已上传」直接跳过覆盖（假 OK）；根因是 `upload()` 只看远端字节数、不比内容。已修 `build/deploy_aiec.py`：尺寸相同也必须逐字节校验（≤4 MiB 全量 sha256；大文件比对头/中/尾各 64 KiB），续传前校验远端前缀，不一致即删除重传；重传 `henan` 实测用时 26.6 s（此前「跳过」只要 0.8 s）。复测三方比对：四个文件服务器磁盘与本地产物逐字节一致，线上仅多两种宿主注入（Jetpack EditURI 105 B + Cloudflare beacon 367 B = 472 B）；线上验收由 10/14 变为 **14/14 PASS**。**本轮部署脚本已加固**（`build/deploy_aiec.py`）：1 MiB 分块上传 + 断线自动重连并按远端已有字节数续传 + 单文件最多重试 5 次 + SSH keepalive —— 首次用「整体 put」传 28.5 MB 上海版时被服务端掐断（Socket exception 10054）而中止，加固后重跑通过。Cloudflare 边缘缓存清理 **True**（清理 URL 覆盖目录页 / regions.json / cn / sh / henan）。线上验收（`reports/_n47_r27_online_check.py`）**14 项 / 14 PASS / 0 FAIL**：O1~O5 线上 `index.html`、`regions.json`、`cn` / `sh` / `henan` 三个区域产物剥除宿主注入（Jetpack EditURI + Cloudflare beacon）后与 `dist/` 本地产物逐字节相等；O6~O14 断言本轮定位指引关键标记（`GEO_TITLE_DENIED` / `geoPermDlg` / 提示文案 / `geoPermSteps` / `geoPermSys` / `geoOriginKind` / `geoPermState` / `http://127.0.0.1:8765` / `serve_local`）已上线。提交推送：主提交 `62ddafd`（N47 round27: 定位权限指引弹窗（被拒后首次点击讲清原因与开启方法）+ serve_local.cmd + 门禁 12 步全绿）已推送，工作区与 `origin/main` 同步（## main...origin/main）。**仍待用户本机实测**：在 Edge 打开 `https://www.aiec.fun/tripmap/cn/index.html` 或 `http://127.0.0.1:8765/cn/index.html`，确认授权框是否弹出、允许后是否出现「当前位置」标记并飞镜头；若此前点过「阻止」，需经地址栏图标 → 网站设置 → 位置 → 允许 → 刷新。

**分步部署明细（盘上回读 `reports/_n47_r27_deploy.log`）**

| 步骤 | 参数 | 文件数 | 字节数 | 远端校验一致 | 其中仅校验字节数 | FAIL | 退出码 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| index | `--index` | 2 | 59,959 | 2/2 | 0 | 0 | 0 |
| cn | `--region cn` | 82 | 35,067,671 | 82/82 | 0 | 0 | 0 |
| sh | `--region sh` | 0 | 0 | 0/0 | 0 | 0 | 0 |
| index | `--index` | 2 | 59,959 | 2/2 | 0 | 0 | 0 |
| cn | `--region cn` | 82 | 35,067,671 | 82/82 | 3 | 0 | 0 |
| sh | `--region sh` | 1 | 28,528,523 | 1/1 | 1 | 0 | 0 |
| henan | `--region henan` | 1 | 12,266,829 | 1/1 | 1 | 0 | 0 |
| henan-fix | `--region henan（内容校验后强制重传）` | 1 | 12,266,829 | 1/1 | 1 | 0 | 0 |

**线上验收明细（盘上回读 `reports/_n47_r27_online_check.log`）**

- PASS S1 自测：模拟宿主注入可被完整剥离 | 剥离到 [('jetpack-edituri', 117), ('cloudflare-beacon', 217)] | 还原后与原文一致=True
- PASS O1 线上 index.html 与本地一致 | online 42241 B sha 8341dc7b06a247ec / local 41769 B sha cca41bea63d9b9c3 | 宿主注入 [('jetpack-edituri', 105), ('cloudflare-beacon', 367)]
- PASS O2 线上 regions.json 与本地一致 | online 18190 B sha 77678ed4fdfb3f84 / local 18190 B sha 77678ed4fdfb3f84 | 宿主注入 无
- PASS O3 线上 cn/index.html 与本地一致 | online 1090557 B sha dede3f8a413377b7 / local 1090085 B sha 240ad59afeae145f | 宿主注入 [('jetpack-edituri', 105), ('cloudflare-beacon', 367)]
- PASS O4 线上 sh/index.html 与本地一致 | online 28528995 B sha ea950bc236b09e91 / local 28528523 B sha 4052dbd56c72300e | 宿主注入 [('jetpack-edituri', 105), ('cloudflare-beacon', 367)]
- PASS O5 线上 henan/index.html 与本地一致 | online 12267301 B sha ffff3f7ce5e93205 / local 12266829 B sha ea3fe63d8b2b3832 | 宿主注入 [('jetpack-edituri', 105), ('cloudflare-beacon', 367)]
- PASS O6 线上 cn 含 GEO_TITLE_DENIED | 出现=True
- PASS O7 线上 cn 含 geoPermDlg | 出现=True
- PASS O8 线上 cn 含 定位权限被拒绝 · 点此查看如何开启定位权限 | 出现=True
- PASS O9 线上 cn 含 geoPermSteps | 出现=True
- PASS O10 线上 cn 含 geoPermSys（系统定位设置出口） | 出现=True
- PASS O11 线上 cn 含 geoOriginKind（来源分情形判定） | 出现=True
- PASS O12 线上 cn 含 geoPermState（Permissions API 状态） | 出现=True
- PASS O13 线上 cn 含 http://127.0.0.1:8765（本地服务地址） | 出现=True
- PASS O14 线上 cn 含 serve_local（本地起服务说明） | 出现=True

**提交推送（盘上回读 `git log`）**

- HEAD = `62ddafd`（N47 round27: 定位权限指引弹窗（被拒后首次点击讲清原因与开启方法）+ serve_local.cmd + 门禁 12 步全绿）
- `origin/main` = `62ddafd N47 round27: 定位权限指引弹窗（被拒后首次点击讲清原因与开启方法）+ serve_local.cmd + 门禁 12 步全绿`
- `git status -sb` = `## main...origin/main`
- 台账/交接回填提交 = `060b62c`（上一条 `62ddafd` 为本轮代码提交，本节回执与台账第 54 条由 `060b62c` 落盘）

