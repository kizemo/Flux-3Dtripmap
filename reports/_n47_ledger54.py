# -*- coding: utf-8 -*-
"""N47 round27 收口：台账追加第 54 条 + 回填交接文档 §10 门禁结果（数字全部盘上回读）。"""
import sys, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load(rel):
    p = os.path.join(ROOT, rel)
    b = open(p, 'rb').read()
    bom = b.startswith(b'\xef\xbb\xbf')
    t = b.decode('utf-8-sig')
    crlf = '\r\n' in t
    return p, t.replace('\r\n', '\n'), crlf, bom

def save(p, t, crlf, bom):
    if crlf:
        t = t.replace('\n', '\r\n')
    data = t.encode('utf-8')
    if bom:
        data = b'\xef\xbb\xbf' + data
    open(p, 'wb').write(data)

ENTRY = r'''
54. **N47 round27（2026-12-30，定位权限申请不到授权框 ⇒ 页内弹窗讲清原因与开启方法）**：用户反馈「点击定位按钮，页面提示定位权限被拒绝，但没有弹出权限申请弹窗」，承接第 53 条（N47 round26）。①**根因坐实**：`shared/app.js` 的 `geoContextOk()` 以 `window.isSecureContext` 判可用性，而 Chrome / Edge 在 `file://` 页面 `isSecureContext === true` ⇒ 代码对本地文件页照样发定位请求，浏览器按安全策略**直接返回 code 1 且从不弹授权框**（普通 http 非 localhost 同理）；第三类根因是用户此前点过「拒绝 / 阻止」，浏览器记住该站点选择后一律立即拒绝不再弹框。真正拿到授权只能换来源或改浏览器设置，页面端无法代劳 ⇒ 本轮路线 = **保留请求 + 事后诊断**：在页面里讲清「为什么没弹框」与「怎么开启」。②**代码改动 5 文件**：`shared/app.js`（366,248 B sha16 `80DD7DD8249AF61C`；新增「N47 round27：定位权限指引」区块：`geoGuideShown` / `geoOriginKind()`（https·loopback·insecure·file·other）/ `geoIsChromium()` / `geoDesktopShell()`（识别桌面壳 `http://tripmap.local/`）/ `geoRegionCode()` / `geoLocalUrl()` / `geoOnlineUrl()` / `geoSettingsUrl()` / `geoPermState()`（Permissions API）/ `geoPermLabel()` / `geoOriginLabel()` / `geoDeniedMessage()`（按来源给不同拒绝文案）/ `geoGuideContent(kind,perm)`（**四套分情形步骤**：file:// / 非安全来源 / 权限已被记住拒绝 / 通用兜底）/ `openGeoPermGuide()` / `closeGeoPermGuide()` / `openSystemLocationSettings()` / `copyGeoSettingsUrl()` / `initGeoPermDlg()`；`state.geo` 增 `err`；`geoFail()` 记录错误码且 denied 时重置 `geoGuideShown=false`；`syncGeoUI()` 在 denied 态给 `#geoToast` 加 `act` 类，被拒且未看过指引时按钮保持「定位」、title 改为「定位权限被拒绝 · 点击查看如何开启定位权限（看过指引后再点即手动选点）」，看过指引后按钮切「手动选点」；顶栏按钮处理器 `s==='denied' && !geoGuideShown` ⇒ **先弹指引并 return**，看过后再点 ⇒ 直接手动选点；`geoLocate(fromUser)` 用户点击被拒 ⇒ 260 ms 后自动弹指引，加载期自动申请被拒只显示可点提示条（**不在加载期自动弹窗**，避免污染 N30/N34/N36/N37/N40 截图与 APP 桌面壳启动）；`__app.geo` 增 `origin()`/`permState()`/`guide()`/`guideOpen()`）；`shared/index_template.html`（17,349 B sha16 `0093B271331CB53D`；新增 `#geoPermDlg` 弹窗：`#geoPermCard`/`#geoPermWhy`/`#geoPermState`/`#geoPermSteps`/`#geoPermExtra` + 按钮 `geoPermRetry`/`geoPermOnline`/`geoPermSys`/`geoPermCopy`/`geoPermPick`/`geoPermClose`，**刻意不用 box-shadow** 以避 N34 T2，卡片不透明底色 `#132030` 保 T3 对比度）；`shared/app.css`（35,666 B sha16 `3316C54A8102D382`；`#geoToast.act` 可点样式 + 步骤列表排版）；`app/serve_local.cmd`（新建 1,424 B sha16 `FE4BC628CA709B10`，纯 ASCII CRLF，在 `dist` 起 `py -3 -m http.server 8765 --bind 127.0.0.1` → `http://127.0.0.1:8765/cn/index.html`，localhost 属安全来源故浏览器**会**真的弹授权框）；`reports/n47_probe.mjs`（40,386 B sha16 `145A82F5CD58D8C6`；新增 `CFG_NOAUTO` 注入 + **I 组 8 项** + B 组随新流程改：B1 断言按钮仍「定位」且 title 含「定位权限被拒绝」，B2 改「点按钮 ⇒ 弹指引且 picking=false」，新增 **B2b**「点 `#geoPermPick` ⇒ picking=true / cursor=crosshair / 提示条含「点击地图选择当前位置」与「Esc」」）。③**顺手修掉的真 bug**：`serve_local.cmd` 初版在**项目根**起服务而页面在 `dist\cn\index.html` ⇒ 指引给出的 `http://127.0.0.1:8765/cn/index.html` 直接 404（用户照指引操作仍然失败）；改为伺服 `dist` 后与 `geoLocalUrl()` 口径一致，已实测 HTTP 200 / 1,090,085 B / 产物含 `GEO_TITLE_DENIED`。④**门禁**：`reports/_n47_gates.ps1` 12 步实跑 **EXIT=0 共 12 步、非 0 共 0 步**（`2026-12-30 09:42:50` → `2026-12-30 10:17:17`；日志 `reports/_n47_gates.log`）：`== N47 PROBE: 42/42 PASS, FAIL=0 ==`（round26 为 33 项，本轮 +I 组 8 项 +B2b）、`== N47 PIXEL GATE: 7/7 PASS, FAIL=0 ==`、`=== N37 SUMMARY: PASS=22 FAIL=0 ===`、`=== N30 SKETCH PROBE: 32/32 PASS ===`、`TOTAL=19 PASS=19 FAIL=0`（n34 文字审计）、`N36 TOTAL=20 PASS=20 FAIL=0`、`TOTAL=42 PASS=42 FAIL=0`（n40 省级）、`PACK OK`（APP index.html 1,089,898 B，源 1,090,085 B）、`=== N44 APP PACKAGE CHECK: 10/10 PASS ===`。产物 `dist/cn/index.html` 1,090,085 B sha16 `240AD59AFEAE145F`、`dist/sh/index.html` 28,528,523 B sha16 `4052DBD56C72300E`、`dist/henan/index.html` 12,266,829 B sha16 `EA3FE63D8B2B3832`；便携 zip 17,728,682 B sha16 `FF5B1EFAA5BB5739`；安装器 **未重建**（`makensis` 不在 PATH，沿用 15,156,802 B sha16 `6B05E37C868B4137`）。⑤**裁决**：**未部署**（线上仍是旧状态）、**未 commit / 未 push**（本轮无当轮授权；部署与提交按项目规矩须当轮授权）、**未重建安装器**；**未验证（必须人工）**：真实浏览器里授权框是否弹出、允许后的真实定位结果 —— 这正是 round26 遗留项、也是本轮用户反馈本身，页面端已把三类根因的解法都写进弹窗，但用户实际处在哪种来源只能由本机确认。⑥**下一棒**：① 用户授权后按白名单 commit/push 并部署 `py -3 -X utf8 build/deploy_aiec.py`；② 用户真机回填（线上 `https://www.aiec.fun/tripmap/cn/index.html` 或 `http://127.0.0.1:8765/cn/index.html` 点「定位」→ 授权框是否出现 → 允许后是否有「当前位置」标记与飞镜头）；③ 若要发 APP 新版，先装 `makensis` 再重建安装器；④ 清理越界残留目录 `F:\soft\00selfmade\Flux_3Dtrimmap\`（属用户数据删除，需当轮授权）。详见 `docs/handoff-2026-12-30-n47-round27-locate-permission-guide.md`。
'''

GATES = r'''**门禁实跑**（`reports/_n47_gates.ps1`，12 步，2026-12-30 09:42:50 → 10:17:17，日志 `reports/_n47_gates.log`）：**EXIT=0 共 12 步、非 0 共 0 步**。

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

**体积核对**：`shared/app.js` 相对 HEAD（`de51919`，344,822 B）为 +21,426 B / +277 行 / −18 行（`git diff --numstat`），新增函数全部唯一（`openGeoPermGuide` / `geoLocate` / `syncGeoUI` / `geoFail` / `initGeoUI` / `startGeoPick` / `GEO_TITLE_DENIED` 各 ×1），无重复写入。'''

# ---- 台账追加第 54 条 ----
p, t, crlf, bom = load('docs/plan-national-map-2026-12-20.md')
if t.count('54. **N47 round27') != 0:
    print('LEDGER_ALREADY_PRESENT')
else:
    t = t.rstrip('\n') + '\n' + ENTRY.strip('\n') + '\n'
    save(p, t, crlf, bom)
    print('ledger appended')

# ---- 交接文档回填 §10 ----
p2, t2, crlf2, bom2 = load('docs/handoff-2026-12-30-n47-round27-locate-permission-guide.md')
old = '（待回填）'
if t2.count(old) != 1:
    print('HANDOFF_PLACEHOLDER_COUNT=%d' % t2.count(old))
    sys.exit(1)
t2 = t2.replace(old, GATES)
save(p2, t2, crlf2, bom2)
print('handoff gate section filled')
print('LEDGER54_OK')
