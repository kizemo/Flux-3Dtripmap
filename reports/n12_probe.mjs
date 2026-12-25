// N12 门禁探针（无头 Edge + SwiftShader）：全国公路名称标注（roadlabels.js 首屏分片）
// 断言：分片加载 + 元数据 + 路名 API + 河南视图实际绘制路名 + 开关 + 概览态隐藏 + console error=0
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports');

const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  const t0 = Date.now();
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY===true', { timeout: 180000 });
  const readyMs = Date.now() - t0;
  await page.waitForTimeout(1200);

  // ---- 1. 首屏：roadlabels.js 已加载，路名 API 就绪，概览态路名隐藏 ----
  const boot = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels, S = L.stats();
    return {
      present: L.present, total: L.total, on: L.on(), active: L.active(),
      scripts: [...document.querySelectorAll('script[src]')].map(s => s.getAttribute('src')).filter(s => /roadlabels/.test(s)),
      meta: window.__ROADLABELS ? window.__ROADLABELS.meta : null,
      view: a.currentView(), overview: a.isOverview(),
      cand: S.cand, drawn: S.drawn, roadOn: a.state.roadOn, roadNameOn: a.state.roadNameOn,
      cb: document.getElementById('lyRoadName') ? document.getElementById('lyRoadName').checked : null,
    };
  });
  check('首屏加载 roadlabels.js（首屏分片，带版本）且路名 API 就绪',
    boot.present === true && boot.total === 1439 && boot.scripts.length === 1 &&
    /^data\/roadlabels\.js\?v=[0-9a-f]{8}$/.test(boot.scripts[0]),
    JSON.stringify({ p: boot.present, total: boot.total, scripts: boot.scripts }));
  check('路名元数据：classes [trunk,motorway]、高速 801 / 国道 638、唯一名 852',
    !!boot.meta && JSON.stringify(boot.meta.classes) === JSON.stringify(['trunk', 'motorway']) &&
    boot.meta.counts.motorway === 801 && boot.meta.counts.trunk === 638 && boot.meta.unique_names === 852,
    JSON.stringify(boot.meta));
  check('首屏全国概览：公路/路名默认关闭（roadOn=false, roadNameOn=false ⇒ active=false，drawn=0）',
    boot.view === 'all' && boot.overview === true && boot.cb === false &&
    boot.roadOn === false && boot.roadNameOn === false && boot.active === false && boot.drawn === 0,
    JSON.stringify({ v: boot.view, ov: boot.overview, cb: boot.cb, roadOn: boot.roadOn, rn: boot.roadNameOn, active: boot.active, drawn: boot.drawn }));

  // ---- 2. 进入河南（instant）→ 省级视图**一条路名都不画**（N36 口径） ----
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  // 等待相机/遮罩稳定（SwiftShader 帧率波动，固定 sleep 不稳）
  await page.waitForFunction(() => {
    const a = window.__app;
    return a.currentView() === 'henan' && !a.camTweening() && !a.maskTweening();
  }, { timeout: 30000 }).catch(() => {});
  await page.waitForTimeout(300);
  const hn = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels, S = L.stats();
    return { view: a.currentView(), active: L.active(), cand: S.cand, drawn: S.drawn,
      names: S.names.slice(0, 12), roadOn: a.state.roadOn, roadNameOn: a.state.roadNameOn,
      fade: a.layers.roads.fade(), dist: Math.round(a.state.cam.dist) };
  });
  check('进入河南（省级视图）：路名图层已激活，但**一条路名都不画**（N36：省级不显示路名与「高速」泛称）',
    hn.view === 'henan' && hn.active === true && hn.roadOn === true && hn.roadNameOn === true &&
    hn.cand === 0 && hn.drawn === 0 && !hn.names.some(n => n[3] === '高速'),
    JSON.stringify({ v: hn.view, active: hn.active, cand: hn.cand, drawn: hn.drawn, names: hn.names.slice(0, 5) }));

  // ---- 2b. N36：真实路名改到地市视图验（省级整体不画，地市视图不能被误伤） ----
  // 选郑州（henan-zhengzhou）：苏州在默认机位下只有 1 个路名候选且被景点标签挡住（drawn=0，既有碰撞口径），
  // 郑州可稳定画出 2 条真实高速路名 ⇒ 用它证明「省级口径没有误伤地市视图」
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForFunction(() => window.__app.currentView() === 'henan' && !window.__app.camTweening(),
    { timeout: 30000 }).catch(() => {});
  await page.waitForTimeout(600);
  await page.evaluate(() => window.__app.cities.ensure('henan'));
  await page.evaluate(() => window.__app.cities.enter('henan-zhengzhou', {}));
  await page.waitForTimeout(2500);
  const cy = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels, S = L.stats();
    return { view: a.currentView(), cityView: !!a.state.cityView, active: L.active(),
      cand: S.cand, drawn: S.drawn, names: S.names.slice(0, 12) };
  });
  check('地市视图（郑州）：真实路名照常绘制（N36 省级口径不误伤地市视图）',
    cy.cityView === true && cy.drawn > 0 && cy.names.length > 0 && cy.names.some(n => n[3] && n[3] !== '高速'),
    JSON.stringify({ v: cy.view, cv: cy.cityView, cand: cy.cand, drawn: cy.drawn,
      names: cy.names.map(n => n[3]).slice(0, 6) }));

  // 回到河南省级，继续开关测试
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForTimeout(1500);

  // ---- 3. 关闭路名开关 → drawn=0；再打开恢复（省级口径下仍是 drawn=0） ----
  await page.evaluate(() => window.__app.layers.roadLabels.set(false));
  await page.waitForTimeout(900);
  const off = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels;
    return { on: L.on(), active: L.active(), drawn: L.stats().drawn,
      cb: document.getElementById('lyRoadName').checked };
  });
  check('关闭 #lyRoadName 后路名隐藏（on=false, drawn=0, 复选框同步）',
    off.on === false && off.active === false && off.drawn === 0 && off.cb === false,
    JSON.stringify(off));
  await page.evaluate(() => window.__app.layers.roadLabels.set(true));
  await page.waitForTimeout(1200);
  const on = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels;
    return { on: L.on(), active: L.active(), drawn: L.stats().drawn };
  });
  check('重新打开后路名图层恢复激活（省级视图按 N36 口径仍不画路名 ⇒ drawn=0）',
    on.on === true && on.active === true && on.drawn === 0,
    JSON.stringify(on));

  // ---- 4. 切回全国概览 → 路名随公路一起隐藏 ----
  await page.evaluate(() => window.__app.applyView('all', { instant: true }));
  await page.waitForTimeout(1800);
  const back = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels;
    return { view: a.currentView(), active: L.active(), drawn: L.stats().drawn, roadOn: a.state.roadOn };
  });
  check('切回全国概览：路名随公路隐藏（active=false, drawn=0）',
    back.view === 'all' && back.active === false && back.drawn === 0,
    JSON.stringify(back));

  check('console error = 0', consoleErrors.length === 0, consoleErrors.slice(0, 5).join(' | ') || 'none');

  const pass = results.filter(r => r.ok).length;
  console.log(`=== N12 PROBE: ${pass}/${results.length} PASS (ready ${readyMs}ms) ===`);
  fs.writeFileSync(path.join(OUT, 'n12_probe.json'), JSON.stringify({
    pass, total: results.length, readyMs, results,
    hn: { cand: hn.cand, drawn: hn.drawn, names: hn.names },
  }, null, 2));
  await browser.close();
  if (pass !== results.length) process.exit(1);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
