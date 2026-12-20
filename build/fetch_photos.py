"""为每个景点联网抓取真实照片（Bing 图片搜索 -> 下载 -> 校验 -> 缩放）并记录来源。

产出:
  regions/sh/assets/photos/<id>.jpg     640px 宽 JPEG
  regions/sh/assets/photos.json         {id: {file,w,h,source,sourceUrl,title,query}}
"""
import html
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "regions", "sh", "assets")
PHOTO_DIR = os.path.join(ASSETS, "photos")
os.makedirs(PHOTO_DIR, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

# 可信度高的图源（用于排序）；其余为通用站
TRUST = {
    "commons.wikimedia.org": 100, "upload.wikimedia.org": 100, "wikimedia.org": 100,
    "zh.wikipedia.org": 95, "wikipedia.org": 95,
    "ctrip.com": 85, "you.ctrip.com": 85, "qunar.com": 82, "mafengwo.cn": 82,
    "meituan.com": 80, "dianping.com": 78, "klook.cn": 76, "kkday.com": 74,
    " flickr.com": 74, "flickr.com": 74, "unsplash.com": 72, "pexels.com": 72,
    "pixabay.com": 72, "sinaimg.cn": 65, "sina.com.cn": 62, "sohu.com": 60,
    "163.com": 58, "qq.com": 56, "baidu.com": 55, "699pic.com": 50,
    "tuchong.com": 50, "quanjing.com": 48, "zcool.com.cn": 46, "16pic.com": 44,
    "nipic.com": 42, "58pic.com": 40, "ibaotu.com": 38, "huitu.com": 36,
}

SITE_LABEL = {
    "commons.wikimedia.org": "Wikimedia Commons", "upload.wikimedia.org": "Wikimedia Commons",
    "zh.wikipedia.org": "维基百科", "en.wikipedia.org": "Wikipedia",
    "klook.cn": "Klook 客路", "kkday.cn": "KKday", "klook.com": "Klook",
    "ctrip.com": "携程旅行", "you.ctrip.com": "携程旅行", "qunar.com": "去哪儿旅行",
    "mafengwo.cn": "马蜂窝", "meituan.com": "美团", "dianping.com": "大众点评",
    "sinaimg.cn": "新浪", "sina.com.cn": "新浪", "sohu.com": "搜狐",
    "163.com": "网易", "qq.com": "腾讯", "baidu.com": "百度",
    "699pic.com": "摄图网", "tuchong.com": "图虫", "quanjing.com": "全景网",
    "zcool.com.cn": "站酷", "16pic.com": "六图网", "nipic.com": "昵图网",
    "58pic.com": "千图网", "ibaotu.com": "包图网", "huitu.com": "汇图网",
    "flickr.com": "Flickr", "unsplash.com": "Unsplash", "pexels.com": "Pexels",
    "pixabay.com": "Pixabay", "zhihu.com": "知乎", "bilibili.com": "哔哩哔哩",
    "youtube.com": "YouTube", "mafengwo.com": "马蜂窝",
}


def http_get(url, referer=None, timeout=25, retries=2):
    for i in range(retries):
        try:
            h = {"User-Agent": UA, "Accept": "*/*"}
            if referer:
                h["Referer"] = referer
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            time.sleep(0.6 * (i + 1))
    return None


def bing_images(query, count=35):
    q = urllib.parse.quote(query)
    url = f"https://cn.bing.com/images/async?q={q}&first=0&count={count}&mmasync=1&async=content"
    raw = http_get(url, referer="https://cn.bing.com/images/search?q=" + q)
    if not raw:
        return []
    txt = raw.decode("utf-8", "ignore")
    out = []
    for m in re.finditer(r'\sm="([^"]{40,4000})"', txt):
        blob = html.unescape(m.group(1))
        try:
            d = json.loads(blob)
        except Exception:
            continue
        if d.get("murl"):
            out.append(d)
    # 去重
    seen, res = set(), []
    for d in out:
        if d["murl"] in seen:
            continue
        seen.add(d["murl"])
        res.append(d)
    return res


def host_of(url):
    try:
        h = urllib.parse.urlparse(url).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    except Exception:
        return ""


def score(d):
    host = host_of(d.get("purl") or d["murl"])
    s = 0
    for k, v in TRUST.items():
        if host.endswith(k):
            s = max(s, v)
            break
    title = (d.get("t") or "") + (d.get("desc") or "")
    # 标题里出现景点关键词加分
    return s, title


def download(murl, referer=None):
    """先直连下载，失败则走 weserv 中继。"""
    data = http_get(murl, referer=referer, timeout=25)
    if data and len(data) > 4000:
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
            return data, im
        except Exception:
            pass
    # weserv 中继：去掉 scheme，URL 编码
    try:
        bare = re.sub(r'^https?://', '', murl)
        relay = "https://images.weserv.nl/?url=" + urllib.parse.quote(bare, safe="") + "&w=1000&output=jpg&q=85"
        data = http_get(relay, timeout=35)
        if data and len(data) > 4000:
            im = Image.open(io.BytesIO(data))
            im.load()
            return data, im
    except Exception:
        pass
    return None, None


def process(spot):
    sid = spot["id"]
    out_path = os.path.join(PHOTO_DIR, f"{sid}.jpg")
    if os.path.exists(out_path) and os.path.getsize(out_path) > 8000:
        return sid, "cached"
    queries = [spot["name"]] + [q for q in spot.get("q", [])][:2]
    for qi, query in enumerate(queries):
        try:
            cands = bing_images(query)
        except Exception:
            cands = []
        if not cands:
            continue
        ranked = sorted(cands, key=lambda d: -score(d)[0])
        for d in ranked[:12]:
            murl = d.get("murl")
            purl = d.get("purl") or ""
            if not murl.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp")):
                continue
            data, im = download(murl, referer=purl or None)
            if im is None:
                continue
            w, h = im.size
            if w < 600 or h < 360:
                continue
            ar = w / h
            if ar < 1.05 or ar > 2.6:
                continue
            im = im.convert("RGB")
            nw = 640
            nh = max(1, int(h * nw / w))
            im = im.resize((nw, nh), Image.LANCZOS)
            im.save(out_path, "JPEG", quality=80, optimize=True, progressive=True)
            host = host_of(purl or murl)
            label = SITE_LABEL.get(host)
            if not label:
                for k, v in SITE_LABEL.items():
                    if host.endswith(k):
                        label = v
                        break
            if not label:
                label = host
            rec = {
                "file": f"photos/{sid}.jpg",
                "w": nw, "h": nh,
                "source": label,
                "sourceUrl": purl or murl,
                "title": (d.get("t") or "").strip()[:120],
                "query": query,
            }
            return sid, rec
        time.sleep(0.5)
    return sid, None


def main():
    with open(os.path.join(ROOT, "regions", "sh", "spots.json"), encoding="utf-8") as f:
        data = json.load(f)
    spots = data["spots"]
    only = sys.argv[1:] if len(sys.argv) > 1 else None
    if only:
        spots = [s for s in spots if s["id"] in only]
    photos_path = os.path.join(ASSETS, "photos.json")
    photos = {}
    if os.path.exists(photos_path):
        with open(photos_path, encoding="utf-8") as f:
            photos = json.load(f)
    lock = {"n": 0, "miss": []}

    def run(s):
        try:
            sid, rec = process(s)
        except Exception as e:
            sid, rec = s["id"], {"error": str(e)[:120]}
        if isinstance(rec, dict) and "file" in rec:
            photos[sid] = rec
        elif rec != "cached":
            lock["miss"].append(sid)
        lock["n"] += 1
        print(f"[{lock['n']}/{len(spots)}] {s['name']} -> "
              f"{(photos.get(sid) or {}).get('source', 'MISS')}", flush=True)
        with open(photos_path, "w", encoding="utf-8") as f:
            json.dump(photos, f, ensure_ascii=False, indent=1)

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(run, spots))
    print(f"DONE ok={len(photos)} miss={lock['miss']}", flush=True)


if __name__ == "__main__":
    main()
