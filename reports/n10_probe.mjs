// N10 门禁探针（无头 Edge + SwiftShader）：全国路网四类（高速+国道+省道+县道）· 县道分片 roads_low.js 按 LOD 按需懒加载 · 图例 4 行 · 县道开关
// 用法：node reports\n10_probe.mjs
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

  // ---- 1. 首屏（全国概览）不加载 roads.js / roads_low.js ----
  const boot = await page.evaluate(() => {
    const R = window.__app.layers.roads;
    return {
      present: R.present, lowPresent: R.lowPresent,
      scripts: document.querySelectorAll('script[src*="roads.js"]').length,
      lowScripts: document.querySelectorAll('script[src*="roads_low.js"]').length,
      url: window.__ROADS_URL || '', lowUrl: window.__ROADS_LOW_URL || '',
      metaClasses: (window.__ROADS_META && window.__ROADS_META.classes) || null,
      view: window.__app.currentView(),
    };
  });
  check('首屏未加载 roads.js / roads_low.js（全国概览，两个 URL 均带内容哈希）',
    boot.present === false && boot.lowPresent === false && boot.scripts === 0 && boot.lowScripts === 0 &&
    boot.view === 'all' &&
    /data\/roads\.js(\?v=[0-9a-f]+)?$/.test(boot.url) &&
    /data\/roads_low\.js(\?v=[0-9a-f]+)?$/.test(boot.lowUrl) &&
    JSON.stringify(boot.metaClasses) === JSON.stringify(['motorway', 'trunk', 'primary', 'secondary']),
    JSON.stringify(boot));

  // N30 round5 起默认底图 = 手绘（县道 / 支路 / 街巷不画、分级阈值也不同）⇒ 本探针验的是
  // 「地图模式」下的四类路网与 ROAD_LOD 分级，先切到地图模式（图例 4 行 + 原 LOD 阈值才成立）
  await page.evaluate(() => window.__app.layers.base.setMode('map'));
  await page.waitForFunction("window.__app.layers.base.kind()==='map'", { timeout: 60000 }).catch(() => {});
  await page.waitForTimeout(1200);

  // ---- 2. 进入河南（instant）→ 懒加载高速/国道/省道分片（县道分片此时不加载） ----
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  let rd = null;
  try {
    await page.waitForFunction(() => window.__app.layers.roads.present === true, { timeout: 60000 });
    await page.waitForTimeout(1000);
    rd = await page.evaluate(() => {
      const a = window.__app, R = a.layers.roads;
      return {
        present: R.present, lowPresent: R.lowPresent, segments: R.segments, points: R.points, tol: R.tol,
        scripts: document.querySelectorAll('script[src*="roads.js"]').length,
        lowScripts: document.querySelectorAll('script[src*="roads_low.js"]').length,
        meshes: R.meshes(),
        meta: (window.__ROADS && window.__ROADS.meta) || null,
        fullMeta: R.meta,
        legend: document.getElementById('roadCls') ? document.getElementById('roadCls').textContent : '',
        legendRows: document.querySelectorAll('#roadCls input').length,
        viewDist: a.state.viewDist, curDist: a.state.cur.dist,
        fade: R.fade(), lodOn: R.lodOn(), roadOn: a.state.roadOn,
      };
    });
  } catch (e) { rd = null; }
  check('roads.js 懒加载成功：present + 仅 1 个 roads.js 脚本标签，县道分片未加载',
    !!rd && rd.present && rd.scripts === 1 && rd.lowPresent === false && rd.lowScripts === 0,
    rd ? JSON.stringify({ p: rd.present, s: rd.scripts, lp: rd.lowPresent, ls: rd.lowScripts }) : 'timeout');
  const mc = rd && rd.meta ? (rd.meta.counts || {}) : {};
  const fm = rd && rd.fullMeta ? (rd.fullMeta.counts || {}) : {};
  check('合并路网元数据：13540+20706+62118+260839 段 / 357203 段 1313808 点 / tol=0.004 / 四类计数',
    !!rd && rd.segments === 357203 && rd.points === 1313808 && rd.tol === 0.004 &&
    mc.motorway === 13540 && mc.trunk === 20706 && mc.primary === 62118 &&
    fm.motorway === 13540 && fm.trunk === 20706 && fm.primary === 62118 && fm.secondary === 260839 &&
    JSON.stringify((rd.fullMeta && rd.fullMeta.classes) || []) === JSON.stringify(['motorway', 'trunk', 'primary', 'secondary']),
    rd ? JSON.stringify({ seg: rd.segments, pts: rd.points, tol: rd.tol, highMeta: mc, full: fm, cls: rd.fullMeta && rd.fullMeta.classes }) : 'timeout');
  check('高速 + 国道 + 省道三类网格已构建（tris > 0），县道网格尚未构建',
    !!rd && ['motorway', 'trunk', 'primary'].every(c => rd.meshes.some(m => m.cls === c && m.tris > 0)) &&
    !rd.meshes.some(m => m.cls === 'secondary'),
    rd ? JSON.stringify(rd.meshes.map(m => ({ c: m.cls, t: m.tris, v: m.visible }))) : 'timeout');
  check('图例 4 行：县道 260839 段 / 省道 62118 段 / 国道 20706 段 / 高速 13540 段',
    !!rd && rd.legendRows === 4 &&
    /高速/.test(rd.legend) && /13540 段/.test(rd.legend) &&
    /国道/.test(rd.legend) && /20706 段/.test(rd.legend) &&
    /省道/.test(rd.legend) && /62118 段/.test(rd.legend) &&
    /县道/.test(rd.legend) && /260839 段/.test(rd.legend),
    rd ? JSON.stringify({ rows: rd.legendRows, text: rd.legend.replace(/\s+/g, ' ').trim() }) : 'timeout');

  // ---- 3. 全国化 LOD：阈值随视图默认距离等比缩放（河南 k=870/760=1.1447：县道 far 377.8 / near 303.4） ----
  const lodAt = dist => page.evaluate(d => {
    const a = window.__app;
    a.state.cam.dist = d; a.state.cur.dist = d;
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const R = a.layers.roads;
      const tr = R.meshes().find(m => m.cls === 'trunk') || {};
      const mo = R.meshes().find(m => m.cls === 'motorway') || {};
      const pr = R.meshes().find(m => m.cls === 'primary') || {};
      const sc = R.meshes().find(m => m.cls === 'secondary') || {};
      res({ dist: d, fade: R.fade(), trunkVisible: !!tr.visible, motorwayVisible: !!mo.visible,
        primaryVisible: !!pr.visible, secondaryVisible: !!sc.visible,
        lowPresent: R.lowPresent, lowLoading: R.lowLoading, cur: a.state.cur.dist });
    })));
  }, dist);

  const l0 = await lodAt(870);
  check('全国模式 LOD：河南默认视角（dist=870）只画高速，国道/省道/县道隐藏',
    !!rd && rd.viewDist === 870 && l0.fade.trunk === 0 && l0.fade.primary === 0 && l0.fade.secondary === 0 &&
    l0.fade.motorway === 1 && l0.trunkVisible === false && l0.primaryVisible === false && l0.motorwayVisible === true,
    JSON.stringify({ vd: rd && rd.viewDist, fade: l0.fade, tv: l0.trunkVisible, pv: l0.primaryVisible, mv: l0.motorwayVisible }));

  const l1 = await lodAt(720);
  check('推近到 720：国道部分淡入，省道/县道仍隐藏',
    l1.fade.trunk > 0.05 && l1.fade.trunk < 0.95 && l1.fade.primary === 0 && l1.fade.secondary === 0 &&
    l1.primaryVisible === false && l1.lowPresent === false,
    JSON.stringify({ fade: l1.fade, pv: l1.primaryVisible, low: l1.lowPresent, cur: l1.cur }));

  const l2 = await lodAt(620);
  check('推近到 620：国道完全显示，省道/县道仍隐藏',
    l2.fade.trunk === 1 && l2.trunkVisible === true && l2.fade.primary === 0 && l2.fade.secondary === 0 &&
    l2.primaryVisible === false && l2.lowPresent === false,
    JSON.stringify({ fade: l2.fade, tv: l2.trunkVisible, pv: l2.primaryVisible, low: l2.lowPresent }));

  const l3 = await lodAt(500);
  check('推近到 500（省道 near/far 之间）省道部分淡入，县道仍隐藏且分片未加载',
    l3.fade.primary > 0.05 && l3.fade.primary < 0.95 && l3.fade.trunk === 1 && l3.fade.secondary === 0 &&
    l3.secondaryVisible === false && l3.lowPresent === false,
    JSON.stringify({ fade: l3.fade, low: l3.lowPresent, cur: l3.cur }));

  const l4 = await lodAt(440);
  check('推近到 440：省道完全显示，县道仍隐藏且分片未加载',
    l4.fade.primary === 1 && l4.primaryVisible === true && l4.fade.trunk === 1 && l4.fade.secondary === 0 &&
    l4.secondaryVisible === false && l4.lowPresent === false,
    JSON.stringify({ fade: l4.fade, pv: l4.primaryVisible, low: l4.lowPresent }));

  // ---- 4. 推近到 370（县道 far 377.8 以内）→ 触发 roads_low.js 按需加载并建县道网格 ----
  const tLow = Date.now();
  let low = null;
  try {
    await page.evaluate(() => {
      const a = window.__app;
      a.state.cam.dist = 370; a.state.cur.dist = 370;
    });
    await page.waitForFunction(() => {
      const R = window.__app.layers.roads;
      return R.lowPresent === true && R.meshes().some(m => m.cls === 'secondary');
    }, { timeout: 180000 });
    const lowMs = Date.now() - tLow;
    await page.waitForTimeout(800);
    low = await page.evaluate(() => {
      const a = window.__app, R = a.layers.roads;
      return {
        lowPresent: R.lowPresent, lowScripts: document.querySelectorAll('script[src*="roads_low.js"]').length,
        lowUrl: window.__ROADS_LOW_URL || '',
        meshes: R.meshes(), fade: R.fade(), cur: a.state.cur.dist,
      };
    });
    low.lowMs = lowMs;
  } catch (e) { low = null; }
  check('推近到 370：roads_low.js 按需懒加载（1 个脚本标签）并构建县道网格',
    !!low && low.lowPresent && low.lowScripts === 1 && /data\/roads_low\.js(\?v=[0-9a-f]+)?$/.test(low.lowUrl) &&
    low.meshes.some(m => m.cls === 'secondary' && m.tris > 0),
    low ? JSON.stringify({ lp: low.lowPresent, ls: low.lowScripts, url: low.lowUrl, ms: low.lowMs,
      tris: low.meshes.map(m => ({ c: m.cls, t: m.tris })) }) : 'timeout');
  check('推近到 370：县道部分淡入（fade 在 0.05..0.95）且 mesh 可见',
    !!low && low.fade.secondary > 0.05 && low.fade.secondary < 0.95 &&
    low.meshes.some(m => m.cls === 'secondary' && m.visible === true),
    low ? JSON.stringify({ fade: low.fade, vis: low.meshes.map(m => ({ c: m.cls, v: m.visible })) }) : 'timeout');

  const l5 = await lodAt(330);
  check('推近到 330：县道淡入更深（0.5..0.8），省道/国道保持完全显示',
    l5.fade.secondary > 0.5 && l5.fade.secondary < 0.8 && l5.fade.primary === 1 && l5.fade.trunk === 1 &&
    l5.secondaryVisible === true,
    JSON.stringify({ fade: l5.fade, sv: l5.secondaryVisible }));

  const l6 = await lodAt(300);
  check('推近到 300：县道完全显示（fade=1 + mesh visible）',
    l6.fade.secondary === 1 && l6.secondaryVisible === true && l6.fade.primary === 1 && l6.fade.trunk === 1,
    JSON.stringify({ fade: l6.fade, sv: l6.secondaryVisible }));

  // ---- 5. 图例勾选开关：关掉县道 → 即使推近也不画，打开恢复 ----
  const off = await page.evaluate(() => {
    const a = window.__app, R = a.layers.roads;
    R.setClass('secondary', false);
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const sc = R.meshes().find(m => m.cls === 'secondary') || {};
      const pr = R.meshes().find(m => m.cls === 'primary') || {};
      res({ fade: R.fade(), visible: !!sc.visible, primaryVisible: !!pr.visible });
    })));
  });
  check('取消勾选县道：fade=0 且 mesh 不提交绘制，省道不受影响',
    off.fade.secondary === 0 && off.visible === false && off.fade.primary === 1 && off.primaryVisible === true,
    JSON.stringify(off));

  const on = await page.evaluate(() => {
    const a = window.__app, R = a.layers.roads;
    R.setClass('secondary', true);
    return new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
      const sc = R.meshes().find(m => m.cls === 'secondary') || {};
      res({ fade: R.fade(), visible: !!sc.visible });
    })));
  });
  check('重新勾选县道：fade=1 且 mesh 可见', on.fade.secondary === 1 && on.visible === true,
    JSON.stringify(on));
  await page.screenshot({ path: path.join(OUT, 'n10_henan_roads.png') });

  // ---- 6. 性能/错误 ----
  check('首屏 __READY ≤ 20000ms', readyMs <= 20000, readyMs + 'ms');
  check('console error=0', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));

  const fails = results.filter(r => !r.ok);
  const summary = {
    at: new Date().toISOString(), readyMs, total: results.length,
    pass: results.length - fails.length, fail: fails.length, failures: fails,
    details: results, boot, roads: rd, low, lod: { l0, l1, l2, l3, l4, l5, l6, off, on },
  };
  fs.writeFileSync(path.join(OUT, 'n10_probe.json'), JSON.stringify(summary, null, 1));
  console.log('=== N10 PROBE: ' + summary.pass + '/' + summary.total + ' PASS (ready ' + readyMs + 'ms) ===');
  await browser.close();
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR', e); process.exit(2); });
