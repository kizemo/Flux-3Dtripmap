"""N0 全国统一地图资产生成：regions/cn/{region.json,views.json,assets/*}

用法：
    python build_cn/make_cn_assets.py admin     # DataV 全国省级边界 -> admin_region.json
    python build_cn/make_cn_assets.py elev      # terrarium z6 -> elev.json（scale=32）
    python build_cn/make_cn_assets.py sat       # Esri World Imagery z6 -> atlas_sat.jpg
    python build_cn/make_cn_assets.py clean     # OpenFreeMap MVT z6 -> atlas_clean.jpg
    python build_cn/make_cn_assets.py views     # catalog + admin + elev -> views.json / region.json
    python build_cn/make_cn_assets.py all

范围口径：BBOX 取 tile 对齐后的 elev 边界（与 atlas 严格同域，app 以 ELEV 边界做 UV 映射）。
"""
import base64
import io
import json
import math
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(ROOT, "regions", "cn", "assets")
CACHE = os.path.join(B, "cache")
sys.path.insert(0, os.path.join(ROOT, "build"))
import mvt  # noqa: E402

UA = {"User-Agent": "CN-trip-map/1.0 (personal 3D travel map build)"}
DATAV = "https://geo.datav.aliyun.com/areas_v3/bound/%s.json"
TILEJSON = "https://tiles.openfreemap.org/planet"
TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
SAT_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"

Z = 6
BBOX = {"lon_min": 73.0, "lon_max": 134.99, "lat_min": 0.5, "lat_max": 54.0}   # N22：南延到赤道（含南海诸岛 / 九段线）；lat_min=0.5 取整到 z6 行 31，tile 边界 lat_bot=0°
TOL_DEG = 0.012
GRID_W = 720
ELEV_SCALE = 32.0
ASPECT = 1600.0 / 950.0
TOP_PITCH = math.pi / 2
# N23：全国总览按「UI 可见区」而非整块画布取景：左侧景点栏 326px + 图层栏 280px、
# 顶栏 56px、底部导览条 64px。全国陆地边界必须完整落在这块可视矩形内。
VIEW_W, VIEW_H = 1600.0, 950.0
UI_PAD_L, UI_PAD_R, UI_PAD_T, UI_PAD_B = 330.0, 16.0, 56.0, 64.0
# 海南 / 南海诸岛等南端岛礁由右下角插图承载，主图 fit 只取 lat≥17.5° 的大陆 + 海南 + 台湾本体。
ALL_LAND_MIN_LAT = 17.5
# 纵向二次平衡：bbox 的墨卡托中点投影后略偏下，按实测把视点北移该角度（0.7312°≈47 km）。
ALL_LAT_ADJ = -0.7312
# N24：面积较小的区域（港澳台、北京、天津、上海市）在全景 / 切换时按 UI 可见区
# x[330,1584] × y[56,886] 完整拟合，取消 120 km 下限，使区域居中且尽量放大。
SMALL_VIEW_CODES = {"xianggang", "aomen", "taiwan", "beijing", "tianjin", "shanghai"}
SMALL_DIST_MIN = 26.0
SMALL_MARGIN = 1.09
# 视图名称 → 全拼（小写，无空格），用于左上角下拉按拼音首字母排序；
# all 全国置顶，其余按 py 升序（等价于拼音字典序，同首字母内亦可稳定排序）。
VIEW_PINYIN = {
    "全国": "quanguo", "上海周边": "shanghaizhoubian", "上海": "shanghai",
    "江苏": "jiangsu", "浙江": "zhejiang", "安徽": "anhui", "福建": "fujian",
    "江西": "jiangxi", "山东": "shandong", "台湾": "taiwan", "河南": "henan",
    "湖北": "hubei", "湖南": "hunan", "广东": "guangdong", "广西": "guangxi",
    "海南": "hainan", "香港": "xianggang", "澳门": "aomen", "北京": "beijing",
    "天津": "tianjin", "河北": "hebei", "山西": "shanxi", "内蒙古": "neimenggu",
    "辽宁": "liaoning", "吉林": "jilin", "黑龙江": "heilongjiang", "陕西": "shaanxi",
    "甘肃": "gansu", "青海": "qinghai", "宁夏": "ningxia", "新疆": "xinjiang",
    "重庆": "chongqing", "四川": "sichuan", "贵州": "guizhou", "云南": "yunnan",
    "西藏": "xizang",
}


def log(*a):
    print(*a, flush=True)


def http_get(url, timeout=60, tries=3):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.0 * (k + 1))
    raise last


# ---------------------------------------------------------------- 瓦片口径
def deg2tile(lat, lon, z=Z):
    n = 2 ** z
    xt = int((lon + 180.0) / 360.0 * n)
    lat_r = math.radians(lat)
    yt = int((1.0 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return xt, yt


def tile_range():
    x0, y0 = deg2tile(BBOX["lat_max"], BBOX["lon_min"])
    x1, y1 = deg2tile(BBOX["lat_min"], BBOX["lon_max"])
    return x0, x1, y0, y1


def tile_bounds():
    x0, x1, y0, y1 = tile_range()
    n = 2 ** Z
    lon_left = x0 / n * 360 - 180
    lon_right = (x1 + 1) / n * 360 - 180
    lat_top = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y0 / n))))
    lat_bot = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y1 + 1) / n))))
    return {"lon_left": lon_left, "lon_right": lon_right, "lat_top": lat_top, "lat_bot": lat_bot,
            "z": Z, "x_min": x0, "x_max": x1, "y_min": y0, "y_max": y1,
            "cols": x1 - x0 + 1, "rows": y1 - y0 + 1}


# ---------------------------------------------------------------- 行政区边界
def simplify_ring(pts, tol):
    n = len(pts)
    if n < 4:
        return pts
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    t2 = tol * tol
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            if L2 < 1e-18:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
                qx, qy = ax + t * dx, ay + t * dy
                d2 = (px - qx) ** 2 + (py - qy) ** 2
            if d2 > best:
                best, bi = d2, i
        if best > t2:
            keep[bi] = True
            stack.append((a, bi))
            stack.append((bi, b))
    out = [pts[i] for i in range(n) if keep[i]]
    return out


def ring_area_deg(pts):
    s = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def geom_rings(geom):
    """只取外环（holes 不剪，遮罩运行时用 fillEnclosedHoles 统一处理）。"""
    rings = []
    if not geom:
        return rings
    t = geom.get("type")
    c = geom.get("coordinates") or []
    if t == "Polygon":
        if c:
            rings.append(c[0])
    elif t == "MultiPolygon":
        for poly in c:
            if poly:
                rings.append(poly[0])
    return rings


def build_unit(feat, tol=TOL_DEG, min_area=1e-4):
    props = feat.get("properties") or {}
    polys = []
    xs, ys = [], []
    for ring in geom_rings(feat.get("geometry")):
        if len(ring) < 4:
            continue
        if abs(ring_area_deg(ring)) < min_area:
            continue
        s = simplify_ring(ring, tol)
        if len(s) >= 4:
            s = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in s]
            polys.append(s)
            for p in s:
                xs.append(p[0]); ys.append(p[1])
    if not polys:
        return None
    return {
        "name": props.get("name") or "",
        "adcode": props.get("adcode"),
        "center": props.get("centroid") or props.get("center") or [round((min(xs) + max(xs)) / 2, 4), round((min(ys) + max(ys)) / 2, 4)],
        "bbox": [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)],
        "polygons": polys,
    }


def gen_admin():
    os.makedirs(ASSETS, exist_ok=True)
    os.makedirs(os.path.join(CACHE, "admin"), exist_ok=True)
    raw = http_get(DATAV % "100000_full", timeout=90)
    with open(os.path.join(CACHE, "admin", "100000_full.json"), "wb") as f:
        f.write(raw)
    fc = json.loads(raw)
    units = []
    for feat in fc["features"]:
        nm = (feat.get("properties") or {}).get("name") or ""
        if not nm:
            continue  # 九段线（100000_JD）等无名字段不计入遮罩单元
        u = build_unit(feat)
        if u:
            units.append(u)
    # 上海周边预设需要上饶市（5 小时圈覆盖三清山 / 婺源片区），补一个地级单元
    try:
        raw = http_get(DATAV % "361100", timeout=60)
        with open(os.path.join(CACHE, "admin", "361100.json"), "wb") as f:
            f.write(raw)
        gj = json.loads(raw)
        feat = gj["features"][0] if gj.get("type") == "FeatureCollection" else gj
        u = build_unit(feat, min_area=1e-4)
        if u:
            u["parent"] = 360000
            u["note"] = "上海周边 5 小时圈覆盖的上饶片区"
            units.append(u)
    except Exception as e:  # noqa: BLE001
        log("!! 上饶市补充失败:", e)
    # N22：港澳台换用详细外轮廓（香港/澳门 DataV 区级边界 union；台湾 tw_detail 海岸线提取）
    detail_stats = {}
    try:
        import make_cn_admin_detail as _md
        detail_stats = _md.refine_units(units)
        log("[admin] detail refine:", detail_stats)
    except Exception as e:  # noqa: BLE001
        log("!! 港澳台边界细化失败（保留省级简化边界）:", e)
    meta = {
        "source": "阿里云 DataV GeoAtlas 行政区划边界（areas_v3/bound）",
        "method": "省级行政区外环简化（Douglas-Peucker），含上饶市补充单元；港澳台改用详细边界（区级 union / 底图海岸线，N22）；遮罩按所选单元在运行时重绘",
        "simplifyTolDeg": TOL_DEG,
        "built": "build_cn/make_cn_assets.py",
        "detailRefine": detail_stats,
        "count": len(units),
    }
    out = os.path.join(ASSETS, "admin_region.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "units": units}, f, ensure_ascii=False, separators=(",", ":"))
    log("[admin] units=%d size=%.2f KB" % (len(units), os.path.getsize(out) / 1024))
    log("[admin] names:", " / ".join("%s(%s)" % (u["name"], u["adcode"]) for u in units))


# ---------------------------------------------------------------- 高程 / 底图
def download(kind, url_tpl, ext):
    x0, x1, y0, y1 = tile_range()
    outdir = os.path.join(CACHE, "%s_z%d" % (kind, Z))
    os.makedirs(outdir, exist_ok=True)
    todo = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            p = os.path.join(outdir, "%d_%d_%d.%s" % (Z, x, y, ext))
            if not (os.path.exists(p) and os.path.getsize(p) > 500):
                todo.append((x, y, p))
    log("[%s] z=%d tiles %d..%d x %d..%d total=%d todo=%d" % (kind, Z, x0, x1, y0, y1, (x1 - x0 + 1) * (y1 - y0 + 1), len(todo)))
    fail = []

    def job(t):
        x, y, p = t
        try:
            data = http_get(url_tpl.format(z=Z, x=x, y=y), timeout=45)
            if kind == "sat":
                Image.open(io.BytesIO(data)).convert("RGB").save(p, "JPEG", quality=92)
            else:
                with open(p, "wb") as f:
                    f.write(data)
        except Exception as e:  # noqa: BLE001
            fail.append((x, y, str(e)))

    if todo:
        done = 0
        with ThreadPoolExecutor(max_workers=12) as ex:
            for _ in ex.map(job, todo):
                done += 1
                if done % 25 == 0:
                    log("[%s] %d/%d" % (kind, done, len(todo)))
    log("[%s] failed=%d %s" % (kind, len(fail), fail[:5]))


def gen_elev():
    os.makedirs(ASSETS, exist_ok=True)
    download("elev", TERRARIUM, "png")
    tb = tile_bounds()
    x0, y0, cols, rows = tb["x_min"], tb["y_min"], tb["cols"], tb["rows"]
    W, H = cols * 256, rows * 256
    mosaic = Image.new("RGB", (W, H), (0, 0, 0))
    miss = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, "elev_z%d" % Z, "%d_%d_%d.png" % (Z, x0 + ix, y0 + iy))
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:  # noqa: BLE001
                miss += 1
    grid_w = GRID_W
    lon_span = tb["lon_right"] - tb["lon_left"]
    lat_span = tb["lat_top"] - tb["lat_bot"]
    grid_h = max(64, int(round(grid_w * lat_span / lon_span)))
    px = mosaic.load()
    out = bytearray()
    mx_max = 0
    for j in range(grid_h):
        my = (j + 0.5) / grid_h * H
        iy = min(int(my // 256), rows - 1)
        fy = my - iy * 256
        for i in range(grid_w):
            mx = (i + 0.5) / grid_w * W
            ix = min(int(mx // 256), cols - 1)
            fx = mx - ix * 256
            r, g, b = px[ix * 256 + int(fx), iy * 256 + int(fy)]
            h = r * 256 + g + b / 256.0 - 32768.0
            q = max(0, min(255, int(round(h / ELEV_SCALE))))
            mx_max = max(mx_max, q)
            out.append(q)
    meta = {"grid_w": grid_w, "grid_h": grid_h, "scale": ELEV_SCALE,
            "lat_top": tb["lat_top"], "lat_bot": tb["lat_bot"],
            "lon_left": tb["lon_left"], "lon_right": tb["lon_right"],
            "data": base64.b64encode(bytes(out)).decode()}
    path = os.path.join(ASSETS, "elev.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    log("[elev] missing=%d grid=%dx%d maxq=%d size=%.2f KB bounds lon %.3f..%.3f lat %.3f..%.3f" % (
        miss, grid_w, grid_h, mx_max, os.path.getsize(path) / 1024,
        tb["lon_left"], tb["lon_right"], tb["lat_bot"], tb["lat_top"]))


def gen_sat():
    download("sat", SAT_URL, "jpg")
    tb = tile_bounds()
    x0, y0, cols, rows = tb["x_min"], tb["y_min"], tb["cols"], tb["rows"]
    W, H = cols * 256, rows * 256
    mosaic = Image.new("RGB", (W, H), (12, 20, 28))
    miss = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, "sat_z%d" % Z, "%d_%d_%d.jpg" % (Z, x0 + ix, y0 + iy))
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:  # noqa: BLE001
                miss += 1
    out = os.path.join(ASSETS, "atlas_sat.jpg")
    mosaic.save(out, "JPEG", quality=72, optimize=True, progressive=True)
    log("[sat] mosaic %dx%d missing=%d saved %.2f MB" % (W, H, miss, os.path.getsize(out) / 1e6))


# ---------------------------------------------------------------- 无路无字干净底图（复用 build/make_cleanbase.py 口径）
LAND = (242, 239, 233)
WATER = (170, 211, 223)
LANDCOVER = {"wood": (200, 216, 171), "grass": (211, 226, 187), "sand": (241, 231, 193),
             "farmland": (224, 231, 201), "wetland": (214, 228, 210), "rock": (228, 224, 216)}
LANDUSE = {"residential": (226, 225, 224), "commercial": (242, 218, 217), "industrial": (235, 219, 232),
           "retail": (242, 218, 217), "military": (238, 224, 224), "cemetery": (221, 224, 208),
           "hospital": (244, 238, 238), "school": (244, 238, 238), "university": (244, 238, 238),
           "kindergarten": (244, 238, 238), "suburb": (228, 227, 226), "quarry": (233, 227, 215),
           "college": (244, 238, 238), "theme_park": (213, 232, 198), "park": (213, 232, 198)}
PARK = (213, 232, 198)
DRAW_ORDER = ["landcover", "landuse", "park", "water", "waterway"]
KEEP = set(DRAW_ORDER)


def gen_clean():
    import cv2
    os.makedirs(ASSETS, exist_ok=True)
    os.makedirs(os.path.join(CACHE, "mvt"), exist_ok=True)
    tj = json.loads(http_get(TILEJSON, timeout=60))
    tpl = tj["tiles"][0]
    log("[clean] tilejson template:", tpl)
    log("[clean] minzoom=%s maxzoom=%s" % (tj.get("minzoom"), tj.get("maxzoom")))
    x0, x1, y0, y1 = tile_range()
    jobs = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            p = os.path.join(CACHE, "mvt", "%d_%d_%d.pbf" % (Z, x, y))
            if not (os.path.exists(p) and os.path.getsize(p) > 0):
                jobs.append((x, y, p))
    log("[clean] mvt todo=%d" % len(jobs))
    fail = []

    def job(t):
        x, y, p = t
        try:
            raw = http_get(tpl.replace("{z}", str(Z)).replace("{x}", str(x)).replace("{y}", str(y)), timeout=45)
            with open(p, "wb") as f:
                f.write(raw)
        except Exception as e:  # noqa: BLE001
            fail.append((x, y, str(e)))

    if jobs:
        done = 0
        with ThreadPoolExecutor(max_workers=10) as ex:
            for _ in ex.map(job, jobs):
                done += 1
                if done % 25 == 0:
                    log("[clean] %d/%d" % (done, len(jobs)))
    log("[clean] mvt failed=%d %s" % (len(fail), fail[:5]))

    tb = tile_bounds()
    cols, rows = tb["cols"], tb["rows"]
    W, H = cols * 256, rows * 256
    img = np.empty((H, W, 3), np.uint8)
    img[:] = LAND
    for name in DRAW_ORDER:
        n = 0
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                p = os.path.join(CACHE, "mvt", "%d_%d_%d.pbf" % (Z, x, y))
                if not (os.path.exists(p) and os.path.getsize(p) > 0):
                    continue
                lay = mvt.decode_tile(open(p, "rb").read())
                L = lay.get(name)
                if not L:
                    continue
                ext = L.get("extent") or 4096
                feats = []
                for f in L["features"]:
                    cls = f["tags"].get("class") or ""
                    if name in ("landcover", "landuse") and cls not in (LANDCOVER if name == "landcover" else LANDUSE):
                        continue
                    if name == "water" and f["type"] != mvt.POLYGON:
                        continue
                    if name == "waterway" and f["type"] != mvt.LINESTRING:
                        continue
                    if name in ("landcover", "landuse", "park") and f["type"] != mvt.POLYGON:
                        continue
                    parts = []
                    for part in f["parts"]:
                        if len(part) < (2 if name == "waterway" else 3):
                            continue
                        arr = np.array(part, np.float64)
                        gx = (x - x0) * 256.0 + arr[:, 0] / ext * 256.0
                        gy = (y - y0) * 256.0 + arr[:, 1] / ext * 256.0
                        parts.append(np.round(np.stack([gx, gy], 1)).astype(np.int32))
                    if parts:
                        feats.append((cls, parts))
                for cls, parts in feats:
                    if name == "water" or name == "waterway":
                        color = WATER
                    elif name == "park":
                        color = PARK
                    elif name == "landcover":
                        color = LANDCOVER[cls]
                    else:
                        color = LANDUSE[cls]
                    if name == "waterway":
                        for line in parts:
                            cv2.polylines(img, [line], False, color, 2, cv2.LINE_AA)
                    else:
                        cv2.fillPoly(img, parts, color, cv2.LINE_AA)
                    n += 1
        log("[clean] %-10s feats=%d" % (name, n))
    out = os.path.join(ASSETS, "atlas_clean.jpg")
    Image.fromarray(img).save(out, "JPEG", quality=78, optimize=True, progressive=True)
    f = img.astype(np.float32)
    lum = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    roadish = (r > 190) & (g > 110) & (g < 215) & (b < 175) & (r - b > 45)
    water = (b - r > 25) & (b > 110)
    log("[clean] saved %.2f MB lum_min=%.1f roadish=%d water_frac=%.4f" % (
        os.path.getsize(out) / 1e6, float(lum.min()), int(roadish.sum()), float(water.mean())))
    if lum.min() < 150 or roadish.sum() > 0:
        raise SystemExit("!! 干净底图自检失败：出现深色或公路色像素")


# ---------------------------------------------------------------- 视图预设 + region.json
def lat_to_v(lat):
    return 0.5 - math.log(math.tan(math.pi / 4 + lat * math.pi / 360)) / (2 * math.pi)


def v_to_lat(v):
    m = (0.5 - v) * 2 * math.pi
    return (2 * math.atan(math.exp(m)) - math.pi / 2) * 180 / math.pi


def gen_views():
    elev = json.load(open(os.path.join(ASSETS, "elev.json"), encoding="utf-8"))
    adm = json.load(open(os.path.join(ASSETS, "admin_region.json"), encoding="utf-8"))
    cat = json.load(open(os.path.join(ROOT, "regions", "catalog.json"), encoding="utf-8"))
    EARTH_CIRC = 40030.173
    R_EARTH = 6371.0
    LON0, LON1 = elev["lon_left"], elev["lon_right"]
    LAT_TOP, LAT_BOT = elev["lat_top"], elev["lat_bot"]
    MW = (LON1 - LON0) / 360 * EARTH_CIRC
    MH = (math.log(math.tan(math.pi / 4 + LAT_TOP * math.pi / 360)) - math.log(math.tan(math.pi / 4 + LAT_BOT * math.pi / 360))) * R_EARTH
    V0, V1 = lat_to_v(LAT_TOP), lat_to_v(LAT_BOT)

    U0, U1 = (LON0 + 180) / 360, (LON1 + 180) / 360
    V0, V1 = lat_to_v(LAT_TOP), lat_to_v(LAT_BOT)

    def fit_view(bbox, width_only=False):
        lon_min, lat_min, lon_max, lat_max = bbox
        u0 = (lon_min + 180) / 360; u1 = (lon_max + 180) / 360
        va = lat_to_v(lat_max); vb = lat_to_v(lat_min)
        # 世界坐标里 uv 按图幅归一到 0..1（见 app.js uvOfLonLat / worldOfUV）
        w = (u1 - u0) / (U1 - U0) * MW
        # lat_to_v 随纬度增大而减小 ⇒ va < vb，高度必须用 vb - va。
        # 2026-12-20 N2 修：原写法 va - vb 恒为负，max() 永远选宽度项，窄长省份视图上下被裁切
        # （陕西南缘秦岭、河南北缘太行山 / 南缘大别山都落到视口外）。
        h = (vb - va) / (V1 - V0) * MH
        if width_only:
            dist = w / (0.828 * ASPECT) * 1.08
        else:
            dist = max(w / (0.828 * ASPECT), h / 0.828) * 1.08
        dist = max(120.0, round(dist))
        lon = round((lon_min + lon_max) / 2, 4)
        lat = round(v_to_lat((va + vb) / 2), 4)
        return {"lon": lon, "lat": lat, "dist": dist, "pitch": TOP_PITCH}

    def fit_view_visible(bbox):
        """N24：小区域按 UI 可见区完整拟合，补偿侧栏遮挡，取消 120 km 下限 → 尽量放大且完整居中。
        可见区 x[UI_PAD_L, VIEW_W-UI_PAD_R] × y[UI_PAD_T, VIEW_H-UI_PAD_B]，中心 (957,471)，
        画布中心 (800,475) ⇒ 视点需西移 dx=157px；纵向补偿 dy=-4px。"""
        lon_min, lat_min, lon_max, lat_max = bbox
        ua, ub = (lon_min + 180) / 360, (lon_max + 180) / 360
        va, vb = lat_to_v(lat_max), lat_to_v(lat_min)
        w = (ub - ua) / (U1 - U0) * MW
        h = (vb - va) / (V1 - V0) * MH
        eff_w = VIEW_W - UI_PAD_L - UI_PAD_R
        eff_h = VIEW_H - UI_PAD_T - UI_PAD_B
        dist = max(w / (0.828 * ASPECT * eff_w / VIEW_W), h / (0.828 * eff_h / VIEW_H)) * SMALL_MARGIN
        dist = max(SMALL_DIST_MIN, round(dist))
        km_per_px = 0.828 * dist / VIEW_H
        dx = (UI_PAD_L + eff_w / 2) - VIEW_W / 2        # +157 px（右移可见区中心）
        dy = (UI_PAD_T + eff_h / 2) - VIEW_H / 2        # -4 px（上移可见区中心）
        lon_center = (lon_min + lon_max) / 2
        lat_center = v_to_lat((va + vb) / 2)
        lon = round(lon_center - dx * km_per_px / (EARTH_CIRC / 360), 4)
        lat = round(lat_center + dy * km_per_px / 111.32, 4)
        return {"lon": lon, "lat": lat, "dist": dist, "pitch": TOP_PITCH}

    def view_fit(code, bbox):
        return fit_view_visible(bbox) if code in SMALL_VIEW_CODES else fit_view(bbox)

    by_name = {u["name"]: u for u in adm["units"]}

    def union_bbox(units):
        bbs = [u["bbox"] for u in units]
        return [min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs)]

    # N23 全国视角：按「大陆 + 海南 + 台湾本体」的陆地边界拟合，并补偿左侧景点栏 / 图层栏遮挡。
    # 南海诸岛与九段线由右下角插图完整呈现，主图 fit 不再纳入 lat<17.5° 的岛礁
    # （否则大陆会被压到约 57% 宽、上下留白过大）。
    prov_units = [u for u in adm["units"] if not u.get("parent")]
    land_pts = []
    for u in prov_units:
        for ring in u.get("polygons") or []:
            if not ring or max(p[1] for p in ring) < ALL_LAND_MIN_LAT:
                continue
            land_pts.extend(ring)
    lon_min, lon_max = min(p[0] for p in land_pts), max(p[0] for p in land_pts)
    lat_min, lat_max = min(p[1] for p in land_pts), max(p[1] for p in land_pts)
    ua, ub = (lon_min + 180) / 360, (lon_max + 180) / 360
    va, vb = lat_to_v(lat_max), lat_to_v(lat_min)
    w = (ub - ua) / (U1 - U0) * MW
    h = (vb - va) / (V1 - V0) * MH
    eff_w = VIEW_W - UI_PAD_L - UI_PAD_R
    eff_h = VIEW_H - UI_PAD_T - UI_PAD_B
    dist = max(w / (0.828 * ASPECT * eff_w / VIEW_W), h / (0.828 * eff_h / VIEW_H)) * 1.06
    dist = max(120.0, math.ceil(dist / 50.0) * 50.0)
    # 视口中心 → UI 可见区中心：X 需右移 157px ⇒ 视点向西移；Y 基本不变。
    km_per_px = 0.828 * dist / VIEW_H
    dx = (UI_PAD_L + eff_w / 2) - VIEW_W / 2
    lon_center = round((lon_min + lon_max) / 2, 4)
    lat_center = round(v_to_lat((va + vb) / 2), 4)
    lon = round(lon_center - dx * km_per_px / (EARTH_CIRC / 360), 4)
    lat = round(lat_center + ALL_LAT_ADJ, 4)
    all_view = {"lon": lon, "lat": lat, "dist": dist, "pitch": TOP_PITCH}
    log("[views] all_bbox(land)=%s all_view=%s" % ([lon_min, lat_min, lon_max, lat_max], all_view))

    def with_py(entry):
        entry["py"] = VIEW_PINYIN.get(entry["name"], entry["name"])
        return entry

    views = [with_py({
        "code": "all", "name": "全国", "title": "中国 · 3D 旅行地图",
        "view": all_view, "maskUnits": "all", "filter": None,
    })]
    missing = []
    order = []
    for g in cat["groups"]:
        order += g["codes"]
    for code in order:
        info = cat["regions"][code]
        if code == "sh":
            codes = [310000, 320000, 330000, 340000, 361100]
            units = [u for u in adm["units"] if u["adcode"] in codes]
            bb = union_bbox(units)
            v = fit_view(bb)
            # 上海周边沿用 sh 基线视角距离（略近于纯俯视整幅，保持与旧图一致感）
            # N20：遮罩只含沪苏浙皖 + 上饶市（361100），江西其余 10 市不在遮罩内 ⇒ filter 追加
            # provCities 把江西收窄到上饶，避免地图上出现区域外的江西景点（164 站）
            views.append(with_py({"code": "sh", "name": "上海周边", "title": "上海周边 · 3D 旅行地图",
                          "view": v, "maskUnits": codes,
                          "filter": {"provinces": ["sh", "jiangsu", "zhejiang", "anhui", "jiangxi"],
                                     "provCities": {"jiangxi": ["上饶"]}}}))
            # N24：新增「上海」独立视图（仅上海市 310000，与「上海周边」并存），按可见区自适应放大
            sh_unit = by_name.get("上海市")
            if sh_unit:
                views.append(with_py({"code": "shanghai", "name": "上海", "title": "上海 · 3D 旅行地图",
                              "view": view_fit("shanghai", sh_unit["bbox"]), "maskUnits": [sh_unit["adcode"]],
                              "filter": {"provinces": ["sh"]}}))
            continue
        pname = info["province"]
        u = by_name.get(pname)
        if not u:
            missing.append((code, pname))
            continue
        views.append(with_py({
            "code": code, "name": info["name"], "title": "%s · 3D 旅行地图" % info["name"],
            "view": view_fit(code, u["bbox"]), "maskUnits": [u["adcode"]],
            "filter": {"provinces": [code]},
        }))
    log("[views] views=%d missing=%s" % (len(views), missing))
    log("[views] all_view=%s" % (all_view,))
    vp = os.path.join(ROOT, "regions", "cn", "views.json")
    with open(vp, "w", encoding="utf-8") as f:
        json.dump(views, f, ensure_ascii=False, indent=1)
    log("[views] saved %s %.2f KB" % (vp, os.path.getsize(vp) / 1024))

    # N2：about 文案里的山系条数从盘上 ranges.json 回读，避免写死漂移
    rng_path = os.path.join(ROOT, "regions", "cn", "assets", "ranges.json")
    rng_total, rng_henan = 0, 0
    if os.path.exists(rng_path):
        with open(rng_path, "r", encoding="utf-8") as f:
            rd = json.load(f)
        rl = rd.get("ranges", []) if isinstance(rd, dict) else rd
        rng_total = len(rl)
        rng_henan = sum(1 for r in rl if "henan" in (r.get("provs") or []))
    # N3：about 文案里的水系条数从盘上 water_labels.json 回读
    wtr_path = os.path.join(ROOT, "regions", "cn", "assets", "water_labels.json")
    wtr_total, wtr_rank0, wtr_rank1 = 0, 0, 0
    if os.path.exists(wtr_path):
        with open(wtr_path, "r", encoding="utf-8") as f:
            wd = json.load(f)
        wl = wd.get("items", []) if isinstance(wd, dict) else wd
        wtr_total = len(wl)
        wtr_rank0 = sum(1 for w in wl if w.get("rank") == 0)
        wtr_rank1 = sum(1 for w in wl if w.get("rank") == 1)
    # N4：about 文案里的 5A 名录条数 / 站点总数 / 覆盖城市从盘上回读
    a5_path = os.path.join(ROOT, "regions", "cn", "assets", "5a_spots.json")
    n4_total, n4_asof = 0, "2025-03-11"
    if os.path.exists(a5_path):
        with open(a5_path, "r", encoding="utf-8") as f:
            ad = json.load(f)
        n4_total = len(ad.get("spots", []))
        n4_asof = (ad.get("meta", {}) or {}).get("dataAsOf") or n4_asof
    sp_total, sp_provs, sp_cities, sp_5a, sp_new5a, sp_4a = 0, 0, 0, 0, 0, 0
    sp_3a = sp_2a = sp_1a = 0
    n5, n6 = {}, {}
    sp_path = os.path.join(ROOT, "regions", "cn", "spots.json")
    if os.path.exists(sp_path):
        with open(sp_path, "r", encoding="utf-8") as f:
            sd = json.load(f)
        sl = sd.get("spots", []) if isinstance(sd, dict) else sd
        sp_total = len(sl)
        sp_provs = len({s.get("prov") for s in sl if s.get("prov")})
        sp_cities = len({s.get("city") for s in sl if s.get("city")})
        sp_5a = sum(1 for s in sl if s.get("level") == "5A")
        sp_new5a = sum(1 for s in sl if str(s.get("id", "")).startswith("cn5a-"))
        sp_4a = sum(1 for s in sl if s.get("level") == "4A")
        sp_3a = sum(1 for s in sl if s.get("level") == "3A")
        sp_2a = sum(1 for s in sl if s.get("level") == "2A")
        sp_1a = sum(1 for s in sl if s.get("level") == "1A")
        if isinstance(sd, dict):
            mg = (sd.get("meta") or {}).get("merge") or {}
            n5 = mg.get("n5") or {}
            n6 = mg.get("n6") or {}
    a123_path = os.path.join(ROOT, "regions", "cn", "assets", "123a_spots.json")
    n6_doc_levels, n6_asof = {}, ""
    if os.path.exists(a123_path):
        with open(a123_path, "r", encoding="utf-8") as f:
            ad6 = json.load(f)
        n6_doc_levels = (ad6.get("meta") or {}).get("levels") or {}
        n6_asof = (ad6.get("meta") or {}).get("dataAsOf") or ""
    n4_reuse = max(0, n4_total - sp_new5a)
    n5_placed = n5.get("placed", 0)
    n5_matched4 = n5.get("matchedExisting4A", 0)
    n5_upgraded = n5.get("upgradedExisting", 0)
    n5_added = n5.get("addedNew", 0)
    n5_skip5a = n5.get("skipped5A", 0)
    n5_noc = n5.get("noCoord", 0)
    n6_total = n6.get("directoryCount", sum(n6_doc_levels.values()))
    n6_matched = n6.get("matchedExisting", 0)
    n6_upgraded = n6.get("upgradedExisting", 0)
    n6_added = n6.get("addedNew", 0)
    n6_skip = n6.get("skippedHigh", 0)
    cfg = {
        "code": "cn",
        "mode": "national",
        "name": "中国",
        "bbox": [LON0, LAT_BOT, LON1, LAT_TOP],
        "title": "中国 3D 旅行地图 · 全国统一版",
        "desc": "全国统一 3D 旅行地图：左上角切换区域（视图定位 + 区域遮罩），按图层逐步补全景点、山系、水系、景区等级与公路网。",
        "brand": "中国 · 3D 旅行地图",
        "origin": "",
        "scopeLabel": "全国",
        "rangeLabel": "区域遮罩",
        "rangeTitle": "显示 / 隐藏 当前区域遮罩（区域外与画布同色）",
        "maskNote": "区域外 = 画布背景色（与画布同色，无边界 · 按所选区域的行政区划近似）",
        "subtitle": "全国统一地图 · 区域 = 视图定位 + 区域遮罩",
        # N21：全国图顶栏按钮改为「全国」（点击跳转全国总览 all）；viewCity 取全国默认视角
        "viewCity": {"label": "全国", "lon": all_view["lon"], "lat": all_view["lat"],
                     "dist": all_view["dist"], "pitch": round(0.74, 4)},
        "hints": {
            "water": "水系名称（标签图层：长江 / 黄河 / 鄱阳湖 等湖泊与河流名称）",
            "peak": "山名标签（标签图层：秦岭 / 太行山 / 喜马拉雅 等山系名称）",
        },
        "elevScale": ["0", "200", "500", "1000", "2000", "3000", "4000", "5000+"],
        "elevSwatches": ["#4f8547", "#8bb963", "#d1ce6b", "#eebd58", "#de914d", "#ba6542", "#8a4a3e", "#efece9"],
        "elevBaseColor": [0.31, 0.522, 0.278],
        "elevBands": [
            [200, 500, [0.545, 0.725, 0.388]],
            [500, 1000, [0.82, 0.808, 0.42]],
            [1000, 2000, [0.933, 0.741, 0.345]],
            [2000, 3000, [0.871, 0.569, 0.302]],
            [3000, 4000, [0.729, 0.396, 0.259]],
            [4000, 5000, [0.541, 0.29, 0.243]],
            [5000, 6500, [0.937, 0.925, 0.914]],
        ],
        "vex": 20,
        "panoDlat": 0,
        "panoDist": all_view["dist"],
        "panoPitch": 1.5707963267948966,
        "roadZoomFar": 5200,
        "roadZoomNear": 420,
        "nameFix": {},
        "noPhotoNote": "暂无实拍照片 · 文字介绍来自公开名录",
        "ctripFallback": "https://you.ctrip.com/",
        # 全国尺度阈值：全国视图（dist≈5304）只显示 5A/4A 徽标；
        # N6 重标定：3A/2A/1A 推近到任一省视图（dist≤3600，含内蒙古 3322 / 新疆 2907）即显示等级徽标，
        # 名称仍按 nameGate 分级（小省视图先出名称，大省视图先出徽标、推近再出名称）。
        "lvGate": [1000000000, 1000000000, 3600, 3600, 3600, 900],
        "nameGate": [1200, 1200, 900, 700, 600, 600],
        # N2 山系层：rangeGate[rank] = 该等级山系可见的最大镜头距离
        # （rank1 全国级常显，rank2 省级，rank3 地方级）；peakLabelGate = 山区景区山名可见的最大距离。
        # rank2=3600 覆盖完整省域拟合后最远的省级视图（内蒙古 dist≈3322，贺兰山）。
        "rangeGate": [0, 1000000000, 3600, 1500],
        "peakLabelGate": 3000,
        # N3 水系层：waterGate[rank] = 该等级水系名称可见的最大镜头距离
        # （rank0 地标级常显，rank1 省级，rank2 地方级）
        "waterGate": [1000000000, 3600, 1500],
        "statSuffix": "全国",
        "about": [
            "<p><b>全国统一图（N1 景点层 + N2 山系层 + N3 水系层 + N4 全国 5A 名录 + N5 全国 4A 名录 + N6 全国 3A/2A/1A 名录）</b>：一张全国运行时 + 视图预设。左上角标题可下拉切换区域：切换 = 相机定位 + 区域遮罩重绘 + 景点/清单/导览按省份收窄。景点数据 = 上海周边 2,578 站 + 河南 245 站去重合并（2,822 站），再并入文旅部全国 5A 名录（截至 %s，%d 条：新增 %d 站 + 对应既有 5A 条目 %d 条），并在 N5 并入公园网全国 4A 名录（%d 条有坐标：认领既有 4A %d 条 + 升级 %d 条 + 新建 %d 条；与 5A 重合跳过 %d 条；另有 %d 条缺坐标未上图），并在 N6 并入 roam 开源景区数据集（siya-xing-hu/roam，各省文旅厅公开名录，截至 %s）的 3A/2A/1A 名录（%d 条有坐标：3A %d / 2A %d / 1A %d；认领既有同级 %d 条 + 升级既有 %d 条 + 新建 %d 条；与更高等级重合跳过 %d 条），共 %s 站，覆盖 %d 个省级行政区 / %d 城；其中 5A 级 %d 条（1:1 对应官方名录）、4A 级 %d 条（1:1 对应名录有坐标条目）、3A 级 %d 条、2A 级 %d 条、1A 级 %d 条。山系层共 %d 条（河南 %d 条并入全国主要山系）：全国总览只显示全国级（喜马拉雅 / 昆仑山 / 天山 / 秦岭 / 太行山 等），切到省视图按省份 + 遮罩收窄并放出省级 / 地方级山系，悬停可看主峰海拔与简介。水系层共 %d 条（地标级 %d / 省级 %d / 地方级 %d）：全国总览只显示地标级（长江 / 黄河 / 珠江 / 黑龙江 / 塔里木河 / 雅鲁藏布江 / 澜沧江 / 太湖 / 鄱阳湖 / 洞庭湖 / 青海湖），切到省视图按省份 + 遮罩收窄并逐级放出省级 / 地方级湖河名称（带水滴图标，可开关）。</p>" % (
                n4_asof, n4_total, sp_new5a, n4_reuse,
                n5_placed, n5_matched4, n5_upgraded, n5_added, n5_skip5a, n5_noc,
                n6_asof, n6_total, n6_doc_levels.get("3A", 0), n6_doc_levels.get("2A", 0), n6_doc_levels.get("1A", 0),
                n6_matched, n6_upgraded, n6_added, n6_skip,
                format(sp_total, ","), sp_provs, sp_cities, sp_5a, sp_4a, sp_3a, sp_2a, sp_1a,
                rng_total, rng_henan, wtr_total, wtr_rank0, wtr_rank1, wtr_total - wtr_rank0 - wtr_rank1),
            "<p><b>地形/底图</b>：地图模式底图由 OpenFreeMap 矢量瓦片（z6 概览级）在构建期重新渲染（水体 / 水道 / 地表覆盖 / 土地利用 / 公园），不含道路与文字；卫星模式底图 © Esri World Imagery；高程 © AWS terrain-tiles / Mapzen terrarium（CC-BY）；行政区划边界来自阿里云 DataV GeoAtlas（省级外环简化）；3A/2A/1A 名录与坐标来自 siya-xing-hu/roam 开源数据集（各省文旅厅公开名录；坐标 © OpenStreetMap contributors，ODbL-1.0，已统一为 WGS84）。</p>",
            "<p><b>区域遮罩</b>：所选区域 = 对应省级行政区外环的并集（上海周边含沪苏浙皖 + 上饶市），范围外渲染为画布背景色；全国视图按全国省级行政区外环并集遮罩，超出中国范围的区域同样置为画布背景色。</p>",
            "<p><b>路网与铁路</b>：公路网来自 OpenFreeMap 矢量瓦片（OpenMapTiles transportation 层，© OpenStreetMap contributors，ODbL-1.0）：高速 13,540 段 / 国道 20,706 段（z6 概览级）、省道 62,118 段（z7）合并为 data/roads.js 分片；县道 260,839 段（z9）单独成片 data/roads_low.js，推到县道淡入距离内才按需懒加载；铁路 17,820 段（z8 概览级）单独成片 data/rail.js，进入区域视图时加载，其中高铁 5,524 段（品红）/ 普速 12,296 段（蓝）——高铁由 CoMuNeLab 中国高铁网络（派生自 OSM，ODbL）highspeed=yes 走廊掩膜分类。公路网与铁路在图层栏各有独立开关（公路网另可按等级勾选、按缩放分级显示；铁路在区域视图默认显示）。公路名称标注 1,439 条（高速 801 / 国道 638，z6/z8 transportation_name 层）单独成片 data/roadlabels.js（首屏加载），按等级 LOD 与公路网同步显示，可独立勾选。</p>",
            "<p><b>交互</b>：纯前端分片数据包（dist/cn/index.html + data/*.js），离线可双击打开；景点为无图占位卡（暂无实拍照片），景区等级已含全国 5A（N4）、4A（N5）与 3A/2A/1A（N6）名录，公路网已含高速（N7）、国道（N8）、省道（N9）、县道（N10），铁路见 N11，公路名称标注见 N12，铁路高铁/普速细分见 N13。</p>",
            "<p><b>图层补充（N14–N20）</b>：铁路名称标注 593 条（84 线路名 + 509 站名，N14）；水系 / 山系加密至 137 / 106 条（N15）；港澳台景点补充 251 条（N16，OSM/ODbL + 香港官方主要景点 CSV + 公开资料）与港澳必打卡榜单景点 28 条（N20，参考携程「香港必打卡景点榜」等公开榜单口径人工整理、坐标经 OSM 校核）；港澳台局部高细节底图（N17/N18：香港 z14 1024×727 / 澳门 z14 640×898 / 台湾 z11 2048×2845，OpenFreeMap 矢量瓦片无路无字渲染，© OSM contributors ODbL）；港澳局部详细矢量路网 64,303 段（N19，OpenFreeMap z14 transportation 层 6 类，© OSM contributors ODbL）；香港徒步路线麦理浩径 10 段 100 km（N20，OpenStreetMap route=hiking 关系拼接，© OSM contributors ODbL，几何 100.98 km）。港澳全景（默认视角）默认只显示所选榜单（香港必打卡 16 站 / 澳门必打卡 12 站）内景点，镜头放大到视图默认距离 0.62 倍以内自动显示全部景点（香港 78 站 / 澳门 32 站）。</p>",
        ],
    }
    cfg["baseMode"] = "sketch"      # N31：全国图默认底图模式 = 手绘
    rp = os.path.join(ROOT, "regions", "cn", "region.json")
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    log("[views] saved %s" % rp)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    t0 = time.time()
    if cmd in ("all", "admin"):
        gen_admin()
    if cmd in ("all", "elev"):
        gen_elev()
    if cmd in ("all", "sat"):
        gen_sat()
    if cmd in ("all", "clean"):
        gen_clean()
    if cmd in ("all", "views"):
        gen_views()
    log("DONE %s %.1fs" % (cmd, time.time() - t0))
