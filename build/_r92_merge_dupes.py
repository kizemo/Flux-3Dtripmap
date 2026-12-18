# -*- coding: utf-8 -*-
"""r92：修 r89 数据层回归 —— 合并 2 组「同位置同名」重复条目，并把 name/q/spot 全字段繁简归一。

背景：r92 把 10 条繁体 name 统一为简体后，r89 判据「需求4 同位置同名重复 = 0」暴露出
      2 对此前被繁体差异掩盖的重复（r89 轮里它们文本不等 ⇒ 判据不报）：
        ① 南禅寺  sf82ae9c2(atlas, 无携程链接)  vs  scbb2f593(ctrip_missing, 有携程详情页)
        ② 东林书院 s6bf835f8(atlas, 无携程链接)  vs  sa5a12845(prov_jiangsu, 有携程详情页)
      两对里「无携程链接」的那条正好是冗余项 ⇒ 删除它不会产生携程孤儿键。

做法：① 备份原文件；② 逐字自检 JSON 序列化风格（必须能被 json.dumps 逐字还原）；
      ③ 删除 2 条冗余记录；④ name/q/spot 三类文本字段统一转简体；
      ⑤ 自带 r89 同款判据（cn() 归一 + haversine ≤0.25km）复算 = 0；⑥ 携程孤儿键 = 0；
      ⑦ 校验全库无繁体残留。
输出：build/_r92_merge_dupes.txt
"""
import ctypes, io, json, math, os, shutil

ROOT = r'G:\SH_tripmap'
P = os.path.join(ROOT, 'data', 'spots.json')
BK = os.path.join(ROOT, 'build', '_r92_spots_backup_premerge.json')
LOG = os.path.join(ROOT, 'build', '_r92_merge_dupes.txt')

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


# ---- r89 同款判据（从 build/_probe_r89.mjs 逐字搬运） ----
PROV = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省', '福建省',
        '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省']
SUF = r'(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)$'
GEN = r'^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|影视城|遗址公园|森林公园|湿地公园|地质公园|矿山公园|海洋公园|动物园|植物园|游乐园|步行街|历史文化街区|古城|古镇|老街|街区|纪念馆|博物馆|图书馆|美术馆|科技馆|规划馆|展览馆|烈士陵园)$'


def cn(s):
    n = re_sub_parens(s.get('name') or '').strip()
    for p in PROV:
        if n.startswith(p) and len(n) > len(p) + 1:
            n = n[len(p):]
    m = re_match_admin(n)
    while m and len(n) > len(m[0]) + 1:
        n = n[len(m[0]):]
        m = re_match_admin(n)
    t = re_sub_suffix(n)
    return t if len(t) >= 2 else n


import re
_re_parens = re.compile(r'[（(].*?[)）]')
_re_admin = re.compile(r'^[\u4e00-\u9fa5]{2,4}(省|市|区|县)')
_re_suf = re.compile(SUF)
_re_gen = re.compile(GEN)


def re_sub_parens(s):
    return _re_parens.sub('', s)


def re_match_admin(n):
    return _re_admin.match(n)


def re_sub_suffix(n):
    return _re_suf.sub('', n).strip()


def hav_km(a, b):
    R = 6371.0
    la1, lo1 = math.radians(a['lat']), math.radians(a['lon'])
    la2, lo2 = math.radians(b['lat']), math.radians(b['lon'])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    h = max(0.0, h)  # 浮点误差可能让 h 变成极小负数 ⇒ sqrt 报错
    return 2 * R * math.asin(math.sqrt(h))


L = []
raw = io.open(P, encoding='utf-8', newline='').read()
data = json.loads(raw)

# ① 序列化风格自检：挑出能逐字还原原文件的那种写法
STYLE = None
for kw in ({'ensure_ascii': False}, {'ensure_ascii': False, 'indent': 2},
           {'ensure_ascii': True}, {'ensure_ascii': True, 'indent': 2}):
    if json.dumps(data, **kw) == raw:
        STYLE = kw
        break
if STYLE is None:
    L.append('!! 无法逐字还原原 JSON 风格，中止（避免重排文件）')
    open(LOG, 'w', encoding='utf-8').write('\n'.join(L))
    raise SystemExit('format-mismatch')
L.append('序列化风格 = %s（逐字还原自检通过）' % STYLE)

# ② 备份
if not os.path.exists(BK):
    shutil.copyfile(P, BK)
    L.append('已备份原文件 -> %s（%d B）' % (BK, os.path.getsize(BK)))
else:
    L.append('备份已存在，跳过：%s' % BK)

# ③ 删除 2 条冗余记录
DROP = {'sf82ae9c2': '南禅寺（atlas，无携程链接）', 's6bf835f8': '东林书院（atlas，无携程链接）'}
KEEP = {'scbb2f593': '南禅寺（有携程详情页）', 'sa5a12845': '无锡市东林书院（有携程详情页）'}
before = len(data['spots'])
data['spots'] = [s for s in data['spots'] if s.get('id') not in DROP]
removed = before - len(data['spots'])
L.append('删除冗余记录 %d 条：%s' % (removed, '、'.join('%s=%s' % (k, v) for k, v in DROP.items())))
L.append('保留：%s' % '、'.join('%s=%s' % (k, v) for k, v in KEEP.items()))
L.append('spots 总数：%d -> %d' % (before, len(data['spots'])))

# ④ name / q / spot 繁简归一
n_name = n_q = n_spot = 0
other_trad = []
for s in data['spots']:
    nm = s.get('name') or ''
    if t2s(nm) != nm:
        s['name'] = t2s(nm); n_name += 1
    if isinstance(s.get('q'), list):
        for i, q in enumerate(s['q']):
            if t2s(q) != q:
                s['q'][i] = t2s(q); n_q += 1
    sp = s.get('spot')
    if isinstance(sp, str) and t2s(sp) != sp:
        s['spot'] = t2s(sp); n_spot += 1
    for k, v in s.items():
        if k in ('name', 'q', 'spot'):
            continue
        if isinstance(v, str) and t2s(v) != v:
            other_trad.append((s.get('id'), k))
L.append('繁简归一：name %d 处、q %d 处、spot %d 处' % (n_name, n_q, n_spot))
L.append('其它字段仍有繁体（未改，仅记录）：%s' % (other_trad if other_trad else '无'))

out = json.dumps(data, **STYLE)
io.open(P, 'w', encoding='utf-8', newline='').write(out)
L.append('已写回 %s（%d B）' % (P, os.path.getsize(P)))

# ⑤ 自检：r89 同位置同名判据复算
SP = data['spots']
dup = []
for i in range(len(SP)):
    for j in range(i + 1, len(SP)):
        a, b = SP[i], SP[j]
        if a.get('lon') is None or b.get('lon') is None:
            continue
        km = hav_km(a, b)
        if km > 0.25:
            continue
        ca, cb = cn(a), cn(b)
        if ca == cb and not _re_gen.search(ca):
            dup.append((a['name'], b['name'], a['id'], b['id'], round(km, 3)))
L.append('r89 判据复算：同位置同名重复对 = %d %s' % (len(dup), dup if dup else ''))

# ⑥ 自检：携程孤儿键 + 覆盖率
cp_p = os.path.join(ROOT, 'build', 'assets', 'ctrip_poi.json')
cp = json.load(io.open(cp_p, encoding='utf-8'))
ids = set(s['id'] for s in SP)
orph = [k for k in cp if k not in ids]
L.append('携程孤儿键 = %d %s' % (len(orph), orph[:5] if orph else ''))
L.append('携程详情页覆盖率 = %d/%d = %.1f%%（判据 ≥60%%）' %
         (sum(1 for s in SP if s['id'] in cp), len(SP),
          100.0 * sum(1 for s in SP if s['id'] in cp) / max(1, len(SP))))

# ⑦ 自检：全库繁体残留
resid = []
for s in SP:
    for k in ('name', 'spot'):
        v = s.get(k)
        if isinstance(v, str) and t2s(v) != v:
            resid.append((s['id'], k, v))
    for q in (s.get('q') or []):
        if t2s(q) != q:
            resid.append((s['id'], 'q', q))
L.append('繁体残留（name/spot/q）= %d %s' % (len(resid), resid[:5] if resid else ''))

# ⑧ 齐云山仍只留 1 条
qy = [s['id'] for s in SP if '齐云山' in (s.get('name') or '')]
L.append('齐云山条目 = %d %s' % (len(qy), qy))

L.append('')
L.append('VERDICT = %s' % ('PASS' if (len(dup) == 0 and len(orph) == 0 and len(resid) == 0 and len(qy) == 1) else 'FAIL'))
open(LOG, 'w', encoding='utf-8').write('\n'.join(L))
print('\n'.join(L))
