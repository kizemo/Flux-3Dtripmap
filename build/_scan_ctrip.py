"""扫描缓存的景区数据集里是否自带携程 / 景点详情链接，决定携程外链的实现方式。"""
import json
import os
import re

A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "cache", "attractions")
PAT = re.compile(r"ctrip|you\.ctrip|sight", re.I)

for fn in sorted(os.listdir(A)):
    if not fn.endswith(".json"):
        continue
    p = os.path.join(A, fn)
    try:
        raw = open(p, encoding="utf-8").read()
    except Exception as e:
        print(fn, "READ-FAIL", e)
        continue
    hits = PAT.findall(raw)
    print("==", fn, round(os.path.getsize(p) / 1e6, 2), "MB", "| 关键词命中", len(hits))
    try:
        d = json.loads(raw)
    except Exception as e:
        print("   JSON 解析失败:", e)
        continue
    items = d if isinstance(d, list) else (d.get("items") or d.get("data") or d.get("spots") or [])
    if isinstance(items, dict):
        items = list(items.values())
    print("   条目数", len(items))
    if items:
        first = items[0]
        print("   首条字段:", sorted(first.keys()) if isinstance(first, dict) else type(first))
        # 找带 url 的字段样例
        shown = 0
        for it in items:
            if not isinstance(it, dict):
                continue
            for k, v in it.items():
                if isinstance(v, str) and PAT.search(v) and shown < 4:
                    print("   样例", k, "=", v[:160])
                    shown += 1
            if shown >= 4:
                break
