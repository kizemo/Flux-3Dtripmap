# -*- coding: utf-8 -*-
"""r93 需求1 取证：景区简称后缀规则 —— 「保护区」要保留，「景区 / 风景区」等照旧去除。

做法：把 build/app.js 的 cleanName() 原样搬进 Python（只把 NAME_SUFFIX 做成可切换），
对比「旧规则」与「新规则（去掉 保护区）」在全部 2578 条 spots 上的显示名差异。
输出：G:\\SH_tripmap\\build\\_r93_names.txt
"""
import json
import os
import re

ROOT = r"G:\SH_tripmap"
OUT = os.path.join(ROOT, "build", "_r93_names.txt")

PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
             '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省']

SUF_OLD = re.compile(
    r'(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|'
    r'国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|'
    r'国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|'
    r'国家生态旅游示范区|文化产业园|度假村|保护区)$')

# 新规则：只去掉末尾的「保护区」，其余后缀规则一字不动
SUF_NEW = re.compile(
    r'(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|'
    r'国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|'
    r'国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|'
    r'国家生态旅游示范区|文化产业园|度假村)$')

GENERIC_ONLY = re.compile(
    r'^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|旅游景区|风景旅游区|'
    r'风景名胜区|旅游度假区|生态旅游区|文化产业园|海洋公园|动物园|植物园|游乐园|影视城|步行街|'
    r'历史文化街区|遗址公园|森林公园|湿地公园|地质公园|矿山公园|水利风景区|考古遗址公园|'
    r'国家森林公园|国家湿地公园|国家地质公园|国家矿山公园|国家水利风景区|国家生态旅游示范区|'
    r'观光厅|展示馆|陈列馆|规划馆|科技馆|美术馆|纪念馆|博物馆|图书馆|体育馆|体育场|滑雪场|'
    r'高尔夫球场|度假酒店|温泉|水世界|古城|古镇|古城墙|城墙|老街|街区|新区|开发区|高新区|'
    r'保税区|自贸区|大学|学院|医院|车站|码头|机场|港口)$')

NAME_FIX = {'宁海湾横山岛': '海湾横山岛'}
ADMIN_RE = re.compile(r'^[\u4e00-\u9fa5]{2,4}(省|市|区|县)')
SINGLE_ADMIN = re.compile(r'^[省市区县]')
PAREN = re.compile(r'[（(].*?[)）]')


def clean_name(s, SUF):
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
    bare = [b for b in bare if b and len(b) >= 2]
    bare.sort(key=len, reverse=True)

    def can_strip(rem):
        r = rem.strip()
        if not r or GENERIC_ONLY.match(r):
            return False
        return len(SUF.sub('', r).strip()) >= 2

    g = 0
    while g < 6:
        hit = False
        for a in full_admin:
            if len(n) > len(a) and n.startswith(a):
                n = n[len(a):]
                hit = True
                break
        if not hit:
            break
        g += 1

    def strip_admin():
        nonlocal n
        hit_any = False
        k = 0
        while k < 6:
            mm = ADMIN_RE.match(n)
            if not mm or not can_strip(n[len(mm.group(0)):]):
                break
            n = n[len(mm.group(0)):]
            hit_any = True
            k += 1
        k = 0
        while k < 4:
            mm = SINGLE_ADMIN.match(n)
            if not mm or not can_strip(n[1:]):
                break
            n = n[1:]
            hit_any = True
            k += 1
        return hit_any

    strip_admin()
    g = 0
    while g < 6:
        hit = False
        for a in bare:
            if len(n) > len(a) and n.startswith(a) and can_strip(n[len(a):]):
                n = n[len(a):]
                hit = True
                break
        if not hit:
            break
        g += 1
    strip_admin()
    g = 0
    while g < 4:
        t = SUF.sub('', n).strip()
        if t == n or len(t) < 2:
            break
        n = t
        g += 1
    n = n.strip()
    if NAME_FIX.get(n):
        n = NAME_FIX[n]
    return n if len(n) >= 2 else raw


def main():
    with open(os.path.join(ROOT, "data", "spots.json"), "r", encoding="utf-8") as f:
        raw = json.load(f)
    # 根可能是 {"meta":…, "spots":[…]} 或直接是数组
    if isinstance(raw, dict):
        for key in ("spots", "data", "items", "records"):
            if isinstance(raw.get(key), list):
                spots = raw[key]
                print("[root] dict key = %s" % key)
                break
        else:
            raise SystemExit("!! 找不到记录数组，根键 = %s" % list(raw.keys()))
    else:
        spots = raw
        print("[root] list")

    L = []
    L.append("=== r93 需求1 取证：景区简称后缀规则 ===")
    L.append("spots 条数 = %d" % len(spots))

    # 1) 原始名里带「保护区」的记录
    prot = [s for s in spots if '保护区' in (s.get('name') or '')]
    L.append("")
    L.append("---- 1) 原始 name 含「保护区」的记录：%d 条 ----" % len(prot))
    for s in prot:
        L.append("  id=%s | name=%s | city=%s | area=%s | level=%s" %
                 (s.get('id'), s.get('name'), s.get('city'), s.get('area'), s.get('level')))
        L.append("      旧规则显示名 = %s" % clean_name(s, SUF_OLD))
        L.append("      新规则显示名 = %s" % clean_name(s, SUF_NEW))

    # 2) 全量对比：新旧显示名有差异的记录
    diff = []
    for s in spots:
        o = clean_name(s, SUF_OLD)
        nw = clean_name(s, SUF_NEW)
        if o != nw:
            diff.append((s, o, nw))
    L.append("")
    L.append("---- 2) 旧规则 vs 新规则 显示名不同的记录：%d 条 ----" % len(diff))
    for s, o, nw in diff:
        L.append("  id=%s | name=%s | city=%s | 旧=%s | 新=%s" %
                 (s.get('id'), s.get('name'), s.get('city'), o, nw))

    # 3) 回归：「景区 / 风景区」类后缀必须仍然被去掉
    STRIP_KEEP = ['景区', '风景区', '风景名胜区', '旅游景区', '风景旅游区', '旅游度假区', '度假区',
                  '森林公园', '湿地公园', '地质公园', '矿山公园', '水利风景区', '遗址公园',
                  '生态旅游区', '文化产业园', '度假村']
    for tag, SUF in (('旧规则', SUF_OLD), ('新规则', SUF_NEW)):
        left = []
        for s in spots:
            nw = clean_name(s, SUF)
            for k in STRIP_KEEP:
                if nw.endswith(k):
                    left.append((s.get('id'), s.get('name'), nw))
                    break
        L.append("")
        L.append("---- 3) %s：显示名仍以「%s」结尾的记录数 = %d ----" %
                 (tag, '/'.join(STRIP_KEEP[:4]) + '…', len(left)))
        for row in left[:40]:
            L.append("  id=%s | name=%s | 显示名=%s" % row)
        if len(left) > 40:
            L.append("  …（另有 %d 条）" % (len(left) - 40))

    # 4) 新规则下以「保护区」结尾的显示名（应当保留）
    keep = [(s.get('id'), s.get('name'), clean_name(s, SUF_NEW))
            for s in spots if clean_name(s, SUF_NEW).endswith('保护区')]
    L.append("")
    L.append("---- 4) 新规则：显示名以「保护区」结尾（应当保留）= %d 条 ----" % len(keep))
    for row in keep:
        L.append("  id=%s | name=%s | 显示名=%s" % row)

    # 5) 名字被截坏的历史坑（「XX国家级自然」这类）——旧规则的残留证据
    broken = [(s.get('id'), s.get('name'), clean_name(s, SUF_OLD))
              for s in spots if clean_name(s, SUF_OLD).endswith('自然') or
              clean_name(s, SUF_OLD).endswith('国家') or
              clean_name(s, SUF_OLD).endswith('级')]
    L.append("")
    L.append("---- 5) 旧规则留下的「截坏名」（以 自然/国家/级 结尾）= %d 条 ----" % len(broken))
    for row in broken:
        L.append("  id=%s | name=%s | 旧显示名=%s" % row)

    txt = "\n".join(L)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(txt)
    print(txt)
    print("\n[written] " + OUT)


if __name__ == '__main__':
    main()
