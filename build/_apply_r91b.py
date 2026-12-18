# -*- coding: utf-8 -*-
"""把 build/_r91_newspots2.json 合并进 data/spots.json（带备份 + 冲突检查）。"""
import io, os, json, shutil, collections

ROOT = r'G:\SH_tripmap'
SRC = os.path.join(ROOT, 'data', 'spots.json')
BAK = os.path.join(ROOT, 'build', '_r91_spots_backup.json')
NEW = os.path.join(ROOT, 'build', '_r91_newspots2.json')

raw = io.open(SRC, encoding='utf-8').read()
d = json.loads(raw)
old = d['spots']
print('原 spots：%d 条' % len(old))
print('meta：%s' % json.dumps(d.get('meta'), ensure_ascii=False)[:400])

new = json.load(io.open(NEW, encoding='utf-8'))
print('待合并：%d 条' % len(new))

# --- 冲突检查 ---
ids = set(s['id'] for s in old)
clash = [n['id'] for n in new if n['id'] in ids]
if clash:
    raise SystemExit('ABORT: id 冲突 %s' % clash[:5])
keys = set((s['name'], round(s['lon'], 5), round(s['lat'], 5)) for s in old)
dup = [n['name'] for n in new if (n['name'], round(n['lon'], 5), round(n['lat'], 5)) in keys]
if dup:
    raise SystemExit('ABORT: 同名同坐标重复 %s' % dup[:5])
# 字段完整性
need = ('id', 'name', 'lat', 'lon', 'city', 'level', 'area', 'lvConf', 'tier', 'driveMin', 'tag', 'spot', 'tips', 'q')
bad = [n['id'] for n in new if any(k not in n for k in need)]
if bad:
    raise SystemExit('ABORT: 缺字段 %s' % bad[:5])
# level 取值合法
lvset = set(s.get('level') for s in old) | set(n.get('level') for n in new)
print('合并后 level 取值：%s' % sorted(str(x) for x in lvset))

shutil.copyfile(SRC, BAK)
print('已备份：%s' % BAK)

merged = old + new
d['spots'] = merged
# meta 里的计数同步
meta = d.get('meta')
if isinstance(meta, dict):
    for k in ('spots', 'count', 'total', 'n'):
        if k in meta and isinstance(meta[k], int):
            meta[k] = len(merged)
    print('meta 已同步计数')

indent = 1 if '\n "' in raw[:400] else (2 if '\n  "' in raw[:400] else None)
with io.open(SRC, 'w', encoding='utf-8') as f:
    json.dump(d, f, ensure_ascii=False, indent=indent)
    f.write('\n' if raw.endswith('\n') else '')
print('写回完成：%s  合并后 %d 条（+%d）' % (SRC, len(merged), len(new)))
print('按市新增：%s' % dict(collections.Counter(n['city'] for n in new)))
