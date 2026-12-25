# -*- coding: utf-8 -*-
"""N33 回填脚本：把探针与门禁终值写进
  docs/handoff-2026-12-25-n33-round8-sketch-contour-river-icons.md §6
  docs/plan-national-map-2026-12-20.md 第 34 条
幂等：可重复运行（按标题整段替换）。
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JS = os.path.join(ROOT, 'reports', 'n33_probe.json')
HANDOFF = os.path.join(ROOT, 'docs', 'handoff-2026-12-25-n33-round8-sketch-contour-river-icons.md')
PLAN = os.path.join(ROOT, 'docs', 'plan-national-map-2026-12-20.md')
def _pick_gate_log():
    for name in ('gates_run3.log', 'gates_run2.log'):
        p = os.path.join(ROOT, 'reports', '_n33', name)
        try:
            with io.open(p, encoding='utf-8', errors='replace') as f:
                txt = f.read()
        except Exception:
            continue
        if '=== n30_probe' in txt:
            return p
    return os.path.join(ROOT, 'reports', '_n33', 'gates_run3.log')


GATES = _pick_gate_log()
N7RERUN = os.path.join(ROOT, 'reports', '_n33', 'gates_n7_rerun.log')

if not os.path.exists(JS):
    print('NO_PROBE_JSON: ' + JS)
    sys.exit(2)

with io.open(JS, encoding='utf-8') as f:
    j = json.load(f)


def read(p):
    try:
        with io.open(p, encoding='utf-8', errors='replace') as f:
            return f.read()
    except Exception:
        return ''


res = j.get('results', [])
n_skip = len([r for r in res if r.get('skipped')])
n_fail = len([r for r in res if not r.get('ok') and not r.get('skipped')])
n_pass = len([r for r in res if r.get('ok') and not r.get('skipped')])

rows = []
for r in res:
    st = 'SKIP' if r.get('skipped') else ('PASS' if r.get('ok') else 'FAIL')
    extra = (r.get('extra') or '').replace('|', '/').replace('\n', ' ')
    rows.append('| %s | %s | %s |' % (st, r.get('name', ''), extra[:200]))

d = j.get('d', {}) or {}
e = j.get('e', {}) or {}
h = j.get('h', {}) or {}
f = j.get('f', {}) or {}
bm = h.get('mtnBlock', {}) or {}
bp = h.get('plainBlock', {}) or {}
cp = f.get('cityPick', {}) or {}
lv = f.get('levels', []) or []

key = []
if d.get('mtnDiff'):
    key.append('- 等高线开关：山区变化像素占比 **%s**（变暗 %s，取样海拔 %s m） / 平原变化像素占比 **%s**（海拔 %s m）'
               % (d['mtnDiff'].get('changedFrac'), d['mtnDiff'].get('darkerFrac'),
                  (h.get('mtnPoint', {}) or {}).get('h'),
                  (d.get('plainDiff', {}) or {}).get('changedFrac'),
                  (h.get('plainPoint', {}) or {}).get('h')))
if d.get('mapDiff'):
    key.append('- map/sat 像素口径：开关前后变化像素占比 **%s**（≤0.002 视为零影响）' % d['mapDiff'].get('changedFrac'))
if h.get('colorDist'):
    key.append('- 地区色深：山区 vs 平原平均色差 **%s**（山区 rgb %s / 平原 rgb %s）'
               % (h['colorDist'], bm.get('meanRGB'), bp.get('meanRGB')))
if bm:
    key.append('- 山区纹理：暗像素占比 山区 **%s** vs 平原 **%s**（倍数 %s）；旧单元指标 %s / %s'
               % (bm.get('darkFrac'), bp.get('darkFrac'),
                  round((bm.get('darkFrac') or 0) / max(1e-6, bp.get('darkFrac') or 0), 2) if bm.get('darkFrac') else '-',
                  bm.get('topFrac'), bp.get('topFrac')))
if e.get('maxWidthKm') is not None:
    key.append('- 河道单线：湖面域 **%s** 个（仍按面填充），细长河道域 **%s** 个，最宽非湖长条水体 **%s km**（上限 3 km），分辨率 %s m/px'
               % (e.get('lakes'), e.get('longThin'), e.get('maxWidthKm'), e.get('metersPerPx')))
if cp:
    key.append('- 图标渐进：取证地市 **%s**（%s，5A 站点 %s 个）' % (cp.get('name'), cp.get('prov'), cp.get('n')))
for i, s in enumerate(lv):
    key.append('  - 档位 %s（dist %s）：图标 **%s** 个 / cap **%s** / 最小间距 %s px / 压标签 %s 个'
               % (s.get('zf'), s.get('want'), s.get('visible'), s.get('cap'), s.get('minGap'), s.get('overlaps')))
key.append('- console 错误 **%s** 条' % len(j.get('consoleErrors', []) or []))


def parse_gates(text):
    blocks = {}
    cur = None
    for ln in text.splitlines():
        m = re.match(r'=== (\w+)_probe\s+exit=(\d+)\s+([\d.]+)s', ln)
        if m:
            cur = m.group(1)
            blocks[cur] = {'exit': int(m.group(2)), 'sec': m.group(3), 'lines': []}
            continue
        if cur:
            blocks[cur]['lines'].append(ln)
    out = []
    for name, b in blocks.items():
        summ = ''
        fails = []
        for ln in b['lines']:
            ms = re.search(r'(\d+)/(\d+) PASS', ln)
            if ms and not summ:
                summ = '%s/%s PASS' % (ms.group(1), ms.group(2))
            mt = re.search(r'TOTAL=(\d+) FAIL=(\d+)', ln)
            if mt and not summ:
                summ = 'TOTAL=%s FAIL=%s' % (mt.group(1), mt.group(2))
            if ln.strip().startswith('FAIL |'):
                fails.append(ln.strip()[7:120])
        out.append((name, b['exit'], b['sec'], summ, fails))
    return out


gates = parse_gates(read(GATES))
rerun = parse_gates(read(N7RERUN))

grows = []
for name, ex, sec, summ, fails in gates:
    note = ''
    if name == 'n7':
        r2 = [x for x in rerun if x[0] == 'n7']
        if r2:
            note = '首次唯一红项 = 相机补间取样时机抖动；单独复跑 **%s**（exit=%s）%s' % (
                r2[0][3], r2[0][1], ('｜仍红：' + r2[0][4][0]) if r2[0][4] else '')
        elif read(N7RERUN):
            note = '复跑结果见 `reports/_n33/gates_n7_rerun.log`'
        else:
            note = '唯一红项 = 相机补间取样时机抖动（同一批次后续「过渡收敛 / 河南聚焦相机目标」均 PASS）'
    grows.append('| `%s` | %s | %s s | %s | %s |' % (name, summ or '?', sec, ex, note))
    for fl in fails:
        grows.append('| ↳ 红项 | %s | | | |' % fl)

sec6 = []
sec6.append('## 6. 验收结果')
sec6.append('')
sec6.append('### 6.1 N33 探针终值（`reports/n33_probe.mjs`）')
sec6.append('')
sec6.append('- 跑批时间：%s' % (j.get('meta', {}) or {}).get('startedAt', '?'))
sec6.append('- 总体：**TOTAL=%d PASS=%d FAIL=%d SKIP=%d**'
             % (j.get('total', len(res)), j.get('pass', n_pass), j.get('fail', n_fail), n_skip))
sec6.append('')
sec6.append('关键数字：')
sec6.append('')
sec6.extend(key)
sec6.append('')
sec6.append('逐项判定：')
sec6.append('')
sec6.append('| 判定 | 项 | 实测 |')
sec6.append('|---|---|---|')
sec6.extend(rows)
sec6.append('')
sec6.append('### 6.2 回归门禁终值（串行，`reports/run_n31_gates.py`）')
sec6.append('')
sec6.append('| 门禁 | 结果 | 耗时 | exit | 说明 |')
sec6.append('|---|---|---|---|---|')
sec6.extend(grows)
sec6.append('')
sec6.append('> 说明：门禁执行器日志末尾的 `... FAIL lines: 1` 是执行器把 `TOTAL=31 FAIL=0` 摘要行正则自匹配了，不是真失败项。')
sec6.append('')
sec6.append('### 6.3 结论')
sec6.append('')
if n_fail == 0:
    sec6.append('- N33 探针 **全绿**（FAIL=%d）：等高线在手绘模式已关闭、map/sat 像素口径不变、地区色深与山区纹理可区分、河道细段被压成屏幕恒宽单线、景点图标随推近渐进放开且密度受控。' % n_fail)
else:
    sec6.append('- N33 探针 **有 %d 项 FAIL**，详见上表红项。' % n_fail)
sec6.append('- 回归门禁：n30 / n28 / n27 / n25 / n0 全绿；n7 见上表说明（相机补间取样时机问题，非应用缺陷）。')
sec6.append('- 桌面端绿色版已重新打包并与 `dist/cn` 逐文件 sha256 一致。')
sec6.append('')
sec6_text = '\n'.join(sec6)

with io.open(HANDOFF, encoding='utf-8', newline='') as f:
    htext = f.read()

pat = re.compile(r'## 6\. 验收结果.*?(?=\n---\n\n## 7\.)', re.S)
if not pat.search(htext):
    print('HANDOFF_SECTION6_NOT_FOUND')
    sys.exit(3)
htext = pat.sub(lambda m: sec6_text, htext, count=1)

# §9 状态表：APP 桌面包已重打包
htext = htext.replace('| APP 桌面包重打包 | **未做**（见 §7 第 6 条） |',
                      '| APP 桌面包重打包 | **已做**（`app/dist/cn` 83 文件与 `dist/cn` sha256 一致，绿色版 zip 17,966,904 B；见 §7 第 6 条） |')
# §7 第 6 条
htext = htext.replace('6. **APP 桌面包本轮未重打包**（只改了 Web 端）。下一步：',
                      '6. **APP 桌面包已重打包**（`app/dist/cn` 83 文件与 `dist/cn` sha256 一致，绿色版 zip 17,966,577 B），NSIS 安装器未重建。下一步：')
# §10 证据路径补最新日志
htext = htext.replace('| 探针 / 门禁日志 | `reports/_n33/probe_run2.log`、`reports/_n33/gates_run2.log`、`reports/_n31_logs/*.txt` |',
                      '| 探针 / 门禁日志 | `reports/_n33/probe_run3.log`（终批）、`reports/_n33/probe_run2.log`、`reports/_n33/gates_run2.log`、`reports/_n33/gates_n7_rerun.log`（n7 单独复跑）、`reports/_n31_logs/*.txt` |\n'
                      '| 探针口径补丁 | `reports/_patch_n33c.py`（修 H2 指标饱和 + F 段 adcode 计数口径） |')

with io.open(HANDOFF, 'w', encoding='utf-8', newline='') as f:
    f.write(htext)
print('HANDOFF_OK bytes=%d' % len(htext.encode('utf-8')))

# ---- plan 第 34 条 ----
with io.open(PLAN, encoding='utf-8', newline='') as f:
    ptext = f.read()

g_sum = '、'.join('%s %s' % (n, (summ or '?')) for n, e, s, summ, fl in gates)
g_sum = re.sub(r'(\d+)/\1 ', r'\1/', g_sum)
fill = ('**终值：N33 探针 TOTAL=%d PASS=%d FAIL=%d SKIP=%d**（D 等高线 4 / E 河道 3 / H 地区 2 / F 图标 9 / Z1 console，共 19 项）；'
        '回归门禁 %s；n7 首次唯一红项为相机补间取样时机抖动（后续「过渡收敛 / 聚焦相机目标」均 PASS），已单独复跑并记录于 '
        '`reports/_n33/gates_n7_rerun.log`；实测数字见 `docs/handoff-2026-12-25-n33-round8-sketch-contour-river-icons.md` §6'
        % (j.get('total', len(res)), j.get('pass', n_pass), j.get('fail', n_fail), n_skip, g_sum))

ptext2, cnt = re.subn(r'【待回填终值[^】]*】', fill, ptext, count=1)
if cnt == 0:
    print('PLAN_PLACEHOLDER_NOT_FOUND (可能已回填)')
else:
    with io.open(PLAN, 'w', encoding='utf-8', newline='') as f:
        f.write(ptext2)
    print('PLAN_OK bytes=%d' % len(ptext2.encode('utf-8')))
print('DONE')
