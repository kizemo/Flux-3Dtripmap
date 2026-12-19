"""河南版资产下载：高程(elev) + 卫星(sat Esri) + 矢量瓦片(MVT OpenFreeMap)，并合成 elev.json / atlas_sat.jpg / atlas.json
输出：
  build_hn/assets/elev.json
  build_hn/assets/atlas_sat.jpg
  build_hn/assets/atlas.jpg (备用缩略)
  build_hn/assets/atlas.json (width/height = 全量 mosaic 像素 5120x5120)
  build_hn/cache/elev_z10/10_x_y.png, cache/sat_z10/10_x_y.jpg, cache/mvt/10_x_y.pbf
"""
import io
import json
import math
import os
import sys
import time
import base64
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

B = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(B, "cache")
ASSETS = os.path.join(os.path.dirname(B), "regions", "henan", "assets")
os.makedirs(CACHE, exist_ok=True)
os.makedirs(ASSETS, exist_ok=True)

BBOX = {"lon_min": 110.10, "lon_max": 116.90, "lat_min": 31.10, "lat_max": 36.65}
Z = 10
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"}
ELEV_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
SAT_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
TILEJSON = "https://tiles.openfreemap.org/planet"


def deg2tile(lat, lon, z=Z):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    lat_r = math.radians(lat)
    y = int((1.0 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return x, y


def tile_range():
    x0, y0 = deg2tile(BBOX["lat_max"], BBOX["lon_min"])
    x1, y1 = deg2tile(BBOX["lat_min"], BBOX["lon_max"])
    return x0, x1, y0, y1


def fetch(url, tries=4, timeout=40, min_size=500):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            if len(data) >= min_size:
                return data
        except Exception:
            pass
        time.sleep(1.0 * (i + 1))
    return None


def tile_template():
    data = fetch(TILEJSON)
    j = json.loads(data or b"{}")
    return j.get("tiles", [""])[0]


def download(kind, max_workers=14):
    x0, x1, y0, y1 = tile_range()
    if kind == "mvt":
        outdir = os.path.join(CACHE, "mvt")
        ext = "pbf"
        min_size = 1
    elif kind == "elev":
        outdir = os.path.join(CACHE, f"elev_z{Z}")
        ext = "png"
        min_size = 500
    else:
        outdir = os.path.join(CACHE, f"sat_z{Z}")
        ext = "jpg"
        min_size = 500
    os.makedirs(outdir, exist_ok=True)
    todo = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            p = os.path.join(outdir, f"{Z}_{x}_{y}.{ext}")
            if not (os.path.exists(p) and os.path.getsize(p) >= min_size):
                todo.append((x, y, p))
    print(f"[{kind}] z={Z} tiles x{x0}-{x1} y{y0}-{y1} ({x1-x0+1}x{y1-y0+1}) todo={len(todo)}", flush=True)
    if not todo:
        return
    tpl = tile_template() if kind == "mvt" else None
    if kind == "mvt":
        print(f"[mvt] template={tpl}", flush=True)
    fails = []

    def job(t):
        x, y, p = t
        if kind == "elev":
            url = ELEV_URL.format(z=Z, x=x, y=y)
        elif kind == "sat":
            url = SAT_URL.format(z=Z, x=x, y=y)
        else:
            url = tpl.replace("{z}", str(Z)).replace("{x}", str(x)).replace("{y}", str(y))
        data = fetch(url)
        if not data:
            fails.append((x, y))
            return False
        if kind in ("elev", "mvt"):
            with open(p, "wb") as f:
                f.write(data)
        else:
            try:
                Image.open(io.BytesIO(data)).convert("RGB").save(p, "JPEG" if kind == "sat" else "PNG", quality=88)
            except Exception:
                fails.append((x, y))
                return False
        return True

    done = 0
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        for ok in ex.map(job, todo):
            done += 1
            if done % 40 == 0 or done == len(todo):
                print(f"[{kind}] {done}/{len(todo)} fails={len(fails)}", flush=True)
    if fails:
        print(f"[{kind}] failed tiles: {fails[:20]} (total {len(fails)})", flush=True)


def build_elevation(grid_w=480):
    x0, x1, y0, y1 = tile_range()
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    W, H = cols * 256, rows * 256
    print(f"[elev] mosaic {W}x{H}", flush=True)
    mosaic = Image.new("RGB", (W, H), (0, 0, 0))
    missing = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, f"elev_z{Z}", f"{Z}_{x0+ix}_{y0+iy}.png")
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:
                missing += 1
    print(f"[elev] missing={missing}", flush=True)
    lat_top = math.degrees(2 * math.atan(math.exp((1 - 2 * y0 / 2 ** Z) * math.pi)) - math.pi / 2)
    lat_bot = math.degrees(2 * math.atan(math.exp((1 - 2 * y1 / 2 ** Z) * math.pi)) - math.pi / 2)
    lon_left = x0 / 2 ** Z * 360 - 180
    lon_right = (x1 + 1) / 2 ** Z * 360 - 180
    grid_h = max(64, int(round(grid_w * (lat_top - lat_bot) / (lon_right - lon_left))))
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
            r, g, b = px[ix * 256 + x00, iy * 256 + y00]
            h = r * 256 + g + b / 256.0 - 32768.0
            out += bytes([max(0, min(255, int(h / 16)))])
    b64 = base64.b64encode(bytes(out)).decode()
    meta = {"grid_w": grid_w, "grid_h": grid_h, "scale": 16.0,
            "lat_top": lat_top, "lat_bot": lat_bot,
            "lon_left": lon_left, "lon_right": lon_right, "data": b64}
    path = os.path.join(ASSETS, "elev.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    print(f"[elev] saved {path} grid={grid_w}x{grid_h} {os.path.getsize(path)/1e6:.2f} MB", flush=True)
    return meta


def build_sat_atlas():
    x0, x1, y0, y1 = tile_range()
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    W, H = cols * 256, rows * 256
    print(f"[sat] mosaic {W}x{H}", flush=True)
    mosaic = Image.new("RGB", (W, H), (60, 70, 60))
    missing = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, f"sat_z{Z}", f"{Z}_{x0+ix}_{y0+iy}.jpg")
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:
                missing += 1
    print(f"[sat] missing={missing}", flush=True)
    for out_w, name, q in ((3600, "atlas_sat.jpg", 78), (1800, "atlas.jpg", 80)):
        scale = out_w / W
        small = mosaic.resize((out_w, int(round(H * scale))), Image.LANCZOS)
        path = os.path.join(ASSETS, name)
        small.save(path, "JPEG", quality=q, optimize=True, progressive=True)
        print(f"[sat] saved {path} {small.size} {os.path.getsize(path)/1e6:.2f} MB", flush=True)
    meta = {"z": Z, "x_min": x0, "x_max": x1, "y_min": y0, "y_max": y1,
            "width": W, "height": H, "bbox": BBOX}
    with open(os.path.join(ASSETS, "atlas.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"[atlas] saved atlas.json {meta}", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd in ("all", "elev"):
        download("elev")
    if cmd in ("all", "sat"):
        download("sat")
    if cmd in ("all", "mvt"):
        download("mvt")
    if cmd in ("all", "grid", "build"):
        build_elevation()
    if cmd in ("all", "build"):
        build_sat_atlas()
    print("ASSETS_DONE", flush=True)
