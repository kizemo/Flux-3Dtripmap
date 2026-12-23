# -*- coding: utf-8 -*-
"""线上 / 本地产物逐文件比对（N18–N21：14 文件 = index.html + 13 个 data 分片）。

index.html 说明：线上由 WordPress(Jetpack) 在 <head> 后注入 EditURI link、由 Cloudflare
Web Analytics 在 </body> 前注入 beacon 脚本（仅浏览器 UA），属宿主层注入，非本地产物差异。
比对前先剥离这两段已知注入再做逐字节比较，并打印注入片段供留档。
"""
import urllib.request, hashlib, re, sys, time

BASE = 'https://www.aiec.fun/tripmap/cn/'
CB = '20261222n21'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'

FILES = [
    ('index.html', r'dist\cn\index.html'),
    ('data/base.js', r'dist\cn\data\base.js'),
    ('data/elev.js', r'dist\cn\data\elev.js'),
    ('data/region.js', r'dist\cn\data\region.js'),
    ('data/spots.js', r'dist\cn\data\spots.js'),
    ('data/roads.js', r'dist\cn\data\roads.js'),
    ('data/roads_low.js', r'dist\cn\data\roads_low.js'),
    ('data/roads_hkmo.js', r'dist\cn\data\roads_hkmo.js'),
    ('data/rail.js', r'dist\cn\data\rail.js'),
    ('data/trails.js', r'dist\cn\data\trails.js'),
    ('data/roadlabels.js', r'dist\cn\data\roadlabels.js'),
    ('data/railabels.js', r'dist\cn\data\railabels.js'),
    ('data/ranges.js', r'dist\cn\data\ranges.js'),
    ('data/waterlabels.js', r'dist\cn\data\waterlabels.js'),
    ('data/extra.js', r'dist\cn\data\extra.js'),
    ('data/places.js', r'dist\cn\data\places.js'),
]

INJ_EDITURI = re.compile(rb'<link rel="EditURI" type="application/rsd\+xml" title="RSD" href="[^"]*jetpack-rpc\?rsd" />')
# Cloudflare 在 </body> 前插入 beacon 脚本，并额外追加一个 \n（原为 \r\n</body>，线上变 \r\n\n</body>）
INJ_CF = re.compile(rb'<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"]*"[^>]*></script>\n?')


def get(url, tries=4, timeout=120):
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
            inj.append((name, len(m.group(0)), m.group(0)[:120].decode('utf-8', 'replace')))
            b = rx.sub(b'', b, count=1)
    return b, inj


same = 0
raw_same = 0
for name, local in FILES:
    b, h = get(BASE + name + '?cb=' + CB)
    loc = open(local, 'rb').read()
    inj = []
    if name == 'index.html':
        b_cmp, inj = strip_host_injections(b)
        print('index.html raw online %d / local %d (delta %+d)' % (len(b), len(loc), len(b) - len(loc)), flush=True)
        for n, ln, frag in inj:
            print('  host-injection: %s %d B  %s...' % (n, ln, frag), flush=True)
    else:
        b_cmp = b
    ok = (b_cmp == loc)
    same += 1 if ok else 0
    raw_same += 1 if (b == loc) else 0
    print('%-20s online %9d %s  local %9d %s  same %s  cc %s  cf-cache %s' % (
        name, len(b), hashlib.sha256(b).hexdigest()[:16], len(loc), hashlib.sha256(loc).hexdigest()[:16],
        ok, h.get('Cache-Control'), h.get('Cf-Cache-Status')), flush=True)

print('SAME %d/%d (raw byte-identical %d/%d)' % (same, len(FILES), raw_same, len(FILES)))

# 壳内标记 / 懒加载 URL 复核（剥注入后的 index.html）
b, _ = get(BASE + 'index.html?cb=' + CB)
b, _ = strip_host_injections(b)
print('script srcs:', [x.decode() for x in re.findall(rb'src="([^"]+)"', b)])
print('N21 shell markers:', '全国地图界面'.encode() in b, b'__TRAILS_URL' in b, b'__ROADS_HKMO_URL' in b,
      b'__HKMO_RANKINGS' in b, b'__TRAILS_META' in b, b'id="viewSH"' in b)
print('lazy urls:', [x.decode() for x in re.findall(rb"window\.__(?:ROADS|ROADS_LOW|RAIL|ROADS_HKMO|TRAILS)_URL='([^']+)'", b)])

sys.exit(0 if same == len(FILES) else 1)
