# 2026-12-16 诊断：4 个新增景点落在遮罩外（mask=1）到底是谁错
#  - 读 build/assets/region.json（38 个单元多边形）+ data/spots.json
#  - 对 4 个点位做点在多边形内判断（射线法），并给出到最近边界边的距离
#  - 顺带输出每个单元的名字/点数，便于核对温州市是否存在
# 运行：python G:/SH_tripmap/build/_diag_mask4.py
import json, math, os

BASE = r'G:\SH_tripmap'
reg = json.load(open(os.path.join(BASE, 'build', 'assets', 'region.json'), encoding='utf-8'))
print('region.json top keys:', list(reg.keys())[:20])

units = reg.get('units') or reg.get('cells') or []
if isinstance(units, dict):
    units = [{'name': k, **(v if isinstance(v, dict) else {'poly': v})} for k, v in units.items()]
print('units type:', type(units).__name__, 'count:', len(units))
if units:
    u0 = units[0]
    print('unit0 keys:', list(u0.keys()))
    for k, v in u0.items():
        if isinstance(v, list):
            print('  ', k, 'len=', len(v), 'first=', str(v[0])[:120])
        else:
            print('  ', k, '=', str(v)[:160])

# 归一化出 (name, rings)
def unit_name(u, i):
    for k in ('name', 'unit', 'label', 'city', 'adcode', 'id'):
        if k in u and isinstance(u[k], (str, int)):
            return str(u[k])
    return f'#{i}'

def rings_of(u):
    # 本仓 region.json 结构： unit = {name, adcode, polygons:[ ring, ... ]}，ring = [[lon,lat],...]
    for k in ('polygons', 'rings', 'polygon', 'poly', 'contours'):
        v = u.get(k)
        if isinstance(v, list) and v and isinstance(v[0], list):
            if isinstance(v[0][0], list) and isinstance(v[0][0][0], (int, float)):
                return [[(float(p[0]), float(p[1])) for p in ring] for ring in v]   # v = [ring, ...]
            if isinstance(v[0][0], list) and isinstance(v[0][0][0], list):
                return [[(float(p[0]), float(p[1])) for p in ring] for poly in v for ring in poly]  # v = [poly, ...]
        if isinstance(v, dict):
            c = v.get('coordinates')
            if isinstance(c, list) and c and isinstance(c[0], list) and isinstance(c[0][0], list):
                return [[(float(p[0]), float(p[1])) for p in ring] for ring in c]
    return []

named = [(unit_name(u, i), rings_of(u), u) for i, u in enumerate(units)]
named = [x for x in named if x[1]]
print('units with rings:', len(named))
print('names:', [x[0] for x in named][:60])

def pip(pt, ring):
    x, y = pt
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xin:
                inside = not inside
    return inside

def dist_to_ring(pt, ring):
    x, y = pt
    best = 1e18
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
        px, py = x1 + t * dx, y1 + t * dy
        best = min(best, math.hypot(x - px, y - py))
    return best

spots = json.load(open(os.path.join(BASE, 'data', 'spots.json'), encoding='utf-8'))
if isinstance(spots, dict):
    spots = spots.get('spots') or []
targets = ['大陈岛旅游度假区', '大鹿岛', '泽雅景区', '印象南塘']
for t in targets:
    s = next((x for x in spots if x.get('name') == t), None)
    if not s:
        print(t, 'NOT FOUND')
        continue
    pt = (float(s['lon']), float(s['lat']))
    hits = [nm for nm, rings, _ in named if any(pip(pt, r) for r in rings)]
    if hits:
        print(f'{t}: lon={pt[0]:.4f} lat={pt[1]:.4f} -> INSIDE {hits}')
    else:
        best = None
        for nm, rings, _ in named:
            for r in rings:
                d = dist_to_ring(pt, r)
                if best is None or d < best[0]:
                    best = (d, nm)
        print(f'{t}: lon={pt[0]:.4f} lat={pt[1]:.4f} -> OUTSIDE all units; '
              f'nearest unit={best[1]} dist={best[0]:.4f}deg (~{best[0]*111:.1f}km)')

# 温州相关单元面积/点数，佐证
cnt = {}
for s in spots:
    pt = (float(s['lon']), float(s['lat']))
    hit = None
    for nm, rings, _ in named:
        if any(pip(pt, r) for r in rings):
            hit = nm
            break
    cnt[hit] = cnt.get(hit, 0) + 1
print('spots per unit:', dict(sorted(cnt.items(), key=lambda kv: -kv[1])[:45]))
