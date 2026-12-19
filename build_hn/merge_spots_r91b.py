# -*- coding: utf-8 -*-
"""r91b 通道C：按「区县」扫描本地坐标池，补齐用户点名的边缘区域景点与山名标签。

背景（r91 诊断）：
  - app.js 的 spotVisible 只按 tierFilter / lvFilter 过滤，**没有车程上限**；
    r91 merge 脚本里的 DRIVE_CAP=330 是自设约束，不是地图规则。
  - r91 通道A/B 都是「名录条目 → 名字匹配坐标池」，没有「按区县扫描坐标池」这条通道，
    因此景宁/龙泉/庆元/瑞安/铅山/横峰/庐江/凤阳 等县在 data/spots.json 里是 0 条。
  - 本脚本新增通道C：直接从 roam_attractions / ctrip_harvest / unrated_candidates
    三个本地坐标池按区县取点，去重后输出候选（不直接改 data/spots.json）。

输出：build/_r91_newspots2.json（候选点列表）
      build/_r91_edge_report.txt（按县统计 / 拒绝原因 / r89 双口径复核）
"""
import os, sys, io, json, re, math, hashlib, collections, importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
BUILD = os.path.join(ROOT, 'build')
sys.path.insert(0, BUILD)

# 复用产品自己的清洗口径（与 r89 双口径门禁 _r89_dup_audit.py 完全一致）
_spec = importlib.util.spec_from_file_location('p2', os.path.join(BUILD, 'dedupe_spots_pass2.py'))
p2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p2)

OUT_JSON = os.path.join(BUILD, '_r91_newspots2.json')
OUT_TXT = os.path.join(BUILD, '_r91_edge_report.txt')
LOG = []


def P(*a):
    s = ' '.join(str(x) for x in a)
    LOG.append(s)
    print(s)


ORIGIN = (121.4737, 31.2304)      # 上海人民广场，与 spots.json meta 一致
DUP_KM = 15.0                     # 同名同地去重半径
MAX_PER_COUNTY = 8                # 单县新增上限（控制地图密度）
MOUNTAIN_ENDINGS = ("山", "峰", "岭", "岗", "崖", "尖", "嶂", "崮", "岫")

# ---------------------------------------------------------------- 目标县
PREF_COUNTIES = {
    '丽水': ['莲都区', '青田县', '缙云县', '遂昌县', '松阳县', '云和县', '庆元县', '景宁畲族自治县', '龙泉市'],
    '台州': ['椒江区', '黄岩区', '路桥区', '温岭市', '玉环市', '三门县', '天台县', '仙居县', '临海市'],
    '合肥': ['瑶海区', '庐阳区', '包河区', '长丰县', '肥东县', '肥西县', '庐江县', '巢湖市'],
    '滁州': ['定远县', '凤阳县', '盱眙县'],
    '温州': ['瑞安市'],
    '上饶': ['婺源县', '玉山县', '铅山县', '横峰县'],
}
COUNTY_SUF = ('畲族自治县', '自治县', '县', '市', '区')


def bare_county(s):
    s = (s or '').strip()
    for suf in COUNTY_SUF:
        if s.endswith(suf) and len(s) > len(suf):
            return s[:-len(suf)]
    return s


COUNTY2PREF = {}     # 短名 -> (地级市, 县全名)
for _pref, _cs in PREF_COUNTIES.items():
    for _c in _cs:
        COUNTY2PREF[bare_county(_c)] = (_pref, _c)

# ---------------------------------------------------------------- 基础工具
def J(p):
    with io.open(p, encoding='utf-8') as f:
        return json.load(f)


def hav_km(lon1, lat1, lon2, lat2):
    r = 6371.0
    p1, p2_ = math.radians(lat1), math.radians(lat2)
    dp = p2_ - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2_) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def coord_of(e):
    for lonk, latk in (('lon', 'lat'), ('lng', 'lat'), ('x', 'y')):
        if e.get(lonk) is not None and e.get(latk) is not None:
            try:
                return float(e[lonk]), float(e[latk])
            except (TypeError, ValueError):
                return None
    return None


def level_of(e):
    lv = e.get('level')
    if isinstance(lv, bool):
        return None
    if isinstance(lv, int):
        return {5: '5A', 4: '4A', 3: '3A', 2: '2A', 1: '1A'}.get(lv)
    if isinstance(lv, str):
        s = lv.strip().upper().replace('A级', 'A').replace('级', '')
        if s in ('5A', '4A', '3A', '2A', '1A'):
            return s
    return None


def county_field(e):
    for k in ('districtName', 'district', 'district_name'):
        v = e.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ''


def src_label(e):
    if 'districtName' in e or 'businessId' in e:
        return 'ctrip'
    return 'roam'


# ---------------------------------------------------------------- 载入
sp = J(os.path.join(ROOT, 'data', 'spots.json'))['spots']
P('现有景点：%d 条' % len(sp))

# 车程模型：对现有景点重新拟合 driveMin = a + b * 直线距离(km)
xs = [(hav_km(ORIGIN[0], ORIGIN[1], s['lon'], s['lat']), s['driveMin']) for s in sp if s.get('lon')]
n = len(xs)
mx = sum(x for x, _ in xs) / n
my = sum(y for _, y in xs) / n
sxx = sum((x - mx) ** 2 for x, _ in xs)
sxy = sum((x - mx) * (y - my) for x, y in xs)
b = sxy / sxx
a = my - b * mx
ss_t = sum((y - my) ** 2 for _, y in xs)
ss_r = sum((y - (a + b * x)) ** 2 for x, y in xs)
P('车程模型 driveMin = %.3f + %.4f * km   R²=%.4f  (n=%d)' % (a, b, 1 - ss_r / ss_t, n))


def drive_min(lon, lat):
    return round(a + b * hav_km(ORIGIN[0], ORIGIN[1], lon, lat), 1)


TIER = lambda m: "A" if m <= 90 else "B" if m <= 180 else "C" if m <= 270 else "D"

# 地图范围（从 app.js 取常量，保证与产品一致）
APPJS = io.open(os.path.join(BUILD, 'app.js'), encoding='utf-8').read()
CONST = {}
for nm in ('LON0', 'LON1', 'LAT_TOP', 'LAT_BOT'):
    m = re.search(nm + r'\s*=\s*(-?\d+(?:\.\d+)?)', APPJS)
    CONST[nm] = float(m.group(1)) if m else None
P('地图范围常量：%s' % CONST)


def in_bbox(lon, lat):
    if None in CONST.values():
        return True
    return (CONST['LON0'] <= lon <= CONST['LON1']) and (CONST['LAT_BOT'] <= lat <= CONST['LAT_TOP'])


# 区域多边形（region.json units：每个单元的环数组键名是 polygons）
REG = J(os.path.join(BUILD, 'assets', 'region.json'))
UNITS = REG.get('units') or []


def poly_ring(pt, ring):
    x, y = pt
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y):
            xc = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < xc:
                inside = not inside
        j = i
    return inside


RINGS = []
for u in UNITS:
    for ring in (u.get('polygons') or []):
        if isinstance(ring, list) and len(ring) >= 3:
            RINGS.append(ring)
P('区域多边形环数：%d' % len(RINGS))


def in_region(lon, lat):
    pt = (lon, lat)
    for ring in RINGS:
        try:
            if poly_ring(pt, ring):
                return True
        except (TypeError, ZeroDivisionError):
            continue
    return False


# ---------------------------------------------------------------- 坐标池
POOL_FILES = [
    os.path.join(BUILD, 'cache', 'attractions', 'roam_attractions.json'),
    os.path.join(BUILD, 'reports', 'ctrip_harvest.json'),
    os.path.join(BUILD, 'cache', 'rosters', 'unrated_candidates.json'),
]
pool = []
for fp in POOL_FILES:
    d = J(fp)
    lists = []
    if isinstance(d, list):
        lists.append((os.path.basename(fp), d))
    elif isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, list) and v and isinstance(v[0], dict) and coord_of(v[0]):
                lists.append((os.path.basename(fp) + '#' + str(k), v))
    for tag, lst in lists:
        for e in lst:
            c = coord_of(e)
            if not c:
                continue
            lon, lat = c
            cn = county_field(e)
            bare = bare_county(cn)
            if bare not in COUNTY2PREF:
                continue
            pref, full = COUNTY2PREF[bare]
            pool.append({
                'name': (e.get('name') or '').strip(),
                'lon': lon, 'lat': lat,
                'county': bare, 'county_full': full, 'pref': pref,
                'level': level_of(e),
                'src': ('roam' if tag.startswith('roam') else ('unrated' if 'unrated' in tag else 'ctrip')),
                'biz': e.get('businessId'),
                'heat': e.get('commentCount') or 0,
                'tags': e.get('tags') or [],
            })
P('坐标池内目标县候选（未去重）：%d 条' % len(pool))
P('   按来源：%s' % dict(collections.Counter(x['src'] for x in pool)))
P('   按县：%s' % dict(collections.Counter(x['county'] for x in pool)))

# ---------------------------------------------------------------- 过滤
rej = collections.Counter()
cands = []
for x in pool:
    if not x['name']:
        rej['no_name'] += 1
        continue
    if any(ch in x['name'] for ch in ('-', '–', '—', '·', '、', ',')):
        # 携程把「三清山-巨蟒出山」这类景区内部小景点也当独立 POI，会变成假山名标签
        rej['compound_name'] += 1
        continue
    if not in_bbox(x['lon'], x['lat']):
        rej['out_of_bbox'] += 1
        continue
    if not in_region(x['lon'], x['lat']):
        rej['out_of_region'] += 1
        continue
    x['dm'] = drive_min(x['lon'], x['lat'])
    x['cn'] = p2.clean_name({'name': x['name'], 'area': x['county_full'], 'city': x['pref']})
    if not x['cn']:
        rej['empty_cn'] += 1
        continue
    x['mountain'] = x['name'][-1] in MOUNTAIN_ENDINGS
    x['prio'] = (0 if x['src'] == 'roam' else (1 if x['level'] else 2), 0 if x['mountain'] else 1)
    cands.append(x)

# 与现有 2438 条去重：同名（产品口径 clean_name）且 ≤15km → 视为已收录
# 硬闸门一：与任一现有景点 ≤0.30km → 同一处，直接跳过（保证 r89 双口径不新增对）
grid = collections.defaultdict(list)
for s in sp:
    grid[(int(s['lon'] // 0.2), int(s['lat'] // 0.2))].append((s['lon'], s['lat']))


def too_close_to_existing(lon, lat):
    gx, gy = int(lon // 0.2), int(lat // 0.2)
    for i in range(gx - 1, gx + 2):
        for j in range(gy - 1, gy + 2):
            for ex, ey in grid.get((i, j), ()):
                if hav_km(lon, lat, ex, ey) <= 0.30:
                    return True
    return False


exist_by_cn = collections.defaultdict(list)
for s in sp:
    exist_by_cn[p2.clean_name(s)].append((s['lon'], s['lat'], s.get('name')))
kept = []
dup_stat = collections.Counter()
for x in sorted(cands, key=lambda z: (z['prio'], -z['heat'], z['dm'])):
    if too_close_to_existing(x['lon'], x['lat']):
        dup_stat['same_place'] += 1
        continue
    hit = None
    for lon, lat, nm in exist_by_cn.get(x['cn'], []):
        d = hav_km(x['lon'], x['lat'], lon, lat)
        if d <= DUP_KM:
            hit = (nm, d)
            break
    if hit:
        dup_stat['dup_existing'] += 1
        continue
    kept.append(x)
P('与现有去重后候选：%d 条（dup_existing=%d）' % (len(kept), dup_stat['dup_existing']))

# 新候选内部去重：同名 ≤15km 只留一条
kept.sort(key=lambda z: (z['county'], z['prio'], -z['heat'], z['dm']))
final = []
seen = collections.defaultdict(list)
for x in kept:
    bad = False
    for y in seen[x['cn']]:
        if hav_km(x['lon'], x['lat'], y['lon'], y['lat']) <= DUP_KM:
            bad = True
            break
    if bad:
        dup_stat['dup_new'] += 1
        continue
    seen[x['cn']].append(x)
    final.append(x)

# 单县上限：山名标签优先，其次高等级
per_county = collections.Counter()
mnt_count = collections.Counter()
out = []
for x in sorted(final, key=lambda z: (z['county'], 0 if z['mountain'] else 1,
                                       -({'5A': 0, '4A': 1, '3A': 2, '2A': 3, '1A': 4}.get(z['level'], 5)),
                                       -z['heat'], z['dm'])):
    if x['mountain']:
        # 山名标签是用户点名要补的东西，不受单县数量上限约束
        mnt_count[x['county']] += 1
        out.append(x)
        continue
    if per_county[x['county']] >= MAX_PER_COUNTY:
        dup_stat['over_cap'] += 1
        continue
    per_county[x['county']] += 1
    out.append(x)

# ---------------------------------------------------------------- 生成记录
def mk_id(name, lon, lat):
    return 's' + hashlib.md5(('%s|%.5f|%.5f' % (name, lon, lat)).encode('utf-8')).hexdigest()[:8]


new_spots = []
for x in out:
    lv = x['level']
    tag = ('%s 级景区' % lv) if lv else '未评级景区'
    where = '%s%s' % (x['pref'], x['county_full'])
    if lv:
        desc = '%s位于%s，为 %s 级旅游景区。' % (x['name'], where, lv)
    else:
        desc = '%s位于%s，为未评级景区，具体游览信息以景区官方公示为准。' % (x['name'], where)
    rec = {
        'id': mk_id(x['name'], x['lon'], x['lat']),
        'name': x['name'],
        'en': '',
        'lat': round(x['lat'], 5),
        'lon': round(x['lon'], 5),
        'city': x['pref'],
        'level': lv,
        'area': x['county_full'],
        'lvConf': 'medium',
        'tier': TIER(x['dm']),
        'driveMin': x['dm'],
        'tag': tag,
        'spot': desc,
        'tips': '开放时间、门票与交通以景区官方公告为准；出行前可在详情页的携程「攻略·景点」链接查看最新攻略。',
        'q': [x['name']],
        'src': x['src'],
    }
    if x['biz']:
        rec['ctripBiz'] = x['biz']
    new_spots.append(rec)

with io.open(OUT_JSON, 'w', encoding='utf-8') as f:
    json.dump(new_spots, f, ensure_ascii=False, indent=1)

# ---------------------------------------------------------------- 统计报告
P('')
P('=== 新增候选按县统计（新增 / 其中山名 / 其中有等级）===')
existing_by_cty = collections.Counter()
for s in sp:
    a = (s.get('area') or '')
    for bare, (pref, full) in COUNTY2PREF.items():
        if (s.get('city') or '') == pref and (bare in a or full in a):
            existing_by_cty[bare] += 1
            break
new_by_cty = collections.Counter(x['county'] for x in out)
mnt_by_cty = collections.Counter(x['county'] for x in out if x['mountain'])
lv_by_cty = collections.Counter(x['county'] for x in out if x['level'])
P('%-8s %8s %8s %8s %8s' % ('县', '现有', '新增', '山名', '有等级'))
for bare in sorted(COUNTY2PREF, key=lambda b: (COUNTY2PREF[b][0], b)):
    P('%-8s %8d %8d %8d %8d' % (bare, existing_by_cty[bare], new_by_cty[bare],
                                  mnt_by_cty[bare], lv_by_cty[bare]))
P('合计：新增 %d 条（山名 %d，有等级 %d）' % (len(out), sum(mnt_by_cty.values()), sum(lv_by_cty.values())))
P('')
P('=== 拒绝 / 去重原因 ===')
for k, v in dup_stat.most_common():
    P('   %-16s %4d' % (k, v))
for k, v in rej.most_common():
    P('   %-16s %4d' % (k, v))
P('')
P('=== 车程分布（新增）===')
dms = [x['dm'] for x in out]
if dms:
    P('   min=%.1f max=%.1f  >300min 的有 %d 条' % (min(dms), max(dms), sum(1 for d in dms if d > 300)))
P('=== tier 分布 ===', dict(collections.Counter(TIER(x['dm']) for x in out)))
P('=== 来源分布 ===', dict(collections.Counter(x['src'] for x in out)))
P('=== 等级分布 ===', dict(collections.Counter(x['level'] or '未评级' for x in out)))
P('')
P('=== 池内全部山名候选（去重/截断前），★ = 已选中 ===')
_picked = {(x['name'], round(x['lon'], 5), round(x['lat'], 5)) for x in out}
for x in sorted([c for c in cands if c['mountain']], key=lambda z: (z['county'], z['name'])):
    mark = '*' if (x['name'], round(x['lon'], 5), round(x['lat'], 5)) in _picked else ' '
    P('  %s %-6s %-26s %-6s %-8s %s' % (mark, x['county'], x['name'], x['level'] or '未评级',
                                         x['src'], '%.5f,%.5f' % (x['lon'], x['lat'])))
P('')
P('=== 山名候选明细（新增里名称以山/峰/岭…收尾）===')
for x in sorted([x for x in out if x['mountain']], key=lambda z: z['county']):
    P('   %-6s %-24s %-6s %s' % (x['county'], x['name'], x['level'] or '未评级', '%.5f,%.5f' % (x['lon'], x['lat'])))

# ---------------------------------------------------------------- r89 双口径复核
merged = sp + new_spots
pairs = []
for i in range(len(merged)):
    for j in range(i + 1, len(merged)):
        a, b2 = merged[i], merged[j]
        if a.get('lon') is None or b2.get('lon') is None:
            continue
        d = hav_km(a['lon'], a['lat'], b2['lon'], b2['lat'])
        if d > 0.30:
            continue
        if p2.clean_name(a) == p2.clean_name(b2):
            pairs.append((d, a.get('name'), b2.get('name')))
P('')
P('=== r89 双口径复核（同名且 ≤0.30km 的对，必须为基线值）===')
P('   PAIRS_LE_030 = %d' % len(pairs))
for p in pairs[:20]:
    P('   %.3fkm | %s | %s' % p)

with io.open(OUT_TXT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(LOG) + '\n')
print('WROTE', OUT_JSON, len(new_spots), '|', OUT_TXT)
