# r93 默认视角取景的解析计算（无浏览器依赖）
# 输入：盘上 data/spots.json + build/assets/elev.json + r93 首轮探针实测标定点
# 输出：build\_r93_fit_calc.txt（候选中心 → 使全部景点入画所需的最小 dist）
import json, math

ROOT = r'G:\SH_tripmap'
spots = json.load(open(ROOT + r'\data\spots.json', encoding='utf-8'))['spots']
elev = json.load(open(ROOT + r'\build\assets\elev.json', encoding='utf-8'))

R_EARTH, EARTH_CIRC = 6371.0, 40030.173
def mercY(lat): return math.log(math.tan(math.pi/4 + math.radians(lat)/2))
MW = (elev['lon_right'] - elev['lon_left']) / 360 * EARTH_CIRC
MH = (mercY(elev['lat_top']) - mercY(elev['lat_bot'])) * R_EARTH
U0, U1 = (elev['lon_left']+180)/360, (elev['lon_right']+180)/360
V0, V1 = 0.5 - mercY(elev['lat_top'])/(2*math.pi), 0.5 - mercY(elev['lat_bot'])/(2*math.pi)
def WX(lon):
    u = (lon+180)/360
    return ((u-U0)/(U1-U0)-0.5)*MW
def WY(lat):
    v = 0.5 - mercY(lat)/(2*math.pi)
    return (0.5-(v-V0)/(V1-V0))*MH

# ---- 标定：首轮探针实测（dist=1200, bearing=-0.35, pitch=π/2, 视口 1600x950, 中心 lon/lat 见 cam）----
CAM_LON, CAM_LAT, CAL_DIST, W, H = 119.53125, 30.6728, 1200.0, 1600.0, 950.0
CAL = [  # (lon, lat, sx, sy)
    (119.23000, 34.54000, 768.0, -18.0),   # 连云港花果山
    (119.00417, 27.65638, 742.0, 853.0),   # 丽水庆元巾子峰
    (117.00109, 31.71415, 528.0, 344.0),   # 紫蓬山
]
# 最小二乘拟合 sx = cx + a*dx + b*dy ; sy = cy + c*dx + d*dy（dx,dy 为世界坐标偏移 km）
A, b = [], []
for lon, lat, sx, sy in CAL:
    dx, dy = WX(lon)-WX(CAM_LON), WY(lat)-WY(CAM_LAT)
    A.append([1, dx, dy, 0, 0, 0]); b.append(sx - W/2)
    A.append([0, 0, 0, 1, dx, dy]); b.append(sy - H/2)
# 解正规方程 (AᵀA)x = Aᵀb（高斯消元）
def solve(A, b):
    n = len(A[0]); M = [[0.0]*(n+1) for _ in range(n)]
    for i in range(n):
        for j in range(n): M[i][j] = sum(r[i]*r[j] for r in A)
        M[i][n] = sum(r[i]*bb for r, bb in zip(A, b))
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12: raise ValueError('singular')
        M[c], M[piv] = M[piv], M[c]
        for r in range(n):
            if r == c: continue
            f = M[r][c]/M[c][c]
            for k in range(c, n+1): M[r][k] -= f*M[c][k]
    return [M[i][n]/M[i][i] for i in range(n)]
k0, a_, b_, k1, c_, d_ = solve(A, b)
L = []
L.append('标定拟合（dist=1200, bearing=-0.35, pitch=π/2）：')
L.append('  常数项 sx0=%.3f sy0=%.3f（应为 0）' % (k0, k1))
L.append('  sx = 800 + %.6f*dx + %.6f*dy' % (a_, b_))
L.append('  sy = 475 + %.6f*dx + %.6f*dy' % (c_, d_))
for lon, lat, sx, sy in CAL:
    dx, dy = WX(lon)-WX(CAM_LON), WY(lat)-WY(CAM_LAT)
    px, py = W/2 + a_*dx + b_*dy, H/2 + c_*dx + d_*dy
    L.append('  残差 %s: 实测(%.0f,%.0f) 拟合(%.1f,%.1f) 误差(%.1f,%.1f)' % (
        round(lon, 4), sx, sy, px, py, px-sx, py-sy))

def need_dist(lon_c, lat_c, margin=24.0):
    wx, wy = WX(lon_c), WY(lon_c) if False else WY(lat_c)
    mx = my = 0.0
    for s in spots:
        dx, dy = WX(s['lon'])-wx, WY(s['lat'])-wy
        ox = a_*dx + b_*dy
        oy = c_*dx + d_*dy
        mx = max(mx, abs(ox)); my = max(my, abs(oy))
    # 屏幕偏移随 1/dist 缩放
    kx = mx / (W/2 - margin); ky = my / (H/2 - margin)
    return CAL_DIST * max(kx, ky), mx, my

# 内容中心
lats = [s['lat'] for s in spots]; lons = [s['lon'] for s in spots]
content_lat = (min(lats)+max(lats))/2; content_lon = (min(lons)+max(lons))/2
pano_lat = (elev['lat_top']+elev['lat_bot'])/2 - 0.6
pano_lon = (elev['lon_left']+elev['lon_right'])/2
L.append('')
L.append('候选中心（margin=24px）:')
cands = [(pano_lon, pano_lat, '全景取景中心(panoramaView)'),
         (pano_lon, content_lat, '经度取全景中心 + 纬度取内容中心'),
         (content_lon, content_lat, '内容包围盒中心'),
         (pano_lon, 31.00, '全景经度 + lat=31.00')]
best = None
for lon_c, lat_c, tag in cands:
    d, mx, my = need_dist(lon_c, lat_c)
    L.append('  %-38s lon=%.5f lat=%.5f → 需 dist ≥ %.0f km（半宽需求 %.0f km / 半高需求 %.0f km）' % (tag, lon_c, lat_c, d, mx, my))
    if best is None or d < best[0]: best = (d, lon_c, lat_c, tag)
L.append('')
L.append('推荐（最小 dist）：lon=%.5f lat=%.5f dist=%.0f  [%s]' % (best[1], best[2], best[0], best[3]))
# 推荐 dist 再向上取整到 50 km 的倍数，留余量
rec = math.ceil(best[0]/50)*50
L.append('推荐 dist（向上取整到 50 km 整数倍）= %d km' % rec)
open(ROOT + r'\build\_r93_fit_calc.txt', 'w', encoding='utf-8').write('\n'.join(L))
print('\n'.join(L))
