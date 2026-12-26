"""N43 门禁：地图页（全国图 / 上海周边 / 河南）侧栏「← 目录」返回入口（静态检查）。

背景：N41 把目录页 32 张省卡接进统一全国图深链，N42 给目录页加了搜索/筛选。
      但用户点进地图页以后，页面上没有任何回到目录页的入口（只能靠浏览器后退）。
      N43 在三张地图页的侧栏标题行（.sb-title）加「← 目录」链接 href="../index.html"：
        - 顶栏在 1600 宽已排满，不加按钮，放侧栏标题行（三种模式都可见）；
        - 纯 <a> + CSS，不改 JS，不占顶栏宽度。

判据（K1~K10）：
  K1  dist/cn/index.html、dist/sh/index.html、dist/henan/index.html 三个产物存在
  K2  三页各恰好 1 个 id="toCatalog" 的锚点
  K3  锚点 href == "../index.html"（相对路径），且解析到的 dist/index.html 存在
  K4  锚点位于 #sidebar 的 .sb-title 行内（不在顶栏、不在弹层）
  K5  锚点文案含「目录」，title 含「目录」，带非空 aria-label
  K6  构建后的内联 CSS 含 .catlink 与 .sbt-right 规则（模板/CSS 改动的管线生效）
  K7  锚点不带 target="_blank"（同页跳转回目录）
  K8  返回目的地 dist/index.html 是 N42 新目录页（含 #toolbar、#q、35 张卡片）
  K9  dist/index.html（目录页自身）不含 toCatalog（不自我循环）
  K10 锚点文案无 emoji（沿用 N37 约定；「←」是箭头符号不是 emoji）

用法：py -3 -X utf8 reports/check_n43_catalog_link.py
退出码：0 = 全过；1 = 有 FAIL。
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
TARGETS = ("cn", "sh", "henan")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u27BF]")

PASS = 0
FAIL = 0


def chk(cid, ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(("PASS " if ok else "FAIL ") + cid + " | " + msg)


def read_text(p):
    return p.read_text(encoding="utf-8", errors="replace")


def main():
    pages = {}
    missing = []
    for c in TARGETS:
        p = DIST / c / "index.html"
        if p.is_file():
            pages[c] = p
        else:
            missing.append(str(p))
    chk("K1 三个地图产物存在", not missing, "缺失=%s" % (missing or "无"))

    htmls = {c: read_text(p) for c, p in pages.items()}

    # K2 恰好 1 个锚点
    cnt = {c: h.count('id="toCatalog"') for c, h in htmls.items()}
    chk("K2 三页各恰好 1 个 id=toCatalog 锚点", all(v == 1 for v in cnt.values()) and len(cnt) == 3,
        str(cnt))

    # K3 href ../index.html 且目标存在
    href_bad = []
    for c, h in htmls.items():
        m = re.search(r'<a\b[^>]*\bid="toCatalog"[^>]*>', h)
        if not m:
            href_bad.append("%s:无锚点" % c)
            continue
        tag = m.group(0)
        if 'href="../index.html"' not in tag:
            href_bad.append("%s:%s" % (c, re.search(r'href="([^"]*)"', tag).group(1) if 'href=' in tag else "无href"))
        if 'id="toCatalog"' in tag and 'href' in tag:
            pass
    target_ok = (DIST / "index.html").is_file()
    chk("K3 锚点 href == ../index.html 且目标 dist/index.html 存在", not href_bad and target_ok,
        "异常=%s 目标=%s" % (href_bad or "无", target_ok))

    # K4 位于 #sidebar 的 .sb-title 行内
    place_bad = []
    for c, h in htmls.items():
        i = h.find('id="toCatalog"')
        j = h.find('id="sidebar"')
        k = h.find('<div class="sb-title">')
        k_end = h.find("</div>", k) if k >= 0 else -1
        in_sidebar = 0 <= j < i
        in_title = 0 <= k < i and (k_end < 0 or i < k_end)
        if not (in_sidebar and in_title):
            place_bad.append("%s:sidebar=%s title=%s" % (c, in_sidebar, in_title))
    chk("K4 锚点位于 #sidebar 的 .sb-title 行内", not place_bad, "异常=%s" % (place_bad or "无"))

    # K5 文案 / title / aria-label
    text_bad = []
    for c, h in htmls.items():
        m = re.search(r'<a\b[^>]*\bid="toCatalog"[^>]*>(.*?)</a>', h, re.S)
        if not m:
            text_bad.append("%s:无锚点" % c)
            continue
        tag, inner = m.group(0), m.group(1)
        if "目录" not in inner:
            text_bad.append("%s:文案=%r" % (c, inner.strip()))
        if not re.search(r'title="[^"]*目录[^"]*"', tag):
            text_bad.append("%s:title 缺目录" % c)
        if not re.search(r'aria-label="[^"]+"', tag):
            text_bad.append("%s:缺 aria-label" % c)
    chk("K5 锚点文案含「目录」+ title 含「目录」+ aria-label 非空", not text_bad,
        "异常=%s" % (text_bad or "无"))

    # K6 内联 CSS 含新规则
    css_bad = [c for c, h in htmls.items() if ".catlink" not in h or ".sbt-right" not in h]
    chk("K6 构建产物内联 CSS 含 .catlink 与 .sbt-right", not css_bad, "缺=%s" % (css_bad or "无"))

    # K7 无 target=_blank
    blank = [c for c, h in htmls.items()
             if re.search(r'<a\b[^>]*\bid="toCatalog"[^>]*\btarget="_blank"', h)]
    chk("K7 锚点不带 target=_blank（同页返回目录）", not blank, "异常=%s" % (blank or "无"))

    # K8 目的地是 N42 新目录页
    cat = read_text(DIST / "index.html") if (DIST / "index.html").is_file() else ""
    n_cards = cat.count('class="card ')
    ok8 = ('id="toolbar"' in cat and 'id="q"' in cat and 'id="chips"' in cat and n_cards == 35)
    chk("K8 目的地目录页为 N42 新模型（toolbar / q / chips / 35 卡）", ok8,
        "toolbar=%s q=%s chips=%s cards=%d" % ('id="toolbar"' in cat, 'id="q"' in cat,
                                               'id="chips"' in cat, n_cards))

    # K9 目录页自身不含 toCatalog
    chk("K9 目录页自身不含 toCatalog（不自我循环）", "toCatalog" not in cat,
        "出现次数=%d" % cat.count("toCatalog"))

    # K10 无 emoji
    emo_bad = []
    for c, h in htmls.items():
        m = re.search(r'<a\b[^>]*\bid="toCatalog"[^>]*>(.*?)</a>', h, re.S)
        if m and EMOJI_RE.search(m.group(1)):
            emo_bad.append(c)
    chk("K10 锚点文案无 emoji（← 箭头不算）", not emo_bad, "异常=%s" % (emo_bad or "无"))

    print("TOTAL=%d PASS=%d FAIL=%d" % (PASS + FAIL, PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
