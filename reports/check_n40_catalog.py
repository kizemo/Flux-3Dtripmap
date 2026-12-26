"""N40 门禁：目录页（dist/index.html + dist/regions.json）元数据自洽门禁。

背景：N39 收口时发现目录页上全国版 cn 的卡片显示「0 景点 / 0 城市 / 1 MB」，
      与实际（7,809 站 / 390 城市 / 35 MB）严重不符。根因 = shared/build_index.py 的
      stats_from_html() 只在单文件产物里找 `window.__SPOTS=`，而全国版 cn 是多文件产物
      （壳 dist/cn/index.html + data/ 懒加载分片），壳里根本没有 __SPOTS
      ⇒ 解析失败 ⇒ 景点/城市退回 0、体积只算壳（1.0 MB）。
      N40 已修 shared/build_index.py（分片回退 + 体积口径 = 壳 + data/ 全部分片），
      本门禁守住修好的口径，并防止「只改 json 没改 html」「两处数字不同步」等回归。

N41 起（目录页与统一全国图对齐）本门禁同步更新，判据精神不变：
      - 卡片结构从 `<a class="card">` 改成 `<div class="card"><a class="cardmain">`
        （卡片里多了一条次级链接，不能再嵌套 <a>）；
      - summary 口径从 available/spots 改成 maps/provinces/views/spots；
      - 多了「省视图卡片」：href 形如 ./cn/index.html#/region=<code>，没有 sizeMB
        （体积属于全国图整体，不属于单个视图）。

判据（C1~C10）：
  C1  dist/regions.json 与 dist/index.html 内嵌 window.__REGIONS 完全一致
  C2  cn 卡片景点数 == dist/cn/data/spots.js 现场解析出的景点数（不硬编码）
  C3  cn 卡片城市数 == spots 里 distinct city 数
  C4  cn 卡片 sizeMB == (壳 + data/ 全部分片) / 1e6 保留一位小数
  C5  cn 卡片 spots/cities 非 null 且 > 0（守住「不再退回 0 景点 / 0 城市」）
  C6  summary.maps / views / provinces / spots 与卡片自洽
  C7  所有 href 指向的产物文件确实存在（省视图卡片的 # 之后段是视图码，不算路径）
  C8  generated 日期 >= 最新产物 mtime 日期（目录页不能比产物旧）
  C9  dist/index.html 的可见文案里 cn 卡片确实写着「7,809 景点」「390 城市」
  C10 所有可点击卡片都解析出非零数字（省视图卡片不要求 sizeMB）

用法：py -3 -X utf8 reports/check_n40_catalog.py
退出码：0 = 全过；1 = 有 FAIL。
"""
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

PASS = 0
FAIL = 0


def chk(cid, ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(("PASS " if ok else "FAIL ") + cid + " | " + msg)


def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def parse_spots_array(text, key="window.__SPOTS="):
    i = text.find(key)
    if i < 0:
        return None
    try:
        arr, _ = json.JSONDecoder().raw_decode(text, i + len(key))
    except ValueError:
        return None
    return arr


def payload_bytes(code):
    base = DIST / code
    total = 0
    shell = base / "index.html"
    if shell.is_file():
        total += shell.stat().st_size
    data_dir = base / "data"
    if data_dir.is_dir():
        for f in data_dir.iterdir():
            if f.is_file():
                total += f.stat().st_size
    return total


def main():
    global PASS, FAIL
    reg_path = DIST / "regions.json"
    idx_path = DIST / "index.html"
    if not reg_path.is_file() or not idx_path.is_file():
        print("FAIL C0 | 目录页产物缺失：%s / %s" % (reg_path, idx_path))
        print("TOTAL=1 PASS=0 FAIL=1")
        return 1

    payload = json.loads(read_text(reg_path))
    html = read_text(idx_path)

    # C1 两处内联 payload 必须一致
    inline = None
    i = html.find("window.__REGIONS=")
    if i >= 0:
        try:
            inline, _ = json.JSONDecoder().raw_decode(html, i + len("window.__REGIONS="))
        except ValueError:
            inline = None
    chk("C1 regions.json 与 index.html 内嵌 __REGIONS 一致", inline == payload,
        "inline=%s" % ("None" if inline is None else "json(len=%d)" % len(inline["groups"])))

    rows = {}
    for g in payload["groups"]:
        for r in g["regions"]:
            rows[r["code"]] = r
    cn = rows.get("cn")

    # C2/C3 现场解析 cn 的景点与城市
    shard = DIST / "cn" / "data" / "spots.js"
    arr = parse_spots_array(read_text(shard)) if shard.is_file() else None
    if arr is None:
        chk("C2 cn 景点数 == data/spots.js 实际数", False, "spots.js 解析失败：%s" % shard)
        chk("C3 cn 城市数 == spots 里 distinct city 数", False, "spots.js 解析失败")
    else:
        real_spots = len(arr)
        real_cities = len({x.get("city") for x in arr if x.get("city")})
        chk("C2 cn 景点数 == data/spots.js 实际数",
            cn and cn.get("spots") == real_spots,
            "卡片=%s 实际=%d" % (cn.get("spots") if cn else None, real_spots))
        chk("C3 cn 城市数 == spots 里 distinct city 数",
            cn and cn.get("cities") == real_cities,
            "卡片=%s 实际=%d" % (cn.get("cities") if cn else None, real_cities))

    # C4 体积口径 = 壳 + data/ 全部分片
    if cn:
        want_mb = round(payload_bytes("cn") / 1e6, 1)
        chk("C4 cn sizeMB == (壳 + data/ 全部分片)/1e6", cn.get("sizeMB") == want_mb,
            "卡片=%s 实际=%.1f" % (cn.get("sizeMB"), want_mb))

    # C5 不再退回 0 景点 / 0 城市
    chk("C5 cn 卡片 spots/cities 非空且 > 0",
        bool(cn) and (cn.get("spots") or 0) > 0 and (cn.get("cities") or 0) > 0,
        "spots=%s cities=%s" % (cn.get("spots") if cn else None, cn.get("cities") if cn else None))

    # C6 summary 与卡片自洽（N41 新口径）
    map_cards = [r for r in rows.values() if r.get("kind") == "map"]
    view_cards = [r for r in rows.values() if r.get("kind") == "view"]
    s = payload.get("summary", {})
    want6 = (s.get("maps") == len(map_cards)
             and s.get("views") == len(view_cards)
             and s.get("provinces") == len([c for c in rows if c != "cn"])
             and (arr is None or s.get("spots") == len(arr)))
    chk("C6 summary.maps / views / provinces / spots 与卡片自洽", want6,
        "summary=%s | map 卡片=%d view 卡片=%d | 全国库=%s"
        % (s, len(map_cards), len(view_cards), len(arr) if arr is not None else "None"))

    # C7 所有 href 指向的产物存在（省视图卡片的 # 之后是视图码，不是路径）
    missing = []
    for r in rows.values():
        href = r.get("href")
        if not href:
            continue
        rel = href.split("#")[0].replace("./", "")
        target = (DIST / rel).resolve()
        if not target.is_file():
            missing.append("%s -> %s" % (r["code"], href))
    chk("C7 所有 href 指向的产物文件存在", not missing,
        "缺失=%s" % (missing if missing else "无"))

    # C8 generated 不比产物旧
    newest = 0.0
    for r in rows.values():
        if r.get("href"):
            f = DIST / r["href"].split("#")[0].replace("./", "")
            if f.is_file():
                newest = max(newest, f.stat().st_mtime)
    gen = payload.get("generated", "")
    gen_day = datetime.date.fromisoformat(gen) if gen else None
    newest_day = (datetime.date.fromtimestamp(newest)
                  if newest else datetime.date.fromisoformat("1970-01-01"))
    chk("C8 generated 日期 >= 最新产物日期", bool(gen_day) and gen_day >= newest_day,
        "generated=%s 最新产物=%s" % (gen, newest_day))

    # C9 可见文案（不是只有 json 改了）
    if cn:
        want = "%s 景点" % format(cn.get("spots") or 0, ",")
        want_c = "%s 城市" % format(cn.get("cities") or 0, ",")
        ok = ("<b>%s</b> 景点" % format(cn.get("spots") or 0, ",")) in html and \
             ("<b>%s</b> 城市" % format(cn.get("cities") or 0, ",")) in html
        chk("C9 index.html 可见文案里的 cn 数字与 json 一致", ok,
            "应含「%s」与「%s」" % (want, want_c))

    # C10 所有可点击卡片都解析出非零数字（省视图卡片没有 sizeMB）
    bad = []
    for r in rows.values():
        if not r.get("href"):
            continue
        if r.get("kind") == "map":
            if not r.get("spots") or not r.get("cities") or not r.get("sizeMB"):
                bad.append("%s(spots=%s,cities=%s,sizeMB=%s)" % (
                    r["code"], r.get("spots"), r.get("cities"), r.get("sizeMB")))
        else:
            if not r.get("spots") or not r.get("cities"):
                bad.append("%s(spots=%s,cities=%s)" % (
                    r["code"], r.get("spots"), r.get("cities")))
    chk("C10 所有可点击卡片均有非零数字", not bad,
        "退化卡片=%s" % (bad if bad else "无"))

    print("TOTAL=%d PASS=%d FAIL=%d" % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
