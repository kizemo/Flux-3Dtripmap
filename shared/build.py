"""统一打包：把 regions/<code>/ 的区域数据 + shared/ 模板与运行时打包成单个自包含 HTML。

用法：
    python shared/build.py henan            # 输出 dist/henan/index.html
    python shared/build.py henan --out dist/henan/index.html

区域目录契约（regions/<code>/）：
    region.json (# 区域配置与文案；本脚本会校验 code 字段与目录名一致)
    spots.json  ({"meta":…, "tiers":{A..D}, "spots":[…]}，车程等数据源)
    assets/
        admin_region.json  (行政区划边界并集，注入 window.__REGION；旧名 region.json 已废弃)
        ranges.json        (可选；山系标注，注入 window.__RANGES)
        elev.json / atlas.jpg / atlas_clean.jpg / atlas_sat.jpg / mask.png / mask.json /
        roadmask.png / roads.json / places.json / road_labels.json / water_labels.json /
        water_region.json / ctrip.json / ctrip_poi.json / photos.json / sea.png（沿海区域才用）
        全国图（national）另有按等级拆分的路网资产 roads_motorway/trunk/primary/secondary.json
        与铁路资产 railways.json（N11，产物独立懒加载分片 data/rail.js，window.__RAIL）
"""
import argparse
import base64
import json
import os
import hashlib
import struct
import sys

SHARED = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SHARED)


def b64_file(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump_js(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def render_template(tpl, cfg, spots):
    tiers = spots.get("tiers", {})
    chips = []
    legend = []
    order = sorted(tiers.keys())
    for i, k in enumerate(order):
        t = tiers[k]
        chip_text = (t.get("name") or "").replace(" · ", " ")
        chips.append('<div class="chip" data-tier="%s"><i style="background:%s"></i>%s</div>' % (k, t["color"], chip_text))
        suffix = ""
        if len(order) > 1 and i == 0:
            suffix = " · 图钉最高"
        elif len(order) > 1 and i == len(order) - 1:
            suffix = " · 图钉最矮"
        legend.append('<div class="lg-row"><span class="lg-bar" style="background:%s"></span>%s%s</div>' % (t["color"], t["name"], suffix))
    vc = cfg.get("viewCity") or {}
    sw = "".join('<i style="background:%s"></i>' % c for c in cfg.get("elevSwatches", []))
    sc = "".join("<span>%s</span>" % s for s in cfg.get("elevScale", []))
    tiles = {
        "TITLE": cfg["title"],
        "DESC": cfg["desc"],
        "BRAND": cfg["brand"],
        "VIEW_CITY_LABEL": vc.get("label", ""),
        "VEX": ("%g" % cfg["vex"]),
        "VEX_TEXT": ("%.1f×" % cfg["vex"]),
        "SUBTITLE": cfg["subtitle"],
        "TIER_CHIPS": "\n      ".join(chips),
        "LEGEND_TIERS": "\n    ".join(legend),
        "HINTS_WATER": cfg["hints"]["water"],
        "HINTS_PEAK": cfg["hints"]["peak"],
        "ELEV_SWATCHES": sw,
        "ELEV_SCALE": sc,
        "MASK_NOTE": cfg["maskNote"],
        "ABOUT_HTML": "\n      ".join(cfg.get("about", [])),
    }
    for k, v in tiles.items():
        tok = "{{" + k + "}}"
        if tok not in tpl:
            print("!! 模板缺占位符:", tok)
        tpl = tpl.replace(tok, str(v))
    if "{{" in tpl:
        print("!! 模板仍有未替换占位符")
    return tpl


def _merge_roads(objs):
    """N8：把多个单等级路网资产合并为一个 roads 对象（段头 class index 重映射后拼接段体）。"""
    classes, labels, counts, srcs, tols = [], {}, {}, [], []
    blob = bytearray()
    segs = pts = 0
    for o in objs:
        m = o.get("meta", {}) or {}
        cls_list = m.get("classes") or []
        if m.get("source"):
            srcs.append(m.get("source"))
        if m.get("tol") is not None:
            tols.append(m.get("tol"))
        raw = base64.b64decode(o.get("data", "") or "")
        i, n = 0, len(raw)
        while i < n:
            if i + 12 > n:
                raise ValueError("roads blob truncated header @%d" % i)
            ci, cnt, x0, y0 = struct.unpack_from("<HHii", raw, i)
            seg_len = 12 + 4 * (cnt - 1)
            if cnt < 2 or i + seg_len > n:
                raise ValueError("roads blob bad segment @%d cnt=%d" % (i, cnt))
            old = cls_list[ci] if ci < len(cls_list) else str(ci)
            if old not in classes:
                classes.append(old)
                labels[old] = (m.get("labels") or {}).get(old, old)
                counts[old] = 0
            nci = classes.index(old)
            blob += struct.pack("<HHii", nci, cnt, x0, y0)
            blob += raw[i + 12:i + seg_len]
            counts[old] += 1
            segs += 1
            pts += cnt
            i += seg_len
    first = objs[0] if objs else {}
    meta = {
        "source": " + ".join(srcs),
        "classes": classes,
        "labels": labels,
        "quant": (first.get("meta") or {}).get("quant", 10000),
        "tol": min(tols) if tols else None,
        "segments": segs,
        "points": pts,
        "counts": counts,
    }
    return {"meta": meta, "bbox": first.get("bbox"), "data": base64.b64encode(bytes(blob)).decode()}


def _split_roads(obj, low_classes):
    """N10：把合并后的 roads 按等级拆成两个懒加载分片。
    high = 其余等级（motorway/trunk/primary，产物 roads.js，沿用 window.__ROADS），
    low = low_classes（secondary，产物 roads_low.js，window.__ROADS_LOW）。
    返回 (high_obj, low_obj)；没有 low 等级时 low_obj 为 None（保持单分片旧行为）。"""
    m = obj.get("meta", {}) or {}
    classes = list(m.get("classes") or [])
    raw = base64.b64decode(obj.get("data", "") or "")
    low_idx = [i for i, c in enumerate(classes) if c in low_classes]
    high_idx = [i for i, c in enumerate(classes) if c not in low_classes]
    if not low_idx or not high_idx:
        return obj, None

    def build(idx_list):
        cmap = {old: new for new, old in enumerate(idx_list)}
        out_cls = [classes[i] for i in idx_list]
        blob = bytearray()
        segs = pts = 0
        counts = {c: 0 for c in out_cls}
        i, n = 0, len(raw)
        while i < n:
            ci, cnt, x0, y0 = struct.unpack_from("<HHii", raw, i)
            seg_len = 12 + 4 * (cnt - 1)
            if ci in cmap:
                blob += struct.pack("<HHii", cmap[ci], cnt, x0, y0)
                blob += raw[i + 12:i + seg_len]
                counts[classes[ci]] += 1
                segs += 1
                pts += cnt
            i += seg_len
        meta = dict(m)
        meta["classes"] = out_cls
        meta["labels"] = {c: (m.get("labels") or {}).get(c, c) for c in out_cls}
        meta["counts"] = counts
        meta["segments"] = segs
        meta["points"] = pts
        return {"meta": meta, "bbox": obj.get("bbox"), "data": base64.b64encode(bytes(blob)).decode()}

    return build(high_idx), build(low_idx)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("code", help="区域代码（regions/<code>/ 的目录名）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--single", action="store_true", help="全国模式也强制单文件内联（默认分片数据包）")
    a = ap.parse_args()
    code = a.code
    RDIR = os.path.join(ROOT, "regions", code)
    A = os.path.join(RDIR, "assets")
    if not os.path.isdir(RDIR):
        sys.exit("缺区域目录: " + RDIR)

    cfg = load_json(os.path.join(RDIR, "region.json"))
    national = bool(cfg and cfg.get("mode") == "national")
    spots = load_json(os.path.join(RDIR, "spots.json"))
    if not cfg or (not spots and not national):
        sys.exit("缺 region.json 或 spots.json: " + RDIR)
    if national and not spots:
        spots = {"meta": {}, "tiers": {}, "spots": []}
    if cfg.get("code") != code:
        sys.exit("region.json 的 code=%r 与目录名 %r 不一致" % (cfg.get("code"), code))
    views = load_json(os.path.join(RDIR, "views.json"), []) if national else []

    tpl = open(os.path.join(SHARED, "index_template.html"), encoding="utf-8").read()
    css = open(os.path.join(SHARED, "app.css"), encoding="utf-8").read()
    app = open(os.path.join(SHARED, "app.js"), encoding="utf-8").read()
    three = open(os.path.join(SHARED, "vendor", "three.min.js"), encoding="utf-8").read()

    ranges_obj = load_json(os.path.join(A, "ranges.json"), {"ranges": []})
    ranges = ranges_obj.get("ranges", []) if isinstance(ranges_obj, dict) else ranges_obj
    photos = load_json(os.path.join(A, "photos.json"), {})
    elev = load_json(os.path.join(A, "elev.json"))
    region = load_json(os.path.join(A, "admin_region.json"), None) or load_json(os.path.join(A, "region.json"), None)
    if not elev or not region:
        sys.exit("缺 assets/elev.json 或 assets/admin_region.json: " + A)
    roads = load_json(os.path.join(A, "roads.json"), None)
    if roads is None and national:
        # N7/N8/N9/N10：全国图路网（高速+国道 z6、省道 z7、县道 z9 概览级）按等级分资产，构建期合并进同一 roads.js 懒加载，不进首屏
        parts = [x for x in (
            load_json(os.path.join(A, "roads_motorway.json"), None),
            load_json(os.path.join(A, "roads_trunk.json"), None),
            load_json(os.path.join(A, "roads_primary.json"), None),
            load_json(os.path.join(A, "roads_secondary.json"), None),
        ) if x]
        roads = _merge_roads(parts) if parts else None
    # N11：全国铁路（z8 概览级）单独成片 data/rail.js（window.__RAIL，懒加载），与公路分片互不影响
    # N13：优先读高铁/普速细分资产 railways_hsr.json（classes=[rail,hsr]），回退 N11 的 railways.json（仅 rail）
    rail = None
    if national:
        rail = load_json(os.path.join(A, "railways_hsr.json"), None) or load_json(os.path.join(A, "railways.json"), None)
    places = load_json(os.path.join(A, "places.json"), None)
    road_labels = load_json(os.path.join(A, "road_labels.json"), None)
    rail_labels = load_json(os.path.join(A, "rail_labels.json"), None) if national else None  # N14 铁路名称
    # N17：港澳局部高细节底图（切到对应视图时叠加）；单文件模式内联，分片模式也内联（合计 <100 KB）
    details = None
    if national:
        d_image = load_json(os.path.join(A, "hk_detail.json"), None)
        d_macao = load_json(os.path.join(A, "mo_detail.json"), None)
        if d_image or d_macao:
            details = {"xianggang": d_image, "aomen": d_macao}
    water_labels = load_json(os.path.join(A, "water_labels.json"), None)
    water_region = load_json(os.path.join(A, "water_region.json"), None)

    extra = ""
    sea_p = os.path.join(A, "sea.png")
    sea_js = ""
    if os.path.exists(sea_p):
        sea_js = "window.__SEA='data:image/png;base64," + b64_file(sea_p) + "';\n"
    mask_p = os.path.join(A, "mask.png")
    mask_js = ""
    if os.path.exists(mask_p):
        mask_js = "window.__MASK='data:image/png;base64," + b64_file(mask_p) + "';\n"
        mm = load_json(os.path.join(A, "mask.json"))
        if mm is not None:
            mask_js += "window.__MASKMETA=" + dump_js(mm) + ";\n"
    else:
        print("!! 缺 mask.png：退回运行时按行政区多边形生成遮罩")
    roadmask_p = os.path.join(A, "roadmask.png")
    roadmask_js = ""
    if os.path.exists(roadmask_p):
        roadmask_js = "window.__ROADMASK='data:image/png;base64," + b64_file(roadmask_p) + "';\n"

    ctrip_poi = load_json(os.path.join(A, "ctrip_poi.json"), None)
    ctrip = load_json(os.path.join(A, "ctrip.json"), None)
    ctrip_poi_js = "window.__CTRIPPOI=" + dump_js(ctrip_poi or {}) + ";\n" if ctrip_poi is not None else ""
    ctrip_js = "window.__CTRIP=" + dump_js(ctrip or {}) + ";\n" if ctrip is not None else ""

    atlas_path = os.path.join(A, "atlas.jpg")
    clean_path = os.path.join(A, "atlas_clean.jpg")
    sat_path = os.path.join(A, "atlas_sat.jpg")
    if os.path.exists(clean_path):
        clean_b64 = b64_file(clean_path)
        extra += "window.__ATLAS_CLEAN='data:image/jpeg;base64," + clean_b64 + "';\n"
        atlas_b64 = clean_b64
    else:
        print("!! 缺 atlas_clean.jpg：地图模式退回 atlas.jpg")
        atlas_b64 = b64_file(atlas_path)
    if os.path.exists(sat_path):
        extra += "window.__ATLAS_SAT='data:image/jpeg;base64," + b64_file(sat_path) + "';\n"
    else:
        print("!! 缺 atlas_sat.jpg：卫星模式不可用")

    ph = {}
    for s in spots["spots"]:
        rec = photos.get(s["id"])
        if not rec:
            continue
        fp = os.path.join(A, rec["file"])
        if os.path.exists(fp):
            ph[s["id"]] = {
                "data": "data:image/jpeg;base64," + b64_file(fp),
                "source": rec.get("source", ""), "sourceUrl": rec.get("sourceUrl", ""),
                "title": rec.get("title", ""), "w": rec.get("w"), "h": rec.get("h"),
            }

    meta_js = (
        "window.__CFG=" + dump_js(cfg) + ";\n"
        + ("window.__VIEWS=" + dump_js(views) + ";\n" if national else "")
    )
    details_js = ("window.__DETAILS=" + dump_js(details) + ";\n") if details is not None else ""
    data_js = (
        meta_js + details_js +
        "window.__SPOTS=" + dump_js(spots["spots"]) + ";\n"
        "window.__TIERS=" + dump_js(spots["tiers"]) + ";\n"
        "window.__PHOTOS=" + dump_js(ph) + ";\n"
        "window.__ATLAS='data:image/jpeg;base64," + atlas_b64 + "';\n"
        "window.__ELEV=" + dump_js(elev) + ";\n"
        "window.__REGION=" + dump_js(region) + ";\n"
        "window.__ROADS=" + dump_js(roads) + ";\n"
        + ("window.__RAIL=" + dump_js(rail) + ";\n" if rail is not None else "")
        + "window.__PLACES=" + dump_js(places) + ";\n"
        "window.__ROADLABELS=" + dump_js(road_labels) + ";\n"
        + ("window.__RAILABELS=" + dump_js(rail_labels) + ";\n" if rail_labels is not None else "")
        + "window.__WATERLABELS=" + dump_js(water_labels) + ";\n"
        "window.__WATERREGION=" + dump_js(water_region) + ";\n"
        "window.__RANGES=" + dump_js(ranges) + ";\n"
        + sea_js + mask_js + roadmask_js + ctrip_js + ctrip_poi_js + extra
    )

    out = render_template(tpl, cfg, spots)
    dst = a.out or os.path.join(ROOT, "dist", code, "index.html")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    out = out.replace("/*CSS*/", css)
    if national and not a.single:
        # 方案 A：壳 HTML（CSS + THREE + APP + 元数据）+ data/*.js 分片数据包
        ddir = os.path.join(os.path.dirname(dst), "data")
        os.makedirs(ddir, exist_ok=True)
        base_js = ""
        if os.path.exists(clean_path):
            base_js += "window.__ATLAS_CLEAN='data:image/jpeg;base64," + clean_b64 + "';\n"
        base_js += "window.__ATLAS='data:image/jpeg;base64," + atlas_b64 + "';\n"
        if os.path.exists(sat_path):
            base_js += "window.__ATLAS_SAT='data:image/jpeg;base64," + b64_file(sat_path) + "';\n"
        # N17：港澳局部高细节底图（window.__DETAILS）随首屏 base.js 注入，切到对应视图时启用
        base_js += details_js
        chunks = [
            ("region.js", "window.__REGION=" + dump_js(region) + ";\n"),
            ("elev.js", "window.__ELEV=" + dump_js(elev) + ";\n"),
            ("base.js", base_js),
        ]
        extra_js = sea_js + mask_js + roadmask_js + ctrip_js + ctrip_poi_js
        # N10：县道（secondary）单独成片 roads_low.js（z9 数据 6.8 MB，与高速/国道/省道合并会超 8 MB 单层预算）；
        # 无 secondary 资产时保持单分片 roads.js 旧行为
        shard_defs = []
        if roads is not None:
            high_obj, low_obj = _split_roads(roads, {"secondary"})
            shard_defs.append(("roads.js", "window.__ROADS=" + dump_js(high_obj) + ";\n"))
            if low_obj is not None:
                shard_defs.append(("roads_low.js", "window.__ROADS_LOW=" + dump_js(low_obj) + ";\n"))
        # N11：铁路独立分片 rail.js（懒加载，window.__RAIL），与公路分片互不影响
        if rail is not None:
            shard_defs.append(("rail.js", "window.__RAIL=" + dump_js(rail) + ";\n"))
        opt = [
            ("spots.js", os.path.exists(os.path.join(RDIR, "spots.json")),
             "window.__SPOTS=" + dump_js(spots["spots"]) + ";\n"
             "window.__TIERS=" + dump_js(spots["tiers"]) + ";\n"
             "window.__PHOTOS=" + dump_js(ph) + ";\n"),
            ("places.js", places is not None, "window.__PLACES=" + dump_js(places) + ";\n"),
            ("roadlabels.js", road_labels is not None, "window.__ROADLABELS=" + dump_js(road_labels) + ";\n"),
            ("railabels.js", rail_labels is not None, "window.__RAILABELS=" + dump_js(rail_labels) + ";\n"),
            ("waterlabels.js", water_labels is not None, "window.__WATERLABELS=" + dump_js(water_labels) + ";\n"),
            ("waterregion.js", water_region is not None, "window.__WATERREGION=" + dump_js(water_region) + ";\n"),
            ("ranges.js", bool(ranges), "window.__RANGES=" + dump_js(ranges) + ";\n"),
            ("extra.js", bool(extra_js), extra_js),
        ]
        for fn, ok, js in opt:
            if ok:
                chunks.append((fn, js))
        chunks.extend(shard_defs)
        names = set()
        for fn, js in chunks:
            names.add(fn)
            with open(os.path.join(ddir, fn), "w", encoding="utf-8") as f:
                f.write(js)
        for fn in os.listdir(ddir):
            if fn.endswith(".js") and fn not in names:
                os.remove(os.path.join(ddir, fn))
        # N7：roads.js 单独懒加载（window.__ROADS_URL），national split 的 <script> 标签里排除它
        # N10：roads_low.js（县道分片）同样懒加载（window.__ROADS_LOW_URL），由运行时按 LOD 按需拉取
        # 2026-12-21：分片线上带 30 天 Cache-Control，URL 追加内容哈希 ?v=<sha8> 防旧分片与新壳错配
        def _vq(js):
            return hashlib.sha256(js.encode("utf-8")).hexdigest()[:8]
        LAZY = ("roads.js", "roads_low.js", "rail.js")
        meta_js_split = meta_js
        shard_vq = {}
        for fn, js in chunks:
            if fn in LAZY:
                shard_vq[fn] = "?v=" + _vq(js)
        if roads is not None:
            # 合并后的完整元数据（拆片前，含全部等级）写入壳：图例/统计在县道分片未加载时也完整
            meta_js_split += "window.__ROADS_META=" + dump_js(roads["meta"]) + ";\n"
            meta_js_split += "window.__ROADS_URL='data/roads.js%s';\n" % shard_vq.get("roads.js", "")
            if "roads_low.js" in shard_vq:
                meta_js_split += "window.__ROADS_LOW_URL='data/roads_low.js%s';\n" % shard_vq["roads_low.js"]
        if rail is not None:
            # N11：铁路分片元数据与 URL 写入壳（图例行在 rail.js 未加载时也能显示段数）
            meta_js_split += "window.__RAIL_META=" + dump_js(rail["meta"]) + ";\n"
            meta_js_split += "window.__RAIL_URL='data/rail.js%s';\n" % shard_vq.get("rail.js", "")
        tags = "<script>" + meta_js_split + "</script>\n" + "\n".join(
            '<script src="data/%s?v=%s"></script>' % (fn, _vq(js)) for fn, js in chunks if fn not in LAZY)
        out = out.replace("<script>/*DATA*/</script>", tags)
        out = out.replace("/*THREE*/", three).replace("/*APP*/", app)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(out)
        print("written (national split):", dst, round(os.path.getsize(dst) / 1e6, 2), "MB",
              "| data", len(chunks), "files",
              round(sum(os.path.getsize(os.path.join(ddir, fn)) for fn in names) / 1e6, 2), "MB",
              "| views", len(views), "| regions", len(region.get("units", [])),
              "| clean", os.path.exists(clean_path), "| sat", os.path.exists(sat_path))
        return
    out = out.replace("/*DATA*/", data_js).replace("/*THREE*/", three).replace("/*APP*/", app)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(out)
    print("written:", dst, round(os.path.getsize(dst) / 1e6, 2), "MB",
          "| region", code, "| spots", len(spots["spots"]), "| photos", len(ph),
          "| regions", len(region.get("units", [])),
          "| roads", bool(roads), "| places", bool(places),
          "| rlab", bool(road_labels), "| wlab", bool(water_labels),
          "| clean", os.path.exists(clean_path), "| sat", os.path.exists(sat_path),
          "| mask", os.path.exists(mask_p), "| sea", os.path.exists(sea_p), "| ranges", len(ranges))


if __name__ == "__main__":
    main()
