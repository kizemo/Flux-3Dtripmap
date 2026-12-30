# -*- coding: utf-8 -*-
"""N47 round27 线上验收：定位权限指引弹窗已上线 + 三个区域产物与本地产物逐字节一致。

流程：
  1) 清 Cloudflare 边缘缓存（凭据从站点既有脚本运行时读取，不硬编码、不打印、不落盘本仓库）
  2) 抓线上 /tripmap/{index.html,regions.json,cn/index.html,sh/index.html,henan/index.html}
     剥掉宿主层注入（Jetpack EditURI link + Cloudflare Web Analytics beacon）后与
     dist/ 本地产物逐字节比对（口径同 reports/n41_online_check.py）
  3) 断言 cn/index.html 内含本轮 round27 定位指引的关键标记

用法：py -3 -X utf8 reports/_n47_r27_online_check.py
退出码：0 = 全过；1 = 有 FAIL。
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request

BASE = 'https://www.aiec.fun/tripmap/'
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(PROJECT_ROOT, 'dist')
CB = '20261230n47r27'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0 Safari/537.36')

# Cloudflare 凭据来源：站点既有的一次性脚本，只在运行时读取，不落盘到本仓库
PURGE_SRC = r"E:\办公文件\L1网站\.claude\purge_all.py"
PURGE_URLS = [
    'https://www.aiec.fun/tripmap/',
    'https://www.aiec.fun/tripmap/index.html',
    'https://www.aiec.fun/tripmap/regions.json',
    'https://www.aiec.fun/tripmap/cn/',
    'https://www.aiec.fun/tripmap/cn/index.html',
    'https://www.aiec.fun/tripmap/sh/index.html',
    'https://www.aiec.fun/tripmap/henan/index.html',
]

INJ_EDITURI = re.compile(
    rb'<link rel="EditURI" type="application/rsd\+xml" title="RSD" href="[^"]*jetpack-rpc\?rsd" />')
INJ_CF = re.compile(
    rb'<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"]*".*?</script>\r?\n?',
    re.DOTALL)

# (线上相对路径, 本地相对 dist 的路径)
FILES = [
    ('index.html', 'index.html'),
    ('regions.json', 'regions.json'),
    ('cn/index.html', r'cn\index.html'),
    ('sh/index.html', r'sh\index.html'),
    ('henan/index.html', r'henan\index.html'),
]

PASS = 0
FAIL = 0


def chk(cid, ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(('PASS ' if ok else 'FAIL ') + cid + ' | ' + str(msg), flush=True)


def get(url, tries=4, timeout=300):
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


def purge_cf():
    """清 Cloudflare 边缘缓存；失败不致命（后面仍用 cb 参数绕过缓存做比对）。"""
    try:
        txt = open(PURGE_SRC, encoding='utf-8', errors='ignore').read()
        key = re.search(r"CF_API_KEY\s*=\s*['\"]([^'\"]+)", txt).group(1)
        zone = re.search(r"CF_ZONE_ID\s*=\s*['\"]([^'\"]+)", txt).group(1)
        email = re.search(r"CF_EMAIL\s*=\s*['\"]([^'\"]+)", txt).group(1)
    except Exception as e:  # noqa: BLE001
        print('PURGE_SKIPPED 凭据读取失败: %s %s' % (type(e).__name__, str(e)[:160]), flush=True)
        return False
    body = json.dumps({'files': PURGE_URLS}).encode()
    req = urllib.request.Request(
        'https://api.cloudflare.com/client/v4/zones/%s/purge_cache' % zone,
        data=body,
        headers={'X-Auth-Key': key, 'X-Auth-Email': email, 'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            out = json.loads(r.read().decode('utf-8'))
        print('PURGE_SUCCESS=%s ERRORS=%s' % (out.get('success'), out.get('errors')), flush=True)
        return bool(out.get('success'))
    except Exception as e:  # noqa: BLE001
        print('PURGE_FAILED=%s %s' % (type(e).__name__, str(e)[:200]), flush=True)
        return False


FAKE_EDITURI = (b'<link rel="EditURI" type="application/rsd+xml" title="RSD" '
                b'href="https://public-api.wordpress.com/jetpack-rpc?rsd" />')
FAKE_CF = (b'<script type="module" '
           b'src="https://static.cloudflareinsights.com/beacon.min.js/vce7018" '
           b'integrity="sha512-UKNk8GbxkABxKcX" '
           b'data-cf-beacon=\'{"version":"2024.11.0","token":"vce7018"}\' '
           b'crossorigin="anonymous"></script>\r\n')


def selftest():
    """自测：往本地产物里注入模拟的宿主注入，剥离后必须与原文件逐字节相等。

    目的：线上比对若因剥离正则失效而误判「线上与本地不一致」，会浪费一整轮。
    """
    orig = open(os.path.join(DIST, 'cn', 'index.html'), 'rb').read()
    fake = orig.replace(b'</head>', FAKE_EDITURI + b'</head>', 1)
    fake = fake.replace(b'</body>', FAKE_CF + b'</body>', 1)
    out, inj = strip_host_injections(fake)
    ok = (out == orig) and len(inj) == 2
    print(('PASS ' if ok else 'FAIL ') + 'S1 自测：模拟宿主注入可被完整剥离'
          + ' | 剥离到 %s | 还原后与原文一致=%s' % (inj, out == orig), flush=True)
    return ok


def main():
    print('--- 阶段 0：剥离正则自测 ---', flush=True)
    if not selftest():
        print('ABORT: 宿主注入剥离正则自测未通过，不做线上比对', flush=True)
        return 9
    print('--- 阶段 1：清 Cloudflare 边缘缓存 ---', flush=True)
    purge_cf()

    print('--- 阶段 2：抓线上产物并与本地产物比对 ---', flush=True)
    cn_txt = ''
    for idx, (rel, local_rel) in enumerate(FILES):
        url = BASE + rel + '?cb=' + CB
        b, _h = get(url)
        loc_path = os.path.join(DIST, local_rel)
        loc = open(loc_path, 'rb').read()
        if rel.endswith('.html'):
            b_cmp, inj = strip_host_injections(b)
        else:
            b_cmp, inj = b, []
        ok = (b_cmp == loc)
        chk('O%d 线上 %s 与本地一致' % (idx + 1, rel), ok,
            'online %d B sha %s / local %d B sha %s | 宿主注入 %s' % (
                len(b), hashlib.sha256(b).hexdigest()[:16],
                len(loc), hashlib.sha256(loc).hexdigest()[:16],
                inj if inj else '无'))
        if rel == 'cn/index.html':
            cn_txt = b_cmp.decode('utf-8', 'replace')

    print('--- 阶段 3：断言 round27 定位指引关键标记已上线 ---', flush=True)
    marks = [
        ('O6', 'GEO_TITLE_DENIED', 'GEO_TITLE_DENIED' in cn_txt),
        ('O7', 'geoPermDlg', 'geoPermDlg' in cn_txt),
        ('O8', '定位权限被拒绝 · 点此查看如何开启定位权限',
         '定位权限被拒绝 · 点此查看如何开启定位权限' in cn_txt),
        ('O9', 'geoPermSteps', 'geoPermSteps' in cn_txt),
        ('O10', 'geoPermSys（系统定位设置出口）', 'geoPermSys' in cn_txt),
        ('O11', 'geoOriginKind（来源分情形判定）', 'geoOriginKind' in cn_txt),
        ('O12', 'geoPermState（Permissions API 状态）', 'geoPermState' in cn_txt),
        ('O13', 'http://127.0.0.1:8765（本地服务地址）', 'http://127.0.0.1:8765' in cn_txt),
        ('O14', 'serve_local（本地起服务说明）', 'serve_local' in cn_txt),
    ]
    for cid, name, ok in marks:
        chk('%s 线上 cn 含 %s' % (cid, name), ok, '出现=%s' % ok)

    print('TOTAL=%d PASS=%d FAIL=%d' % (PASS + FAIL, PASS, FAIL), flush=True)
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
