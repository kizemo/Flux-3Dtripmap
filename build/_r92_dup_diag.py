# -*- coding: utf-8 -*-
"""r92 诊断：景区重复（同名 / 近同名 / 同位置），以及「图钉 + 山名标签」同屏重名。

输出：build/_r92_dup_diag.txt
"""
import json, math, os, re, sys, collections

ROOT = r'G:\SH_tripmap'
SPOTS = os.path.join(ROOT, 'data', 'spots.json')

# 复用项目里的显示名清洗逻辑（dedupe_spots_pass2.clean_name）
try:
    sys.path.insert(0, os.path.join(ROOT, 'build'))
    import dedupe_spots_pass2 as DSP
    def clean_name(s):
        return DSP.clean_name(s)
    HAVE_DSP = True
except Exception as e:
    HAVE_DSP = False
    print('WARN: import dedupe_spots_pass2 failed: %r' % (e,))
    PROVINCES = ['浙江省','江苏省','安徽省','上海市','山东省','河南省','湖北省','江西省',
                 '福建省','湖南省','河北省','山西省','陕西省','四川省','广东省','辽宁省']
    NAME_SUFFIX = re.compile(r'(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)$')
    def clean_name(s):
        raw = (s or {}).get('name') or ''
        n = re.sub(r'[（(].*?[)）]', '', raw).strip()
        full = []
        if (s or {}).get('area') and re.search(r'[省市区县]$', s['area']):
            full.append(s['area'])
        full += PROVINCES
        full.sort(key=len, reverse=True)
        bare = []
        if (s or {}).get('city'): bare.append(s['city'])
        if (s or {}).get('area'): bare.append(re.sub(r'[省市区县]$', '', s['area']))
        bare += [re.sub(r'[省市区县]$', '', p) for p in PROVINCES]
        bare = [b for b in bare if b and len(b) >= 2]
        bare.sort(key=len, reverse=True)
        out = n
        for a in full:
            if out.startswith(a):
                rest = out[len(a):].strip()
                if len(rest) >= 2:
                    out = rest
                    break
        for a in bare:
            if out.startswith(a):
                rest = out[len(a):].strip()
                if len(rest) >= 2 and not NAME_SUFFIX.match(rest):
                    out = rest
                    break
        prev = None
        while prev != out:
            prev = out
            out2 = NAME_SUFFIX.sub('', out).strip()
            if len(out2) >= 2:
                out = out2
        return out

MOUNTAIN_SUFFIX = re.compile(r'[山峰岭岗崖尖嶂崮岫]$')

def haversine(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    dlat, dlon = la2 - la1, lo2 - lo1
    h = math.sin(dlat/2)**2 + math.cos(la1)*math.cos(la2)*math.sin(dlon/2)**2
    return 2*R*math.asin(math.sqrt(h))

def main():
    with open(SPOTS, encoding='utf-8') as f:
        data = json.load(f)
    spots = data['spots']
    out = []
    def p(s=''):
        out.append(s)

    p('=== r92 景区重复诊断 ===')
    p('spots total = %d ; clean_name source = %s' % (len(spots), 'dedupe_spots_pass2' if HAVE_DSP else 'local-fallback'))
    p('')

    # ---------- A. 用户点名的关键词 ----------
    KEY = ['桃花岛', '普陀山']
    p('--- A. 用户点名关键词的原始条目 ---')
    for k in KEY:
        hits = [s for s in spots if k in (s.get('name') or '') or k in clean_name(s)]
        p('关键词「%s」命中 %d 条' % (k, len(hits)))
        for s in hits:
            p('   name=%-22s clean=%-16s level=%-6s area=%-14s city=%-6s lat=%.5f lon=%.5f tier=%s driveMin=%s id=%s'
              % (s.get('name'), clean_name(s), s.get('level'), (s.get('area') or '')[:14], s.get('city'),
                 s.get('lat'), s.get('lon'), s.get('tier'), s.get('driveMin'), s.get('id')))
        p('')

    # ---------- B. 显示名完全相同的组（≥2 条）----------
    p('--- B. 显示名(clean_name)完全相同的组 ---')
    groups = collections.defaultdict(list)
    for s in spots:
        groups[clean_name(s)].append(s)
    dup_groups = {k: v for k, v in groups.items() if len(v) > 1}
    p('同名组数 = %d' % len(dup_groups))
    le030 = 0
    for k, v in sorted(dup_groups.items(), key=lambda kv: -len(kv[1])):
        ds = []
        for i in range(len(v)):
            for j in range(i+1, len(v)):
                d = haversine((v[i]['lat'], v[i]['lon']), (v[j]['lat'], v[j]['lon']))
                ds.append((d, v[i], v[j]))
        mind = min(d[0] for d in ds)
        if mind <= 0.30:
            le030 += 1
        p('[%s] x%d  最近间距=%.3f km%s' % (k, len(v), mind, '  <=0.30km' if mind <= 0.30 else ''))
        for d, a, b in sorted(ds, key=lambda x: x[0]):
            p('    %.3f km  %s | %s   (%s / %s)  lv=%s/%s' % (
                d, a.get('name'), b.get('name'), (a.get('area') or ''), (b.get('area') or ''),
                a.get('level'), b.get('level')))
    p('')
    p('同名且最近间距<=0.30km 的组数（r89 基线应为 4）= %d' % le030)
    p('')

    # ---------- C. 近同名（互为子串 / 去后缀后相同）----------
    p('--- C. 近同名对（一方名字是另一方子串，或去通用后缀后相同），距离<=5km ---')
    pairs = []
    items = [(s, clean_name(s)) for s in spots]
    for i in range(len(items)):
        for j in range(i+1, len(items)):
            a, an = items[i]; b, bn = items[j]
            if an == bn:
                continue
            sub = (an in bn) or (bn in an)
            if not sub:
                continue
            d = haversine((a['lat'], a['lon']), (b['lat'], b['lon']))
            if d <= 5.0:
                pairs.append((d, a, b, an, bn))
    pairs.sort(key=lambda x: x[0])
    p('命中 %d 对' % len(pairs))
    for d, a, b, an, bn in pairs:
        p('    %.3f km  「%s」(%s) ~ 「%s」(%s)' % (d, an, a.get('area') or '', bn, b.get('area') or ''))
    p('')

    # ---------- D. 图钉 + 山名标签 同屏重名 ----------
    p('--- D. 显示名以山/峰/岭结尾的条目（图钉名 == 山名标签名 ⇒ 同屏重名）---')
    mts = [s for s in spots if MOUNTAIN_SUFFIX.search(clean_name(s))]
    p('山名后缀条目 = %d' % len(mts))
    p('（山名标签由 build/app.js 的 isMountainSpot 生成，判据 = shortName 后缀）')
    p('')

    # ---------- E. 同位置不同名（坐标几乎重合）----------
    p('--- E. 坐标几乎重合（<=0.15km）但显示名不同 ---')
    n = 0
    for i in range(len(items)):
        for j in range(i+1, len(items)):
            a, an = items[i]; b, bn = items[j]
            if an == bn:
                continue
            d = haversine((a['lat'], a['lon']), (b['lat'], b['lon']))
            if d <= 0.15:
                n += 1
                p('    %.3f km  「%s」(%s) ~ 「%s」(%s)  ids=%s/%s' % (
                    d, an, a.get('area') or '', bn, b.get('area') or '', a.get('id'), b.get('id')))
    p('共 %d 对' % n)

    txt = '\n'.join(out)
    with open(os.path.join(ROOT, 'build', '_r92_dup_diag.txt'), 'w', encoding='utf-8') as f:
        f.write(txt + '\n')
    print(txt[:6000])

main()
