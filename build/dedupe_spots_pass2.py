# -*- coding: utf-8 -*-
"""r89 第二遍去重：同一景点被登记成两条（名字是「行政前缀变体」）的残余重复。

第一遍（build/dedupe_spots.py）按「归一化名相同 + 同城」合并了 13 组，
但漏掉了这一类典型形态 —— 同一处景点在名录里同时存在「短名」与「行政区全名」两条：

    「横店影视城」            vs 「浙江省金华市东阳市横店影视城」
    「台州市天台山景区」      vs 「浙江省台州市天台山景区」
    「滁州市琅琊山景区」      vs 「琅琊山旅游区」
    「湖州市南浔古镇景区」    vs 「南浔古镇」

判据（两条都满足才合并，保守取向：宁可漏合，不可错合）：
  A. 位置：两点球面距离 ≤ 0.2 km
  B. 名称：按**产品自己的显示名归一规则**（build/app.js 的 cleanName，1:1 移植到
     本脚本）得到的名字相同，且该名字不是「公园 / 博物馆 / 古镇」这类纯通用设施词。

Rule B2（可选，--mode B2）：短名是长名的连续子串，且多出来的部分只由
     行政字（省市区县镇乡村州盟旗）或通用类型字（景区/旅游区/古镇/馆…）组成。

用法：
    python build/dedupe_spots_pass2.py            # dry-run，只出报告不写数据
    python build/dedupe_spots_pass2.py --apply    # 真合并（写 spots / photos / ctrip_poi）
"""
import json
import math
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPLY = "--apply" in sys.argv
MODE = "B2" if "--mode" in sys.argv and sys.argv[sys.argv.index("--mode") + 1] == "B2" else "A"

# ---------------------------------------------------------------- build/app.js cleanName 的 1:1 移植
PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
             '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省']
NAME_SUFFIX = re.compile(
    r'(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|自然风景区|风景区|景区|旅游区|度假区|'
    r'国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|'
    r'国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|'
    r'国家生态旅游示范区|文化产业园|度假村)$')   # 2026-12-18 r93：保护区不剥（同 app.js）
GENERIC_ONLY = re.compile(
    r'^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|旅游景区|风景旅游区|'
    r'风景名胜区|旅游度假区|生态旅游区|文化产业园|海洋公园|动物园|植物园|游乐园|影视城|步行街|'
    r'历史文化街区|遗址公园|森林公园|湿地公园|地质公园|矿山公园|水利风景区|考古遗址公园|'
    r'国家森林公园|国家湿地公园|国家地质公园|国家矿山公园|国家水利风景区|国家生态旅游示范区|'
    r'观光厅|展示馆|陈列馆|规划馆|科技馆|美术馆|纪念馆|博物馆|图书馆|体育馆|体育场|滑雪场|'
    r'高尔夫球场|度假酒店|温泉|水世界|古城|古镇|古城墙|城墙|老街|街区|新区|开发区|高新区|'
    r'保税区|自贸区|大学|学院|医院|车站|码头|机场|港口)$')
GENERIC_SET = set(GENERIC_ONLY.pattern.strip('^$').split('|'))
NAME_FIX = {'宁海湾横山岛': '海湾横山岛'}
ADMIN_RE = re.compile(r'^[\u4e00-\u9fa5]{2,4}(省|市|区|县)')
SINGLE_ADMIN = re.compile(r'^[省市区县]')
PAREN = re.compile(r'[（(].*?[)）]')


def clean_name(s):
    raw = s.get('name') or ''
    n = PAREN.sub('', raw).strip()
    if not n:
        return raw
    full_admin = []
    area = s.get('area')
    if area and re.search(r'[省市区县]$', area):
        full_admin.append(area)
    full_admin += PROVINCES
    full_admin.sort(key=len, reverse=True)
    bare = []
    city = s.get('city')
    if city:
        bare.append(city)
    if area:
        bare.append(re.sub(r'[省市区县]$', '', area))
    bare += [p[:-1] for p in PROVINCES]
    bare_city = sorted([a for a in bare if a and len(a) >= 2], key=len, reverse=True)

    def can_strip(rem):
        r = rem.strip()
        if not r or GENERIC_ONLY.match(r):
            return False
        return len(NAME_SUFFIX.sub('', r).strip()) >= 2

    for _ in range(6):
        hit = False
        for a in full_admin:
            if len(n) > len(a) and n.startswith(a):
                n = n[len(a):]
                hit = True
                break
        if not hit:
            break

    def strip_admin(cur):
        for _ in range(6):
            mm = ADMIN_RE.match(cur)
            if not mm or not can_strip(cur[mm.end():]):
                break
            cur = cur[mm.end():]
        for _ in range(4):
            mm = SINGLE_ADMIN.match(cur)
            if not mm or not can_strip(cur[1:]):
                break
            cur = cur[1:]
        return cur

    n = strip_admin(n)
    for _ in range(6):
        hit = False
        for a in bare_city:
            if len(n) > len(a) and n.startswith(a) and can_strip(n[len(a):]):
                n = n[len(a):]
                hit = True
                break
        if not hit:
            break
    n = strip_admin(n)
    for _ in range(4):
        t = NAME_SUFFIX.sub('', n).strip()
        if t == n or len(t) < 2:
            break
        n = t
    n = n.strip()
    if NAME_FIX.get(n):
        n = NAME_FIX[n]
    return n if len(n) >= 2 else raw


ADMIN_CH = set('省市区县镇乡村州盟旗')
TYPE_CH = set('景区旅游区风景旅游度假村古镇村寺塔阁庙馆纪念馆遗址旧址保护湿地乐园园')


def hav_km(a, b):
    Rr = 6371.0
    r = math.pi / 180
    dLat = (b[1] - a[1]) * r
    dLon = (b[0] - a[0]) * r
    h = math.sin(dLat / 2) ** 2 + math.cos(a[1] * r) * math.cos(b[1] * r) * math.sin(dLon / 2) ** 2
    return 2 * Rr * math.asin(math.sqrt(h))


def jload(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def jdump(p, o):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(o, f, ensure_ascii=False, indent=1)


def main():
    spots_p = os.path.join(ROOT, 'data', 'spots.json')
    doc = jload(spots_p)
    spots = doc['spots']
    for s in spots:
        s['_cn'] = clean_name(s)

    # 空间网格（0.02° ≈ 2 km），取 3x3 邻域找 ≤0.2 km 的候选对
    grid = defaultdict(list)
    for s in spots:
        if s.get('lon') is None or s.get('lat') is None:
            continue
        grid[(round(s['lon'], 2), round(s['lat'], 2))].append(s)

    pairs_a, pairs_b2 = [], []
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
                if d > 0.2:
                    continue
                ca, cb = a['_cn'], b['_cn']
                rec = {'a': {'id': a['id'], 'name': a['name'], 'cn': ca, 'city': a.get('city'),
                             'area': a.get('area'), 'src': a.get('src'), 'lon': a['lon'], 'lat': a['lat']},
                       'b': {'id': b['id'], 'name': b['name'], 'cn': cb, 'city': b.get('city'),
                             'area': b.get('area'), 'src': b.get('src'), 'lon': b['lon'], 'lat': b['lat']},
                       'km': round(d, 4)}
                if ca == cb and ca not in GENERIC_SET and len(ca) >= 2:
                    pairs_a.append(rec)
                else:
                    short, long_ = (ca, cb) if len(ca) <= len(cb) else (cb, ca)
                    if (len(short) >= 2 and short not in GENERIC_SET and short in long_
                            and all(ch in ADMIN_CH or ch in TYPE_CH for ch in long_.replace(short, ''))):
                        rec['rule'] = 'B2'
                        pairs_b2.append(rec)

    print('SPOTS', len(spots))
    print('RULE_A_PAIRS(same display name, same place)', len(pairs_a))
    print('RULE_B2_PAIRS(substring, admin/type only remainder)', len(pairs_b2))
    for tag, lst in (('A', pairs_a), ('B2', pairs_b2)):
        print('--- %s ---' % tag)
        for r in lst[:60]:
            print('   %-14s %-28s | %-14s %-28s  %.3fkm  cn=%s/%s' % (
                r['a']['id'], r['a']['name'], r['b']['id'], r['b']['name'], r['km'], r['a']['cn'], r['b']['cn']))

    report = {'mode': MODE, 'applied': APPLY, 'before': len(spots),
              'ruleA': pairs_a, 'ruleB2': pairs_b2}

    if not APPLY:
        jdump(os.path.join(ROOT, 'build', 'reports', 'dedupe2_dryrun.json'), report)
        print('DRY-RUN 完毕：未写数据，报告 build/reports/dedupe2_dryrun.json')
        return

    # ---- 真合并：Rule A 一定做；Rule B2 仅在 MODE=B2 时做
    targets = list(pairs_a) + (list(pairs_b2) if MODE == 'B2' else [])
    parent = {s['id']: s['id'] for s in spots}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    for r in targets:
        union(r['a']['id'], r['b']['id'])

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
                            'cn': d['_cn'], 'kept': keep['id']})
        merged.append({'kept': keep['id'], 'keptName': keep['name'], 'cn': keep['_cn'],
                       'members': [{'id': m['id'], 'name': m['name'], 'src': m.get('src'),
                                    'city': m.get('city'), 'lon': m['lon'], 'lat': m['lat']} for m in grp]})

    drop_ids = {d['id'] for d in dropped}
    doc['spots'] = [s for s in spots if s['id'] not in drop_ids]
    for s in doc['spots']:
        s.pop('_cn', None)

    # 备份
    bak = os.path.join(ROOT, 'data', 'spots.pre-dedupe2.json')
    if not os.path.exists(bak):
        with open(bak, 'w', encoding='utf-8') as f:
            json.dump(jload(spots_p), f, ensure_ascii=False, separators=(',', ':'))
    with open(spots_p, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    jdump(photos_p, photos)
    jdump(ctrip_p, ctrip)

    # ---- 自查
    ids = [s['id'] for s in doc['spots']]
    problems = []
    if len(ids) != len(set(ids)):
        problems.append('重复 id')
    orph_p = [k for k in photos if k not in set(ids)]
    if orph_p:
        problems.append('photos 孤儿键 %d' % len(orph_p))
    orph_c = [k for k in ctrip if k not in set(ids)]
    if orph_c:
        problems.append('ctrip_poi 孤儿键 %d' % len(orph_c))
    for s in doc['spots']:
        s['_cn'] = clean_name(s)
    left = []
    for r in targets:
        a = next((x for x in doc['spots'] if x['id'] == r['a']['id']), None)
        b = next((x for x in doc['spots'] if x['id'] == r['b']['id']), None)
        if a and b:
            left.append((a['id'], b['id']))
    if left:
        problems.append('合并后仍有 %d 对目标共存' % len(left))
    for s in doc['spots']:
        s.pop('_cn', None)

    report.update({'after': len(doc['spots']), 'mergedGroups': len(merged),
                   'droppedRecords': len(dropped), 'merged': merged, 'dropped': dropped,
                   'photos': {'keysBefore': len(photos), 'keysAfter': len(photos)},
                   'ctrip': {'keysBefore': len(ctrip), 'keysAfter': len(ctrip)},
                   'selfCheck': {'pass': not problems, 'problems': problems}})
    jdump(os.path.join(ROOT, 'build', 'reports', 'dedupe2_report.json'), report)

    lines = ['景区数据去重（第二遍 · 坐标级）  build/dedupe_spots_pass2.py',
             '生成时间: %s' % __import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
             '', '【总览】', '  规则 A（显示名相同 + 同位置 ≤0.2km）: %d 对' % len(pairs_a),
             '  规则 B2（子串 + 行政/类型余量）: %d 对' % len(pairs_b2),
             '  合并组数: %d   删除条目数: %d' % (len(merged), len(dropped)),
             '  景点总数: %d → %d' % (len(spots), len(doc['spots'])),
             '  photos 键: %d   ctrip_poi 键: %d' % (len(photos), len(ctrip)),
             '', '【自查】', '  %s %s' % ('通过' if not problems else '不通过', problems or ''),
             '', '【合并明细】']
    for m in merged:
        lines.append('  · %s（显示名 %s）' % (m['keptName'], m['cn']))
        for mm in m['members']:
            lines.append('      %-14s %-30s src=%-12s city=%-6s (%.5f,%.5f)' % (
                mm['id'], mm['name'], mm['src'], mm['city'], mm['lon'], mm['lat']))
    with open(os.path.join(ROOT, 'build', 'logs', 'dedupe2_report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('APPLIED: %d → %d，合并 %d 组，删除 %d 条，自查 %s' % (
        len(spots), len(doc['spots']), len(merged), len(dropped), 'PASS' if not problems else problems))


if __name__ == '__main__':
    main()
