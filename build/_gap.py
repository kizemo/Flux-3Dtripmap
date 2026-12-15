# -*- coding: utf-8 -*-
"""评估现有两个数据源对「5 小时范围」内各设区市的覆盖缺口。"""
import collections
import json
import os

B = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "cache", "attractions")
roam = json.load(open(os.path.join(B, "roam_attractions.json"), encoding="utf-8"))["items"]
a4 = json.load(open(os.path.join(B, "atlas_spots-4a.json"), encoding="utf-8"))
wiki = json.load(open(os.path.join(B, "atlas_wiki.json"), encoding="utf-8"))
w5 = json.load(open(os.path.join(B, "atlas_website-5a.json"), encoding="utf-8"))
print("wiki keys:", list(wiki.keys())[:8], "n=", len(wiki))
k0 = list(wiki.keys())[0]
print("wiki sample:", k0, json.dumps(wiki[k0], ensure_ascii=False)[:300])
print("website5a keys:", list(w5.keys())[:8], "n=", len(w5))
k1 = list(w5.keys())[0]
print("w5 sample:", k1, json.dumps(w5[k1], ensure_ascii=False)[:300])

CITIES = ["上海", "苏州", "无锡", "常州", "南京", "扬州", "镇江", "泰州", "南通", "连云港", "盐城", "淮安",
          "杭州", "湖州", "宁波", "嘉兴", "绍兴", "舟山", "台州", "衢州", "金华", "丽水", "温州",
          "黄山", "池州", "宣城", "滁州", "芜湖", "合肥", "铜陵"]
print("\n城市 | roam(5A/4A/3A/其他) | atlas4A")
for c in CITIES:
    r = [x for x in roam if (x.get("city") or "").startswith(c)]
    rc = collections.Counter(x["level"] for x in r)
    a = [x for x in a4 if (x.get("city") or "").startswith(c)]
    print("%-5s | %3d (%d/%d/%d/%d) | %d" % (c, len(r), rc.get(5, 0), rc.get(4, 0), rc.get(3, 0),
                                             len(r) - rc.get(5, 0) - rc.get(4, 0) - rc.get(3, 0), len(a)))
