# r92：把 data/spots.json 里 10 条含繁体字的 name 统一成简体（文本级替换，不重排 JSON）
# 依据：build/_r92_t2s_diag.py（Windows LCMapStringEx 扫描，10 条命中）
import os

ROOT = r'G:\SH_tripmap'
p = os.path.join(ROOT, 'data', 'spots.json')
raw = open(p, encoding='utf-8', newline='').read()

PAIRS = [
    ('方塔園', '方塔园'),
    ('南禪寺', '南禅寺'),
    ('東林書院', '东林书院'),
    ('環球動漫嬉戲谷', '环球动漫嬉戏谷'),
    ('下菰城遺址', '下菰城遗址'),
    ('桃花島', '桃花岛'),
    ('揚州博物館', '扬州博物馆'),
    ('陽山碑材', '阳山碑材'),
    ('龍游石窟', '龙游石窟'),
    ('祇园禅寺', '只园禅寺'),
]

log = []
changed = 0
for trad, simp in PAIRS:
    pat = '"name": "%s"' % trad
    n = raw.count(pat)
    if n == 0:
        log.append('SKIP(未命中) %s' % pat)
        continue
    raw = raw.replace(pat, '"name": "%s"' % simp)
    changed += n
    log.append('OK %s -> %s  替换 %d 处' % (trad, simp, n))

open(p, 'w', encoding='utf-8', newline='').write(raw)
log.append('共替换 %d 处；文件字节数 %d' % (changed, os.path.getsize(p)))

# 复核：重跑一次，繁体 name 应为 0
raw2 = open(p, encoding='utf-8', newline='').read()
left = [(t, raw2.count('"name": "%s"' % t)) for t, _ in PAIRS]
log.append('复核（仍为繁体的 name 计数，应全 0）: ' + ', '.join('%s=%d' % x for x in left))

out = '\n'.join(log)
open(os.path.join(ROOT, 'build', '_r92_t2s_fix.txt'), 'w', encoding='utf-8').write(out)
print(out)
