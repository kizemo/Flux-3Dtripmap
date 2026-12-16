# -*- coding: utf-8 -*-
"""r79 名称规则试算：复刻 app.js 的 cleanName（现有逻辑），再叠加新规则，
报告 (a) 用户 4 个样例的新旧输出 (b) 仍以 省/市/区/县 开头的标签 (c) 「行政区首字残留」规则会命中哪些名称
"""
import io
import json
import re

PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
             '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省']
NAME_SUFFIX = re.compile(r'(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)$')
GENERIC_ONLY = re.compile(r'^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|旅游景区|风景旅游区|风景名胜区|旅游度假区|生态旅游区|文化产业园|海洋公园|动物园|植物园|游乐园|影视城|步行街|历史文化街区|遗址公园|森林公园|湿地公园|地质公园|矿山公园|水利风景区|考古遗址公园|国家森林公园|国家湿地公园|国家地质公园|国家矿山公园|国家水利风景区|国家考古遗址公园|国家生态旅游示范区|观光厅|展示馆|陈列馆|规划馆|科技馆|美术馆|纪念馆|博物馆|图书馆|体育馆|体育场|滑雪场|高尔夫球场|度假酒店|温泉|水世界|古城|古镇|古城墙|城墙|老街|街区|新区|开发区|高新区|保税区|自贸区|大学|学院|医院|车站|码头|机场|港口)$')
ADMIN_RE = re.compile(r'^[\u4e00-\u9fa5]{2,4}(省|市|区|县)')
ADMIN_CHAR_RE = re.compile(r'^[省市区县]')


def clean(s, new=False, first_char_rule=False):
    raw = s.get('name') or ''
    n = re.sub(r'[（(].*?[)）]', '', raw).strip()
    if not n:
        return raw
    full_admin = []
    area = s.get('area') or ''
    if area and re.search(r'[省市区县]$', area):
        full_admin.append(area)
    full_admin += PROVINCES
    full_admin.sort(key=len, reverse=True)
    bare = []
    if s.get('city'):
        bare.append(s['city'])
    if area:
        bare.append(re.sub(r'[省市区县]$', '', area))
    bare += [re.sub(r'[省市区县]$', '', p) for p in PROVINCES]
    bare_city = sorted([a for a in bare if a and len(a) >= 2], key=len, reverse=True)

    def can_strip(rem):
        r = rem.strip()
        if not r or GENERIC_ONLY.match(r):
            return False
        return len(NAME_SUFFIX.sub('', r).strip()) >= 2

    if new:
        g = 0
        while g < 8:
            g += 1
            m = ADMIN_RE.match(n)
            if not m:
                break
            rest = n[m.end():].strip()
            if not can_strip(rest):
                break
            n = rest
    g = 0
    while g < 6:
        g += 1
        hit = False
        for a in full_admin:
            if len(n) > len(a) and n.startswith(a):
                n = n[len(a):]
                hit = True
                break
        if not hit:
            break
    g = 0
    while g < 6:
        g += 1
        hit = False
        for a in bare_city:
            if len(n) > len(a) and n.startswith(a) and can_strip(n[len(a):]):
                n = n[len(a):]
                hit = True
                break
        if not hit:
            break
    if new:
        g = 0
        while g < 3:
            g += 1
            if not ADMIN_CHAR_RE.match(n):
                break
            rest = n[1:].strip()
            if len(rest) < 2:
                break
            n = rest
    g = 0
    while g < 4:
        g += 1
        t = NAME_SUFFIX.sub('', n).strip()
        if t == n or len(t) < 2:
            break
        n = t
    n = n.strip()
    return n if len(n) >= 2 else raw


def main():
    d = json.load(io.open(r'G:\SH_tripmap\data\spots.json', encoding='utf-8'))
    spots = d['spots']
    old = [clean(s) for s in spots]
    new = [clean(s, new=True) for s in spots]
    print("changed %d / %d" % (sum(1 for a, b in zip(old, new) if a != b), len(spots)))
    print("\n== 用户样例 ==")
    for kw in ['乌镇', '天目山', '严子陵', '横山岛']:
        for s, o, nw in zip(spots, old, new):
            if kw in s['name']:
                print("  %-34s old=%-16s new=%s" % (s['name'], o, nw))
    print("\n== 旧输出以行政字开头 ==")
    bad_old = [(s['name'], o) for s, o in zip(spots, old) if ADMIN_CHAR_RE.match(o)]
    print("  count %d" % len(bad_old))
    for a, b in bad_old[:15]:
        print("   ", a, '->', b)
    print("\n== 新输出以行政字开头 ==")
    bad_new = [(s['name'], nw) for s, nw in zip(spots, new) if ADMIN_CHAR_RE.match(nw)]
    print("  count %d" % len(bad_new))
    for a, b in bad_new[:15]:
        print("   ", a, '->', b)
    print("\n== 新输出仍含 *省/*市/*区/*县 前缀（前 6 字内）==")
    hit = [(s['name'], nw) for s, nw in zip(spots, new) if re.search(r'^[\u4e00-\u9fa5]{1,4}[省市区县]', nw)]
    print("  count %d" % len(hit))
    for a, b in hit[:25]:
        print("   ", a, '->', b)
    print("\n== 全部新旧差异（前 60）==")
    k = 0
    for s, o, nw in zip(spots, old, new):
        if o != nw:
            k += 1
            if k <= 60:
                print("   %-36s %-18s -> %s" % (s['name'], o, nw))
    print("  total diff %d" % k)
    # 首字规则：剥离后的剩余以「被剥离行政区名的首字」开头
    print("\n== 首字残留规则命中 ==")
    for s, nw in zip(spots, new):
        raw = re.sub(r'[（(].*?[)）]', '', s['name'])
        m = ADMIN_RE.match(raw)
        if not m:
            continue
        tok = m.group(0)
        if nw.startswith(tok[0]) and len(nw) - 1 >= 2:
            print("   %-36s tok=%-6s now=%-16s after=%s" % (s['name'], tok, nw, nw[1:]))


if __name__ == '__main__':
    main()
