// r92 需求 1 诊断：景区重复 —— 地图上可见标签重名 / 包含关系，侧栏列表重名
// 用法：node build\_probe_r92_dup_labels.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_r92_dup_labels.txt';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 200)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);

const frames = (n = 10) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

async function collect(tag) {
  return await page.evaluate(t => {
    const out = [];
    const els = document.querySelectorAll('#labels .lbl');
    els.forEach(el => {
      if (el.style.display === 'none' || !el.offsetWidth) return;
      const nm = el.querySelector('.nm');
      const text = (nm ? nm.textContent : el.textContent || '').trim();
      if (!text) return;
      const r = el.getBoundingClientRect();
      out.push({ text, cls: el.className, x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2),
                 w: Math.round(r.width), h: Math.round(r.height) });
    });
    // 侧栏列表叶子节点（重复文本统计）
    const leaf = [];
    document.querySelectorAll('#sidebar *').forEach(el => {
      if (el.children.length) return;
      const tx = (el.textContent || '').trim();
      if (tx) leaf.push(tx);
    });
    const counts = {};
    leaf.forEach(x => counts[x] = (counts[x] || 0) + 1);
    const dupLeaf = Object.keys(counts).filter(k => counts[k] > 1);
    return { tag: t, labels: out, sidebarLeaves: leaf.length, dupLeaf: dupLeaf.map(k => k + ' x' + counts[k]) };
  }, tag);
}

const L = [];
const views = [
  { tag: '全景', cam: null, dist: null },
  { tag: '舟山', lon: 122.30, lat: 29.95, dist: 220 },
  { tag: '舟山近', lon: 122.36, lat: 29.99, dist: 90 }
];

for (const v of views) {
  if (v.cam === null) {
    await page.evaluate(() => { window.__app.layers.places.set(4); });
  } else {
    await page.evaluate(c => {
      const a = window.__app;
      a.state.cam.lon = c.lon; a.state.cam.lat = c.lat; a.state.cam.dist = c.dist;
      a.state.cur.lon = c.lon; a.state.cur.lat = c.lat; a.state.cur.dist = c.dist;
      a.layers.places.set(4);
    }, v);
  }
  await frames(60);
  await page.waitForTimeout(800);
  await frames(20);
  const d = await collect(v.tag);
  L.push('================ 视角: ' + v.tag + ' ================');
  L.push('可见标签总数 = ' + d.labels.length + ' ; 侧栏叶子节点 = ' + d.sidebarLeaves);
  // 重名（完全相同文本）
  const byText = {};
  d.labels.forEach(l => (byText[l.text] = byText[l.text] || []).push(l));
  const same = Object.keys(byText).filter(k => byText[k].length > 1);
  L.push('--- 完全重名的可见标签（' + same.length + ' 组）---');
  same.forEach(k => {
    const g = byText[k];
    let mind = 1e9;
    for (let i = 0; i < g.length; i++) for (let j = i + 1; j < g.length; j++)
      mind = Math.min(mind, Math.hypot(g[i].x - g[j].x, g[i].y - g[j].y));
    L.push('  「' + k + '」 x' + g.length + ' 最近 ' + Math.round(mind) + 'px  ' +
      g.map(x => x.cls + '@' + x.x + ',' + x.y).join(' | '));
  });
  // 包含关系（一个是另一个的子串）
  L.push('--- 文本包含的可见标签对（距离<150px）---');
  let npair = 0;
  for (let i = 0; i < d.labels.length; i++) for (let j = i + 1; j < d.labels.length; j++) {
    const a = d.labels[i], b = d.labels[j];
    if (a.text === b.text) continue;
    if (!(a.text.includes(b.text) || b.text.includes(a.text))) continue;
    const dd = Math.hypot(a.x - b.x, a.y - b.y);
    if (dd < 150) { npair++; L.push('  ' + Math.round(dd) + 'px  「' + a.text + '」(' + a.cls + ') ~ 「' + b.text + '」(' + b.cls + ')'); }
  }
  L.push('  合计 ' + npair + ' 对');
  L.push('--- 关键词命中 ---');
  for (const kw of ['桃花岛', '普陀山', '朱家尖', '白山']) {
    const hits = d.labels.filter(l => l.text.includes(kw));
    L.push('  ' + kw + ': ' + (hits.length ? hits.map(h => h.cls + '@' + h.x + ',' + h.y).join(' | ') : '(无可见)'));
  }
  L.push('');
}

const sd = await page.evaluate(() => {
  const leaf = [];
  document.querySelectorAll('#sidebar *').forEach(el => {
    if (el.children.length) return;
    const tx = (el.textContent || '').trim();
    if (tx) leaf.push(tx);
  });
  const counts = {};
  leaf.forEach(x => counts[x] = (counts[x] || 0) + 1);
  return Object.keys(counts).filter(k => counts[k] > 1).map(k => k + ' x' + counts[k]);
});
L.push('================ 侧栏重名（全部视角，DOM 叶子节点）================');
L.push(sd.length ? sd.join('\n') : '(无)');
L.push('');
L.push('pageErrors=' + errs.length + ' consoleErrors=' + cerrs.length);
if (errs.length) L.push(errs.join('\n'));

const txt = L.join('\n');
fs.writeFileSync(OUT, txt, 'utf8');
console.log(txt.slice(0, 7000));
await browser.close();
