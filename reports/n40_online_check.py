# -*- coding: utf-8 -*-
"""N40 线上验收：dist/sh + dist/henan 新产物与目录页元数据校正的上线比对。

背景：N39 用 shared/build.py 重打包了 dist/sh、dist/henan（两者都停在 2026-12-19，
      落后 8 个轮次），但当轮授权是「提交+推送，不部署」⇒ 线上仍是旧版：
      实测线上 sh/index.html 无 `--txt2:#b6c8d6`、无 `railBtn`、无 `mapNote`。
      N40 若获授权部署，本脚本做上线后验收：
        1) 线上文件与本地产物逐字节一致（剥掉宿主层注入：Jetpack EditURI link +
           Cloudflare Web Analytics beacon；这两段是 WordPress/Cloudflare 注入的，
           非本地产物差异，与 reports/online_cn_check.py 同口径）
        2) 线上关键标记确实生效（N38/N37/N36/N26 各代改动的可观测信号）
        3) 线上目录页卡片显示真实数字（7,809 景点 / 390 城市 / 35 MB），不再是 0 景点 / 0 城市 / 1 MB

用法：py -3 -X utf8 reports/n40_online_check.py
退出码：0 = 全过；1 = 有 FAIL。
"""
import hashlib
import re
import sys
import time
import urllib.request

BASE = 'https://www.aiec.fun/tripmap/'
CB = '20261226n40'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0 Safari/537.36')

# (线上相对路径, 本地路径)
FILES = [
    ('index.html', r'dist\index.html'),
    ('regions.json', r'dist\regions.json'),
    ('sh/index.html', r'dist\sh\index.html'),
    ('henan/index.html', r'dist\henan\index.html'),
]

INJ_EDITURI = re.compile(
    rb'<link rel="EditURI" type="application/rsd\+xml" title="RSD" href="[^"]*jetpack-rpc\?rsd" />')
INJ_CF = re.compile(
    rb'<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"]*"[^>]*></script>\n?')

PASS = 0
FAIL = 0


def chk(cid, ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(("PASS " if ok else "FAIL ") + cid + " | " + msg, flush=True)


def get(url, tries=4, timeout=180):
    last = None
    for k in range(tries):
        try:
            rq = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Encoding': 'identity'})
            r = urllib.request.urlopen(rq, timeout=timeout)
            return r.read(), dict(r.headers)
        except Exception as e:  # noqa: BLE001
            last = e
            print('  retry %d/%d %s: %r' % (k + 1, tries, url, e), flush=True)
            time.sleep(2 + 2 * k)
    raise last


def strip_host_injections(b):
    inj = []
    for name, rx in (('jetpack-edituri', INJ_EDITURI), ('cloudflare-beacon', INJ_CF)):
        m = rx.search(b)
        if m:
            inj.append((name, len(m.group(0))))
            b = rx.sub(b'', b, count=1)
    return b, inj


def main():
    online = {}
    for name, local in FILES:
        b, h = get(BASE + name + '?cb=' + CB)
        loc = open(local, 'rb').read()
        if name.endswith('.html'):
            b_cmp, inj = strip_host_injections(b)
        else:
            b_cmp, inj = b, []
        ok = (b_cmp == loc)
        chk('O1 线上 %s 与本地一致' % name, ok,
            'online %d B sha %s / local %d B sha %s | 宿主注入 %s' % (
                len(b), hashlib.sha256(b).hexdigest()[:16],
                len(loc), hashlib.sha256(loc).hexdigest()[:16],
                inj if inj else '无'))
        online[name] = b_cmp

    # 线上旧省产物的新版标记（部署前这些标记在线上是不存在的）
    for name, cid in (('sh/index.html', 'sh'), ('henan/index.html', 'henan')):
        t = online[name].decode('utf-8', 'replace')
        marks = {
            '--txt2 档位(N38)': '--txt2:#b6c8d6' in t,
            '顶栏铁路开关(N36)': 'id="railBtn"' in t,
            '合规声明(N26)': 'id="mapNote"' in t and '地图示意图' in t,
            '铁路斑马纹(N36)': 'repeating-linear-gradient' in t,
            '手绘降饱和锁定色(N37)': '#5c4838' in t and '#6e5346' in t,
            '省级隐藏路名(N36)': 'roadLabelsHiddenInProvinceView' in t,
            '图标并入标签(N34/N35)': 'iconAnchor' in t and 'hascr' in t,
        }
        bad = [k for k, v in marks.items() if not v]
        chk('O2 线上 %s 新版标记齐全' % cid, not bad,
            '缺失=%s' % (bad if bad else '无') + ' | %d/%d 项命中' % (
                len(marks) - len(bad), len(marks)))

    # 线上目录页卡片数字
    idx = online['index.html'].decode('utf-8', 'replace')
    # 卡片脚注形如 <span>2026-12-26 · 35 MB</span>：体积前是间隔号+空格，不是 '>'
    # （N40 初版门禁误写成 '>35 MB<' 而误报 FAIL，页面本身是对的）
    ok_card = ('<b>7,809</b> 景点' in idx and '<b>390</b> 城市' in idx and '35 MB<' in idx)
    chk('O3 线上目录页 cn 卡片显示真实数字', ok_card,
        '含 7,809 景点=%s 390 城市=%s 35 MB=%s | 旧值 0 景点=%s' % (
            '<b>7,809</b> 景点' in idx, '<b>390</b> 城市' in idx, '35 MB<' in idx,
            '<b>0</b> 景点' in idx))
    chk('O4 线上目录页不再显示「0 景点 / 0 城市 / 1 MB」', '<b>0</b> 景点' not in idx,
        '旧值残留=%s' % ('<b>0</b> 景点' in idx))
    chk('O5 线上目录页更新时间已刷新', '更新 2026-12-26' in idx,
        'generated 日期出现=%s' % ('更新 2026-12-26' in idx))

    print('TOTAL=%d PASS=%d FAIL=%d' % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
