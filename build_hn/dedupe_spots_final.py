# 2026-12-18c 最终一遍去重：显式配对清单（残余「同一景点被标两次」）
#
# 背景：
#   · pass1（同名+同城）→ 2618→2604；pass2（显示名归一 + ≤0.2km）→ 2604→2453
#   · pass3 试过自动「核心名」匹配（剥行政前缀 + 剥类型后缀），dry-run 只抓到 6 对，
#     漏掉 8 对：原因是 ADMIN_RE 贪婪吃掉「市昆山市」这类前缀，剥出来的核心名对不上。
#     ⇒ 不再调名字剥离规则，改用**显式配对清单**：每对都写死 id，合并前重验。
#
# 清单来源（盘上证据）：
#   · build/_r89_dup_audit.txt —— 按 app.js clean_name 口径，≤0.30km 同名对 15 组，
#     其中 4 组是「淳安县博物馆 / 临安区博物馆」这类**只差行政区**的假阳性 ⇒ 排除，
#     余 11 组为真重复。
#   · pass3 dry-run 额外发现 2 组同名近距对（audit 的 cn 口径没归到一起）⇒ 并入。
#   合计 13 组。
#
# 合并规则（沿用 pass2/pass3）：
#   保留 rank 最高者（prov 来源 > 有等级 > 描述更长 > 名称更长），TEXT 字段取长，
#   level/lvConf 补齐，photos / ctrip_poi 键迁移；先备份 data/spots.pre-dedupe-final.json。
#
# 用法：python build/dedupe_spots_final.py           # 校验 + dry-run，不写数据
#       python build/dedupe_spots_final.py --apply   # 真合并
import json, math, os, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPLY = '--apply' in sys.argv
MAX_KM = 0.30

# (a, b, 期望 km 上限) —— a/b 为保留候选；实际保留由 rank 决定
CURATED = [
    ('s1d63ecf6', 's4b3e7d7d'),   # 南通市城市绿谷 / 城市绿谷            0.032
    ('s27dbfb5d', 'scfaf12b4'),   # …越城区绍兴博物馆景区 / 绍兴博物馆  0.062
    ('s2e4e1b72', 's7c9b3fc6'),   # 苏州市昆山市城市生态森林公园景区 / 昆山市城市生态森林公园 0.055
    ('s61f6bf49', 's75b7d761'),   # 南京市梅园新村纪念馆 / 梅园新村纪念馆 0.057
    ('s678202e9', 's8b695bcf'),   # 扬州高邮市镇国寺 / 镇国寺            0.071
    ('sa5415f6c', 's8d78a475'),   # 浙江省嘉兴市桐乡市康馨文化园景区 / 桐乡市康馨文化园景区 0.125
    ('s7315d492', 's79119594'),   # 浙江省绍兴市柯桥区印山越国王陵景区 / 柯桥区印山越国王陵景区 0.185
    ('s8941c6ec', 's38cafaf8'),   # 上海共青森林公园 / 上海共青国家森林公园 0.206
    ('s3f7351f3', 'scb664544'),   # …慈溪市龙山镇达蓬山旅游度假区 / 慈溪市龙山镇达蓬山景区 0.207
    ('s54496def', 'se4c4cc6f'),   # 镇江市西津渡历史文化街区 / 西津渡历史文化街区 0.221
    ('s93c54774', 's25460a40'),   # 浙江省宁波市象山县象山影视城景区 / 象山县象山影视城景区 0.224
    ('s6ce8e356', 's8ff21be3'),   # 明祖陵 / 淮安市明祖陵景区            0.258
    ('s692c9eb9', 's1248a34d'),   # 新四军纪念馆 / 盐城新四军纪念馆      0.275
    ('sa26ddc96', 's493cc4c3'),   # 杭州乐园 / 浙江省杭州市萧山区杭州乐园景区 0.000
    ('s84ee1cd2', 's5cb6ce48'),   # 龙游民居苑 / 浙江省衢州市龙游县龙游民居苑景区 0.000
]

# 明确不合并的「只差行政区」的通用设施（留档，防止以后有人误合并）
KEEP_ASIS = [
    ('s5e441e06', 's537369a3'),   # 淳安县博物馆 / 临安区博物馆
    ('sd3ca4ec8', 's4a8c514a'),   # 温岭市博物馆 / 路桥区博物馆
    ('sd3ca4ec8', 's9e58bc7a'),   # 温岭市博物馆 / 台州市博物馆
    ('s4a8c514a', 's9e58bc7a'),   # 路桥区博物馆 / 台州市博物馆
]


def jload(p):
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


def jdump(p, o):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(o, f, ensure_ascii=False, separators=(',', ':'))


def hav_km(a, b):
    R = 6371.0
    r = math.pi / 180
    dlat = (b[1] - a[1]) * r
    dlon = (b[0] - a[0]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a[1] * r) * math.cos(b[1] * r) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def rank(s):
    src = (s.get('src') or '')
    prov = 0 if src.startswith('prov') else 1
    lv = 0 if s.get('level') else 1
    desc = len(s.get('spot') or '')
    return (prov, lv, -desc, len(s['name']))


def ctrip_quality(v):
    """越大越好：详情页 > 列表页 > 搜索页"""
    u = v if isinstance(v, str) else (v or {}).get('url', '') or ''
    if '/sight/' in u and '.html' in u and '?' not in u:
        return 3
    if '/sight/' in u:
        return 2
    return 1


def main():
    spots_p = os.path.join(ROOT, 'data', 'spots.json')
    doc = jload(spots_p)
    spots = doc['spots']
    by_id = {s['id']: s for s in spots}

    # ---------- 1. 校验每一对 ----------
    # 幂等：已合并过的配对（报告里有记录）直接跳过
    rep_p = os.path.join(ROOT, 'build', 'reports', 'dedupe_final_report.json')
    done = set()
    if os.path.exists(rep_p):
        try:
            for m in jload(rep_p).get('pairs', []):
                done.add(frozenset((m['kept'], m['dropped'])))
        except Exception:
            pass
    pairs, problems, skipped = [], [], []
    for a_id, b_id in CURATED:
        if frozenset((a_id, b_id)) in done:
            skipped.append((a_id, b_id))     # 上一轮已合并（幂等重跑）
            continue
        a, b = by_id.get(a_id), by_id.get(b_id)
        if not a or not b:
            problems.append('id 不存在: %s / %s' % (a_id, b_id))
            continue
        d = hav_km((a['lon'], a['lat']), (b['lon'], b['lat']))
        if d > MAX_KM:
            problems.append('距离超限 %.3fkm: %s / %s' % (d, a['name'], b['name']))
            continue
        if (a.get('city') or '') != (b.get('city') or ''):
            problems.append('不同城: %s / %s' % (a['name'], b['name']))
            continue
        pairs.append((d, a, b))

    print('SPOTS', len(spots))
    print('CURATED_PAIRS 校验通过 %d / %d（已合并跳过 %d）' % (len(pairs), len(CURATED), len(skipped)))
    for d, a, b in pairs:
        print('   %-11s %-30s | %-11s %-30s %.3fkm' % (a['id'], a['name'], b['id'], b['name'], d))
    if problems:
        print('校验失败：')
        for p in problems:
            print('  !', p)
        print('ABORT：未写任何数据')
        return

    # ---------- 2. 合并（同 rank / 键迁移 / 备份） ----------
    photos_p = os.path.join(ROOT, 'build', 'assets', 'photos.json')
    ctrip_p = os.path.join(ROOT, 'build', 'assets', 'ctrip_poi.json')
    photos = jload(photos_p)
    ctrip = jload(ctrip_p)

    TEXT = ('spot', 'tips', 'tag', 'q', 'en')
    merged, dropped = [], []
    for d, a, b in pairs:
        grp = sorted([a, b], key=rank)
        keep, drop = grp[0], grp[1]
        for f in TEXT:
            if len(drop.get(f) or '') > len(keep.get(f) or ''):
                keep[f] = drop[f]
        if not keep.get('level') and drop.get('level'):
            keep['level'] = drop['level']
        if not keep.get('lvConf') and drop.get('lvConf'):
            keep['lvConf'] = drop['lvConf']
        if drop['id'] in photos:
            if keep['id'] not in photos:
                photos[keep['id']] = photos.pop(drop['id'])
            else:
                photos.pop(drop['id'], None)
        if drop['id'] in ctrip:
            if keep['id'] not in ctrip:
                ctrip[keep['id']] = ctrip.pop(drop['id'])
            elif ctrip_quality(ctrip.get(drop['id'])) > ctrip_quality(ctrip.get(keep['id'])):
                ctrip[keep['id']] = ctrip.pop(drop['id'])
            else:
                ctrip.pop(drop['id'], None)
        dropped.append({'id': drop['id'], 'name': drop['name'], 'city': drop.get('city'),
                        'area': drop.get('area'), 'src': drop.get('src'),
                        'lon': drop['lon'], 'lat': drop['lat'], 'kept': keep['id'],
                        'keptName': keep['name'], 'km': round(d, 4)})
        merged.append({'kept': keep['id'], 'keptName': keep['name'],
                       'dropped': drop['id'], 'droppedName': drop['name'], 'km': round(d, 4)})

    if not APPLY:
        print('DRY-RUN 完毕：未写数据（将合并 %d 组 / 删 %d 条）' % (len(merged), len(dropped)))
        return

    drop_ids = {x['id'] for x in dropped}
    doc['spots'] = [s for s in spots if s['id'] not in drop_ids]
    bak = os.path.join(ROOT, 'data', 'spots.pre-dedupe-final.json')
    if not os.path.exists(bak):
        with open(bak, 'w', encoding='utf-8') as f:
            json.dump(jload(spots_p), f, ensure_ascii=False, separators=(',', ':'))
    with open(spots_p, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    jdump(photos_p, photos)
    jdump(ctrip_p, ctrip)

    ids = [s['id'] for s in doc['spots']]
    idset = set(ids)
    checks = []
    if len(ids) != len(idset):
        checks.append('重复 id')
    if [k for k in photos if k not in idset]:
        checks.append('photos 孤儿键')
    if [k for k in ctrip if k not in idset]:
        checks.append('ctrip_poi 孤儿键')
    if any(s.get('lon') is None or s.get('lat') is None for s in doc['spots']):
        checks.append('缺坐标')
    if drop_ids & idset:
        checks.append('被删 id 仍在列表')

    out = {'applied': True, 'before': len(spots), 'after': len(doc['spots']),
           'merged': len(merged), 'dropped': len(dropped),
           'pairs': merged, 'droppedRecords': dropped,
           'photos': len(photos), 'ctrip': len(ctrip), 'selfCheck': checks,
           'keepAsIs': [{'a': a, 'b': b} for a, b in KEEP_ASIS]}
    jdump(os.path.join(ROOT, 'build', 'reports', 'dedupe_final_report.json'), out)

    lines = ['DEDUPE_FINAL before=%d after=%d merged=%d dropped=%d photos=%d ctrip=%d selfCheck=%s' % (
        len(spots), len(doc['spots']), len(merged), len(dropped), len(photos), len(ctrip), checks or 'OK')]
    for m in merged:
        lines.append('   %.3fkm  保留 %s「%s」← 删 %s「%s」' % (
            m['km'], m['kept'], m['keptName'], m['dropped'], m['droppedName']))
    with open(os.path.join(ROOT, 'build', 'logs', 'dedupe_final_report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('APPLIED: %d -> %d  merged=%d dropped=%d  selfCheck=%s' % (
        len(spots), len(doc['spots']), len(merged), len(dropped), checks or 'OK'))


if __name__ == '__main__':
    main()
