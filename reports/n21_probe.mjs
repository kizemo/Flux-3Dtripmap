// N21 门禁探针（无头 Edge + SwiftShader）：
//   顶栏原「上海周边」按钮已改为「全国」：点击从任意区域视图跳转到全国地图界面（全国总览 all）
//   1) 首屏按钮文案 = 全国，title 说明跳转全国
//   2) 河南视图点「全国」→ view=all / hash=#/region=all / 下拉=all / overview=true / 相机收敛到 views.all / 可见 7809
//   3) 全国总览点「全国」→ 仍为 all
//   4) 控制台 0 报错
import { createRequire } from 'module';
import path from 'path';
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
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));
  const t0 = Date.now();
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY===true', { timeout: 180000 });
  const readyMs = Date.now() - t0;
  await page.waitForTimeout(900);

  // ---------- 1. 首屏按钮 ----------
  const btn = await page.evaluate(() => {
    const b = document.getElementById('viewSH');
    const all = Array.from(document.querySelectorAll('#topbar .tbtn')).map(x => (x.textContent || '').trim());
    return { text: (b.textContent || '').trim(), title: b.title, buttons: all };
  });
  check('顶栏按钮文案 = 全国（原「上海周边」已去除）', btn.text === '全国', btn.text);
  check('顶栏不再有「上海周边」按钮', !btn.buttons.includes('上海周边'), JSON.stringify(btn.buttons));
  check('按钮 title 说明跳转全国地图界面', /全国地图界面/.test(btn.title), btn.title);

  // ---------- 2. 河南视图点「全国」→ 全国总览 ----------
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForTimeout(700);
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 430; a.state.cam.lon += 1.5; });
  await page.waitForTimeout(300);
  await page.click('#viewSH');
  await page.waitForTimeout(300);
  const mid = await page.evaluate(() => {
    const a = window.__app;
    return { view: a.currentView(), tween: a.camTweening(), maskTween: a.maskTweening() };
  });
  check('点「全国」立即进入 all 视图（相机补间中）', mid.view === 'all' && (mid.tween === true || mid.tween === false), JSON.stringify(mid));
  await page.waitForFunction(() => {
    const a = window.__app, c = a.state.cur, t = a.state.cam;
    return a.currentView() === 'all' && !a.camTweening() && !a.maskTweening() && a.maskMix() === 1 &&
      Math.abs(c.lon - t.lon) < 0.05 && Math.abs(c.lat - t.lat) < 0.05 && Math.abs(c.dist - t.dist) < 5;
  }, { timeout: 60000 });
  await page.waitForTimeout(500);
  const after = await page.evaluate(() => {
    const a = window.__app;
    const want = a.views.find(v => v.code === 'all').view;
    return { view: a.currentView(), hash: location.hash, sel: document.getElementById('regionSel').value,
      overview: a.isOverview(), maskOn: a.state.maskOn,
      cam: { lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist }, want,
      visible: a.spots.filter(a.spotVisible).length, stat: document.getElementById('stat').textContent,
      roadOn: a.state.roadOn, waterNameOn: a.state.waterNameOn,
      brand: document.getElementById('brandTitle').textContent };
  });
  check('河南点「全国」→ all / #/region=all / 下拉=all / overview=true',
    after.view === 'all' && after.hash === '#/region=all' && after.sel === 'all' && after.overview === true,
    JSON.stringify({ view: after.view, hash: after.hash, sel: after.sel, overview: after.overview }));
  check('相机收敛到全国默认取景（views.all）',
    Math.abs(after.cam.lon - after.want.lon) < 1e-3 && Math.abs(after.cam.lat - after.want.lat) < 1e-3 &&
    Math.abs(after.cam.dist - after.want.dist) <= 1, JSON.stringify({ cam: after.cam, want: after.want }));
  check('全国总览可见 7809 站 / 统计 7809 站 / 标题为中国 · 3D 旅行地图',
    after.visible === 7809 && /7809 站/.test(after.stat) && after.brand === '中国 · 3D 旅行地图',
    after.visible + ' | ' + after.stat + ' | ' + after.brand);
  check('全国总览默认隐藏公路 / 水系标签 / maskOn=true',
    after.roadOn === false && after.waterNameOn === false && after.maskOn === true,
    JSON.stringify({ roadOn: after.roadOn, waterNameOn: after.waterNameOn, maskOn: after.maskOn }));
  await page.screenshot({ path: path.join(OUT, 'n21_topbar_all.png') });

  // ---------- 3. 全国总览再点「全国」→ 保持 all ----------
  await page.click('#viewSH');
  await page.waitForTimeout(400);
  const stay = await page.evaluate(() => ({ view: window.__app.currentView(), hash: location.hash,
    overview: window.__app.isOverview(), visible: window.__app.spots.filter(window.__app.spotVisible).length }));
  check('全国总览点「全国」保持 all / 7809', stay.view === 'all' && stay.hash === '#/region=all' && stay.overview === true && stay.visible === 7809,
    JSON.stringify(stay));

  check('console error = 0', consoleErrors.length === 0, JSON.stringify(consoleErrors.slice(0, 3)));

  await browser.close();
  const fail = results.filter(r => !r.ok).length;
  console.log(`=== N21 PROBE: ${results.length - fail}/${results.length} PASS (ready ${readyMs}ms) ===`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR', e); process.exit(2); });
