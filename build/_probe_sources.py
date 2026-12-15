# -*- coding: utf-8 -*-
"""探测数据源：Overpass 可达性 + GitHub 上更全的 A 级景区数据集。"""
import json
import urllib.parse
import urllib.request

H = {"User-Agent": "Mozilla/5.0"}


def post(url, data):
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=H), timeout=60)


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=60)


q = '[out:json][timeout:25];node["tourism"="attraction"]["name"](30.9,120.0,31.4,121.0);out 3;'
try:
    d = json.load(post("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": q}).encode()))
    print("overpass OK elements=", len(d.get("elements", [])),
          [e.get("tags", {}).get("name") for e in d.get("elements", [])])
except Exception as e:
    print("overpass FAIL", repr(e)[:200])

for kw in ["A级景区", "scenic spot china 5A", "旅游景区 名录"]:
    try:
        s = json.load(get("https://api.github.com/search/repositories?q=" + urllib.parse.quote(kw) + "&per_page=8"))
        print("== kw:", kw, "total", s.get("total_count"))
        for x in s.get("items", []):
            print("   ", x["full_name"], "|", x["stargazers_count"], "|", (x["description"] or "")[:90])
    except Exception as e:
        print("gh search FAIL", kw, repr(e)[:160])
