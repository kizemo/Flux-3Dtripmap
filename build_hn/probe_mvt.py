"""临时探针：看一块 OpenFreeMap 矢量瓦片里有哪些图层 / 公路等级 / 地名等级。"""
import collections
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build'))
import mvt  # noqa: E402

UA = {"User-Agent": "SH_tripmap-build/1.0"}
VER = "20261122_124456_pt"


def fetch(z, x, y):
    u = "https://tiles.openfreemap.org/planet/%s/%d/%d/%d.pbf" % (VER, z, x, y)
    req = urllib.request.Request(u, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        raw = r.read()
        enc = r.headers.get("Content-Encoding")
    return raw, enc


def main():
    t0 = time.time()
    raw, enc = fetch(10, 845, 412)
    print("bytes=%d content-encoding=%s dt=%.1fs" % (len(raw), enc, time.time() - t0))
    lay = mvt.decode_tile(raw)
    print("layers:", sorted(lay.keys()))
    for name, L in lay.items():
        print("  %-16s features=%-5d extent=%d" % (name, len(L["features"]), L["extent"]))
    tr = lay.get("transportation")
    if tr:
        cnt = collections.Counter(f["tags"].get("class") for f in tr["features"])
        print("transportation classes:", cnt.most_common(20))
        for f in tr["features"][:3]:
            print("  sample:", f["tags"], "type", f["type"], "parts", len(f["parts"]),
                  "pts", sum(len(p) for p in f["parts"]))
    pl = lay.get("place")
    if pl:
        cnt = collections.Counter(f["tags"].get("class") for f in pl["features"])
        print("place classes:", cnt.most_common(20))
        for f in pl["features"][:8]:
            print("  place:", f["tags"], f["parts"][:1])


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
