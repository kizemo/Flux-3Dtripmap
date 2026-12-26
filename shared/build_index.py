"""生成地图目录页 dist/index.html 与目录数据 dist/regions.json。

用法：
    python shared/build_index.py

数据来源：
    regions/catalog.json        34 个省级行政区的分组、展示名、状态、版本日期
    regions/cn/views.json       全国图的区域视图预设（省 → 视图代码 / 覆盖范围）
    dist/<code>/index.html      独立地图产物（存在才可点击；景点数/城市数/体积从产物解析）
    dist/cn/data/spots.js       全国景点库分片（省视图卡片的景点/城市数从它按视图覆盖范围统计）
    dist/cn/index.html          全国图壳（首屏分片清单从它的 <script src="data/..."> 取）

N40 起（全国版 cn 为多文件产物）：
    - 壳 dist/cn/index.html 里没有 window.__SPOTS，景点数改从 data/spots.js 分片解析
    - 体积口径 = 壳 + data/ 全部分片之和（单文件产物仍=壳体积）

N41 起（目录页与「统一全国图」对齐）：
    - 统一全国图落地后，34 个省级行政区都是**全国图里的区域视图**，不再摆「暂未收录」死卡片：
      省卡片主链接 = ./cn/index.html#/region=<code>，卡片数字取全国景点库按该视图 filter.provinces
      现场统计（与落进该视图后看到的口径一致）
    - cn / sh / henan 三款**独立地图**仍各自保留产物；sh / henan 卡片另给一条次级链接
      「在全国图中查看」→ ./cn/index.html#/region=<code>
    - cn 卡片同时给「首屏体积」（壳 + 壳里 <script src="data/..."> 引用的分片）与「整包体积」
      （壳 + data/ 全部分片）两个口径，避免用户误以为看全国图要先下 35 MB

契约：
    - 所有卡片链接一律相对路径 ./<code>/index.html 或 ./cn/index.html#/region=<code>
      （file://、exe、aiec.fun 三处通用）
    - 目录页不依赖外网资源；数据同时内联到 window.__REGIONS（file:// 下也能读）
    - 标记为 online/ready 的独立地图若缺 dist/<code>/index.html 则构建失败
"""
import datetime
import json
import os
import re
import sys

SHARED = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SHARED)
CATALOG = os.path.join(ROOT, "regions", "catalog.json")
NATIONAL_VIEWS = os.path.join(ROOT, "regions", "cn", "views.json")
DIST = os.path.join(ROOT, "dist")

STATUS_LABEL = {
    "online": "已上线",
    "view": "全国图内可看",
    "ready": "待上线",
    "wip": "制作中",
    "planned": "未开始",
}
STATUS_RANK = {"online": 0, "view": 1, "ready": 2, "wip": 3, "planned": 4}
NEED_ARTIFACT = ("online", "ready")
NATIONAL_CODE = "cn"


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _parse_spots_array(text):
    """从文本里解析 window.__SPOTS=[...] 数组；找不到或解析失败返回 None。"""
    key = "window.__SPOTS="
    i = text.find(key)
    if i < 0:
        return None
    try:
        arr, _ = json.JSONDecoder().raw_decode(text, i + len(key))
    except ValueError:
        return None
    return arr


def _spots_stats(arr):
    """景点数 / 有景点的城市数（口径与旧单文件产物一致）。"""
    return len(arr), len({s.get("city") for s in arr if s.get("city")})


def stats_from_html(path):
    """从单文件产物解析 window.__SPOTS 的景点数与城市数（与地图实际载入一致）。"""
    with open(path, encoding="utf-8") as f:
        html = f.read()
    arr = _parse_spots_array(html)
    if arr is None:
        return None
    return _spots_stats(arr)


def stats_from_shard(code):
    """多文件产物（全国版 cn）：壳里没有 __SPOTS，景点在 data/spots.js 懒加载分片。"""
    shard = os.path.join(DIST, code, "data", "spots.js")
    if not os.path.isfile(shard):
        return None
    with open(shard, encoding="utf-8") as f:
        text = f.read()
    arr = _parse_spots_array(text)
    if arr is None:
        return None
    return _spots_stats(arr)


def stats_for_code(code):
    """区域的景点数/城市数：先看单文件壳里的 __SPOTS，没有再看 data/spots.js 分片。"""
    html_path = os.path.join(DIST, code, "index.html")
    st = stats_from_html(html_path) if os.path.isfile(html_path) else None
    if st is None:
        st = stats_from_shard(code)
    return st


def payload_size_mb(code):
    """区域总体积（MB）：单文件产物=壳体积；多文件产物=壳 + data/ 全部分片。"""
    total = 0
    base = os.path.join(DIST, code)
    shell = os.path.join(base, "index.html")
    if os.path.isfile(shell):
        total += os.path.getsize(shell)
    data_dir = os.path.join(base, "data")
    if os.path.isdir(data_dir):
        for name in sorted(os.listdir(data_dir)):
            fp = os.path.join(data_dir, name)
            if os.path.isfile(fp):
                total += os.path.getsize(fp)
    return round(total / 1e6, 1)


def first_screen_mb(code):
    """首屏下载体积（MB）：壳 + 壳里 <script src="data/..."> 直接引用的分片。

    首屏集合不另写死清单——浏览器首屏实际拉的就是壳里这些 <script src>，从壳里解析出来
    天然与 shared/build.py 的 LAZY 划分一致，不会两处漂移。
    """
    shell = os.path.join(DIST, code, "index.html")
    if not os.path.isfile(shell):
        return None
    with open(shell, encoding="utf-8") as f:
        html = f.read()
    total = os.path.getsize(shell)
    names = sorted(set(re.findall(r'src="data/([^"?]+)', html)))
    for name in names:
        fp = os.path.join(DIST, code, "data", name)
        if os.path.isfile(fp):
            total += os.path.getsize(fp)
    return round(total / 1e6, 1)


def load_national_views():
    """全国图的区域视图预设：{code: view}；缺文件返回空 dict。"""
    if not os.path.isfile(NATIONAL_VIEWS):
        return {}
    data = load_json(NATIONAL_VIEWS)
    views = data.get("views") if isinstance(data, dict) else data
    return {v["code"]: v for v in views}


def national_spots():
    """全国景点库分片里的景点数组；没有分片返回 None。"""
    shard = os.path.join(DIST, NATIONAL_CODE, "data", "spots.js")
    if not os.path.isfile(shard):
        return None
    with open(shard, encoding="utf-8") as f:
        text = f.read()
    return _parse_spots_array(text)


def view_provs(view):
    """视图 filter 覆盖的省级代码列表。"""
    f = (view or {}).get("filter") or {}
    return list(f.get("provinces") or [])


def view_stats(spots, view):
    """按视图覆盖范围统计（景点数 / 城市数）——与落进该视图后看到的口径一致。"""
    provs = set(view_provs(view))
    if not provs:
        return _spots_stats(spots)
    sel = [s for s in spots if s.get("prov") in provs]
    return _spots_stats(sel)


def fmt_int(n):
    return "{:,}".format(n)


def fmt_mb(v):
    """体积文案：整数不带小数（35 MB），非整数保留一位（28.5 MB）。"""
    if v is None:
        return "—"
    return ("%g" % round(float(v), 1))


def build_catalog():
    cat = load_json(CATALOG)
    groups = cat["groups"]
    regions = cat["regions"]
    seen = []
    for g in groups:
        for code in g["codes"]:
            if code not in regions:
                sys.exit("catalog.json: 分组 %s 的代码 %r 未在 regions 中定义" % (g["id"], code))
            seen.append(code)
    dup = sorted({c for c in seen if seen.count(c) > 1})
    if dup:
        sys.exit("catalog.json: 代码在分组中重复: %s" % ", ".join(dup))
    missing = sorted(set(regions) - set(seen))
    if missing:
        sys.exit("catalog.json: regions 中的代码未归入任何分组: %s" % ", ".join(missing))

    views = load_national_views()
    nat_spots = national_spots()
    cn_ready = os.path.isfile(os.path.join(DIST, NATIONAL_CODE, "index.html"))
    # 省视图卡片挂在全国图下面，版本日期跟全国图走（catalog.json 的省条目本身没有日期字段）
    nat_date = (regions.get(NATIONAL_CODE) or {}).get("date") or ""

    out_groups = []
    map_count = 0
    view_count = 0
    nat_total = len(nat_spots) if nat_spots else 0
    fallback_spots = 0
    for g in groups:
        rows = []
        for idx, code in enumerate(g["codes"]):
            meta = regions[code]
            status = meta.get("status", "planned")
            if status not in STATUS_LABEL:
                sys.exit("catalog.json: %s 的 status=%r 非法" % (code, status))
            html_path = os.path.join(DIST, code, "index.html")
            has_artifact = os.path.isfile(html_path)
            if status in NEED_ARTIFACT and not has_artifact:
                sys.exit("catalog.json: %s 标记为 %s 但缺产物 %s（先运行 python shared/build.py %s）"
                         % (code, status, html_path, code))
            spots = cities = size_mb = None
            first_mb = None
            href = None
            view_href = None
            kind = "planned"
            if has_artifact and status in NEED_ARTIFACT:
                # 独立地图产物：cn（全国多文件）/ sh / henan
                st = stats_for_code(code)
                if st:
                    spots, cities = st
                size_mb = payload_size_mb(code)
                href = "./%s/index.html" % code
                kind = "map"
                map_count += 1
                fallback_spots += spots or 0
                if code == NATIONAL_CODE:
                    first_mb = first_screen_mb(code)
                elif code in views:
                    # 独立地图也有全国图里的同名区域视图，给一条次级链接
                    view_href = "./%s/index.html#/region=%s" % (NATIONAL_CODE, code)
            elif status == "view" and code in views and cn_ready:
                # 省级视图：主链接直接进全国图的该省视图
                href = "./%s/index.html#/region=%s" % (NATIONAL_CODE, code)
                kind = "view"
                view_count += 1
                if nat_spots:
                    st = view_stats(nat_spots, views[code])
                    if st:
                        spots, cities = st
            rows.append({
                "code": code,
                "name": meta.get("name", code),
                "province": meta.get("province", ""),
                "status": status,
                "statusLabel": STATUS_LABEL[status],
                "date": (nat_date if kind == "view" else (meta.get("date") or "")),
                "spots": spots,
                "cities": cities,
                "sizeMB": size_mb,
                "firstScreenMB": first_mb,
                "href": href,
                "viewHref": view_href,
                "kind": kind,
                "_idx": idx,
            })
        rows.sort(key=lambda r: (STATUS_RANK[r["status"]], r["_idx"]))
        for r in rows:
            r.pop("_idx", None)
        out_groups.append({"id": g["id"], "name": g["name"], "regions": rows})

    payload = {
        "generated": datetime.date.today().isoformat(),
        "summary": {
            "maps": map_count,
            "provinces": len([c for c in seen if c != NATIONAL_CODE]),
            "views": view_count,
            "spots": nat_total or fallback_spots,
            "groups": len(out_groups),
        },
        "groups": out_groups,
    }
    return payload


def card_html(r):
    code = r["code"]
    status = r["status"]
    kind = r["kind"]
    name = escape(r["name"])
    prov = escape(r["province"])
    label = escape(r["statusLabel"])
    if r["href"]:
        nums = ('<span><b>%s</b> 景点</span><span><b>%s</b> 城市</span>'
                % (fmt_int(r["spots"] or 0), fmt_int(r["cities"] or 0)))
        if kind == "view":
            foot = ('<span>全国图内视图 · %s</span><span class="enter">进入全国图 →</span>'
                    % escape(r["date"] or "—"))
        elif code == NATIONAL_CODE and r.get("firstScreenMB"):
            foot = ('<span>%s · 首屏 %s MB / 整包 %s MB</span><span class="enter">进入地图 →</span>'
                    % (escape(r["date"] or "—"), fmt_mb(r["firstScreenMB"]), fmt_mb(r["sizeMB"])))
        else:
            foot = ('<span>%s · %s MB</span><span class="enter">进入地图 →</span>'
                    % (escape(r["date"] or "—"), fmt_mb(r["sizeMB"])))
        alt = ""
        if r.get("viewHref"):
            alt = ('<a class="altlink" href="%s">在全国图中查看 →</a>' % escape(r["viewHref"]))
        return ('<div class="card avail st-%s" data-code="%s" data-status="%s" data-kind="%s">'
                '<a class="cardmain" href="%s">'
                '<div class="top"><h3 class="pname">%s</h3><span class="badge %s">%s</span></div>'
                '<div class="prov">%s</div>'
                '<div class="nums">%s</div>'
                '<div class="foot">%s</div></a>%s</div>'
                % (status, code, status, kind, escape(r["href"]), name, status, label, prov, nums, foot, alt))
    return ('<div class="card st-%s" data-code="%s" data-status="%s" data-kind="planned">'
            '<div class="top"><h3 class="pname">%s</h3><span class="badge %s">%s</span></div>'
            '<div class="prov">%s</div>'
            '<div class="nums"><span>暂未收录</span></div>'
            '<div class="foot"><span>规划中</span></div></div>'
            % (status, code, status, name, status, label, prov))


def escape(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Flux-3Dtripmap · 3D 旅行地图集</title>
<meta name="description" content="中国各区域 A 级景区 3D 旅行地图目录：全国一张图，每个省都是图内的一个视图，真实地形，离线可用。">
<style>
:root{
  --bg0:#081420; --bg1:#0b1a2b; --bg2:#123047;
  --panel:rgba(13,26,40,.82); --panel-hi:rgba(20,40,62,.92);
  --line:rgba(255,255,255,.10); --line2:rgba(255,255,255,.20);
  --txt:#eaf2f8; --txt2:#9fb3c4; --txt3:#7d94a8;
  --acc:#f4a261; --ok:#37c989; --ready:#f4b942; --wip:#4d8fce;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  min-height:100vh; color:var(--txt); overflow-x:hidden;
  background:
    radial-gradient(1100px 560px at 85% -12%, rgba(43,75,99,.55), transparent 62%),
    radial-gradient(820px 480px at -5% 0%, rgba(42,157,143,.16), transparent 58%),
    linear-gradient(160deg,var(--bg1),var(--bg0) 72%);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei","PingFang SC","Hiragino Sans GB",sans-serif;
  -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1180px;margin:0 auto;padding:34px 22px 44px}
.eyebrow{font-size:11px;font-weight:700;letter-spacing:.24em;color:var(--acc)}
h1{margin:10px 0 8px;font-size:clamp(26px,4vw,40px);line-height:1.15;letter-spacing:.01em}
.sub{margin:0;color:var(--txt2);font-size:14px;line-height:1.65;max-width:680px}
.stats{display:flex;flex-wrap:wrap;gap:10px;margin-top:20px}
.stat{display:flex;align-items:baseline;gap:6px;padding:8px 14px;border:1px solid var(--line);border-radius:10px;background:var(--panel)}
.stat b{font-size:18px;color:var(--txt)}
.stat i{font-style:normal;font-size:12px;color:var(--txt2)}
main{margin-top:26px;display:flex;flex-direction:column;gap:22px}
.grp-head{display:flex;align-items:baseline;gap:10px;margin:0 0 10px;flex-wrap:wrap}
.grp-head h2{margin:0;font-size:15px;letter-spacing:.06em;color:var(--txt)}
.grp-n{font-size:12px;color:var(--txt3)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(224px,1fr));gap:12px}
.card{
  position:relative;display:flex;flex-direction:column;gap:6px;min-width:0;min-height:132px;
  padding:14px 15px 12px;border-radius:13px;border:1px solid var(--line);
  background:var(--panel);color:inherit;text-decoration:none;overflow:hidden;
  transition:transform .16s ease,border-color .16s ease,background .16s ease;
}
.card.avail{cursor:pointer}
.card.avail:hover,.card.avail:focus-visible{transform:translateY(-2px);border-color:rgba(244,162,97,.55);background:var(--panel-hi);outline:none}
.card.st-online{border-left:3px solid var(--ok)}
.card.st-ready{border-left:3px solid var(--ready)}
.card.st-view{border-left:3px solid rgba(244,162,97,.55)}
.card.st-wip{border-left:3px solid var(--wip)}
.card.st-planned{border-left:3px solid rgba(255,255,255,.14);opacity:.72}
.cardmain{display:flex;flex-direction:column;gap:7px;flex:1 1 auto;min-width:0;color:inherit;text-decoration:none}
.cardmain:focus-visible{outline:none}
.card .top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.pname{margin:0;font-size:17px;font-weight:700;letter-spacing:.01em;overflow-wrap:anywhere}
.badge{flex:none;font-size:11px;line-height:1;padding:4px 8px;border-radius:99px;border:1px solid transparent;white-space:nowrap}
.badge.online{color:#0b2a1d;background:var(--ok)}
.badge.view{color:#2b1f00;background:rgba(244,162,97,.85)}
.badge.ready{color:#2b1f00;background:var(--ready)}
.badge.wip{color:#081a2b;background:var(--wip)}
.badge.planned{color:var(--txt3);border-color:var(--line2);background:rgba(255,255,255,.04)}
.prov{font-size:12px;color:var(--txt2);line-height:1.45;overflow-wrap:anywhere}
.nums{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--txt2);margin-top:1px}
.nums b{color:var(--txt);font-weight:600}
.foot{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:auto;font-size:11px;color:var(--txt3);flex-wrap:wrap}
.enter{color:var(--acc);font-weight:600}
.altlink{
  display:block;margin-top:2px;padding-top:7px;border-top:1px solid var(--line);
  color:var(--acc);font-size:11px;font-weight:600;text-decoration:none;align-self:flex-start;
}
.altlink:hover,.altlink:focus-visible{text-decoration:underline;outline:none}
footer{margin-top:30px;padding-top:14px;border-top:1px solid var(--line);font-size:11px;color:var(--txt3);display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}
@media (max-width:480px){
  .wrap{padding:22px 12px 34px}
  .grid{grid-template-columns:1fr;gap:10px}
  .card{min-height:0;padding:13px 13px 11px}
  .stats{gap:8px}
  .stat{padding:7px 11px}
  .sub{font-size:13px}
}
@media (prefers-reduced-motion:reduce){.card{transition:none}}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <div class="eyebrow">FLUX · 3D TRIPMAP</div>
    <h1>3D 旅行地图集</h1>
    <p class="sub">全国一张图，每个省都是图内的一个视图 · 真实地形上的 A 级景区 · 离线双击即开</p>
    <div class="stats" id="summary">
      <span class="stat"><b>%%MAPS%%</b><i>款离线地图</i></span>
      <span class="stat"><b>%%PROVINCES%%</b><i>个省级行政区</i></span>
      <span class="stat"><b>%%SPOTS%%</b><i>个景点</i></span>
    </div>
  </header>
  <main id="groups">
%%SECTIONS%%
  </main>
  <footer>
    <span>Flux-3Dtripmap · 离线目录页 · 由 shared/build_index.py 生成</span>
    <span>更新 %%GENERATED%%</span>
  </footer>
</div>
<script>window.__REGIONS=%%DATA%%;</script>
</body>
</html>
"""


def render(payload):
    sections = []
    for g in payload["groups"]:
        avail = sum(1 for r in g["regions"] if r["href"])
        cards = "\n        ".join(card_html(r) for r in g["regions"])
        if g["id"] == "national":
            head = "%s · %d 款离线地图" % (g["name"], avail)
        else:
            head = "%d 个省级行政区 · %d 个可直接进入" % (len(g["regions"]), avail)
        sections.append(
            '    <section class="grp" data-group="%s">\n'
            '      <div class="grp-head"><h2>%s</h2><span class="grp-n">%s</span></div>\n'
            '      <div class="grid">\n        %s\n      </div>\n'
            '    </section>'
            % (escape(g["id"]), escape(g["name"]), escape(head), cards))
    s = payload["summary"]
    data_js = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (TEMPLATE
            .replace("%%SECTIONS%%", "\n".join(sections))
            .replace("%%MAPS%%", str(s["maps"]))
            .replace("%%PROVINCES%%", str(s["provinces"]))
            .replace("%%SPOTS%%", fmt_int(s["spots"]))
            .replace("%%GENERATED%%", payload["generated"])
            .replace("%%DATA%%", data_js))
    return html


def main():
    payload = build_catalog()
    os.makedirs(DIST, exist_ok=True)
    html = render(payload)
    index_path = os.path.join(DIST, "index.html")
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(html)
    regions_path = os.path.join(DIST, "regions.json")
    with open(regions_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    s = payload["summary"]
    print("written:", index_path, len(html.encode("utf-8")), "bytes | index.html | regions.json",
          "| groups %d | provinces %d | maps %d | views %d | spots %d"
          % (s["groups"], s["provinces"], s["maps"], s["views"], s["spots"]))
    for g in payload["groups"]:
        live = ["%s(%s)" % (r["code"], r["kind"]) for r in g["regions"] if r["href"]]
        if live:
            print("  %s: %s" % (g["name"], ", ".join(live)))


if __name__ == "__main__":
    main()
