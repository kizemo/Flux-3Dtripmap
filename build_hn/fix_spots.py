import json

import os
p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "spots.json")
raw = open(p, encoding="utf-8").read()
raw = raw.replace('"lat": 30.2680, lon": 120.0680', '"lat": 30.2680, "lon": 120.0680')
raw = raw.replace('"tag": " grotto 园林"', '"tag": "水石园林"')
raw = raw.replace("后山water口观景台", "后山观景台")
raw = raw.replace('"tag": " grotto 园林"', '"tag": "水石园林"')
open(p, "w", encoding="utf-8").write(raw)

d = json.loads(raw)
spots = d["spots"]
print("parsed OK, spots =", len(spots))
ids = [s["id"] for s in spots]
print("unique ids:", len(set(ids)) == len(ids))
import collections
print("tiers:", dict(collections.Counter(s["tier"] for s in spots)))
print("cities:", dict(collections.Counter(s["city"] for s in spots)))
lats = [s["lat"] for s in spots]
lons = [s["lon"] for s in spots]
print("lat range", min(lats), max(lats), "lon range", min(lons), max(lons))
missing = [s["id"] for s in spots if not all(k in s for k in ("name", "spot", "tips", "q", "tier"))]
print("missing fields:", missing)
