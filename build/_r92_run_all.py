# -*- coding: utf-8 -*-
"""r92 一键收口编排：重建 → r92 探针 → 15 步门禁 → 部署 → 清 CDN → 线上回读 → 汇总报告。

用法：python build\\_r92_run_all.py
产物：build\\_r92_final_report.txt（终值汇总，数字全部当场回读盘上产物）
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time

ROOT = r'G:\SH_tripmap'
B = os.path.join(ROOT, 'build')
LOGDIR = os.path.join(B, 'logs', 'gates_r92')
SUMMARY = os.path.join(B, '_gates_r92_summary.txt')
REPORT = os.path.join(B, '_r92_final_report.txt')
PROBE_LOG = os.path.join(B, '_r92_probes.log')
HTML = os.path.join(ROOT, 'SH_tripmap.html')
PY = sys.executable

R = []


def say(s=''):
    print(s, flush=True)
    R.append(s)


def run(cmd, log=None, timeout=7200):
    say('>>> ' + ' '.join(cmd))
    t0 = time.time()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=timeout)
    out = (p.stdout or b'') + (p.stderr or b'')
    txt = out.decode('utf-8', 'replace')
    if log:
        with io.open(log, 'w', encoding='utf-8') as f:
            f.write(txt)
    say('    EXIT=%d  %.1fs' % (p.returncode, time.time() - t0))
    return p.returncode, txt


def read(path, enc='utf-8'):
    try:
        with io.open(path, 'r', encoding=enc) as f:
            return f.read()
    except Exception:
        return ''


# ---------- 1) 重建 ----------
say('========== 1) 重建产物 ==========')
rc, _ = run([PY, os.path.join(B, 'build_html.py')])
BUILD_RC = rc
if not os.path.exists(HTML):
    say('!! 产物缺失，终止')
    with io.open(REPORT, 'w', encoding='utf-8') as f:
        f.write('\n'.join(R))
    sys.exit(2)

# ---------- 2) r92 专项探针 ----------
say('')
say('========== 2) r92 专项探针 ==========')
rc, txt = run(['node', os.path.join(B, '_probe_r92.mjs')], log=PROBE_LOG)
PROBE_RC = rc
say(txt[-3000:])

# ---------- 3) 15 步门禁链 ----------
say('')
say('========== 3) 15 步门禁链 ==========')
rc, _ = run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
             os.path.join(B, '_run_gates_r92.ps1')], timeout=14400)
GATES_RC = rc

# 汇总文件必须有 ALLDONE 才算跑完
sum_txt = read(SUMMARY)
for _i in range(120):
    if 'ALLDONE' in sum_txt:
        break
    time.sleep(10)
    sum_txt = read(SUMMARY)
GATES_DONE = 'ALLDONE' in sum_txt

# ---------- 4) 判据统计（逐份日志读 PASS/FAIL 行；排除汇总行） ----------
say('')
say('========== 4) 门禁判据统计 ==========')
SUM_RE = re.compile(r'====\s*\d+/\d+\s*PASS', re.I)
verdicts = []
fails = []
total_pass = total_fail = 0
if os.path.isdir(LOGDIR):
    for name in sorted(os.listdir(LOGDIR)):
        if not name.endswith('.log'):
            continue
        body = read(os.path.join(LOGDIR, name), 'utf-8-sig')
        p = f = 0
        bad = []
        for line in body.splitlines():
            ls = line.strip()
            if not ls:
                continue
            if SUM_RE.search(ls):
                continue
            up = ls.upper()
            if re.search(r'\[PASS\]', ls) or re.search(r'\bPASS\b', ls):
                p += 1
            if re.search(r'\[FAIL\]', ls) or re.search(r'\bFAIL\b', ls):
                f += 1
                bad.append(ls)
        total_pass += p
        total_fail += f
        verdicts.append((name, p, f))
        for b in bad:
            fails.append(name + ' :: ' + b)
for n, p, f in verdicts:
    say('  %-30s PASS=%-4d FAIL=%d' % (n, p, f))
say('  合计 PASS=%d FAIL=%d' % (total_pass, total_fail))
if fails:
    say('  --- FAIL 明细 ---')
    for x in fails:
        say('  ' + x)
else:
    say('  无 FAIL 行')

# ---------- 5) 部署（仅在探针与门禁都无 FAIL 时） ----------
DEPLOY_RC = None
ONLINE_TXT = ''
PROBE_FAIL_LINES = [l for l in txt.splitlines() if '[FAIL]' in l]
GATE_OK = (GATES_DONE and total_fail == 0 and not PROBE_FAIL_LINES)
say('')
say('========== 5) 部署 ==========')
if not GATE_OK:
    say('!! 门禁/探针未全绿 ⇒ 不部署（探针 FAIL=%d 门禁 FAIL=%d ALLDONE=%s）'
        % (len(PROBE_FAIL_LINES), total_fail, GATES_DONE))
else:
    rc, d1 = run([PY, os.path.join(B, 'deploy_aiec.py')])
    DEPLOY_RC = rc
    say(d1[-1500:])
    rc, d2 = run([PY, os.path.join(B, '_purge_cf.py')])
    say(d2[-800:])
    say('')
    say('========== 6) 线上回读 ==========')
    rc, d3 = run([PY, os.path.join(B, '_r92_online_check.py')], timeout=1200)
    ONLINE_TXT = d3
    say(d3)

# ---------- 7) 终值回读 ----------
say('')
say('========== 7) 终值回读 ==========')
size = os.path.getsize(HTML)
h = hashlib.sha256()
with open(HTML, 'rb') as f:
    for c in iter(lambda: f.read(1 << 20), b''):
        h.update(c)
sha = h.hexdigest()
say('SH_tripmap.html bytes = %d' % size)
say('SH_tripmap.html sha256 = %s' % sha)

m = re.search(r'MATCH_LOCAL \(剔除注入后\) = (\S+)', ONLINE_TXT)
say('线上 MATCH_LOCAL (剔除注入后) = %s' % (m.group(1) if m else 'N/A(未部署或未回读)'))
m2 = re.search(r'stripped sha256 = (\S+)', ONLINE_TXT)
say('线上 stripped sha256 = %s' % (m2.group(1) if m2 else 'N/A'))

say('')
say('probe 关键行:')
for l in txt.splitlines():
    if '[PASS]' in l or '[FAIL]' in l or '====' in l or 'pageErrors' in l:
        say('  ' + l)

with io.open(REPORT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(R))
say('')
say('报告已写: ' + REPORT)
