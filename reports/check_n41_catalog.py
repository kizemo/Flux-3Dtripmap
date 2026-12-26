"""N41 门禁：目录页与「统一全国图」对齐后的元数据自洽门禁。

背景：N40 修好了「cn 卡片 0 景点 / 0 城市 / 1 MB」。N41 把目录页对齐到统一全国图的方向
      （用户 2026-12-20 指示①「不再单独制作各省地图，统一一份全国图，省份只做视图定位与遮罩」）：
        - 34 个省级行政区全部是**全国图里的区域视图**，不再摆 32 张「暂未收录」死卡片；
        - 省卡片主链接 = ./cn/index.html#/region=<code>；
        - 省卡片上的景点/城市数取全国景点库按该视图 filter.provinces **现场统计**，
          与落进该视图后看到的口径一致（不抄任何硬编码数字）。

判据（N1~N12）：
  N1  dist/regions.json 与 dist/index.html 内嵌 window.__REGIONS 完全一致
  N2  summary 自洽：maps=独立地图卡片数 / provinces=非 cn 代码数 / views=省视图卡片数 / spots=全国库总数
  N3  34 个省代码在 regions/cn/views.json 都有对应视图（除 cn 外无遗漏）
  N4  每个省视图卡片的 href 形如 ./cn/index.html#/region=<code>（不多不少）
  N5  每个省视图卡片的景点/城市数 == 全国库按该视图 filter.provinces 现场统计
  N6  cn 卡片：景点/城市数 == 全国分片现场解析；sizeMB == 壳+data/ 实测；
      firstScreenMB == 壳+首屏分片实测，且首屏集合不含懒加载分片（city_*/vdetail_*/roads_low/rail/…）
  N7  独立地图卡片（cn/sh/henan）href 指向的产物文件存在；sh/henan 的次级链接 == 全国图同名视图
  N8  henan 状态 == online（已部署上线，不能再写「待上线」）
  N9  可见文案：每张卡片的 DOM 里确实写着该卡 json 的景点/城市数（防「只改 json 没改 html」）
  N10 无 0 退化：所有可点击卡片的景点数 > 0
  N11 页面文案不得再宣称「单文件」（cn 是多文件产物，35 MB）
  N12 generated 日期不早于全国图在 catalog.json 里的版本日期

用法：py -3 -X utf8 reports/check_n41_catalog.py
退出码：0 = 全过；1 = 有 FAIL。
"""
import datetime
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
CATALOG = ROOT / "regions" / "catalog.json"
VIEWS = ROOT / "regions" / "cn" / "views.json"

PASS = 0
FAIL = 0

# shared/build.py 的 LAZY 分片：这些不进首屏，首屏体积里不该算它们
LAZY_SAMPLE = ("roads_low.js", "rail.js", "roads_hkmo.js", "trails.js", "spoticons.js")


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


def first_screen_shells(code):
    """首屏真正会拉的 <script src="data/..."> 分片名（从壳里解析，与生成器同口径）。"""
    shell = DIST / code / "index.html"
    if not shell.is_file():
        return []
    html = read_text(shell)
    return sorted(set(re.findall(r'src="data/([^"?]+)', html)))


def card_chunk(html, code):
    """取某张卡片在 HTML 里的 DOM 片段（按 data-code 切）。"""
    for part in html.split('<div class="card')[1:]:
        head = part.split(">", 1)[0]
        if ('data-code="%s"' % code) in head:
            return part
    return ""


def main():
    global PASS, FAIL
    reg_path = DIST / "regions.json"
    idx_path = DIST / "index.html"
    if not reg_path.is_file() or not idx_path.is_file():
        print("FAIL N0 | 目录页产物缺失：%s / %s" % (reg_path, idx_path))
        print("TOTAL=1 PASS=0 FAIL=1")
        return 1

    payload = json.loads(read_text(reg_path))
    html = read_text(idx_path)
    catalog = json.loads(read_text(CATALOG))
    views_raw = json.loads(read_text(VIEWS))
    views_list = views_raw.get("views") if isinstance(views_raw, dict) else views_raw
    views = {v["code"]: v for v in views_list}

    rows = {}
    for g in payload["groups"]:
        for r in g["regions"]:
            rows[r["code"]] = r

    # N1 两处内联 payload 一致
    inline = None
    i = html.find("window.__REGIONS=")
    if i >= 0:
        try:
            inline, _ = json.JSONDecoder().raw_decode(html, i + len("window.__REGIONS="))
        except ValueError:
            inline = None
    chk("N1 regions.json 与 index.html 内嵌 __REGIONS 一致", inline == payload,
        "inline=%s" % ("None" if inline is None else "json(len=%d)" % len(inline["groups"])))

    # N2 summary 自洽
    map_cards = [r for r in rows.values() if r.get("kind") == "map"]
    view_cards = [r for r in rows.values() if r.get("kind") == "view"]
    shard = DIST / "cn" / "data" / "spots.js"
    arr = parse_spots_array(read_text(shard)) if shard.is_file() else None
    s = payload.get("summary", {})
    ok2 = (s.get("maps") == len(map_cards)
           and s.get("views") == len(view_cards)
           and s.get("provinces") == len([c for c in rows if c != "cn"])
           and (arr is None or s.get("spots") == len(arr)))
    chk("N2 summary(maps/provinces/views/spots) 与卡片自洽", ok2,
        "summary=%s | map 卡片=%d view 卡片=%d 省数=%d 全国库=%s"
        % (s, len(map_cards), len(view_cards), len([c for c in rows if c != "cn"]),
           len(arr) if arr is not None else "None"))

    # N3 34 个省代码都有视图
    missing_view = sorted(c for c in rows if c != "cn" and c not in views)
    chk("N3 34 个省代码在 views.json 都有对应区域视图", not missing_view,
        "缺失=%s" % (missing_view if missing_view else "无"))

    # N4 省视图卡片的 href 形态
    bad_href = []
    for r in view_cards:
        want = "./cn/index.html#/region=%s" % r["code"]
        if r.get("href") != want:
            bad_href.append("%s -> %s (want %s)" % (r["code"], r.get("href"), want))
    chk("N4 省视图卡片 href == ./cn/index.html#/region=<code>", not bad_href,
        "异常=%s" % (bad_href if bad_href else "无"))

    # N5 省视图卡片数字 == 全国库按视图覆盖范围现场统计
    bad_num = []
    for r in view_cards:
        if arr is None:
            break
        provs = set((views.get(r["code"], {}).get("filter") or {}).get("provinces") or [])
        sel = [x for x in arr if x.get("prov") in provs] if provs else list(arr)
        want_spots = len(sel)
        want_cities = len({x.get("city") for x in sel if x.get("city")})
        if r.get("spots") != want_spots or r.get("cities") != want_cities:
            bad_num.append("%s 卡片(%s,%s) 实际(%d,%d)" % (
                r["code"], r.get("spots"), r.get("cities"), want_spots, want_cities))
    if arr is None:
        chk("N5 省视图卡片数字 == 全国库现场统计", False, "dist/cn/data/spots.js 解析失败")
    else:
        chk("N5 省视图卡片数字 == 全国库现场统计", not bad_num,
            "异常=%s" % (bad_num[:5] if bad_num else "无（%d 张卡片全部一致）" % len(view_cards)))

    # N6 cn 卡片：数字 / 体积 / 首屏体积
    cn = rows.get("cn")
    if cn and arr is not None:
        chk("N6a cn 卡片景点/城市数 == 全国分片现场解析",
            cn.get("spots") == len(arr)
            and cn.get("cities") == len({x.get("city") for x in arr if x.get("city")}),
            "卡片=(%s,%s) 实际=(%d,%d)" % (cn.get("spots"), cn.get("cities"), len(arr),
                                          len({x.get("city") for x in arr if x.get("city")})))
    else:
        chk("N6a cn 卡片景点/城市数 == 全国分片现场解析", False, "spots.js 解析失败或缺 cn 卡片")
    if cn:
        want_mb = round(payload_bytes("cn") / 1e6, 1)
        chk("N6b cn sizeMB == (壳 + data/ 全部分片)/1e6", cn.get("sizeMB") == want_mb,
            "卡片=%s 实际=%.1f" % (cn.get("sizeMB"), want_mb))
        fs_names = first_screen_shells("cn")
        fs_total = (DIST / "cn" / "index.html").stat().st_size
        for n in fs_names:
            fp = DIST / "cn" / "data" / n
            if fp.is_file():
                fs_total += fp.stat().st_size
        want_fs = round(fs_total / 1e6, 1)
        chk("N6c cn firstScreenMB == (壳 + 首屏分片)/1e6", cn.get("firstScreenMB") == want_fs,
            "卡片=%s 实际=%.1f | 首屏分片 %d 个" % (cn.get("firstScreenMB"), want_fs, len(fs_names)))
        lazy_here = [n for n in fs_names
                     if n in LAZY_SAMPLE or n.startswith("city_") or n.startswith("vdetail_")]
        chk("N6d 首屏分片集合不含懒加载分片", not lazy_here,
            "误入首屏=%s" % (lazy_here if lazy_here else "无"))

    # N7 独立地图卡片：href 指向存在文件 + 次级链接
    bad7 = []
    for r in map_cards:
        rel = (r.get("href") or "").split("#")[0].replace("./", "")
        if not (DIST / rel).is_file():
            bad7.append("%s -> %s 不存在" % (r["code"], rel))
    for code in ("sh", "henan"):
        r = rows.get(code)
        if r and r.get("viewHref") != "./cn/index.html#/region=%s" % code:
            bad7.append("%s 次级链接=%s" % (code, r.get("viewHref")))
    chk("N7 独立地图卡片产物存在 + sh/henan 次级链接正确", not bad7,
        "异常=%s" % (bad7 if bad7 else "无"))

    # N8 henan 已部署上线
    henan = rows.get("henan")
    cat_henan = (catalog.get("regions") or {}).get("henan") or {}
    chk("N8 henan 状态 == online（已部署，不再写「待上线」）",
        bool(henan) and henan.get("status") == "online" and cat_henan.get("status") == "online",
        "regions.json=%s catalog.json=%s" % (henan.get("status") if henan else None,
                                            cat_henan.get("status")))

    # N9 可见文案与 json 一致（每张卡片的 DOM 里真的写着这些数字）
    bad9 = []
    for code, r in rows.items():
        if not r.get("href"):
            continue
        chunk = card_chunk(html, code)
        want_s = "<b>%s</b> 景点" % format(r.get("spots") or 0, ",")
        want_c = "<b>%s</b> 城市" % format(r.get("cities") or 0, ",")
        if want_s not in chunk or want_c not in chunk:
            bad9.append("%s 缺「%s」/「%s」" % (code, want_s, want_c))
    chk("N9 每张可点击卡片的可见文案与 json 数字一致", not bad9,
        "异常=%s" % (bad9[:5] if bad9 else "无（%d 张卡片全部一致）"
                    % len([r for r in rows.values() if r.get("href")])))

    # N10 无 0 退化
    zero = ["%s(spots=%s)" % (r["code"], r.get("spots"))
            for r in rows.values() if r.get("href") and not (r.get("spots") or 0)]
    chk("N10 所有可点击卡片景点数 > 0（不退化成 0 景点）", not zero,
        "退化=%s" % (zero if zero else "无"))

    # N11 页面不得再宣称「单文件」（cn 是多文件产物）
    head = html[:html.find("</head>") if "</head>" in html else len(html)]
    chk("N11 页面文案不含「单文件」（cn 是多文件产物）", "单文件" not in html,
        "出现次数=%d" % html.count("单文件"))

    # N12 generated 不早于全国图版本日期
    cn_date = ((catalog.get("regions") or {}).get("cn") or {}).get("date") or ""
    gen = payload.get("generated", "")
    ok12 = True
    try:
        ok12 = datetime.date.fromisoformat(gen) >= datetime.date.fromisoformat(cn_date)
    except ValueError:
        ok12 = False
    chk("N12 generated 日期 >= 全国图版本日期", ok12,
        "generated=%s cn.date=%s" % (gen, cn_date))

    print("TOTAL=%d PASS=%d FAIL=%d" % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
