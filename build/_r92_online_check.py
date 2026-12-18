# -*- coding: utf-8 -*-
"""r92 线上回读：拉 https://www.aiec.fun/tripmap/ 与本地 SH_tripmap.html 比对 sha256 + r92 新标记。

沿用 r91 的做法（build/_r91_online_check.py）：
  · 分块流式读取 + 300s 超时 + 重试 3 次（28 MB 线上文件，一次性 read 会超时）
  · 剔除服务器注入（Jetpack EditURI link + Cloudflare beacon）后再比 sha256
  · 退出码：0 = 回读成功且剔除注入后与本地字节一致；1 = 不一致；2 = 回读失败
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
TMP = os.path.join(ROOT, 'build', '_tmp_online_r92.html')
URL = 'https://www.aiec.fun/tripmap/'
TIMEOUT = 300
RETRIES = 3

INJECTIONS = [
    ('Jetpack RSD link', rb'<link rel="EditURI"[^>]*/>'),
    ('Cloudflare beacon', rb'<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"]*"[^>]*></script>\r?\n?'),
]


def fetch():
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(URL, headers={
                'User-Agent': 'Mozilla/5.0 r92-check', 'Cache-Control': 'no-cache'})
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
    hits = {}
    out = b
    for name, pat in INJECTIONS:
        out, n = re.subn(pat, b'', out)
        hits[name] = n
    return out, hits


def main():
    try:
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

    s = b.decode('utf-8', 'replace')
    print('--- r92 需求1 标记（景区重复去重）---')
    print('dedupeLabels 定义/调用 =', s.count('dedupeLabels'))
    print('DUP_M_NEAR 常量        =', s.count('DUP_M_NEAR'))
    print('dupStats               =', s.count('dupStats'))
    print('--- r92 需求2 标记（山系标签悬停置顶）---')
    print('r92 注释出现           =', s.count('r92'))
    print('.lbl.peakname:hover    =', s.count('.lbl.peakname:hover'))
    print('.lbl.peakname.pkhover  =', s.count('.lbl.peakname.pkhover'))
    print('initPeakHoverFallback  =', s.count('initPeakHoverFallback'))
    print('elementsFromPoint      =', s.count('elementsFromPoint'))
    print('pointer-events:auto    =', s.count('pointer-events:auto'))
    print('peakname pointerdown 转发 =', s.count("onCanvasPointerDown(e);"))
    print('--- 繁简统一标记（繁体残留应为 0）---')
    for t in ['方塔園', '南禪寺', '東林書院', '環球動漫嬉戲谷', '下菰城遺址',
              '桃花島', '揚州博物館', '陽山碑材', '龍游石窟', '祇园禅寺']:
        print('  %s = %d' % (t, s.count(t)))
    print('--- 数据量标记 ---')
    print('window.__SPOTS 出现 =', s.count('window.__SPOTS'))
    return 0 if match else 1


if __name__ == '__main__':
    sys.exit(main())
