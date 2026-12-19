# 2026-12-18c 第三遍去重：补上「同一景点被标两次」的残余
#
# 第二遍（dedupe_spots_pass2.py）的两个漏点：
#   ① 距离阈值 0.2 km 偏紧（共青森林公园 0.206 / 达蓬山 0.207 / 西津渡 0.221 / 象山影视城 0.224 …）
#   ② 归一化会留下尾巴：「上海共青**国家**森林公园」与「上海共青森林公园」、
#      「慈溪市**龙山镇**达蓬山旅游度假区」与「…龙山镇达蓬山景区」判成不同
#   ③ 归一化只吃一次行政前缀：「浙江省杭州市**萧山区**杭州乐园景区」与「杭州乐园」判成不同
#
# 本遍口径（core = 去掉行政前缀与「景区/风景区/森林公园/旅游度假区」等类型后缀后的核心名）：
#   · 行政前缀剥离：① 本条目的 city/area 词元（长→短）② 通用正则 ^[\u4e00-\u9fa5]{2,4}(省|市|区|县)
#     每次剥离都要过「剩余部分不是通用设施词、且去掉类型后缀后仍 ≥2 字」的守卫
#   · 核心名相同 且 同城 且 距离 ≤ 0.30 km 且 核心名不是通用设施词（如「博物馆」）⇒ 判为重复
#   · 「博物馆」这类只剩通用词的条目一律不合并（淳安县博物馆 ≠ 临安区博物馆）
#
# 用法：python build/dedupe_spots_pass3.py            # dry-run，只出报告
#       python build/dedupe_spots_pass3.py --apply    # 真合并
import json, os, re, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPLY = '--apply' in sys.argv
MAX_KM = 0.30

PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
             '湖南省', '福建省', '广东省', '河北省', '四川省', '陕西省', '辽宁省', '云南省']
# 类型 / 设施后缀（长的先剥）
TYPE_SUF = re.compile(
    r'(国家级风景名胜区|国家森林公园|风景名胜区|自然保护区|旅游度假区|森林公园|风景林区|'
    r'风景区|景区|度假区|风景园|风景带)$')
PAREN = re.compile(r'[（(].*?[)）]')
# 通用设施词：核心名只剩这些 ⇒ 无法区分个体，一律不合并
GENERIC = re.compile(r'^(博物馆|纪念馆|展览馆|科技馆|体育馆|公园|广场|汽车站|火车站|机场|码头|'
                     r'游客中心|服务中心|风景区|景区|陵园|公墓|烈士陵园|植物园|动物园|水族馆|'
                     r'图书馆|体育馆|文化馆|美术馆|剧院|影剧院|会展中心|保税区|物流园|工业园)$')
ADMIN_RE = re.compile(r'^[\u4e00-\u9fa5]{2,4}(省|市|区|县)')


def jload(p):
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


def jdump(p, o):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(o, f, ensure_ascii=False, separators=(',', ':'))


def hav_km(a, b):
    import math
    R = 6371.0
    r = math.pi / 180
    dlat = (b[1] - a[1]) * r
    dlon = (b[0] - a[0]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a[1] * r) * math.cos(b[1] * r) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def suffix_free(s):
    t = TYPE_SUF.sub('', s).strip()
    return t if len(t) >= 2 else s


def admin_tokens(s):
    toks = []
    area = (s.get('area') or '').strip()
    city = (s.get('city') or '').strip()
    if area:
        toks.append(area)
        toks.append(re.sub(r'[省市区县]$', '', area))
    if city:
        toks.append(city + '市')
        toks.append(city)
    toks += PROVINCES
    out, seen = [], set()
    for t in toks:
        if t and len(t) >= 2 and t not in seen:
            seen.add(t)
            out.append(t)
    out.sort(key=len, reverse=True)
    return out


def core(s):
    """核心名：剥行政前缀 + 剥类型后缀。返回 (core, 是否因通用词而放弃剥离)"""
    n = PAREN.sub('', (s.get('name') or '')).strip()
    if not n:
        return ''
    toks = admin_tokens(s)
    for _ in range(6):
        hit = False
        for t in toks:
            if len(n) > len(t) and n.startswith(t):
                rem = n[len(t):]
                if len(suffix_free(rem)) >= 2 and not GENERIC.match(rem):
                    n = rem
                    hit = True
                    break
        if not hit:
            break
    for _ in range(4):
        mm = ADMIN_RE.match(n)
        if not mm:
            break
        rem = n[mm.end():]
        if len(suffix_free(rem)) < 2 or GENERIC.match(rem):
            break
        n = rem
    for _ in range(4):
        t = TYPE_SUF.sub('', n).strip()
        if t == n or len(t) < 2:
            break
        n = t
    return n.strip()


def main():
    spots_p = os.path.join(ROOT, 'data', 'spots.json')
    doc = jload(spots_p)
    spots = doc['spots']
    for s in spots:
        s['_core'] = core(s)

    grid = defaultdict(list)
    for s in spots:
        if s.get('lon') is None or s.get('lat') is None:
            continue
        grid[(round(s['lon'], 2), round(s['lat'], 2))].append(s)

    pairs = []
    seen = set()
    for (gx, gy), lst in grid.items():
        neigh = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                neigh += grid.get((gx + dx, gy + dy), [])
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                a, b = lst[i], lst[j]
                key = tuple(sorted([a['id'], b['id']]))
                if key in seen:
                    continue
                seen.add(key)
                d = hav_km((a['lon'], a['lat']), (b['lon'], b['lat']))
                if d > MAX_KM:
                    continue
                ca, cb = a['_core'], b['_core']
                if ca != cb or len(ca) < 2:
                    continue
                if GENERIC.match(ca):
                    continue                      # 只剩通用设施词 ⇒ 不合并（淳安/临安博物馆）
                if (a.get('city') or '') != (b.get('city') or ''):
                    continue                      # 不同城 ⇒ 不合并
                pairs.append((d, a, b, ca))

    pairs.sort(key=lambda x: x[0])
    print('SPOTS', len(spots))
    print('DUP_PAIRS(<=%.2fkm, 同城, 核心名相同, 非通用词)' % MAX_KM, len(pairs))
    for d, a, b, c in pairs:
        print('   %-12s %-32s | %-12s %-32s %.3fkm core=%s' % (
            a['id'], a['name'], b['id'], b['name'], d, c))

    report = {'maxKm': MAX_KM, 'before': len(spots), 'applied': APPLY,
              'pairs': [{'a': a['id'], 'an': a['name'], 'b': b['id'], 'bn': b['name'],
                         'km': round(d, 4), 'core': c,
                         'aCity': a.get('city'), 'aArea': a.get('area'), 'aSrc': a.get('src'),
                         'bCity': b.get('city'), 'bArea': b.get('area'), 'bSrc': b.get('src')}
                        for d, a, b, c in pairs]}
    jdump(os.path.join(ROOT, 'build', 'reports', 'dedupe3_dryrun.json'), report)

    if not APPLY:
        print('DRY-RUN 完毕：未写数据')
        return

    parent = {s['id']: s['id'] for s in spots}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for d, a, b, c in pairs:
        ra, rb = find(a['id']), find(b['id'])
        if ra != rb:
            parent[rb] = ra

    groups = defaultdict(list)
    for s in spots:
        groups[find(s['id'])].append(s)

    def rank(s):
        src = (s.get('src') or '')
        prov = 0 if src.startswith('prov') else 1
        lv = 0 if s.get('level') else 1
        desc = len(s.get('spot') or '')
        return (prov, lv, -desc, len(s['name']))

    photos_p = os.path.join(ROOT, 'build', 'assets', 'photos.json')
    photos = jload(photos_p)
    ctrip_p = os.path.join(ROOT, 'build', 'assets', 'ctrip_poi.json')
    ctrip = jload(ctrip_p)

    merged, dropped = [], []
    TEXT = ('spot', 'tips', 'tag', 'q', 'en')
    for gid, grp in groups.items():
        if len(grp) < 2:
            continue
        grp = sorted(grp, key=rank)
        keep = grp[0]
        for d in grp[1:]:
            for f in TEXT:
                if len(d.get(f) or '') > len(keep.get(f) or ''):
                    keep[f] = d[f]
            if not keep.get('level') and d.get('level'):
                keep['level'] = d['level']
            if not keep.get('lvConf') and d.get('lvConf'):
                keep['lvConf'] = d['lvConf']
            if d['id'] in photos and keep['id'] not in photos:
                photos[keep['id']] = photos.pop(d['id'])
            if d['id'] in ctrip and keep['id'] not in ctrip:
                ctrip[keep['id']] = ctrip.pop(d['id'])
            dropped.append({'id': d['id'], 'name': d['name'], 'city': d.get('city'),
                            'area': d.get('area'), 'src': d.get('src'), 'lon': d['lon'], 'lat': d['lat'],
                            'core': d['_core'], 'kept': keep['id']})
        merged.append({'kept': keep['id'], 'keptName': keep['name'], 'core': keep['_core'],
                       'members': [{'id': m['id'], 'name': m['name'], 'src': m.get('src'),
                                    'city': m.get('city'), 'lon': m['lon'], 'lat': m['lat']} for m in grp]})

    drop_ids = {d['id'] for d in dropped}
    doc['spots'] = [s for s in spots if s['id'] not in drop_ids]
    for s in doc['spots']:
        s.pop('_core', None)

    bak = os.path.join(ROOT, 'data', 'spots.pre-dedupe3.json')
    if not os.path.exists(bak):
        with open(bak, 'w', encoding='utf-8') as f:
            json.dump(jload(spots_p), f, ensure_ascii=False, separators=(',', ':'))
    with open(spots_p, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    jdump(photos_p, photos)
    jdump(ctrip_p, ctrip)

    ids = [s['id'] for s in doc['spots']]
    problems = []
    if len(ids) != len(set(ids)):
        problems.append('重复 id')
    if [k for k in photos if k not in set(ids)]:
        problems.append('photos 孤儿键')
    if [k for k in ctrip if k not in set(ids)]:
        problems.append('ctrip_poi 孤儿键')
    if any(not s.get('lon') or not s.get('lat') for s in doc['spots']):
        problems.append('缺坐标')

    out = {'applied': True, 'before': len(spots), 'after': len(doc['spots']),
           'mergedGroups': len(merged), 'droppedRecords': len(dropped),
           'merged': merged, 'dropped': dropped,
           'photos': len(photos), 'ctrip': len(ctrip), 'selfCheck': problems}
    jdump(os.path.join(ROOT, 'build', 'reports', 'dedupe3_report.json'), out)
    lines = ['PASS3 before=%d after=%d merged=%d dropped=%d photos=%d ctrip=%d selfCheck=%s' % (
        len(spots), len(doc['spots']), len(merged), len(dropped), len(photos), len(ctrip), problems or 'OK')]
    for m in merged:
        lines.append('   合并 %s | %s <= %s' % (m['core'], m['keptName'],
                     ' , '.join(x['name'] for x in m['members'] if x['id'] != m['kept'])))
    with open(os.path.join(ROOT, 'build', 'logs', 'dedupe3_report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('APPLIED: %d -> %d  merged=%d dropped=%d  selfCheck=%s' % (
        len(spots), len(doc['spots']), len(merged), len(dropped), problems or 'OK'))


if __name__ == '__main__':
    main()
