# 2026-12-18e: r91 需求4 终值表（地级市口径 + 县口径 + 合并前后对比），全部回读盘上产物
import io, json, re, collections

SUF = re.compile(r'[山峰岭岗崖尖嶂崮岫]$')

PRE = {
    '丽水市': ['丽水市', '莲都区', '龙泉市', '青田县', '云和县', '庆元县', '缙云县', '遂昌县', '松阳县', '景宁畲族自治县', '景宁县'],
    '台州市': ['台州市', '椒江区', '黄岩区', '路桥区', '临海市', '温岭市', '玉环市', '三门县'],
    '合肥市': ['合肥市', '庐阳区', '瑶海区', '蜀山区', '包河区', '庐江县', '巢湖市', '肥东县', '肥西县', '长丰县'],
    '上饶市': ['上饶市', '信州区', '广丰区', '玉山县', '铅山县', '横峰县', '弋阳县', '余干县', '鄱阳县', '万年县', '婺源县'],
    '温州市': ['温州市', '鹿城区', '龙湾区', '瓯海区', '洞头区', '瑞安市', '永嘉县', '平阳县', '苍南县', '文成县', '泰顺县'],
    '滁州市': ['滁州市', '琅琊区', '南谯区', '来安县', '全椒县', '定远县', '凤阳县', '天长市', '明光市'],
    '宣城市': ['宣城市', '宣州区', '郎溪县', '泾县', '绩溪县', '旌德县', '宁国市'],
    '黄山市': ['黄山市', '屯溪区', '黄山区', '徽州区', '歙县', '休宁县', '黟县', '祁门县'],
}
COUNTY = {
    '景宁畲族自治县': ['景宁畲族自治县', '景宁县'],
    '龙泉市': ['龙泉市'],
    '庆元县': ['庆元县'],
    '瑞安市': ['瑞安市'],
    '温岭市': ['温岭市'],
    '玉环市': ['玉环市'],
    '铅山县': ['铅山县'],
    '玉山县': ['玉山县'],
    '横峰县': ['横峰县'],
    '婺源县': ['婺源县'],
    '庐江县': ['庐江县'],
    '定远县': ['定远县'],
    '凤阳县': ['凤阳县'],
    '盱眙县': ['盱眙县'],
    '横峰/三门/椒江/路桥/黄岩/包河/庐阳/瑶海/肥东/莲都': ['横峰县', '三门县', '椒江区', '路桥区', '黄岩区', '包河区', '庐阳区', '瑶海区', '肥东县', '莲都区'],
}


def load(p):
    d = json.load(io.open(p, encoding='utf-8'))
    return d['spots']


now = load(r'G:\SH_tripmap\data\spots.json')
before = load(r'G:\SH_tripmap\build\_r91_spots_backup.json')
out = []
out.append('合并前 spots = %d ; 合并后 spots = %d ; 增量 = %d' % (len(before), len(now), len(now) - len(before)))
lv = collections.Counter((s.get('level') or '未评级') for s in now)
out.append('合并后等级分布 = %s' % dict(lv))
out.append('')
out.append('=== 地级市口径（area 字段命中该市下辖区县）===')
out.append('市\t合并前\t新增后\t净增\t其中山名\t其中有等级')
for city, areas in PRE.items():
    b = [s for s in before if (s.get('area') or '') in areas]
    a = [s for s in now if (s.get('area') or '') in areas]
    nm = [s for s in a if SUF.search(s.get('name') or '')]
    lvl = [s for s in a if s.get('level')]
    out.append('%s\t%d\t%d\t%+d\t%d\t%d' % (city, len(b), len(a), len(a) - len(b), len(nm), len(lvl)))
out.append('')
out.append('=== 县口径 ===')
out.append('县\t合并前\t合并后\t净增\t其中山名\t其中有等级')
for cty, areas in COUNTY.items():
    b = [s for s in before if (s.get('area') or '') in areas]
    a = [s for s in now if (s.get('area') or '') in areas]
    nm = [s for s in a if SUF.search(s.get('name') or '')]
    lvl = [s for s in a if s.get('level')]
    out.append('%s\t%d\t%d\t%+d\t%d\t%d' % (cty, len(b), len(a), len(a) - len(b), len(nm), len(lvl)))
out.append('')
out.append('=== 新增 142 条的 area 落点 ===')
items = json.load(io.open(r'G:\SH_tripmap\build\_r91_newspots2.json', encoding='utf-8'))
items = items['spots'] if isinstance(items, dict) and 'spots' in items else items
c = collections.Counter((s.get('area') or '?') for s in items)
for k, v in sorted(c.items(), key=lambda x: -x[1]):
    out.append('   %s\t%d' % (k, v))
out.append('   新增总数 = %d' % len(items))
out.append('')
out.append('=== 三条新增山名 ===')
for s in now:
    if (s.get('name') or '') in ('敕木山', '怀玉山', '圣井山'):
        out.append('   %s | area=%s | level=%s | lat=%s lon=%s | src=%s' % (s['name'], s.get('area'), s.get('level'), s.get('lat'), s.get('lon'), s.get('src')))
out.append('')
out.append('=== 新增条目 driveMin 分布 ===')
dm = sorted(s.get('driveMin') for s in items if s.get('driveMin') is not None)
out.append('   min=%.1f max=%.1f ; >300min 的有 %d 条' % (dm[0], dm[-1], sum(1 for v in dm if v > 300)))
out.append('   有携程链接的 = %d' % sum(1 for s in items if s.get('ctripBiz') or s.get('src') == 'ctrip'))

txt = '\n'.join(out) + '\n'
io.open(r'G:\SH_tripmap\build\_r91_county_final.txt', 'w', encoding='utf-8').write(txt)
print(txt)
