# -*- coding: utf-8 -*-
"""r91 补丁：需求 1/2/3/5（等级勾选框 / 山名标签开关 / 山名判据 / 水系配色）
用法：python build\\_patch_r91.py
原子性：任一 old 串匹配不到或匹配多次 ⇒ 全部不写盘。
"""
import io, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_JS = [
# ---- 需求 2：state 增加 peakNameOn ----
("""  baseOn: true, roadOn: true, roadNameOn: true, waterNameOn: true, placeLv: 2, mapMode: 'map',""",
 """  baseOn: true, roadOn: true, roadNameOn: true, waterNameOn: true, peakNameOn: true, placeLv: 2, mapMode: 'map',"""),

# ---- 需求 3：山名判据改为「显示名以山/峰等结尾」 ----
("""/* 山区景区：标签显示「景区名」而不是海拔。
   判定：标签含 名山 / 森林公园 / 丹霞 / 山岳，或名字带「山/岭/峰」且所在地海拔 ≥ 150 m。 */
const MOUNTAIN_TAG = /名山|森林公园|丹霞|山岳|地质公园/;
const MOUNTAIN_NAME = /[山岭峰]/;
function elevOfSpot(s) { const [u, v] = uvOfSpot(s); return elevAtU(u, v); }
function isMountainSpot(s) {
  if (MOUNTAIN_TAG.test(s.tag || '')) return true;
  return MOUNTAIN_NAME.test(s.name || '') && elevOfSpot(s) >= 150;
}""",
 """/* 山区景区：标签显示「景区名」而不是海拔。
   2026-12-18 需求 3（r91）：判据从「名字**含**山/岭/峰 且当地海拔 ≥150 m，或 tag 命中
   名山 / 森林公园 / 丹霞 / 山岳 / 地质公园」改成「**最终显示名以山/峰/岭/岗/崖/尖/嶂/崮/岫结尾**」。
   旧判据把「径山寺」「莫干山北野萤火虫」「寒山湖」这类只是名字里带「山」的非山景点
   也当成山区景区，挂上山形图标 + 山名标签。
   现在只认**真正显示出去的那个名字**的结尾
   （shortName = cleanName，已剥掉「风景区 / 景区 / 国家森林公园」等通用后缀）。 */
const MOUNTAIN_SUFFIX = /[山峰岭岗崖尖嶂崮岫]$/;
function elevOfSpot(s) { const [u, v] = uvOfSpot(s); return elevAtU(u, v); }
function isMountainSpot(s) { return MOUNTAIN_SUFFIX.test(shortName(s)); }"""),

# ---- 需求 1：等级勾选框（图例每级一个 checkbox）+ 需求 2：山名开关函数 ----
("""function buildLevelLegend() {
  const host = document.getElementById('lvLegend');
  if (!host) return;
  const cnt = {};
  SPOTS.forEach(s => { const k = lvKey(s); cnt[k] = (cnt[k] || 0) + 1; });
  let html = '';
  ['5A', '4A', '3A', '2A', '1A'].forEach(k => {
    if (!cnt[k]) return;
    html += `<div class="lg-row lvrow" data-lv="${k}" title="点击只看 / 取消 ${k} 级景区"><i class="lv lv${k.charAt(0)}">${k}</i>${k} 级景区 · ${cnt[k]} 处${k === '5A' ? ' · 双环' : ''}</div>`;
  });
  html += `<div class="lg-row lvrow" data-lv="无" title="点击只看 / 取消未评级景点"><span class="lg-bar" style="background:transparent;border:1px dashed rgba(255,255,255,.35)"></span>未评级 · ${cnt['无'] || 0} 处</div>`;
  host.innerHTML = html;
  host.querySelectorAll('.lvrow').forEach(r => {
    r.addEventListener('click', () => toggleLv(r.dataset.lv));
  });
}
/* 侧栏等级 chip 与图例等级行保持同一份状态 */
function syncLvChips() {
  document.querySelectorAll('.lvchip').forEach(ch => ch.classList.toggle('off', !state.lvFilter[ch.dataset.lv]));
  document.querySelectorAll('.lvrow').forEach(r => r.classList.toggle('off', !state.lvFilter[r.dataset.lv]));
}""",
 """function buildLevelLegend() {
  const host = document.getElementById('lvLegend');
  if (!host) return;
  const cnt = {};
  SPOTS.forEach(s => { const k = lvKey(s); cnt[k] = (cnt[k] || 0) + 1; });
  let html = '';
  ['5A', '4A', '3A', '2A', '1A'].forEach(k => {
    if (!cnt[k]) return;
    html += `<div class="lg-row lvrow" data-lv="${k}" title="勾选框：该等级显示 / 隐藏；点文字：只看 / 取消 ${k} 级景区"><input type="checkbox" class="lvchk" data-lv="${k}" checked><i class="lv lv${k.charAt(0)}">${k}</i>${k} 级景区 · ${cnt[k]} 处${k === '5A' ? ' · 双环' : ''}</div>`;
  });
  html += `<div class="lg-row lvrow" data-lv="无" title="勾选框：未评级景点显示 / 隐藏；点文字：只看 / 取消未评级景点"><input type="checkbox" class="lvchk" data-lv="无" checked><span class="lg-bar" style="background:transparent;border:1px solid rgba(255,255,255,.35)"></span>未评级 · ${cnt['无'] || 0} 处</div>`;
  host.innerHTML = html;
  host.querySelectorAll('.lvrow').forEach(r => {
    r.addEventListener('click', e => {
      if (e.target.closest('input,label')) return;      // 勾选框自己处理，不触发「只看这一档」
      toggleLv(r.dataset.lv);
    });
  });
  // 2026-12-18 需求 1（r91）：景区等级勾选框 —— 只有勾选的等级才显示（地图图钉 + 侧栏列表）
  host.querySelectorAll('.lvchk').forEach(cb => {
    cb.addEventListener('click', e => e.stopPropagation());
    cb.addEventListener('change', () => setLvChecked(cb.dataset.lv, cb.checked));
  });
  syncLvChips();
}
/* 只勾选的等级才显示：改 lvFilter ⇒ 图钉 / 侧栏列表 / 导览顺序一起跟上
   （缩放闸门 LV_GATE / NAME_GATE 不动 —— 勾选与「推近才显名」是两件事） */
function setLvChecked(k, on) {
  if (!(k in state.lvFilter)) return;
  state.lvFilter[k] = !!on;
  syncLvChips();
  state.listLimit = 150;
  applyFilters();
}
/* 侧栏等级 chip、图例等级行与等级勾选框保持同一份状态 */
function syncLvChips() {
  document.querySelectorAll('.lvchip').forEach(ch => ch.classList.toggle('off', !state.lvFilter[ch.dataset.lv]));
  document.querySelectorAll('.lvrow').forEach(r => r.classList.toggle('off', !state.lvFilter[r.dataset.lv]));
  document.querySelectorAll('.lvchk').forEach(cb => { cb.checked = !!state.lvFilter[cb.dataset.lv]; });
}"""),

# ---- 需求 2：setPeakName ----
("""function setWaterName(on) {
  state.waterNameOn = !!on;
  const cb = document.getElementById('lyWaterName');
  if (cb) cb.checked = state.waterNameOn;
}""",
 """function setWaterName(on) {
  state.waterNameOn = !!on;
  const cb = document.getElementById('lyWaterName');
  if (cb) cb.checked = state.waterNameOn;
}
/* 2026-12-18 需求 2（r91）：山名标签开关（只管山峰名称层，不动海拔标签与景区图钉） */
function setPeakName(on) {
  state.peakNameOn = !!on;
  const cb = document.getElementById('lyPeakName');
  if (cb) cb.checked = state.peakNameOn;
}"""),

# ---- 需求 2：tick 里按开关隐藏山名标签 ----
("""  isoLabels.forEach(l => {
    const wp = l.world;
    const s = screenOf({ x: wp.x, y: wp.y, z: wp.z * state.vex + 0.4 });
    const vis = s.z < 1 && s.x > -70 && s.x < w + 70 && s.y > -30 && s.y < h + 30;
    l.sx = s.x; l.sy = s.y; l.vis = vis;""",
 """  isoLabels.forEach(l => {
    const wp = l.world;
    const s = screenOf({ x: wp.x, y: wp.y, z: wp.z * state.vex + 0.4 });
    let vis = s.z < 1 && s.x > -70 && s.x < w + 70 && s.y > -30 && s.y < h + 30;
    // 2026-12-18 需求 2（r91）：山名标签可单独关掉（海拔标签 lbl.peak 不受影响）
    if (l.kind === 'peakname' && !state.peakNameOn) vis = false;
    l.sx = s.x; l.sy = s.y; l.vis = vis;"""),

# ---- 需求 2：面板开关绑定 ----
("""  const wnCb = document.getElementById('lyWaterName');
  if (wnCb) {
    wnCb.checked = state.waterNameOn;
    wnCb.addEventListener('change', () => setWaterName(wnCb.checked));
  }
  setPlaceLv(state.placeLv);""",
 """  const wnCb = document.getElementById('lyWaterName');
  if (wnCb) {
    wnCb.checked = state.waterNameOn;
    wnCb.addEventListener('change', () => setWaterName(wnCb.checked));
  }
  // 2026-12-18 需求 2（r91）：山名标签勾选框
  const pnCb = document.getElementById('lyPeakName');
  if (pnCb) {
    pnCb.checked = state.peakNameOn;
    pnCb.addEventListener('change', () => setPeakName(pnCb.checked));
  }
  setPlaceLv(state.placeLv);"""),

# ---- 需求 1/2：「全部显示」按钮也要带上新开关 ----
("""      const wcb = document.getElementById('lyWaterName');
      if (wcb) { wcb.checked = true; setWaterName(true); }
      setRoad(true);""",
 """      const wcb = document.getElementById('lyWaterName');
      if (wcb) { wcb.checked = true; setWaterName(true); }
      const pcb = document.getElementById('lyPeakName');
      if (pcb) { pcb.checked = true; setPeakName(true); }
      // 2026-12-18 需求 1（r91）：景区等级勾选框全开
      Object.keys(state.lvFilter).forEach(k => { state.lvFilter[k] = true; });
      syncLvChips();
      state.listLimit = 150;
      applyFilters();
      setRoad(true);"""),

# ---- 探针接口：layers.peaks 增加 on/set ----
("""      peaks: { stats: () => Object.assign({}, peakLabelStats),
               labels: () => isoLabels.map(l => ({ kind: l.kind, text: l.el.textContent })) }""",
 """      peaks: { stats: () => Object.assign({}, peakLabelStats),
               on: () => state.peakNameOn, set: setPeakName,
               labels: () => isoLabels.map(l => ({ kind: l.kind, text: l.el.textContent })) }"""),
]

TPL = [
# ---- 需求 2：山名勾选框 ----
("""    <label class="ly-row"><input type="checkbox" id="lyWaterName" checked><span>水系名称（标签图层：太湖 / 长江 等湖泊与河流名称，与山峰名同级）</span></label>""",
 """    <label class="ly-row"><input type="checkbox" id="lyWaterName" checked><span>水系名称（标签图层：太湖 / 长江 等湖泊与河流名称，与山峰名同级）</span></label>
    <label class="ly-row"><input type="checkbox" id="lyPeakName" checked><span>山名标签（标签图层：黄山 / 三清山 等真山名称；只认名字以「山 / 峰」等结尾的）</span></label>"""),

# ---- 需求 1：等级勾选框说明 ----
("""    <h5 style="margin-top:11px">景区等级（A 级旅游景区）</h5>
    <div id="lvLegend"></div>""",
 """    <h5 style="margin-top:11px">景区等级（A 级旅游景区）</h5>
    <div class="hint" style="margin:0 0 6px;padding-top:0;border-top:0">勾选框 = 该等级是否显示（不勾即整级隐藏）；点等级文字 = 只看这一档</div>
    <div id="lvLegend"></div>"""),

# ---- 需求 5：提示文案补一句 ----
("""水系名是 DOM 标签图层（「水系名称」开关），与山峰名同级。""",
 """水系名是 DOM 标签图层（「水系名称」开关），与山峰名同级；「山名标签」开关只管山峰名称层，海拔数字标签与景区图钉不受它影响。"""),
]

CSS = [
# ---- 需求 5：水系标签改亮青蓝 + 柔光，与山名深绿彻底拉开 ----
(""".lbl.peakname{font-size:12px;font-weight:700;color:#eaffd8;background:rgba(10,32,18,.82);border-color:rgba(160,230,150,.55);padding:2px 8px;letter-spacing:.5px}""",
 """.lbl.peakname{font-size:12px;font-weight:700;color:#eaffd8;background:rgba(6,26,14,.92);border-color:rgba(150,220,140,.62);padding:2px 8px;letter-spacing:.5px;box-shadow:0 0 10px rgba(18,58,28,.45)}"""),
(""".lbl.watername.lake{color:#d8f3ff;background:rgba(10,38,58,.82);border-color:rgba(140,210,255,.55)}
.lbl.watername.river{color:#c6ecff;background:rgba(9,32,50,.78);border-color:rgba(110,190,240,.5)}""",
 """/* 2026-12-18 需求 5（r91）：水系标签改**亮青蓝 + 蓝色柔光**，与山名标签的深绿彻底拉开色相 */
.lbl.watername.lake{color:#eaf9ff;background:rgba(16,104,152,.9);border-color:rgba(150,228,255,.8);box-shadow:0 0 12px rgba(56,189,248,.5)}
.lbl.watername.river{color:#d8f2ff;background:rgba(12,74,130,.86);border-color:rgba(118,205,255,.66);box-shadow:0 0 9px rgba(56,189,248,.34)}"""),
# ---- 需求 1：等级勾选框样式 ----
(""".lg-row{display:flex;align-items:center;gap:8px;margin:4px 0;color:var(--txt2)}""",
 """.lg-row{display:flex;align-items:center;gap:8px;margin:4px 0;color:var(--txt2)}
/* 2026-12-18 需求 1（r91）：景区等级勾选框 */
.lg-row input[type=checkbox]{width:13px;height:13px;flex:0 0 auto;margin:0 2px 0 0;accent-color:#7cc35a;cursor:pointer}
.lg-row.lvrow.off{opacity:.4}"""),
]

BUNDLE = [
    ("build/app.js", APP_JS),
    ("build/index_template.html", TPL),
    ("build/app.css", CSS),
]

def load(rel):
    p = os.path.join(ROOT, rel)
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        raw = f.read()
    crlf = '\r\n' in raw
    return raw.replace('\r\n', '\n'), crlf

def save(rel, txt, crlf):
    p = os.path.join(ROOT, rel)
    out = txt.replace('\n', '\r\n') if crlf else txt
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(out)

staged = []
for rel, pairs in BUNDLE:
    txt, crlf = load(rel)
    for i, (old, new) in enumerate(pairs):
        n = txt.count(old)
        if n != 1:
            print("ABORT %s pair#%d matched %d times" % (rel, i, n))
            print("--- old head: %r" % old[:120])
            sys.exit(2)
        txt = txt.replace(old, new, 1)
    staged.append((rel, txt, crlf))
    print("OK staged %s (%d edits, crlf=%s)" % (rel, len(pairs), crlf))

for rel, txt, crlf in staged:
    save(rel, txt, crlf)
    print("WROTE %s" % rel)
print("PATCH_R91_DONE")
