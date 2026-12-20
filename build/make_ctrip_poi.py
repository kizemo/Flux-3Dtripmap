# -*- coding: utf-8 -*-
"""构建「景点 → 携程景点详情页」数据库（2026-12-16 需求 8）。

旧外链 = 城市景点列表页 + ?keyword=xxx → 实际落到携程**搜索界面**；
正确 = **景点详情页**：
    https://you.ctrip.com/sight/{slug}{districtId}/{poiId}.html?poiType=3&scene=onlinesearch
例：天目山 → https://you.ctrip.com/sight/hangzhou14/74700.html?poiType=3&scene=onlinesearch

数据源：携程 m 站 REST
  · you.ctrip.com 直连 = 432（WAF 拦截），脚本不可用；
  · m.ctrip.com/restapi/soa2/18109/json/getAttractionList 直连 POST 可用。
  body: {"scene":"onlinesearch","districtId":14,"index":1,"sortType":1,"count":8,
         "filter":{"filterItems":["0"]},"keyword":"天目山","returnModuleType":"all"}
  card 字段：poiId / businessId / poiName / districtId / districtName / sightLevelStr /
             coordinate{latitude,longitude,coordinateType:"BD09"} / detailUrl
  URL 里的数字 = businessId（天目山 businessId=74700 与用户给的正确 URL 一致）。

产出：
  regions/sh/assets/ctrip_poi.json   {spotId: {url,poiId,businessId,districtId,name,match}}
  regions/sh/assets/ctrip_area.json  上饶片区分区（547/446/1013/1558/2389）全量景点（遗漏检查用）
  build/cache/ctrip_kw.json     关键词 → 候选卡片（断点续跑缓存）
"""
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "regions", "sh", "assets")
CACHE = os.path.join(ROOT, "build", "cache")
SPOTS = os.path.join(ROOT, "regions", "sh", "spots.json")
API = "https://m.ctrip.com/restapi/soa2/18109/json/getAttractionList"

HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
    "Origin": "https://you.ctrip.com",
    "Referer": "https://you.ctrip.com/",
}

# 分区 id → 携程 URL 前缀（城市级从 regions/sh/assets/ctrip.json 自动解析；县级手工补）
EXTRA_SLUGS = {
    "547": "shangrao",    # 上饶市
    "446": "wuyuan",      # 婺源县
    "1013": "yushan",     # 玉山县
    "1558": "dexing",     # 德兴市
    "2389": "qianshan",   # 铅山县
    "159": "sanqingshan",  # 三清山风景区
}
# 上饶片区分区（遗漏检查 + 新增景点来源）
AREA_DIDS = ["547", "446", "1013", "1558", "2389", "159"]

SUFFIX = ("国家级旅游度假区", "国家森林公园", "国家湿地公园", "国家地质公园", "国家公园",
          "风景名胜区", "旅游度假区", "森林公园", "湿地公园", "地质公园", "生态旅游区",
          "旅游景区", "旅游区", "风景区", "景区", "度假区", "保护区", "风景区", "公园")
# 名称前缀：省 / 市 / 县 / 区（最多剥 3 级；只认「已知省份 + 任意 2–4 字行政区名」）
PROV = ("上海", "江苏", "浙江", "安徽")

_lock = threading.Lock()
_stats = {"req": 0, "block": 0, "fail": 0, "hit": 0, "miss": 0}


# ---------------- 坐标与距离 ----------------
A_AXIS = 6378245.0
EE = 0.00669342162296594323


def _tl(x, y):
    r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    r += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return r


def _tg(x, y):
    r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    r += (150.0 * math.sin(x / 12.0 * math.pi) + 300 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return r


def gcj2wgs(lng, lat):
    dlat = _tl(lng - 105.0, lat - 35.0)
    dlng = _tg(lng - 105.0, lat - 35.0)
    rad = lat / 180.0 * math.pi
    magic = math.sin(rad)
    magic = 1 - EE * magic * magic
    sq = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A_AXIS * (1 - EE)) / (magic * sq) * math.pi)
    dlng = (dlng * 180.0) / (A_AXIS / sq * math.cos(rad) * math.pi)
    return lng - dlng, lat - dlat


def bd2wgs(lon, lat):
    """BD09 → GCJ02 → WGS84（携程 card 用 BD09）。"""
    x = lon - 0.0065
    y = lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * math.pi * 3000.0 / 180.0)
    th = math.atan2(y, x) - 0.000003 * math.cos(x * math.pi * 3000.0 / 180.0)
    return gcj2wgs(z * math.cos(th), z * math.sin(th))


def hav_km(lon1, lat1, lon2, lat2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(a))


# ---------------- 名称归一 ----------------
def clean_name(s):
    s = re.sub(r"[\s·・\-—()（）《》\"'“”‘’、，,。.．/\\+]+", "", s or "")
    for _ in range(3):
        s2 = re.sub(r"^(?:%s)?[一-龥]{2,4}?(?:省|市|县|区)" % "|".join(PROV), "", s)
        if s2 == s or not s2:
            break
        s = s2
    for suf in SUFFIX:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            s = s[: -len(suf)]
            break
    return s


def keywords(name):
    """检索词：全名 + 去后缀名 + 去前缀名（去重）。"""
    out = [name]
    c = clean_name(name)
    if c and c not in out:
        out.append(c)
    # 名称里常见「XX区/XX县」前缀再剥一层
    c2 = re.sub(r"^(?:%s)?[一-龥]{2,4}?(?:省|市|县|区)" % "|".join(PROV), "", c)
    if c2 and c2 != c and c2 not in out:
        out.append(c2)
    return out[:3]


def name_score(a, b):
    """名称相似度（0–100）。"""
    if not a or not b:
        return 0
    if a == b:
        return 100
    if b.endswith(a) or a.endswith(b):
        return 80
    if a in b or b in a:
        return 60
    n = 0
    for i in range(1, min(len(a), len(b)) + 1):
        if a[-i:] == b[-i:]:
            n = i
        else:
            break
    return 40 + n if n >= 2 else 0


# ---------------- 携程接口 ----------------
def post(body, tries=3):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for i in range(tries):
        try:
            req = urllib.request.Request(API, data=data, headers=HEADERS, method="POST")
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read().decode("utf-8", "replace")
            j = json.loads(raw)
            with _lock:
                _stats["req"] += 1
            return j
        except urllib.error.HTTPError as e:
            if e.code == 432:
                with _lock:
                    _stats["block"] += 1
                return {}
            time.sleep(1.0 * (i + 1))
        except Exception:
            time.sleep(1.0 * (i + 1))
    with _lock:
        _stats["fail"] += 1
    return {}


def collect_cards(obj, out):
    if isinstance(obj, dict):
        if obj.get("poiName") and (obj.get("businessId") or obj.get("poiId")):
            out.append(obj)
        for v in obj.values():
            collect_cards(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_cards(v, out)


def cards_of(j):
    out = []
    collect_cards(j, out)
    seen = set()
    dedup = []
    for c in out:
        key = c.get("businessId") or c.get("poiId")
        if key in seen:
            continue
        seen.add(key)
        dedup.append(c)
    return dedup


def card_geo(c):
    co = c.get("coordinate") or {}
    lon, lat = co.get("longitude"), co.get("latitude")
    if lon is None or lat is None:
        return None
    return bd2wgs(float(lon), float(lat))


def card_url(c, did_prefix):
    bid = c.get("businessId") or c.get("poiId")
    du = (c.get("detailUrl") or "")
    m = re.search(r"(https?://you\.ctrip\.com/sight/[A-Za-z0-9]+/\d+\.html)", du)
    if m:
        return m.group(1)
    did = str(c.get("districtId") or "")
    pre = did_prefix.get(did)
    if pre and bid:
        return "https://you.ctrip.com/sight/%s%s/%s.html" % (pre, did, bid)
    return None


# ---------------- 主流程 ----------------
def load_slugs():
    """→ (城市 → 分区 id, 分区 id → URL 前缀)。

    ctrip.json 里 slug 尾部数字就是携程分区 id（台州 402 / 泰州 494 各自不同）。
    """
    city_did, did_pre = {}, {}
    p = os.path.join(A, "ctrip.json")
    if os.path.exists(p):
        for city, url in json.load(open(p, encoding="utf-8")).items():
            m = re.search(r"/sight/([A-Za-z]+)(\d+)\.html", url)
            if m:
                city_did[city] = m.group(2)
                did_pre[m.group(2)] = m.group(1)
    did_pre.update(EXTRA_SLUGS)
    return city_did, did_pre


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    city_did, did_prefix = load_slugs()
    spots = json.load(open(SPOTS, encoding="utf-8"))["spots"]
    os.makedirs(CACHE, exist_ok=True)
    kw_p = os.path.join(CACHE, "ctrip_kw.json")
    cache = json.load(open(kw_p, encoding="utf-8")) if os.path.exists(kw_p) else {}

    def fetch_kw(kw, did):
        body = {"scene": "onlinesearch", "districtId": int(did), "index": 1, "sortType": 1,
                "count": 8, "filter": {"filterItems": ["0"]}, "keyword": kw,
                "returnModuleType": "all"}
        j = post(body)
        return cards_of(j)

    # ---------------- 阶段 A：逐景点检索 ----------------
    if only in ("all", "a"):
        todo = []
        seen_key = set()
        for s in spots:
            did = city_did.get(s.get("city"), "14")
            for kw in keywords(s["name"]):
                key = "%s|%s" % (did, kw)
                if key in cache or key in seen_key:
                    continue
                seen_key.add(key)
                todo.append((key, kw, did))
        print("[A] 待查关键词 %d 个" % len(todo), flush=True)
        done = [0]

        def work(item):
            key, kw, did = item
            cards = fetch_kw(kw, did)
            with _lock:
                cache[key] = cards
                done[0] += 1
                if done[0] % 25 == 0:
                    print("[A] %d/%d  req=%d block=%d fail=%d"
                          % (done[0], len(todo), _stats["req"], _stats["block"], _stats["fail"]), flush=True)
                    json.dump(cache, open(kw_p, "w", encoding="utf-8"), ensure_ascii=False)

        if todo:
            with ThreadPoolExecutor(max_workers=5) as ex:
                list(ex.map(work, todo))
        json.dump(cache, open(kw_p, "w", encoding="utf-8"), ensure_ascii=False)
        print("[A] 关键词缓存完成，共 %d 条" % len(cache), flush=True)

        # 匹配
        poi = {}
        for s in spots:
            did = city_did.get(s.get("city"), "14")
            ns = clean_name(s["name"])
            best = None
            for kw in keywords(s["name"]):
                cards = cache.get("%s|%s" % (did, kw)) or []
                for c in cards:
                    nc = clean_name(c.get("poiName") or "")
                    sc = name_score(ns, nc)
                    if sc < 40:
                        continue
                    g = card_geo(c)
                    if g is None:
                        continue
                    d = hav_km(s["lon"], s["lat"], g[0], g[1])
                    if d > 35:
                        continue
                    sc = sc - min(d, 30) * 0.5
                    if best is None or sc > best[0]:
                        best = (sc, c, d, g)
            if best is None:
                _stats["miss"] += 1
                continue
            sc, c, d, g = best
            url = card_url(c, did_prefix)
            if not url:
                _stats["miss"] += 1
                continue
            poi[s["id"]] = {
                "url": url + "?poiType=3&scene=onlinesearch",
                "poiId": c.get("poiId"), "businessId": c.get("businessId"),
                "districtId": c.get("districtId"), "name": c.get("poiName"),
                "level": c.get("sightLevelStr"), "match": round(sc, 1), "km": round(d, 1),
            }
            _stats["hit"] += 1
        with open(os.path.join(A, "ctrip_poi.json"), "w", encoding="utf-8") as f:
            json.dump(poi, f, ensure_ascii=False, indent=1)
        print("[A] 命中 %d / %d（未命中 %d）→ regions/sh/assets/ctrip_poi.json"
              % (_stats["hit"], len(spots), _stats["miss"]), flush=True)

    # ---------------- 阶段 B：上饶片区分区全量（遗漏检查） ----------------
    if only in ("all", "b"):
        area = {}
        for did in AREA_DIDS:
            pages = []
            for idx in range(1, 13):
                body = {"scene": "onlinesearch", "districtId": int(did), "index": idx,
                        "sortType": 1, "count": 50, "filter": {"filterItems": ["0"]},
                        "keyword": "", "returnModuleType": "all"}
                j = post(body)
                cards = cards_of(j)
                if not cards:
                    break
                pages.extend(cards)
            seen = set()
            keep = []
            for c in pages:
                key = c.get("businessId") or c.get("poiId")
                if key in seen:
                    continue
                seen.add(key)
                g = card_geo(c)
                keep.append({
                    "name": c.get("poiName"), "businessId": c.get("businessId"),
                    "poiId": c.get("poiId"), "districtId": c.get("districtId"),
                    "districtName": c.get("districtName"), "level": c.get("sightLevelStr"),
                    "lon": round(g[0], 5) if g else None, "lat": round(g[1], 5) if g else None,
                    "url": card_url(c, did_prefix),
                })
            area[did] = keep
            print("[B] 分区 %s：%d 条" % (did, len(keep)), flush=True)
        with open(os.path.join(A, "ctrip_area.json"), "w", encoding="utf-8") as f:
            json.dump(area, f, ensure_ascii=False, indent=1)
        print("[B] → regions/sh/assets/ctrip_area.json", flush=True)

    print("done. req=%d block=%d fail=%d hit=%d miss=%d"
          % (_stats["req"], _stats["block"], _stats["fail"], _stats["hit"], _stats["miss"]), flush=True)


if __name__ == "__main__":
    main()
