# r93 诊断：verify_iso 唯一暗点 (118.916, 28.441) 在底图 / 区域多边形里的真实归属
import json, os, math
from PIL import Image

ROOT = r'G:\SH_tripmap'
A = os.path.join(ROOT, 'build', 'assets')

atlas_meta = json.load(open(os.path.join(A, 'atlas.json'), encoding='utf-8'))
print('ATLAS_JSON', json.dumps(atlas_meta, ensure_ascii=False))

elev = json.load(open(os.path.join(A, 'elev.json'), encoding='utf-8'))
ext = {k: elev[k] for k in ('lon_left', 'lon_right', 'lat_top', 'lat_bot') if k in elev}
print('ELEV_EXT', ext)

img = Image.open(os.path.join(A, 'atlas_clean.jpg')).convert('RGB')
W, H = img.size
print('ATLAS_SIZE', W, H)

LON0, LON1 = ext['lon_left'], ext['lon_right']
LAT_TOP, LAT_BOT = ext['lat_top'], ext['lat_bot']

def mercY(lat):
    return math.log(math.tan(math.pi / 4 + lat * math.pi / 360))

U0, U1 = (LON0 + 180) / 360, (LON1 + 180) / 360
V0 = 0.5 - mercY(LAT_TOP) / (2 * math.pi)
V1 = 0.5 - mercY(LAT_BOT) / (2 * math.pi)

def px_of(lon, lat):
    u = (lon + 180) / 360
    v = 0.5 - mercY(lat) / (2 * math.pi)
    x = int(round((u - U0) / (U1 - U0) * W))
    y = int(round((v - V0) / (V1 - V0) * H))
    return x, y

def block(lon, lat, r=3):
    x, y = px_of(lon, lat)
    vals = []
    for yy in range(max(0, y - r), min(H, y + r + 1)):
        for xx in range(max(0, x - r), min(W, x + r + 1)):
            vals.append(img.getpixel((xx, yy)))
    lums = sorted((p[0] + p[1] + p[2]) / 3 for p in vals)
    med = lums[len(lums) // 2]
    avg = tuple(sum(p[i] for p in vals) // len(vals) for i in range(3))
    return x, y, med, avg, vals[0], vals[-1]

PTS = [
    ('FAIL  verify_iso 暗点', 118.916015625, 28.44085033841027),
    ('邻点 同经度北', 118.916015625, 28.912580407181565),
    ('丽水市', 119.92, 28.45),
    ('上海', 121.47, 31.23),
    ('台州', 121.3, 28.6),
    ('衢州', 118.87, 28.94),
    ('上饶城区', 117.97, 28.45),
    ('德兴', 117.58, 28.45),
]
for name, lon, lat in PTS:
    x, y, med, avg, first, last = block(lon, lat)
    print(f'ATLAS {name:22s} lon={lon:9.4f} lat={lat:8.4f} px=({x},{y}) medLum={med:6.1f} avgRGB={avg} first={first} last={last}')

# ---- 区域多边形归属 ----
reg = json.load(open(os.path.join(A, 'region.json'), encoding='utf-8'))
print('REGION_KEYS', list(reg.keys()))
units = reg.get('units')
if isinstance(units, list):
    print('UNIT0_TYPE', type(units[0]).__name__, json.dumps(units[0], ensure_ascii=False)[:300])

def in_poly(lon, lat, poly):
    inside = False
    for i, j in zip(range(len(poly)), list(range(len(poly)))[::-1]):
        xi, yi = poly[i]; xj, yj = poly[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
            inside = not inside
    return inside

def owner(lon, lat):
    hits = []
    units_list = units if isinstance(units, list) else []
    for u in units_list:
        name = u.get('name') if isinstance(u, dict) else str(u)
        polys = []
        if isinstance(u, dict):
            polys = u.get('polygons') or []
        for pi, poly in enumerate(polys):
            if not poly:
                continue
            xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
            if not (min(xs) - 0.3 <= lon <= max(xs) + 0.3 and min(ys) - 0.3 <= lat <= max(ys) + 0.3):
                continue
            if in_poly(lon, lat, poly):
                hits.append((name, pi, round(min(xs), 3), round(max(xs), 3), round(min(ys), 3), round(max(ys), 3)))
    return hits

for name, lon, lat in [('FAIL 暗点', 118.916015625, 28.44085033841027), ('丽水市', 119.92, 28.45)]:
    print('OWNER', name, lon, lat, owner(lon, lat))
