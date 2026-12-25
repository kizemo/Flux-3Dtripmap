// N11 门禁探针（无头 Edge + SwiftShader）：全国铁路图层（rail.js 独立懒加载）· 图例行 · 开关独立于公路 · 区域视图默认显示
// 用法：node reports\n11_probe.mjs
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
  await page.waitForTimeout(1000);

  // ---- 1. 首屏（全国概览）不加载 rail.js；壳内已有 __RAIL_META 与带哈希的 __RAIL_URL；铁路图例行已渲染（默认未勾选） ----
  const boot = await page.evaluate(() => {
    const R = window.__app.layers.rail;
    return {
      present: R.present, scripts: document.querySelectorAll('script[src*="rail.js"]').length,
      url: window.__RAIL_URL || '', meta: window.__RAIL_META || null,
      railOn: R.on(), view: window.__app.currentView(),
      legend: document.getElementById('railCls') ? document.getElementById('railCls').textContent.replace(/\s+/g, ' ').trim() : '',
      legendRows: document.querySelectorAll('#railCls input').length,
      checked: document.getElementById('lyRail') ? document.getElementById('lyRail').checked : null,
      roadRows: document.querySelectorAll('#roadCls input').length,
    };
  });
  // N13：classes 可为 ['rail']（N11）或 ['rail','hsr']（高铁细分）；counts 合计=17820
  const metaOk = !!boot.meta && Array.isArray(boot.meta.classes) &&
    boot.meta.classes.indexOf('rail') >= 0 &&
    boot.meta.segments === 17820 && boot.meta.points === 89172 && boot.meta.tol === 0.004 &&
    boot.meta.counts && Object.values(boot.meta.counts).reduce((a, b) => a + b, 0) === 17820;
  check('首屏未加载 rail.js（全国概览）；__RAIL_URL 带内容哈希；__RAIL_META 含 rail 元数据',
    boot.present === false && boot.scripts === 0 && boot.view === 'all' &&
    /data\/rail\.js(\?v=[0-9a-f]+)?$/.test(boot.url) && metaOk,
    JSON.stringify({ p: boot.present, s: boot.scripts, url: boot.url, meta: boot.meta }));
  check('首屏全国概览：铁路默认关闭（railOn=false），铁路图例行已渲染且未勾选（铁路 17820 段）',
    boot.railOn === false && boot.legendRows === 1 && boot.checked === false &&
    /铁路/.test(boot.legend) && /17820 段/.test(boot.legend),
    JSON.stringify({ on: boot.railOn, rows: boot.legendRows, checked: boot.checked, legend: boot.legend }));

  // ---- 2. 进入河南（instant）→ 触发 rail.js 懒加载并建铁路网格；公路分片照常加载 ----
  const tRail = Date.now();
  let rail = null;
  try {
    await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
    await page.waitForFunction(() => {
      const R = window.__app.layers.rail;
      return R.present === true && R.meshes().some(m => m.cls === 'rail');
    }, { timeout: 180000 });
    const railMs = Date.now() - tRail;
    await page.waitForTimeout(1000);
    rail = await page.evaluate(() => {
      const a = window.__app, R = a.layers.rail, RD = a.layers.roads;
      return {
        present: R.present, scripts: document.querySelectorAll('script[src*="rail.js"]').length,
        railScripts: document.querySelectorAll('script[src*="rail.js"]').length,
        roadScripts: document.querySelectorAll('script[src*="roads.js"]').length,
        segments: R.segments, points: R.points, tol: R.tol,
        meshes: R.meshes(), fade: R.fade(), railOn: R.on(),
        checked: document.getElementById('lyRail') ? document.getElementById('lyRail').checked : null,
        legend: document.getElementById('railCls').textContent.replace(/\s+/g, ' ').trim(),
        roadRows: document.querySelectorAll('#roadCls input').length,
        mapMode: a.state.mapMode,
        roadsPresent: RD.present, viewDist: a.state.viewDist, curDist: a.state.cur.dist,
        roadFade: RD.fade(), roadMeshes: RD.meshes().map(m => ({ c: m.cls, v: m.visible, t: m.tris })),
        railUrl: window.__RAIL_URL || '', style: R.style(),
      };
    });
    rail.railMs = railMs;
  } catch (e) { rail = null; }
  check('进入河南：rail.js 懒加载成功（仅 1 个 rail.js 标签）并构建铁路网格（tris > 0），公路分片 roads.js 照常加载',
    !!rail && rail.present && rail.scripts === 1 && rail.roadScripts === 1 && rail.roadsPresent === true &&
    rail.meshes.some(m => m.cls === 'rail' && m.tris > 0),
    rail ? JSON.stringify({ p: rail.present, rs: rail.scripts, roads: rail.roadScripts, ms: rail.railMs,
      meshes: rail.meshes }) : 'timeout');
  // N36：公路图例行数随底图模式变（手绘视图自 N30 round5 起隐藏县道 / 支路 / 街巷 ⇒ 3 行；地图模式 4 行）
  check('铁路元数据：17820 段 / 89172 点 / tol 0.004 / 图例行「铁路 17820 段」已勾选 / 公路图例行数与底图模式一致',
    !!rail && rail.segments === 17820 && rail.points === 89172 && rail.tol === 0.004 &&
    rail.checked === true && /铁路/.test(rail.legend) && /17820 段/.test(rail.legend) &&
    rail.roadRows === (rail.mapMode === 'sketch' ? 3 : 4),
    rail ? JSON.stringify({ seg: rail.segments, pts: rail.points, tol: rail.tol, checked: rail.checked, legend: rail.legend, roadRows: rail.roadRows }) : 'timeout');
  check('区域视图：铁路默认打开（railOn=true, fade=1, mesh 可见），且无 LOD 分级（河南默认 dist=870 也显示）',
    !!rail && rail.viewDist === 870 && rail.railOn === true && rail.fade === 1 &&
    rail.meshes.some(m => m.cls === 'rail' && m.visible === true) &&
    rail.roadFade.trunk === 0 && rail.roadFade.primary === 0 && rail.roadFade.secondary === 0 &&
    rail.roadFade.motorway === 1,
    rail ? JSON.stringify({ vd: rail.viewDist, on: rail.railOn, fade: rail.fade, meshes: rail.meshes, rf: rail.roadFade }) : 'timeout');

  // ---- 3. 铁路开关：关 → fade=0 / 不可见，公路不受影响；开 → 恢复 ----
  const off = await page.evaluate(() => {
    const a = window.__app, R = a.layers.rail, RD = a.layers.roads;
    R.set(false);
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const rl = R.meshes().find(m => m.cls === 'rail') || {};
      const mo = RD.meshes().find(m => m.cls === 'motorway') || {};
      res({ fade: R.fade(), railVisible: !!rl.visible, roadOn: a.state.roadOn, motorwayVisible: !!mo.visible,
        checked: document.getElementById('lyRail') ? document.getElementById('lyRail').checked : null });
    })));
  });
  check('取消勾选铁路：fade=0 且铁路 mesh 不提交绘制，公路网（高速）不受影响',
    off.fade === 0 && off.railVisible === false && off.roadOn === true && off.motorwayVisible === true && off.checked === false,
    JSON.stringify(off));
  const on = await page.evaluate(() => {
    const a = window.__app, R = a.layers.rail;
    R.set(true);
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const rl = R.meshes().find(m => m.cls === 'rail') || {};
      res({ fade: R.fade(), railVisible: !!rl.visible, checked: document.getElementById('lyRail') ? document.getElementById('lyRail').checked : null });
    })));
  });
  check('重新勾选铁路：fade=1 且铁路 mesh 可见（不重复加载 rail.js）',
    on.fade === 1 && on.railVisible === true && on.checked === true &&
    (await page.evaluate(() => document.querySelectorAll('script[src*="rail.js"]').length)) === 1,
    JSON.stringify(on));

  // ---- 4. 与公路开关互相独立：关公路网（roadGroup 隐藏）→ 铁路仍可见；恢复公路 ----
  const indep = await page.evaluate(() => {
    const a = window.__app, R = a.layers.rail, RD = a.layers.roads;
    RD.set(false);
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const rl = R.meshes().find(m => m.cls === 'rail') || {};
      res({ roadOn: a.state.roadOn, railVisible: !!rl.visible, railFade: R.fade() });
    })));
  });
  check('关闭公路网：铁路图层仍可见（两图层分组与开关互相独立）',
    indep.roadOn === false && indep.railVisible === true && indep.railFade === 1, JSON.stringify(indep));
  await page.evaluate(() => { window.__app.layers.roads.set(true); });
  await page.waitForTimeout(400);

  // ---- 5. 切回全国概览：铁路自动关闭（不卸载分片），再进区域视图恢复可见 ----
  const ov = await page.evaluate(() => {
    window.__app.applyView('all', { instant: true });
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const a = window.__app, R = a.layers.rail;
      const rl = R.meshes().find(m => m.cls === 'rail') || {};
      res({ view: a.currentView(), railOn: R.on(), fade: R.fade(), railVisible: !!rl.visible, present: R.present,
        scripts: document.querySelectorAll('script[src*="rail.js"]').length });
    })));
  });
  check('切回全国概览：铁路自动关闭（railOn=false, fade=0, 不可见），分片保留不再重复加载',
    ov.view === 'all' && ov.railOn === false && ov.fade === 0 && ov.railVisible === false && ov.present === true && ov.scripts === 1,
    JSON.stringify(ov));

  const back = await page.evaluate(() => {
    window.__app.applyView('sichuan', { instant: true });
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const a = window.__app, R = a.layers.rail;
      const rl = R.meshes().find(m => m.cls === 'rail') || {};
      res({ view: a.currentView(), railOn: R.on(), fade: R.fade(), railVisible: !!rl.visible,
        scripts: document.querySelectorAll('script[src*="rail.js"]').length });
    })));
  });
  check('切到四川视图：铁路恢复可见（railOn=true, fade=1），仍只有 1 个 rail.js 标签',
    back.view === 'sichuan' && back.railOn === true && back.fade === 1 && back.railVisible === true && back.scripts === 1,
    JSON.stringify(back));

  // ---- 6. 截图（四川视图，铁路 + 公路都开）+ 性能/错误 ----
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 500; a.state.cur.dist = 500; });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: path.join(OUT, 'n11_sichuan_rail.png') });
  await page.evaluate(() => { window.__app.applyView('henan', { instant: true }); });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: path.join(OUT, 'n11_henan_rail.png') });

  check('首屏 __READY ≤ 20000ms', readyMs <= 20000, readyMs + 'ms');
  check('console error=0', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));

  const fails = results.filter(r => !r.ok);
  const summary = {
    at: new Date().toISOString(), readyMs, total: results.length,
    pass: results.length - fails.length, fail: fails.length, failures: fails,
    details: results, boot, rail, off, on, indep, ov, back,
  };
  fs.writeFileSync(path.join(OUT, 'n11_probe.json'), JSON.stringify(summary, null, 1));
  console.log('=== N11 PROBE: ' + summary.pass + '/' + summary.total + ' PASS (ready ' + readyMs + 'ms) ===');
  await browser.close();
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR', e); process.exit(2); });
