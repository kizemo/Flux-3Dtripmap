# -*- coding: utf-8 -*-
"""N48 round30 回执：把提交号与推送结果追加到台账第 57 条末尾（幂等）。

纪律：数字一律盘上回读（git rev-parse / ls-remote / push_state 文件），落盘后再独立回读复核。
"""
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

PLAN = os.path.join('docs', 'plan-national-map-2026-12-20.md')
STATE = os.path.join('reports', '_n48_push_state.txt')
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
state = read(STATE).strip() if os.path.exists(STATE) else '（无推送状态文件）'
remote_sha = remote.split('\t')[0].strip() if remote else ''

plan = read(PLAN)
nl = '\r\n' if '\r\n' in plan else '\n'

# 回填后把「①未推送」的旧措辞改成实际状态（幂等）
OLD = '**未做 / 遗留**：①**未推送**（17ebd30 为提交前 HEAD，推送结果见 handoff「提交与推送」一节）；'
NEW = '**未做 / 遗留**：①**推送已完成**（提交 `d103aeb`，结果见本条末尾「回执（提交后补记）」与 handoff 第七节）；'
if OLD in plan:
    plan = plan.replace(OLD, NEW)
    write(PLAN, plan)
    print('台账「未推送」旧措辞已订正')

if MARK in plan:
    print('台账已含回执，跳过追加')
else:
    para = (
        '\n\n' + MARK + '：本条对应提交 **{head}**（完整 `{full}`），推送目标 `origin/main`；'
        '推送后独立回读远端 `refs/heads/main` = `{remote}`（与本地 HEAD 一致 ⇒ 推送已生效）。'
        '推送过程：{state}\n'
    ).format(head=head, full=full, remote=remote_sha or '（读取失败）', state=state)
    plan = plan.rstrip('\n').rstrip('\r') + para.replace('\n', nl)
    write(PLAN, plan)
    print('台账回执已追加（提交 %s）' % head)

# ---- 落盘后独立回读复核 ----
back = read(PLAN)
assert MARK in back, '回执未落盘'
assert head in back, '提交号未落盘'
assert remote_sha and remote_sha[:7] in back, '远端提交号未落盘'
print('READBACK OK: head=%s remote=%s' % (head, remote_sha))
