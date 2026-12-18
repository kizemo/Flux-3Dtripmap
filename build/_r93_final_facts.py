# -*- coding: utf-8 -*-
"""r93 终值采集：把所有要写进 handoff 的数字从盘上回读一遍，不从任何摘要抄。

输出：build/_r93_final_facts.txt（stdout 同内容摘要）

2026-12-18 修订：门禁日志的判据行格式在各探针里不统一（`PASS 29 / FAIL 0`、
`19 项判据 / 0 项失败`、`CHECKS=8 FAILS=0`、`41/41 PASS`、`22 条判据，0 条失败`…），
原来只认 `[PASS]` 标记会把 PASS 记成 0。改为「逐日志取最后一条判据行 + 多格式解析」。
"""
import io, os, json, re, glob, hashlib, datetime

ROOT = r'G:\SH_tripmap'
SKILL_DST = r'D:\Users\Duanyi\.minimax\skills\tripmap'
OUT = os.path.join(ROOT, 'build', '_r93_final_facts.txt')


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def size(p):
    return os.path.getsize(p)


def read(p):
    with io.open(p, encoding='utf-8-sig', errors='ignore') as f:
        return f.read()


# 各探针的判据行格式 → (总判据数, 失败数)。按顺序试，取最后一个匹配。
VERDICT_PATTERNS = [
    r'判据合计:\s*PASS\s*(\d+)\s*/\s*FAIL\s*(\d+)',
    r'(\d+)\s*项判据\s*/\s*(\d+)\s*项失败',
    r'(\d+)\s*条判据[，,]\s*(\d+)\s*条失败',
    r'PASS\s*(\d+)\s*/\s*FAIL\s*(\d+)',
    r'(?:LOD_)?CHECKS=(\d+)\s*FAILS=(\d+)',
    r'R(?:80|85)_CHECKS=(\d+)\s*FAILS=(\d+)',
    r'(\d+)/(\d+)\s*PASS,\s*(\d+)\s*FAIL',
]


def parse_verdict(txt):
    """返回 (总数, 失败数, 判据原文行)；解析不出就回退到数 FAIL 行。"""
    last_line = ''
    for ln in txt.splitlines():
        if re.search(r'(?i)(pass|fail|判据)', ln):
            last_line = ln.strip()
    for pat in VERDICT_PATTERNS:
        ms = re.findall(pat, txt)
        if not ms:
            continue
        m = ms[-1]
        if len(m) == 3:          # "28/28 PASS, 0 FAIL"
            total, _ok, fail = m
            return int(total), int(fail), last_line
        total, fail = m
        return int(total), int(fail), last_line
    # "41/41 PASS" 这类：第二个数是「通过数」，失败数 = 总数 - 通过数
    ms = re.findall(r'(\d+)/(\d+)\s*PASS\b', txt)
    if ms:
        total, ok = ms[-1]
        return int(total), max(int(total) - int(ok), 0), last_line
    if re.search(r'(?im)^\s*ALL PASS', txt):
        n = len(re.findall(r'(?m)^\s*\[?PASS', txt))
        return n, 0, last_line
    n_fail = len(re.findall(r'(?m)^\s*FAIL\b', txt))
    n_pass = len(re.findall(r'(?m)^\s*\[?PASS', txt))
    return n_pass, n_fail, last_line


out = []
def add(k, v):
    out.append('%-42s %s' % (k, v))


add('采集时间', datetime.datetime.now().isoformat(timespec='seconds'))

# ---------- 产物 ----------
html = os.path.join(ROOT, 'SH_tripmap.html')
add('SH_tripmap.html bytes', size(html))
add('SH_tripmap.html sha256', sha256(html))

spots_path = os.path.join(ROOT, 'data', 'spots.json')
with io.open(spots_path, encoding='utf-8') as f:
    d = json.load(f)
spots = d['spots'] if isinstance(d, dict) else d
add('data/spots.json spots 条数', len(spots))
add('data/spots.json bytes', size(spots_path))

# ---------- 门禁 ----------
logdir = os.path.join(ROOT, 'build', 'logs', 'gates_r93')
files = sorted(glob.glob(os.path.join(logdir, '*.log')))
tot_p = tot_f = 0
out.append('')
out.append('---- 门禁逐步判据（build/logs/gates_r93）----')
for fn in files:
    txt = read(fn)
    total, fail, line = parse_verdict(txt)
    if total is not None:
        tot_p += total
    tot_f += fail
    out.append('%-26s total=%-5s FAIL=%-3s  %s' % (os.path.basename(fn),
                                                    '?' if total is None else total, fail, line[:120]))
add('门禁日志文件数', len(files))
add('门禁判据合计', tot_p)
add('门禁失败合计', tot_f)

summ = os.path.join(ROOT, 'build', '_gates_r93_summary.txt')
if os.path.exists(summ):
    st = read(summ)
    add('summary 中 EXIT= 行数', len(re.findall(r'EXIT=', st)))
    add('summary 末尾是否 ALLDONE', 'YES' if 'ALLDONE' in st[-400:].upper() else 'NO')
    add('summary 里的 EXIT 非 0 步数', len([x for x in re.findall(r'EXIT=(\d+)', st) if x != '0']))

# ---------- 专项探针 ----------
pr = os.path.join(ROOT, 'build', '_r93_probe.txt')
if os.path.exists(pr):
    pt = read(pr)
    m = re.findall(r'判据合计: PASS (\d+) / FAIL (\d+)', pt)
    add('r93 专项探针 判据合计', m[-1] if m else '未找到')
    add('r93 专项探针 ALL PASS', 'YES' if 'ALL PASS' in pt else 'NO')

wt = os.path.join(ROOT, 'build', '_r93_water_topdown.txt')
if os.path.exists(wt):
    t = read(wt)
    m = re.findall(r'(\d+)\s*项判据\s*/\s*(\d+)\s*项失败', t)
    add('水系/俯视探针 判据合计', m[-1] if m else '未找到')
    for key in ('B0 默认即俯视 + 全景', 'B0b 前置：已退出俯视（未锁定）'):
        for ln in t.splitlines():
            if key in ln:
                add('  ' + key, ln.strip()[:160])

sn = os.path.join(ROOT, 'build', '_r93_shortnames_check.txt')
if os.path.exists(sn):
    sv = read(sn)
    add('简称校验 VERDICT 行', (re.findall(r'VERDICT.*', sv) or ['?'])[-1].strip())

# ---------- skill 部署 ----------
out.append('')
out.append('---- skill 部署目录 ----')
for root, dirs, files2 in os.walk(SKILL_DST):
    dirs[:] = [x for x in dirs if x != '__pycache__']
    for fn in sorted(files2):
        p = os.path.join(root, fn)
        add('  %s' % os.path.relpath(p, SKILL_DST), '%d B  sha256=%s' % (size(p), sha256(p)[:16]))

lint = os.path.join(ROOT, 'build', '_skill_lint_r93.txt')
if os.path.exists(lint):
    lt = read(lint)
    add('skill lint 结果', 'All checks passed' if 'All checks passed' in lt else lt.strip().splitlines()[-1])

# ---------- 线上 ----------
for tag, cand in (('线上回读', os.path.join(ROOT, 'build', '_r93_online_check.txt')),
                   ('r92 线上回读', os.path.join(ROOT, 'build', '_r92_online_check.txt'))):
    if os.path.exists(cand):
        t = read(cand)
        key = [l.strip() for l in t.splitlines()
               if re.search(r'(MATCH_LOCAL|stripped sha256|RAW SHA MATCH|local  sha256|online sha256|local  bytes|online bytes)', l)]
        add(tag + ' 判定', ' | '.join(key)[:400] if key else ' | '.join([l.strip() for l in t.strip().splitlines()[-4:]])[:300])

text = '\n'.join(out)
with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    f.write(text + '\n')
print(text)
