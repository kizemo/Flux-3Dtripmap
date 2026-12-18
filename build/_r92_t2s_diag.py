# r92 诊断：繁简差异导致的「景区重复」
# 用 Windows 自带 LCMapStringEx(LCMAP_SIMPLIFIED_CHINESE) 做繁→简转换（无需第三方库）
# 输出：build/_r92_t2s.txt
import ctypes, json, math, os

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
LCMAP_SIMPLIFIED_CHINESE = 0x02000000

def t2s(s):
    if not s:
        return s
    buf = ctypes.create_unicode_buffer(len(s) * 2 + 4)
    r = kernel32.LCMapStringEx('zh-CN', LCMAP_SIMPLIFIED_CHINESE, s, -1,
                               buf, len(buf), None, None, 0)
    if not r:
        return s
    return buf.value.split('\x00')[0]

def dist_km(a, b):
    R = 6371.0
    la1, lo1 = math.radians(a['lat']), math.radians(a['lon'])
    la2, lo2 = math.radians(b['lat']), math.radians(b['lon'])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = json.load(open(os.path.join(ROOT, 'data', 'spots.json'), encoding='utf-8'))
spots = data['spots']
L = []
L.append('spots 总数 = %d' % len(spots))

changed = [s for s in spots if t2s(s.get('name') or '') != (s.get('name') or '')]
L.append('含繁体字（name 繁简转换后有变化）的条目 = %d' % len(changed))
L.append('')
L.append('---- 含繁体字的条目明细 ----')
for s in changed:
    L.append('  id=%s  name=%s  ->  %s  level=%s  city=%s  area=%s  lon=%.5f lat=%.5f' %
             (s['id'], s['name'], t2s(s['name']), s.get('level'), s.get('city'), s.get('area'), s['lon'], s['lat']))

# 繁简归一后同名的组（真正的「景区重复」根因）
groups = {}
for s in spots:
    groups.setdefault(t2s(s.get('name') or ''), []).append(s)
dups = {k: v for k, v in groups.items() if len(v) > 1}
L.append('')
L.append('---- 繁简归一后同名组 = %d 组 / %d 条 ----' % (len(dups), sum(len(v) for v in dups.values())))
for k, v in sorted(dups.items(), key=lambda kv: -len(kv[1])):
    parts = []
    for s in v:
        d = dist_km(v[0], s)
        parts.append('%s(id=%s, %s, lon=%.5f lat=%.5f, %s, %.3fkm)' %
                     (s['name'], s['id'], s.get('level'), s['lon'], s['lat'], s.get('city'), d))
    L.append('  「%s」 x%d' % (k, len(v)))
    for p in parts:
        L.append('      ' + p)

# 与 app.js 一致的清洗后同名（含后缀剥离）——粗略版：直接按 name 分组即可，上面已覆盖
# 附：name 去掉「风景区/旅游区/景区/旅游度假区」后缀再分组
SUF = ['国家级旅游度假区', '旅游度假区', '风景旅游区', '风景名胜区', '旅游景区', '风景区', '景区',
       '旅游区', '度假区', '国家森林公园', '森林公园', '国家湿地公园', '湿地公园', '国家地质公园',
       '地质公园', '国家矿山公园', '矿山公园', '国家水利风景区', '水利风景区', '国家考古遗址公园',
       '考古遗址公园', '遗址公园', '生态旅游区', '国家生态旅游示范区', '文化产业园', '度假村', '保护区']
def strip_suf(n):
    for x in SUF:
        if n.endswith(x) and len(n) - len(x) >= 2:
            n = n[: -len(x)]
    return n
g2 = {}
for s in spots:
    g2.setdefault(strip_suf(t2s(s.get('name') or '')), []).append(s)
d2 = {k: v for k, v in g2.items() if len(v) > 1}
L.append('')
L.append('---- 繁简归一 + 去后缀后同名组 = %d 组 / %d 条 ----' % (len(d2), sum(len(v) for v in d2.values())))
for k, v in sorted(d2.items(), key=lambda kv: -len(kv[1])):
    if len(v) < 2:
        continue
    L.append('  「%s」 x%d : %s' % (k, len(v), ' | '.join('%s(%s,%.3fkm)' % (s['name'], s['id'], dist_km(v[0], s)) for s in v)))

out = os.path.join(ROOT, 'build', '_r92_t2s.txt')
open(out, 'w', encoding='utf-8').write('\n'.join(L))
print('\n'.join(L[:120]))
print('written:', out)
