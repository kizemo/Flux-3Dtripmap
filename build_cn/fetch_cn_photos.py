#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为每个 5A 景点抓一张代表照片（携程优先，百度图片兜底）。

输入：regions/cn/spots.json            level == "5A" 的 359 个景点
输出：
  build_cn/_photos/<id>.<ext>         原图（不提交）
  regions/cn/assets/photos/<id>.jpg   缩略图（最长边 160px，JPEG q58）
  regions/cn/assets/photos_index.json {id: {file,source,sourceUrl,title,w,h}}
    ↑ 刻意不叫 photos.json：shared/build.py 会自动把 assets/photos.json 里的缩略图
      base64 注入首屏必载分片 data/spots.js（359 张约 +1.7 MB）。本轮照片只作
      「绘制参考素材」不进 Web 包；要在详情卡显示实拍请走独立懒加载分片 data/photos.js。
  build/cache/ctrip_photos.json       断点续跑缓存（携程卡片 + 百度条目 + 每景点结果）

图源：
  ① 携程旅行  m.ctrip.com/restapi/soa2/18109/json/getAttractionList
     卡片字段 coverImageUrl 即景点封面图（见 build_hn/fetch_ctrip_harvest.py:84）。
     关键词检索对 districtId 不敏感（实测 did=0/1/2/14 返回同一批结果），
     故 districtId 取 build/assets/ctrip.json 里的城市分区，缺省 14。
  ② 百度图片  image.baidu.com/search/acjson
     必须先访问 https://image.baidu.com/ 拿到 BAIDUID cookie，否则接口返回
     {"antiFlag":1,"message":"Forbid spider access"}。

用法：
    py -3 -X utf8 build_cn/fetch_cn_photos.py --spots 20     # 小样试跑
    py -3 -X utf8 build_cn/fetch_cn_photos.py --resume        # 全量（可续跑）
    py -3 -X utf8 build_cn/fetch_cn_photos.py --only cn5a-123 # 单点
    py -3 -X utf8 build_cn/fetch_cn_photos.py --check         # 校验产物
"""

from __future__ import annotations

import argparse
import http.cookiejar
import io
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOTS_JSON = os.path.join(ROOT, "regions", "cn", "spots.json")
ASSETS = os.path.join(ROOT, "regions", "cn", "assets")
THUMB_DIR = os.path.join(ASSETS, "photos")
OUT_JSON = os.path.join(ASSETS, "photos_index.json")
FULL_DIR = os.path.join(ROOT, "build_cn", "_photos")
CACHE_JSON = os.path.join(ROOT, "build", "cache", "ctrip_photos.json")
CTRIP_MAP = os.path.join(ROOT, "build", "assets", "ctrip.json")

THUMB_MAX = 160
THUMB_QUALITY = 58
MAX_THUMB_BYTES = 40 * 1024
MIN_IMAGE_BYTES = 5 * 1024
MAX_DOWNLOAD_BYTES = 40 * 1024 * 1024

SRC_CTRIP = "携程旅行"
SRC_BAIDU = "百度图片"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

CTRIP_API = "https://m.ctrip.com/restapi/soa2/18109/json/getAttractionList"
CTRIP_HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": UA,
    "Origin": "https://you.ctrip.com",
    "Referer": "https://you.ctrip.com/",
}

BAIDU_ACJSON = ("https://image.baidu.com/search/acjson?tn=resultjson_com&logid=1&ipn=rj"
                "&ct=201326592&is=&fp=result&fr=&word=%s&queryWord=%s&pn=0&rn=30")

# 名字里常见的行政区前缀（用于把「六安万佛湖」削成「万佛湖」）
CITY_PREFIX = re.compile(r"^[\u4e00-\u9fff]{2,4}(?:省|市|州|县|区|盟|旗)")
NAME_SUFFIX = (
    "国家级旅游度假区", "国家森林公园", "国家湿地公园", "国家地质公园", "国家公园",
    "风景名胜区", "旅游度假区", "森林公园", "湿地公园", "地质公园", "生态旅游区",
    "旅游景区", "旅游区", "风景区", "景区", "度假区", "保护区", "公园", "景区",
)
PUNCT = re.compile(r"[\s·・\-—()（）《》\"'“”‘’、，,。.．/\\+]+")

# 百度结果里明显不是照片的东西
JUNK_URL = re.compile(r"(logo|icon|banner|/ad/|advert|spider|placeholder|default_|"
                      r"loading|blank|error|avatar|qrcode)", re.I)
# 百度结果里明显是广告/攻略页而不是风景照的标题
AD_TITLE = re.compile(r"(一日游|二日游|三日游|跟团|自由行|自驾游|路线|攻略|门票|特惠|促销|"
                       r"优惠|团购|报名|预订|联系电话|旅行社|包车|向导)")

_lock = threading.Lock()
_stats = {"ctrip_req": 0, "ctrip_block": 0, "baidu_req": 0, "baidu_block": 0,
          "dl_ok": 0, "dl_fail": 0}


# --------------------------------------------------------------------------- #
# 名称归一 / 名称相似度 / 坐标
# --------------------------------------------------------------------------- #

def strip_suffix(s):
    """去掉景区类后缀（只去一次）。"""
    for suf in NAME_SUFFIX:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            return s[: -len(suf)]
    return s


def core_key(text, city=None):
    """把一个地名压成「核心词」。

    「黄山市黄山风景区」+city=黄山 → 「黄山」；
    「池州市九华山风景区」+city=池州 → 「九华山」。
    先去标点，再去掉本市前缀与行政后缀字，最后去掉景区类后缀，
    在所有候选里取最短的非空串（短 = 已剥掉行政壳与通用后缀）。
    """
    s = PUNCT.sub("", text or "")
    if not s:
        return ""
    cands = [s]
    if city and s.startswith(city):
        rest = s[len(city):]
        rest = re.sub(r"^[省市州县区盟旗]+", "", rest) or rest
        if rest:
            cands.append(rest)
    for c in list(cands):
        cands.append(strip_suffix(c))
    cands = [c for c in cands if c]
    if not cands:
        return ""
    shortest = min(cands, key=len)
    return shortest if len(shortest) >= 2 else max(cands, key=len)


def core_keys(spot):
    """该景点所有可能的核心词（名字 / 行政区全称 / 携程全名）。"""
    city = spot.get("city") or ""
    out = set()
    for key in ("name", "area", "mctName"):
        v = spot.get(key)
        if isinstance(v, str) and v:
            k = core_key(v, city)
            if k:
                out.add(k)
    return out


def name_score(a, b):
    """名称相似度（0–100），沿用 build_hn/make_ctrip_poi.py:147 的口径。"""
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


_A_AXIS = 6378245.0
_EE = 0.00669342162296594323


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
    magic = 1 - _EE * magic * magic
    sq = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((_A_AXIS * (1 - _EE)) / (magic * sq) * math.pi)
    dlng = (dlng * 180.0) / (_A_AXIS / sq * math.cos(rad) * math.pi)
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


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #

def http_get(url, headers=None, timeout=30, opener=None, retries=2):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        h.update(headers)
    op = opener or urllib.request.build_opener()
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=h)
            with op.open(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            time.sleep(0.7 * (i + 1))
    return None


def ctrip_post(body, tries=3):
    """POST 携程接口；432 是 WAF 拦截，直接放弃该关键词。"""
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for i in range(tries):
        try:
            req = urllib.request.Request(CTRIP_API, data=data, headers=CTRIP_HEADERS, method="POST")
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read().decode("utf-8", "replace")
            j = json.loads(raw)
            with _lock:
                _stats["ctrip_req"] += 1
            return j
        except urllib.error.HTTPError as e:
            if e.code == 432:
                with _lock:
                    _stats["ctrip_block"] += 1
                return {}
            time.sleep(1.0 * (i + 1))
        except Exception:
            time.sleep(1.0 * (i + 1))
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


def trim_card(c):
    """只留匹配与取图需要的字段，避免缓存膨胀。"""
    co = c.get("coordinate") or {}
    return {
        "poiName": c.get("poiName"),
        "businessId": c.get("businessId"),
        "poiId": c.get("poiId"),
        "districtId": c.get("districtId"),
        "districtName": c.get("districtName"),
        "sightLevelStr": c.get("sightLevelStr"),
        "coverImageUrl": c.get("coverImageUrl"),
        "detailUrl": c.get("detailUrl"),
        "coordinate": {"latitude": co.get("latitude"), "longitude": co.get("longitude"),
                       "coordinateType": co.get("coordinateType")},
    }


def fetch_ctrip_cards(keyword, district_id):
    body = {"scene": "onlinesearch", "districtId": int(district_id), "index": 1, "sortType": 1,
            "count": 8, "filter": {"filterItems": ["0"]}, "keyword": keyword,
            "returnModuleType": "all"}
    j = ctrip_post(body)
    raw = []
    collect_cards(j, raw)
    seen = set()
    cards = []
    for c in raw:
        key = c.get("businessId") or c.get("poiId")
        if key in seen:
            continue
        seen.add(key)
        cards.append(trim_card(c))
    return cards


# ---- 百度（需要 cookie） ---------------------------------------------- #

_baidu_lock = threading.Lock()
_baidu_opener = None


def baidu_opener():
    """全局 cookie opener：先访问首页拿 BAIDUID，否则接口返回 antiFlag。"""
    global _baidu_opener
    with _baidu_lock:
        if _baidu_opener is None:
            jar = http.cookiejar.CookieJar()
            op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
            op.addheaders = [("User-Agent", UA), ("Accept-Language", "zh-CN,zh;q=0.9")]
            try:
                op.open("https://image.baidu.com/", timeout=25).read()
            except Exception:
                pass
            _baidu_opener = op
        return _baidu_opener


def baidu_reset():
    global _baidu_opener
    with _baidu_lock:
        _baidu_opener = None
    return baidu_opener()


def baidu_search(query):
    """→ (entries, blocked)。entries 为裁剪过的候选列表。"""
    q = urllib.parse.quote(query)
    url = BAIDU_ACJSON % (q, q)
    headers = {
        "User-Agent": UA,
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://image.baidu.com/search/index?tn=baiduimage&word=%s" % q,
    }
    op = baidu_opener()
    for attempt in range(3):
        raw = http_get(url, headers, timeout=25, opener=op, retries=1)
        if raw is None:
            time.sleep(1.0 + attempt)
            continue
        txt = raw.decode("utf-8", "replace")
        try:
            j = json.loads(txt)
        except Exception:
            time.sleep(1.0 + attempt)
            continue
        with _lock:
            _stats["baidu_req"] += 1
        if j.get("antiFlag") or "Forbid spider access" in txt:
            with _lock:
                _stats["baidu_block"] += 1
            op = baidu_reset()
            time.sleep(1.2 + attempt)
            continue
        entries = []
        for e in (j.get("data") or []):
            if not isinstance(e, dict):
                continue
            thumb = e.get("thumbURL") or e.get("middleURL")
            if not thumb or JUNK_URL.search(thumb):
                continue
            entries.append({
                "thumbURL": thumb,
                "width": e.get("width") or 0,
                "height": e.get("height") or 0,
                "title": (e.get("fromPageTitle") or "").strip()[:120],
                "host": e.get("fromURLHost") or "",
            })
        return entries, False
    return [], True


def baidu_rank(entry, spot, city):
    """给百度候选打分：标题/站点命中景点名 + 横图 + 分辨率 − 广告味。"""
    name = spot.get("name") or ""
    core = strip_suffix(PUNCT.sub("", name))
    title = (entry.get("title") or "") + " " + (entry.get("host") or "")
    score = 0.0
    if core and core in title:
        score += 60
    elif len(core) >= 2 and core[:2] in title:
        score += 34
    if city and city in title:
        score += 12
    w, h = entry.get("width") or 0, entry.get("height") or 0
    if w and h:
        if w >= h:
            score += 26
        else:
            score -= 18
    if w >= 900:
        score += 8
    if w and w < 400:
        score -= 40
    if h and w and (h / max(w, 1)) > 2.2:
        score -= 25
    if AD_TITLE.search(title):
        score -= 30
    return score


# --------------------------------------------------------------------------- #
# 缓存
# --------------------------------------------------------------------------- #

def load_cache():
    if os.path.exists(CACHE_JSON):
        try:
            with open(CACHE_JSON, encoding="utf-8") as fh:
                doc = json.load(fh)
        except Exception:
            doc = {}
    else:
        doc = {}
    doc.setdefault("cards", {})
    doc.setdefault("baidu", {})
    doc.setdefault("spots", {})
    return doc


def save_cache(cache):
    os.makedirs(os.path.dirname(CACHE_JSON), exist_ok=True)
    tmp = CACHE_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, ensure_ascii=False)
    os.replace(tmp, CACHE_JSON)


def load_city_district():
    """城市 → 携程分区 id（build/assets/ctrip.json 缺失时全部退回 14）。"""
    m = {}
    if os.path.exists(CTRIP_MAP):
        try:
            with open(CTRIP_MAP, encoding="utf-8") as fh:
                for city, url in json.load(fh).items():
                    mm = re.search(r"/sight/([A-Za-z]+)(\d+)\.html", url)
                    if mm:
                        m[city] = mm.group(2)
        except Exception:
            pass
    return m


# --------------------------------------------------------------------------- #
# 下载 / 缩略图
# --------------------------------------------------------------------------- #

def download_image(url, referer=None):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"}
    if referer:
        h["Referer"] = referer
    op = urllib.request.build_opener()
    try:
        req = urllib.request.Request(url, headers=h)
        with op.open(req, timeout=40) as r:
            data = r.read(MAX_DOWNLOAD_BYTES + 1)
    except Exception:
        return None
    if not data or len(data) < MIN_IMAGE_BYTES:
        return None
    if data[:3] != b"\xff\xd8\xff" and data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    return data, im


def save_assets(sid, data, im, url, source, title):
    """原图 → build_cn/_photos/；缩略图 → regions/cn/assets/photos/。"""
    os.makedirs(FULL_DIR, exist_ok=True)
    os.makedirs(THUMB_DIR, exist_ok=True)
    fmt = (im.format or "JPEG").upper()
    ext = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}.get(fmt, ".jpg")
    full = os.path.join(FULL_DIR, sid + ext)
    with open(full, "wb") as fh:
        fh.write(data)

    rgb = im.convert("RGB")
    rgb.thumbnail((THUMB_MAX, THUMB_MAX), Image.LANCZOS)
    tw, th = rgb.size
    thumb = os.path.join(THUMB_DIR, sid + ".jpg")
    rgb.save(thumb, "JPEG", quality=THUMB_QUALITY, progressive=False, optimize=True)
    if os.path.getsize(thumb) > MAX_THUMB_BYTES:
        rgb.save(thumb, "JPEG", quality=45, progressive=False, optimize=True)

    rec = {
        "file": "photos/%s.jpg" % sid,
        "source": source,
        "sourceUrl": url,
        "title": (title or "")[:120],
        "w": tw,
        "h": th,
    }
    return rec, full, thumb


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #

def load_5a_spots():
    with open(SPOTS_JSON, encoding="utf-8") as fh:
        doc = json.load(fh)
    return [s for s in doc.get("spots", []) if str(s.get("level", "")).strip() == "5A"]


def queries_of(spot):
    out = []
    for q in [spot.get("name")] + list(spot.get("q") or []):
        if isinstance(q, str) and q and q not in out:
            out.append(q)
    return out[:3]


def match_ctrip(spot, cards, city):
    """按 名称核心词 + 直线距离 给携程卡片打分。"""
    spot_cores = core_keys(spot)
    best = None
    for c in cards:
        url = c.get("coverImageUrl")
        if not url:
            continue
        co = c.get("coordinate") or {}
        lon, lat = co.get("longitude"), co.get("latitude")
        if lon is None or lat is None:
            continue
        glon, glat = bd2wgs(float(lon), float(lat))
        km = hav_km(float(spot["lon"]), float(spot["lat"]), glon, glat)
        if km > 30:
            continue
        cc = core_key(c.get("poiName"), city)
        if len(cc) < 2:
            continue
        sc = 0
        for sp in spot_cores:
            if cc == sp:
                sc = max(sc, 100)
            elif cc in sp or sp in cc:
                sc = max(sc, 84)
            else:
                sc = max(sc, name_score(cc, sp))
        if sc < 50:
            continue
        sc -= min(km, 30) * 0.8
        if best is None or sc > best[0]:
            best = (sc, c, km)
    return best


def run_fetch(limit=None, only=None, resume=False):
    spots = load_5a_spots()
    if only:
        wanted = set(only)
        spots = [s for s in spots if str(s.get("id")) in wanted]
    if limit:
        spots = spots[:limit]

    city_did = load_city_district()
    cache = load_cache()
    os.makedirs(THUMB_DIR, exist_ok=True)
    os.makedirs(FULL_DIR, exist_ok=True)

    # ---------------- 阶段 A：携程卡片 ----------------
    kw_need = {}
    for s in spots:
        did = city_did.get(s.get("city"), "14")
        for kw in queries_of(s):
            kw_need.setdefault(kw, did)
    todo = [(kw, did) for kw, did in kw_need.items() if kw not in cache["cards"]]
    if todo:
        print("[A] 携程关键词 %d 个（缓存命中 %d）" % (len(todo), len(kw_need) - len(todo)), flush=True)

        def work(item):
            kw, did = item
            cards = fetch_ctrip_cards(kw, did)
            with _lock:
                cache["cards"][kw] = cards
            return len(cards)

        with ThreadPoolExecutor(max_workers=5) as ex:
            done = 0
            for n in ex.map(work, todo):
                done += 1
                if done % 40 == 0:
                    print("    %d/%d" % (done, len(todo)), flush=True)
        save_cache(cache)
        print("[A] 携程卡片缓存完成" % (), flush=True)

    # ---------------- 阶段 B：匹配 ----------------
    picked = {}
    for s in spots:
        sid = str(s["id"])
        city = s.get("city") or ""
        best = None
        for kw in queries_of(s):
            cards = cache["cards"].get(kw) or []
            hit = match_ctrip(s, cards, city)
            if hit and (best is None or hit[0] > best[0]):
                best = hit
        if best:
            sc, card, km = best
            picked[sid] = [{
                "source": SRC_CTRIP,
                "url": card.get("coverImageUrl"),
                "title": s.get("name"),
                "match": round(sc, 1),
                "km": round(km, 1),
            }]
    print("[B] 携程命中 %d / %d" % (len(picked), len(spots)), flush=True)

    # ---------------- 阶段 C：百度兜底 ----------------
    need_baidu = [s for s in spots if str(s["id"]) not in picked]
    baidu_need = {}
    for s in need_baidu:
        for kw in queries_of(s):
            baidu_need.setdefault(kw, None)
    todo_b = [kw for kw in baidu_need if kw not in cache["baidu"]]
    if todo_b:
        print("[C] 百度关键词 %d 个" % len(todo_b), flush=True)

        def work_b(kw):
            entries, blocked = baidu_search(kw)
            with _lock:
                cache["baidu"][kw] = {"entries": entries, "blocked": blocked}
            return len(entries)

        with ThreadPoolExecutor(max_workers=3) as ex:
            done = 0
            for n in ex.map(work_b, todo_b):
                done += 1
                if done % 30 == 0:
                    print("    %d/%d" % (done, len(todo_b)), flush=True)
        save_cache(cache)
        print("[C] 百度缓存完成", flush=True)

    for s in need_baidu:
        sid = str(s["id"])
        cands = []
        for kw in queries_of(s):
            entries = (cache["baidu"].get(kw) or {}).get("entries") or []
            for e in entries:
                cands.append((baidu_rank(e, s, s.get("city") or ""), e))
        cands.sort(key=lambda t: -t[0])
        alts = []
        for sc, e in cands:
            if sc < 20:
                break
            alts.append({
                "source": SRC_BAIDU,
                "url": e.get("thumbURL"),
                "title": e.get("title") or s.get("name"),
                "match": round(sc, 1),
            })
            if len(alts) >= 5:
                break
        if alts:
            picked[sid] = alts
    n_baidu_pick = sum(1 for v in picked.values() if v[0]["source"] == SRC_BAIDU)
    print("[C] 百度补位命中 %d（总命中 %d）" % (n_baidu_pick, len(picked)), flush=True)

    # ---------------- 阶段 D：下载 + 落盘 ----------------
    records = {}
    skipped = 0
    todo_dl = []

    def work_d(sid):
        for info in picked[sid]:
            referer = ("https://you.ctrip.com/" if info["source"] == SRC_CTRIP
                       else "https://image.baidu.com/")
            got = download_image(info["url"], referer=referer)
            if got is None:
                continue
            data, im = got
            rec, _full, _thumb = save_assets(sid, data, im, info["url"],
                                             info["source"], info.get("title"))
            with _lock:
                _stats["dl_ok"] += 1
            return sid, rec
        with _lock:
            _stats["dl_fail"] += 1
        return sid, None

    for s in spots:
        sid = str(s["id"])
        cached = cache["spots"].get(sid) if resume else None
        if cached:
            fp = os.path.join(ASSETS, cached.get("file", ""))
            if os.path.exists(fp) and os.path.getsize(fp) > 0:
                records[sid] = cached
                skipped += 1
                continue
        if sid in picked:
            todo_dl.append(sid)

    print("[D] 待下载 %d 张（缓存复用 %d）" % (len(todo_dl), skipped), flush=True)
    if todo_dl:
        with ThreadPoolExecutor(max_workers=5) as ex:
            done = 0
            for sid, rec in ex.map(work_d, todo_dl):
                done += 1
                if rec:
                    records[sid] = rec
                    cache["spots"][sid] = rec
                if done % 20 == 0:
                    print("    %d/%d" % (done, len(todo_dl)), flush=True)
                    save_cache(cache)
        save_cache(cache)

    # ---------------- 阶段 E：下载失败的再走百度 ----------------
    failed = [s for s in spots if str(s["id"]) not in records]
    if failed:
        print("[E] 失败 %d 个，改走百度重试" % len(failed), flush=True)
        kws = []
        for s in failed:
            for kw in queries_of(s):
                if kw not in cache["baidu"]:
                    kws.append(kw)
        if kws:
            kws = list(dict.fromkeys(kws))

            def work_b2(kw):
                entries, blocked = baidu_search(kw)
                with _lock:
                    cache["baidu"][kw] = {"entries": entries, "blocked": blocked}
                return len(entries)

            with ThreadPoolExecutor(max_workers=3) as ex:
                list(ex.map(work_b2, kws))
            save_cache(cache)
        for s in failed:
            sid = str(s["id"])
            cands = []
            for kw in queries_of(s):
                entries = (cache["baidu"].get(kw) or {}).get("entries") or []
                for e in entries:
                    cands.append((baidu_rank(e, s, s.get("city") or ""), e))
            cands.sort(key=lambda t: -t[0])
            picked[sid] = [{
                "source": SRC_BAIDU,
                "url": e.get("thumbURL"),
                "title": e.get("title") or s.get("name"),
                "match": round(sc, 1),
            } for sc, e in cands[:5] if sc >= 20]
        retry = [str(s["id"]) for s in failed if picked.get(str(s["id"]))]
        if retry:
            with ThreadPoolExecutor(max_workers=5) as ex:
                for sid, rec in ex.map(work_d, retry):
                    if rec:
                        records[sid] = rec
                        cache["spots"][sid] = rec
            save_cache(cache)

    # ---------------- 落 photos.json ----------------
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False, indent=1)

    # ---------------- 汇总 ----------------
    by_src = {}
    for r in records.values():
        by_src[r["source"]] = by_src.get(r["source"], 0) + 1
    missing = [str(s["id"]) for s in spots if str(s["id"]) not in records]
    total_bytes = 0
    for r in records.values():
        p = os.path.join(ASSETS, r["file"])
        if os.path.exists(p):
            total_bytes += os.path.getsize(p)
    print("=" * 60)
    print("照片 %d / %d" % (len(records), len(spots)))
    for k in sorted(by_src):
        print("  %-8s %d" % (k, by_src[k]))
    print("  缩略图合计 %.1f KB" % (total_bytes / 1024.0))
    print("  无照片 %d 个: %s" % (len(missing), ", ".join(missing[:30]) +
                                 (" ..." if len(missing) > 30 else "")))
    print("  stats:", _stats)
    return 0


# --------------------------------------------------------------------------- #
# --check
# --------------------------------------------------------------------------- #

def check():
    errors = []
    if not os.path.exists(OUT_JSON):
        print("FAIL: %s does not exist" % OUT_JSON)
        return 1
    with open(OUT_JSON, encoding="utf-8") as fh:
        photos = json.load(fh)

    by_src = {}
    seen_files = {}
    for sid, rec in photos.items():
        src = rec.get("source", "?")
        by_src[src] = by_src.get(src, 0) + 1
        rel = rec.get("file")
        if not rel or not rel.startswith("photos/"):
            errors.append("%s: bad file field %r" % (sid, rel))
            continue
        if rel in seen_files:
            errors.append("%s: duplicate file %s (also %s)" % (sid, rel, seen_files[rel]))
        seen_files[rel] = sid
        fp = os.path.join(ASSETS, rel)
        if not os.path.exists(fp):
            errors.append("%s: file missing %s" % (sid, rel))
            continue
        size = os.path.getsize(fp)
        if size > MAX_THUMB_BYTES:
            errors.append("%s: thumbnail too large (%d bytes)" % (sid, size))
        if size < 500:
            errors.append("%s: thumbnail suspiciously small (%d bytes)" % (sid, size))
        try:
            with open(fp, "rb") as fh:
                head = fh.read(3)
            if head != b"\xff\xd8\xff":
                errors.append("%s: not a JPEG" % sid)
                continue
            im = Image.open(fp)
            im.load()
        except Exception as exc:
            errors.append("%s: undecodable (%s)" % (sid, exc))
            continue
        if im.format != "JPEG":
            errors.append("%s: format %s" % (sid, im.format))
        if im.size != (rec.get("w"), rec.get("h")):
            errors.append("%s: w/h %s != actual %s" % (sid, (rec.get("w"), rec.get("h")), im.size))
        if max(im.size) > THUMB_MAX:
            errors.append("%s: thumbnail longer side %d > %d" % (sid, max(im.size), THUMB_MAX))
        for key in ("source", "sourceUrl", "title"):
            if not rec.get(key):
                errors.append("%s: missing %s" % (sid, key))

    ids = list(photos.keys())
    if len(ids) != len(set(ids)):
        errors.append("duplicate ids in photos.json")

    if errors:
        print("FAIL: %d problem(s)" % len(errors))
        for e in errors[:25]:
            print("  - %s" % e)
        return 1

    n_ctrip = by_src.get(SRC_CTRIP, 0)
    n_baidu = by_src.get(SRC_BAIDU, 0)
    print("PASS: %d photos (ctrip=%d baidu=%d)" % (len(photos), n_ctrip, n_baidu))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fetch one representative photo per 5A CN spot")
    ap.add_argument("--spots", type=int, default=None, help="只跑前 N 个（试跑）")
    ap.add_argument("--only", action="append", default=None, help="只跑指定 id（可重复）")
    ap.add_argument("--resume", action="store_true", help="复用缓存里已有的结果")
    ap.add_argument("--check", action="store_true", help="校验 photos.json 与缩略图")
    args = ap.parse_args(argv)
    if args.check:
        return check()
    return run_fetch(limit=args.spots, only=args.only, resume=args.resume)


if __name__ == "__main__":
    sys.exit(main())
