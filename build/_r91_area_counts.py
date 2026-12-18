# -*- coding: utf-8 -*-
"""r91 边缘县景点数口径对齐：把 data/spots.json 里 area 字段的原始分布打出来，
区分「精确 area 键」与「包含匹配」两种口径，供 handoff §7.7 引用唯一权威口径。"""
import json
import os
from collections import Counter

ROOT = r'G:\SH_tripmap'
SPOTS = os.path.join(ROOT, 'data', 'spots.json')
OUT = os.path.join(ROOT, 'build', '_r91_area_counts.txt')

TARGETS = ['丽水市', '景宁畲族自治县', '龙泉市', '庆元县', '瑞安市', '台州市', '温岭市', '玉环市',
           '铅山县', '玉山县', '横峰县', '婺源县', '合肥市', '庐江县', '定远县', '凤阳县', '盱眙县']
# 与 target 核心名对应的短名（用于在 area 键里找包含关系）
SHORT = {t: t.rstrip('市县') for t in TARGETS}

with open(SPOTS, 'r', encoding='utf-8') as f:
    d = json.load(f)
spots = d['spots'] if isinstance(d, dict) else d

area_cnt = Counter(s.get('area') or '(空)' for s in spots)
city_cnt = Counter(s.get('city') or '(空)' for s in spots)

L = []
L.append(f'总景点数 = {len(spots)}')
L.append(f'不同 area 键数 = {len(area_cnt)}')
L.append('')
L.append('=== 目标边缘县：精确 area 键 / 包含匹配的 area 键 / 两种口径计数 ===')
L.append(f"{'target':<12} {'精确键':<16} {'精确计数':>6} | {'包含匹配的键':<40} {'包含计数':>6}")
rows = []
for t in TARGETS:
    exact_key = t if area_cnt.get(t) else None
    exact_n = area_cnt.get(t, 0)
    sh = SHORT[t]
    hits = {k: v for k, v in area_cnt.items() if sh in k}
    incl_n = sum(hits.values())
    keys = ' / '.join(f'{k}({v})' for k, v in sorted(hits.items(), key=lambda x: -x[1])) or '-'
    L.append(f'{t:<12} {str(exact_key):<16} {exact_n:>6} | {keys:<40} {incl_n:>6}')
    rows.append((t, exact_n, incl_n, keys))

L.append('')
L.append('=== 17 个目标县的 city（地级市）归属与 city 维度计数 ===')
city_of = {}
for t in TARGETS:
    ss = [s for s in spots if (s.get('area') or '').find(SHORT[t]) >= 0]
    if ss:
        c = Counter(s.get('city') or '(空)' for s in ss)
        city_of[t] = c.most_common(1)[0][0]
        L.append(f'{t:<12} -> city={city_of[t]:<10} 该县景点数={len(ss):>4}  city 维度分布={dict(c)}')
    else:
        L.append(f'{t:<12} -> (无景点)')

L.append('')
L.append('=== 合计口径 ===')
sum_exact = sum(r[1] for r in rows)
sum_incl = sum(r[2] for r in rows)
L.append(f'17 个目标合计：精确 area 口径 = {sum_exact}；包含匹配口径 = {sum_incl}')
zero_exact = [r[0] for r in rows if r[1] == 0]
zero_incl = [r[0] for r in rows if r[2] == 0]
L.append(f'精确口径下为 0 的目标：{len(zero_exact)} 个 -> {", ".join(zero_exact)}')
L.append(f'包含口径下为 0 的目标：{len(zero_incl)} 个 -> {", ".join(zero_incl)}')

L.append('')
L.append('=== 全部 area 键（按计数降序，便于发现「温岭 vs 温岭市」这类同县不同写法）===')
for k, v in sorted(area_cnt.items(), key=lambda x: (-x[1], x[0])):
    L.append(f'  {k}\t{v}')

txt = '\n'.join(L)
with open(OUT, 'w', encoding='utf-8') as f:
    f.write(txt)
print(txt[:5000])
print(f'\n[written] {OUT}')
