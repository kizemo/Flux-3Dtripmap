# -*- coding: utf-8 -*-
"""r92: dump the 4 spots involved in the r89 same-place same-name regression,
plus level/city distribution so we can tell whether deleting a row breaks counts."""
import json, io, re, math, collections

SRC = r"G:\SH_tripmap\data\spots.json"
with io.open(SRC, "r", encoding="utf-8") as f:
    _raw = json.load(f)
SP = _raw["spots"] if isinstance(_raw, dict) else _raw

print("TOTAL_SPOTS", len(SP))

TARGET = ["sf82ae9c2", "scbb2f593", "s6bf835f8", "sa5a12845"]
byid = {s.get("id"): s for s in SP}
for tid in TARGET:
    s = byid.get(tid)
    print("---", tid, "FOUND" if s else "MISSING")
    if s:
        print(json.dumps(s, ensure_ascii=False, sort_keys=True))

# neighbours of each target within 400 m
def hav(a, b):
    R = 6371.0; r = math.pi / 180.0
    dLat = (b["lat"] - a["lat"]) * r; dLon = (b["lon"] - a["lon"]) * r
    h = math.sin(dLat/2)**2 + math.cos(a["lat"]*r)*math.cos(b["lat"]*r)*math.sin(dLon/2)**2
    return 2*R*math.asin(math.sqrt(h))

for tid in TARGET:
    a = byid.get(tid)
    if not a: continue
    nbs = []
    for b in SP:
        if b.get("id") == tid: continue
        if b.get("lon") is None or b.get("lat") is None: continue
        d = hav(a, b)
        if d <= 0.5:
            nbs.append((round(d, 4), b.get("id"), b.get("name"), b.get("city"), b.get("level")))
    nbs.sort()
    print("NEIGH of", tid, a.get("name"), len(nbs))
    for x in nbs[:12]:
        print("   ", x)

print("LEVELS", json.dumps(collections.Counter(s.get("level") for s in SP), ensure_ascii=False))
print("CITY_SAMPLE", json.dumps(collections.Counter(s.get("city") for s in SP).most_common(8), ensure_ascii=False))
# id suffix distribution (id encoding may embed level/type)
suf = collections.Counter(re.sub(r"^[a-z0-9]+", "", str(s.get("id"))) for s in SP)
print("ID_SUFFIX", json.dumps(suf, ensure_ascii=False))
