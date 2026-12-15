"""验证永嘉县、乐清市是否已并入 5 小时范围（region.json 的 units 并集），并给出若干对照点。"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = json.load(open(os.path.join(ROOT, "build", "assets", "region.json"), encoding="utf-8"))
units = REG["units"]
print("units:", len(units), "| rings:", sum(len(u.get("polygons") or []) for u in units))
print("unit keys:", sorted(units[0].keys()))
print("meta keys:", sorted((REG.get("meta") or {}).keys()))
print("extraCounties:", json.dumps((REG.get("meta") or {}).get("extraCounties"), ensure_ascii=False))


def rings_of(u):
    out = []
    for poly in (u.get("polygons") or []):
        # 兼容 [ [lon,lat], ... ] 与 [ [ [lon,lat], ... ] ] 两种嵌套
        r = poly
        while r and not isinstance(r[0], (int, float)) and r and isinstance(r[0], list) and r[0] and isinstance(r[0][0], list):
            r = r[0]
        if r and isinstance(r[0], (int, float)):
            r = [r]
        out.append(r)
    return out


def in_ring(pt, ring):
    x, y = pt
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xi:
                inside = not inside
    return inside


def in_region(lon, lat):
    hit = []
    for u in units:
        for ri, ring in enumerate(rings_of(u)):
            if in_ring((lon, lat), ring):
                hit.append(u.get("name") or u.get("code") or "?")
                break
    return hit


CASES = [
    ("永嘉县城(上塘)", 120.688, 28.152, True),
    ("永嘉县楠溪江", 120.700, 28.300, True),
    ("乐清市区", 120.962, 28.118, True),
    ("乐清雁荡山", 121.070, 28.370, True),
    ("对照:温州市区(不在额外名单)", 120.699, 28.000, None),
    ("对照:上海市区", 121.474, 31.230, True),
    ("对照:杭州西湖", 120.150, 30.245, True),
    ("对照:范围外(118,27.5)", 118.000, 27.500, False),
]
for name, lon, lat, expect in CASES:
    hit = in_region(lon, lat)
    ok = "" if expect is None else ("OK" if bool(hit) == expect else "!! 不符预期")
    print(f"{name:28s} {lon:.3f},{lat:.3f} -> {'范围内' if hit else '范围外'} {hit[:3]} {ok}")
