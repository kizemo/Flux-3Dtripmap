// 线上部署后真机验收探针（无头 Edge + SwiftShader）：核对线上页头站数、版本参数、懒加载与报错
// 覆盖 N18/N19/N20/N21：三区局部底图、港澳详细路网、港澳全景榜单、麦理浩径、上海周边收窄、区域全景、顶栏「全国」按钮
// 用法：node reports\online_verify.mjs
import { createRequire } from 'module';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = 'https://www.aiec.fun/tripmap/cn/index.html?cb=' + Date.now();

const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
      '--hide-scrollbars', '--force-device-scale-factor=1'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  const t0 = Date.now();
  await page.goto(URL, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY===true', { timeout: 180000 });
  const readyMs = Date.now() - t0;
  await page.waitForTimeout(1500);

  const info = await page.evaluate(() => {
    const a = window.__app || {};
    const scripts = Array.from(document.querySelectorAll('script[src]')).map(s => s.getAttribute('src'));
    const rm = window.__ROADS_HKMO_META || {};
    const tm = window.__TRAILS_META || null;
    const vc = document.getElementById('viewSH') || {};
    return {
      stat: (document.getElementById('stat') || {}).textContent || '',
      pins: (a.pins || []).length,
      isOverview: typeof a.isOverview === 'function' ? a.isOverview() : a.isOverview,
      roadsUrl: window.__ROADS_URL || '',
      roadsLowUrl: window.__ROADS_LOW_URL || '',
      roadsMetaClasses: (window.__ROADS_META && window.__ROADS_META.classes) || null,
      railUrl: window.__RAIL_URL || '',
      railMetaClasses: (window.__RAIL_META && window.__RAIL_META.classes) || null,
      railMetaSegments: (window.__RAIL_META && window.__RAIL_META.segments) || 0,
      railMetaCounts: (window.__RAIL_META && window.__RAIL_META.counts) || null,
      roadLabelsPresent: !!(a.layers && a.layers.roadLabels && a.layers.roadLabels.present),
      roadLabelsTotal: (a.layers && a.layers.roadLabels) ? a.layers.roadLabels.total : 0,
      scripts,
      spots: (window.__SPOTS || []).length,
      hasCn5a: (window.__SPOTS || []).some(s => String(s.id).startsWith('cn5a-')),
      hasCn3a: (window.__SPOTS || []).some(s => String(s.id).startsWith('cn3a-')),
      hasCn2a: (window.__SPOTS || []).some(s => String(s.id).startsWith('cn2a-')),
      hasHkTw: (window.__SPOTS || []).some(s => s.prov === 'xianggang') && (window.__SPOTS || []).some(s => s.prov === 'taiwan'),
      railabelsPresent: !!(a.layers && a.layers.railLabels && a.layers.railLabels.present),
      railabelsTotal: (a.layers && a.layers.railLabels) ? a.layers.railLabels.total : 0,
      railabelsUnique: (window.__RAILABELS && window.__RAILABELS.meta && window.__RAILABELS.meta.unique_names) || 0,
      railabelsCounts: (window.__RAILABELS && window.__RAILABELS.meta && window.__RAILABELS.meta.counts) || null,
      detailsPresent: !!(a.layers && a.layers.details && a.layers.details.present),
      detailsCodes: (a.layers && a.layers.details) ? a.layers.details.codes : [],
      waterTotal: (a.layers && a.layers.waterLabels) ? a.layers.waterLabels.total : 0,
      rangesTotal: (a.layers && a.layers.ranges) ? a.layers.ranges.total : 0,
      // N19
      hkmoUrl: window.__ROADS_HKMO_URL || '',
      hkmoClasses: rm.classes || [],
      hkmoSegments: rm.segments || 0,
      hkmoPresent: !!(a.layers && a.layers.roads && a.layers.roads.hkmoPresent),
      hasHkmoScript: scripts.some(s => /^data\/roads_hkmo\.js/.test(s)),
      // N20
      rankPresent: !!(a.rankings && a.rankings.present),
      rankTotal: (a.rankings && a.rankings.total) || 0,
      trailUrl: window.__TRAILS_URL || '',
      trailMeta: tm,
      trailPresent: !!(a.layers && a.layers.trails && a.layers.trails.present),
      hasTrailScript: scripts.some(s => /^data\/trails\.js/.test(s)),
      // N21
      homeBtnText: (vc.textContent || '').trim(),
      homeBtnTitle: vc.title || '',
    };
  });

  check('首屏 __READY ≤ 30000ms', readyMs <= 30000, readyMs + 'ms');
  check('页头站数含 7809 站（N29 后）', /7809/.test(info.stat), info.stat);
  check('SPOTS 长度 ≥ 7809', info.spots >= 7809, info.spots);
  check('含 3A/2A 新名录', info.hasCn5a && info.hasCn3a && info.hasCn2a, `${info.hasCn5a}/${info.hasCn3a}/${info.hasCn2a}`);
  check('pins 数 ≥ 7809', info.pins >= 7809, info.pins);
  check('默认全国全景', info.isOverview === true, info.isOverview);
  check('数据脚本全部带 ?v=', info.scripts.filter(s => /^data\//.test(s)).length >= 8 && info.scripts.filter(s => /^data\//.test(s)).every(s => /\?v=[0-9a-f]{8}$/.test(s)), info.scripts.filter(s => /^data\//.test(s)).join(','));
  check('首屏未加载 roads.js / roads_low.js', !info.scripts.some(s => /^data\/roads\.js/.test(s)) && !info.scripts.some(s => /^data\/roads_low\.js/.test(s)), info.scripts.filter(s => /roads/.test(s)).join(',') || 'none');
  check('__ROADS_URL 带版本', /\?v=[0-9a-f]{8}$/.test(info.roadsUrl), info.roadsUrl);
  check('__ROADS_LOW_URL 带版本（县道分片懒加载）', /\?v=[0-9a-f]{8}$/.test(info.roadsLowUrl), info.roadsLowUrl);
  check('__ROADS_META 含四类路网', JSON.stringify(info.roadsMetaClasses) === JSON.stringify(['motorway', 'trunk', 'primary', 'secondary']), JSON.stringify(info.roadsMetaClasses));
  check('首屏未加载 rail.js', !info.scripts.some(s => /^data\/rail\.js/.test(s)), info.scripts.filter(s => /rail/.test(s)).join(',') || 'none');
  check('__RAIL_URL 带版本（铁路分片懒加载）', /\?v=[0-9a-f]{8}$/.test(info.railUrl), info.railUrl);
  check('__RAIL_META 含两类 rail+hsr（N13）', JSON.stringify(info.railMetaClasses) === JSON.stringify(['rail', 'hsr']), JSON.stringify(info.railMetaClasses));
  check('__RAIL_META 段数 17820 / 高铁 5524 / 普速 12296（N13）',
    info.railMetaSegments === 17820 && info.railMetaCounts && info.railMetaCounts.hsr === 5524 && info.railMetaCounts.rail === 12296,
    JSON.stringify({ segments: info.railMetaSegments, counts: info.railMetaCounts }));
  check('首屏加载 roadlabels.js（N12 首屏分片）', info.scripts.some(s => /^data\/roadlabels\.js\?v=[0-9a-f]{8}$/.test(s)), info.scripts.filter(s => /roadlabels/.test(s)).join(',') || 'none');
  check('路名标注 API 就绪（1,439 条）', info.roadLabelsPresent === true && info.roadLabelsTotal === 1439, JSON.stringify({ p: info.roadLabelsPresent, total: info.roadLabelsTotal }));
  check('首屏加载 railabels.js（N14 首屏分片）', info.scripts.some(s => /^data\/railabels\.js\?v=[0-9a-f]{8}$/.test(s)), info.scripts.filter(s => /railabels/.test(s)).join(',') || 'none');
  check('铁路名称 API 就绪（593 条 = 84 线路 + 509 站）',
    info.railabelsPresent === true && info.railabelsTotal === 593 && info.railabelsUnique === 593 &&
    info.railabelsCounts && info.railabelsCounts.hsr_line === 84 && info.railabelsCounts.hsr_station === 509,
    JSON.stringify({ p: info.railabelsPresent, total: info.railabelsTotal, unique: info.railabelsUnique, counts: info.railabelsCounts }));
  check('N15 水系 137 / 山系 106', info.waterTotal === 137 && info.rangesTotal === 106, JSON.stringify({ water: info.waterTotal, ranges: info.rangesTotal }));
  check('N16 含港澳台景点（xianggang + taiwan）', info.hasHkTw === true, info.hasHkTw);
  check('N17/N18 __DETAILS 含 xianggang / aomen / taiwan 三区',
    info.detailsPresent === true && info.detailsCodes.length === 3 &&
    ['xianggang', 'aomen', 'taiwan'].every(c => info.detailsCodes.includes(c)), JSON.stringify(info.detailsCodes));

  // ---- N19：港澳详细路网分片（懒加载） ----
  check('N19 首屏不加载 roads_hkmo.js', !info.hasHkmoScript && info.hkmoPresent === false, JSON.stringify({ script: info.hasHkmoScript, present: info.hkmoPresent }));
  check('N19 __ROADS_HKMO_URL 带 ?v=', /\?v=[0-9a-f]{8}$/.test(info.hkmoUrl), info.hkmoUrl);
  check('N19 __ROADS_HKMO_META 6 类 / 64,303 段',
    JSON.stringify(info.hkmoClasses) === JSON.stringify(['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'minor']) && info.hkmoSegments === 64303,
    JSON.stringify({ classes: info.hkmoClasses, segments: info.hkmoSegments }));

  // ---- N20：榜单 / 徒步路线元数据（壳内注入，分片未加载） ----
  check('N20 壳内注入 __HKMO_RANKINGS（4 榜单）', info.rankPresent === true && info.rankTotal === 4, JSON.stringify({ p: info.rankPresent, n: info.rankTotal }));
  check('N20 __TRAILS_META 麦理浩径 10 段 + __TRAILS_URL 带 ?v= + 首屏不加载 trails.js',
    !!info.trailMeta && info.trailMeta.trails.length === 1 && info.trailMeta.trails[0].sections.length === 10 &&
    info.trailPresent === false && !info.hasTrailScript && /\?v=[0-9a-f]{8}$/.test(info.trailUrl),
    JSON.stringify({ present: info.trailPresent, script: info.hasTrailScript, url: info.trailUrl }));

  // ---- N21：顶栏「全国」按钮（原「上海周边」） ----
  check('N21 顶栏按钮文案 = 全国（无「上海周边」）', info.homeBtnText === '全国' && /全国地图界面/.test(info.homeBtnTitle), info.homeBtnText + ' | ' + info.homeBtnTitle);

  // ---- 香港视图：局部底图 + 详细路网 + 榜单 + 麦理浩径 ----
  await page.evaluate(() => window.__app.applyView('xianggang', { instant: true }));
  await page.waitForFunction('window.__app.layers.roads.hkmoPresent === true && window.__app.layers.trails.present === true', { timeout: 40000 });
  await page.waitForTimeout(1800);
  const hk = await page.evaluate(() => {
    const a = window.__app, d = a.layers.details, r = a.layers.roads, t = a.layers.trails;
    const vis = a.spots.filter(a.spotVisible);
    const meshes = r.hkmoMeshes();
    return {
      view: a.currentView(), code: d.code(), active: d.active(), tex: d.tex(),
      hkmoActive: r.hkmoActive(), groups: r.groups(), hkmoMeshes: meshes.length,
      hkmoTris: meshes.reduce((s, m) => s + m.tris, 0),
      rankProv: a.rankings.prov(), rankCur: a.rankings.current(), rankActive: a.rankings.active(),
      visible: vis.length, hkTotal: a.spots.filter(s => s.prov === 'xianggang').length,
      stat: document.getElementById('stat').textContent,
      trailGroup: t.group(), trailMeshes: t.meshes(), trailRow: t.rowShown(),
      trailSamples: t.samples('maclehose'),
    };
  });
  check('线上香港视图 detail 启用且纹理 1024×798（N22 细化边界后）', hk.view === 'xianggang' && hk.code === 'xianggang' && hk.active === true && Array.isArray(hk.tex) && hk.tex[0] === 1024 && hk.tex[1] === 798, JSON.stringify({ code: hk.code, active: hk.active, tex: hk.tex }));
  check('N19 香港视图 hkmo 路网启用（6 类网格 / 189,374 三角面）且隐藏全国概览路网',
    hk.hkmoActive === true && hk.groups.hkmo === true && hk.groups.roads === false && hk.hkmoMeshes === 6 && hk.hkmoTris === 189374,
    JSON.stringify({ active: hk.hkmoActive, groups: hk.groups, meshes: hk.hkmoMeshes, tris: hk.hkmoTris }));
  check('N20 香港全景默认榜单 hk-must 只显示 16 站（香港共 78 站）',
    hk.rankProv === 'xianggang' && hk.rankCur === 'hk-must' && hk.rankActive === 'hk-must' && hk.visible === 16 && hk.hkTotal === 78 &&
    /16 站/.test(hk.stat) && /放大看全部 78 站/.test(hk.stat),
    JSON.stringify({ cur: hk.rankCur, visible: hk.visible, total: hk.hkTotal }));
  check('N20 麦理浩径分片加载：1 条路线网格可见、三角面 > 1000、图例行显示',
    hk.trailGroup === true && hk.trailMeshes.length === 1 && hk.trailMeshes[0].id === 'maclehose' &&
    hk.trailMeshes[0].visible === true && hk.trailMeshes[0].tris > 1000 && hk.trailRow === true,
    JSON.stringify(hk.trailMeshes));

  // 放大自动全显 78 站（N24 香港可见区自适应全景 dist=74，阈值 74×0.62=45.88）
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 40; a.state.cur.dist = 40; });
  await page.waitForFunction('window.__app.rankings.zoomAll() === true', { timeout: 12000 });
  await page.waitForTimeout(500);
  const zin = await page.evaluate(() => { const a = window.__app;
    return { zoomAll: a.rankings.zoomAll(), visible: a.rankings.visibleCount(), stat: document.getElementById('stat').textContent }; });
  check('N20 放大到 dist=40（≤45.88）自动显示香港全部 78 站', zin.zoomAll === true && zin.visible === 78 && /78 站/.test(zin.stat), JSON.stringify(zin));
  // 缩回全景恢复 16 站
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 74; a.state.cur.dist = 74; });
  await page.waitForFunction('window.__app.rankings.zoomAll() === false', { timeout: 12000 });
  await page.waitForTimeout(500);
  const zout = await page.evaluate(() => { const a = window.__app;
    return { zoomAll: a.rankings.zoomAll(), active: a.rankings.active(), visible: a.rankings.visibleCount() }; });
  check('N20 缩回全景（dist=74）恢复榜单 16 站', zout.zoomAll === false && zout.active === 'hk-must' && zout.visible === 16, JSON.stringify(zout));

  // 选中麦理浩径：路线高亮 + 详情 10 段
  await page.evaluate(() => window.__app.select('hk-217', false));
  await page.waitForTimeout(800);
  const trailSel = await page.evaluate(() => {
    const a = window.__app, d = document.getElementById('detail');
    return { active: a.state.active, highlight: a.layers.trails.highlight(),
      hidden: d.classList.contains('hidden'), rows: d.querySelectorAll('.d-trail-row').length,
      firstRow: (d.querySelector('.d-trail-row') || {}).textContent || '',
      lastRow: (d.querySelectorAll('.d-trail-row')[9] || {}).textContent || '' };
  });
  check('N20 选中 hk-217 麦理浩径：路线高亮 + 详情 10 段（北潭涌 → … → 屯门）',
    trailSel.active === 'hk-217' && trailSel.highlight === 'maclehose' && trailSel.hidden === false &&
    trailSel.rows === 10 && /北潭涌/.test(trailSel.firstRow) && /屯门/.test(trailSel.lastRow),
    JSON.stringify({ hl: trailSel.highlight, rows: trailSel.rows }));

  // ---- N20：上海周边 2872 站 + 点「全景」仍留本视图 ----
  await page.evaluate(() => window.__app.applyView('sh', { instant: true }));
  await page.waitForTimeout(1200);
  const shv = await page.evaluate(() => {
    const a = window.__app;
    const vis = a.spots.filter(a.spotVisible);
    const jx = vis.filter(s => s.prov === 'jiangxi');
    return { view: a.currentView(), visible: vis.length, jxCount: jx.length,
      jxCities: [...new Set(jx.map(s => s.city))], stat: document.getElementById('stat').textContent,
      provCities: (a.viewFilter() || {}).provCities || null };
  });
  check('N20 上海周边可见 2872 站（江西仅上饶 53 站）',
    shv.view === 'sh' && shv.visible === 2872 && shv.jxCount === 53 && JSON.stringify(shv.jxCities) === JSON.stringify(['上饶']) &&
    /2872 站/.test(shv.stat) && JSON.stringify(shv.provCities) === JSON.stringify({ jiangxi: ['上饶'] }),
    JSON.stringify({ visible: shv.visible, jx: shv.jxCount, stat: shv.stat }));
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 600; a.state.cam.lon += 1.1; });
  await page.waitForTimeout(300);
  await page.click('#viewAll');
  await page.waitForTimeout(500);
  const shp = await page.evaluate(() => {
    const a = window.__app, v = a.views.find(x => x.code === 'sh').view;
    return { view: a.currentView(), camDist: a.state.cam.dist, camLon: a.state.cam.lon, want: v, hash: location.hash };
  });
  check('N20 上海周边点「全景」仍留 sh（相机飞回 1354）',
    shp.view === 'sh' && Math.abs(shp.camDist - shp.want.dist) <= 1 && Math.abs(shp.camLon - shp.want.lon) < 1e-3 && shp.hash === '#/region=sh',
    JSON.stringify({ view: shp.view, dist: shp.camDist, want: shp.want.dist }));

  // ---- N21：区域视图点「全国」跳转全国地图界面 ----
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForTimeout(900);
  await page.click('#viewSH');
  await page.waitForFunction(() => {
    const a = window.__app, c = a.state.cur, t = a.state.cam;
    return a.currentView() === 'all' && !a.camTweening() && !a.maskTweening() && a.maskMix() === 1 &&
      Math.abs(c.lon - t.lon) < 0.05 && Math.abs(c.lat - t.lat) < 0.05 && Math.abs(c.dist - t.dist) < 5;
  }, { timeout: 60000 });
  await page.waitForTimeout(500);
  const allv = await page.evaluate(() => {
    const a = window.__app, v = a.views.find(x => x.code === 'all').view;
    return { view: a.currentView(), hash: location.hash, sel: document.getElementById('regionSel').value,
      overview: a.isOverview(), cam: { lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist }, want: v,
      visible: a.spots.filter(a.spotVisible).length, stat: document.getElementById('stat').textContent };
  });
  check('N21 河南视图点「全国」→ all / #/region=all / 相机收敛全国默认取景 / 可见 7809',
    allv.view === 'all' && allv.hash === '#/region=all' && allv.sel === 'all' && allv.overview === true &&
    Math.abs(allv.cam.lon - allv.want.lon) < 1e-3 && Math.abs(allv.cam.lat - allv.want.lat) < 1e-3 && Math.abs(allv.cam.dist - allv.want.dist) <= 1 &&
    allv.visible === 7809 && /7809 站/.test(allv.stat),
    JSON.stringify({ view: allv.view, hash: allv.hash, visible: allv.visible, cam: allv.cam }));

  check('console error = 0', consoleErrors.length === 0, JSON.stringify(consoleErrors.slice(0, 5)));

  await browser.close();
  const fail = results.filter(r => !r.ok).length;
  console.log(`=== ONLINE VERIFY: ${results.length - fail}/${results.length} PASS (ready ${readyMs}ms) ===`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('ERROR', e); process.exit(2); });
