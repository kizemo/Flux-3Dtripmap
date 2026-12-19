# -*- coding: utf-8 -*-
"""补齐南侧 3 行瓦片（y 428..430，x 841..862）：mvt（OpenFreeMap）+ sat（Esri World Imagery）。

背景（2026-12-13h）：用户要求地图南界按 5 小时范围的实际形状收边，而不是被地图底边水平切断。
范围南缘（丽水市 27.42°）低于原底边 28.30°，因此把瓦片范围下推 3 行（底边 27.37°）。
高程瓦片由 `python build\\fetch_tiles.py elev` 负责（BBOX 已下推到 27.40）；本脚本补 mvt / sat，
之后 make_layers.py / make_cleanbase.py / make_basemaps.py 全部可以离线重建。
"""
import io
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

B = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(B, "cache")
Z = 10
X0, X1 = 841, 862
Y0, Y1 = 428, 430
UA = {"User-Agent": "SH-tripmap-build/1.0 (personal 3D travel map build)"}
TILEJSON = "https://tiles.openfreemap.org/planet"
SAT_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"


def http_get(url, timeout=60, tries=3):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:                      # noqa: BLE001
            last = e
            time.sleep(1.2 * (k + 1))
    raise last


def fetch_mvt():
    out = os.path.join(CACHE, "mvt")
    os.makedirs(out, exist_ok=True)
    tpl = json.loads(http_get(TILEJSON))["tiles"][0]
    todo = []
    for x in range(X0, X1 + 1):
        for y in range(Y0, Y1 + 1):
            p = os.path.join(out, "%d_%d_%d.pbf" % (Z, x, y))
            if not (os.path.exists(p) and os.path.getsize(p) > 0):
                todo.append((x, y, p))
    print("[mvt] todo=%d" % len(todo), flush=True)
    fail = []

    def job(t):
        x, y, p = t
        try:
            raw = http_get(tpl.replace("{z}", str(Z)).replace("{x}", str(x)).replace("{y}", str(y)))
            with open(p, "wb") as f:
                f.write(raw)
            return True
        except Exception as e:                      # noqa: BLE001
            fail.append((x, y, str(e)[:60]))
            return False

    if todo:
        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(job, todo))
    print("[mvt] done fail=%d %s" % (len(fail), fail[:5]), flush=True)


def fetch_sat():
    out = os.path.join(CACHE, "sat_z%d" % Z)
    os.makedirs(out, exist_ok=True)
    todo = []
    for x in range(X0, X1 + 1):
        for y in range(Y0, Y1 + 1):
            p = os.path.join(out, "%d_%d_%d.jpg" % (Z, x, y))
            if not (os.path.exists(p) and os.path.getsize(p) > 800):
                todo.append((x, y, p))
    print("[sat] todo=%d" % len(todo), flush=True)
    fail = []

    def job(t):
        x, y, p = t
        try:
            raw = http_get(SAT_URL.format(z=Z, x=x, y=y))
            Image.open(io.BytesIO(raw)).convert("RGB").save(p, "JPEG", quality=92)
            return True
        except Exception as e:                      # noqa: BLE001
            fail.append((x, y, str(e)[:60]))
            return False

    if todo:
        with ThreadPoolExecutor(max_workers=12) as ex:
            list(ex.map(job, todo))
    print("[sat] done fail=%d %s" % (len(fail), fail[:5]), flush=True)


if __name__ == "__main__":
    fetch_mvt()
    fetch_sat()
    print("DONE", flush=True)
