"""下载上海周边 3D 地图所需的底图瓦片与高程瓦片，并合成底图图集 + 高程网格。

底图: OSM 标准瓦片（多镜像轮询，失败回退 Esri World Topo）
高程: AWS terrain-tiles terrarium PNG（elevation = R*256+G+B/256-32768）
输出: build/cache/tiles_z{9,10}/<z>_<x>_<y>.png, regions/sh/assets/atlas.jpg, regions/sh/assets/elev.json
"""
import io
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import urllib.request
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "build", "cache")
ASSETS = os.path.join(ROOT, "regions", "sh", "assets")

# 2026-12-13h：南界由 28.40 下推到 27.40 —— 原范围把丽水市（南缘 27.42）与台州市（南缘 28.03）
# 从地图底边水平切断；下推 3 行瓦片（y 428..430，底边 27.37°）后 5 小时范围的南界恢复成
# 范围自身的形状（行政区划并集），不再是水平线。
BBOX = {"lon_min": 115.80, "lon_max": 123.20, "lat_min": 27.40, "lat_max": 34.90}

UA = "SH-trip-map/1.0 (personal 3D travel map build; contact: local user)"

BASEMAP_HOSTS = [
    "https://tile.openstreetmap.de/{z}/{x}/{y}.png",
    "https://a.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
    "https://b.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
]
ELEV_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"

os.makedirs(CACHE, exist_ok=True)
os.makedirs(ASSETS, exist_ok=True)


def deg2tile(lat, lon, z):
    n = 2 ** z
    xt = int((lon + 180.0) / 360.0 * n)
    lat_r = math.radians(lat)
    yt = int((1.0 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return xt, yt


def tile_range(z):
    x0, y0 = deg2tile(BBOX["lat_max"], BBOX["lon_min"], z)
    x1, y1 = deg2tile(BBOX["lat_min"], BBOX["lon_max"], z)
    return x0, x1, y0, y1


def fetch(url, tries=3, timeout=45):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            if len(data) > 800:
                return data
        except Exception:
            pass
        time.sleep(0.8 * (i + 1))
    return None


def download_tiles(z, kind):
    outdir = os.path.join(CACHE, f"{kind}_z{z}")
    os.makedirs(outdir, exist_ok=True)
    x0, x1, y0, y1 = tile_range(z)
    todo = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            p = os.path.join(outdir, f"{z}_{x}_{y}.png")
            if not (os.path.exists(p) and os.path.getsize(p) > 800):
                todo.append((x, y, p))
    print(f"[{kind}] z={z} tiles {x0}-{x1} x {y0}-{y1} total={x1-x0+1}x{y1-y0+1} todo={len(todo)}", flush=True)
    if not todo:
        return
    lock_out = {"fail": []}

    def job(t):
        x, y, p = t
        if kind == "basemap":
            for h in BASEMAP_HOSTS:
                data = fetch(h.format(z=z, x=x, y=y))
                if data:
                    try:
                        Image.open(io.BytesIO(data)).convert("RGB").save(p, "PNG")
                        return True
                    except Exception:
                        continue
        else:
            data = fetch(ELEV_URL.format(z=z, x=x, y=y))
            if data:
                with open(p, "wb") as f:
                    f.write(data)
                return True
        lock_out["fail"].append((x, y))
        return False

    done = 0
    with ThreadPoolExecutor(max_workers=14) as ex:
        for ok in ex.map(job, todo):
            done += 1
            if done % 25 == 0:
                print(f"[{kind}] z={z} {done}/{len(todo)}", flush=True)
    print(f"[{kind}] z={z} done, failed={len(lock_out['fail'])}", flush=True)


def build_atlas(z=10, out_w=3600):
    x0, x1, y0, y1 = tile_range(z)
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    W, H = cols * 256, rows * 256
    print(f"[atlas] z={z} mosaic {cols}x{rows} = {W}x{H}", flush=True)
    mosaic = Image.new("RGB", (W, H), (238, 236, 228))
    missing = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, f"basemap_z{z}", f"{z}_{x0+ix}_{y0+iy}.png")
            try:
                t = Image.open(p).convert("RGB")
            except Exception:
                missing += 1
                continue
            mosaic.paste(t, (ix * 256, iy * 256))
    print(f"[atlas] missing tiles: {missing}", flush=True)
    scale = out_w / W
    small = mosaic.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
    path = os.path.join(ASSETS, "atlas.jpg")
    small.save(path, "JPEG", quality=82, optimize=True, progressive=True)
    print(f"[atlas] saved {path} {small.size} {os.path.getsize(path)/1e6:.2f} MB", flush=True)
    meta = {"z": z, "x_min": x0, "x_max": x1, "y_min": y0, "y_max": y1,
            "width": small.size[0], "height": small.size[1], "bbox": BBOX}
    with open(os.path.join(ASSETS, "atlas.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta


def build_elevation(z=10, grid_w=420):
    """按 Mercator 网格采样高程 -> 量化 JSON（uint16, 单位米）。"""
    x0, x1, y0, y1 = tile_range(z)
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    W, H = cols * 256, rows * 256
    print(f"[elev] mosaic {W}x{H} from z={z}", flush=True)
    mosaic = Image.new("RGB", (W, H), (0, 0, 0))
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, f"elev_z{z}", f"{z}_{x0+ix}_{y0+iy}.png")
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:
                pass
    # Mercator 纬度范围（tile 空间 y 方向是线性的）
    lat_top = math.degrees(2 * math.atan(math.exp((1 - 2 * y0 / 2 ** z) * math.pi)) - math.pi / 2)
    lat_bot = math.degrees(2 * math.atan(math.exp((1 - 2 * y1 / 2 ** z) * math.pi)) - math.pi / 2)
    lon_left = x0 / 2 ** z * 360 - 180
    lon_right = x1 / 2 ** z * 360 - 180
    grid_h = max(64, int(grid_w * (lat_top - lat_bot) / (lon_right - lon_left)))
    out = bytearray()
    px = mosaic.load()
    for j in range(grid_h):
        v = 1 - (j + 0.5) / grid_h
        my = v * H
        iy = int(my // 256)
        fy = my - iy * 256
        for i in range(grid_w):
            u = (i + 0.5) / grid_w
            mx = u * W
            ix = int(mx // 256)
            fx = mx - ix * 256
            x00 = int(fx)
            y00 = int(fy)
            x01 = min(x00 + 1, 255)
            y01 = min(y00 + 1, 255)
            r, g, b = px[ix * 256 + x00, iy * 256 + y00]
            h = r * 256 + g + b / 256.0 - 32768.0
            out += bytes([max(0, min(255, int(h / 16)))])
    import base64
    b64 = base64.b64encode(bytes(out)).decode()
    meta = {"grid_w": grid_w, "grid_h": grid_h, "scale": 16.0,
            "lat_top": lat_top, "lat_bot": lat_bot,
            "lon_left": lon_left, "lon_right": lon_right,
            "data": b64}
    path = os.path.join(ASSETS, "elev.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    print(f"[elev] saved {path} grid={grid_w}x{grid_h} {os.path.getsize(path)/1e6:.2f} MB", flush=True)
    return meta


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd in ("all", "basemap"):
        download_tiles(10, "basemap")
    if cmd in ("all", "elev"):
        download_tiles(10, "elev")
    if cmd in ("all", "atlas"):
        build_atlas(10)
    if cmd in ("all", "grid"):
        build_elevation(10)
    print("DONE", flush=True)
