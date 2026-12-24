# APP 重打包：同步 dist/cn -> app/dist/cn，重建绿色版 zip（结构与旧包一致）
# 用法：py -3 -X utf8 reports\pack_app.py
# 结构约定（docs/naming-convention.md:82）：zip 根 = tripmap.exe + README.txt + dist/cn/**（无目录条目）
import hashlib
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
