"""河南版打包：把 build_hn/assets 的底图图集、高程网格、景点数据与 three.js 打包成单个自包含 HTML。
输出：<repo>/hntripmap.html
"""
import base64
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build_hn")
A = os.path.join(B, "assets")


def b64_file(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def main():
    tpl = open(os.path.join(B, "index_template.html"), encoding="utf-8").read()
    css = open(os.path.join(B, "app.css"), encoding="utf-8").read()
    app = open(os.path.join(B, "app.js"), encoding="utf-8").read()
    three = open(os.path.join(B, "vendor", "three.min.js"), encoding="utf-8").read()

    spots = json.load(open(os.path.join(ROOT, "data_hn", "spots.json"), encoding="utf-8"))
    ranges_p = os.path.join(ROOT, "data_hn", "ranges.json")
    ranges_obj = json.load(open(ranges_p, encoding="utf-8")) if os.path.exists(ranges_p) else {"ranges": []}
    ranges = ranges_obj.get("ranges", []) if isinstance(ranges_obj, dict) else ranges_obj
    photos_p = os.path.join(A, "photos.json")
    photos = json.load(open(photos_p, encoding="utf-8")) if os.path.exists(photos_p) else {}
    elev = json.load(open(os.path.join(A, "elev.json"), encoding="utf-8"))
    region = json.load(open(os.path.join(A, "region.json"), encoding="utf-8"))
    roads_p = os.path.join(A, "roads.json")
    places_p = os.path.join(A, "places.json")
    roads = json.load(open(roads_p, encoding="utf-8")) if os.path.exists(roads_p) else None
    places = json.load(open(places_p, encoding="utf-8")) if os.path.exists(places_p) else None
    rlab_p = os.path.join(A, "road_labels.json")
    road_labels = json.load(open(rlab_p, encoding="utf-8")) if os.path.exists(rlab_p) else None
    wlab_p = os.path.join(A, "water_labels.json")
    water_labels = json.load(open(wlab_p, encoding="utf-8")) if os.path.exists(wlab_p) else None
    wreg_p = os.path.join(A, "water_region.json")
    water_region = json.load(open(wreg_p, encoding="utf-8")) if os.path.exists(wreg_p) else None
    atlas_path = os.path.join(A, "atlas.jpg")
    clean_path = os.path.join(A, "atlas_clean.jpg")
    sat_path = os.path.join(A, "atlas_sat.jpg")
    extra = ""

    sea_p = os.path.join(A, "sea.png")          # 河南为内陆省：无海域资产，不注入 __SEA
    mask_p = os.path.join(A, "mask.png")
    mask_js = ""
    if os.path.exists(mask_p):
        mask_js = "window.__MASK='data:image/png;base64," + b64_file(mask_p) + "';\n"
        mm_p = os.path.join(A, "mask.json")
        if os.path.exists(mm_p):
            mask_js += ("window.__MASKMETA=" + json.dumps(json.load(open(mm_p, encoding="utf-8")),
                       ensure_ascii=False, separators=(",", ":")) + ";\n")
    else:
        print("!! 缺 mask.png：退回运行时按行政区多边形生成遮罩")
    roadmask_p = os.path.join(A, "roadmask.png")
    roadmask_js = ""
    if os.path.exists(roadmask_p):
        roadmask_js = "window.__ROADMASK='data:image/png;base64," + b64_file(roadmask_p) + "';\n"

    ctrip_poi_p = os.path.join(A, "ctrip_poi.json")
    ctrip_poi_js = ""
    if os.path.exists(ctrip_poi_p):
        ctrip_poi_js = ("window.__CTRIPPOI=" + json.dumps(json.load(open(ctrip_poi_p, encoding="utf-8")),
                         ensure_ascii=False, separators=(",", ":")) + ";\n")
    ctrip_p = os.path.join(A, "ctrip.json")
    ctrip_js = ""
    if os.path.exists(ctrip_p):
        ctrip_js = ("window.__CTRIP=" + json.dumps(json.load(open(ctrip_p, encoding="utf-8")),
                    ensure_ascii=False, separators=(",", ":")) + ";\n")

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

    data_js = (
        "window.__SPOTS=" + json.dumps(spots["spots"], ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__TIERS=" + json.dumps(spots["tiers"], ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__PHOTOS=" + json.dumps(ph, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__ATLAS='data:image/jpeg;base64," + atlas_b64 + "';\n"
        "window.__ELEV=" + json.dumps(elev, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__REGION=" + json.dumps(region, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__ROADS=" + json.dumps(roads, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__PLACES=" + json.dumps(places, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__ROADLABELS=" + json.dumps(road_labels, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__WATERLABELS=" + json.dumps(water_labels, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__WATERREGION=" + json.dumps(water_region, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__RANGES=" + json.dumps(ranges, ensure_ascii=False, separators=(",", ":")) + ";\n"
        + mask_js + roadmask_js + ctrip_js + ctrip_poi_js + extra
    )

    out = tpl.replace("/*CSS*/", css).replace("/*DATA*/", data_js).replace("/*THREE*/", three).replace("/*APP*/", app)
    dst = os.path.join(ROOT, "hntripmap.html")
    with open(dst, "w", encoding="utf-8") as f:
        f.write(out)
    print("written:", dst, round(os.path.getsize(dst) / 1e6, 2), "MB",
          "| spots", len(spots["spots"]), "| photos", len(ph),
          "| regions", len(region.get("units", [])),
          "| roads", bool(roads), "| places", bool(places),
          "| rlab", bool(road_labels), "| wlab", bool(water_labels),
          "| clean", os.path.exists(clean_path), "| sat", os.path.exists(sat_path),
          "| mask", os.path.exists(mask_p), "| sea", os.path.exists(sea_p), "| ranges", len(ranges))


if __name__ == "__main__":
    main()
