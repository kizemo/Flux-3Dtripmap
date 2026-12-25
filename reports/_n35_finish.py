# -*- coding: utf-8 -*-
"""N35 收尾执行器（后台自动跑完）：

  1) 等最终构建上的整套门禁跑完（n35 / n34 / n33 + 回归 n30/n28/n27/n25/n7/n0）；
  2) 跑 reports/_n35_finalize.py 回填 handoff §3/§5/§7/§8/§9/§12 + 台账第 36 条；
  3) 校验 N35 门禁必须 0 FAIL（否则中止，不提交）；
  4) 白名单逐文件 git add（禁 -A / .）→ 提交 A → 把提交号写回台账 → 提交 B → 推送 origin/main；
  5) 把提交 / 推送回执写进 handoff §13（handoff 本身不入库）。

用法：py -3 -X utf8 reports/_n35_finish.py
"""
import io
import json
import os
import subprocess
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = r"F:\soft\00selfmade\Flux_3Dtripmap"
H = os.path.join(ROOT, "docs", "handoff-2026-12-25-n35-round10-icon-label-priority-far-label.md")
P = os.path.join(ROOT, "docs", "plan-national-map-2026-12-20.md")
LOGS = ["n30", "n28", "n27", "n25", "n7", "n0"]

WHITELIST = [
    "shared/app.js",
    "shared/app.css",
    "dist/cn/index.html",
    "docs/plan-national-map-2026-12-20.md",
    "reports/_patch_n35.py",
    "reports/_patch_n35_g.py",
    "reports/_patch_n35_click.py",
    "reports/_patch_n35_diag.py",
    "reports/_n35_diag5.mjs",
    "reports/_n35_baseline_copy.py",
    "reports/_n35_finalize.py",
    "reports/_n35_finish.py",
    "reports/n35_probe.mjs",
    "reports/n35_probe.json",
    "reports/n34_probe.json",
    "reports/n33_probe.json",
]


def sh(cmd, timeout=900):
    r = subprocess.run(cmd, cwd=ROOT, shell=True, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def fresh(p):
    try:
        return os.path.getmtime(p) > MARKER
    except OSError:
        return False


# ---------- 1) 等门禁 -------------------------------------------------------
MARKER = os.path.getmtime(os.path.join(ROOT, "dist", "cn", "index.html"))
deadline = time.time() + 3600
while time.time() < deadline:
    if (all(fresh(os.path.join(ROOT, "reports", "_n31_logs", p + "_probe.txt")) for p in LOGS)
            and fresh(os.path.join(ROOT, "reports", "n33_probe.json"))
            and fresh(os.path.join(ROOT, "reports", "n34_probe.json"))
            and fresh(os.path.join(ROOT, "reports", "n35_probe.json"))):
        break
    time.sleep(10)
else:
    print("TIMEOUT_WAIT_GATES")
    sys.exit(2)
print("=== GATES READY ===")

# ---------- 2) 回填 handoff + 台账 -----------------------------------------
rc, out = sh('py -3 -X utf8 "reports\\_n35_finalize.py"')
print("FINALIZE exit=%d" % rc)
print(out[-2500:])
if rc != 0:
    print("FINALIZE_FAIL_ABORT")
    sys.exit(3)

# ---------- 3) 校验门禁 -----------------------------------------------------
d = json.load(io.open(os.path.join(ROOT, "reports", "n35_probe.json"), encoding="utf-8"))
print("N35 pass=%d fail=%d total=%d" % (d["pass"], d["fail"], d["total"]))
if d["fail"] != 0:
    print("GATE_FAIL_ABORT")
    sys.exit(4)

# ---------- 4) 白名单提交 ---------------------------------------------------
for f in WHITELIST:
    p = os.path.join(ROOT, f)
    if not os.path.exists(p):
        print("MISSING_WHITELIST %s" % f)
        sys.exit(5)

rc, out = sh("git add -- " + " ".join('"%s"' % f for f in WHITELIST))
if rc != 0:
    print("GIT_ADD_FAIL\n" + out)
    sys.exit(6)
rc, out = sh("git diff --cached --name-only")
staged = [l.strip() for l in out.splitlines() if l.strip()]
print("STAGED(%d): %s" % (len(staged), " | ".join(staged)))
extra = [s for s in staged if s.replace("\\", "/") not in [w.replace("\\", "/") for w in WHITELIST]]
if extra:
    print("STAGED_EXTRA_ABORT %s" % extra)
    sys.exit(7)

MSG = """feat(n35): 景点名优先于山名注记 / 图标标签左右自适应 / 降级芯片悬停·点击可展开 / 密集区标签远一档补位

根因：挡住景点名的不是别的景点标签，而是山名 / 边界注记的占位框（isoBoxes）——
应用内埋点定案（前三轮诊断拿 DOM 矩形当真值，全部误判为「无遮挡」）。
据此把景点图标标签从「避让注记」改成「不避让注记」（方案 G），景点名是用户主动找的核心信息。

改动：
- shared/app.js：图标标签双候选方位（文字在右 / 在左，CSS row-reverse 保住图标仍是首子元素）；
  近档四方位全失败时第二轮「远一档」（+34px）补位且不压任何 36x36 手绘景点图标；
  transform-origin 钉图标圆心（手绘 ±1.6° 倾斜改绕圆心）；
  方案 G：const boxesI = isoBoxes.slice() → const boxesI = []（普通地名标签避让注记的行为不变）；
  补丁 C：降级芯片「固定展开名称」从 click 移到 pointerdown —— 标签 pointerdown 里的
  preventDefault() 会吃掉浏览器派生的 click，挂在 click 上的逻辑永不触发。
- shared/app.css：.lbl.hascr.flip / .lbl.icononly:hover .nm / .lbl.icononly.open .nm 三条规则。
- reports/n35_probe.mjs：N35 门禁（基线页 vs 候选页，同机位三档缩放，G1–G12）。
- docs/plan-national-map-2026-12-20.md：台账第 36 条。

门禁（本地，最终构建）：N35 22/22；N34 19/19；N33 19/19；回归 n30/n28/n27/n25/n7/n0 全绿。
地图 / 卫星底图像素零改动（map 模式 motorway 芯色仍 #fff0ea）。

未部署（部署须当轮授权）。
"""
r = subprocess.run("git commit -F -", cwd=ROOT, shell=True, input=MSG,
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
print("COMMIT_A exit=%d" % r.returncode)
print(((r.stdout or "") + (r.stderr or ""))[-1500:])
if r.returncode != 0:
    sys.exit(8)
rc, out = sh("git rev-parse --short HEAD")
hash_a = out.strip()
print("HASH_A=%s" % hash_a)

# ---------- 5) 台账补记提交号（第二个提交，避免 amend 自引用） ----------------
plan = io.open(P, encoding="utf-8", newline="").read()
if "<<COMMIT_HASH>>" in plan:
    plan = plan.replace("<<COMMIT_HASH>>", "`%s`" % hash_a)
    io.open(P, "w", encoding="utf-8", newline="").write(plan)
    rc, out = sh('git add -- "docs/plan-national-map-2026-12-20.md"')
    rc, out = sh("git diff --cached --name-only")
    print("STAGED_B: %s" % out.strip().replace("\n", " | "))
    MSG2 = ("docs(ledger): 台账第 36 条补记 N35 提交号 %s" % hash_a)
    r = subprocess.run("git commit -F -", cwd=ROOT, shell=True, input=MSG2,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    print("COMMIT_B exit=%d" % r.returncode)
    print(((r.stdout or "") + (r.stderr or ""))[-800:])
    if r.returncode != 0:
        sys.exit(9)
rc, out = sh("git rev-parse --short HEAD")
hash_b = out.strip()
print("HASH_B=%s" % hash_b)

# ---------- 6) 推送 ---------------------------------------------------------
rc, out = sh("git push origin main", timeout=600)
print("PUSH exit=%d" % rc)
print(out[-1200:])
push_ok = (rc == 0)

# ---------- 7) 回写 handoff §13 回执（handoff 不入库） -----------------------
h = io.open(H, encoding="utf-8", newline="").read()
receipt = (
    "### 13.1 提交 / 推送 / 部署 / 线上验收\n\n"
    "- **提交**：白名单逐文件 `git add`（**未用** `-A` / `.`）⇒ 提交 A `%s`（%d 个文件）、"
    "提交 B `%s`（台账补记提交号）。`docs/handoff-*.md`、`dist/base_n34/`、临时诊断脚本与截图日志**均未入库**。\n"
    "- **推送**：`git push origin main` ⇒ %s。\n"
    "- **部署**：**未部署** —— 部署须当轮明确授权（沿用 N31 / N34 口径）。线上 https://www.aiec.fun/tripmap/cn/index.html "
    "仍是 N34 版本。\n"
    "- **线上验收**：未做（未部署 ⇒ 无新版本可验）。\n"
    "- **回填脚本**：`reports/_n35_finalize.py`（把 §7 / §8 / §3 / §5 / §9 / §12 的终值写回本文）"
    "与 `reports/_n35_finish.py`（等门禁 → 回填 → 提交 → 推送 → 回写本节）。\n"
) % (hash_a, len(WHITELIST), hash_b, "成功" if push_ok else "失败")
if "<<RECEIPT>>" in h:
    h = h.replace("<<RECEIPT>>", receipt)
    io.open(H, "w", encoding="utf-8", newline="").write(h)
    print("RECEIPT_WRITTEN")
else:
    print("RECEIPT_PLACEHOLDER_MISSING")
print("=== FINISH DONE hash_a=%s hash_b=%s push=%s ===" % (hash_a, hash_b, push_ok))
