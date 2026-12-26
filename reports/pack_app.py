# APP 重打包：同步 dist/cn -> app/dist/cn，重建绿色版 zip（结构与旧包一致）
# 用法：py -3 -X utf8 reports\pack_app.py
# 结构约定（docs/naming-convention.md:82）：zip 根 = tripmap.exe + README.txt + dist/cn/**（无目录条目）
# N44：写入 APP 副本时剥离「← 目录」锚点（APP 虚拟主机根 = <exe>\dist\cn，包内没有目录页；
#      壳里 ../index.html 在 http://tripmap.local/index.html 下会解析回地图页自身；源 dist/cn 原样保留）
import hashlib
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(r'F:\soft\00selfmade\Flux_3Dtripmap')
APP = ROOT / 'app'
SRC = ROOT / 'dist' / 'cn'
DST = APP / 'dist' / 'cn'
ZIP = APP / 'Flux-3Dtripmap-Portable-1.0.0.0.zip'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


# 1) 镜像同步（删多余 + 覆盖变化）
DST.mkdir(parents=True, exist_ok=True)
src_files = {p.relative_to(SRC) for p in SRC.rglob('*') if p.is_file()}
dst_files = {p.relative_to(DST) for p in DST.rglob('*') if p.is_file()}
removed = sorted(dst_files - src_files)
for rel in removed:
    (DST / rel).unlink()
copied = 0
for rel in sorted(src_files):
    a, b = SRC / rel, DST / rel
    b.parent.mkdir(parents=True, exist_ok=True)
    if (not b.exists()) or a.stat().st_size != b.stat().st_size or sha(a) != sha(b):
        shutil.copy2(a, b)
        copied += 1
print('同步：源 %d 文件，覆盖 %d，删除多余 %d' % (len(src_files), copied, len(removed)))

# 2) 一致性校验
bad = [str(rel) for rel in sorted(src_files) if sha(SRC / rel) != sha(DST / rel)]
assert not bad, '同步后仍有不一致文件：%s' % bad[:5]
print('sha256 全量一致：%d 文件；index.html %d B' % (len(src_files), (DST / 'index.html').stat().st_size))

# 2b) N44：APP 副本剥离包内不可达的「← 目录」锚点（字节级，逐次运行幂等）
ANCHOR_RE = re.compile(rb'<a\b[^>]*\bid="toCatalog"[^>]*>[^<]*</a>')
raw = (SRC / 'index.html').read_bytes()
hits = ANCHOR_RE.findall(raw)
assert len(hits) == 1, '源 index.html 应恰好有 1 个 #toCatalog 锚点，实得 %d' % len(hits)
assert '目录'.encode('utf-8') in hits[0], '锚点文案不含「目录」'
app_html = ANCHOR_RE.sub(b'', raw)
assert len(app_html) == len(raw) - len(hits[0])
assert b'toCatalog' not in app_html, 'APP 副本仍残留 toCatalog 字样'
(DST / 'index.html').write_bytes(app_html)
print('N44 APP 适配：剥离 #toCatalog 锚点 %d B；APP index.html %d B（源 %d B）' % (
    len(hits[0]), len(app_html), len(raw)))

# 3) 重建 zip（沿用旧包压缩方式与条目顺序）
method = zipfile.ZIP_DEFLATED
if ZIP.exists():
    with zipfile.ZipFile(ZIP) as z:
        infos = z.infolist()
        if infos:
            method = infos[0].compress_type
        print('旧包：%d 条目，compress_type=%d' % (len(infos), method))

entries = [APP / 'tripmap.exe', APP / 'README.txt'] + [DST / rel for rel in sorted(src_files)]
tmp = ZIP.with_suffix('.zip.tmp')
with zipfile.ZipFile(tmp, 'w', method) as z:
    for p in entries:
        arc = 'dist/cn/' + str(p.relative_to(DST)).replace('\\', '/') if p.parent != APP else p.name
        z.write(p, arc)
tmp.replace(ZIP)

with zipfile.ZipFile(ZIP) as z:
    names = z.namelist()
    assert z.testzip() is None, 'zip 有坏块'
    print('新包：%d 条目，%d B；testzip OK' % (len(names), ZIP.stat().st_size))
    print('  前 3 条目：', names[:3])
    print('  zip 内 index.html sha256:', hashlib.sha256(z.read('dist/cn/index.html')).hexdigest()[:16])
print('PACK OK')
