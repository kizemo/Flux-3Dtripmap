"""把底图图集、高程网格、景点数据、实拍照片与 three.js 打包成单个自包含 HTML。"""
import base64
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
A = os.path.join(B, "assets")


def b64_file(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def main():
    tpl = open(os.path.join(B, "index_template.html"), encoding="utf-8").read()
    css = open(os.path.join(B, "app.css"), encoding="utf-8").read()
    app = open(os.path.join(B, "app.js"), encoding="utf-8").read()
    three = open(os.path.join(B, "vendor", "three.min.js"), encoding="utf-8").read()

    spots = json.load(open(os.path.join(ROOT, "data", "spots.json"), encoding="utf-8"))
    photos = json.load(open(os.path.join(A, "photos.json"), encoding="utf-8"))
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
    if water_labels is None:
        print("!! 缺 water_labels.json：湖泊 / 河流名称不显示（先跑 python build\\make_water_labels.py）")
    # 2026-12-18 需求 2：水系名锚点在 5h 圈外时，改用该水体在圈内的代表点重投影
    wreg_p = os.path.join(A, "water_region.json")
    water_region = json.load(open(wreg_p, encoding="utf-8")) if os.path.exists(wreg_p) else None
    if water_region is None:
        print("!! 缺 water_region.json：圈外水系名无法重投影到圈内（先跑 python build\\make_water_region.py）")
    atlas_path = os.path.join(A, "atlas.jpg")
    clean_path = os.path.join(A, "atlas_clean.jpg")
    sat_path = os.path.join(A, "atlas_sat.jpg")
    extra = ""
    sea_p = os.path.join(A, "sea.png")
    sea_js = ""
    if os.path.exists(sea_p):
        # 海域渐变场（make_sea.py）：R = 海域标记，G = 浅蓝程度
        sea_js = "window.__SEA='data:image/png;base64," + b64_file(sea_p) + "';\n"
    else:
        print("!! 缺 sea.png：海域浅蓝渐变不可用（先跑 python build\\make_sea.py）")
    mask_p = os.path.join(A, "mask.png")
    mask_js = ""
    if os.path.exists(mask_p):
        # 遮罩（make_sea.py）：255 = 范围外；含海岸带陆地救援
        mask_js = "window.__MASK='data:image/png;base64," + b64_file(mask_p) + "';\n"
        mm_p = os.path.join(A, "mask.json")
        if os.path.exists(mm_p):
            mask_js += ("window.__MASKMETA=" + json.dumps(json.load(open(mm_p, encoding="utf-8")),
                       ensure_ascii=False, separators=(",", ":")) + ";\n")
    else:
        print("!! 缺 mask.png：退回运行时按行政区多边形生成遮罩（先跑 python build\\make_sea.py）")
    roadmask_p = os.path.join(A, "roadmask.png")
    roadmask_js = ""
    if os.path.exists(roadmask_p):
        # 道路专用遮罩（make_sea.py）：255 = 道路不可见；跨海公路救援
        roadmask_js = "window.__ROADMASK='data:image/png;base64," + b64_file(roadmask_p) + "';\n"
    else:
        print("!! 缺 roadmask.png：跨海公路按范围遮罩裁剪（先跑 python build\\make_sea.py）")
    # 需求 8：景点 → 携程详情页 数据库（spotId → url）
    ctrip_poi_p = os.path.join(A, "ctrip_poi.json")
    ctrip_poi_js = ""
    if os.path.exists(ctrip_poi_p):
        ctrip_poi_js = ("window.__CTRIPPOI=" + json.dumps(json.load(open(ctrip_poi_p, encoding="utf-8")),
                         ensure_ascii=False, separators=(",", ":")) + ";\n")
    else:
        print("!! 缺 ctrip_poi.json：携程外链退回城市列表页（先跑 python build/make_ctrip_poi.py）")
    ctrip_p = os.path.join(A, "ctrip.json")
    ctrip_js = ""
    if os.path.exists(ctrip_p):
        ctrip_js = ("window.__CTRIP=" + json.dumps(json.load(open(ctrip_p, encoding="utf-8")),
                    ensure_ascii=False, separators=(",", ":")) + ";\n")
    else:
        print("!! 缺 ctrip.json：携程外链退回上海城市景点页（先跑 python build\\make_ctrip.py）")
    if os.path.exists(clean_path):
        # 干净底图（无路无字，矢量渲染）是地图模式唯一底图；__ATLAS 仍指向它，
        # 供 verify_iso 的水体 / 朝向探针读取当前底图。
        clean_b64 = b64_file(clean_path)
        extra += "window.__ATLAS_CLEAN='data:image/jpeg;base64," + clean_b64 + "';\n"
        atlas_b64 = clean_b64
    else:
        print("!! 缺 atlas_clean.jpg：地图模式退回带路带字的 OSM 栅格底图（先跑 python build\\make_cleanbase.py）")
        atlas_b64 = b64_file(atlas_path)
    if os.path.exists(sat_path):
        extra += "window.__ATLAS_SAT='data:image/jpeg;base64," + b64_file(sat_path) + "';\n"
    else:
        print("!! 缺 atlas_sat.jpg：卫星模式不可用")

    ph = {}
    missing = []
    for s in spots["spots"]:
        rec = photos.get(s["id"])
        if not rec or not os.path.exists(os.path.join(A, rec["file"])):
            missing.append(s["id"])
            continue
        ph[s["id"]] = {
            "data": "data:image/jpeg;base64," + b64_file(os.path.join(A, rec["file"])),
            "source": rec.get("source", ""),
            "sourceUrl": rec.get("sourceUrl", ""),
            "title": rec.get("title", ""),
            "w": rec.get("w"), "h": rec.get("h"),
        }
    if missing:
        print("!! 缺照片:", missing)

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
        + sea_js + mask_js + roadmask_js + ctrip_js + ctrip_poi_js + extra
    )

    out = tpl.replace("/*CSS*/", css).replace("/*DATA*/", data_js).replace("/*THREE*/", three).replace("/*APP*/", app)
    dst = os.path.join(ROOT, "dist/sh/index.html")
    with open(dst, "w", encoding="utf-8") as f:
        f.write(out)
    print("written:", dst, round(os.path.getsize(dst) / 1e6, 2), "MB",
          "| spots", len(spots["spots"]), "| photos", len(ph),
          "| base", round(os.path.getsize(clean_path if os.path.exists(clean_path) else atlas_path) / 1e6, 2), "MB",
          "| elev", round(os.path.getsize(os.path.join(A, "elev.json")) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
