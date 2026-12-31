# -*- coding: utf-8 -*-
"""N48 round30 收尾同步：把「旧 1.0.0.0 两个包已按用户确认删除」同步进三处权威文本，
并修掉 `reports/_n48_receipt.py` 的真 bug（回执段落重复追加一份）。

纪律：数字一律盘上回读；所有替换带「原文存在 / 已同步」双态判定，可反复重跑。
"""
import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

PLAN = os.path.join('docs', 'plan-national-map-2026-12-20.md')
HANDOFF = os.path.join('docs', 'handoff-2026-12-31-n47-round30-release-1.1.0-responsive-layout.md')
DOCS = os.path.join('reports', '_n48_docs.py')
RECEIPT = os.path.join('reports', '_n48_receipt.py')


def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


def nl_before(text, pos):
    """取 pos 位置所在行的行尾（\r\n 或 \n），用于插入新行不破坏混合行尾。"""
    k = text.rfind('\n', 0, pos)
    prev = text[max(0, k - 1):k + 1] if k > 0 else ''
    return '\r\n' if prev.endswith('\r\n') else '\n'


def sub(text, old, new, tag):
    """幂等替换：原文存在则替换；新文已存在则跳过；都没有则报错。"""
    if old in text:
        return text.replace(old, new), tag + ': REPLACED'
    if new in text:
        return text, tag + ': ALREADY'
    raise SystemExit('ANCHOR MISS: ' + tag)


# ---------------------------------------------------------------- 台账第 57 条
plan = read(PLAN)

plan, s = sub(plan,
               '本轮用户指令四条——①删除越界残留目录',
               '本轮用户指令五条（第五条为收口后追加）——①删除越界残留目录',
               'ledger/instructions-count')
print(s)

plan, s = sub(plan,
               '④commit、push 到 GitHub 并升级 README（体现设计优势与价值、去除文本 AI 味、更换新版截图）。**①越界目录已删**',
               '④commit、push 到 GitHub 并升级 README（体现设计优势与价值、去除文本 AI 味、更换新版截图）；'
               '⑤（收口后追加）删掉旧的两个包：`app/Flux-3Dtripmap-Setup-1.0.0.0.exe` 与 '
               '`app/Flux-3Dtripmap-Portable-1.0.0.0.zip`（已删，走回收站通道，可恢复）。**①越界目录已删**',
               'ledger/instructions-5')
print(s)

OLD2 = ('②旧包 `Flux-3Dtripmap-Setup-1.0.0.0.exe` 与 `Flux-3Dtripmap-Portable-1.0.0.0.zip` '
        '保留在 `app/`（未删除用户可执行产物，留待用户确认）；')
NEW2 = ('②旧包 `Flux-3Dtripmap-Setup-1.0.0.0.exe` 与 `Flux-3Dtripmap-Portable-1.0.0.0.zip` '
        '**已按用户确认删除**（单行 `rm --` 回收站通道，可恢复），`app/` 现只留 1.1.0.0 的 exe / zip / 安装器；')
plan, s = sub(plan, OLD2, NEW2, 'ledger/legacy-2')
print(s)

# 产物表下追加一行状态说明（保留历史行，不改历史数字）
NOTE_TXT = ('> 表中 1.0.0.0 的两个产物已按用户确认删除（单行 `rm --` 回收站通道，可恢复）；'
            '`app/` 现只留 1.1.0.0 的 exe / zip / 安装器。')
anchor = '**未做 / 遗留**：①**推送已完成**'
# 修掉首次插入时漏换行导致「说明行」与「未做 / 遗留」粘连的情况
if NOTE_TXT + anchor in plan:
    plan = plan.replace(NOTE_TXT + anchor, NOTE_TXT + '\n\n' + anchor)
    print('ledger/artifact-note: NEWLINE-FIXED')
elif NOTE_TXT not in plan:
    i = plan.index(anchor)
    plan = plan[:i] + NOTE_TXT + '\n\n' + plan[i:]
    print('ledger/artifact-note: INSERTED')
else:
    print('ledger/artifact-note: ALREADY')

write(PLAN, plan)

# ---------------------------------------------------------------- 生成器 _n48_docs.py
d = read(DOCS)

d, s = sub(d,
           '本轮用户指令四条——①删除越界残留目录',
           '本轮用户指令五条（第五条为收口后追加）——①删除越界残留目录',
           'docs/instructions-count')
print(s)

d, s = sub(d,
           '④commit、push 到 GitHub 并升级 README（体现设计优势与价值、去除文本 AI 味、更换新版截图）。**①越界目录已删**',
           '④commit、push 到 GitHub 并升级 README（体现设计优势与价值、去除文本 AI 味、更换新版截图）；'
           '⑤（收口后追加）删掉旧的两个包：`app/Flux-3Dtripmap-Setup-1.0.0.0.exe` 与 '
           '`app/Flux-3Dtripmap-Portable-1.0.0.0.zip`（已删，走回收站通道，可恢复）。**①越界目录已删**',
           'docs/instructions-5')
print(s)

d, s = sub(d, OLD2, NEW2, 'docs/legacy-2')
print(s)

d, s = sub(d,
           '## 用户本轮的四条指令与完成情况',
           '## 用户本轮的五条指令与完成情况',
           'docs/handoff-heading')
print(s)

ROW5 = ("| 5 | （收口后追加）删掉旧的两个包 | ✅ `app/Flux-3Dtripmap-Setup-1.0.0.0.exe` 与 "
        "`app/Flux-3Dtripmap-Portable-1.0.0.0.zip` 已走回收站删除（可恢复）；"
        "`app/` 现只留 1.1.0.0 的 exe / zip / 安装器 |")
if ROW5 not in d:
    # 按行前缀定位第 4 行（不硬编码整行，避免措辞漂移导致锚点失配）
    lines = d.split('\n')
    hit = [i for i, l in enumerate(lines) if l.startswith('| 4 | commit、push 到 GitHub')]
    assert len(hit) == 1, 'ANCHOR MISS: docs/row4 (hits=%d)' % len(hit)
    lines.insert(hit[0] + 1, ROW5)
    d = '\n'.join(lines)
    print('docs/row5: INSERTED')
else:
    print('docs/row5: ALREADY')

d, s = sub(d,
           '本轮把 N47 的最后一段收掉：删掉越界残留目录、把版本从 1.0.0.0 升到 1.1.0.0 并重出便携包与',
           '本轮把 N47 的最后一段收掉：删掉越界残留目录与旧的 1.0.0.0 两个包、把版本从 1.0.0.0 升到 1.1.0.0 并重出便携包与',
           'docs/summary-line')
print(s)

OLD_NV = '- 旧 1.0.0.0 安装器在干净 Windows 机器上的安装 / 卸载回归沿用 round24 结论，本轮未复跑。'
NEW_NV = ('- 旧 1.0.0.0 安装器已按用户确认删除，其 round24 的干净机安装 / 卸载回归结论仅作历史参考；'
          '1.1.0.0 安装器本轮未在干净 Windows 机器复跑回归。')
d, s = sub(d, OLD_NV, NEW_NV, 'docs/not-verified')
print(s)

OLD9 = ('3. **旧 1.0.0.0 产物处置**：用户确认后删除 `app/Flux-3Dtripmap-Setup-1.0.0.0.exe` 与\n'
        '   `app/Flux-3Dtripmap-Portable-1.0.0.0.zip`（删除须走单行 `rm --` 回收站通道）。')
NEW9 = ('3. **旧 1.0.0.0 产物：已处置** —— 用户确认后已删（单行 `rm --` 回收站通道，可恢复）：'
        '`app/Flux-3Dtripmap-Setup-1.0.0.0.exe` 与 `app/Flux-3Dtripmap-Portable-1.0.0.0.zip`；'
        '`app/` 现只留 1.1.0.0 的 exe / zip / 安装器。')
d, s = sub(d, OLD9, NEW9, 'docs/next-item3')
print(s)

# §三 追加「app/ 当前产物（盘上回读）」，数字来自磁盘现状
NSIS = '- NSIS 安装器：`cd app/native; makensis -V2 installer.nsi`'
if '`app/` 当前产物（盘上回读）' not in d:
    assert NSIS in d, 'ANCHOR MISS: docs/nsis'
    d = d.replace(NSIS, '- `app/` 当前产物（盘上回读）：{app_now_txt}。\n\n' + NSIS)
    print('docs/app-now: INSERTED')
else:
    print('docs/app-now: ALREADY')

if 'app_now_txt=app_now_txt' not in d:
    old_fmt = "shot_cnt=len(shots), shots=shot_lines, head=head, push_state=push_state)"
    new_fmt = "shot_cnt=len(shots), shots=shot_lines, head=head, push_state=push_state,\n           app_now_txt=app_now_txt)"
    d, s = sub(d, old_fmt, new_fmt, 'docs/format-arg')
    print(s)

if "app_now_txt = " not in d:
    old_calc = "artifact_lines = []"
    new_calc = ("artifact_lines = []\n"
                "app_now_txt = '、'.join('`%s`（%s B）' % (p, format(sz, ',')) for p, sz, _sh, _ts in exes)")
    d, s = sub(d, old_calc, new_calc, 'docs/calc')
    print(s)

write(DOCS, d)

# ---------------------------------------------------------------- 回执脚本 bug 修复
r = read(RECEIPT)

OLD_BLK = """if MARK in plan:
    i = plan.index(MARK)
    j = plan.find('\\n\\n', i)
    j = len(plan) if j == -1 else j
    plan = plan[:i].rstrip('\\n').rstrip('\\r') + para.rstrip('\\n') + plan[j:]"""

NEW_BLK = """if MARK in plan:
    i = plan.index(MARK)
    # 旧写法只替换到 MARK 后的第一个空行 ⇒ 旧的提交序列 + 尾部说明被原样保留在
    # 新段落之后，重跑一次就多出一份重复回执。改为整段替换：直到下一条台账条目
    # （^\\d+\\. \\*\\*）或文件末尾为止。
    m = re.search(r'\\n\\n(?=\\d+\\. \\*\\*)', plan[i + 1:])
    j = i + 1 + m.start() if m else len(plan)
    plan = plan[:i].rstrip('\\n').rstrip('\\r') + para.rstrip('\\n') + plan[j:]"""

r, s = sub(r, OLD_BLK, NEW_BLK, 'receipt/dup-block')
print(s)

# 提交序列改为正序（先旧后新），编号才与时间顺序一致
OLD_SER = "series = [l for l in git('log', '--oneline', BASE + '..HEAD').splitlines() if l.strip()]"
NEW_SER = "series = list(reversed([l for l in git('log', '--oneline', BASE + '..HEAD').splitlines() if l.strip()]))"
r, s = sub(r, OLD_SER, NEW_SER, 'receipt/series-order')
print(s)

if not r.endswith('\n'):
    r += '\n'
write(RECEIPT, r)

print('SYNC DONE')
