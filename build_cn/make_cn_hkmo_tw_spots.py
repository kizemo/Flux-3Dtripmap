# -*- coding: utf-8 -*-
"""N16：港澳台景点补充（非大陆 A 级评级口径）。

港澳台在 regions/cn/views.json 已有视图预设（xianggang/aomen/taiwan），
但 regions/cn/spots.json 里 prov 从无这三地 ⇒ 视图景点为 0。本脚本补入景点。

数据源：
  1. OpenFreeMap 矢量瓦片 poi 层（attraction/museum/viewpoint/theme_park/zoo 等），
     中文名优先，省界多边形裁剪（© OpenStreetMap contributors，ODbL-1.0）；
     瓦片缓存 build_cn/cache/hkmo_tw/（不入库），抓一次后离线可复现。
  2. 香港官方「主要景点」CSV（文化体育及旅游局，14 条含坐标）简体版，权威兜底。
  3. 港澳台不采用大陆 A 级评定：level 留空，用 tag/detail 说明来源与口径。

口径：
  - prov = xianggang / aomen / taiwan（与 views.json filter 对齐）
  - level = ""（非 A 级），lvConf = "low"（提示非官方名录口径），
    tag = "香港主要景点"/"澳门景点"/"台湾景点"，src = 来源
  - tier 按 driveMin 统一分档（港澳台以各自行政中心/核心城市为基准）
  - id 前缀 hk-/mo-/tw-，避免与既有 cn* 冲突

输出：regions/cn/assets/hkmo_tw_spots.json（{meta,spots}），
     再由 merge 脚本并入 spots.json（本脚本只产出资产，合并另做）。

用法：python -X utf8 build_cn/make_cn_hkmo_tw_spots.py [--offline]
"""
import csv
import json
import math
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(HERE, "cache", "hkmo_tw")
HK_CSV = os.path.join(HERE, "cache", "hkmo", "hk_attractions_sc.csv")
OUT = os.path.join(A, "hkmo_tw_spots.json")
sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402

OFFLINE = "--offline" in sys.argv
TILEJSON = "https://tiles.openfreemap.org/planet"
UA = "CN-tripmap-build/1.0"
ATTR_CLASSES = {"attraction", "museum", "viewpoint", "theme_park", "zoo",
                "aquarium", "artwork", "memorial", "castle", "ruins", "gallery"}
EXTENT = 4096

# 每个区域的核心中心点（z14），围绕各点抓 3x3 瓦片
CENTERS = {
    "xianggang": [(114.17, 22.29), (114.10, 22.32), (114.25, 22.28), (113.98, 22.32), (114.27, 22.35)],
    "aomen": [(113.556, 22.16), (113.57, 22.20), (113.55, 22.13)],
    # 台湾面积大，抓主要旅游城市（台北/新北/台中/台南/高雄/花莲/台东/南投日月潭）
    "taiwan": [(121.56, 25.03), (121.46, 25.06), (120.68, 24.15), (120.20, 23.00),
               (120.30, 22.63), (121.60, 24.00), (121.15, 22.75), (120.91, 23.86)],
}
# 各区域基准点（算 driveMin）
BASE = {"xianggang": (114.1694, 22.2844), "aomen": (113.5560, 22.1590),
        "taiwan": (121.5654, 25.0330)}
# 台湾主要城市中心（用于给景点标 city）
TW_CITIES = [("台北", 121.56, 25.03), ("新北", 121.46, 25.01), ("桃园", 121.30, 24.99),
             ("台中", 120.68, 24.15), ("台南", 120.20, 23.00), ("高雄", 120.30, 22.63),
             ("花莲", 121.60, 24.00), ("台东", 121.15, 22.75), ("南投", 120.91, 23.86),
             ("嘉义", 120.45, 23.48), ("基隆", 121.74, 25.13), ("新竹", 121.00, 24.80)]

# 人工整理的知名景点兜底（台湾/澳门部分官方名录景点，确保代表性景点在列）
# name, lon, lat, city
MANUAL = [
    # 澳门世界遗产 / 知名景点
    ("大三巴牌坊", 113.5414, 22.1977, "澳门", "aomen"),
    ("妈阁庙", 113.5328, 22.1827, "澳门", "aomen"),
    ("议事亭前地", 113.5395, 22.1980, "澳门", "aomen"),
    ("澳门历史城区", 113.5390, 22.1970, "澳门", "aomen"),
    ("威尼斯人度假村", 113.5682, 22.1380, "澳门", "aomen"),
    ("澳门塔", 113.5640, 22.1750, "澳门", "aomen"),
    ("金莲花广场", 113.5570, 22.1850, "澳门", "aomen"),
    ("东望洋灯塔", 113.5510, 22.1900, "澳门", "aomen"),
    # 台湾知名景点
    ("台北101", 121.5645, 25.0336, "台北", "taiwan"),
    ("故宫博物院", 121.5485, 25.1024, "台北", "taiwan"),
    ("日月潭", 120.9150, 23.8560, "南投", "taiwan"),
    ("阿里山", 120.8030, 23.5080, "嘉义", "taiwan"),
    ("太鲁阁", 121.4950, 24.1400, "花莲", "taiwan"),
    ("九份老街", 121.8450, 25.1280, "新北", "taiwan"),
    ("西子湾", 120.2830, 22.6250, "高雄", "taiwan"),
    ("爱河", 120.3010, 22.6270, "高雄", "taiwan"),
    ("赤崁楼", 120.2020, 23.0010, "台南", "taiwan"),
    ("安平古堡", 120.1620, 23.0000, "台南", "taiwan"),
    ("阳明山", 121.5500, 25.1500, "台北", "taiwan"),
    ("玉山", 120.9600, 23.4700, "南投", "taiwan"),
]


def log(*a):
    print(*a, flush=True)


def tile_xy(lon, lat, z):
    n = 2.0 ** z
    x = int((lon + 180) / 360 * n)
    lr = math.radians(lat)
    y = int((1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n)
    return x, y


def part2ll(px, py, tx, ty, z):
    n = 2.0 ** z
    lon = (tx + px / EXTENT) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (ty + py / EXTENT) / n))))
    return lon, lat


def get_tile(tpl, tx, ty, z):
    path = os.path.join(CACHE, "z%d_%d_%d.pbf" % (z, tx, ty))
    if os.path.exists(path):
        return open(path, "rb").read()
    if OFFLINE:
        return None
    url = tpl.replace("{z}", str(z)).replace("{x}", str(tx)).replace("{y}", str(ty))
    for k in range(4):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40).read()
            open(path, "wb").write(raw)
            return raw
        except Exception:
            if k == 3:
                log("  tile fail", z, tx, ty)
                return None
            time.sleep(0.5 * (k + 1))
    return None


def load_polygons():
    """港澳台三省边界（用于裁剪，避免抓到邻区 POI）。"""
    adm = json.load(open(os.path.join(A, "admin_region.json"), encoding="utf-8"))
    units = adm.get("units", adm)
    cells = {}
    for u in units:
        code = None
        nm = u.get("name", "")
        if "香港" in nm: code = "xianggang"
        elif "澳门" in nm: code = "aomen"
        elif "台湾" in nm: code = "taiwan"
        if not code: continue
        rings = []
        for poly in u.get("polygons", []):
            pts = [(float(p[0]), float(p[1])) for p in poly if len(p) >= 2]
            if len(pts) >= 3:
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                rings.append((pts, min(xs), min(ys), max(xs), max(ys)))
        cells[code] = rings
    return cells


def in_polygon(lon, lat, rings):
    for pts, x0, y0, x1, y1 in rings:
        if not (x0 <= lon <= x1 and y0 <= lat <= y1): continue
        inside = False; j = len(pts) - 1
        for i in range(len(pts)):
            xi, yi = pts[i]; xj, yj = pts[j]
            if (yi > lat) != (yj > lat):
                xin = xi + (lat - yi) * (xj - xi) / (yj - yi)
                if lon < xin: inside = not inside
            j = i
        if inside: return True
    return False


def hav(lon1, lat1, lon2, lat2):
    la1, lo1 = math.radians(lat1), math.radians(lon1)
    la2, lo2 = math.radians(lat2), math.radians(lon2)
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def pick_zh(tags):
    for k in ("name:zh", "name:zh-Hans", "name:zh-CN", "name"):
        v = (tags.get(k) or "").strip()
        if v and any("\u4e00" <= ch <= "\u9fff" for ch in v):
            return v
    return None


def main():
    os.makedirs(CACHE, exist_ok=True)
    tpl = None
    if not OFFLINE:
        try:
            tpl = json.loads(urllib.request.urlopen(urllib.request.Request(TILEJSON, headers={"User-Agent": UA}), timeout=30).read())["tiles"][0]
        except Exception as e:
            log("tilejson fail, use offline cache:", e)
    if not tpl and not os.listdir(CACHE):
        log("ERROR: no tilejson and no cache"); sys.exit(2)

    polys = load_polygons()
    found = {c: {} for c in CENTERS}  # name -> (lon,lat,cls,subclass)

    for code, centers in CENTERS.items():
        z = 14
        tiles = set()
        for lon, lat in centers:
            tx, ty = tile_xy(lon, lat, z)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    tiles.add((tx + dx, ty + dy))
        log(code, "z", z, "tiles:", len(tiles))
        for i, (tx, ty) in enumerate(sorted(tiles)):
            raw = get_tile(tpl, tx, ty, z) if tpl else get_tile(None, tx, ty, z)
            if not raw: continue
            try:
                layers = mvt.decode_tile(raw)
            except Exception: continue
            poi = layers.get("poi")
            if not poi: continue
            for ft in poi["features"]:
                t = ft["tags"]; c = t.get("class", "")
                if c not in ATTR_CLASSES: continue
                zh = pick_zh(t)
                if not zh: continue
                parts = ft.get("parts") or []
                if not parts or not parts[0]: continue
                pt = parts[0][0]
                lon, lat = part2ll(pt[0], pt[1], tx, ty, z)
                if not in_polygon(lon, lat, polys.get(code, [])): continue
                found[code].setdefault(zh, (round(lon, 5), round(lat, 5), c, t.get("subclass", "")))
            if (i + 1) % 10 == 0:
                log("  %d/%d tiles, %d spots" % (i + 1, len(tiles), len(found[code])))

    # 香港官方 CSV 兜底
    if os.path.exists(HK_CSV):
        raw = open(HK_CSV, "rb").read().decode("utf-8-sig")
        for row in csv.DictReader(raw.splitlines()):
            name = (row.get("景点") or "").strip()
            coord = (row.get("经纬度坐标") or "").strip()
            if not name or not coord: continue
            try:
                lat = float(coord.split(",")[0].replace("N", "").strip())
                lon = float(coord.split(",")[1].replace("E", "").strip())
            except Exception: continue
            found["xianggang"][name] = (round(lon, 5), round(lat, 5), "official", "hk-major-attraction")
        log("HK official CSV merged:", len(found["xianggang"]))

    # 人工兜底
    for name, lon, lat, city, code in MANUAL:
        found[code].setdefault(name, (round(lon, 5), round(lat, 5), "manual", "known-attraction"))

    # 生成 spots
    spots = []
    idx = {c: 0 for c in CENTERS}
    prefix = {"xianggang": "hk", "aomen": "mo", "taiwan": "tw"}
    tagname = {"xianggang": "香港主要景点", "aomen": "澳门景点", "taiwan": "台湾景点"}
    for code in ("xianggang", "aomen", "taiwan"):
        bx, by = BASE[code]
        # 按到基准点距离排序，近的先编号
        items = sorted(found[code].items(), key=lambda kv: hav(kv[1][0], kv[1][1], bx, by))
        for name, (lon, lat, cls, sub) in items:
            idx[code] += 1
            dmin = int(round(hav(lon, lat, bx, by) / 60 * 3))  # 粗略车程：直线km/60*3
            tier = "A" if dmin <= 60 else "B" if dmin <= 120 else "C" if dmin <= 210 else "D"
            if code == "xianggang":
                city = "香港"
            elif code == "aomen":
                city = "澳门"
            else:
                city = min(TW_CITIES, key=lambda c: hav(lon, lat, c[1], c[2]))[0]
            spots.append({
                "id": "%s-%03d" % (prefix[code], idx[code]),
                "name": name, "en": "", "lat": lat, "lon": lon,
                "city": city, "level": "", "area": "", "lvConf": "low",
                "tier": tier, "driveMin": dmin,
                "tag": tagname[code],
                "spot": "%s：%s（非大陆 A 级评级，%s）。" % (
                    tagname[code], name, "OpenStreetMap 开放数据" if cls not in ("official", "manual") else "官方名录/公开资料"),
                "tips": "港澳台景区不采用大陆 A 级评定；出行前请查询当地官方开放与预约信息。",
                "q": [name], "prov": code, "srcRegion": "hkmo_tw",
                "srcTier": None, "driveRef": "当地行政中心", "src": cls,
            })
        log(code, "spots:", len(items))

    meta = {
        "generatedBy": "build_cn/make_cn_hkmo_tw_spots.py（N16）",
        "note": "港澳台景点补充：非大陆 A 级口径，level 留空、lvConf=low；来源 OpenFreeMap/OSM poi（ODbL）+ 香港官方主要景点 CSV + 公开资料。",
        "total": len(spots),
        "counts": {c: sum(1 for s in spots if s["prov"] == c) for c in CENTERS},
    }
    json.dump({"meta": meta, "spots": spots}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    log("DONE:", OUT, os.path.getsize(OUT), "B  total", len(spots), "counts", meta["counts"])


if __name__ == "__main__":
    main()
