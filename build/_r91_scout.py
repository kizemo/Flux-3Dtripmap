"""r91 需求 4 侦察：本地缓存里有没有目标市县的景点坐标可用。"""
import json
import os
import re
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "build", "cache")
OUT = []


def p(*a):
    s = " ".join(str(x) for x in a)
    OUT.append(s)
    print(s)


TARGET = ["丽水", "景宁", "龙泉", "庆元", "瑞安", "台州", "温岭", "玉环",
          "铅山", "玉山", "横峰", "婺源", "合肥", "庐江", "定远", "凤阳", "盱眙"]

# ---------- 1) rosters_v3 ----------
rv = json.load(open(os.path.join(C, "rosters", "rosters_v3.json"), encoding="utf-8"))
p("rosters_v3 type=%s" % type(rv))
if isinstance(rv, dict):
    p("  keys:", list(rv.keys())[:12])
    recs = None
    for k in ("records", "items", "rosters", "data"):
        if k in rv and isinstance(rv[k], list):
            recs = rv[k]
            p("  -> list key %s n=%d" % (k, len(recs)))
            break
else:
    recs = rv
if recs:
    p("  sample:", json.dumps(recs[0], ensure_ascii=False)[:400])
    withc = [r for r in recs if r.get("lon") is not None and r.get("lat") is not None]
    p("  with_coord=%d no_coord=%d" % (len(withc), len(recs) - len(withc)))
    nc = [r for r in recs if r.get("lon") is None or r.get("lat") is None]
    bycity = collections.Counter(r.get("city", "") for r in nc)
    p("  no_coord by city:", dict(bycity))
    hit = [r for r in nc if any(t in (r.get("name") or "") for t in TARGET)]
    p("  no_coord 命中目标关键词: %d" % len(hit))
    for r in hit[:25]:
        p("     %-30s city=%-6s level=%s addr=%s" % (r.get("name"), r.get("city"), r.get("level"), (r.get("address") or "")[:28]))

# ---------- 2) roam_attractions ----------
ra = json.load(open(os.path.join(C, "attractions", "roam_attractions.json"), encoding="utf-8"))
p("\nroam_attractions type=%s" % type(ra))
items = ra
if isinstance(ra, dict):
    p("  keys:", list(ra.keys())[:12])
    for k in ("items", "attractions", "data", "records", "pois"):
        if k in ra and isinstance(ra[k], list):
            items = ra[k]
            p("  -> list key %s n=%d" % (k, len(items)))
            break
if items and isinstance(items[0], dict):
    p("  sample:", json.dumps(items[0], ensure_ascii=False)[:400])
    p("  fields:", list(items[0].keys()))
    for t in TARGET:
        n = sum(1 for it in items if t in json.dumps(it, ensure_ascii=False))
        if n:
            p("    %-6s 命中 %d" % (t, n))

# ---------- 3) ctrip_harvest 汇总 ----------
ch = json.load(open(os.path.join(ROOT, "build", "reports", "ctrip_harvest.json"), encoding="utf-8"))
p("\nctrip_harvest keys:", list(ch.keys()))
p("  districts=%s total=%s inRegion=%s items=%s" % (ch.get("districts"), ch.get("total"), ch.get("inRegion"), len(ch.get("items", []))))
ci = ch.get("items", [])
if ci and isinstance(ci[0], dict):
    p("  sample:", json.dumps(ci[0], ensure_ascii=False)[:300])
    p("  fields:", list(ci[0].keys()))
    cnt = collections.Counter()
    for it in ci:
        nm = it.get("name") or ""
        for t in TARGET:
            if t in nm:
                cnt[t] += 1
    p("  目标关键词命中（按名称含关键词）:", dict(cnt))
    for t in ["庆元", "铅山", "横峰", "婺源", "玉山", "合肥", "庐江", "定远", "凤阳", "盱眙", "龙泉", "景宁"]:
        ex = [it for it in ci if t in (it.get("name") or "")][:4]
        for it in ex:
            p("    %-6s %-28s lon=%s lat=%s city=%s" % (t, it.get("name"), it.get("lon"), it.get("lat"), it.get("city")))

# ---------- 4) unrated_candidates ----------
uc = json.load(open(os.path.join(C, "rosters", "unrated_candidates.json"), encoding="utf-8"))
p("\nunrated_candidates type=%s" % type(uc))
uitems = uc
if isinstance(uc, dict):
    p("  keys:", list(uc.keys())[:12])
    for k in ("items", "candidates", "data", "records"):
        if k in uc and isinstance(uc[k], list):
            uitems = uc[k]
            p("  -> list key %s n=%d" % (k, len(uitems)))
            break
if uitems and isinstance(uitems[0], dict):
    p("  sample:", json.dumps(uitems[0], ensure_ascii=False)[:350])
    p("  fields:", list(uitems[0].keys()))
    for t in TARGET:
        n = sum(1 for it in uitems if t in json.dumps(it, ensure_ascii=False))
        if n:
            p("    %-6s 命中 %d" % (t, n))

with open(os.path.join(ROOT, "build", "_r91_scout.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
