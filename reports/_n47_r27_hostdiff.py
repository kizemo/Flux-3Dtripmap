# -*- coding: utf-8 -*-
"""round27 三方比对：本地产物 vs 服务器磁盘(SFTP 原始字节) vs 线上 HTTPS 实际返回字节。

目的：把「线上文件 != 本地产物」拆成两段，分别定性：
  (1) 本地 == 服务器磁盘        -> 部署是否真的写成功（续传跳过覆盖的隐患在此暴露）
  (2) 服务器磁盘 vs HTTPS 返回  -> 宿主层（WordPress/PHP/Cloudflare）做了什么手脚

用法：py -3 -X utf8 reports/_n47_r27_hostdiff.py
产物：reports/_n47_r27_hostdiff.log
"""
import difflib
import hashlib
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import deploy_aiec as DA  # noqa: E402

LOG = os.path.join(ROOT, 'reports', '_n47_r27_hostdiff.log')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0 Safari/537.36')
BASE = 'https://www.aiec.fun/tripmap/'
TARGETS = [('index.html', 'index.html'),
           ('cn/index.html', 'cn/index.html'),
           ('sh/index.html', 'sh/index.html'),
           ('henan/index.html', 'henan/index.html')]

_lines = []


def out(s=''):
    print(s)
    _lines.append(s)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fetch(url):
    rq = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Encoding': 'identity'})
    with urllib.request.urlopen(rq, timeout=600) as r:
        return r.read()


def first_diff(a, b):
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


def line_diff(a, b, tag_a, tag_b, limit=12):
    """按行做差异，输出前 limit 组差异（带上下文）。"""
    la = a.split(b'\n')
    lb = b.split(b'\n')
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    groups = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        groups += 1
        out('  [差异 %d] %s: 行 %d~%d  ==>  %s: 行 %d~%d' % (groups, tag_a, i1 + 1, i2, tag_b, j1 + 1, j2))
        for ln in la[i1:i2][:3]:
            out('    %s- %r' % (tag_a, ln[:160]))
        for ln in lb[j1:j2][:3]:
            out('    %s+ %r' % (tag_b, ln[:160]))
        if groups >= limit:
            out('  ...（差异组过多，只列前 %d 组）' % limit)
            break
    if groups == 0:
        out('  (按行完全一致)')
    return groups


def main():
    cfg = DA.json.load(open(DA.SFTP_JSON, encoding='utf-8'))
    remote = DA.Remote(cfg)
    remote.connect()
    base_remote = remote.root + '/' + DA.REMOTE_SUBDIR

    out('=== round27 三方比对（本地 / 服务器磁盘 / 线上 HTTPS） ===')
    out('时间: %s' % DA.time.strftime('%Y-%m-%d %H:%M:%S'))
    out('')

    summary = []
    for rel, urlpath in TARGETS:
        local_path = os.path.join(DA.DIST, rel.replace('/', os.sep))
        local = open(local_path, 'rb').read()
        rp = base_remote + '/' + rel
        try:
            raw = remote.read_all(rp) if hasattr(remote, 'read_all') else None
        except Exception as e:  # noqa: BLE001
            raw = None
            out('!! SFTP 读取失败 %s: %s' % (rp, e))
        if raw is None:
            # deploy_aiec 没有 read_all，自己读
            h = hashlib.sha256()
            chunks = []
            with remote.sftp.open(rp, 'rb') as f:
                while True:
                    c = f.read(DA.CHUNK)
                    if not c:
                        break
                    h.update(c)
                    chunks.append(c)
            raw = b''.join(chunks)
            raw_sha = h.hexdigest()
        else:
            raw_sha = sha(raw)

        served = fetch(BASE + urlpath + '?cb=hostdiff1')

        same_disk = (raw_sha == sha(local))
        same_served = (sha(served) == sha(local))
        out('--- %s ---' % rel)
        out('  本地     : %9d B  sha16=%s' % (len(local), sha(local)[:16]))
        out('  服务器磁盘: %9d B  sha16=%s   <=本地? %s' % (len(raw), raw_sha[:16], 'YES' if same_disk else 'NO'))
        out('  HTTPS 返回: %9d B  sha16=%s   <=本地? %s' % (len(served), sha(served)[:16], 'YES' if same_served else 'NO'))
        out('  磁盘->HTTPS 增量: %d B' % (len(served) - len(raw)))
        out('  box-shadow 计数: 本地=%d 磁盘=%d HTTPS=%d' % (
            local.count(b'box-shadow'), raw.count(b'box-shadow'), served.count(b'box-shadow')))
        summary.append((rel, same_disk, same_served, len(served) - len(raw)))

        if not same_disk:
            out('  !! 磁盘内容与本地不一致（部署写入有问题）')
            line_diff(local, raw, '本地', '磁盘', 6)
        if not same_served:
            out('  -- 线上返回与磁盘不一致（宿主层注入/改写） --')
            i = first_diff(raw, served)
            out('  首差字节 index=%d' % i)
            out('    磁盘: %r' % raw[max(0, i - 70):i + 70])
            out('    HTTP: %r' % served[max(0, i - 70):i + 70])
            line_diff(raw, served, '磁盘', 'HTTP', 10)
        out('')

    remote.close()
    out('=== 汇总 ===')
    for rel, d, s, delta in summary:
        out('  %-18s 磁盘==本地: %-3s  HTTPS==本地: %-3s  注入增量: %d B' % (
            rel, 'YES' if d else 'NO', 'YES' if s else 'NO', delta))
    ok = all(d and s for _, d, s, _ in summary)
    out('RESULT: %s' % ('ALL PASS' if ok else 'HAS DIFF'))
    with open(LOG, 'w', encoding='utf-8') as f:
        f.write('\n'.join(_lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
