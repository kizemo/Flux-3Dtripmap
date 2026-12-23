"""生成全国版地名图层 regions/cn/assets/places.json（省 / 市 / 县 / 镇四级）。

背景：N0-N24 全国版一直没有 places.json，导致控制面板「地名 关/省/市/县/镇」
切换到省级区域时无市/县/镇名称可显示（渲染逻辑 drawPlaces 早已就绪，仅缺数据）。

数据来源：
  - 省 / 市 / 县：阿里云 DataV GeoAtlas（areas_v3/bound/<adcode>_full.json）各级 center
  - 镇：OpenFreeMap 矢量瓦片（OpenMapTiles place 层 place=town，z8，name:zh）

输出格式与旧单省版一致：{"meta": {...}, "items": [[lv, lon, lat, name, rank], ...]}
  lv: 1 省 / 2 市 / 3 县(区) / 4 镇(街道、乡)

缓存：build_cn/cache/admin/<adcode>_full.json、build_cn/cache/places_mvt/<z>_<x>_<y>.pbf
用法：py -3 -X utf8 build_cn/make_cn_places.py
"""
import json
import math
import os
import sys
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(ROOT, "regions", "cn", "assets")
CACHE_ADM = os.path.join(B, "cache", "admin")
CACHE_MVT = os.path.join(B, "cache", "places_mvt")
DATAV = "https://geo.datav.aliyun.com/areas_v3/bound/%s_full.json"
TILEJSON = "https://tiles.openfreemap.org/planet"
UA = {"User-Agent": "CN_tripmap-places/1.0"}
TOWN_Z = 8
# 直辖市 + 港澳特别行政区：自身即省级，下级直接是区/县（无地级市一层），归 lv3
DIRECT_COUNTY = {"110000", "120000", "310000", "500000", "810000", "820000"}

sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402


def log(*a):
    print(*a, flush=True)


def http_get(url, timeout=45, tries=3):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.8 * (k + 1))
    raise last


def datav(adcode):
    p = os.path.join(CACHE_ADM, "%s_full.json" % adcode)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    try:
        raw = http_get(DATAV % adcode)
    except Exception:  # noqa: BLE001
        return None
    os.makedirs(CACHE_ADM, exist_ok=True)
    with open(p, "wb") as f:
        f.write(raw)
    return json.loads(raw.decode("utf-8"))


def center_of(feat):
    pr = feat.get("properties", {})
    c = pr.get("center") or pr.get("centroid")
    return (float(c[0]), float(c[1])) if c else None


def zxy(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def tile_template():
    return json.loads(http_get(TILEJSON))["tiles"][0]


def get_tile(tpl, z, x, y):
    p = os.path.join(CACHE_MVT, "%d_%d_%d.pbf" % (z, x, y))
    if os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, "rb") as f:
            return f.read()
    raw = http_get(tpl.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y)))
    os.makedirs(CACHE_MVT, exist_ok=True)
    with open(p, "wb") as f:
        f.write(raw)
    return raw


def build_admin():
    """DataV 抓省(lv1) / 市(lv2) / 县(lv3)，返回 items。"""
    items = []
    prov = datav("100000")
    if not prov:
        raise RuntimeError("DataV 100000_full 无法获取")
    provinces = []
    for f in prov["features"]:
        pr = f["properties"]
        code = str(pr.get("adcode"))
        name = pr.get("name")
        c = center_of(f)
        if not code or not name or not c:
            continue
        provinces.append((code, name))
        items.append([1, round(c[0], 4), round(c[1], 4), name, 0])
    log("  lv1 省 %d" % len(provinces))

    # 省级下辖：直辖市 / 港澳下级为区县(lv3)，其余为地级市(lv2)
    city_tasks = []
    for code, name in provinces:
        sub = datav(code)
        if not sub:
            log("  !! 省级下辖缺失", code, name)
            continue
        for cf in sub["features"]:
            cpr = cf["properties"]
            cc = center_of(cf)
            cname = cpr.get("name")
            ccode = str(cpr.get("adcode"))
            if not cc or not cname:
                continue
            if code in DIRECT_COUNTY:
                items.append([3, round(cc[0], 4), round(cc[1], 4), cname, 0])
            else:
                items.append([2, round(cc[0], 4), round(cc[1], 4), cname, 0])
                if ccode:
                    city_tasks.append((ccode, cname))
    log("  + lv2 市 / 直辖市区，共 %d；待取地级下辖 %d" % (len(items), len(city_tasks)))

    def city_worker(task):
        ccode, cname = task
        sub = datav(ccode)
        out = []
        if sub:
            for kf in sub["features"]:
                kc = center_of(kf)
                kname = kf["properties"].get("name")
                if kc and kname:
                    out.append([3, round(kc[0], 4), round(kc[1], 4), kname, 0])
        return out

    with ThreadPoolExecutor(max_workers=12) as ex:
        for res in ex.map(city_worker, city_tasks):
            items.extend(res)
    log("  合计省/市/县 %d 条" % len(items))
    return items


def build_towns():
    """OpenFreeMap z8 瓦片 place=town，覆盖全国省级 bbox 并集，返回 lv4 items。
    台湾 DataV 无下级（710000_full 404），额外从同一批瓦片的 place=city 补 lv2 市。"""
    adm = json.load(open(os.path.join(A, "admin_region.json"), encoding="utf-8"))
    tiles = set()
    for u in adm["units"]:
        bb = u.get("bbox")
        if not bb:
            continue
        x0, y0 = zxy(bb[0], bb[3], TOWN_Z)
        x1, y1 = zxy(bb[2], bb[1], TOWN_Z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                tiles.add((x, y))
    log("  镇级瓦片 z%d 共 %d 块" % (TOWN_Z, len(tiles)))
    tpl = tile_template()
    items = []
    done = [0]
    t0 = time.time()

    def worker(tile):
        x, y = tile
        try:
            lay = mvt.decode_tile(get_tile(tpl, TOWN_Z, x, y))
        except Exception as e:  # noqa: BLE001
            return []
        pl = lay.get("place")
        if not pl:
            return []
        ext = pl["extent"]
        out = []
        for f in pl["features"]:
            t = f["tags"]
            cl = t.get("class")
            # 台湾范围（120..122.5, 21.8..25.4）的 city 提为 lv2，补足 DataV 缺失的台湾市县
            is_tw_city = False
            if cl == "city" and not f["parts"]:
                continue
            if cl == "city":
                tmp_lon, tmp_lat = mvt.tile_xy_to_lonlat(TOWN_Z, x, y, f["parts"][0][0][0], f["parts"][0][0][1], ext)
                is_tw_city = 120.0 <= tmp_lon <= 122.5 and 21.8 <= tmp_lat <= 25.4
            if cl != "town" and not is_tw_city:
                continue
            name = t.get("name:zh") or t.get("name")
            if not name:
                continue
            px, py = f["parts"][0][0]
            lon, lat = mvt.tile_xy_to_lonlat(TOWN_Z, x, y, px, py, ext)
            out.append([2 if is_tw_city else 4, round(lon, 4), round(lat, 4), name, int(t.get("rank") or 20)])
        return out

    with ThreadPoolExecutor(max_workers=12) as ex:
        for res in ex.map(worker, sorted(tiles)):
            items.extend(res)
            done[0] += 1
            if done[0] % 300 == 0:
                log("    瓦片 %d/%d  %.0fs  镇候选 %d" % (done[0], len(tiles), time.time() - t0, len(items)))
    log("  镇级候选 %d" % len(items))
    return items


def main():
    t0 = time.time()
    log("=== 生成全国地名清单 places.json ===")
    items = build_admin()
    items.extend(build_towns())
    # 去重：同级别 + 同名 + 约 0.01° 内视为同一地点；高级别优先（排序键 lv 升序）
    items.sort(key=lambda r: (r[0], r[4], r[3]))
    seen, uniq = set(), []
    for it in items:
        key = (it[0], it[3], round(it[1], 2), round(it[2], 2))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)
    cnt = Counter(i[0] for i in uniq)
    out = {"meta": {
        "source": "省/市/县：阿里云 DataV GeoAtlas；镇：OpenFreeMap 矢量瓦片 place=town (z%d)" % TOWN_Z,
        "levels": ["省", "市", "县", "镇"],
        "scope": "全国 34 省级行政区",
    }, "items": uniq}
    dst = os.path.join(A, "places.json")
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    log("完成：%s  %.2f MB  共 %d 条  省 %d / 市 %d / 县 %d / 镇 %d  %.1fs" % (
        dst, os.path.getsize(dst) / 1e6, len(uniq),
        cnt[1], cnt[2], cnt[3], cnt[4], time.time() - t0))


if __name__ == "__main__":
    main()
