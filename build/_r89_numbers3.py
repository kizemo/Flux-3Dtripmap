# 2026-12-18c 终值回读：所有数字落盘后再回读，不从摘要抄
import hashlib, json, re
from collections import Counter

ROOT = r'G:\SH_tripmap'
doc = json.load(open(ROOT + r'\data\spots.json', encoding='utf-8'))
spots = doc['spots']
ids = set(s['id'] for s in spots)
L = []
L.append('SPOTS_TOTAL=%d' % len(spots))

lv = Counter((s.get('lvConf') or 'none') for s in spots)
L.append('LEVELS=%s' % dict(lv))

city = Counter((s.get('city') or '') for s in spots)
L.append('CITY_COUNT=%d' % len([c for c in city if c]))
L.append('TOP_CITIES=%s' % city.most_common(12))

ctrip = json.load(open(ROOT + r'\build\assets\ctrip_poi.json', encoding='utf-8'))
L.append('CTRIP_POI_KEYS=%d' % len(ctrip))


def url_of(v):
    return v.get('url', '') if isinstance(v, dict) else str(v)


q = [k for k, v in ctrip.items() if '?' in url_of(v)]
L.append('CTRIP_WITH_QUERY=%d' % len(q))
orphan = [k for k in ctrip if k not in ids]
L.append('CTRIP_ORPHAN=%d %s' % (len(orphan), orphan[:5]))
hit = [k for k in ctrip if k in ids]
L.append('COVER_BY_FIELD id=%d (%.1f%%)' % (len(hit), 100.0 * len(hit) / len(spots)))

photos = json.load(open(ROOT + r'\build\assets\photos.json', encoding='utf-8'))
L.append('PHOTO_KEYS=%d' % len(photos))
L.append('PHOTO_ORPHAN=%d' % len([k for k in photos if k not in ids]))

wl = json.load(open(ROOT + r'\build\assets\water_labels.json', encoding='utf-8'))
L.append('WATER_LABELS_ITEMS=%d' % len(wl['items']))
wr = json.load(open(ROOT + r'\build\assets\water_region.json', encoding='utf-8'))
L.append('WATER_REGION_ITEMS=%d' % len(wr['items']))

raw = open(ROOT + r'\SH_tripmap.html', 'rb').read()
t = raw.decode('utf-8', errors='ignore')
L.append('HTML_BYTES=%d' % len(raw))
L.append('HTML_SHA256=%s' % hashlib.sha256(raw).hexdigest())
L.append('HTML_CTRIP_LINKS=%d' % t.count('you.ctrip.com/sight/'))
L.append('HTML_CTRIP_WITH_QUERY=%d' % len(re.findall(r'you\.ctrip\.com/sight/[^"\'\s]*\?', t)))
L.append('ANJI_LONGWANG_EXACT=%d' % t.count('https://you.ctrip.com/sight/anji686/55798.html'))

# 本轮 13 组合并后的剩余条数（同名计数应各为 1）
NAMES = ['城市绿谷', '绍兴博物馆', '城市生态森林公园', '梅园新村纪念馆', '镇国寺',
         '康馨文化园', '印山越国王陵', '共青森林公园', '达蓬山', '西津渡历史文化街区',
         '象山影视城', '明祖陵', '新四军纪念馆']
nc = Counter((s.get('name') or '') for s in spots)
for n in NAMES:
    L.append('RESIDUAL %s = %d' % (n, nc.get(n, 0)))
L.append('QIYUNSHAN_ROWS=%d' % len([s for s in spots if '齐云山' in (s.get('name') or '')]))

out = '\n'.join(L) + '\n'
open(ROOT + r'\build\_r89_numbers3.txt', 'w', encoding='utf-8').write(out)
print(out)
