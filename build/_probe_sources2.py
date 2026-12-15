# -*- coding: utf-8 -*-
"""探测：Overpass 镜像可达性 + china-scenic-atlas 仓库数据文件。"""
import json
import urllib.parse
import urllib.request

H = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}


def get(url, data=None):
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=H), timeout=60)


q = '[out:json][timeout:25];node["tourism"="attraction"]["name"](30.9,120.0,31.4,121.0);out 3;'
body = urllib.parse.urlencode({"data": q}).encode()
for ep in ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter",
           "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]:
    try:
        d = json.load(get(ep, body))
        print("OK", ep, len(d.get("elements", [])),
              [e.get("tags", {}).get("name") for e in d.get("elements", [])][:3])
    except Exception as e:
        print("FAIL", ep, repr(e)[:120])

try:
    t = json.load(get("https://api.github.com/repos/AlexanderJ-Carter/china-scenic-atlas/git/trees/HEAD?recursive=1"))
    for x in t["tree"]:
        p = x["path"]
        if p.endswith((".json", ".csv", ".geojson", ".xlsx")) and x.get("size", 0) > 20000:
            print("   ", x.get("size"), p)
except Exception as e:
    print("atlas tree FAIL", repr(e)[:160])
