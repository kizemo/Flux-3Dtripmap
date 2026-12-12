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
    atlas_path = os.path.join(A, "atlas.jpg")
    sat_path = os.path.join(A, "atlas_sat.jpg")
    noroad_path = os.path.join(A, "atlas_noroads.jpg")
    extra = ""
    if os.path.exists(sat_path):
        extra += "window.__ATLAS_SAT='data:image/jpeg;base64," + b64_file(sat_path) + "';\n"
    if os.path.exists(noroad_path):
        extra += "window.__ATLAS_NOROAD='data:image/jpeg;base64," + b64_file(noroad_path) + "';\n"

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
        "window.__ATLAS='data:image/jpeg;base64," + b64_file(atlas_path) + "';\n"
        "window.__ELEV=" + json.dumps(elev, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__REGION=" + json.dumps(region, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__ROADS=" + json.dumps(roads, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__PLACES=" + json.dumps(places, ensure_ascii=False, separators=(",", ":")) + ";\n"
        + extra
    )

    out = tpl.replace("/*CSS*/", css).replace("/*DATA*/", data_js).replace("/*THREE*/", three).replace("/*APP*/", app)
    dst = os.path.join(ROOT, "SH_tripmap.html")
    with open(dst, "w", encoding="utf-8") as f:
        f.write(out)
    print("written:", dst, round(os.path.getsize(dst) / 1e6, 2), "MB",
          "| spots", len(spots["spots"]), "| photos", len(ph),
          "| atlas", round(os.path.getsize(atlas_path) / 1e6, 2), "MB",
          "| elev", round(os.path.getsize(os.path.join(A, "elev.json")) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
