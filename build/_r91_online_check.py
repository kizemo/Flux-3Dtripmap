# -*- coding: utf-8 -*-
"""r91 线上回读：拉 https://www.aiec.fun/tripmap/ 与本地 SH_tripmap.html 比对 sha256 + 本轮新标记。

2026-12-18 加固（上一轮教训）：线上文件 28 MB，CF 刚 purge 之后要回源，
原来的 `urlopen(timeout=120)` + 一次性 `r.read()` 会超时炸掉 ⇒ 线上回读没有结论
（handoff §7.6 里当时只能写 online_sha_match=?）。
现在改为：分块流式读取 + 单请求 300s 超时 + 整体重试 3 次（退避 15s），并给出明确退出码：
    0 = 回读成功且剔除服务器注入后与本地字节一致
    1 = 回读成功但仍不一致（部署不一致）
    2 = 回读失败（网络/超时/中断）

服务器注入（r90 起就存在，不是版本不一致）：
    1) WordPress / Jetpack 在 <head> 注入 <link rel="EditURI" ... />（r90 差 105 B）
    2) Cloudflare 在 </body> 前注入 beacon.min.js 脚本（本轮首次出现，r91 差 472 B）
⇒ 字节级 sha 必须**剔除这两处注入后再比**，否则永远对不上。
"""
import hashlib
import io
import os
import re
import sys
import time
import urllib.request

ROOT = r'G:\SH_tripmap'
LOCAL = os.path.join(ROOT, 'SH_tripmap.html')
TMP = os.path.join(ROOT, 'build', '_tmp_online_r91.html')
URL = 'https://www.aiec.fun/tripmap/'
TIMEOUT = 300
RETRIES = 3

# 服务器侧注入（与本地内容无关）
INJECTIONS = [
    ('Jetpack RSD link', rb'<link rel="EditURI"[^>]*/>'),
    # beacon 脚本后面还跟一个换行（服务器插入时自带），要连 \n 一起吃掉，否则差 1 B
    ('Cloudflare beacon', rb'<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"]*"[^>]*></script>\r?\n?'),
]


def fetch():
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(URL, headers={
                'User-Agent': 'Mozilla/5.0 r91-check', 'Cache-Control': 'no-cache'})
            h = hashlib.sha256()
            chunks = []
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                while True:
                    c = r.read(1 << 20)
                    if not c:
                        break
                    h.update(c)
                    chunks.append(c)
            return b''.join(chunks), h.hexdigest()
        except Exception as e:  # noqa: BLE001
            last = e
            print('  attempt %d/%d failed: %s %s' % (attempt, RETRIES, type(e).__name__, str(e)[:160]), flush=True)
            time.sleep(15)
    raise last


def strip_injections(b):
    """剔除服务器注入，返回 (剔除后字节, 各注入命中条数)"""
    hits = {}
    out = b
    for name, pat in INJECTIONS:
        out, n = re.subn(pat, b'', out)
        hits[name] = n
    return out, hits


def first_diff(a, b):
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    if i >= n:
        return i, 'one is a strict prefix of the other'
    return i, 'byte mismatch'


def main():
    try:
        if os.environ.get('R91_REUSE_TMP') == '1' and os.path.exists(TMP):
            with io.open(TMP, 'rb') as f:
                b = f.read()
            osha = hashlib.sha256(b).hexdigest()
            print('(复用已下载的线上快照 %s)' % TMP)
        else:
            b, osha = fetch()
    except Exception as e:  # noqa: BLE001
        print('ONLINE_FETCH_FAILED =', type(e).__name__, str(e)[:200])
        return 2

    with io.open(TMP, 'wb') as f:
        f.write(b)

    with io.open(LOCAL, 'rb') as f:
        lb = f.read()
    lsha = hashlib.sha256(lb).hexdigest()

    stripped, hits = strip_injections(b)
    ssha = hashlib.sha256(stripped).hexdigest()
    match = (ssha == lsha)

    print('local  bytes =', len(lb))
    print('online bytes =', len(b), '(delta = %+d)' % (len(b) - len(lb)))
    print('local  sha256 =', lsha)
    print('online sha256 =', osha)
    print('RAW SHA MATCH =', lsha == osha, ' <-- 原始字节比，含服务器注入，预期 False')
    print('--- 服务器注入剔除 ---')
    for k, v in hits.items():
        print('%-18s 命中 = %d' % (k, v))
    print('stripped bytes =', len(stripped))
    print('stripped sha256 =', ssha)
    print('MATCH_LOCAL (剔除注入后) =', match)
    if not match:
        off, why = first_diff(lb, stripped)
        print('first diff offset =', off, '|', why)
        lo = max(0, off - 200)
        print('--- LOCAL  ---', lb[lo:off + 300].decode('utf-8', 'replace'))
        print('--- STRIPPED ---', stripped[lo:off + 300].decode('utf-8', 'replace'))

    s = b.decode('utf-8', 'replace')
    print('--- r91 新标记（线上出现次数）---')
    print('lvchk 勾选框类      =', s.count('lvchk'))
    print('lyPeakName 山名开关 =', s.count('lyPeakName'))
    print('peakNameOn 状态位   =', s.count('peakNameOn'))
    print('peakname 样式类     =', s.count('lbl peakname'))
    # 注意：build/app.css 里的字面量是**无空格**形式（rgba(6,26,14,.92)），
    # 浏览器 getComputedStyle 才补空格成 'rgba(6, 26, 14, 0.92)'。这里必须按源码形式匹配。
    print('山名底色 rgba(6,26,14   =', s.count('rgba(6,26,14'))
    print('水系底色 rgba(16,104,152=', s.count('rgba(16,104,152'))
    print('河道底色 rgba(12,74,130 =', s.count('rgba(12,74,130'))
    print('--- 数据量标记 ---')
    print('window.__SPOTS 出现 =', s.count('window.__SPOTS'))
    print('敕木山 / 怀玉山 / 圣井山 =', s.count('敕木山'), s.count('怀玉山'), s.count('圣井山'))
    print('--- r91d 指针事件修复标记 ---')
    print('r91d 注释出现        =', s.count('r91d'))
    print('装饰标签 pointer-events:none =', s.count('.lbl.peakname,.lbl.peak,.lbl.watername,.lbl.edge'))
    return 0 if match else 1


if __name__ == '__main__':
    sys.exit(main())
