# N44 门禁：APP 离线包与当前全国图同步 + 包内「← 目录」不可达锚点剥离
# 用法：py -3 -X utf8 reports\check_n44_app_package.py
# 背景：app/native/tripmap.c 把 http://tripmap.local/ 映射到 <exe>\dist\cn；包内没有目录页，
#       dist/cn/index.html 里的 ../index.html 在 APP 里会解析回地图页自身。
#       reports/pack_app.py 写入 APP 副本时剥离该锚点；源 dist/cn/index.html 原样保留（线上/本地不受影响）。
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'F:\soft\00selfmade\Flux_3Dtripmap')
SRC = ROOT / 'dist' / 'cn'
DST = ROOT / 'app' / 'dist' / 'cn'
ZIP = ROOT / 'app' / 'Flux-3Dtripmap-Portable-1.1.0.0.zip'
ANCHOR_RE = re.compile(rb'<a\b[^>]*\bid="toCatalog"[^>]*>[^<]*</a>')

results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha(p):
    return sha_bytes(p.read_bytes())


src_files = sorted(p.relative_to(SRC) for p in SRC.rglob('*') if p.is_file())
dst_files = sorted(p.relative_to(DST) for p in DST.rglob('*') if p.is_file())

# A1 文件集合一致
check('A1 app/dist/cn 与 dist/cn 文件集合一致', src_files == dst_files,
      '%d vs %d' % (len(src_files), len(dst_files)))

# A2 除 index.html 外逐文件 sha256 一致
mismatch = [str(rel) for rel in src_files
            if rel.name != 'index.html' and sha(SRC / rel) != sha(DST / rel)]
check('A2 除 index.html 外逐文件 sha256 一致', not mismatch,
      'mismatch=%d' % len(mismatch))

src_index = (SRC / 'index.html').read_bytes()
dst_index = (DST / 'index.html').read_bytes()
hits = ANCHOR_RE.findall(src_index)
# A3 源产物恰好 1 个 #toCatalog 锚点且文案含「目录」
check('A3 源 dist/cn/index.html 恰好 1 个 #toCatalog 锚点且文案含「目录」',
      len(hits) == 1 and '目录'.encode('utf-8') in hits[0],
      'hits=%d' % len(hits))

# A4 APP 副本 == 源去掉该锚点后的字节
expect = ANCHOR_RE.sub(b'', src_index, count=1) if len(hits) == 1 else b''
check('A4 APP index.html == 源 index.html 去掉 #toCatalog 锚点（逐字节）',
      len(hits) == 1 and dst_index == expect and len(expect) == len(src_index) - len(hits[0]),
      'src=%d anchor=%d app=%d' % (len(src_index), len(hits[0]) if hits else 0, len(dst_index)))

# A5 APP 副本无 toCatalog 残留，且侧栏标题行结构仍在
has_row = b'<span class="sbt-right">' in dst_index and '<span class="pill">按车程排序</span>'.encode('utf-8') in dst_index
check('A5 APP 副本无 toCatalog 残留且 .sb-title 行（sbt-right + 按车程排序）仍在',
      b'toCatalog' not in dst_index and has_row,
      'toCatalog=%s row=%s' % (b'toCatalog' in dst_index, has_row))

# A6 APP 副本携带当前版本标记（N26 合规 / N36 铁路按钮 / N37,N38 样式 / N34 图标标签 / N43 CSS）
markers = [b'id="mapNote"', '地图示意图'.encode('utf-8'), b'id="railBtn"',
           b'--txt2:#b6c8d6', b'--txt3:#8fa5ba', b'SKETCH_ROAD_STYLE',
           b'iconAnchor', b'hascr', b'.sbt-right{', b'.catlink{']
missing = [m.decode('utf-8', 'replace') for m in markers if m not in dst_index]
check('A6 APP 副本已同步到当前版本（10 个跨轮标记齐全）', not missing, 'missing=%s' % missing)

# A7 zip 结构：存在、无坏块、条目 = tripmap.exe + README.txt + dist/cn/*
try:
    with zipfile.ZipFile(ZIP) as z:
        bad = z.testzip()
        names = z.namelist()
        zip_cn = sorted(n[len('dist/cn/'):] for n in names if n.startswith('dist/cn/'))
        expect_names = {'tripmap.exe', 'README.txt'} | {'dist/cn/' + str(r).replace('\\', '/') for r in dst_files}
        ok7 = (bad is None and len(names) == len(set(names)) and set(names) == expect_names
               and zip_cn == [str(r).replace('\\', '/') for r in dst_files])
        detail7 = 'entries=%d bad=%s zipB=%d' % (len(names), bad, ZIP.stat().st_size)
        zidx = z.read('dist/cn/index.html')
        zall = {n: z.read(n) for n in names if n.startswith('dist/cn/')}
except Exception as e:  # noqa: BLE001
    ok7 = False
    detail7 = repr(e)
    zidx = b''
    zall = {}
check('A7 zip 存在、testzip OK、条目与 app/dist/cn 一一对应', ok7, detail7)

# A8 zip 内 index.html == APP 副本（且不含 toCatalog）
check('A8 zip 内 dist/cn/index.html 与 APP 副本一致且不含 toCatalog',
      zidx == dst_index and b'toCatalog' not in zidx,
      'zip_idx=%d app_idx=%d' % (len(zidx), len(dst_index)))

# A9 zip 内每个 dist/cn/* 成员 sha256 == app/dist/cn 对应文件
bad9 = [n for n, data in zall.items()
        if sha_bytes(data) != sha(DST / n[len('dist/cn/'):])]
check('A9 zip 内 dist/cn/* 成员 sha256 与 app/dist/cn 逐文件一致', not bad9,
      'members=%d mismatch=%d' % (len(zall), len(bad9)))

# A10 体积账：源 - 锚点 = APP 副本
ok10 = bool(hits) and (len(src_index) - len(dst_index) == len(hits[0]))
check('A10 体积差 == 被剥离锚点字节数', ok10,
      'src=%d app=%d delta=%d anchor=%d' % (len(src_index), len(dst_index),
                                             len(src_index) - len(dst_index), len(hits[0]) if hits else 0))

passed = sum(1 for _, ok, _ in results if ok)
print('=== N44 APP PACKAGE CHECK: %d/%d %s ===' % (passed, len(results), 'PASS' if passed == len(results) else 'FAIL'))
sys.exit(0 if passed == len(results) else 1)
