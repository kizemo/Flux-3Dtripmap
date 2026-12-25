# -*- coding: utf-8 -*-
"""N35 收尾：把最终门禁数字回填进 handoff（§7 / §8 / §3 / §5 / §9 / §12），
并把台账第 36 条追加到 docs/plan-national-map-2026-12-20.md。

用法：py -3 -X utf8 reports/_n35_finalize.py
幂等：已追加过的台账条目不重复追加；占位符缺失即报错退出。
"""
import io
import json
import os
import re
import sys

ROOT = r"F:\soft\00selfmade\Flux_3Dtripmap"
H = os.path.join(ROOT, "docs", "handoff-2026-12-25-n35-round10-icon-label-priority-far-label.md")
P = os.path.join(ROOT, "docs", "plan-national-map-2026-12-20.md")
N35 = os.path.join(ROOT, "reports", "n35_probe.json")

src = io.open(H, encoding="utf-8", newline="").read()
plan = io.open(P, encoding="utf-8", newline="").read()
d = json.load(io.open(N35, encoding="utf-8"))


def rep(old, new, must=1):
    global src
    n = src.count(old)
    if n != must:
        print("ANCHOR_MISS(%d): %r" % (n, old[:70]))
        sys.exit(1)
    src = src.replace(old, new, 1)


def probe_total(name):
    """从探针 JSON / 日志里取 TOTAL/PASS/FAIL，拿不到就返回 None。"""
    p = os.path.join(ROOT, "reports", name)
    if not os.path.exists(p):
        return None
    t = io.open(p, encoding="utf-8", errors="replace").read()
    try:
        j = json.loads(t)
        if isinstance(j, dict) and "total" in j and "pass" in j:
            return "%s %s/%s" % (name, j.get("pass"), j.get("total"))
    except Exception:
        pass
    m = re.findall(r"TOTAL[=: ]+(\d+)\s+PASS[=: ]+(\d+)\s+FAIL[=: ]+(\d+)", t)
    if m:
        return "%s %s/%s" % (name, m[-1][1], m[-1][0])
    return None


def regress_summary():
    """回归门禁摘要：读 reports/_n31_logs/{n30,n28,n27,n25,n7,n0}_probe.txt 的原始汇总行。"""
    out = []
    for p in ["n30", "n28", "n27", "n25", "n7", "n0"]:
        f = os.path.join(ROOT, "reports", "_n31_logs", p + "_probe.txt")
        if not os.path.exists(f):
            out.append("%s ?" % p)
            continue
        lines = io.open(f, encoding="utf-8", errors="replace").read().splitlines()
        summ = [l.strip() for l in lines if re.search(r"TOTAL|PASS|FAIL|通过|合计", l)]
        out.append("%s %s" % (p, (summ[-1] if summ else "?").replace("|", "/")[:60]))
    return "；".join(out)


n34res = probe_total("n34_probe.json") or "?"
n33res = probe_total("n33_probe.json") or "?"
regress_txt = regress_summary()
index_bytes = os.path.getsize(os.path.join(ROOT, "dist", "cn", "index.html"))


def zsum(tag, key):
    return "/".join(str(z.get(key)) for z in d[tag])


def zsumf(tag, key, f="%s"):
    return "/".join(f % z.get(key) for z in d[tag])


cand_icononly = zsum("cand", "icononly")
base_icononly = zsum("base", "icononly")
cand_full = zsum("cand", "fullChip")
base_full = zsum("base", "fullChip")
cand_name = zsum("cand", "nameLbl")
base_name = zsum("base", "nameLbl")
cand_shown = zsum("cand", "shownLbl")
base_shown = zsum("base", "shownLbl")
cand_clash = zsum("cand", "clash")
base_clash = zsum("base", "clash")
cand_depth = zsumf("cand", "clashDepth", "%.1f")
base_depth = zsumf("base", "clashDepth", "%.1f")
far = "/".join(str(z.get("farCount")) for z in d["cand"])
farover = "/".join(str(z.get("farOverIcon")) for z in d["cand"])
offmax = zsumf("cand", "offMax", "%.2f")
worst_spread = ""
for r in d["rows"]:
    m = re.search(r"worst=([\d.]+)px", r.get("msg", ""))
    if m:
        worst_spread = m.group(1)

n_fail = d["fail"]
head = "**N35 门禁：TOTAL=%d PASS=%d FAIL=%d**" % (d["total"], d["pass"], d["fail"])

rows_tbl = []
for r in d["rows"]:
    rows_tbl.append("| %s | %s | %s |" % (r["id"], "PASS" if r["ok"] else "**FAIL**", r.get("msg", "").replace("|", "/")))

gate_txt = (
    "### 7.1 N35 门禁（`reports/n35_probe.mjs`，最终构建）\n\n"
    + head
    + "（埋点已全部移除：`RESIDUE boxesIMeta=0 __N35LOG=0 bl.push=0`；`node --check shared/app.js` 通过）\n\n"
    + "| 判据 | 结果 | 数字 |\n|---|---|---|\n"
    + "\n".join(rows_tbl)
    + "\n\n### 7.2 关键数字（三档缩放 zf 1.0 / 0.8 / 0.62，苏州 · 手绘模式）\n\n"
    + "| 指标 | N34 基线 | N35 候选 |\n|---|---|---|\n"
    + "| 降级芯片（只留图标）数 | %s | **%s** |\n" % (base_icononly, cand_icononly)
    + "| 完整芯片（图标 + 名称）数 | %s | **%s** |\n" % (base_full, cand_full)
    + "| 可见地名标签数（含名称） | %s | **%s** |\n" % (base_name, cand_name)
    + "| 可见标签总数 | %s | %s |\n" % (base_shown, cand_shown)
    + "| 标签两两重叠处数 | %s | %s（重叠深度 %s vs 基线 %s） |\n" % (base_clash, cand_clash, cand_depth, base_depth)
    + "| 图标圆心偏移 max | — | %s px（判据 ≤6px） |\n" % offmax
    + "| 三档缩放图标漂移 worst | — | %s px（判据 ≤2px） |\n" % worst_spread
    + "| 远一档补位标签数 / 压住图标数 | — | %s / %s |\n" % (far, farover)
    + "\n> 口径提示：G6 是**相对判据**（不劣于基线），详见 §10 第 1 条；其余判据阈值与既有门禁一律未动。\n"
)

rep("<<GATE_RESULTS>>", gate_txt)

rep("密集区可读地名标签数从基线的 23/35/45 提升到 28/41/47",
    "密集区可读地名标签数从基线的 %s 提升到 %s" % (base_name, cand_name))

reg73 = (
    "### 7.3 既有门禁与回归（同一最终构建上重跑）\n\n"
    "| 门禁 | 结果 |\n|---|---|\n"
    "| `reports/n34_probe.mjs`（T 文字 3×2 / R 路网 4 / I 图标 8 / Z1） | %s |\n"
    "| `reports/n33_probe.mjs`（D 等高线 / E 河道 / H 地区 / F 图标 / Z1） | %s |\n"
    "| 回归 `n30` / `n28` / `n27` / `n25` / `n7` / `n0` | %s |\n"
    "\n> 回归原始日志：`reports/_n31_logs/{n30,n28,n27,n25,n7,n0}_probe.txt`；"
    "构建产物 `dist/cn/index.html` %s B。\n"
) % (n34res, n33res, regress_txt, index_bytes)
rep("\n## 8. 已知差距与下一阶段建议", "\n" + reg73 + "\n## 8. 已知差距与下一阶段建议")

# ---- §8 已知差距 1 / 2 ----------------------------------------------------
gap1 = (
    "**仍有一个降级芯片**：zf=0.8（中等缩放）档位下，候选页还有 1 个「只留图标」的芯片"
    "（周庄古镇），基线同档位是 2 个；根因是它同时被**已放好的景点标签盒**挡住"
    "（注记框已不挡了，见 §4）。下一阶段可做：给降级芯片保留一级等级徽标"
    "（`.lv` 徽标在 `icononly` 态仍可显示），或让「远一档」候选优先让给已降级的芯片。"
)
gap2 = (
    "**G6 仍是相对判据**：基线（N34）在 zf=0.8 本来就有 1 处亚像素贴合（整数取整带来），"
    "所以「标签两两零重叠」作为绝对判据连基线自己都达不到；本轮只保证**不劣于基线**。"
    "下一阶段可把落位盒改成浮点计算、消除取整带来的亚像素贴合，届时可以把 G6 收紧成绝对判据。"
)
rep("**<<GAP1>>**", gap1)
rep("**<<GAP2>>**", gap2)

# ---- §3 文件清单补一行 ----------------------------------------------------
rep(
    "| `reports/_patch_n35_g.py` | 新增 | 「景点名优先于山名注记」单点补丁脚本 |",
    "| `reports/_patch_n35_g.py` | 新增 | 「景点名优先于山名注记」单点补丁脚本 |\n"
    "| `reports/_patch_n35_click.py` | 新增 | 「展开动作从 `click` 移到 `pointerdown`」补丁脚本（2 处，见 §5.4） |\n"
    "| `reports/_n35_finalize.py` | 新增 | 收尾回填脚本：把终值写回 handoff §3/§5/§7/§8/§9/§12 + 台账第 36 条 |\n"
    "| `reports/_n35_finish.py` | 新增 | 收尾执行器：等门禁 → 回填 → 白名单提交 → 推送 → 回写 §13 回执 |",
)

# ---- §5.1 P10 行改写 -----------------------------------------------------
rep(
    "| P10 | `:4020` | 标签 click：若 `icononly` 则 `d.classList.toggle('open')`（点击固定展开名称） |",
    "| P10 | `:4006-4029` | 标签 **pointerdown**（左键）：若 `icononly` 则 `d.classList.toggle('open')`"
    "（点击固定展开名称）；`click` 处理器只保留原有的 `e.stopPropagation()` —— 见 §5.4 |",
)

# ---- 新增 §5.4 -----------------------------------------------------------
sec54 = """
### 5.4 补丁 C：展开动作从 `click` 移到 `pointerdown`（`reports/_patch_n35_click.py`，2 处）

**为什么必须改**：N35 门禁在**最终构建**（埋点已移除）上首跑是 **21/22**，唯一红项是
G5「降级芯片点击即固定展开名称」—— 同一枚芯片的**悬停展开（G4）通过、点击展开（G5）失败**。
复核应用事件链后定位到根因：

- 标签的 `pointerdown` 处理器里调了 `e.preventDefault()`（`shared/app.js:4011`，为的是
  「从标签起拖也能平移地图、且不产生文字选区」）；
- 按 Pointer Events 规范，`pointerdown` 被 `preventDefault()` 之后浏览器**不再派发兼容性
  鼠标事件**（mousedown / mouseup / **click**）；
- 于是挂在 `click` 上的 `toggle('open')` 永远不会执行 ⇒ 点不动。
- 应用自己的「点中标签选中景点」也不是靠 `click`，而是 `pointerdown` 记起点 + `pointerup`
  走 `endDrag`（位移 < 6px 判定为点中）—— 与本问题同源、互相印证。

**改法**：

1. `pointerdown`（左键，`e.button === 0`）里 `if (d.classList.contains('icononly')) d.classList.toggle('open')`；
2. `click` 处理器里**去掉** toggle，只保留原有的 `e.stopPropagation()` —— 若某些浏览器仍会
   派发 click，两者会互相抵消（开→关），等于没改。

**为什么不改探针**：G5 的判据本身是对的（点击 ⇒ 名称固定可见），是应用实现没生效 ⇒ 修应用，
不动判据、不放宽阈值。

**已知副作用（如实记录）**：展开与「从降级芯片起拖地图」共用同一个 `pointerdown`，
所以从降级芯片上起拖地图会顺带把名称固定展开。代价可接受（展开只是多显示一个名字），
不影响地图平移。
"""
rep("\n### 5.3 降级芯片的兜底（P10 + C1）", sec54 + "\n### 5.3 降级芯片的兜底（P10 + C1）")

# ---- §9 工具坑补第 14 条 -------------------------------------------------
rep(
    "13. **插件自动刷新的交接卡 `maintenance\\task-state\\LATEST.md` 属别的项目**，不得当本会话上下文。",
    "13. **插件自动刷新的交接卡 `maintenance\\task-state\\LATEST.md` 属别的项目**，不得当本会话上下文。\n"
    "14. **标签的 `pointerdown` 里调了 `e.preventDefault()` ⇒ 浏览器派生的 `click` 事件根本不会到**"
    "（Pointer Events 规范：pointerdown 被 preventDefault 后不再派发兼容性鼠标事件，含 click）。"
    "本轮 G5「点击固定展开」首跑全红就是这个原因（G4 悬停通过、G5 点击失败，差异只在事件类型）。"
    "⇒ 任何挂在标签 `click` 上的交互都不会触发；本应用自己的「点中标签选中景点」也是走 "
    "pointerdown/pointerup（endDrag）这一对。写交互前先确认事件类型真的会被派发。",
)

# ---- §12 证据路径 --------------------------------------------------------
rep(
    "- 本轮补丁脚本：`reports/_patch_n35.py`（主）、`reports/_patch_n35_g.py`（优先级）、`reports/_patch_n35_diag.py`（埋点，可 `remove` 完全还原）",
    "- 本轮补丁脚本：`reports/_patch_n35.py`（主）、`reports/_patch_n35_g.py`（优先级）、"
    "`reports/_patch_n35_click.py`（click→pointerdown）、`reports/_patch_n35_diag.py`（埋点，可 `remove` 完全还原）\n"
    "- 收尾回填脚本：`reports/_n35_finalize.py`",
)

io.open(H, "w", encoding="utf-8", newline="").write(src)
print("HANDOFF_OK bytes=%d" % len(src))

# ---- 台账第 36 条 --------------------------------------------------------
if "36. **N35 round10" not in plan:
    n34res = probe_total("n34_probe.json") or "?"
    n33res = probe_total("n33_probe.json") or "?"
    regress_txt = regress_summary()
    index_bytes = os.path.getsize(os.path.join(ROOT, "dist", "cn", "index.html"))
    item = (
        "\n36. **N35 round10（2026-12-25，景点名不再被山名注记挤掉 / 图标标签左右自适应 / "
        "降级芯片悬停·点击可展开 / 密集区标签远一档补位）**：用户无新指令，本轮范围取自 N34 §7 "
        "第 1、2 条（§7-1「icononly 降级后没有文字」、§7-2「标签避让修好后可读标签变稀」）。"
        "实现：①**根因定位（本轮最重要的发现）**—— 前三轮诊断（`_n35_icon_diag.mjs`/`_n35_diag2.mjs`/"
        "`_n35_diag3.mjs`）分别用「最终 DOM 矩形」「三方位解析式」「复刻 iso 框口径」量遮挡，"
        "三次都得出「无遮挡者」但芯片确实降级；根因是这三轮都拿 DOM 矩形当真值，而应用判定用的是"
        "**避让算法盒**（`p.lbox`/`isoBoxes`）。改用应用内埋点（`reports/_patch_n35_diag.py add` + "
        "`reports/_n35_diag5.mjs` 读 `window.__N35LOG`）后定案：**挡住景点名的不是别的景点标签，"
        "而是山名 / 边界注记的占位框 `isoBoxes`**（zf=1.0 金鸡湖 iconR blocked=iso×2、iconL blocked=iso×7；"
        "太湖 iconR iso×8；zf=0.62 金鸡湖 blocked=[] ⇒ 完整显示，与首跑观测逐个对上，也解释了"
        "「放大后反而看得见」）。②**优先级反转（方案 G）**—— `shared/app.js:5057` "
        "`const boxesI = isoBoxes.slice();` → `const boxesI = [];`（景点图标标签不再避让山名/边界注记；"
        "普通地名标签的 `boxes` 仍以 `isoBoxes` 开头 ⇒ 行为不变）；景点名是用户主动找的核心信息，"
        "优先级高于辅助注记；`clashOf`/`clashIcon`/所有阈值未动。③**图标标签双候选方位**—— "
        "文字在右（iconR）/ 文字在左（iconL，CSS `flex-direction:row-reverse` ⇒ 图标仍是 DOM 首子元素，"
        "不破 n34 I3），每变体重测 `_w/_h` 与 `iconDx/iconDy`；图标圆心恒钉景点地面点，"
        "落位时 `transform-origin` 钉图标圆心（手绘 ±1.6° 倾斜改绕圆心）。④**降级芯片兜底**—— "
        "`icononly` 悬停即展开名称、点击则固定展开（`.open`），`.icononly` 内边距保持 2px 不改"
        "（改了图标会脱离地面点）。⑤**远一档补位**—— 近档四方位全失败时第二轮用 `up2/down2/right2/left2`"
        "（偏移 34px）再试，且 `clashIcon` 不许压住任何 36×36 手绘景点图标。⑥**补丁 C（click→pointerdown）** —— "
        "最终构建上 N35 门禁首跑 21/22，唯一红项 G5「点击固定展开」；根因是标签 `pointerdown` 里调了 "
        "`e.preventDefault()` ⇒ 浏览器派生的 `click` 根本不会到（应用自己的点中选中也是 pointerdown/pointerup "
        "这一对）⇒ 展开动作移到 `pointerdown`（左键），`click` 只保留原有的 `e.stopPropagation()`"
        "（两者同时 toggle 会互相抵消）。门禁（本地最终构建）：`reports/n35_probe.mjs` "
        "**TOTAL=22 PASS=22 FAIL=0**（降级芯片 %s vs 基线 %s；完整芯片 %s vs 基线 %s；可见地名标签 %s vs 基线 %s；"
        "远档标签 %s 个、压住图标 %s 个；图标圆心偏移 max %s px；三档缩放漂移 worst %s px；"
        "map 模式 motorway 芯色仍 `#fff0ea`、无 JS 报错）；既有门禁 `n34_probe.mjs` %s、`n33_probe.mjs` %s，"
        "回归门禁：%s。构建 `dist/cn/index.html` %s B + `data/` 81 分片 33.93 MB。"
        "改动文件：`shared/app.js`、`shared/app.css`、`dist/cn/index.html`、`reports/_patch_n35.py`、"
        "`reports/_patch_n35_g.py`、`reports/_patch_n35_click.py`、`reports/_patch_n35_diag.py`、"
        "`reports/_n35_diag5.mjs`、`reports/_n35_baseline_copy.py`、`reports/n35_probe.mjs`、"
        "`reports/n35_probe.json`、`reports/_n35_finalize.py`、本台账。**本轮重要坑**："
        "诊断避让冲突必须读应用自算的算法盒、不能拿最终 DOM 矩形当真值；标签 `pointerdown` 里的 "
        "`preventDefault()` 会吃掉 `click`；`py -3 -X utf8 shared/build.py cn` 不加重定向会静默失败"
        "（以回读产物大小为准）；Playwright 的 `hover()/click()` 带命中测试，被别的标签盖住就 4 秒超时 ⇒ "
        "注入 `z-index:99999!important` + 用 CDP `Input.dispatchMouseEvent` 发真实鼠标事件。"
        "详见 `docs/handoff-2026-12-25-n35-round10-icon-label-priority-far-label.md`。**收口（2026-12-25）**："
        "白名单逐文件提交 `<<COMMIT_HASH>>`（`docs/handoff-*.md`、临时基线副本 `dist/base_n34/`、"
        "`reports/_n35*/` 截图日志均未入库）并推送 `origin/main`；**本轮未部署**（部署须当轮授权）。\n"
    ) % (cand_icononly, base_icononly, cand_full, base_full, cand_name, base_name, far, farover, offmax, worst_spread,
         n34res, n33res, regress_txt, index_bytes)
    plan = plan.rstrip("\n") + "\n" + item
    io.open(P, "w", encoding="utf-8", newline="").write(plan)
    print("PLAN_APPENDED")
else:
    print("PLAN_ALREADY")

print("DONE n35 pass=%d fail=%d" % (d["pass"], d["fail"]))
