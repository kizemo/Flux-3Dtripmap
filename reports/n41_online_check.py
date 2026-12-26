# -*- coding: utf-8 -*-
"""N41 线上验收：新版目录页（省视图深链 + 真实数字 + henan 已上线）的上线比对。

背景：N41 把目录页 32 张「暂未收录」死卡片改成**全国图区域深链**
      （./cn/index.html#/region=<code>），卡片数字改为按视图 filter.provinces 现场统计，
      henan 状态从「ready（待上线）」改为「online（已上线）」。部署后本脚本验收：
        1) 线上 index.html / regions.json 与本地产物逐字节一致
           （剥掉宿主层注入：Jetpack EditURI link + Cloudflare Web Analytics beacon，
            与 reports/n40_online_check.py 同口径）
        2) 线上目录页确实是新模型：35 张卡片、32 个省视图深链、无「暂未收录」
        3) 线上 henan 卡片显示「已上线」（不再是「待上线」）
        4) 线上数字自洽：cn 7,809 景点 / 390 城市 / 首屏 12.1 MB / 整包 35 MB
        5) 线上全国图入口可达（cn/index.html 200），且深链所依赖的 hash 解析入口存在

用法：py -3 -X utf8 reports/n41_online_check.py
退出码：0 = 全过；1 = 有 FAIL。
"""
import hashlib
import json
import re
import sys
import time
import urllib.request

BASE = 'https://www.aiec.fun/tripmap/'
CB = '20261226n41'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0 Safari/537.36')

FILES = [
    ('index.html', r'dist\index.html'),
    ('regions.json', r'dist\regions.json'),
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
    print(('PASS ' if ok else 'FAIL ') + cid + ' | ' + str(msg), flush=True)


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
        b, _h = get(BASE + name + '?cb=' + CB)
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

    idx = online['index.html'].decode('utf-8', 'replace')

    # 线上目录页必须已经是新模型
    chk('O2 线上目录页卡片数 = 35', idx.count('class="card ') == 35, idx.count('class="card '))
    chk('O3 线上目录页分组数 = 8', idx.count('class="grp"') == 8, idx.count('class="grp"'))
    deep = re.findall(r'\./cn/index\.html#/region=([a-z]+)', idx)
    deep_set = sorted(set(deep))
    chk('O4 线上目录页含 34 个全国图深链（32 省视图 + sh/henan 次级链接）', len(deep_set) == 34, '深链去重=%d 个' % len(deep_set))
    chk('O5 线上目录页无「暂未收录」死卡片', '暂未收录' not in idx,
        '出现次数=%d' % idx.count('暂未收录'))
    chk('O6 线上目录页不再写「单文件」', '单文件' not in idx, '出现次数=%d' % idx.count('单文件'))
    chk('O7 线上目录页 henan 卡片为「已上线」', '已上线' in idx and '待上线' not in idx,
        '已上线=%s 待上线=%s' % ('已上线' in idx, '待上线' in idx))
    chk('O8 线上目录页有「全国图内可看」徽标', idx.count('全国图内可看') >= 32,
        '出现次数=%d' % idx.count('全国图内可看'))
    chk('O9 线上目录页 cn 卡片数字与体积口径正确',
        '<b>7,809</b> 景点' in idx and '<b>390</b> 城市' in idx
        and '首屏 12.1 MB' in idx and '整包 35 MB' in idx,
        '7,809=%s 390=%s 首屏12.1=%s 整包35=%s' % (
            '<b>7,809</b> 景点' in idx, '<b>390</b> 城市' in idx,
            '首屏 12.1 MB' in idx, '整包 35 MB' in idx))

    # 线上 regions.json 与本地一致 ⇒ 卡片数字口径随产物同步
    rj = json.loads(online['regions.json'].decode('utf-8'))
    codes = [r['code'] for g in rj['groups'] for r in g['regions']]
    chk('O10 线上 regions.json 含 35 个区域', len(codes) == 35, 'regions=%d' % len(codes))
    missing = [c for c in deep_set if c not in codes]
    chk('O11 线上深链代码在 regions.json 中都有对应区域', not missing,
        '缺失=%s' % (missing if missing else '无'))

    # 全国图入口可达 + 深链所需的 hash 解析入口存在
    cn, _ = get(BASE + 'cn/index.html?cb=' + CB)
    cn_t = cn.decode('utf-8', 'replace')
    chk('O12 线上全国图 cn/index.html 可访问', len(cn) > 100000, '%d B' % len(cn))
    chk('O13 线上全国图支持 #/region= 深链', '#/region=' in cn_t,
        '入口标记出现=%s' % ('#/region=' in cn_t))

    print('TOTAL=%d PASS=%d FAIL=%d' % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
