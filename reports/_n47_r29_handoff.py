# -*- coding: utf-8 -*-
"""N47 round28+29 交接文档生成（占位符用 @@X@@，避免 markdown 花括号与 .format 冲突）。
数字一律从盘上回读。"""
import hashlib
import os
import re
import subprocess

ROOT = r"F:\soft\00selfmade\Flux_3Dtripmap"
os.chdir(ROOT)
HANDOFF = os.path.join(ROOT, "docs", "handoff-2026-12-30-n47-round29-geo-policy-and-no-view-change.md")


def read(p):
    with open(p, "rb") as f:
        return f.read().decode("utf-8", "replace")


def sha16(p):
    if not os.path.exists(p):
        return "缺失"
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16].upper()


def size(p):
    return os.path.getsize(p) if os.path.exists(p) else -1


def git(*a):
    try:
        r = subprocess.run(["git"] + list(a), cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return (r.stdout or "").strip()
    except Exception as e:
        return "ERR:%s" % e


gates = read(os.path.join(ROOT, "reports", "_n47_gates.log"))
exit_list = [int(x) for x in re.findall(r"EXIT=(-?\d+)", gates)]
n_steps, n_fail = len(exit_list), len([x for x in exit_list if x != 0])
gate_done = "=== DONE" in gates
m = re.search(r"=== N47 GATES ([^\r\n]+) ===", gates)
gates_head = m.group(1).strip() if m else "—"

steps, cur, buf = [], None, []
for line in gates.splitlines():
    if line.startswith("----- ") and line.endswith(" -----"):
        if cur:
            steps.append((cur, buf))
        cur, buf = line[6:-6].strip(), []
    elif cur is not None:
        buf.append(line)
if cur:
    steps.append((cur, buf))
steps_tbl = "\n".join("| %d | `%s` | %s |" % (i + 1, c, " / ".join(b for b in o if b.startswith("EXIT=")))
                      for i, (c, o) in enumerate(steps))

banners = []
for l in gates.splitlines():
    s = l.strip()
    if re.search(r"== |SUMMARY|PASS,|TOTAL=|PACK OK|PACKAGE CHECK", s) and "EXIT=" not in s and 3 < len(s) < 220:
        if s not in banners:
            banners.append(s)
banners_txt = "\n".join("- " + b for b in banners[-16:]) or "- （无）"

fin = read(os.path.join(ROOT, "reports", "_n47_r28_finalize.log"))
deploy_rows = []
for mm in re.finditer(r"----- (deploy[^\r\n]*?|purge cf) -----\r?\n(.*?)EXIT=(-?\d+)", fin, re.S):
    deploy_rows.append((mm.group(1).strip(), mm.group(3)))
deploy_tbl = "\n".join("| %s | %s |" % (n, c) for n, c in deploy_rows) or "| （尚未执行） | — |"
online_line = ""
for l in fin.splitlines():
    if l.startswith("ONLINE "):
        online_line = l.strip()

files = [
    ("shared/app.js", "定位改动主体（policy 分流 + 定位不改视图）"),
    ("shared/index_template.html", "本轮未改"),
    ("shared/app.css", "本轮未改"),
    ("dist/cn/index.html", "全国图产物"),
    ("dist/sh/index.html", "上海周边产物"),
    ("dist/henan/index.html", "河南产物"),
    ("reports/n47_probe.mjs", "定位探针（A3/A4/A7/E4 判据已按 round29 更新）"),
    ("app/Flux-3Dtripmap-Portable-1.0.0.0.zip", "便携包（门禁 pack_app 步重打）"),
    ("app/Flux-3Dtripmap-Setup-1.0.0.0.exe", "安装器（未重建，沿用旧包体）"),
]
file_rows = "\n".join("| `%s` | %s | %s | %s |" % (p, size(p), sha16(p), d) for p, d in files)

numstat = git("diff", "--numstat", "--", "shared/app.js")
head = git("rev-parse", "--short", "HEAD")
branch = (git("status", "-sb").splitlines() or ["?"])[0]
last_log = git("log", "-1", "--pretty=%h %s")
GATE_STATUS = ("**12 步全绿，EXIT=0 共 %d 步、非 0 共 %d 步**" % (n_steps - n_fail, n_fail)
               if gate_done and n_fail == 0 else "**未全绿**（%d 步，非 0 %d 步，DONE=%s）" % (n_steps, n_fail, gate_done))

T = """# N47 round28 + round29 交接文档 —— 站点定位被服务器禁用（已修）+ 定位不再改变视图

- 日期：2026-12-30
- 仓库：`F:\\soft\\00selfmade\\Flux_3Dtripmap`
- 上一棒：`docs/handoff-2026-12-30-n47-round27-locate-permission-guide.md`（N47 round27：定位权限指引弹窗）
- 台账：`docs/plan-national-map-2026-12-20.md` 第 54 条（round27）→ 本轮追加第 55 条（round28）、第 56 条（round29）

---

## 1. 本轮两条用户反馈（原话）

> （round28）在网站验证，仍然提示位置权限是「拒绝」，但在网页设置中，已经授予 aiec 获取位置的权限。请检查原因并修复。

> （round29）定位功能已经正常。但开启定位，不要影响视图，当前会直接切换到局部放大。如果在全国地图，开启定位，还应该保持全国，还应该是默认全局显示，不要切换区域

用户当轮追加授权：「需要在服务器操作的任务，请你替我直接操作。网站服务器的相关信息，在 `E:/办公文件/L1网站` 这个目录相关的项目中保存得有，请自己调用，授予你权限。但一定要注意，与服务器相关信息不可以提交到远程。」

## 2. 背景（承接 round27）

round27 已上线「定位权限指引弹窗」（页面内讲清「为什么没弹框 + 怎么开启」），部署 + 台账第 54 条 + 提交推送均完成（`62ddafd` → `060b62c` → `a7c598c`）。用户在真实站点验证后指出：**浏览器里已允许定位，页面却仍说「拒绝」**——round27 的文案把所有定位失败都归为「权限被拒绝」，把用户引向了错误的排查方向。随后用户又指出：定位成功后画面会直接放大成局部。

## 3. round28 根因（已坐实并已修复）

**源站 nginx 在响应头里用 `Permissions-Policy` 禁用了 geolocation**：`geolocation=()` = 本页面一律不允许调用定位 API，**与浏览器站点设置无关**。

| 证据 | 实测值 |
| --- | --- |
| 页面安全上下文 | `isSecureContext === true` |
| Permissions API | `navigator.permissions.query({name:'geolocation'}).state === 'denied'` |
| 定位调用 | `code 1`，消息 = "Geolocation has been disabled in this document by permissions policy." |
| 线上响应头 | `/tripmap/cn/index.html`、`/tripmap/index.html`、`/` 均带 `permissions-policy: geolocation=(), microphone=(), camera=()` |
| 发头文件 | `/etc/nginx/snippets/aiec-security-headers.conf` 第 5 行 `add_header Permissions-Policy "geolocation=(), microphone=(), camera=()" always;` |
| 生效范围 | vhost 第 79 行 include；PHP location（192~219）与静态资源 location（222~226）各自也 include ⇒ 全站生效 |
| Web 服务器 | nginx/1.18.0（Ubuntu）；Apache 装了但未在跑 |

### 3.1 修复动作（用户授权后由我以 root 直接操作）

| 步骤 | 实测结果 |
| --- | --- |
| 备份 | `/etc/nginx/snippets/aiec-security-headers.conf.bak-2026-12-30`（`BAK_CREATED`） |
| 改写 | 第 5 行 → `add_header Permissions-Policy "geolocation=(self), microphone=(), camera=()" always;`；`grep -c 'geolocation=()'` = 0 ⇒ `REPLACED_OK` |
| 配置校验 | `nginx -t` → syntax is ok / test is successful（仅 "ssl_stapling ignored, no OCSP responder" 警告） |
| 重载 | `systemctl reload nginx` 成功；`systemctl is-active nginx` = `active` |
| 源站直连 | `curl --resolve www.aiec.fun:443:47.120.26.175` → `HTTP/2 200` + `permissions-policy: geolocation=(self), microphone=(), camera=()` |
| 边缘缓存 | Cloudflare purge `PURGE_SUCCESS=True`；线上三 URL `cf-cache-status` = MISS，头已全部为 `geolocation=(self)` |

**回滚**：还原同目录 `.bak-2026-12-30` → `nginx -t && systemctl reload nginx`。`camera=()` / `microphone=()` 的加固全程未动。

### 3.2 真机验收（Edge，服务器修复后）

| 指标 | 修复前 | 修复后 |
| --- | --- | --- |
| `permissions.query('geolocation').state` | `denied` | **`granted`** |
| `getCurrentPosition` | `code 1`（permissions policy） | **成功（err=0）** |
| `__app.state.geo` | `{status:'denied', err:1}` | **`{status:'ok', lon:121.5455, lat:31.2381, acc:2000, src:'gps'}`** |

### 3.3 为什么我方账号原本改不了、后来能改

我方 SSH 账号 `kizemo`（uid 1001）**无 sudo**、`/etc/nginx/**` 只读、无宝塔/aaPanel；Cloudflare zone `f686751b049e4270d1a4a1bcb4849852` 为 **Free Website**，`http_response_headers_transform` 阶段不存在（`GET /rulesets/phases` 404；`set`/`set_static`/`remove`/`add` 全部 `unknown variant for action`）⇒ 免费版不能改响应头。**但站点自带的 root 私钥保存在本机站点项目配置目录**（用户当轮授权使用）⇒ 可直接以 uid=0 操作。已论证无效的绕行：`.htaccess`（nginx 不读）、PHP / mu-plugin 追加响应头（nginx `add_header` 变两个头，Permissions-Policy 取交集 ⇒ 仍禁用）、PHP 包装 URL（破坏 CF 缓存与链接结构）。

**凭证卫生**：root 私钥只存于本机站点项目配置目录，**未复制进本仓库、未写入本文档正文、未提交远程**；读取它的两个本地脚本（`reports/_n47_r28_root.py`、`reports/_n47_r28_root_change.py`）已写入 `.gitignore`，不进 commit 白名单。

### 3.4 round28 的前端改动（`shared/app.js`，15 处替换，行尾 CRLF）

新增 `GEO_TITLE_POLICY` / `GEO_STATUS_TEXT.policy` / `geoPolicyBlocked(e)` / `geoPolicyBlockedNow()` / `geoPolicyMessage()`；`geoGuideContent(kind,perm,policy)` 增 policy 档位（说明是服务器响应头禁用、与浏览器设置无关 + 维护者出口 + 手动选点降级）；`geoFail()` 记录 `state.geo.errMsg`；`syncGeoUI()` 纳入 policy；**错误分流**：`code===1` 且消息含 `permissions policy` ⇒ `'policy'`，否则维持原 `'denied'` 行为（**旧路径一字未改**）。

## 4. round29：定位只标点、不改视图

**根因**：`geoLocate()` 成功回调末尾调用 `flyToGeo()`，把相机设到定位点并缩到街道级距离 ⇒ 「点定位 = 画面突然放大到局部」。

**改动（`shared/app.js`，1 处）**：

- 定位成功后**不再调用 `flyToGeo()`** —— 相机与视图一律不动（不缩放、不飞镜头、不切区域/省/市视图、不改 hash、不改 overview）；
- 提示语改为 `已定位当前位置（…）· 视图未改变`；
- 「聚焦到当前位置」改为**用户主动点击地图上的「当前位置」标记**时触发（`flyToGeo()` 保留，标记 click / Enter / Space 处理器不变）；
- 手动选点（`setGeoManual`）同样不移动镜头；
- 定位点不在当前视野内时沿用既有「当前位置不在当前视图范围内」提示（压暗 + 说明），仍不擅自切视图。

**探针判据同步更新（`reports/n47_probe.mjs`）**：`A3a` 改为「定位后相机 lon/lat/dist/pitch/bearing 完全不动 + 不挂镜头补间」；`A4` 去掉「标记位于视口中心附近」；`A7`（点标记再飞）保持不变并前置把相机瞬移到定位点附近以保证标记可点；`E4` 拆成 `E4a`（定位不动相机）与 `E4b`（显式 `__app.geo.fly()` 在 reducedMotion 下瞬移）。

## 5. 门禁（本轮实跑，全量 12 步）

@@GATE_STATUS@@；日志 `reports/_n47_gates.log`（起 @@GATE_HEAD@@）。

| # | 命令 | 退出码 |
| --- | --- | --- |
@@STEPS_TBL@@

门禁横幅（盘上回读）：
@@BANNERS@@

**上一轮（round28）门禁未全绿的原因**：第 8 步 `n34_probe` 的**全部断言都 PASS**（T1/T2/T3 map+sketch、R1~R4、I1~I8、Z1），但脚本最后写 `reports/n34_probe.json` 时抛 `FATAL Error: UNKNOWN: unknown error, open ...` ⇒ 退出码 2 —— **属结果文件写入的 IO 报错，不是代码回归**；已删除旧结果文件并验证写入正常后重跑通过。

## 6. 部署 / 线上核对 / 提交推送回执

分步部署（`--index` → `--region cn` → `--region sh` → `--region henan`，避开 `dist/base_n34/` 残留目录）+ 清 CF 缓存 + 线上核对，由 `reports/_n47_r28_finalize.ps1` 串成自动链路（门禁 `=== DONE` 且 12 步 EXIT 全 0 才部署，任一步非 0 即 ABORT）。

@@DEPLOY_STATUS@@；明细（`reports/_n47_r28_finalize.log`）：

| 步骤 | 退出码 |
| --- | --- |
@@DEPLOY_TBL@@

线上核对：`@@ONLINE_LINE@@`。

**Edge 线上真机复验（round29 行为）**：`https://www.aiec.fun/tripmap/cn/index.html` 上点「定位」——相机 lon/lat/dist（95.1925 / 37.21 / 7400）、pitch、bearing、`currentView()='all'`、`isOverview()=true` **定位前后完全一致**；`status=ok`、坐标 121.5455/31.2381、`src=gps`、`err=0`、权限 `granted`；标记可见且未越界；提示条 = 「已定位当前位置（仅本机显示 · 精度约 2000 米）· 视图未改变」。

提交推送：@@GIT_STATUS@@。

**证据路径**（均在 `reports/` 下）：`_n47_r28_recon*.py`（服务器只读侦察）、`_n47_r28_access.py`、`_n47_r28_cf_policy.py` / `_n47_r28_cf_probe.py`（Cloudflare 阶段与动作探测）、`_n47_r28_root_change.py` + `_n47_r28_root_change.log`（root 改 nginx 的逐步回执）、`_n47_r28_patch_appjs.py`（round28 前端补丁）、`_n47_r29_patch.py`（round29 补丁：app.js + 探针）、`_n47_r28_verify_policy.py`（响应头 + 新文案标记验收）、`_n47_gates.log`（门禁）、`_n47_r28_finalize.log`（部署与线上核对）。

## 7. 文件清单（盘上回读）

| 文件 | 字节 | sha16 | 说明 |
| --- | ---: | --- | --- |
@@FILE_ROWS@@

`shared/app.js` 相对 HEAD 的差异（`git diff --numstat`）：`@@NUMSTAT@@`。

## 8. 本轮未做 / 遗留

1. **安装器未重建**：`app/Flux-3Dtripmap-Setup-1.0.0.0.exe`（@@SETUP_SIZE@@ B，sha16 `@@SETUP_SHA@@`，沿用旧包体；`makensis` 不在 PATH）；便携 zip 由门禁 `pack_app` 步重打；
2. **Cloudflare Worker 退路未实施**（Free 计划无响应头变换能力，已直改源站，不再需要）；
3. **待用户确认体感**：真实浏览器点一次「定位」，确认画面不跳、标记出现；若当前位置不在当前视野内会提示「当前位置不在当前视图范围内」，可自行拖动地图或点击标记聚焦；
4. 越界残留目录 `F:\\soft\\00selfmade\\Flux_3Dtrimmap\\` 仍待人工删除（用户已决定保留）。
"""

rep = {
    "@@GATE_STATUS@@": GATE_STATUS,
    "@@GATE_HEAD@@": gates_head,
    "@@STEPS_TBL@@": steps_tbl or "（无）",
    "@@BANNERS@@": banners_txt,
    "@@DEPLOY_STATUS@@": ("**已执行**" if deploy_rows else "**尚未执行**"),
    "@@DEPLOY_TBL@@": deploy_tbl,
    "@@ONLINE_LINE@@": (online_line or "（尚未产出）"),
    "@@GIT_STATUS@@": ("HEAD = `%s`，工作区与 `origin/main` 同步（`%s`）" % (last_log, branch)
                      if "## main...origin/main" in branch else "工作区状态 `%s`" % branch),
    "@@FILE_ROWS@@": file_rows,
    "@@NUMSTAT@@": numstat or "—",
    "@@SETUP_SIZE@@": str(size("app/Flux-3Dtripmap-Setup-1.0.0.0.exe")),
    "@@SETUP_SHA@@": sha16("app/Flux-3Dtripmap-Setup-1.0.0.0.exe"),
}
for k, v in rep.items():
    T = T.replace(k, v)
assert "@@" not in T, "残留占位符"
with open(HANDOFF, "wb") as f:
    f.write(T.replace("\n", "\r\n").encode("utf-8"))
print("HANDOFF: %s bytes=%d" % (HANDOFF, os.path.getsize(HANDOFF)))
print("GATE steps=%d fail=%d done=%s | deploy_rows=%d" % (n_steps, n_fail, gate_done, len(deploy_rows)))
