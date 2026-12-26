"""生成地图目录页 dist/index.html 与目录数据 dist/regions.json。

用法：
    python shared/build_index.py

数据来源：
    regions/catalog.json   34 个省级行政区的分组、展示名、状态、版本日期
    dist/<code>/index.html 各区域产物（存在才可点击；景点数/城市数/体积从产物解析）

N40 起（全国版 cn 为多文件产物）：
    - 壳 dist/cn/index.html 里没有 window.__SPOTS，景点数改从 data/spots.js 分片解析
    - 体积口径 = 壳 + data/ 全部分片之和（单文件产物仍=壳体积）

契约：
    - 所有卡片链接一律相对路径 ./<code>/index.html（file://、exe、aiec.fun 三处通用）
    - 目录页不依赖外网资源；数据同时内联到 window.__REGIONS（file:// 下也能读）
    - catalogue 标记为 online/ready 的区域若缺 dist/<code>/index.html 则构建失败
"""
import datetime
import json
import os
import sys

SHARED = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SHARED)
CATALOG = os.path.join(ROOT, "regions", "catalog.json")
DIST = os.path.join(ROOT, "dist")

STATUS_LABEL = {
    "online": "已上线",
    "ready": "待上线",
    "wip": "制作中",
    "planned": "未开始",
}
STATUS_RANK = {"online": 0, "ready": 1, "wip": 2, "planned": 3}
NEED_ARTIFACT = ("online", "ready")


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


def fmt_int(n):
    return "{:,}".format(n)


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

    out_groups = []
    total_spots = 0
    avail_total = 0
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
            href = None
            if has_artifact:
                st = stats_for_code(code)
                if st:
                    spots, cities = st
                size_mb = payload_size_mb(code)
                if status in NEED_ARTIFACT:
                    href = "./%s/index.html" % code
                    total_spots += spots or 0
                    avail_total += 1
            rows.append({
                "code": code,
                "name": meta.get("name", code),
                "province": meta.get("province", ""),
                "status": status,
                "statusLabel": STATUS_LABEL[status],
                "date": meta.get("date") or "",
                "spots": spots,
                "cities": cities,
                "sizeMB": size_mb,
                "href": href,
                "_idx": idx,
            })
        rows.sort(key=lambda r: (STATUS_RANK[r["status"]], r["_idx"]))
        for r in rows:
            r.pop("_idx", None)
        out_groups.append({"id": g["id"], "name": g["name"], "regions": rows})

    payload = {
        "generated": datetime.date.today().isoformat(),
        "summary": {
            "available": avail_total,
            "provinces": len(seen),
            "spots": total_spots,
            "groups": len(out_groups),
        },
        "groups": out_groups,
    }
    return payload


def card_html(r):
    code = r["code"]
    status = r["status"]
    name = escape(r["name"])
    prov = escape(r["province"])
    label = escape(r["statusLabel"])
    if r["href"]:
        nums = ('<span><b>%s</b> 景点</span><span><b>%s</b> 城市</span>'
                % (fmt_int(r["spots"] or 0), fmt_int(r["cities"] or 0)))
        foot = '<span>%s · %s MB</span><span class="enter">进入地图 →</span>' % (
            escape(r["date"] or "—"), ("%g" % (r["sizeMB"] or 0)))
        return ('<a class="card avail st-%s" data-code="%s" data-status="%s" href="%s">'
                '<div class="top"><h3 class="pname">%s</h3><span class="badge %s">%s</span></div>'
                '<div class="prov">%s</div>'
                '<div class="nums">%s</div>'
                '<div class="foot">%s</div></a>'
                % (status, code, status, escape(r["href"]), name, status, label, prov, nums, foot))
    return ('<div class="card st-%s" data-code="%s" data-status="%s">'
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
<meta name="description" content="中国各区域 A 级景区 3D 旅行地图目录：单文件、离线可用、双击即开。">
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
.sub{margin:0;color:var(--txt2);font-size:14px;line-height:1.65;max-width:640px}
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
  position:relative;display:flex;flex-direction:column;gap:7px;min-width:0;min-height:128px;
  padding:14px 15px 12px;border-radius:13px;border:1px solid var(--line);
  background:var(--panel);color:inherit;text-decoration:none;overflow:hidden;
  transition:transform .16s ease,border-color .16s ease,background .16s ease;
}
.card.avail{cursor:pointer}
.card.avail:hover,.card.avail:focus-visible{transform:translateY(-2px);border-color:rgba(244,162,97,.55);background:var(--panel-hi);outline:none}
.card.st-online{border-left:3px solid var(--ok)}
.card.st-ready{border-left:3px solid var(--ready)}
.card.st-wip{border-left:3px solid var(--wip)}
.card.st-planned{border-left:3px solid rgba(255,255,255,.14);opacity:.72}
.card .top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.pname{margin:0;font-size:17px;font-weight:700;letter-spacing:.01em;overflow-wrap:anywhere}
.badge{flex:none;font-size:11px;line-height:1;padding:4px 8px;border-radius:99px;border:1px solid transparent;white-space:nowrap}
.badge.online{color:#0b2a1d;background:var(--ok)}
.badge.ready{color:#2b1f00;background:var(--ready)}
.badge.wip{color:#081a2b;background:var(--wip)}
.badge.planned{color:var(--txt3);border-color:var(--line2);background:rgba(255,255,255,.04)}
.prov{font-size:12px;color:var(--txt2);line-height:1.45;overflow-wrap:anywhere}
.nums{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--txt2);margin-top:1px}
.nums b{color:var(--txt);font-weight:600}
.foot{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:auto;font-size:11px;color:var(--txt3);flex-wrap:wrap}
.enter{color:var(--acc);font-weight:600}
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
    <p class="sub">把中国各区域的 A 级景区放在真实地形上 · 单文件、离线可用、双击即开</p>
    <div class="stats" id="summary">
      <span class="stat"><b>%%AVAIL%%</b><i>张地图已收录</i></span>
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
        sections.append(
            '    <section class="grp" data-group="%s">\n'
            '      <div class="grp-head"><h2>%s</h2><span class="grp-n">%d 个省级行政区 · %d 张已收录</span></div>\n'
            '      <div class="grid">\n        %s\n      </div>\n'
            '    </section>'
            % (escape(g["id"]), escape(g["name"]), len(g["regions"]), avail, cards))
    s = payload["summary"]
    data_js = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (TEMPLATE
            .replace("%%SECTIONS%%", "\n".join(sections))
            .replace("%%AVAIL%%", str(s["available"]))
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
          "| groups %d | provinces %d | available %d | spots %d"
          % (s["groups"], s["provinces"], s["available"], s["spots"]))
    for g in payload["groups"]:
        live = ["%s(%s)" % (r["code"], r["status"]) for r in g["regions"] if r["href"]]
        if live:
            print("  %s: %s" % (g["name"], ", ".join(live)))


if __name__ == "__main__":
    main()
