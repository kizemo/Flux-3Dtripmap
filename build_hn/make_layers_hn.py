"""河南版图层资产：复用 make_layers.py 的瓦片抓取/路网编码，只替换 UA 与地名来源。

- roads.json : OpenFreeMap MVT z10 transportation 层（与上海同管线）
- places.json: 省(100000_full 中与图幅相交的省中心) + 河南 18 地市/县区(410000_full 及 18 个市 _full)
                + MVT place=town 镇级；避免原版对每个邻省全部区县发上百次请求。
"""
import os
import sys

B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, B)
import make_layers as L  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402

L.UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"}


def fetch_all(tpl, z, xs, ys):
    jobs = [(x, y) for x in xs for y in ys]
    out = {}
    t0 = L.time.time()
    with ThreadPoolExecutor(max_workers=14) as ex:
        futs = {ex.submit(L.get_tile, tpl, z, x, y): (x, y) for x, y in jobs}
        for i, (fu, key) in enumerate(futs.items()):
            try:
                out[key] = fu.result()
            except Exception as e:  # noqa: BLE001
                L.log("  !! 瓦片失败", key, e)
            if (i + 1) % 100 == 0:
                L.log("  瓦片 %d/%d  %.0fs" % (i + 1, len(jobs), L.time.time() - t0))
    return out


def build_places(bbox, towns):
    lon0, lat0, lon1, lat1 = bbox
    items = []
    ncity = ncounty = 0
    # 省级：全国省界里与图幅相交的省（河南 + 邻省），仅取省中心
    try:
        prov = L.datav("100000")
    except Exception as e:  # noqa: BLE001
        L.log("  !! 全国省界取失败", e)
        prov = {"features": []}
    for f in prov["features"]:
        pr = f["properties"]
        gb = L.geom_bbox(f)
        if not gb or gb[2] < lon0 or gb[0] > lon1 or gb[3] < lat0 or gb[1] > lat1:
            continue
        c = L.center_of(f)
        if c:
            items.append([1, round(c[0], 4), round(c[1], 4), pr["name"], 0])
    # 河南 18 地市 + 县区（直接用已缓存的 410000_full.json）
    sub = L.datav("410000")
    for cf in sub["features"]:
        cpr = cf["properties"]
        cc = L.center_of(cf)
        if not cc or not (lon0 <= cc[0] <= lon1 and lat0 <= cc[1] <= lat1):
            continue
        items.append([2, round(cc[0], 4), round(cc[1], 4), cpr["name"], 0])
        ncity += 1
        ad = str(cpr.get("adcode"))
        try:
            csub = L.datav(ad)
        except Exception as e:  # noqa: BLE001
            L.log("  !! 地级下辖取失败", ad, e)
            continue
        for kf in csub["features"]:
            kc = L.center_of(kf)
            if kc and lon0 <= kc[0] <= lon1 and lat0 <= kc[1] <= lat1:
                items.append([3, round(kc[0], 4), round(kc[1], 4), kf["properties"]["name"], 0])
                ncounty += 1
    items.extend(towns)
    seen, uniq = set(), []
    for it in sorted(items, key=lambda r: (r[0], r[4], r[3])):
        key = (it[0], it[3], round(it[1], 2), round(it[2], 2))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)
    L.log("  地名：省 %d / 市 %d / 县 %d / 镇 %d（去重后 %d）" % (
        sum(1 for i in uniq if i[0] == 1), sum(1 for i in uniq if i[0] == 2),
        sum(1 for i in uniq if i[0] == 3), sum(1 for i in uniq if i[0] == 4), len(uniq)))
    return {"meta": {"source": "省/市/县：阿里云 DataV GeoAtlas；镇：OpenFreeMap 矢量瓦片 place=town",
                     "levels": ["省", "市", "县", "镇"]}, "items": uniq}


def main():
    # 兼容外部脚本可能指定的 argv；调用 L.main 时用 L 模块的全局函数
    L.build_places = build_places
    L.fetch_all = fetch_all
    if "--offline" in sys.argv:
        # 离线重建 places 时 build_places 走 datav 缓存；河南资产已缓存 410000_full.json
        pass
    L.main()


if __name__ == "__main__":
    main()
