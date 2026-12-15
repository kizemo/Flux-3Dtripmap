import json, collections, os
p = r"G:\SH_tripmap\data\spots.json"
d = json.load(open(p, encoding="utf-8"))
print("TOPKEYS", list(d.keys()) if isinstance(d, dict) else type(d))
items = d["spots"] if isinstance(d, dict) and "spots" in d else (d if isinstance(d, list) else None)
if items is None:
    for k, v in d.items():
        if isinstance(v, list):
            print("LISTKEY", k, len(v))
            items = v
            break
print("SPOTS", len(items))
print("FIELDS", sorted(items[0].keys()))
lv = collections.Counter(str(x.get("level")) for x in items)
print("LV", dict(sorted(lv.items())))
src = collections.Counter(str(x.get("source")) for x in items)
print("SRC", dict(src.most_common(12)))
city = collections.Counter(str(x.get("city")) for x in items)
print("CITY", dict(city.most_common(14)))
for f in ["prov_jiangsu", "prov_zhejiang", "prov_anhui"]:
    q = os.path.join(r"G:\SH_tripmap\build\cache\attractions", f + ".json")
    j = json.load(open(q, encoding="utf-8"))
    it = j.get("items", [])
    ok = sum(1 for x in it if x.get("lng") is not None)
    print(f, "items", len(it), "resolved", ok)
h = os.path.join(r"G:\SH_tripmap\SH_tripmap.html")
print("HTML", os.path.getsize(h))
