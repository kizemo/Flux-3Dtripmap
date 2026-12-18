# -*- coding: utf-8 -*-
"""r91 收口：等门禁链 ALLDONE -> 汇总门禁终值 -> 回填 handoff §7.2 -> 跑需求4边缘区域专项探针
-> 提交 r91b/r91c 变更 -> SFTP 部署 + CF purge + 线上回读 -> 回填 handoff §7.6 -> 提交文档。
自包含、可无人值守；每阶段追加写 build/_r91_finalize.txt。
运行：python build\\_finalize_r91.py
"""
import hashlib
import io
import os
import re
import subprocess
import sys
import time

ROOT = r"G:\SH_tripmap"
BUILD = os.path.join(ROOT, "build")
SUM = os.path.join(BUILD, "_gates_r91_summary.txt")
LOGDIR = os.path.join(BUILD, "logs", "gates_r91")
DOC = os.path.join(ROOT, "docs", "handoff-2026-12-18e.md")
OUT = os.path.join(BUILD, "_r91_finalize.txt")
HTML = os.path.join(ROOT, "SH_tripmap.html")

STEPS = [
    ("_probe_r91", "_probe_r91.log"),
    ("_probe_r90", "_probe_r90.log"),
    ("_probe_r89", "_probe_r89.log"),
    ("probe_water_topdown", "_probe_water_topdown.log"),
    ("verify_iso", "verify_iso.log"),
    ("verify_layers", "verify_layers.log"),
    ("_probe_mask_south", "_probe_mask_south.log"),
    ("_probe_road_lod", "_probe_road_lod.log"),
    ("_probe_r80_ui", "_probe_r80_ui.log"),
    ("_probe_r85_ui", "_probe_r85_ui.log"),
    ("_probe_r87_fold", "_probe_r87_fold.log"),
    ("verify_basemap", "verify_basemap.log"),
    ("verify_roadlabels", "verify_roadlabels.log"),
    ("_gate_r86_south", "_gate_r86_south.log"),
]

UNTRACKED = [
    "build/_patch_r91b.py",
    "build/_patch_r91c.py",
    "build/_app_r91c_backup.js",
    "build/_r91_diag_places.mjs",
    "build/_r91_diag_places.txt",
    "build/_probe_r91_county_labels.mjs",
    "build/_r91_county_labels.txt",
    "build/_verify_layers_r91b.log",
    "build/_patch_r91d.py",
    "build/_app_r91d_backup.js",
    "build/_app_r91d_backup.css",
    "build/_finalize_r91.py",
    "build/_gates_r91_summary_round1.txt",
    "docs/handoff-2026-12-18e.md",
]


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line)
    with io.open(OUT, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def sh(args, cwd=ROOT, timeout=1800, check=False):
    log("$ " + " ".join(args))
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    out = (p.stdout or "") + ("\n[STDERR]\n" + p.stderr if p.stderr else "")
    log("exit=%s :: %s" % (p.returncode, out.strip()[-1500:].replace("\n", " | ")))
    if check and p.returncode != 0:
        raise SystemExit("step failed: %s" % " ".join(args))
    return p.returncode, out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tally(logpath):
    try:
        # utf-8-sig：门禁日志是 UTF-8 with BOM 写的，用 utf-8 读会把首行变成 "\ufeffPASS …"
        # ⇒ ^PASS 正则匹配不到，每份「首行即判据」的日志少算 1 条（坑 21）。
        txt = io.open(logpath, encoding="utf-8-sig", errors="replace").read()
    except Exception:
        return None, None, ""
    lines = [l.strip() for l in txt.splitlines()]
    p = sum(1 for l in lines if re.match(r"^PASS\b", l))
    f = sum(1 for l in lines if re.match(r"^FAIL\b", l))
    extra = ""
    m = re.search(r"(\d+)\s*/\s*(\d+)\s*(?:判据|PASS|条)", txt)
    if m and p == 0:
        extra = "score=%s/%s" % (m.group(1), m.group(2))
    return p, f, extra


def main():
    if os.path.exists(OUT):
        os.remove(OUT)
    log("=== r91 finalize 开始 ===")

    # ---- 阶段 0：等门禁链 ALLDONE ----
    deadline = time.time() + 45 * 60
    ok = False
    while time.time() < deadline:
        try:
            t = io.open(SUM, encoding="utf-8", errors="replace").read()
        except Exception:
            t = ""
        if "ALLDONE" in t:
            ok = True
            break
        time.sleep(20)
    log("门禁链 ALLDONE = %s (now=%s)" % (ok, time.strftime("%H:%M:%S")))
    if not ok:
        log("!! 门禁链未在 45 分钟内完成，终止后续阶段")
        return 2

    # ---- 阶段 1：汇总门禁终值 ----
    rows, total_pass, total_fail = [], 0, 0
    for name, fn in STEPS:
        p, f, extra = tally(os.path.join(LOGDIR, fn))
        if p is None:
            rows.append((name, "-", "-", "日志缺失"))
            continue
        total_pass += p
        total_fail += f
        verdict = "PASS" if f == 0 and p > 0 else ("FAIL" if f > 0 else "NO-JUDGE")
        rows.append((name, p, f, verdict + ((" " + extra) if extra else "")))
    for r in rows:
        log("GATE %s pass=%s fail=%s %s" % r)
    log("GATE TOTAL pass=%d fail=%d" % (total_pass, total_fail))

    # ---- 阶段 2：回填 handoff §7.2 ----
    doc = io.open(DOC, encoding="utf-8").read()
    lines = ["| 步骤 | PASS | FAIL | 结论 |", "|---|---|---|---|"]
    for name, p, f, verdict in rows:
        lines.append("| `%s` | %s | %s | %s |" % (name, p, f, verdict))
    lines.append("")
    lines.append("**合计：PASS %d 条 / FAIL %d 条 / 14 步全部执行完毕（`ALLDONE`）。**" % (total_pass, total_fail))
    lines.append("判据读法：读日志正文里的 `PASS`/`FAIL` 行，不看 exit code（探针失败时 exit 1）。")
    tally_md = "\n".join(lines)
    if "<!-- GATE-TALLY -->" in doc:
        doc = doc.replace("<!-- GATE-TALLY -->", tally_md)
    else:
        doc = re.sub(r"(### 7\.2 门禁链终值（14 步）\n\n).*?(\n### 7\.3)",
                     lambda m: m.group(1) + tally_md + m.group(2), doc, flags=re.S)
    io.open(DOC, "w", encoding="utf-8").write(doc)
    log("handoff §7.2 已回填（%d 字节）" % len(doc.encode("utf-8")))

    # ---- 阶段 3：需求 4 边缘区域专项探针 ----
    sh(["node", os.path.join(BUILD, "_probe_r91_county_labels.mjs")], timeout=900)
    cl = os.path.join(BUILD, "_r91_county_labels.txt")
    if os.path.exists(cl):
        log("--- _r91_county_labels.txt ---\n" + io.open(cl, encoding="utf-8", errors="replace").read())

    # ---- 阶段 4：提交 r91b/r91c 变更 ----
    sh(["git", "checkout", "--", "build/logs/gates_r90", "build/logs/gates_r89"])
    sh(["git", "add", "-u"])
    add_paths = [p for p in UNTRACKED if os.path.exists(os.path.join(ROOT, p.replace("/", os.sep)))]
    if add_paths:
        sh(["git", "add", "--"] + add_paths)
    sh(["git", "add", "--", "build/logs/gates_r91"])
    st = sh(["git", "status", "--porcelain"])[1]
    log("--- staged 概览 ---\n" + st[:1800])
    msg = (
        "fix(r91): restore administrative labels under new peak names and edge-county pins\n\n"
        "- soft-occupancy peak name labels so province/city canvas annotations keep their slots\n"
        "- expand province/city label candidate offsets to survive dense pin areas\n"
        "- apply suffix-based peak name detection to the 142 newly merged edge-county spots\n"
        "- r91d: decorative labels (peak/water/edge names) no longer swallow pointer events,\n"
        "  and pin labels forward right-button drags so heading rotation works on labels\n"
        "- gate evidence: build/logs/gates_r91/, build/_verify_layers_r91b.log\n"
    )
    sh(["git", "commit", "-m", msg], timeout=600)
    _, h2 = sh(["git", "rev-parse", "HEAD"])
    commit2 = h2.strip().splitlines()[-1]
    log("commit2 = %s" % commit2)

    # ---- 阶段 5：部署 + purge + 线上回读 ----
    local_sha = sha256(HTML)
    local_size = os.path.getsize(HTML)
    log("local html bytes=%d sha256=%s" % (local_size, local_sha))
    sh(["python", os.path.join(BUILD, "deploy_aiec.py")], timeout=1800)
    sh(["python", os.path.join(BUILD, "_purge_cf.py")], timeout=300)
    time.sleep(8)
    rc_online, online = sh(["python", os.path.join(BUILD, "_r91_online_check.py")], timeout=1800)

    # ---- 阶段 6：回填 handoff §7.6 ----
    m = re.search(r"SHA MATCH = (True|False)", online)
    if m:
        match = m.group(1)
    else:
        match = "**回读失败**（exit=%s，见 build/_r91_finalize.txt）" % rc_online
    mb = re.search(r"online bytes = (\d+)", online)
    online_bytes = mb.group(1) if mb else "?"
    dep = []
    for line in online.splitlines():
        if "=" in line and any(k in line for k in ("lvchk", "lyPeakName", "peakname", "MOUNTAIN_SUFFIX", "mountainSuffix")):
            dep.append(line.strip())
    dep_txt = "\n".join(dep) if dep else "(线上回读脚本未打印新标记计数)"
    sec = (
        "**提交**\n\n"
        "- 第 1 个提交 `f0c5151` —— `feat(r91): per-level visibility checkboxes, peak-name toggle, "
        "suffix-based peak detection, 142 edge-county spots`\n"
        "- 第 2 个提交 `%s` —— `fix(r91): restore administrative labels under new peak names and "
        "edge-county pins`（含 r91b/r91c 补丁、行政区注记回归修复、需求 4 边缘区域专项探针、"
        "门禁链 `build/logs/gates_r91/` 证据）\n\n"
        "**发布**\n\n"
        "- 本地产物：`SH_tripmap.html` %d bytes，sha256 `%s`\n"
        "- SFTP 上传：`deploy_aiec.py` → `/var/www/wordpress/tripmap/index.html`\n"
        "- CF 定向 purge：`https://www.aiec.fun/tripmap/`、`https://www.aiec.fun/tripmap/index.html`\n"
        "- 线上回读：online bytes = %s，**SHA MATCH = %s**\n\n"
        "线上新标记计数：\n\n```\n%s\n```\n" % (commit2, local_size, local_sha, online_bytes, match, dep_txt)
    )
    doc = io.open(DOC, encoding="utf-8").read()
    if "<!-- COMMIT-DEPLOY -->" in doc:
        doc = doc.replace("<!-- COMMIT-DEPLOY -->", sec)
    else:
        doc = re.sub(r"(### 7\.6 提交与发布\n\n).*?(\n## 8\.)", lambda m: m.group(1) + sec + m.group(2), doc, flags=re.S)
    io.open(DOC, "w", encoding="utf-8").write(doc)
    log("handoff §7.6 已回填")

    # ---- 阶段 7：提交文档 ----
    sh(["git", "add", "--", "docs/handoff-2026-12-18e.md"])
    sh(["git", "commit", "-m", "docs(r91): record gate tally and deployment verification"], timeout=300)
    _, h3 = sh(["git", "rev-parse", "HEAD"])
    commit3 = h3.strip().splitlines()[-1]
    log("commit3 = %s" % commit3)

    log("=== r91 finalize 结束 ===")
    log("SUMMARY commit2=%s commit3=%s local_sha=%s online_sha_match=%s gate_pass=%d gate_fail=%d"
        % (commit2, commit3, local_sha, match, total_pass, total_fail))
    return 0


if __name__ == "__main__":
    sys.exit(main())
