// 2026-12-17 界面门禁（Edge 无头 + SwiftShader）：等级筛选 / 列表分片 / 搜索扩展 / 周边还有 / 无照片占位 / 深链
// 运行：node G:/SH_tripmap/build/_probe_r85_ui.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\probe';
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 400)); });
await page.goto(PAGE, { waitUntil: 'load', timeout: 300000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 240000 });
await page.waitForTimeout(2000);

const out = { errs, cerrs, checks: [] };
const check = (name, ok, detail) => {
  out.checks.push({ name, ok: !!ok, detail });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + '  ' + (detail === undefined ? '' : JSON.stringify(detail)));
};

const lv5A = await page.evaluate(() => window.__SPOTS.filter(s => s.level === '5A').length);
const total = await page.evaluate(() => window.__SPOTS.length);

/* ---------- ① 等级筛选 ---------- */
const chips = await page.evaluate(() => {
  const cs = [...document.querySelectorAll('.lvchip')];
  return { n: cs.length, keys: cs.map(c => c.dataset.lv), off: cs.filter(c => c.classList.contains('off')).length };
});
check('① 侧栏有等级筛选 chip（5A/4A/3A/2A/未评级）', chips.n === 5 && chips.off === 0, chips);

const only5A = await page.evaluate(() => {
  document.querySelector('.lvchip[data-lv="5A"]').click();
  const a = window.__app;
  return {
    items: document.querySelectorAll('#list .item').length,
    cnt: document.getElementById('cnt').textContent,
    hiddenPins: a.pins.filter(p => p.hidden).length,
    shownPins: a.pins.filter(p => !p.hidden).length,
    order: a.state.order.length,
    allLv5A: a.pins.filter(p => !p.hidden).every(p => p.spot.level === '5A')
  };
});
check('① 只看 5A：图钉、导览顺序、计数同步收窄', only5A.shownPins === lv5A && only5A.allLv5A && only5A.order === lv5A
      && only5A.cnt === lv5A + ' 站', { lv5A, ...only5A });

const restored = await page.evaluate(() => {
  document.querySelector('.lvchip[data-lv="5A"]').click();
  const a = window.__app;
  return { hiddenPins: a.pins.filter(p => p.hidden).length, cnt: document.getElementById('cnt').textContent };
});
check('① 取消筛选后全部恢复', restored.hiddenPins === 0 && restored.cnt === total + ' 站', restored);

const legendClick = await page.evaluate(() => {
  // 2026-12-18 修正：断言写死 off===4（那时图例只有 5 行：5A/4A/3A/2A/未评级）。
  // 本轮数据扩容后多了 1A 一行 ⇒ 图例 6 行，「点 4A ⇒ 其余 5 行转 off」才是正确行为。
  // 改为按 DOM 实际行数推导期望值，判据语义不变：只开 4A、chip 同步、复位全开。
  const nRows = document.querySelectorAll('#lvLegend .lvrow').length;
  const r = document.querySelector('#lvLegend .lvrow[data-lv="4A"]');
  r.click();
  const off = document.querySelectorAll('#lvLegend .lvrow.off').length;
  const chipOff = document.querySelector('.lvchip[data-lv="4A"]').classList.contains('off');
  const chipOn = !document.querySelector('.lvchip[data-lv="5A"]').classList.contains('off');
  r.click();
  return { nRows, off, chipOff, chipOn, after: document.querySelectorAll('#lvLegend .lvrow.off').length };
});
check('① 图例等级行可点（只看 4A），且与侧栏 chip 同步', legendClick.off === legendClick.nRows - 1 && !legendClick.chipOff && !legendClick.chipOn && legendClick.after === 0, legendClick);

/* ---------- ② 列表分片加载 ---------- */
const chunk = await page.evaluate(async () => {
  const list = document.getElementById('list');
  const count = () => list.querySelectorAll('.item').length;
  // 软件渲染（SwiftShader）下 scroll 事件可能延迟数百毫秒才派发，固定等 250ms 会误判「没续载」
  const waitMore = async prev => {
    for (let i = 0; i < 60; i++) { if (count() > prev) return true; await new Promise(r => setTimeout(r, 100)); }
    return false;
  };
  const first = count();
  const geo = { sh: list.scrollHeight, ch: list.clientHeight };
  list.scrollTop = list.scrollHeight;
  await waitMore(first);
  const second = count();
  list.scrollTop = list.scrollHeight;
  await waitMore(second);
  return { first, second, third: count(), geo, total: window.__SPOTS.length };
});
check('② 清单可滚动（否则 1005 条只看得到第一屏）', chunk.geo.sh > chunk.geo.ch + 500, chunk.geo);
check('② 列表首屏只渲染 150 条，滚动续载', chunk.first === 150 && chunk.second === 300 && chunk.third === 450, chunk);

/* ---------- ③ 搜索扩展（看点 / 片区也能搜到） ---------- */
const search = await page.evaluate(async () => {
  const q = document.getElementById('q');
  const n = () => parseInt(document.getElementById('cnt').textContent, 10);
  const set = v => { q.value = v; q.dispatchEvent(new Event('input', { bubbles: true })); };
  set('古镇');
  const a = { hit: n(), items: document.querySelectorAll('#list .item').length };
  set('黄山');
  const b = { hit: n() };
  set('');
  return { a, b, all: n() };
});
check('③ 搜「古镇」命中标签/简介里的古镇景点', search.a.hit > 0 && search.a.hit < total, search.a);
check('④ 清空搜索后回到全部', search.all === total, search.all);

/* ---------- ⑤ 周边还有 ---------- */
const near = await page.evaluate(() => {
  const a = window.__app;
  const s = window.__SPOTS.find(x => x.level === '5A');
  a.select(s.id, false);
  const btns = [...document.querySelectorAll('#detail .d-near')];
  const first = btns[0] && btns[0].dataset.id;
  const before = a.state.active;
  if (btns[0]) btns[0].click();
  return { n: btns.length, first, before, after: a.state.active, texts: btns.slice(0, 2).map(b => b.textContent.trim().replace(/\s+/g, ' ')),
           dup: btns.some((b, i) => btns.some((c, j) => i !== j && (b.querySelector('.nm').textContent.includes(c.querySelector('.nm').textContent) || c.querySelector('.nm').textContent.includes(b.querySelector('.nm').textContent)))) };
});
check('⑤ 详情面板列出最近 5 处周边景点', near.n === 5, near);
check('⑤ 周边推荐不重复列出同名近邻', near.dup === false, near.texts);
check('⑤ 点击周边景点可跳转', near.first && near.after === near.first && near.after !== near.before, near);

/* ---------- ⑥ 无照片景点占位卡 ---------- */
const nophoto = await page.evaluate(() => {
  const a = window.__app;
  const s = window.__SPOTS.find(x => !window.__PHOTOS[x.id]);
  a.select(s.id, false);
  const el = document.querySelector('#detail .d-nophoto');
  return { id: s.id, has: !!el, name: el ? el.querySelector('.d-np-name').textContent : '', h: el ? el.getBoundingClientRect().height : 0 };
});
check('⑥ 无照片景点详情有占位卡（不再是空白图框）', nophoto.has && nophoto.h > 100 && nophoto.name.length > 0, nophoto);

/* ---------- ⑦ 深链 ---------- */
const hash = await page.evaluate(() => ({ hash: location.hash, active: window.__app.state.active }));
check('⑦ 选中景点后地址栏写入 #id', hash.hash === '#' + hash.active, hash);

const page2 = await browser.newPage({ viewport: { width: 1600, height: 950 } });
await page2.goto(PAGE + '#' + hash.active, { waitUntil: 'load', timeout: 300000 });
await page2.waitForFunction(() => window.__READY === true, null, { timeout: 240000 });
await page2.waitForTimeout(1200);
const deep = await page2.evaluate(() => {
  const a = window.__app;
  return { active: a.state.active, camLon: a.state.cur.lon, spotLon: window.__SPOTS.find(x => x.id === a.state.active).lon };
});
check('⑦ 带 #id 打开直接落到该景点', deep.active === hash.active && Math.abs(deep.camLon - deep.spotLon) < 0.2, deep);
await page2.close();

check('⑧ 全程无 pageerror', errs.length === 0, errs);
check('⑧ 全程无 console.error', cerrs.length === 0, cerrs);

const fails = out.checks.filter(c => !c.ok).length;
console.log(`R85_CHECKS=${out.checks.length} FAILS=${fails} errs=${JSON.stringify(errs)} cerrs=${JSON.stringify(cerrs)}`);
fs.writeFileSync(OUT + '/r85_ui.json', JSON.stringify(out, null, 2));
await browser.close();
process.exit(fails ? 1 : 0);
