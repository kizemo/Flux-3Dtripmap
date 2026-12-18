"""r91 诊断（一次性取齐）：需求 3 错误山名 + 需求 4 边缘区域缺失。

输出 build/_r91_diag.txt
"""
import base64
import json
import os
import re
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")
OUT = []


def p(*a):
    s = " ".join(str(x) for x in a)
    OUT.append(s)


elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
LON0, LON1 = elev["lon_left"], elev["lon_right"]
LAT_TOP, LAT_BOT = elev["lat_top"], elev["lat_bot"]
GW, GH, ESC = elev["grid_w"], elev["grid_h"], elev["scale"]
raw = base64.b64decode(elev["data"].replace("\n", "").replace(" ", ""))
EL = list(raw)
p("高程网格 lon %.4f..%.4f lat %.4f..%.4f grid %dx%d scale %g bytes=%d" %
  (LON0, LON1, LAT_TOP, LAT_BOT, GW, GH, ESC, len(EL)))

spots = json.load(open(os.path.join(ROOT, "data", "spots.json"), encoding="utf-8"))["spots"]
places = json.load(open(os.path.join(A, "places.json"), encoding="utf-8"))["items"]
p("spots=%d places=%d" % (len(spots), len(places)))
p("places 样例: %s" % json.dumps(places[0], ensure_ascii=False)[:220])


def uv_of(lon, lat):
    # 与 app.js 一致：u 线性于 lon，v 用墨卡托
    import math
    mercY = lambda la: math.log(math.tan(math.pi / 4 + la * math.pi / 360))
    u = ((lon + 180) / 360 - (LON0 + 180) / 360) / ((LON1 + 180) / 360 - (LON0 + 180) / 360)
    v = (0.5 - mercY(lat) / (2 * math.pi) - (0.5 - mercY(LAT_TOP) / (2 * math.pi))) / \
        ((0.5 - mercY(LAT_BOT) / (2 * math.pi)) - (0.5 - mercY(LAT_TOP) / (2 * math.pi)))
    return u, v


def lonlat_of(u, v):
    import math
    mercY = lambda la: math.log(math.tan(math.pi / 4 + la * math.pi / 360))
    latFromMercY = lambda m: (2 * math.atan(math.exp(m)) - math.pi / 2) * 180 / math.pi
    lon = LON0 + (LON1 - LON0) * u
    lat = latFromMercY(mercY(LAT_TOP) + v * (mercY(LAT_BOT) - mercY(LAT_TOP)))
    return lon, lat


def elev_at_uv(u, v):
    u = min(max(u, 0.0), 1.0)
    v = min(max(v, 0.0), 1.0)
    i = min(GW - 2, max(0, int(u * (GW - 1))))
    j = min(GH - 2, max(0, int(v * (GH - 1))))
    fx = u * (GW - 1) - i
    fy = v * (GH - 1) - j

    def at(a, b):
        return EL[b * GW + a]
    return ((at(i, j) * (1 - fx) + at(i + 1, j) * fx) * (1 - fy) +
            (at(i, j + 1) * (1 - fx) + at(i + 1, j + 1) * fx) * fy)


def elev_at(lon, lat):
    u, v = uv_of(lon, lat)
    return elev_at_uv(u, v)


# ---------- 遮罩 ----------
try:
    from PIL import Image
    mk = Image.open(os.path.join(A, "mask.png")).convert("L")
    MW, MH = mk.size

    def mask_at(lon, lat):
        u, v = uv_of(lon, lat)
        x = min(MW - 1, max(0, int(u * (MW - 1))))
        y = min(MH - 1, max(0, int(v * (MH - 1))))
        return mk.getpixel((x, y)) / 255.0
    p("mask.png %dx%d 可读" % (MW, MH))
except Exception as e:
    MW = MH = 0
    p("!! mask 读取失败:", e)

    def mask_at(lon, lat):
        return -1

# ---------- 目标市县锚点 ----------
TARGET = ["丽水市", "景宁畲族自治县", "龙泉市", "庆元县", "瑞安市", "台州市", "温岭市",
          "玉环市", "铅山县", "玉山县", "横峰县", "婺源县",
          "合肥市", "庐江县", "定远县", "凤阳县", "盱眙县"]
if places and isinstance(places[0], (list, tuple)):
    # items: [id, lon, lat, name, level]
    places = [{"id": it[0], "lon": it[1], "lat": it[2], "name": it[3], "lv": it[4] if len(it) > 4 else 0}
              for it in places]
p("places 归一化样例: %s" % json.dumps(places[:3], ensure_ascii=False)[:300])
by_name = collections.defaultdict(list)
for it in places:
    by_name[it.get("name")].append(it)
p("\n== 需求 4：目标市县在 places（地名层）里的锚点 ==")
anchors = {}
for t in TARGET:
    hits = by_name.get(t, [])
    if not hits:
        hits = by_name.get(t.replace("市", "").replace("县", "").replace("畲族自治县", ""), [])
    if hits:
        a = hits[0]
        anchors[t] = (a.get("lon"), a.get("lat"))
        p("  %-12s -> lon=%.3f lat=%.3f (字段 %s)" % (t, a.get("lon"), a.get("lat"), list(a.keys())))
    else:
        p("  %-12s -> places 无此地名" % t)

# ---------- 各地县 1° 邻域内的景点 / 峰 ----------
R = 0.55   # 度
p("\n== 需求 4：各目标市县邻域(±%.2f°)内的景点数 / 候选峰数 ==" % R)


def count_in(lon0, lat0, r=R):
    n = 0
    for s in spots:
        if abs(s["lon"] - lon0) <= r and abs(s["lat"] - lat0) <= r:
            n += 1
    return n


# 峰：≥700m 局部极大值
peaks = []
for j in range(1, GH - 1):
    for i in range(1, GW - 1):
        v0 = EL[j * GW + i]
        if v0 * ESC < 700:
            continue
        ok = True
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                if not di and not dj:
                    continue
                if EL[(j + dj) * GW + (i + di)] > v0:
                    ok = False
                    break
            if not ok:
                break
        if not ok:
            continue
        u, v = i / (GW - 1), j / (GH - 1)
        peaks.append((u, v, elev_at_uv(u, v)))
p("全图 ≥700m 局部极大值峰数: %d" % len(peaks))

for t, (lon, lat) in anchors.items():
    nsp = count_in(lon, lat)
    npk = 0
    for (u, v, h) in peaks:
        plon, plat = lonlat_of(u, v)
        if abs(plon - lon) <= R and abs(plat - lat) <= R:
            npk += 1
    u, v = uv_of(lon, lat)
    p("  %-12s 景点=%-4d 候选峰=%-3d u=%.3f v=%.3f elev=%4dm mask=%.2f" %
      (t, nsp, npk, u, v, elev_at(lon, lat), mask_at(lon, lat)))

# 边缘闸门统计
edge_hi = [pk for pk in peaks if not (0.05 <= pk[0] <= 0.95 and 0.05 <= pk[1] <= 0.95)]
p("边缘 5%% 带内被丢弃的候选峰: %d / %d" % (len(edge_hi), len(peaks)))

# ---------- 需求 3 ----------
MOUNTAIN_TAG = re.compile(r"名山|森林公园|丹霞|山岳|地质公园")
MOUNTAIN_NAME = re.compile(r"[山岭峰]")
END_OK = re.compile(r"[山峰岭]$")
p("\n== 需求 3：现「山名标签」候选（= 会被 buildPeakLabels 标名的山区景区）==")
cand = []
for s in spots:
    tag_ok = bool(MOUNTAIN_TAG.search(s.get("tag") or ""))
    name_ok = bool(MOUNTAIN_NAME.search(s.get("name") or ""))
    if not (tag_ok or name_ok):
        continue
    el = elev_at(s["lon"], s["lat"])
    if tag_ok or (name_ok and el >= 150):
        cand.append((s, el, tag_ok))
p("候选总数: %d" % len(cand))
good = [c for c in cand if END_OK.search((c[0].get("name") or "").strip())]
bad = [c for c in cand if not END_OK.search((c[0].get("name") or "").strip())]
p("名字以「山峰岭」结尾（正确）: %d；不结尾（可疑）: %d" % (len(good), len(bad)))
p("--- 可疑清单（按海拔降序，最多 120 条）---")
for s, el, tag_ok in sorted(bad, key=lambda x: -x[1])[:120]:
    p("  %-24s city=%-6s tag=%-12s elev=%-5d tagHit=%s" %
      (s.get("name"), s.get("city"), (s.get("tag") or "")[:12], el, tag_ok))
p("--- 可疑清单里 tag 命中（名山/森林公园/丹霞/山岳/地质公园）的 ---")
for s, el, tag_ok in sorted(bad, key=lambda x: -x[1]):
    if tag_ok:
        p("  %-24s city=%-6s tag=%s elev=%d" % (s.get("name"), s.get("city"), s.get("tag"), el))
p("--- 名字以「山峰岭」结尾但海拔 <150m（现在被过滤）---")
n = 0
for s, el, tag_ok in cand:
    if END_OK.search((s.get("name") or "").strip()) and el < 150:
        n += 1
        if n <= 40:
            p("  %-24s city=%-6s elev=%d tag=%s" % (s.get("name"), s.get("city"), el, s.get("tag")))
p("  共 %d 个" % n)
p("--- 名字以「山峰岭」结尾但海拔 150~700m（现在也不标，附近无 ≥700m 峰）---")
n = 0
for s, el, tag_ok in cand:
    nm = (s.get("name") or "").strip()
    if END_OK.search(nm) and 150 <= el < 700:
        n += 1
p("  共 %d 个" % n)

with open(os.path.join(ROOT, "build", "_r91_diag.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
print("written build/_r91_diag.txt  lines=%d" % len(OUT))
