# -*- coding: utf-8 -*-
"""check_shortnames.py —— 景区简称规则校验器（skill-tripmap 可复用脚本）

用途
    把 shared/app.js 里的 cleanName() 规则原样搬到 Python，对一份 spots.json 逐条算
    「原名 → 显示名」，再检查三类症状：

      1) 应剥未剥     显示名仍以 --strip 里的通用后缀结尾（多半是护栏挡住了剥离）
      2) 剥坏了       显示名以 自然 / 国家级 / 级 结尾，且比原名短（后缀被从中间截断）
      3) 该保留被剥了 原名含 --keep 后缀（如 自然保护区），显示名里却把这个后缀丢了

用法
    py check_shortnames.py --spots <spots.json> --out <结果.txt>
                           [--strip 景区,风景区,...] [--keep 保护区]
                           [--provinces 浙江省,江苏省,...]

约定
    * 只读 spots.json，不修改任何数据；结果只写 --out，stdout 只打三类条数 + VERDICT。
    * Windows / PowerShell 7：用 `py` 调用，不要用 `python3`。
    * --strip / --keep 里的后缀按「逗号分隔」传；顺序不影响判定。
    * 清洗规则与 app.js 同源（通用后缀表 + 行政区前缀剥离 + 护栏），见 STRIP_SET / clean_name()。
      --keep 里的后缀会从「要剥掉」的集合里剔除，所以「自然保护区」默认被保留。
    * --provinces 只影响行政区前缀剥离，默认沿用本项目的省份清单；换区域时可覆盖。
"""

import argparse
import json
import os
import re
import sys

# ---------------------------------------------------------------- 规则常量（与 app.js 同源）

# app.js NAME_SUFFIX 的通用后缀表（原样搬过来；顺序 = JS 正则的左到右优先级）
APP_SUFFIX = [
    '旅游度假区', '风景旅游区', '风景名胜区', '旅游景区', '自然风景区', '风景区', '景区', '旅游区', '度假区',
    '国家森林公园', '森林公园', '国家湿地公园', '湿地公园', '国家地质公园', '地质公园',
    '国家矿山公园', '矿山公园', '国家水利风景区', '水利风景区', '国家考古遗址公园', '考古遗址公园',
    '遗址公园', '生态旅游区', '国家生态旅游示范区', '文化产业园', '度假村',
]

DEFAULT_STRIP = ['景区', '自然风景区', '风景区', '风景名胜区', '旅游景区', '风景旅游区', '旅游度假区', '度假区',
                 '森林公园', '湿地公园', '地质公园', '矿山公园', '水利风景区', '遗址公园',
                 '生态旅游区', '文化产业园', '度假村']
DEFAULT_KEEP = ['保护区']

DEFAULT_PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
                     '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省']

GENERIC_ONLY = re.compile(
    r'^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|旅游景区|风景旅游区|'
    r'风景名胜区|旅游度假区|生态旅游区|文化产业园|海洋公园|动物园|植物园|游乐园|影视城|步行街|'
    r'历史文化街区|遗址公园|森林公园|湿地公园|地质公园|矿山公园|水利风景区|考古遗址公园|'
    r'国家森林公园|国家湿地公园|国家地质公园|国家矿山公园|国家水利风景区|国家生态旅游示范区|'
    r'观光厅|展示馆|陈列馆|规划馆|科技馆|美术馆|纪念馆|博物馆|图书馆|体育馆|体育场|滑雪场|'
    r'高尔夫球场|度假酒店|温泉|水世界|古城|古镇|古城墙|城墙|老街|街区|新区|开发区|高新区|'
    r'保税区|自贸区|大学|学院|医院|车站|码头|机场|港口)$')
ADMIN_RE = re.compile(r'^[一-龥]{2,4}(省|市|区|县)')
SINGLE_ADMIN_RE = re.compile(r'^[省市区县]')
PAREN_RE = re.compile(r'[（(].*?[)）]')
BROKEN_TAIL = ('自然', '国家级', '级')


def build_suffix_regex(strip_set, keep_set):
    """按 JS 的写法拼后缀正则：(国家级|省级|市级|国家)?(<通用后缀>)$

    --keep 里的后缀从「要剥掉」的集合里剔除（并且连带剔除以它结尾的更长后缀），
    这样「自然保护区」这类必须保留的后缀永远不会被剥掉。
    """
    keep = [k for k in keep_set if k]
    kept = [s for s in strip_set if not any(s.endswith(k) for k in keep)]
    if not kept:
        return None, []
    alts = '|'.join(re.escape(s) for s in kept)
    return re.compile(r'(国家级|省级|市级|国家)?(' + alts + r')$'), kept


def clean_name(s, suf_re, provinces):
    """app.js cleanName() 的 Python 移植（含行政区前缀剥离与护栏）"""
    raw = (s.get('name') or '')
    n = PAREN_RE.sub('', raw).strip()
    if not n:
        return raw
    if suf_re is None:
        return raw

    full_admin = []
    area = s.get('area')
    if area and re.search(r'[省市区县]$', area):
        full_admin.append(area)
    full_admin += provinces
    full_admin.sort(key=len, reverse=True)

    bare = []
    city = s.get('city')
    if city:
        bare.append(city)
    if area:
        bare.append(re.sub(r'[省市区县]$', '', area))
    bare += [re.sub(r'[省市区县]$', '', p) for p in provinces]
    bare = [b for b in bare if b and len(b) >= 2]
    bare.sort(key=len, reverse=True)

    def can_strip(rem):
        r = rem.strip()
        if not r or GENERIC_ONLY.match(r):
            return False
        return len(suf_re.sub('', r).strip()) >= 2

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
            if not mm or not can_strip(n[mm.end():]):
                break
            n = n[mm.end():]
            hit_any = True
            k += 1
        k = 0
        while k < 4:
            mm = SINGLE_ADMIN_RE.match(n)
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
        t = suf_re.sub('', n).strip()
        if t == n or len(t) < 2:
            break
        n = t
        g += 1
    n = n.strip()
    return n if len(n) >= 2 else raw


# ---------------------------------------------------------------- 参数 / 数据

def parse_args(argv):
    p = argparse.ArgumentParser(description='景区简称规则校验器（skill-tripmap）')
    p.add_argument('--spots', required=True, help='spots.json 路径')
    p.add_argument('--out', required=True, help='结果 txt 输出路径')
    p.add_argument('--strip', default=','.join(DEFAULT_STRIP),
                   help='要剥掉的通用后缀（逗号分隔）')
    p.add_argument('--keep', default=','.join(DEFAULT_KEEP),
                   help='必须保留的后缀（逗号分隔）')
    p.add_argument('--provinces', default=','.join(DEFAULT_PROVINCES),
                   help='行政区前缀剥离用的省份清单（逗号分隔）')
    return p.parse_args(argv)


def split_list(s):
    return [x.strip() for x in str(s or '').split(',') if x.strip()]


def load_spots(path):
    with open(path, 'r', encoding='utf-8') as f:
        raw = json.load(f)
    if isinstance(raw, dict):
        for key in ('spots', 'data', 'items', 'records', 'pois'):
            if isinstance(raw.get(key), list):
                return raw[key]
        raise SystemExit('!! spots.json 根是 dict，但找不到记录数组（键：%s）' % ', '.join(raw.keys()))
    if isinstance(raw, list):
        return raw
    raise SystemExit('!! spots.json 结构无法识别：%s' % type(raw).__name__)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])

    strip_list = split_list(args.strip)
    keep_list = split_list(args.keep)
    provinces = split_list(args.provinces)

    strip_set = list(APP_SUFFIX)
    for s in strip_list:
        if s not in strip_set:
            strip_set.append(s)
    suf_re, effective = build_suffix_regex(strip_set, keep_list)

    spots = load_spots(args.spots)

    miss_strip, broken, lost_keep = [], [], []
    for s in spots:
        raw = (s.get('name') or '')
        disp = clean_name(s, suf_re, provinces)
        row = 'id=%s | 原名=%s | 显示名=%s' % (s.get('id'), raw, disp)
        if strip_list and disp.endswith(tuple(strip_list)):
            miss_strip.append(row)
        if len(disp) < len(raw) and disp.endswith(BROKEN_TAIL):
            broken.append(row)
        if any(k in raw for k in keep_list) and not any(k in disp for k in keep_list):
            lost_keep.append(row)

    n_issue = len(miss_strip) + len(broken) + len(lost_keep)
    verdict = 'OK' if n_issue == 0 else 'ISSUES'

    L = []
    L.append('=== tripmap 景区简称规则校验 ===')
    L.append('spots 文件: %s' % os.path.basename(args.spots))
    L.append('总景点数: %d' % len(spots))
    L.append('strip 后缀(%d): %s' % (len(strip_list), '/'.join(strip_list)))
    L.append('keep  后缀(%d): %s' % (len(keep_list), '/'.join(keep_list)))
    L.append('实际剥离表(%d 条，含 app.js 标准后缀，已剔除 keep 后缀)' % len(effective))
    L.append('')
    L.append('---- 1) 应剥未剥（显示名仍以通用后缀结尾）: %d 条 ----' % len(miss_strip))
    for row in miss_strip:
        L.append('  ' + row)
    L.append('')
    L.append('---- 2) 剥坏了（显示名以 自然/国家级/级 结尾且比原名短）: %d 条 ----' % len(broken))
    for row in broken:
        L.append('  ' + row)
    L.append('')
    L.append('---- 3) 该保留被剥了（原名含 keep 后缀但显示名丢了）: %d 条 ----' % len(lost_keep))
    for row in lost_keep:
        L.append('  ' + row)
    L.append('')
    L.append('总景点数: %d' % len(spots))
    L.append('VERDICT = %s' % verdict)

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(L) + '\n')

    print('应剥未剥 %d 条 | 剥坏了 %d 条 | 该保留被剥了 %d 条 | VERDICT = %s'
          % (len(miss_strip), len(broken), len(lost_keep), verdict))
    return 0


if __name__ == '__main__':
    sys.exit(main())
