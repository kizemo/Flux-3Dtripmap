# 2026-12-18d: 核对 region.json 的 units / rings 计数（盘上回读，HEAD vs 工作区）
# 注意：单元的环数组键名是 `polygons`（不是 `polys`）。
import json, subprocess

P = r'G:\SH_tripmap\build\assets\region.json'


def load(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def stat(d, tag):
    units = d.get('units') or []
    rings = sum(len(u.get('polygons') or []) for u in units)
    print(f'[{tag}] units={len(units)} rings={rings}')
    dr = (d.get('meta') or {}).get('droppedRings')
    print(f'[{tag}] meta.droppedRings={json.dumps(dr, ensure_ascii=False)}')
    for u in units:
        name = u.get('name', '')
        if name in ('铜陵市', '池州市', '安庆市', '景点邻域缓冲'):
            print(f'[{tag}] unit={name} rings={len(u.get("polygons") or [])}')
    return {u.get('name'): len(u.get('polygons') or []) for u in units}


new = load(P)
new_map = stat(new, 'worktree')

try:
    raw = subprocess.run(['git', '-C', r'G:\SH_tripmap', 'show', 'HEAD:build/assets/region.json'],
                         capture_output=True).stdout.decode('utf-8')
    old = json.loads(raw)
    old_map = stat(old, 'HEAD')
    print('--- diff per unit (HEAD -> worktree) ---')
    for k in sorted(set(old_map) | set(new_map)):
        a, b = old_map.get(k), new_map.get(k)
        if a != b:
            print(f'  {k}: {a} -> {b}')
except Exception as e:
    print('HEAD compare failed:', e)
