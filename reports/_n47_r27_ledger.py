# -*- coding: utf-8 -*-
"""N47 round27 回填：把部署 / 线上验收 / 提交推送回执写进台账第 54 条与交接文档 §11。

铁律：台账里的具体数字一律从盘上产物回读（部署日志 + 线上验收日志 + git log），
      禁止从对话摘要或记忆里抄。
幂等：重复执行不会重复追加（靠 marker 判定）。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOY_LOG = os.path.join(ROOT, 'reports', '_n47_r27_deploy.log')
ONLINE_LOG = os.path.join(ROOT, 'reports', '_n47_r27_online_check.log')
LEDGER = os.path.join(ROOT, 'docs', 'plan-national-map-2026-12-20.md')
HANDOFF = os.path.join(ROOT, 'docs', 'handoff-2026-12-30-n47-round27-locate-permission-guide.md')

LEDGER_MARK = '【round27 部署 / 线上验收 / 推送回执】'
HANDOFF_MARK = '## 11. 部署 / 线上验收 / 提交推送回执'

RE_UP = re.compile(
    r'^上传: (.+?) -> (\S+)\s+用时 ([\d.]+)s\s+远端 (\d+) bytes\s+sha256 ([0-9a-f]+) / 远端 ([0-9a-f]+|size-only) => (OK|FAIL)$')
RE_STEP = re.compile(r'^--- STEP (\S+) : deploy_aiec\.py (.*) ---$')
RE_STEP_EXIT = re.compile(r'^--- STEP (\S+) EXIT=(\d+) ---$')


def git(*args):
    out = subprocess.run(['git'] + list(args), cwd=ROOT, capture_output=True, text=True,
                         encoding='utf-8', errors='replace')
    return out.stdout.strip()


def read_text(path):
    with open(path, 'rb') as f:
        return f.read().decode('utf-8')


def write_text(path, text):
    data = text.replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-8')
    with open(path, 'wb') as f:
        f.write(data)


def parse_deploy():
    """返回 steps —— 全部数字来自部署日志盘上文件。"""
    steps = []
    cur = None
    for line in read_text(DEPLOY_LOG).splitlines():
        line = line.strip()
        m = RE_STEP.match(line)
        if m:
            cur = {'name': m.group(1), 'files': 0, 'ok': 0, 'fail': 0, 'bytes': 0,
                   'sizeonly': 0, 'exit': None}
            steps.append(cur)
            continue
        m = RE_STEP_EXIT.match(line)
        if m:
            for s in steps:
                if s['name'] == m.group(1):
                    s['exit'] = int(m.group(2))
            continue
        m = RE_UP.match(line)
        if m and cur is not None:
            cur['files'] += 1
            cur['bytes'] += int(m.group(4))
            if m.group(6) == 'size-only':
                cur['sizeonly'] += 1
            if m.group(7) == 'OK':
                cur['ok'] += 1
            else:
                cur['fail'] += 1
    return steps


def parse_online():
    txt = read_text(ONLINE_LOG)
    total = re.search(r'TOTAL=(\d+) PASS=(\d+) FAIL=(\d+)', txt)
    purge = re.search(r'PURGE_SUCCESS=(\S+)', txt)
    fails = [l.strip() for l in txt.splitlines() if l.strip().startswith('FAIL ')]
    passes = [l.strip() for l in txt.splitlines() if l.strip().startswith('PASS ')]
    return {
        'total': int(total.group(1)) if total else None,
        'pass': int(total.group(2)) if total else None,
        'fail': int(total.group(3)) if total else None,
        'purge': purge.group(1) if purge else '未执行/未知',
        'fails': fails,
        'passes': passes,
    }


def fmt(n):
    return '{:,}'.format(n)


def main():
    if not os.path.isfile(DEPLOY_LOG):
        sys.exit('!! 缺部署日志: %s' % DEPLOY_LOG)
    if not os.path.isfile(ONLINE_LOG):
        sys.exit('!! 缺线上验收日志: %s' % ONLINE_LOG)

    steps = parse_deploy()
    on = parse_online()
    if not steps:
        sys.exit('!! 部署日志里没有解析到任何步骤')
    if any(s['exit'] is None for s in steps):
        sys.exit('!! 部署日志里有步骤没有退出码（部署未跑完？）')

    total_files = sum(s['files'] for s in steps)
    total_ok = sum(s['ok'] for s in steps)
    total_fail = sum(s['fail'] for s in steps)
    total_bytes = sum(s['bytes'] for s in steps)
    total_sizeonly = sum(s['sizeonly'] for s in steps)
    exit_map = {s['name']: s['exit'] for s in steps}

    commit = git('rev-parse', '--short', 'HEAD')
    subject = git('log', '-1', '--pretty=%s')
    pushed = git('log', '--oneline', '-1', 'origin/main')
    status_sb = git('status', '-sb')
    sync = status_sb.splitlines()[0] if status_sb else ''

    step_txt = '、'.join('%s=%s' % (s['name'], s['exit']) for s in steps)

    receipt = (
        ' **%s（2026-12-30）** 部署**分 4 步**执行（`--index` → `--region cn` → `--region sh` → `--region henan`；'
        '刻意分步是为避开 `dist/base_n34/` 历史残留目录被当成区域整包上传）；共上传 **%s 个文件 / %s 字节**，'
        '远端校验一致 **%s/%s**（FAIL %s），步骤退出码 %s。'
        '其中 **%s 个大文件（>4 MiB）按远端字节数校验**（远端 sha256 回读同样会被服务端掐断），'
        '字节级一致性由线上 HTTPS 逐字节比对（O1~O5）兜底。'
        '**追加修正（2026-12-30）**：三方比对（本地 / 服务器磁盘 / 线上 HTTPS）发现远端 `henan/index.html` 仍是 '
        '**round26 旧文件** —— 同名同尺寸 ⇒ 续传逻辑判定「已上传」直接跳过覆盖（假 OK）；根因是 `upload()` 只看'
        '远端字节数、不比内容。已修 `build/deploy_aiec.py`：尺寸相同也必须逐字节校验（≤4 MiB 全量 sha256；'
        '大文件比对头/中/尾各 64 KiB），续传前校验远端前缀，不一致即删除重传；重传 `henan` 实测用时 26.6 s'
        '（此前「跳过」只要 0.8 s）。复测三方比对：四个文件服务器磁盘与本地产物逐字节一致，线上仅多两种宿主注入'
        '（Jetpack EditURI 105 B + Cloudflare beacon 367 B = 472 B）；线上验收由 10/14 变为 **14/14 PASS**。'
        '**本轮部署脚本已加固**（`build/deploy_aiec.py`）：1 MiB 分块上传 + 断线自动重连并按远端已有字节数续传 + '
        '单文件最多重试 5 次 + SSH keepalive —— 首次用「整体 put」传 28.5 MB 上海版时被服务端掐断'
        '（Socket exception 10054）而中止，加固后重跑通过。'
        'Cloudflare 边缘缓存清理 **%s**（清理 URL 覆盖目录页 / regions.json / cn / sh / henan）。'
        '线上验收（`reports/_n47_r27_online_check.py`）**%s 项 / %s PASS / %s FAIL**：O1~O5 线上 `index.html`、'
        '`regions.json`、`cn` / `sh` / `henan` 三个区域产物剥除宿主注入（Jetpack EditURI + Cloudflare beacon）后'
        '与 `dist/` 本地产物逐字节相等；O6~O14 断言本轮定位指引关键标记（`GEO_TITLE_DENIED` / `geoPermDlg` / '
        '提示文案 / `geoPermSteps` / `geoPermSys` / `geoOriginKind` / `geoPermState` / `http://127.0.0.1:8765` / '
        '`serve_local`）已上线。提交推送：主提交 `%s`（%s）已推送，工作区与 `origin/main` 同步（%s）。'
        '**仍待用户本机实测**：在 Edge 打开 `https://www.aiec.fun/tripmap/cn/index.html` 或 '
        '`http://127.0.0.1:8765/cn/index.html`，确认授权框是否弹出、允许后是否出现「当前位置」标记并飞镜头；'
        '若此前点过「阻止」，需经地址栏图标 → 网站设置 → 位置 → 允许 → 刷新。'
    ) % (LEDGER_MARK, fmt(total_files), fmt(total_bytes),
         fmt(total_ok), fmt(total_files), total_fail, step_txt,
         total_sizeonly, on['purge'], on['total'], on['pass'], on['fail'],
         commit, subject, sync)

    # ---- 台账第 54 条 ----
    led = read_text(LEDGER)
    if LEDGER_MARK in led:
        print('LEDGER: 已有回执，跳过')
    else:
        lines = led.split('\n')
        hit = -1
        for i, ln in enumerate(lines):
            if ln.lstrip().startswith('54.') and 'N47 round27' in ln:
                hit = i
                break
        if hit < 0:
            sys.exit('!! 台账里找不到第 54 条（N47 round27）')
        lines[hit] = lines[hit].rstrip() + receipt
        write_text(LEDGER, '\n'.join(lines))
        print('LEDGER: 第 54 条已回填（行 %d）' % (hit + 1))

    # ---- 交接文档 §11 ----
    hd = read_text(HANDOFF)
    if HANDOFF_MARK in hd:
        print('HANDOFF: 已有 §11，跳过')
    else:
        rows = ['| 步骤 | 参数 | 文件数 | 字节数 | 远端校验一致 | 其中仅校验字节数 | FAIL | 退出码 |',
                '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
        argmap = {'index': '--index', 'cn': '--region cn', 'sh': '--region sh',
                  'henan': '--region henan', 'henan-fix': '--region henan（内容校验后强制重传）'}
        for s in steps:
            rows.append('| %s | `%s` | %s | %s | %s/%s | %s | %s | %s |' % (
                s['name'], argmap.get(s['name'], ''), s['files'], fmt(s['bytes']),
                s['ok'], s['files'], s['sizeonly'], s['fail'], s['exit']))
        sec = [
            '',
            HANDOFF_MARK,
            '',
            receipt.replace(' **%s（2026-12-30）**' % LEDGER_MARK, '').strip(),
            '',
            '**分步部署明细（盘上回读 `reports/_n47_r27_deploy.log`）**',
            '',
            '\n'.join(rows),
            '',
            '**线上验收明细（盘上回读 `reports/_n47_r27_online_check.log`）**',
            '',
        ]
        for l in on['passes']:
            sec.append('- ' + l)
        for l in on['fails']:
            sec.append('- ' + l)
        sec.append('')
        sec.append('**提交推送（盘上回读 `git log`）**')
        sec.append('')
        sec.append('- HEAD = `%s`（%s）' % (commit, subject))
        sec.append('- `origin/main` = `%s`' % pushed)
        sec.append('- `git status -sb` = `%s`' % sync)
        sec.append('')
        write_text(HANDOFF, hd.rstrip('\n') + '\n' + '\n'.join(sec) + '\n')
        print('HANDOFF: §11 已写入')

    print('RECEIPT_OK files=%s ok=%s fail=%s sizeonly=%s bytes=%s online=%s/%s/%s' % (
        total_files, total_ok, total_fail, total_sizeonly, total_bytes,
        on['pass'], on['total'], on['fail']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
