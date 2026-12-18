# 2026-12-18c: 残余「同位置同名」对诊断 —— 用产品自己的 clean_name 口径复核
import importlib.util, json, os, re

R = r'G:\SH_tripmap'
spec = importlib.util.spec_from_file_location('p2', os.path.join(R, 'build', 'dedupe_spots_pass2.py'))
p2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p2)

sp = json.load(open(os.path.join(R, 'data', 'spots.json'), encoding='utf-8'))['spots']

def km(a, b):
    return p2.hav_km((a['lon'], a['lat']), (b['lon'], b['lat']))

out = []
pairs = []
for i in range(len(sp)):
    for j in range(i + 1, len(sp)):
        a, b = sp[i], sp[j]
        if a.get('lon') is None or b.get('lon') is None:
            continue
        d = km(a, b)
        if d > 0.30:
            continue
        ca, cb = p2.clean_name(a), p2.clean_name(b)
        if ca == cb:
            pairs.append((d, a, b, ca))

pairs.sort(key=lambda x: x[0])
out.append(f"PAIRS_LE_030 = {len(pairs)}")
out.append(f"PAIRS_LE_020 = {sum(1 for p in pairs if p[0] <= 0.2)}")
out.append(f"PAIRS_020_025 = {sum(1 for p in pairs if 0.2 < p[0] <= 0.25)}")
out.append("--- 逐对明细 ---")
for d, a, b, ca in pairs:
    out.append(
        f"{d:.3f}km | A={a['id']} {a['name']} | B={b['id']} {b['name']} | cn={ca} | "
        f"city={a['city']}/{b['city']} | lv={a.get('level')}/{b.get('level')} | "
        f"area={str(a.get('area'))[:14]}/{str(b.get('area'))[:14]} | "
        f"gen={bool(p2.GENERIC_ONLY.match(ca))} | tier={a.get('tier')}/{b.get('tier')}"
    )

# 同名（不同 id）但距离较远的组
from collections import defaultdict
byname = defaultdict(list)
for s in sp:
    byname[s['name']].append(s)
same = [(n, g) for n, g in byname.items() if len(g) > 1]
out.append(f"EXACT_SAME_NAME_GROUPS = {len(same)}")

dest = os.path.join(R, 'build', '_r89_dup_audit.txt')
open(dest, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
print('WROTE', dest, len(out))
