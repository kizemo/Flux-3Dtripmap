# -*- coding: utf-8 -*-
"""需求 7/8 的证据核对：新增景点数、黑名单残留、携程详情页覆盖率。"""
import json, os, subprocess

ROOT = r"G:\SH_tripmap"
R = os.path.join(ROOT, "build", "reports")
A = os.path.join(ROOT, "build", "assets")

def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

sp = jload(os.path.join(ROOT, "data", "spots.json"))
spots = sp["spots"] if isinstance(sp, dict) else sp
names = {s["name"] for s in spots}
print("spots now = %d" % len(spots))

# HEAD 版本对比（新增了多少）
try:
    raw = subprocess.run(["git", "-C", ROOT, "show", "HEAD:data/spots.json"],
                         capture_output=True, check=True).stdout.decode("utf-8")
    old = json.loads(raw)
    old_spots = old["spots"] if isinstance(old, dict) else old
    old_names = {s["name"] for s in old_spots}
    print("spots at HEAD = %d ; new names = %d" % (len(old_spots), len(names - old_names)))
    new_by_cty = {}
    for s in spots:
        if s["name"] not in old_names:
            new_by_cty[s.get("city", "?")] = new_by_cty.get(s.get("city", "?"), 0) + 1
    print("new by city:", dict(sorted(new_by_cty.items(), key=lambda kv: -kv[1])))
except Exception as e:
    print("HEAD compare failed:", e)

miss = jload(os.path.join(R, "ctrip_missing.json"))
items = miss["items"]
present = [it for it in items if (it.get("name") if isinstance(it, dict) else it) in names]
print("ctrip_missing items=%d  now present=%d  still absent=%d"
      % (len(items), len(present), len(items) - len(present)))
absent = [(it.get("name") if isinstance(it, dict) else it) for it in items]
absent = [n for n in absent if n not in names]
print("still absent (%d):" % len(absent), " | ".join(absent[:40]))

area = jload(os.path.join(R, "ctrip_area_candidates.json"))
print("area candidates:", json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in area.items()}, ensure_ascii=False))

poi = jload(os.path.join(A, "ctrip_poi.json"))
print("ctrip_poi entries = %d" % len(poi))
hit = [s for s in spots if s["id"] in poi]
print("spots with ctrip detail url = %d / %d" % (len(hit), len(spots)))
detail = [s for s in hit if "/%d.html" % 0 or True]
bad = [s["name"] for s in hit if ".html?poiType=3" not in poi[s["id"]]["url"]]
print("entries not matching /数字.html pattern =", len(bad), bad[:5])
for nm in ("天目山", "婺源篁岭", "三清山"):
    m = [s for s in spots if s["name"] == nm or s["name"].endswith(nm)]
    for s in m[:1]:
        print("%-8s -> %s" % (s["name"], poi.get(s["id"], {}).get("url", "(no poi entry)")))
missn = jload(os.path.join(R, "ctrip_poi_miss.json"))
print("poi miss count=%d" % missn["count"])
print("poi miss sample:", " | ".join(missn["names"][:12]))
