# -*- coding: utf-8 -*-
"""N20 门禁：区域全景按钮 / 上海周边遮罩外景点收窄 / 港澳全景榜单 / 麦理浩径（景点 + 路线）。

检查：
  1) 资产 hkmo_rankings.json：4 榜单 / 28 精选景点 / 引用完整 / 坐标合法
  2) 资产 hk_trails.json：10 段 / 1087 点 / 官方 100.0 km / 几何 ≈100.98 km / 坐标在香港 bbox
  3) spots.json：7809 站、hkmo_rank 28 条、被替代 3 条已移除、hk-217 麦理浩径 + 别名
  4) views.json：sh 视图 filter.provCities（江西只留上饶）；按 filter 计算的可见数 = 2872
  5) 构建产物 dist/cn：壳内 __HKMO_RANKINGS / __TRAILS_META / __TRAILS_URL(?v=)、trails.js 分片懒加载
  6) 源码：app.js（viewAll 留在当前区域、viewHit provCities、rankHit、ROAD_STYLE.trail、ensureTrails）、
     build.py（LAZY 含 trails.js）、make_cn_assets.py（provCities）

用法：python -X utf8 reports/check_n20.py
"""
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "regions", "cn", "assets")
DIST = os.path.join(ROOT, "dist", "cn")
results = []


def ck(name, cond, extra=""):
    ok = bool(cond)
    results.append((name, ok, extra))
    print(("PASS" if ok else "FAIL") + " | " + name + (" | " + str(extra) if extra else ""))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def hav(lon1, lat1, lon2, lat2):
    la1, lo1, la2, lo2 = map(math.radians, [lat1, lon1, lat2, lon2])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def main():
    # ---------- 1. 榜单资产 ----------
    rp = os.path.join(A, "hkmo_rankings.json")
    ck("资产存在 hkmo_rankings.json", os.path.exists(rp), os.path.getsize(rp) if os.path.exists(rp) else "missing")
    rk = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    rmeta = rk.get("meta", {})
    rankings = rk.get("rankings", [])
    rspots = rk.get("spots", [])
    ck("rankings=4 / 精选景点=28", len(rankings) == 4 and len(rspots) == 28,
       [len(rankings), len(rspots)])
    ck("榜单 id 与站点数（hk-must 16 / hk-family 8 / hk-outdoor 8 / mo-must 12）",
       [(r["id"], len(r["spots"])) for r in rankings] ==
       [("hk-must", 16), ("hk-family", 8), ("hk-outdoor", 8), ("mo-must", 12)],
       [(r["id"], len(r["spots"])) for r in rankings])
    ck("zoomAllFactor=0.62 / defaults 港澳齐全",
       rmeta.get("zoomAllFactor") == 0.62 and
       rmeta.get("defaults") == {"xianggang": "hk-must", "aomen": "mo-must"},
       [rmeta.get("zoomAllFactor"), rmeta.get("defaults")])
    ck("来源注明参考公开榜单 + OSM 校核（未抓取携程数据）",
       any("携程" in s for s in rmeta.get("sources", [])) and any("OpenStreetMap" in s for s in rmeta.get("sources", [])),
       rmeta.get("sources"))
    cids = {s["id"] for s in rspots}
    ck("精选景点 id 唯一且香港 19 / 澳门 9",
       len(cids) == 28 and sum(1 for s in rspots if s["prov"] == "xianggang") == 19 and
       sum(1 for s in rspots if s["prov"] == "aomen") == 9,
       [sum(1 for s in rspots if s["prov"] == p) for p in ("xianggang", "aomen")])
    ck("精选景点口径：level 空 / lvConf=low / tier=A / srcRegion=hkmo_rank",
       all(s["level"] == "" and s["lvConf"] == "low" and s["tier"] == "A" and s["srcRegion"] == "hkmo_rank"
           for s in rspots), "ok")
    ck("精选景点坐标在香港/澳门 bbox",
       all((113.84 <= s["lon"] <= 114.44 and 22.15 <= s["lat"] <= 22.57) if s["prov"] == "xianggang"
           else (113.52 <= s["lon"] <= 113.62 and 22.10 <= s["lat"] <= 22.23) for s in rspots), "ok")

    # ---------- 2. 麦理浩径路线资产 ----------
    tp = os.path.join(A, "hk_trails.json")
    ck("资产存在 hk_trails.json", os.path.exists(tp), os.path.getsize(tp) if os.path.exists(tp) else "missing")
    tr = json.load(open(tp, encoding="utf-8")) if os.path.exists(tp) else {}
    tmeta = tr.get("meta", {})
    trails = tr.get("trails", [])
    ck("trails=1（maclehose 麦理浩径）/ 10 段 / 1087 点",
       len(trails) == 1 and trails[0]["id"] == "maclehose" and len(trails[0]["sections"]) == 10 and
       tmeta.get("points") == 1087, [len(trails), tmeta.get("points")])
    ck("官方全程 100.0 km / 几何里程 ≈100.98 km（±0.1）",
       tmeta.get("lengthKm") == 100.0 and abs(tmeta.get("geomKm", 0) - 100.98) <= 0.1,
       [tmeta.get("lengthKm"), tmeta.get("geomKm")])
    secs = trails[0]["sections"] if trails else []
    ck("10 段编号 1..10、官方里程合计 100.0 km、各段几何 4–17 km",
       [s["no"] for s in secs] == list(range(1, 11)) and
       abs(sum(s["lengthKm"] for s in secs) - 100.0) < 1e-6 and
       all(4.0 <= s["geomKm"] <= 17.0 for s in secs),
       [round(s["geomKm"], 2) for s in secs])
    pts_all = [c for s in secs for ch in s["chains"] for c in ch]
    lons, lats = pts_all[0::2], pts_all[1::2]
    ck("路线坐标落在香港 bbox（113.84–114.44, 22.15–22.57）",
       min(lons) >= 113.84 and max(lons) <= 114.44 and min(lats) >= 22.15 and max(lats) <= 22.57,
       [round(min(lons), 4), round(max(lons), 4), round(min(lats), 4), round(max(lats), 4)])
    ck("起点北潭涌 / 终点屯门（首尾点）",
       hav(pts_all[0], pts_all[1], 114.3238, 22.4000) < 1.5 and
       hav(pts_all[-2], pts_all[-1], 113.9779, 22.3952) < 1.5,
       [[pts_all[0], pts_all[1]], [pts_all[-2], pts_all[-1]]])
    ck("每段至少 1 条链、每条链偶数个坐标（≥4）",
       all(len(s["chains"]) >= 1 and all(len(ch) >= 4 and len(ch) % 2 == 0 for ch in s["chains"]) for s in secs), "ok")
    ck("来源注明 OSM route=hiking / ODbL",
       "OpenStreetMap" in tmeta.get("source", "") and "ODbL" in tmeta.get("source", "") and
       "hiking" in tmeta.get("source", ""), tmeta.get("source", "")[:80])

    # ---------- 3. spots.json ----------
    sd = json.load(open(os.path.join(ROOT, "regions", "cn", "spots.json"), encoding="utf-8"))
    spots = sd["spots"]
    by = {s["id"]: s for s in spots}
    ck("spots.json 总数 7809（N16 7772 - 3 替代 + 28 精选 + N29 开封古迹 12）", len(spots) == 7809, len(spots))
    ck("srcRegion=hkmo_rank 28 条、hkmo_tw 248 条、香港 78 / 澳门 32",
       sum(1 for s in spots if s.get("srcRegion") == "hkmo_rank") == 28 and
       sum(1 for s in spots if s.get("srcRegion") == "hkmo_tw") == 248 and
       sum(1 for s in spots if s.get("prov") == "xianggang") == 78 and
       sum(1 for s in spots if s.get("prov") == "aomen") == 32,
       [sum(1 for s in spots if s.get("prov") == p) for p in ("xianggang", "aomen")])
    ck("被替代 3 条已移除（hk-007 / hk-056 / mo-001）并记入 meta.hkmoRank.superseded",
       all(x not in by for x in ("hk-007", "hk-056", "mo-001")) and
       [x["id"] for x in sd["meta"]["hkmoRank"]["superseded"]] == ["hk-007", "hk-056", "mo-001"] and
       [x["replacedBy"] for x in sd["meta"]["hkmoRank"]["superseded"]] == ["hk-202", "hk-201", "mo-205"],
       sd["meta"]["hkmoRank"]["superseded"])
    ck("榜单引用的景点全部在 spots.json 内且省份一致",
       all(sid in by and by[sid]["prov"] == r["prov"] for r in rankings for sid in r["spots"]), "ok")
    ck("精选 28 条全部并入 spots.json（id/名称一致）",
       all(s["id"] in by and by[s["id"]]["name"] == s["name"] for s in rspots), "ok")
    h217 = by.get("hk-217", {})
    ck("hk-217 麦理浩径：别名含 麦里浩径 / 麥理浩徑 / MacLehose Trail / 徒步",
       h217.get("name") == "麦理浩径" and
       all(x in (h217.get("q") or []) for x in ("麦里浩径", "麥理浩徑", "MacLehose Trail", "徒步")),
       h217.get("q"))
    ck("hk-217 属于 hk-must 与 hk-outdoor 榜单",
       all(any(sid == "hk-217" for sid in next(r for r in rankings if r["id"] == rid)["spots"])
           for rid in ("hk-must", "hk-outdoor")), "ok")

    # ---------- 4. views.json：上海周边遮罩外景点收窄 ----------
    views = json.load(open(os.path.join(ROOT, "regions", "cn", "views.json"), encoding="utf-8"))
    sh = next(v for v in views if v["code"] == "sh")
    flt = sh.get("filter") or {}
    ck("sh 视图 filter.provCities = {jiangxi:[上饶]}",
       flt.get("provCities") == {"jiangxi": ["上饶"]}, flt.get("provCities"))
    ck("sh 视图 provinces 仍为沪苏浙皖赣五省", flt.get("provinces") == ["sh", "jiangsu", "zhejiang", "anhui", "jiangxi"],
       flt.get("provinces"))

    def view_hit(s, f):
        if f.get("provinces") and s["prov"] not in f["provinces"]:
            return False
        pc = f.get("provCities") or {}
        cs = pc.get(s["prov"])
        if cs and s["city"] not in cs:
            return False
        return True

    vis = [s for s in spots if view_hit(s, flt)]
    ck("sh 视图按 filter 可见 = 2872（3036 - 江西非上饶 164）", len(vis) == 2872, len(vis))
    ck("sh 视图内江西站点全部是上饶（53 站）",
       all(s["city"] == "上饶" for s in vis if s["prov"] == "jiangxi") and
       sum(1 for s in vis if s["prov"] == "jiangxi") == 53,
       sum(1 for s in vis if s["prov"] == "jiangxi"))
    ck("views.json 为 36 个视图（all + sh + shanghai + 33 省级，N24 新增上海）", len(views) == 36, len(views))
    hk = next(v for v in views if v["code"] == "xianggang")
    mo = next(v for v in views if v["code"] == "aomen")
    ck("港澳视图 filter 不变（仅本省）", hk["filter"] == {"provinces": ["xianggang"]} and
       mo["filter"] == {"provinces": ["aomen"]}, [hk["filter"], mo["filter"]])

    # ---------- 5. 构建产物 dist/cn ----------
    shell = read(os.path.join(DIST, "index.html"))
    ck("壳内注入 __HKMO_RANKINGS（含 4 榜单 / 不含 spots 明细）",
       "window.__HKMO_RANKINGS=" in shell and '"hk-must"' in shell and '"mo-must"' in shell and
       '"srcRegion":"hkmo_rank"' not in shell[:shell.find("window.__HKMO_RANKINGS") + 40000], "ok")
    ck("壳内注入 __TRAILS_META（10 段分段里程，无 chains 几何）",
       "window.__TRAILS_META=" in shell and '"sectionCount":10' in shell and '"chains"' not in
       shell[shell.find("window.__TRAILS_META"):shell.find("window.__TRAILS_META") + 8000], "ok")
    m = re.search(r"window\.__TRAILS_URL='(data/trails\.js\?v=[0-9a-f]{8})';", shell)
    ck("__TRAILS_URL 带内容哈希 ?v=", bool(m), m.group(1) if m else "missing")
    tp2 = os.path.join(DIST, "data", "trails.js")
    ck("分片 data/trails.js 存在且 ~22 KB", os.path.exists(tp2) and 15000 < os.path.getsize(tp2) < 40000,
       os.path.getsize(tp2) if os.path.exists(tp2) else "missing")
    if os.path.exists(tp2):
        ck("trails.js 为 window.__TRAILS=… 且含 maclehose 10 段",
           read(tp2).startswith("window.__TRAILS=") and '"id":"maclehose"' in read(tp2) and
           read(tp2).count('"chains"') == 10, read(tp2).count('"chains"'))
    eager = re.findall(r'<script src="data/([a-z_]+\.js)', shell)
    ck("trails.js 不在首屏 <script> 标签（懒加载）", "trails.js" not in eager, eager)
    # N22：海域场 sea.png 注入 extra.js；N25：全国地名 places.js 作为首屏分片（省市县镇分级显示）
    ck("首屏脚本为 10 个分片（N22 extra.js 海域场 + N25 places.js 全国地名）",
       len(eager) == 10 and "extra.js" in eager and "places.js" in eager
       and not any(x.startswith("vdetail_") for x in eager), eager)
    if os.path.exists(tp2) and m:
        v = m.group(1).split("?v=")[1]
        h = re.search(r"trails\.js\?v=([0-9a-f]{8})", shell)
        ck("trails.js 版本哈希与壳一致", bool(h) and h.group(1) == v, [v, h.group(1) if h else ""])

    # ---------- 6. 源码要点 ----------
    app = read(os.path.join(ROOT, "shared", "app.js"))
    _i_va = app.index("document.getElementById('viewAll')")
    _i_vs = app.index("document.getElementById('viewSH')")
    _va_block = app[_i_va:_i_vs]   # N21：viewSH 改为「全国」按钮（applyView('all')），断言只看 viewAll 处理块
    ck("app.js：「全景」按钮不再写死 applyView('all')（改为当前区域视图）",
       "applyView(currentView ? currentView.code : 'all', {})" in _va_block and
       "applyView('all', {})" not in _va_block, "ok")
    ck("app.js：viewHit 支持 filter.provCities",
       "if (f.provCities) {" in app and "cs.indexOf(s.city) < 0" in app, "ok")
    ck("app.js：榜单筛选（rankActive / rankHit / RANK_ALL_FACTOR / 放大自动全显）",
       all(x in app for x in ("function rankActive()", "function rankHit(s)", "RANK_ALL_FACTOR",
                              "dist <= state.viewDist * RANK_ALL_FACTOR", "function setRankFilter(id)")), "ok")
    ck("app.js：徒步路线图层（ROAD_STYLE.trail / buildTrails / ensureTrails / setTrail）",
       all(x in app for x in ("trail:     { color: '#0b6b3a'", "function buildTrails(src)", "function ensureTrails(cb)",
                              "function setTrail(on)", "trailGroup.visible = trailShow")), "ok")
    ck("app.js：详情面板含路线分段（trailForSpot / d-trail-row）",
       "function trailForSpot(id)" in app and "d-trail-row" in app, "ok")
    bd = read(os.path.join(ROOT, "shared", "build.py"))
    ck("build.py：LAZY 含 trails.js 且注入 __HKMO_RANKINGS / __TRAILS_META / __TRAILS_URL",
       '"trails.js"' in bd and "__HKMO_RANKINGS=" in bd and "__TRAILS_META=" in bd and "__TRAILS_URL=" in bd, "ok")
    mk = read(os.path.join(ROOT, "build_cn", "make_cn_assets.py"))
    ck("make_cn_assets.py gen_views 同步写入 sh provCities",
       '"provCities": {"jiangxi": ["上饶"]}' in mk, "ok")
    ck("构建脚本存在 make_cn_hk_trails.py / make_cn_hkmo_rankings.py / merge_hkmo_rankings.py",
       all(os.path.exists(os.path.join(ROOT, "build_cn", f)) for f in
           ("make_cn_hk_trails.py", "make_cn_hkmo_rankings.py", "merge_hkmo_rankings.py")), "ok")

    fails = [r for r in results if not r[1]]
    print("\n=== N20 CHECK: %d/%d PASS ===" % (len(results) - len(fails), len(results)))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
