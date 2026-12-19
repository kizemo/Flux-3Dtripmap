# -*- coding: utf-8 -*-
"""汇总 verify/report.json，输出精简结论。"""
import json, os, collections

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'verify')
rep = json.load(open(os.path.join(OUT, 'report.json'), encoding='utf-8'))
st = rep['stations']
ok = lambda f: sum(1 for s in st if f(s))
print('stations            :', len(st))
print('title match         :', ok(lambda s: s['title'] == s['name']))
print('photo loaded (w>0)  :', ok(lambda s: s['imgW'] > 0))
print('glow > 0.15         :', ok(lambda s: s['glow'] > 0.15))
print('pin in view         :', ok(lambda s: s['vis']))
print('camera wait p50/p90/max ms:', rep['extra'].get('cameraWait'))
print('autoplay            :', rep['extra'].get('autoplay'))
print('flicker             :', rep['extra'].get('flicker'))
print('initial sample      :', rep['extra'].get('initialSample'))
print('collapsed sample    :', rep['extra'].get('collapsedSample'))
print('fps (swiftshader)   :', rep['extra'].get('fps'))
print('pageErrors          :', len(rep['errors']), rep['errors'][:3])
print('consoleErrors       :', len(rep['consoleErrors']), rep['consoleErrors'][:3])
print('fails               :', len(rep['fails']))
for f in rep['fails'][:20]:
    print('   -', f)
# 照片来源分布
src = collections.Counter()
for s in st:
    src[s['name']] = s['imgW']
print('distinct spots      :', len(set(s['name'] for s in st)))
print('all photos ok       :', all(s['imgW'] > 0 for s in st))
