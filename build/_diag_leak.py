# 离线复刻 verify_iso 第 5 条判据「mask == 并集 ∪ 界内飞地（无泄漏）」
# 目的：定位 leak 点地理位置，判断是否落在本轮测地生长新增的海域上。
# 两种纵向朝向都算，取泄漏更少（更可信）的那个。
import json, math, collections
import numpy as np
from PIL import Image, ImageDraw

ROOT = r'G:\SH_tripmap'
region = json.load(open(ROOT + r'\build\assets\region.json', encoding='utf-8'))
elev = json.load(open(ROOT + r'\build\assets\elev.json', encoding='utf-8'))
LON0, LON1 = elev['lon_left'], elev['lon_right']
LAT_TOP, LAT_BOT = elev['lat_top'], elev['lat_bot']

def mercY(lat):
    return math.log(math.tan(math.pi / 4 + lat * math.pi / 360))
V0 = 0.5 - mercY(LAT_TOP) / (2 * math.pi)
V1 = 0.5 - mercY(LAT_BOT) / (2 * math.pi)

def uv(lon, lat):
    return ((lon - LON0) / (LON1 - LON0), (0.5 - mercY(lat) / (2 * math.pi) - V0) / (V1 - V0))

def latFromV(v):
    m = (0.5 - (V0 + (V1 - V0) * v)) * 2 * math.pi
    return (2 * math.atan(math.exp(m)) - math.pi / 2) * 180 / math.pi

RINGS = [p for u in region['units'] for p in u['polygons']]
FX, FY = 660, 510
img = Image.new('L', (FX, FY), 0)
d = ImageDraw.Draw(img)
for poly in RINGS:
    pts = [(uv(p[0], p[1])[0] * FX, uv(p[0], p[1])[1] * FY) for p in poly]
    d.polygon(pts, fill=255)
fine = (np.asarray(img) > 127).astype(np.uint8)

reach = np.zeros((FY, FX), np.uint8)
stack = []
for ix in range(FX):
    stack.append((0, ix)); stack.append((FY - 1, ix))
for iy in range(FY):
    stack.append((iy, 0)); stack.append((iy, FX - 1))
while stack:
    y, x = stack.pop()
    if reach[y, x] or fine[y, x]:
        continue
    reach[y, x] = 1
    if x > 0: stack.append((y, x - 1))
    if x < FX - 1: stack.append((y, x + 1))
    if y > 0: stack.append((y - 1, x))
    if y < FY - 1: stack.append((y + 1, x))

mask = np.asarray(Image.open(ROOT + r'\build\assets\mask.png').convert('L'))
MW, MH = mask.shape[1], mask.shape[0]
sea = np.asarray(Image.open(ROOT + r'\build\assets\sea.png').convert('RGB'))
SW, SH = sea.shape[1], sea.shape[0]

def scan(flip):
    out = []
    for iy in range(FY):
        v = (iy + 0.5) / FY
        lat = latFromV(v)
        r = min(MH - 1, int(v * MH))
        if flip:
            r = MH - 1 - r
        for ix in range(FX):
            if fine[iy, ix] or not reach[iy, ix]:
                continue
            u = (ix + 0.5) / FX
            if mask[r, min(MW - 1, int(u * MW))] >= 128:
                continue
            s = sea[min(SH - 1, int(v * SH)), min(SW - 1, int(u * SW)), 0]
            out.append((round(LON0 + (LON1 - LON0) * u, 3), round(lat, 3), int(s)))
    return out

for flip in (False, True):
    lk = scan(flip)
    water = [x for x in lk if x[2] > 127]
    print('=== flip =', flip, ' leak cells =', len(lk), ' water =', len(water), ' land =', len(lk) - len(water))
    print('   lat bands:', collections.Counter(round(x[1], 1) for x in lk).most_common(8))
    for x in lk[:25]:
        print('   LEAK', x)
