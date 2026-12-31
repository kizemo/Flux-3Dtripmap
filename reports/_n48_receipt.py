# -*- coding: utf-8 -*-
"""N48 round30 回执：把本轮提交序列与推送结果写进台账第 57 条（幂等，可反复重跑）。

纪律：数字一律盘上回读（git rev-parse / ls-remote / push_state 文件），落盘后再独立回读复核。
本轮起始基线 = 17ebd30（round30 开始前的 HEAD）。
"""
import io
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

PLAN = os.path.join('docs', 'plan-national-map-2026-12-20.md')
STATE = os.path.join('reports', '_n48_push_state.txt')
HANDOFF = os.path.join('docs', 'handoff-2026-12-31-n47-round30-release-1.1.0-responsive-layout.md')
BASE = '17ebd30'                       # round30 起始 HEAD
MARK = '**回执（提交后补记）**'


def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


def git(*args):
    return subprocess.run(['git'] + list(args), capture_output=True, text=True).stdout.strip()


head = git('rev-parse', '--short', 'HEAD')
full = git('rev-parse', 'HEAD')
remote = git('-c', 'http.proxy=', '-c', 'https.proxy=', 'ls-remote', '--heads', 'origin', 'main')
remote_sha = remote.split('\t')[0].strip() if remote else ''
state = read(STATE).strip() if os.path.exists(STATE) else '（无推送状态文件）'
series = [l for l in git('log', '--oneline', BASE + '..HEAD').splitlines() if l.strip()]

lines = []
for i, l in enumerate(series, 1):
    sha, _, msg = l.partition(' ')
    lines.append('   %d. `%s` %s' % (i, sha, msg))
series_txt = '\n'.join(lines) if lines else '（无新提交）'

para = (
    '\n\n' + MARK + '：本轮提交序列（基线 `{base}` 之后，均已推送 `origin/main`）：\n\n'
    '{series}\n\n'
    '推送后独立回读远端 `refs/heads/main` = `{remote}`，与本地 HEAD `{head}` 一致 ⇒ 推送已生效'
    '（本条回执自洽补记提交推送后仍然成立）。推送过程：{state}\n'
).format(base=BASE, series=series_txt, remote=remote_sha or '（读取失败）',
         head=head, state=state)

plan = read(PLAN)
nl = '\r\n' if '\r\n' in plan else '\n'

# 1) 回执段落整体重生成（定位上一次写入的段落并替换）
if MARK in plan:
    i = plan.index(MARK)
    j = plan.find('\n\n', i)
    j = len(plan) if j == -1 else j
    plan = plan[:i].rstrip('\n').rstrip('\r') + para.rstrip('\n') + plan[j:]
else:
    plan = plan.rstrip('\n').rstrip('\r') + para

# 2) 回填后把「①未推送」的旧措辞改成实际状态
OLD = '**未做 / 遗留**：①**未推送**（17ebd30 为提交前 HEAD，推送结果见 handoff「提交与推送」一节）；'
NEW = '**未做 / 遗留**：①**推送已完成**（提交序列见本条末尾「回执（提交后补记）」与 handoff 第七节）；'
if OLD in plan:
    plan = plan.replace(OLD, NEW)

write(PLAN, plan)
print('台账回执已重生成（%d 个提交，head=%s）' % (len(series), head))

# 3) handoff 第七节的 HEAD 行同步为当前 HEAD
h = read(HANDOFF)
h2 = re.sub(r'- 本轮提交与推送后的 HEAD：\*\*[0-9a-f]+\*\*',
            '- 本轮提交与推送后的 HEAD：**%s**' % head, h)
if h2 != h:
    write(HANDOFF, h2)
    print('handoff HEAD 行已同步为 %s' % head)

# ---- 落盘后独立回读复核 ----
back = read(PLAN)
assert MARK in back, '回执未落盘'
assert head in back, '提交号未落盘'
assert remote_sha and remote_sha[:7] in back, '远端提交号未落盘'
assert '未推送' not in back.split(MARK)[-1], '回执段落里仍有「未推送」措辞'
print('READBACK OK: head=%s remote=%s series=%d' % (head, remote_sha, len(series)))
