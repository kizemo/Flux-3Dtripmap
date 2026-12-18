# -*- coding: utf-8 -*-
"""r91 线上回读：拉 https://www.aiec.fun/tripmap/ 与本地 SH_tripmap.html 比对 sha256 + 本轮新标记。

2026-12-18 加固（上一轮教训）：线上文件 28 MB，CF 刚 purge 之后要回源，
原来的 `urlopen(timeout=120)` + 一次性 `r.read()` 会超时炸掉 ⇒ 线上回读没有结论
（handoff §7.6 里当时只能写 online_sha_match=?）。
现在改为：分块流式读取 + 单请求 300s 超时 + 整体重试 3 次（退避 15s），并给出明确退出码：
    0 = 回读成功且 sha 一致
    1 = 回读成功但 sha 不一致
    2 = 回读失败（网络/超时/中断）
"""
import hashlib
import io
import os
import sys
import time
import urllib.request

ROOT = r'G:\SH_tripmap'
LOCAL = os.path.join(ROOT, 'SH_tripmap.html')
TMP = os.path.join(ROOT, 'build', '_tmp_online_r91.html')
URL = 'https://www.aiec.fun/tripmap/'
TIMEOUT = 300
RETRIES = 3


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
    s = b.decode('utf-8', 'replace')

    print('local  bytes =', len(lb))
    print('online bytes =', len(b))
    print('local  sha256 =', lsha)
    print('online sha256 =', osha)
    print('SHA MATCH =', lsha == osha)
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
    return 0 if lsha == osha else 1


if __name__ == '__main__':
    sys.exit(main())
