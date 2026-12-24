# -*- coding: utf-8 -*-
"""N31 round6 门禁回归执行器：串行跑浏览器探针，逐个落日志，打印紧凑摘要。

用法：py -3 -X utf8 reports/run_n31_gates.py [probe1 probe2 ...]
"""
import io
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGD = os.path.join(ROOT, "reports", "_n31_logs")
os.makedirs(LOGD, exist_ok=True)

PROBES = sys.argv[1:] or ["n30_probe", "n28_probe", "n27_probe", "n25_probe", "n7_probe", "n0_probe"]

for p in PROBES:
    script = os.path.join(ROOT, "reports", p + ".mjs")
    if not os.path.exists(script):
        print("%-12s SKIP (no %s.mjs)" % (p, p))
        continue
    t0 = time.time()
    r = subprocess.run(["node", script], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=900)
    dt = time.time() - t0
    out = (r.stdout or "") + (r.stderr or "")
    log = os.path.join(LOGD, p + ".txt")
    io.open(log, "w", encoding="utf-8", newline="\n").write(out)
    lines = out.splitlines()
    fails = [l for l in lines if re.search(r"FAIL|✗|ERROR|Error:", l)]
    keys = [l for l in lines if re.search(r"PASS|TOTAL|readyMs|READY|通过|合计", l)]
    print("=== %-12s exit=%d  %.1fs  log=%s" % (p, r.returncode, dt, os.path.relpath(log, ROOT)))
    for l in (keys[-4:] + fails[:6]):
        print("    " + l.strip()[:180])
    if fails:
        print("    ... FAIL lines: %d" % len(fails))
