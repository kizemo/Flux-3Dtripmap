# -*- coding: utf-8 -*-
"""准备河南数据：下载公开景区数据集与 DataV 省界，筛出河南条目做候选。"""
import json, os, sys, urllib.request, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build_hn")
CACHE = os.path.join(B, "cache", "attractions")
ADM = os.path.join(B, "cache", "admin")
os.makedirs(CACHE, exist_ok=True)
os.makedirs(ADM, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
MIRRORS = ["", "https://gh-proxy.com/", "https://ghproxy.net/"]
FILES = [
    ("siya-xing-hu/roam", "master", "public/data/attractions.json", "roam_attractions.json"),
    ("AlexanderJ-Carter/china-scenic-atlas", "main", "public/data/spots-4a.json", "atlas_spots-4a.json"),
    ("AlexanderJ-Carter/china-scenic-atlas", "main", "public/data/website-5a.json", "atlas_website-5a.json"),
]


def fetch_to(url, dst, timeout=120):
    if os.path.exists(dst) and os.path.getsize(dst) > 200:
        return True
    for base in ["https://raw.githubusercontent.com/", "https://gh-proxy.com/https://raw.githubusercontent.com/"]:
        pass
    return False


def get(url, timeout=120, tries=3):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=H)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last = e
    raise last


for repo, br, path, name in FILES:
    dst = os.path.join(CACHE, name)
    if os.path.exists(dst) and os.path.getsize(dst) > 1000:
        print("cached", name, os.path.getsize(dst)); continue
    raw = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, br, path)
    ok = False
    for base in ["", "https://gh-proxy.com/", "https://ghproxy.net/"]:
        try:
            b = get(base + raw)
            open(dst, "wb").write(b)
            print("OK", name, len(b), "<-", (base + raw)[:80]); ok = True; break
        except Exception as e:
            print("FAIL", name, base or "direct", repr(e)[:90])
    if not ok:
        print("!! download failed", name)

adm_p = os.path.join(ADM, "410000_full.json")
if not (os.path.exists(adm_p) and os.path.getsize(adm_p) > 1000):
    b = get("https://geo.datav.aliyun.com/areas_v3/bound/410000_full.json", timeout=40)
    open(adm_p, "wb").write(b)
    print("OK datav 410000_full.json", len(b))
else:
    print("cached datav 410000_full.json")


def rows_of(d):
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for k in ("items", "data", "spots", "attractions", "records"):
            if isinstance(d.get(k), list):
                return d[k]
        for v in d.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
    return []


sys.path.insert(0, B)
try:
    import merge_spots as M
    print("merge_spots helpers:", [x for x in dir(M) if x in ("gcj2wgs", "level_of", "city_of", "norm_name", "hav_km")])
except Exception as e:
    print("import merge_spots failed", e); M = None

for fn in ["roam_attractions.json", "atlas_spots-4a.json", "atlas_website-5a.json"]:
    p = os.path.join(CACHE, fn)
    if not os.path.exists(p):
        continue
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        print(fn, "parse fail", e); continue
    rows = rows_of(d)
    print("\n==", fn, "rows", len(rows))
    if rows:
        print("keys:", sorted(rows[0].keys()))
        print("sample:", json.dumps(rows[0], ensure_ascii=False)[:400])
    hn = []
    for r in rows:
        prov = str(r.get("province") or r.get("prov") or "")
        if "河南" in prov:
            hn.append(r)
    print("henan rows by province key:", len(hn))
    if not hn:
        # maybe no province field; filter by coord bbox
        for r in rows:
            lon = r.get("lng") or r.get("lon") or r.get("longitude")
            lat = r.get("lat") or r.get("latitude")
            try:
                if lon is not None and lat is not None and 110.2 <= float(lon) <= 116.8 and 31.2 <= float(lat) <= 36.5:
                    hn.append(r)
            except Exception:
                pass
        print("henan rows by bbox:", len(hn))
    if hn:
        print("snapshot:", json.dumps(hn[:5], ensure_ascii=False)[:900])
        out = os.path.join(CACHE, fn.replace(".json", "_henan.json"))
        json.dump(hn, open(out, "w", encoding="utf-8"), ensure_ascii=False)
        print("wrote", out)

# DataV cities
try:
    dv = json.load(open(adm_p, encoding="utf-8"))
    print("\nDataV features:", [(f["properties"].get("name"), f["properties"].get("adcode")) for f in dv["features"]])
except Exception as e:
    print("datav parse fail", e)
print("PREP_DONE")
