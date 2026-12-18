# -*- coding: utf-8 -*-
"""r92：视觉重复簇分析 —— 找出「同屏会看起来重复」的景点簇。

判据（可视化口径）：
  簇内任意两条：距离 <= D  且  名字相似（互为子串 / 前 2 字相同 / 去通用后缀后相同）
输出：build/_r92_dup_clusters.txt
"""
import json, math, os, re, sys, collections

ROOT = r'G:\SH_tripmap'
sys.path.insert(0, os.path.join(ROOT, 'build'))
import dedupe_spots_pass2 as DSP

def clean_name(s):
    return DSP.clean_name(s)

def haversine(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    dlat, dlon = la2 - la1, lo2 - lo1
    h = math.sin(dlat/2)**2 + math.cos(la1)*math.cos(la2)*math.sin(dlon/2)**2
    return 2*R*math.asin(math.sqrt(h))

def similar(a, b):
    if a == b:
        return True
    if a in b or b in a:
        return True
    if len(a) >= 3 and len(b) >= 3 and a[:2] == b[:2]:
        return True
    return False

def main():
    with open(os.path.join(ROOT, 'data', 'spots.json'), encoding='utf-8') as f:
        spots = json.load(f)['spots']
    out = []
    def p(s=''):
        out.append(s)

    items = [(s, clean_name(s)) for s in spots]
    # 并查集聚簇
    parent = list(range(len(items)))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    D = 3.0
    edges = []
    for i in range(len(items)):
        si, ni = items[i]
        for j in range(i+1, len(items)):
            sj, nj = items[j]
            if not similar(ni, nj):
                continue
            d = haversine((si['lat'], si['lon']), (sj['lat'], sj['lon']))
            if d <= D:
                union(i, j)
                edges.append((d, ni, nj, si, sj))

    groups = collections.defaultdict(list)
    for i in range(len(items)):
        groups[find(i)].append(i)

    clusters = []
    for r, idxs in groups.items():
        if len(idxs) < 2:
            continue
        members = [(items[i][0], items[i][1]) for i in idxs]
        clusters.append(members)
    clusters.sort(key=lambda ms: -len(ms))

    p('=== r92 视觉重复簇（距离<=%.1fkm 且名字相似）===' % D)
    p('spots=%d  簇数=%d  涉及条目=%d' % (len(spots), len(clusters), sum(len(c) for c in clusters)))
    p('')
    for k, ms in enumerate(clusters, 1):
        p('--- 簇 %d（%d 条）---' % (k, len(ms)))
        for s, n in ms:
            p('    %-30s -> %-16s lv=%-5s area=%-18s lat=%.5f lon=%.5f id=%s' % (
                (s.get('name') or '')[:30], n, s.get('level'), (s.get('area') or '')[:18],
                s['lat'], s['lon'], s.get('id')))
        p('')
    p('=== 边（<=%.1fkm 且名字相似，共 %d 条）===' % (D, len(edges)))
    for d, ni, nj, si, sj in sorted(edges, key=lambda e: e[0]):
        p('    %6.3f km  「%s」 ~ 「%s」   (%s / %s)' % (d, ni, nj, si.get('area') or '', sj.get('area') or ''))

    txt = '\n'.join(out)
    with open(os.path.join(ROOT, 'build', '_r92_dup_clusters.txt'), 'w', encoding='utf-8') as f:
        f.write(txt + '\n')
    print(txt[:4000])

main()
