# -*- coding: utf-8 -*-
"""2026-12-18 r89 补丁（需求 2 / 3 / 5 + 文案同步）。

一次性打完的改动：
  · build/app.js          水系名从「文本画布自绘」改成「DOM 标签（同山峰名级别）」，
                          遮罩对全等级生效（圈外锚点用圈内代表点重投影）；
                          tick() 改调 layoutWaterLabels；boot 里建 DOM 标签；
                          ctripUrl() 去掉 ?keyword= 搜索页兜底。
  · build/app.css         .lbl.watername 样式（与 .lbl.peakname 同规格）。
  · build/build_html.py   注入 window.__WATERREGION。
  · build/index_template.html  图层栏 / 关于里的文案同步。
  · build/verify_layers.mjs   水系隔离注释同步（隔离调用保留）。

幂等：每处替换都要求命中次数 == 1；命中数不对直接 SystemExit，不写任何盘。
"""
import os
import sys

ROOT = r"G:\SH_tripmap"
APP = os.path.join(ROOT, "build", "app.js")
CSS = os.path.join(ROOT, "build", "app.css")
BHP = os.path.join(ROOT, "build", "build_html.py")
TPL = os.path.join(ROOT, "build", "index_template.html")
VLY = os.path.join(ROOT, "build", "verify_layers.mjs")

LOG = []
LOGF = os.path.join(ROOT, "build", "logs", "patch_r89.txt")


def read(p):
    raw = open(p, "rb").read()
    crlf = b"\r\n" in raw
    t = raw.decode("utf-8")
    if crlf:
        t = t.replace("\r\n", "\n")
    return t, crlf


def write(p, t, crlf):
    if crlf:
        t = t.replace("\n", "\r\n")
    with open(p, "wb") as f:
        f.write(t.encode("utf-8"))


def rep(t, old, new, tag, count=1):
    n = t.count(old)
    if n != count:
        raise SystemExit("!! %s 命中 %d 次（应为 %d）—— 已中止，未写盘" % (tag, n, count))
    LOG.append("%-28s 命中 %d 次" % (tag, n))
    return t.replace(old, new)


# ---------------------------------------------------------------- app.js
NEW_WATER_FN = """/* 需求 3：水系名改成 DOM 标签后，每帧重新排版：
   ① 候选筛选（缩放限级 + 遮罩全等级生效 + 在屏幕内）
   ② 避让（地名 / 图钉 / 边界·山峰标签）
   ③ placeLabel 定位 DOM 标签 */
function layoutWaterLabels(w, h) {
  waterLabelStats.cand = 0; waterLabelStats.drawn = 0; waterLabelStats.names = []; waterLabelStats.boxes = [];
  waterLabelStats.rep = 0;
  // 先把上一帧上场的标签撤下来（只撤真正显示过的，避免每帧写 465 次 style）
  for (let i = 0; i < WL.length; i++) {
    const x = WL[i];
    if (x.drawn && x.el) hideLabel(x.el);
    x.drawn = false; x.usedRep = false;
  }
  if (!WL.length || !state.waterNameOn) return;
  const boxes = (placeStats.boxes || []).slice();               // 地名优先占位
  pins.forEach(p => {
    const el = p.label;
    if (!el || el.style.display === 'none' || !el._w || !p.screen.vis || !p.lbox) return;
    boxes.push(p.lbox);
  });
  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = l.kind === 'peakname' ? 46 : 34;
    boxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
  });
  const lim = waterRankLimit(state.cur.dist);
  const cand = [];
  for (let i = 0; i < WL.length; i++) {
    const x = WL[i];
    if (x.rank > lim) continue;                                // 远景不放次要水系
    let lon = x.lon, lat = x.lat, u = x.u, v = x.v;
    // 需求 2：5 小时遮罩对**全等级**生效（此前 rank0 被硬编码豁免，圈外的湖河名照样显示）。
    // 锚点在圈外 ⇒ 改用「该水体在圈内的代表点」重投影（make_water_region.py 产出）；
    // 没有代表点 ⇒ 整条隐藏，不再给地标级开口子。
    if (state.maskOn && maskAt(u, v) > 0.5) {
      const rep = waterRepOf(x);
      if (!rep) continue;
      const ruv = uvOfLonLat(rep[0], rep[1]);
      if (maskAt(ruv[0], ruv[1]) > 0.5) continue;
      lon = rep[0]; lat = rep[1]; u = ruv[0]; v = ruv[1];
      x.usedRep = true; waterLabelStats.rep++;
    }
    const wp = worldOfUV(u, v);
    const s = screenOf({ x: wp.x, y: wp.y, z: wp.z * state.vex + 0.2 });
    if (!(s.z < 1 && s.x > -40 && s.x < w + 40 && s.y > 70 && s.y < h + 20)) continue;
    x.sx = s.x; x.sy = s.y; x._lon = lon; x._lat = lat;
    cand.push(x);
  }
  waterLabelStats.cand = cand.length;
  cand.sort((a, b) => a.rank - b.rank);                         // rank0 先占位
  for (let i = 0; i < cand.length; i++) {
    const x = cand[i], el = x.el;
    if (!el) continue;
    if (el.style.display === 'none') el.style.display = 'block';
    if (el._dirty || el._cls !== el.className) {
      el._cls = el.className; el._dirty = false;
      el._w = el.offsetWidth; el._h = el.offsetHeight;
    }
    const hw = (el._w || 48) / 2 + 3;
    const hh = el._h || 18;
    const px = x.sx, py = x.sy;
    const top = py - hh - 2, bot = py + 4;
    let hit = false;
    for (let k = 0; k < boxes.length; k++) {
      const b = boxes[k];
      if (px + hw > b[0] && px - hw < b[2] && bot > b[1] && top < b[3]) { hit = true; break; }
    }
    if (hit) { hideLabel(el); continue; }
    boxes.push([px - hw, top, px + hw, bot]);
    if (waterLabelStats.boxes.length < 800) waterLabelStats.boxes.push([px - hw, top, px + hw, bot]);
    placeLabel(el, px, py);
    x.drawn = true;
    waterLabelStats.drawn++;
    if (waterLabelStats.names.length < 800) waterLabelStats.names.push([x.kind, x._lon, x._lat, x.name, x.rank, Math.round(px), Math.round(py)]);
  }
}
"""

NEW_DETAIL = """/* ---------- 详情面板 ---------- */
// 携程外链（2026-12-18 需求 5）：必须指向**景点详情页**，不是搜索页。
//   正确形态：https://you.ctrip.com/sight/{分区拼音}{分区id}/{businessId}.html
//   例：安吉龙王山 → https://you.ctrip.com/sight/anji686/55798.html
//   URL 里的数字 = 携程 businessId；前缀 = {分区拼音}{分区 id}。
// 数据源：window.__CTRIPPOI[spotId].url（build/make_ctrip_links.py 用
//   build/reports/ctrip_harvest.json 的 3840 条区域卡片离线匹配生成）。
// 未匹配到详情页 ⇒ 退回该城市的「景点列表页」（不带 keyword）；
//   旧口径「城市页 + ?keyword=xxx」实际落到携程**搜索页**（用户实测），已废弃。
function ctripUrl(s) {
  const db = window.__CTRIPPOI || {};
  const hit = db[s.id];
  if (hit && hit.url) return hit.url;
  return (window.__CTRIP || {})[s.city] || 'https://you.ctrip.com/sight/shanghai2.html';
}
"""


def patch_app():
    t, crlf = read(APP)
    # ① 水系段落：整段替换（索引定位，避免长段落逐字匹配失败）
    a = t.index("function drawWaterLabels(w, h) {")
    b = t.index("function setWaterName(on) {")
    LOG.append("%-28s 替换 %d 字符" % ("app.js 水系段落", b - a))
    t = t[:a] + NEW_WATER_FN + "\n" + t[b:]
    # ② tick() 调用改名
    t = rep(t, "\n  drawWaterLabels(w, h);\n", "\n  layoutWaterLabels(w, h);\n", "app.js tick 调用")
    # ③ boot 里建 DOM 标签（必须在 labelHost 就绪、tick 之前）
    t = rep(t, "\n  buildPeakLabels();\n  buildLevelLegend();\n",
            "\n  buildPeakLabels();\n  buildWaterLabels();\n  buildLevelLegend();\n", "app.js boot 顺序")
    # ④ 携程外链兜底
    a = t.index("/* ---------- 详情面板 ---------- */")
    b = t.index("function renderDetail(s) {")
    LOG.append("%-28s 替换 %d 字符" % ("app.js 携程外链段", b - a))
    t = t[:a] + NEW_DETAIL + t[b:]
    for bad in ("WATER_STYLE", "waterFont(", "WATER_HALO_W"):
        if bad in t:
            LOG.append("!! 警告：app.js 仍残留 %s" % bad)
    write(APP, t, crlf)


# ---------------------------------------------------------------- app.css
WATER_CSS = """/* 2026-12-18 需求 3：水系名称与「河山（山峰）名称」同一级别 ——
   同属 DOM 标签层、同样式规格（描边深底 + 圆角），不再是文本画布上的斜体字 */
.lbl.watername{font-size:12px;font-weight:700;letter-spacing:.5px;padding:2px 8px;
  pointer-events:none;cursor:default}
.lbl.watername.lake{color:#d8f3ff;background:rgba(10,38,58,.82);border-color:rgba(140,210,255,.55)}
.lbl.watername.river{color:#c6ecff;background:rgba(9,32,50,.78);border-color:rgba(110,190,240,.5)}
"""


def patch_css():
    t, crlf = read(CSS)
    i = t.index(".lbl.peakname{")
    j = t.index("\n", i)
    t = t[:j + 1] + WATER_CSS + t[j + 1:]
    LOG.append("%-28s 插入 %d 字符" % ("app.css watername", len(WATER_CSS)))
    write(CSS, t, crlf)


# ---------------------------------------------------------------- build_html.py
def patch_bhp():
    t, crlf = read(BHP)
    old1 = r'''    wlab_p = os.path.join(A, "water_labels.json")
    water_labels = json.load(open(wlab_p, encoding="utf-8")) if os.path.exists(wlab_p) else None
    if water_labels is None:
        print("!! 缺 water_labels.json：湖泊 / 河流名称不显示（先跑 python build\\make_water_labels.py）")'''
    new1 = old1 + r'''
    # 2026-12-18 需求 2：水系名锚点在 5h 圈外时，改用该水体在圈内的代表点重投影
    wreg_p = os.path.join(A, "water_region.json")
    water_region = json.load(open(wreg_p, encoding="utf-8")) if os.path.exists(wreg_p) else None
    if water_region is None:
        print("!! 缺 water_region.json：圈外水系名无法重投影到圈内（先跑 python build\\make_water_region.py）")'''
    t = rep(t, old1, new1, "build_html 读 water_region")
    old2 = r'''        "window.__WATERLABELS=" + json.dumps(water_labels, ensure_ascii=False, separators=(",", ":")) + ";\n"
        + sea_js + mask_js + roadmask_js + ctrip_js + ctrip_poi_js + extra'''
    new2 = r'''        "window.__WATERLABELS=" + json.dumps(water_labels, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "window.__WATERREGION=" + json.dumps(water_region, ensure_ascii=False, separators=(",", ":")) + ";\n"
        + sea_js + mask_js + roadmask_js + ctrip_js + ctrip_poi_js + extra'''
    t = rep(t, old2, new2, "build_html 注入 __WATERREGION")
    write(BHP, t, crlf)


# ---------------------------------------------------------------- index_template.html
def patch_tpl():
    t, crlf = read(TPL)
    t = rep(t,
            '<span>水系标注（文本图层：太湖 / 长江 等湖泊与河流名称）</span>',
            '<span>水系名称（标签图层：太湖 / 长江 等湖泊与河流名称，与山峰名同级）</span>',
            "tpl 图层栏水系行")
    t = rep(t,
            '地名、路名与水系名全部来自文本图层（「地名」分段、「路名标注」与「水系标注」开关）。',
            '地名与路名来自文本图层（「地名」分段、「路名标注」开关）；水系名是 DOM 标签图层（「水系名称」开关），与山峰名同级。',
            "tpl 底图文本说明")
    t = rep(t,
            '<p><b>携程外链</b>：景点详情里的携程链接指向<b>景点详情页</b>（形如 <code>you.ctrip.com/sight/城市/poiId.html</code>），不是搜索页；少数未匹配到详情页的景点退回该城市景点列表页并附带关键词。</p>',
            '<p><b>携程外链</b>：景点详情里的携程链接指向<b>景点详情页</b>（形如 <code>you.ctrip.com/sight/anji686/55798.html</code>），不是搜索页；少数未匹配到详情页的景点退回该城市的景点列表页（不再使用带关键词的搜索链接）。</p>',
            "tpl 携程外链说明")
    write(TPL, t, crlf)


# ---------------------------------------------------------------- verify_layers.mjs
def patch_vly():
    t, crlf = read(VLY)
    old = """// 2026-12-18 起水系名（湖泊 / 河流）也画在同一块 #geo 文本画布上。
// 量「地名级别墨迹」前先把水系标注关掉，否则「lv=0 画布应当全空」这条判据
// 会被水系名墨迹打破（是判据没隔离图层，不是产品缺陷）。"""
    new = """// 2026-12-18 起水系名（湖泊 / 河流）已改成 DOM 标签层（.lbl.watername，与山峰名同级），
// 不再画在 #geo 文本画布上。下面这两次开关是为兼容旧口径保留的隔离：理论上已不影响墨迹，
// 仍然保留，万一水系名回退到画布实现时这条判据不会被打破。"""
    t = rep(t, old, new, "verify_layers 注释")
    write(VLY, t, crlf)


if __name__ == "__main__":
    patch_app()
    patch_css()
    patch_bhp()
    patch_tpl()
    patch_vly()
    os.makedirs(os.path.dirname(LOGF), exist_ok=True)
    with open(LOGF, "w", encoding="utf-8") as f:
        f.write("patch_r89 OK\n" + "\n".join(LOG) + "\n")
    print("patch_r89 OK")
    for line in LOG:
        print("  " + line)
