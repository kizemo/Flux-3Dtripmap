# -*- coding: utf-8 -*-
"""r93 补丁：① 景区简称保留「保护区」；② 删两段图层面板说明；③ 默认视角 = 俯视 + 全景。

对每个目标文件做「精确替换 + 出现次数断言」，任何一条不匹配就整体中止（不写盘）。
改前先备份为 <file>.r93bak。
"""
import io
import os
import shutil
import sys

ROOT = r"G:\SH_tripmap"
APP = os.path.join(ROOT, "build", "app.js")
TPL = os.path.join(ROOT, "build", "index_template.html")
PS2 = os.path.join(ROOT, "build", "dedupe_spots_pass2.py")
MRG = os.path.join(ROOT, "build", "merge_spots_r91.py")

CHANGES = []


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, txt, newline):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(txt.replace("\n", newline))


def rep(txt, old, new, tag):
    n = txt.count(old)
    if n != 1:
        raise SystemExit("!! [%s] 期望出现 1 次，实际 %d 次：\n%s" % (tag, n, old[:160]))
    CHANGES.append(tag)
    return txt.replace(old, new, 1)


def main():
    app = read(APP)
    nl = "\r\n" if "\r\n" in app else "\n"
    print("app.js 换行风格 = %r" % ("CRLF" if nl == "\r\n" else "LF"))
    tpl = read(TPL)
    ps2 = read(PS2)
    mrg = read(MRG)

    # ---------- 需求 1：末尾「保护区」不剥 ----------
    app = rep(app,
        "                   '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省'];\n"
        "const NAME_SUFFIX = /(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)$/;",
        "                   '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省'];\n"
        "/* 2026-12-18 r93 需求 1：末尾「保护区」**不剥**。\n"
        "   旧规则把「保护区」也算通用后缀，于是「XX国家级自然保护区」被剥成「XX国家级自然」（截坏名），\n"
        "   「保护区」是法定地名用词，剥掉就认不出是哪座保护区 ⇒ 保留。\n"
        "   其余后缀（景区 / 风景区 / 风景名胜区 / 森林公园 / 地质公园 …）照旧剥，不受本条影响。 */\n"
        "const NAME_SUFFIX = /(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村)$/;",
        "app.js NAME_SUFFIX 去保护区")

    ps2 = rep(ps2,
        "    r'国家生态旅游示范区|文化产业园|度假村|保护区)$')",
        "    r'国家生态旅游示范区|文化产业园|度假村)$')   # 2026-12-18 r93：保护区不剥（同 app.js）",
        "dedupe_spots_pass2.py NAME_SUFFIX 去保护区")

    mrg = rep(mrg,
        '"文化产业园", "度假村", "保护区", "风景区", "旅游区", "景区", "度假区", "文化园")',
        '"文化产业园", "度假村", "风景区", "旅游区", "景区", "度假区", "文化园")',
        "merge_spots_r91.py 后缀表去保护区")

    # ---------- 需求 3：默认视角 = 俯视 + 全景 ----------
    app = rep(app,
        "const state = {\n  vex: 24.0,",
        "/* ---------- 视角常量与默认视角（2026-12-18 r93 需求 3：新开页面默认「俯视 + 全景」）---------- */\n"
        "const TOP_PITCH = Math.PI / 2;                 // 1.5708 rad = 90°，相机位于目标点正上方\n"
        "const TOP_EPS = 0.02;\n"
        "const PANO_DLAT = -0.6, PANO_DIST = 1200, PANO_PITCH = 0.74;\n"
        "/* 全景取景：图幅中心略南移（画面下沿留白），拉远到 1200 km，俯角 0.74 rad。 */\n"
        "function panoramaView() {\n"
        "  return { lon: (LON0 + LON1) / 2, lat: (LAT_TOP + LAT_BOT) / 2 + PANO_DLAT,\n"
        "           dist: PANO_DIST, pitch: PANO_PITCH };\n"
        "}\n"
        "/* 默认视角 = 全景取景 + 正俯视（2026-12-18 r93 需求 3）。\n"
        "   俯视时可视范围：垂直 2×dist×tan(22.5°) ≈ 0.828×dist；dist=1200 ⇒ 约 994 km，\n"
        "   而图幅高 MH ≈ 1020 km、实际有内容的纬度跨度 ≈ 737 km ⇒ 俯视也能看全整个区域。 */\n"
        "function defaultView() {\n"
        "  const p = panoramaView();\n"
        "  return { lon: p.lon, lat: p.lat, dist: p.dist, bearing: -0.35, pitch: TOP_PITCH };\n"
        "}\n"
        "const state = {\n  vex: 24.0,",
        "app.js 上移视角常量 + defaultView()")

    app = rep(app,
        "  topLock: false,        // 2026-12-18 需求 2：俯视锁定（见 setTopDown）\n"
        "  cam: { lon: 120.4, lat: 31.15, dist: 760, bearing: -0.42, pitch: 0.92 },",
        "  topLock: true,         // 2026-12-18 r93 需求 3：默认「俯视 + 全景」⇒ 俯视锁定默认开\n"
        "  cam: defaultView(),    // 2026-12-18 r93 需求 3：默认视角 = 全景取景 + 正俯视",
        "app.js state 默认俯视+全景")

    app = rep(app,
        "const ZOOM_REF = 760;                                   // 1× = 默认视角（state.cam.dist 初值）",
        "const ZOOM_REF = PANO_DIST;                             // 1× = 默认视角（= 全景取景距离 1200 km）",
        "app.js ZOOM_REF 对齐默认视角")

    app = rep(app,
        "/* ---------- 俯视：相机俯仰切到正上方（垂直向下看），再点一次恢复原角度 ---------- */\n"
        "const TOP_PITCH = Math.PI / 2;                 // 1.5708 rad = 90°，相机位于目标点正上方\n"
        "const TOP_EPS = 0.02;\n"
        "let pitchBeforeTop = null;",
        "/* ---------- 俯视：相机俯仰切到正上方（垂直向下看），再点一次恢复原角度 ---------- */\n"
        "/* TOP_PITCH / TOP_EPS 已上移到「视角常量」块（defaultView() 要用）。 */\n"
        "let pitchBeforeTop = null;",
        "app.js 删除旧 TOP_PITCH 定义")

    app = rep(app,
        "    state.cam.pitch = pitchBeforeTop != null ? pitchBeforeTop : 0.74;",
        "    state.cam.pitch = pitchBeforeTop != null ? pitchBeforeTop : PANO_PITCH;   // 没记原角度 ⇒ 回到全景俯角",
        "app.js setTopDown 恢复俯角用 PANO_PITCH")

    app = rep(app,
        "const PANO_DLAT = -0.6, PANO_DIST = 1200, PANO_PITCH = 0.74;\n"
        "function panoramaView() {\n"
        "  return { lon: (LON0 + LON1) / 2, lat: (LAT_TOP + LAT_BOT) / 2 + PANO_DLAT,\n"
        "           dist: PANO_DIST, pitch: PANO_PITCH };\n"
        "}\n",
        "/* PANO_DLAT / PANO_DIST / PANO_PITCH / panoramaView() 已上移到「视角常量」块（defaultView() 要用）。 */\n",
        "app.js 删除旧 PANO 定义")

    app = rep(app,
        "  if (!want) {\n"
        "    const pv = panoramaView();\n"
        "    state.cam.lon = pv.lon; state.cam.lat = pv.lat; state.cam.dist = pv.dist; state.cam.pitch = pv.pitch;\n"
        "    state.cur.lon = pv.lon; state.cur.lat = pv.lat; state.cur.dist = pv.dist; state.cur.pitch = pv.pitch;\n"
        "  } else {",
        "  if (!want) {\n"
        "    const dv = defaultView();\n"
        "    state.cam.lon = dv.lon; state.cam.lat = dv.lat; state.cam.dist = dv.dist;\n"
        "    state.cam.bearing = dv.bearing; state.cam.pitch = dv.pitch;\n"
        "    state.cur.lon = dv.lon; state.cur.lat = dv.lat; state.cur.dist = dv.dist;\n"
        "    state.cur.bearing = dv.bearing; state.cur.pitch = dv.pitch;\n"
        "  } else {",
        "app.js boot() 初始视角用 defaultView()")

    # ---------- 需求 2：删两段图层面板说明 ----------
    tpl = rep(tpl,
        "    <div class=\"hint\" style=\"margin-top:6px\"><b>底图与文本分离：</b>底图里<b>没有任何道路和文字</b>——"
        "🗺 地图 = 矢量渲染的无路无字底图，🛰 卫星 = 卫星影像 + 强晕渲。公路全部来自「🛣 公路网」矢量图层"
        "（清晰、可单独开关），地名与路名来自文本图层（「地名」分段、「路名标注」开关）；水系名是 DOM 标签图层"
        "（「水系名称」开关），与山峰名同级；「山名标签」开关只管山峰名称层，海拔数字标签与景区图钉不受它影响。"
        "关掉公路网后图上不再有任何公路，也不会有抹除痕迹。</div>\n",
        "",
        "index_template.html 删「底图与文本分离」说明段")

    tpl = rep(tpl,
        "    <div class=\"hint\" style=\"margin:0 0 6px;padding-top:0;border-top:0\">勾选框 = 该等级是否显示"
        "（不勾即整级隐藏）；点等级文字 = 只看这一档</div>\n",
        "",
        "index_template.html 删「勾选框 = …」说明段")

    # ---------- 写盘（先备份） ----------
    for path, txt in ((APP, app), (TPL, tpl), (PS2, ps2), (MRG, mrg)):
        shutil.copyfile(path, path + ".r93bak")
        nl2 = "\r\n" if "\r\n" in txt else "\n"
        write(path, txt, nl2)
        print("written: %s (%d bytes)" % (path, os.path.getsize(path)))

    print("\n=== 改动条目 ===")
    for i, c in enumerate(CHANGES, 1):
        print("%2d. %s" % (i, c))
    print("VERDICT = PATCHED (%d changes)" % len(CHANGES))


if __name__ == '__main__':
    main()
