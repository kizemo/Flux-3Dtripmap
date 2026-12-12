"""生成两套底图资产：

1. build/assets/atlas_sat.jpg     —— Esri World Imagery 卫星影像图集（与 atlas.jpg 同范围同分辨率）
2. build/assets/atlas_noroads.jpg —— 在 atlas.jpg 上去掉「公路网图层同款四级公路」的底图
   （用 roads.json 的矢量几何在图集上画掩膜，再做归一化卷积填充）

为什么需要 2：公路网图层关掉后，OSM 栅格底图里自带的公路仍然在图上，
用户看到「取消了公路网，地图还是有公路」。关掉公路网时切到这张无路底图即可真正无路。
"""
import base64
import io
import json
import math
import os
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
A = os.path.join(B, "assets")
CACHE = os.path.join(B, "cache", "sat_z10")

SAT_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
UA = "SH-trip-map/1.0 (personal 3D travel map build)"


def log(*a):
    print(*a, flush=True)


def meta():
    return json.load(open(os.path.join(A, "atlas.json"), encoding="utf-8"))


# ---------------------------------------------------------------- 卫星图集
def fetch(url, tries=4, timeout=45):
    import urllib.request
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            time.sleep(0.8 * (i + 1))
    return None


def build_sat(m):
    z = m["z"]
    x0, x1, y0, y1 = m["x_min"], m["x_max"], m["y_min"], m["y_max"]
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    os.makedirs(CACHE, exist_ok=True)
    todo = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            p = os.path.join(CACHE, f"{z}_{x}_{y}.jpg")
            if not (os.path.exists(p) and os.path.getsize(p) > 800):
                todo.append((x, y, p))
    log(f"[sat] z={z} {cols}x{rows}={cols*rows} todo={len(todo)}")
    fail = []

    def job(t):
        x, y, p = t
        data = fetch(SAT_URL.format(z=z, x=x, y=y))
        if not data:
            fail.append((x, y))
            return False
        try:
            Image.open(io.BytesIO(data)).convert("RGB").save(p, "JPEG", quality=92)
            return True
        except Exception:
            fail.append((x, y))
            return False

    if todo:
        done = 0
        with ThreadPoolExecutor(max_workers=12) as ex:
            for ok in ex.map(job, todo):
                done += 1
                if done % 50 == 0:
                    log(f"[sat] {done}/{len(todo)}")
    log(f"[sat] failed={len(fail)} {fail[:10]}")

    W, H = cols * 256, rows * 256
    mosaic = Image.new("RGB", (W, H), (12, 20, 28))
    missing = 0
    for ix in range(cols):
        for iy in range(rows):
            p = os.path.join(CACHE, f"{z}_{x0+ix}_{y0+iy}.jpg")
            try:
                mosaic.paste(Image.open(p).convert("RGB"), (ix * 256, iy * 256))
            except Exception:
                missing += 1
    log(f"[sat] mosaic {W}x{H} missing={missing}")
    out = os.path.join(A, "atlas_sat.jpg")
    mosaic.save(out, "JPEG", quality=76, optimize=True, progressive=True)
    log(f"[sat] saved {out} {os.path.getsize(out)/1e6:.2f} MB")


# ---------------------------------------------------------------- 无路底图
def decode_roads():
    r = json.load(open(os.path.join(A, "roads.json"), encoding="utf-8"))
    q = r["meta"].get("quant", 10000)
    raw = base64.b64decode(r["data"])
    n, p = len(raw), 0
    segs = []
    while p + 12 <= n:
        ci, cnt = struct.unpack_from("<HH", raw, p)
        qx, qy = struct.unpack_from("<ii", raw, p + 4)
        p += 12
        pts = [(qx / q, qy / q)]
        for _ in range(1, cnt):
            if p + 4 > n:
                break
            dx, dy = struct.unpack_from("<hh", raw, p)
            p += 4
            qx += dx
            qy += dy
            pts.append((qx / q, qy / q))
        segs.append((ci, pts))
    return r, segs


def build_noroads(m):
    z = m["z"]
    x0, y0 = m["x_min"], m["y_min"]
    W, H = m["width"], m["height"]
    r, segs = decode_roads()
    log(f"[noroads] roads segments={len(segs)} classes={r['meta'].get('classes')}")

    def px(lon, lat):
        x = (lon + 180.0) / 360.0 * (2 ** z) * 256 - x0 * 256
        la = math.radians(lat)
        y = (1.0 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2.0 * (2 ** z) * 256 - y0 * 256
        return x, y

    mask = np.zeros((H, W), np.uint8)
    ci_name = {i: c for i, c in enumerate(r["meta"].get("classes") or [])}
    # 栅格底图里各级公路的线宽（z10，含描边）。宁可略窄：宽了会把城市肌理一起抹掉。
    for ci, pts in segs:
        cls = ci_name.get(ci, "secondary")
        w = {"motorway": 4, "trunk": 3, "primary": 3, "secondary": 2}.get(cls, 2)
        arr = np.array([px(lon, lat) for lon, lat in pts], np.float32)
        cv2.polylines(mask, [np.round(arr).astype(np.int32)], False, 255, w, cv2.LINE_8)
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=1)
    cov = float((mask > 0).mean())
    log(f"[noroads] 几何掩膜覆盖率={cov*100:.2f}%")

    img = cv2.imread(os.path.join(A, "atlas.jpg"), cv2.IMREAD_COLOR)  # BGR
    if img.shape[0] != H or img.shape[1] != W:
        log(f"[noroads] !! atlas 尺寸 {img.shape[1]}x{img.shape[0]} 与 atlas.json {W}x{H} 不一致")
        raise SystemExit("atlas 尺寸不一致")
    # 颜色门控：公路走廊里只抹掉「像路」的像素，水体（蓝）与植被/公园（绿）原样保留，
    # 否则一条高速跨过黄浦江会把江面一起填掉。
    b_, g_, r_ = [img[..., i].astype(np.int16) for i in range(3)]
    water = (b_ - r_ > 25) & (b_ > 110)
    veg = (g_ - r_ > 16) & (g_ - b_ > 6) & (g_ > 80)
    # 栅格公路色（OSM Carto 系：高速粉 / 国道橙 / 省道浅橙 / 县道淡黄），用于把几何掩膜外侧
    # 「没盖住但明显是路」的描边像素也收进来，避免关掉公路网后还留一截粉红色的路。
    roadish = (r_ - b_ > 20) & (r_ > 150) & ~water & ~veg
    grown = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=2)
    # 全图公路色门控：roads.json 只有四级公路，栅格里更细的路（支路/街巷）没有矢量几何可依，
    # 只能靠颜色收编。OSM Carto 的橙/粉/黄实色几乎只用于公路，水体与植被已在上面排除。
    strict = (r_ > 190) & (g_ > 110) & (g_ < 215) & (b_ < 175) & (r_ - b_ > 45)
    hole = ((mask > 0) & ~water & ~veg) | ((grown > 0) & roadish) | (strict & ~water & ~veg)
    log(f"[noroads] 门控后待填像素={int(hole.sum())}（占全图 {hole.mean()*100:.2f}%）")
    src = img.astype(np.float32)
    filled = src.copy()
    unknown = hole.copy()
    # 归一化卷积：由细到粗逐级填充，避免大空洞出现条纹
    for sigma in (2.0, 4.0, 8.0, 16.0, 32.0, 64.0):
        if not unknown.any():
            break
        wgt = (~unknown).astype(np.float32)
        num = cv2.GaussianBlur(filled * wgt[..., None], (0, 0), sigma)
        den = cv2.GaussianBlur(wgt, (0, 0), sigma)
        ok = unknown & (den > 0.02)
        filled[ok] = (num[ok] / den[ok][:, None])
        unknown &= ~ok
        log(f"[noroads] sigma={sigma} 剩余未填={int(unknown.sum())}")
    if unknown.any():
        filled[unknown] = np.array([200, 200, 200], np.float32)
    out = os.path.join(A, "atlas_noroads.jpg")
    cv2.imwrite(out, filled.astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 80])
    log(f"[noroads] saved {out} {os.path.getsize(out)/1e6:.2f} MB")

    # 判据：掩膜内外的「OSM 公路色」像素数（黄/橙/粉红描边与填充）
    def roadish(a):
        b, g, rr = a[..., 0].astype(int), a[..., 1].astype(int), a[..., 2].astype(int)
        return (rr > 190) & (g > 110) & (g < 215) & (b < 175) & (rr - b > 45)
    before = int((roadish(img) & hole).sum())
    after = int((roadish(filled.astype(np.uint8)) & hole).sum())
    log(f"[noroads] 掩膜内公路色像素 {before} -> {after}（应显著下降）")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    m = meta()
    if cmd in ("all", "sat"):
        build_sat(m)
    if cmd in ("all", "noroads"):
        build_noroads(m)
    log("DONE")
