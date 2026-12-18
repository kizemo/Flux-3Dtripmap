# -*- coding: utf-8 -*-
"""r91 需求4 诊断：边缘县景点/山名标签覆盖缺口定位。
输出：build/_r91_edge.txt（同时 stdout 摘要）
口径：
  - 现有点位按 spots.json 的 area 字段归因到县
  - 候选坐标池：assets/ctrip_poi.json, assets/places.json, 仓库内 unrated/roster/roam 缓存
  - 区域多边形：assets/region.json
"""
import io, os, json, re, sys, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
OUT = []

def p(*a):
    s = ' '.join(str(x) for x in a)
    OUT.append(s)

def J(path):
    with io.open(path, encoding='utf-8') as f:
        return json.load(f)

TARGETS = ['丽水','景宁','龙泉','庆元','瑞安','台州','温岭','玉环',
           '铅山','玉山','横峰','婺源','合肥','庐江','定远','凤阳','盱眙']

# ---------- 1. 现有点位 ----------
spots = J('data/spots.json')['spots']
p('== 1. data/spots.json 现有点位（按 area 归因）==')
p('总条数', len(spots))
area_count = collections.Counter()
area_lv = collections.defaultdict(collections.Counter)
for s in spots:
    a = (s.get('area') or '').strip()
    area_count[a] += 1
    area_lv[a][s.get('level') or '?'] += 1
p('-- 目标县现有数量/等级分布 --')
for t in TARGETS:
    cnt = 0
    lvs = collections.Counter()
    for a, c in area_count.items():
        if t in a:
            cnt += c
            lvs.update(area_lv[a])
    p('  %-6s 现有 %-4d 等级 %s' % (t, cnt, dict(lvs)))
p('-- 目标县数量为 0 的 --')
for t in TARGETS:
    hit = [a for a in area_count if t in a]
    if not hit:
        p('  ', t, '= 0')
p('-- area 字段取值全集（前 60）--')
p('  ', sorted([a for a in area_count if a])[:60])
p('-- 全部 area 计数 top30 --')
for a, c in area_count.most_common(30):
    p('   %-12s %d' % (a, c))

# ---------- 2. 区域多边形覆盖 ----------
p('')
p('== 2. assets/region.json 多边形覆盖 ==')
try:
    reg = J('build/assets/region.json')
    p('顶层类型', type(reg).__name__, '键数', len(reg) if hasattr(reg, '__len__') else '?')
    keys = list(reg.keys())[:80] if isinstance(reg, dict) else []
    p('顶层键样本', keys)
    # 收集所有出现的县名 token
    blob = json.dumps(reg, ensure_ascii=False)
    for t in TARGETS:
        p('  多边形内出现 %-6s : %s' % (t, ('是' if ('"%s"' % t) in blob or (t + '县') in blob or (t + '市') in blob else '否?')))
except Exception as e:
    p('region.json 读取失败', e)

# ---------- 3. 坐标候选池 ----------
p('')
p('== 3. 坐标候选池结构与目标县命中 ==')

def struct(path, name):
    try:
        d = J(path)
    except Exception as e:
        p('  [%s] 读取失败: %s' % (name, e))
        return None
    t = type(d).__name__
    if isinstance(d, dict):
        p('  [%s] dict 键数=%d 键样本=%s' % (name, len(d), list(d.keys())[:10]))
        k0 = next(iter(d.keys()), None)
        v0 = d.get(k0) if k0 is not None else None
        p('  [%s] 首值类型=%s 样本=%s' % (name, type(v0).__name__, str(v0)[:300]))
    elif isinstance(d, list):
        p('  [%s] list 长度=%d 样本=%s' % (name, len(d), str(d[:2])[:300]))
    else:
        p('  [%s] %s' % (name, t))
    return d

ctrip = struct('build/assets/ctrip_poi.json', 'ctrip_poi')
places = struct('build/assets/places.json', 'places')

# 找出仓库内候选缓存
p('')
p('-- 仓库内候选缓存文件（unrated/roster/roam/harvest）--')
cands = []
for dp, dn, fn in os.walk('.'):
    if any(seg in dp for seg in ('.git', 'node_modules', 'logs', 'tools')):
        continue
    for f in fn:
        if not f.endswith('.json'):
            continue
        low = f.lower()
        if any(k in low for k in ('unrated', 'roster', 'roam', 'harvest', 'candidates', 'nocoord', 'no_coord')):
            fp = os.path.join(dp, f)
            try:
                sz = os.path.getsize(fp)
            except Exception:
                sz = -1
            cands.append((fp, sz))
for fp, sz in sorted(cands):
    p('   %-70s %10d' % (fp.replace('\\', '/'), sz))

# 对每个候选文件：统计目标县命中数
def harvest_hits(d, label):
    """在任意结构里找含 名称/名称列表 的记录，统计目标县命中"""
    if isinstance(d, dict):
        items = None
        for k in ('items', 'list', 'data', 'spots', 'rows', 'records'):
            if k in d and isinstance(d[k], list):
                items = d[k]; break
        if items is None:
            return
    elif isinstance(d, list):
        items = d
    else:
        return
    hit = collections.Counter()
    for it in items:
        nm = ''
        if isinstance(it, str):
            nm = it
        elif isinstance(it, list):
            nm = ' '.join(str(x) for x in it if isinstance(x, str))
        elif isinstance(it, dict):
            for k in ('name', 'title', 'nm', 'poiName', 'spotName'):
                if isinstance(it.get(k), str):
                    nm = it[k]; break
        if not nm:
            continue
        for t in TARGETS:
            if t in nm:
                hit[t] += 1
    if hit:
        p('   [%s] 目标县命中 %s' % (label, dict(hit)))

for fp, sz in sorted(cands):
    if sz < 200:
        continue
    try:
        d = J(fp)
    except Exception as e:
        p('   读取失败 %s : %s' % (fp, e)); continue
    harvest_hits(d, fp.replace('\\', '/'))

with io.open('build/_r91_edge.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(OUT))
print('\n'.join(OUT))
