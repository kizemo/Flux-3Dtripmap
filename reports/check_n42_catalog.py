"""N42 门禁：目录页搜索/筛选工具条 + 「独立单省页 vs 全国库」口径脚注（静态数据门禁）。

背景：N41 把 32 张死卡片接进统一全国图深链，并让省视图卡片数字取全国库现场统计。
      但「上海周边 2,578 / 河南 245（独立单省页）」与「全国图同名视图 3,036 / 349」
      两套数字的关系没在页面上交代；目录页 35 张卡也只能靠滚动找。
      N42 给目录页加：搜索框（省名 / 拼音 / 代码）+ 类型筛选（全部 35 / 独立地图 3 / 全国图内视图 32）
      + 实时计数 + 空态提示 + 口径脚注（脚注数字由生成器按 spots.json 现场算出，不写死）。

判据（M1~M12）：
  M1  regions.json 与 index.html 内嵌 __REGIONS 一致，且 payload 带非空 footnote
  M2  工具条结构完整：toolbar / input#q[type=search][aria-label] / chips 三枚 / qcount 默认文案 / qempty[hidden]
  M3  chip 上的计数 == payload.summary（全部 35 / 独立地图 3 / 全国图内视图 32）
  M4  35 张卡片都带 data-py，且 data-py == views[code].py（cn 取 views.all.py）
  M5  脚注数字现场核对：7,809 / 390、henan 视图 349、sh 视图 3,036、sh 收窄后 2,872、sh 卡 2,578、henan 卡 245、32 张
  M6  脚注不含禁用词（单文件 / 待上线 / 暂未收录）
  M7  筛选 JS 接线齐全：input 监听、chip 点击、hidden 属性、qcount 更新、qempty 开关、/ 与 Escape 快捷键
  M8  无 JS 降级：head 里给 <html> 加 .js 类，CSS 以 html.js .toolbar 控制显示
  M9  隐藏规则是 display:none!important（.card[hidden] / .grp[hidden]，否则 display:flex 会盖掉 hidden）
  M10 页面离线自足：toolbar/footnote 不引入任何 http(s) 外链
  M11 8 个分组、35 张卡片、kind ∈ {map,view} 与 payload 一致（无死卡片回潮）
  M12 页面全文不含「暂未收录」/「待上线」/「单文件」

用法：py -3 -X utf8 reports/check_n42_catalog.py
退出码：0 = 全过；1 = 有 FAIL。
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
VIEWS = ROOT / "regions" / "cn" / "views.json"
SPOTS_JSON = ROOT / "regions" / "cn" / "spots.json"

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


def fmt_int(n):
    return "{:,}".format(n)


def main():
    reg_path = DIST / "regions.json"
    idx_path = DIST / "index.html"
    if not reg_path.is_file() or not idx_path.is_file():
        print("FAIL M0 | 目录页产物缺失：%s / %s" % (reg_path, idx_path))
        print("TOTAL=1 PASS=0 FAIL=1")
        return 1

    payload = json.loads(read_text(reg_path))
    html = read_text(idx_path)
    views_raw = json.loads(read_text(VIEWS))
    views_list = views_raw.get("views") if isinstance(views_raw, dict) else views_raw
    views = {v["code"]: v for v in views_list}
    spots_doc = json.loads(read_text(SPOTS_JSON))
    spots = spots_doc.get("spots") if isinstance(spots_doc, dict) else spots_doc

    cards = []
    for g in payload["groups"]:
        for r in g["regions"]:
            cards.append(r)

    # ── M1 两处 payload 一致 + footnote 非空 ────────────────────────────────
    inline = None
    i = html.find("window.__REGIONS=")
    if i >= 0:
        try:
            inline, _ = json.JSONDecoder().raw_decode(html, i + len("window.__REGIONS="))
        except ValueError:
            inline = None
    fn = payload.get("footnote") or ""
    chk("M1 regions.json 与内嵌 __REGIONS 一致且带 footnote", inline == payload and len(fn) > 40,
        "inline=%s footnote_len=%d" % ("一致" if inline == payload else "不一致", len(fn)))

    # ── M2 工具条结构 ──────────────────────────────────────────────────────
    m_tb = re.search(r'<div class="toolbar" id="toolbar">(.*?)</div>\s*<p class="qempty"', html, re.S)
    tb = m_tb.group(1) if m_tb else ""
    ok_q = bool(re.search(r'<input id="q"[^>]*type="search"[^>]*aria-label="[^"]+"', tb))
    ok_chips = len(re.findall(r'<button[^>]*class="chip[^"]*"[^>]*data-kind="(all|map|view)"', tb)) == 3
    ok_cnt = 'id="qcount"' in tb and ("显示 %d / %d 个区域" % (len(cards), len(cards))) in tb
    ok_empty = bool(re.search(r'<p class="qempty" id="qempty" hidden>', html))
    chk("M2 工具条结构完整（q / 3 chips / qcount 默认文案 / qempty hidden）",
        bool(m_tb) and ok_q and ok_chips and ok_cnt and ok_empty,
        "toolbar=%s q=%s chips=%s count=%s empty=%s" % (bool(m_tb), ok_q, ok_chips, ok_cnt, ok_empty))

    # ── M3 chip 计数 == summary ────────────────────────────────────────────
    s = payload["summary"]
    m_all = re.search(r'data-kind="all"[^>]*>全部\s*<i>(\d+)</i>', tb)
    m_map = re.search(r'data-kind="map"[^>]*>独立地图\s*<i>(\d+)</i>', tb)
    m_view = re.search(r'data-kind="view"[^>]*>全国图内视图\s*<i>(\d+)</i>', tb)
    got = tuple(int(m.group(1)) if m else None for m in (m_all, m_map, m_view))
    want = (len(cards), s.get("maps"), s.get("views"))
    chk("M3 chip 计数 == summary（全部 / 独立地图 / 全国图内视图）", got == want,
        "页面=%s 期望=%s" % (got, want))

    # ── M4 每卡 data-py == views[code].py（cn 取 views.all.py） ────────────
    bad_py = []
    for r in cards:
        code = r["code"]
        want_py = ((views.get(code) or {}).get("py") or "") if code != "cn" else ((views.get("all") or {}).get("py") or "")
        m = re.search(r'data-code="%s"[^>]*data-py="([^"]*)"' % re.escape(code), html)
        if not m:
            bad_py.append("%s:缺 data-py" % code)
        elif m.group(1) != want_py:
            bad_py.append("%s:%r!=%r" % (code, m.group(1), want_py))
        elif not want_py:
            bad_py.append("%s:空" % code)
    chk("M4 35 张卡片 data-py == views.py（含 cn→all）", not bad_py,
        "异常=%s" % (bad_py[:6] if bad_py else "无（%d 张全部一致）" % len(cards)))

    # ── M5 脚注数字现场核对 ────────────────────────────────────────────────
    def prov_count(provs):
        ps = set(provs or [])
        return len([x for x in spots if x.get("prov") in ps])

    nat_n = len(spots)
    nat_city = len({x.get("city") for x in spots if x.get("city")})
    he_f = (views.get("henan") or {}).get("filter") or {}
    sh_f = (views.get("sh") or {}).get("filter") or {}
    he_v = prov_count(he_f.get("provinces"))
    sh_v = prov_count(sh_f.get("provinces"))
    sh_pc = sh_f.get("provCities") or {}
    sh_narrow = len([x for x in spots if x.get("prov") in set(sh_f.get("provinces") or [])
                     and (not sh_pc.get(x.get("prov")) or x.get("city") in sh_pc.get(x.get("prov")))])
    by_code = {r["code"]: r for r in cards}
    sh_card = (by_code.get("sh") or {}).get("spots")
    he_card = (by_code.get("henan") or {}).get("spots")
    need = [("全国库", nat_n), ("全国城市", nat_city), ("河南视图", he_v), ("上海周边视图", sh_v),
            ("上海周边收窄", sh_narrow), ("sh 卡片", sh_card), ("henan 卡片", he_card)]
    miss = [("%s=%s" % (k, fmt_int(v) if isinstance(v, int) else v)) for k, v in need
            if not isinstance(v, int) or (fmt_int(v) not in fn and str(v) not in fn)]
    also = [("%d 张" % s.get("views"))] if ("%d 张" % s.get("views")) not in fn else []
    chk("M5 脚注数字 == spots.json 现场统计（7,809/390/349/3,036/2,872/2,578/245/32 张）",
        not miss and not also and bool(fn),
        "缺=%s %s" % (miss or "无", also or ""))

    # ── M6 脚注禁用词 ──────────────────────────────────────────────────────
    banned_fn = [w for w in ("单文件", "待上线", "暂未收录") if w in fn]
    chk("M6 脚注不含禁用词（单文件 / 待上线 / 暂未收录）", not banned_fn,
        "命中=%s" % (banned_fn or "无"))

    # ── M7 筛选 JS 接线 ────────────────────────────────────────────────────
    toks = ["addEventListener('input'", "addEventListener('click'", "setAttribute('hidden'",
            "removeAttribute('hidden'", "qcount", "qempty", "e.key==='/'", "e.key==='Escape'"]
    miss_tok = [t for t in toks if t not in html]
    chk("M7 筛选 JS 接线齐全（input/chip/hidden/qcount/qempty/快捷键）", not miss_tok,
        "缺=%s" % (miss_tok or "无"))

    # ── M8 无 JS 降级 ──────────────────────────────────────────────────────
    ok_js = "document.documentElement.classList.add('js')" in html and "html.js .toolbar{display:flex" in html
    chk("M8 无 JS 降级：html.js 控制 toolbar 显示", ok_js, "js类=%s" % ok_js)

    # ── M9 hidden 强制隐藏规则 ─────────────────────────────────────────────
    ok_hid = ".grp[hidden],.card[hidden]{display:none!important}" in html
    chk("M9 [hidden] 强制 display:none!important", ok_hid, "规则=%s" % ok_hid)

    # ── M10 离线自足（页面无外链） ─────────────────────────────────────────
    ext = re.findall(r'(?:src|href)="(https?://[^"]+)"', html)
    chk("M10 目录页离线自足（无 http(s) 外链）", not ext, "外链=%s" % (ext[:3] if ext else "无"))

    # ── M11 分组/卡片/kind ─────────────────────────────────────────────────
    n_grp = len(re.findall(r'<section class="grp" data-group="', html))
    kinds = [r.get("kind") for r in cards]
    chk("M11 8 分组 / 35 卡 / kind 全为 map|view",
        n_grp == 8 and len(cards) == 35 and all(k in ("map", "view") for k in kinds),
        "groups=%d cards=%d kinds=%s" % (n_grp, len(cards), sorted(set(kinds))))

    # ── M12 全文无禁用词 ───────────────────────────────────────────────────
    hit = {w: html.count(w) for w in ("暂未收录", "待上线", "单文件") if w in html}
    chk("M12 页面全文不含「暂未收录」/「待上线」/「单文件」", not hit, "命中=%s" % (hit or "无"))

    print("TOTAL=%d PASS=%d FAIL=%d" % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
