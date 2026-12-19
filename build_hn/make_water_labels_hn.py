"""河南水系名称：读取 cache/mvt 的 flat 瓦片中的 water_name / waterway / water 层 + 手工地标水系。

输出 build_hn/assets/water_labels.json：
  {"source": "...", "items": [[kind, lon, lat, name, rank], ...]}   kind: 0 湖 / 1 河；rank: 0 地标 / 1 / 2
"""
import json
import math
import os
import sys
from collections import Counter

B = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(B), "regions", "henan", "assets")
CACHE_MVT = os.path.join(B, "cache", "mvt")
sys.path.insert(0, B)
import mvt  # noqa: E402

# 手工 rank0 地标水系（WGS84 近似坐标，只用于标注锚点）
LANDMARKS = [
    [1, 112.38, 34.92, "黄河", 0],
    [1, 114.30, 32.42, "淮河", 0],
    [0, 111.55, 32.72, "丹江口水库", 0],
    [0, 114.01, 32.08, "南湾湖", 0],
    [0, 112.35, 34.93, "小浪底水库", 1],
    [0, 114.22, 33.02, "宿鸭湖", 1],
    [0, 113.20, 33.70, "白龟湖", 1],
    [1, 113.35, 33.58, "沙河", 1],
    [1, 113.85, 33.95, "颍河", 1],
    [1, 112.15, 34.55, "洛河", 1],
    [1, 112.45, 34.35, "伊河", 1],
    [1, 114.35, 35.50, "卫河", 1],
    [1, 114.15, 35.75, "淇河", 1],
    [1, 114.25, 34.40, "贾鲁河", 1],
    [1, 112.75, 32.75, "唐河", 1],
    [1, 112.45, 32.95, "白河", 1],
]

LAKE_CLASS = {"lake", "reservoir", "pond", "basin", "lake;pond", "reservoir;pond"}
SKIP_NAMES = {"海", "河", "湖", "水库", "干涸"}


def tile_to_lonlat(z, x, y, px, py, ext):
    return mvt.tile_xy_to_lonlat(z, x, y, px, py, ext)


def main():
    atlas = json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))
    z = atlas["z"]
    bb = atlas["bbox"]
    lon0, lat0, lon1, lat1 = bb["lon_min"], bb["lat_min"], bb["lon_max"], bb["lat_max"]
    tiles = []
    for x in range(atlas["x_min"], atlas["x_max"] + 1):
        for y in range(atlas["y_min"], atlas["y_max"] + 1):
            p = os.path.join(CACHE_MVT, f"{z}_{x}_{y}.pbf")
            if os.path.exists(p) and os.path.getsize(p) > 0:
                tiles.append((x, y, p))
    print(f"[water] tiles={len(tiles)}", flush=True)

    cand = {}
    for x, y, p in tiles:
        with open(p, "rb") as f:
            lay = mvt.decode_tile(f.read())
        for layer_name, kind_default in (("water_name", 0), ("water", 0), ("waterway", 1)):
            ly = lay.get(layer_name)
            if not ly:
                continue
            ext = ly["extent"]
            for ft in ly["features"]:
                tags = ft["tags"]
                name = tags.get("name:zh") or tags.get("name")
                if not name or len(name) < 2 or len(name) > 8 or name in SKIP_NAMES:
                    continue
                parts = ft.get("parts") or []
                if not parts:
                    continue
                # 取最长 part 的中间点作为锚点
                part = max(parts, key=len)
                if not part:
                    continue
                px, py = part[len(part) // 2]
                lon, lat = tile_to_lonlat(z, x, y, px, py, ext)
                if not (lon0 <= lon <= lon1 and lat0 <= lat <= lat1):
                    continue
                cls = tags.get("class", "")
                if layer_name == "waterway":
                    kind = 1
                elif layer_name == "water":
                    kind = 0
                else:
                    kind = 0 if cls in LAKE_CLASS else 1
                # 过滤明显不是水系的（如带编号的道路/建筑名）
                if layer_name == "water_name" and cls and cls not in LAKE_CLASS and cls not in ("river", "stream", "canal", "lake", "reservoir"):
                    continue
                key = name
                rank = 2
                if kind == 0 and cls in ("lake", "reservoir"):
                    rank = 1
                elif kind == 1 and cls in ("river", "canal"):
                    rank = 1
                old = cand.get(key)
                if old is None or rank < old[4]:
                    cand[key] = [kind, round(lon, 5), round(lat, 5), name, rank]
        # end layers
    items = [list(v) for v in cand.values()]
    # 手工地标覆盖同名
    seen = {it[3] for it in LANDMARKS}
    items = [it for it in items if it[3] not in seen]
    # 排序：rank 0,1,2；同 rank 按名称，截断
    items.sort(key=lambda r: (r[4], r[3]))
    items = LANDMARKS + items[:150]
    out = {
        "source": "手工地标水系 + OpenFreeMap z10 MVT water_name/water/waterway（© OpenStreetMap contributors，ODbL）",
        "items": items,
    }
    path = os.path.join(A, "water_labels.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    cnt = Counter(r[4] for r in items)
    print(f"[water] saved {path} items={len(items)} ranks={dict(cnt)}", flush=True)
    print("WATER_DONE", flush=True)


if __name__ == "__main__":
    main()
