// r92 专项探针 v3：需求1 景区重复去重 + 需求2 山系标签悬停置顶（几何兜底后按「行为」判定）
// 用法：node build\_probe_r92.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_r92_probe.txt';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 300)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);

const frames = (n = 10) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

const L = [];
let FAILED = 0;
const check = (name, cond, detail) => {
  L.push((cond ? '[PASS] ' : '[FAIL] ') + name + (detail ? '  | ' + detail : ''));
  if (!cond) FAILED++;
};

const setView = async (c) => {
  await page.evaluate(v => {
    const a = window.__app;
    if (v.lon != null) {
      a.state.cam.lon = v.lon; a.state.cam.lat = v.lat; a.state.cam.dist = v.dist;
      a.state.cur.lon = v.lon; a.state.cur.lat = v.lat; a.state.cur.dist = v.dist;
    }
    a.layers.places.set(4);
  }, c);
  await frames(60);
  await page.waitForTimeout(800);
  await frames(20);
};

async function collect() {
  return await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('#labels .lbl').forEach(el => {
      const nm = el.querySelector('.nm');
      const text = (nm ? nm.textContent : el.textContent || '').trim();
      const hidden = el.style.display === 'none';
      const isPeak = el.classList.contains('peakname');
      if (!isPeak && (hidden || !el.offsetWidth)) return;
      if (!text) return;
      const r = el.getBoundingClientRect();
      out.push({ text, cls: el.className, hidden, isPeak,
        x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) });
    });
    return { labels: out,
      domPeak: document.querySelectorAll('#labels .lbl.peakname').length,
      visPeak: out.filter(o => o.isPeak && !o.hidden).length };
  });
}

// ---------------- 需求1 ----------------
const views = [
  { tag: '全景', lon: null, lat: null, dist: null },
  { tag: '舟山', lon: 122.30, lat: 29.95, dist: 220 },
  { tag: '舟山近', lon: 122.36, lat: 29.99, dist: 90 }
];
for (const v of views) {
  await setView(v);
  const d = await collect();
  const vis = d.labels.filter(o => !o.hidden);
  L.push('================ 视角: ' + v.tag + ' ================');
  L.push('可见标签总数=' + vis.length + ' | peakname DOM总数=' + d.domPeak +
    ' | peakname可见=' + d.visPeak + ' | peakname被去重隐藏=' +
    d.labels.filter(o => o.isPeak && o.hidden).length);

  const byText = {};
  vis.forEach(l => (byText[l.text] = byText[l.text] || []).push(l));
  let overlapDup = 0; const farDup = [];
  Object.keys(byText).forEach(k => {
    const g = byText[k];
    if (g.length < 2) return;
    let mind = 1e9;
    for (let i = 0; i < g.length; i++) for (let j = i + 1; j < g.length; j++)
      mind = Math.min(mind, Math.hypot(g[i].x - g[j].x, g[i].y - g[j].y));
    if (mind < 60) { overlapDup++; L.push('  [重名重叠] 「' + k + '」x' + g.length + ' 最近' + Math.round(mind) + 'px'); }
    else farDup.push('「' + k + '」x' + g.length + '@' + Math.round(mind) + 'px');
  });
  check('需求1 ' + v.tag + ' · 屏幕重叠的完全重名组=0', overlapDup === 0, '重叠组=' + overlapDup);
  L.push('  同名但屏幕间距>=60px（不同地点，允许存在）: ' + (farDup.length ? farDup.join(' | ') : '(无)'));

  let contain = 0;
  for (let i = 0; i < vis.length; i++) for (let j = i + 1; j < vis.length; j++) {
    const a = vis[i], b = vis[j];
    if (a.text === b.text) continue;
    if (!(a.text.includes(b.text) || b.text.includes(a.text))) continue;
    const dd = Math.hypot(a.x - b.x, a.y - b.y);
    if (dd < 60) { contain++; L.push('  [近名重叠] ' + Math.round(dd) + 'px 「' + a.text + '」~「' + b.text + '」'); }
  }
  check('需求1 ' + v.tag + ' · 屏幕重叠的互含标签对=0', contain === 0, '重叠对=' + contain);

  // 2026-12-18 r93：判据精确化。
  // 旧判据「包含关键词的可见标签 <= 1」把**不同实体**当成重复：
  //   「普陀山」（主峰山名标签）与「普陀山风景区-佛顶山」（佛顶山山名标签）是两个不同的山，
  //   另有「普陀山岛」「普陀山」(5A 景区) 等不同名称的标签。
  // r92 轮默认是斜视，斜视下这些标签被地形遮挡/避让隐藏，恰好只剩 1 个 ⇒ 旧判据当时成立；
  // r93 起默认是**正俯视**（需求 3），俯视下两个不同的山名标签都该显示 ⇒ 旧判据误报 FAIL。
  // 正确语义（需求 1 本意 = 同一地点的重复标签要去重）：**文本完全相同**且屏幕间距 <60px 才算重复。
  for (const kw of ['桃花岛', '普陀山']) {
    const hits = vis.filter(l => l.text.includes(kw));
    L.push('  关键词 ' + kw + ': ' + (hits.length ? hits.map(h => h.cls + '@' + h.x + ',' + h.y).join(' | ') : '(无可见)'));
    let dup = 0;
    for (let i = 0; i < hits.length; i++) for (let j = i + 1; j < hits.length; j++) {
      const a = hits[i], b = hits[j];
      if (a.text !== b.text) continue;                       // 不同名称 = 不同实体，不算重复
      const dd = Math.hypot(a.x - b.x, a.y - b.y);
      if (dd < 60) { dup++; L.push('  [同名同地重复] ' + Math.round(dd) + 'px 「' + a.text + '」'); }
    }
    L.push('  关键词 ' + kw + ': 命中 ' + hits.length + ' 个 / 同名同地重复 ' + dup + ' 对');
    check('需求1 ' + v.tag + ' · 「' + kw + '」同名同地重复=0', dup === 0, '命中=' + hits.length + ' 重复对=' + dup);
  }
  L.push('');
}

// ---------------- 需求2 前置：山名标签遮挡分类（self=自己顶命中 / map=被别的标签压 / ui=被界面面板盖） ----------------
const cover = await page.evaluate(() => {
  const UI = '#sidebar,#legend,#detail,#tourbar,#topbar';
  const els = [...document.querySelectorAll('#labels .lbl.peakname')].filter(el =>
    el.style.display !== 'none' && el.offsetWidth > 0);
  const items = els.map(el => {
    const r = el.getBoundingClientRect();
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const h = document.elementFromPoint(cx, cy);
    const self = !!(h && h.closest && h.closest('.lbl') === el);
    const ui = !!(h && h.closest && h.closest(UI));
    const kind = self ? 'self' : (ui ? 'ui' : 'map');
    const hitName = h ? (h.id || h.className || h.tagName) : 'null';
    return { text: el.textContent.trim(), cx: Math.round(cx), cy: Math.round(cy),
      kind, hitName };
  });
  return { total: items.length, items };
});
L.push('---- 山名标签遮挡分类（中心点 elementFromPoint）----');
L.push('可见=' + cover.total + ' | ' + cover.items.map(i => i.text + ':' + i.kind + (i.kind === 'map' ? '(' + i.hitName + ')' : '')).join(' | '));
L.push('');

// ---------------- 需求2 行为判定：逐个把鼠标移到山名标签中心，看它是否被提到最前（z=999） ----------------
const scope = cover.items.filter(i => i.kind !== 'ui');   // 被界面面板盖住的本来就没法悬停，不计入比例
let raised = 0; const notRaised = [];
for (const it of scope) {
  await page.mouse.move(it.cx - 25, it.cy - 25);
  await page.mouse.move(it.cx, it.cy, { steps: 2 });
  const z = await page.evaluate(async p => {
    const deadline = Date.now() + 4000;
    let out = 'TIMEOUT';
    while (Date.now() < deadline) {
      const el = [...document.querySelectorAll('#labels .lbl.peakname')].find(x => {
        const r = x.getBoundingClientRect();
        return Math.abs(r.left + r.width / 2 - p.cx) < 4 && Math.abs(r.top + r.height / 2 - p.cy) < 4;
      });
      if (el) {
        out = getComputedStyle(el).zIndex + (el.classList.contains('pkhover') ? '+pkhover' : '');
        if (out.startsWith('999')) break;
      }
      await new Promise(r => setTimeout(r, 120));
    }
    return out;
  }, it);
  if (z.startsWith('999')) raised++; else notRaised.push(it.text + '(z=' + z + ')');
}
L.push('---- 需求2 逐标签悬停置顶行为（不含被界面面板盖住的）----');
L.push('置顶 ' + raised + '/' + scope.length + (notRaised.length ? '  未置顶: ' + notRaised.join(', ') : ''));
check('需求2 可悬停山名标签悬停后全部置顶(z=999)', raised === scope.length,
  raised + '/' + scope.length + (notRaised.length ? ' 未置顶: ' + notRaised.join(', ') : ''));
L.push('');

// ---------------- 需求2：CSS :hover 路径（顶命中自己的那个标签） ----------------
const top = cover.items.find(i => i.kind === 'self') || scope[0];
if (top) {
  await page.mouse.move(top.cx - 30, top.cy - 30);
  await page.mouse.move(top.cx, top.cy, { steps: 4 });
  await page.waitForTimeout(400);
  const after = await page.evaluate(p => {
    const el = [...document.querySelectorAll('#labels .lbl.peakname')].find(x => {
      const r = x.getBoundingClientRect();
      return Math.abs(r.left + r.width / 2 - p.cx) < 3 && Math.abs(r.top + r.height / 2 - p.cy) < 3;
    });
    if (!el) return { z: 'NOT_FOUND' };
    return { z: getComputedStyle(el).zIndex, hover: el.matches(':hover'),
      bg: getComputedStyle(el).backgroundColor, pk: el.classList.contains('pkhover'),
      pe: getComputedStyle(el).pointerEvents };
  }, top);
  L.push('---- 需求2 CSS :hover 命中（顶命中标签「' + top.text + '」）----');
  L.push(JSON.stringify(after));
  check('需求2 山名标签 pointer-events=auto', after.pe === 'auto', 'pe=' + after.pe);
  check('需求2 顶命中山名标签 :hover 命中', after.hover === true, 'hover=' + after.hover);
  check('需求2 顶命中山名标签悬停后 z-index=999', after.z === '999', 'z=' + after.z);
  check('需求2 悬停底色为深绿系', /12, 48, 24/.test(after.bg || ''), 'bg=' + after.bg);
}

// ---------------- 需求2 回归：山名标签上右键拖动仍转水平角 ----------------
const before = await page.evaluate(() => JSON.stringify(window.__app.state.cam));
if (top) {
  await page.mouse.move(top.cx, top.cy);
  await page.mouse.down({ button: 'right' });
  await page.mouse.move(top.cx + 180, top.cy, { steps: 12 });
  await page.mouse.up({ button: 'right' });
  await page.waitForTimeout(400);
}
const after2 = await page.evaluate(() => JSON.stringify(window.__app.state.cam));
L.push('---- 右键拖动（起于山名标签）相机状态 ----');
L.push('before=' + before);
L.push('after =' + after2);
check('需求2 山名标签上右键拖动仍可转动视角', before !== after2, before === after2 ? '相机状态无变化' : '已变化');
L.push('');

// ---------------- 桃花岛取证 ----------------
await setView({ lon: 122.2716, lat: 29.8169, dist: 40 });
const th = await page.evaluate(() => {
  const dom = [...document.querySelectorAll('#labels .lbl')].filter(el => {
    const nm = el.querySelector('.nm');
    const t = (nm ? nm.textContent : el.textContent || '').trim();
    return el.style.display !== 'none' && el.offsetWidth > 0 && t.includes('桃花');
  }).map(el => {
    const r = el.getBoundingClientRect();
    return { cls: el.className, text: el.textContent.trim(),
      x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) };
  });
  const st = window.__app.layers.places.stats();
  const notes = ((st && st.names) ? st.names : []).filter(n => String(Array.isArray(n) ? n[3] : n).includes('桃花'));
  const allText = [...document.querySelectorAll('#labels .lbl')].map(el => {
    const nm = el.querySelector('.nm');
    return (nm ? nm.textContent : el.textContent || '').trim();
  });
  return { dom, notes, allText, placeStats: st ? Object.keys(st) : null };
});
L.push('---- 桃花岛取证（相机 122.2716/29.8169/dist=40）----');
L.push('DOM 标签: ' + JSON.stringify(th.dom));
L.push('底图地名注记: ' + JSON.stringify(th.notes));
const thHits = th.dom.filter(x => x.text.includes('桃花岛'));
check('需求1 桃花岛特写 · 可见「桃花岛」实例<=1', thHits.length <= 1, '实例=' + thHits.length);
const TRAD = ['方塔園', '南禪寺', '東林書院', '環球動漫嬉戲谷', '下菰城遺址', '桃花島', '揚州博物館', '陽山碑材', '龍游石窟', '祇园禅寺'];
const tradHits = TRAD.filter(t => (th.allText || []).some(x => x.includes(t)));
check('需求1 繁体残留标签=0', tradHits.length === 0, '残留: ' + (tradHits.join(',') || '(无)'));
L.push('');
const shot = await page.screenshot({ path: 'G:\\SH_tripmap\\build\\_r92_taohua.png' });
L.push('截图已存 build\\_r92_taohua.png (' + shot.length + ' B)');

L.push('');
L.push('pageErrors=' + errs.length + ' consoleErrors=' + cerrs.length);
if (errs.length) L.push(errs.join('\n'));
if (cerrs.length) L.push('CONSOLE:' + cerrs.join('\n'));
L.push('==== ' + (FAILED ? FAILED + ' FAIL' : 'ALL PASS') + ' ====');

const txt = L.join('\n');
fs.writeFileSync(OUT, txt, 'utf8');
console.log(txt);
await browser.close();
process.exit(FAILED ? 1 : 0);
