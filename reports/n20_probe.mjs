// N20 门禁探针（无头 Edge + SwiftShader）：
//   1) 「全景」按钮：区域视图下回到该区域全景（不再跳回全国）
//   2) 上海周边视图：江西非上饶景点不再显示（2872 站）
//   3) 港澳全景榜单：默认必打卡榜 → 切榜 → 放大自动全显 → 缩回收窄
//   4) 麦理浩径：懒加载分片 + 路线网格 + 选中高亮 + 详情分段 + 图层开关 + 图例行显隐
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
  await page.waitForTimeout(1000);

  // ---------- 1. 首屏（全国总览）：总数 / 榜单与路线元数据注入 / 分片懒加载 ----------
  const boot = await page.evaluate(() => {
    const a = window.__app;
    const scripts = Array.from(document.querySelectorAll('script[src]')).map(s => s.getAttribute('src'));
    return {
      view: a.currentView(), total: a.spots.length, stat: document.getElementById('stat').textContent,
      overview: a.isOverview(), rankPresent: a.rankings.present, rankTotal: a.rankings.total,
      rankUi: a.rankings.ui(),
      trailMeta: a.layers.trails.meta, trailPresent: a.layers.trails.present,
      trailRow: a.layers.trails.rowShown(), trailProvs: a.layers.trails.provs(),
      trailUrl: window.__TRAILS_URL || '',
      hasTrailScript: scripts.some(s => /trails\.js/.test(s)),
      hasHkmoScript: scripts.some(s => /roads_hkmo\.js/.test(s)),
      trailsGroup: a.layers.trails.group(),
    };
  });
  check('首屏全国总览：7809 站 / 390 城市', boot.view === 'all' && boot.total === 7809 &&
    /7809 站/.test(boot.stat) && /390 城市/.test(boot.stat), boot.stat);
  check('首屏注入 __HKMO_RANKINGS（4 榜单）且榜单选择器隐藏',
    boot.rankPresent === true && boot.rankTotal === 4 && boot.rankUi.rowShown === false,
    JSON.stringify({ present: boot.rankPresent, total: boot.rankTotal, ui: boot.rankUi }));
  check('首屏注入 __TRAILS_META（麦理浩径 10 段）但 trails.js 未加载（懒加载）',
    !!boot.trailMeta && boot.trailMeta.trails.length === 1 && boot.trailMeta.trails[0].sections.length === 10 &&
    boot.trailPresent === false && !boot.hasTrailScript && /\?v=[0-9a-f]{8}$/.test(boot.trailUrl) &&
    JSON.stringify(boot.trailProvs) === JSON.stringify(['xianggang']) && boot.trailRow === false,
    JSON.stringify({ present: boot.trailPresent, script: boot.hasTrailScript, url: boot.trailUrl, row: boot.trailRow }));

  // ---------- 2. 「全景」按钮：河南 → 仍留河南（回到河南全景视角） ----------
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForTimeout(700);
  // 先随便移动相机（模拟用户拖走 / 放大），再点「全景」
  await page.evaluate(() => { const a = window.__app; a.state.cam.lon += 2.5; a.state.cam.lat -= 1.2; a.state.cam.dist = 420; });
  await page.waitForTimeout(500);
  await page.click('#viewAll');
  await page.waitForTimeout(500);
  const hv = await page.evaluate(() => {
    const a = window.__app;
    const v = a.views.find(x => x.code === 'henan').view;
    return { view: a.currentView(), hash: location.hash, sel: document.getElementById('regionSel').value,
      overview: a.isOverview(), cam: { lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist },
      want: v, stat: document.getElementById('stat').textContent };
  });
  check('河南视图点「全景」仍留在河南（view/hash/sel 不变，不再跳回 all）',
    hv.view === 'henan' && hv.hash === '#/region=henan' && hv.sel === 'henan' && hv.overview === false,
    JSON.stringify({ view: hv.view, hash: hv.hash, sel: hv.sel, overview: hv.overview }));
  check('「全景」把相机飞回河南视图默认取景（lon/lat/dist 与 views.json 一致）',
    Math.abs(hv.cam.lon - hv.want.lon) < 1e-3 && Math.abs(hv.cam.lat - hv.want.lat) < 1e-3 &&
    Math.abs(hv.cam.dist - hv.want.dist) <= 1, JSON.stringify({ cam: hv.cam, want: hv.want }));
  await page.screenshot({ path: path.join(OUT, 'n20_henan_pano.png') });

  // 上海周边：点「全景」留在 sh
  await page.evaluate(() => window.__app.applyView('sh', { instant: true }));
  await page.waitForTimeout(700);
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 600; a.state.cam.lon += 1.1; });
  await page.waitForTimeout(400);
  await page.click('#viewAll');
  await page.waitForTimeout(500);
  const shv = await page.evaluate(() => {
    const a = window.__app;
    const v = a.views.find(x => x.code === 'sh').view;
    const vis = a.spots.filter(a.spotVisible);
    const jx = vis.filter(s => s.prov === 'jiangxi');
    const outside = vis.filter(s => a.maskAtGeo(s.lon, s.lat) > 0.5);
    return { view: a.currentView(), cam: { lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist }, want: v,
      visible: vis.length, jxCities: [...new Set(jx.map(s => s.city))], jxCount: jx.length, outside: outside.length,
      outsideProvs: [...new Set(outside.map(s => s.prov))].sort(),
      provCities: (a.viewFilter() || {}).provCities || null,
      stat: document.getElementById('stat').textContent,
      gzVisible: a.spots.filter(s => s.prov === 'jiangxi' && s.city === '赣州').some(a.spotVisible),
      srVisible: a.spots.filter(s => s.prov === 'jiangxi' && s.city === '上饶').every(a.spotVisible) };
  });
  check('上海周边点「全景」仍留在上海周边（相机回 1354）',
    shv.view === 'sh' && Math.abs(shv.cam.dist - shv.want.dist) <= 1 && Math.abs(shv.cam.lon - shv.want.lon) < 1e-3,
    JSON.stringify({ view: shv.view, cam: shv.cam, want: shv.want }));
  check('上海周边可见 = 2872（3036 - 江西非上饶 164）', shv.visible === 2872 && /2872 站/.test(shv.stat),
    shv.visible + ' | ' + shv.stat);
  check('上海周边江西只剩上饶（53 站）；赣州等 10 市不再显示',
    shv.provCities && JSON.stringify(shv.provCities) === JSON.stringify({ jiangxi: ['上饶'] }) &&
    shv.jxCount === 53 && JSON.stringify(shv.jxCities) === JSON.stringify(['上饶']) &&
    shv.gzVisible === false && shv.srVisible === true,
    JSON.stringify({ jxCount: shv.jxCount, jxCities: shv.jxCities, gz: shv.gzVisible, sr: shv.srVisible }));
  // 剩余落在遮罩外（海岛 / 省界边缘，如舟山普陀山、崇明东平、嵊泗枸杞岛）均为五省市域内站点，非区域外景点。
  // N22：上海周边视图改用 z9 局部高精度遮罩，原先全国 2048 遮罩误判为「遮罩外」的 12 个沿海站点回到遮罩内（27 → 15）。
  check('上海周边可见站中落在遮罩外的仅剩五省市域内海岛 / 边界点（15 站，无外省站点）',
    shv.outside === 15 && JSON.stringify(shv.outsideProvs) === JSON.stringify(['jiangsu', 'jiangxi', 'sh', 'zhejiang']),
    JSON.stringify({ outside: shv.outside, provs: shv.outsideProvs }));
  await page.screenshot({ path: path.join(OUT, 'n20_sh.png') });

  // 全国总览下点「全景」仍为 all
  await page.evaluate(() => window.__app.applyView('all', { instant: true }));
  await page.waitForTimeout(500);
  await page.click('#viewAll');
  await page.waitForTimeout(400);
  const av = await page.evaluate(() => ({ view: window.__app.currentView(), overview: window.__app.isOverview(),
    visible: window.__app.spots.filter(window.__app.spotVisible).length }));
  check('全国总览点「全景」保持 all / overview', av.view === 'all' && av.overview === true && av.visible === 7809,
    JSON.stringify(av));

  // ---------- 3. 香港视图：全景榜单 + 放大自动全显 ----------
  await page.evaluate(() => window.__app.applyView('xianggang', { instant: true }));
  await page.waitForFunction('window.__app.layers.trails.present === true', { timeout: 30000 });
  await page.waitForTimeout(1200);
  const hk = await page.evaluate(() => {
    const a = window.__app;
    const vis = a.spots.filter(a.spotVisible);
    return {
      view: a.currentView(), prov: a.rankings.prov(), current: a.rankings.current(), active: a.rankings.active(),
      zoomAll: a.rankings.zoomAll(), factor: a.rankings.zoomAllFactor, ui: a.rankings.ui(),
      visible: vis.length, visIds: vis.map(s => s.id), ids: a.rankings.visible(),
      stat: document.getElementById('stat').textContent, listCnt: document.getElementById('cnt').textContent,
      hkTotal: a.spots.filter(s => s.prov === 'xianggang').length,
      s201: a.spotVisible(a.spots.find(s => s.id === 'hk-201')),
      s217: a.spotVisible(a.spots.find(s => s.id === 'hk-217')),
      s050: a.spotVisible(a.spots.find(s => s.id === 'hk-050')),
      trailRow: a.layers.trails.rowShown(), trailGroup: a.layers.trails.group(),
      trailMeshes: a.layers.trails.meshes(),
      samples: a.layers.trails.samples('maclehose'),
    };
  });
  const mustList = await page.evaluate(() => window.__app.rankings.list().find(r => r.id === 'hk-must'));
  check('香港视图启用榜单：默认 hk-must / 未放大 / 选择器显示 4 项',
    hk.view === 'xianggang' && hk.prov === 'xianggang' && hk.current === 'hk-must' && hk.active === 'hk-must' &&
    hk.zoomAll === false && hk.ui.rowShown === true && hk.ui.value === 'hk-must' && hk.ui.options === 4 &&
    hk.factor === 0.62, JSON.stringify(hk.ui));
  check('香港全景只显示必打卡榜 16 站（hk-201 太平山顶 / hk-217 麦理浩径 可见，天际100 不在榜不可见）',
    hk.visible === 16 && JSON.stringify(hk.visIds.slice().sort()) === JSON.stringify(mustList.spots.slice().sort()) &&
    hk.s201 === true && hk.s217 === true && hk.s050 === false && hk.hkTotal === 78,
    JSON.stringify({ visible: hk.visible, s050: hk.s050, hkTotal: hk.hkTotal }));
  check('统计 / 列表 / 提示文案反映榜单口径',
    /16 站/.test(hk.stat) && /香港必打卡景点榜/.test(hk.stat) && /放大看全部 78 站/.test(hk.stat) &&
    hk.listCnt === '16 站' && /全景只显示「香港必打卡景点榜」16 站/.test(hk.ui.hint),
    hk.stat + ' | ' + hk.ui.hint);
  await page.screenshot({ path: path.join(OUT, 'n20_hk_rank.png') });

  // 切换榜单：hk-outdoor（8 站，含麦理浩径）→ all（78 站）→ 回 hk-must
  await page.selectOption('#rankSel', 'hk-outdoor');
  await page.waitForTimeout(500);
  const outdoor = await page.evaluate(() => {
    const a = window.__app;
    return { current: a.rankings.current(), active: a.rankings.active(), visible: a.rankings.visibleCount(),
      ids: a.rankings.visible(), stat: document.getElementById('stat').textContent,
      hint: a.rankings.ui().hint };
  });
  const outdoorList = await page.evaluate(() => window.__app.rankings.list().find(r => r.id === 'hk-outdoor'));
  check('切「香港户外徒步榜」：只显示 8 站且含麦理浩径 hk-217',
    outdoor.current === 'hk-outdoor' && outdoor.active === 'hk-outdoor' && outdoor.visible === 8 &&
    JSON.stringify(outdoor.ids.slice().sort()) === JSON.stringify(outdoorList.spots.slice().sort()) &&
    outdoor.ids.includes('hk-217') && /8 站/.test(outdoor.stat) && /香港户外徒步榜/.test(outdoor.hint),
    JSON.stringify({ visible: outdoor.visible, stat: outdoor.stat, hint: outdoor.hint }));
  await page.selectOption('#rankSel', 'all');
  await page.waitForTimeout(500);
  const allRank = await page.evaluate(() => {
    const a = window.__app;
    return { current: a.rankings.current(), active: a.rankings.active(), visible: a.rankings.visibleCount(),
      stat: document.getElementById('stat').textContent, hint: a.rankings.ui().hint };
  });
  check('切「全部景点（不筛选）」：显示香港全部 78 站',
    allRank.current === 'all' && allRank.active === '' && allRank.visible === 78 &&
    /78 站/.test(allRank.stat) && /全景显示全部 78 站/.test(allRank.hint),
    JSON.stringify({ visible: allRank.visible, stat: allRank.stat, hint: allRank.hint }));
  await page.selectOption('#rankSel', 'hk-must');
  await page.waitForTimeout(400);

  // 放大：镜头距离 ≤ 视图默认 74 × 0.62 = 45.88（N24 香港可见区自适应后）⇒ 自动显示全部 78 站
  await page.evaluate(() => {
    const a = window.__app;
    a.state.cam.dist = 40; a.state.cur.dist = 40;
  });
  await page.waitForFunction('window.__app.rankings.zoomAll() === true', { timeout: 8000 });
  await page.waitForTimeout(600);
  const zin = await page.evaluate(() => {
    const a = window.__app;
    return { zoomAll: a.rankings.zoomAll(), active: a.rankings.active(), visible: a.rankings.visibleCount(),
      stat: document.getElementById('stat').textContent, hint: a.rankings.ui().hint,
      listCnt: document.getElementById('cnt').textContent };
  });
  check('放大到 dist=40（≤45.88）：榜单失效，自动显示香港全部 78 站',
    zin.zoomAll === true && zin.active === '' && zin.visible === 78 && /78 站/.test(zin.stat) &&
    zin.listCnt === '78 站' && /已放大：显示全部 78 站/.test(zin.hint),
    JSON.stringify({ zoomAll: zin.zoomAll, visible: zin.visible, stat: zin.stat, hint: zin.hint }));
  await page.screenshot({ path: path.join(OUT, 'n20_hk_all.png') });

  // 缩回全景：榜单恢复
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 74; a.state.cur.dist = 74; });
  await page.waitForFunction('window.__app.rankings.zoomAll() === false', { timeout: 8000 });
  await page.waitForTimeout(600);
  const zout = await page.evaluate(() => {
    const a = window.__app;
    return { zoomAll: a.rankings.zoomAll(), active: a.rankings.active(), visible: a.rankings.visibleCount(),
      stat: document.getElementById('stat').textContent };
  });
  check('缩回全景（dist=74）：恢复榜单只显示 16 站',
    zout.zoomAll === false && zout.active === 'hk-must' && zout.visible === 16 && /16 站/.test(zout.stat),
    JSON.stringify({ zoomAll: zout.zoomAll, visible: zout.visible, stat: zout.stat }));

  // ---------- 4. 麦理浩径：路线网格 + 选中高亮 + 详情分段 + 开关 ----------
  const tr = await page.evaluate(() => {
    const a = window.__app, t = a.layers.trails;
    return { present: t.present, group: t.group(), meshes: t.meshes(), row: t.rowShown(),
      samples: t.samples('maclehose'), highlight: t.highlight() };
  });
  const HKBB = [113.80, 22.16, 114.44, 22.58];
  const inBox = (pt, bb) => pt[0] >= bb[0] && pt[0] <= bb[2] && pt[1] >= bb[1] && pt[1] <= bb[3];
  check('香港视图加载 trails.js：1 条路线网格（maclehose）可见、三角面 > 1000',
    tr.present === true && tr.group === true && tr.meshes.length === 1 &&
    tr.meshes[0].id === 'maclehose' && tr.meshes[0].visible === true && tr.meshes[0].tris > 1000,
    JSON.stringify(tr.meshes));
  check('路线抽样点（11 个）全部落在香港 bbox，且覆盖西贡东段 → 屯门西段（中点经度 114.06–114.37）',
    tr.samples.length >= 10 && tr.samples.every(p => inBox(p, HKBB)) &&
    Math.min(...tr.samples.map(p => p[0])) <= 114.1 && Math.max(...tr.samples.map(p => p[0])) >= 114.3,
    JSON.stringify({ n: tr.samples.length, minLon: Math.min(...tr.samples.map(p => p[0])), maxLon: Math.max(...tr.samples.map(p => p[0])) }));
  check('图例出现「徒步路线（麦理浩径）」勾选行（仅香港视图显示）',
    tr.row === true && /麦理浩径/.test(await page.evaluate(() => document.getElementById('lyTrailRow').textContent)),
    tr.row);

  await page.evaluate(() => window.__app.select('hk-217', false));
  await page.waitForTimeout(700);
  const sel = await page.evaluate(() => {
    const a = window.__app, d = document.getElementById('detail');
    return { active: a.state.active, highlight: a.layers.trails.highlight(),
      hidden: d.classList.contains('hidden'), text: (d.textContent || '').slice(0, 1600),
      rows: d.querySelectorAll('.d-trail-row').length,
      firstRow: (d.querySelector('.d-trail-row') || {}).textContent || '',
      lastRow: (d.querySelectorAll('.d-trail-row')[9] || {}).textContent || '' };
  });
  check('选中 hk-217：路线高亮 = maclehose', sel.active === 'hk-217' && sel.highlight === 'maclehose',
    JSON.stringify({ active: sel.active, hl: sel.highlight }));
  check('详情面板列出麦理浩径 10 段（北潭涌 → 浪茄 … 田夫仔 → 屯门）',
    sel.hidden === false && sel.rows === 10 && /路线分段/.test(sel.text) &&
    /第1段/.test(sel.firstRow) && /北潭涌/.test(sel.firstRow) && /第10段/.test(sel.lastRow) && /屯门/.test(sel.lastRow),
    sel.rows + ' | ' + sel.firstRow + ' | ' + sel.lastRow);
  await page.screenshot({ path: path.join(OUT, 'n20_hk_trail.png') });

  // 定位：路线景点按「看得见整条线路」取景（dist = 120 × 0.32 = 38.4 → clamp 40）
  await page.evaluate(() => window.__app.focus('hk-217'));
  let focOk = true;
  try {
    await page.waitForFunction(() => window.__app.rankings.zoomAll() === true && window.__app.state.cur.dist <= 41,
      { timeout: 20000 });
  } catch (e) { focOk = false; }
  const foc = await page.evaluate(() => ({ dist: window.__app.state.cam.dist, cur: +window.__app.state.cur.dist.toFixed(2),
    zoomAll: window.__app.rankings.zoomAll() }));
  check('「定位」麦理浩径按全线取景（cam.dist≈40，且已进入全显距离）',
    focOk && Math.abs(foc.dist - 40) <= 0.5 && foc.zoomAll === true, JSON.stringify(foc));
  await page.screenshot({ path: path.join(OUT, 'n20_hk_trail_focus.png') });

  // 图层开关
  await page.evaluate(() => window.__app.layers.trails.set(false));
  await page.waitForFunction(() => { const t = window.__app.layers.trails;
    return t.group() === false && t.meshes()[0].visible === false; }, { timeout: 15000 });
  const toff = await page.evaluate(() => { const t = window.__app.layers.trails;
    return { on: t.on(), group: t.group(), vis: t.meshes()[0].visible, cb: document.getElementById('lyTrail').checked }; });
  await page.evaluate(() => window.__app.layers.trails.set(true));
  await page.waitForFunction(() => { const t = window.__app.layers.trails;
    return t.group() === true && t.meshes()[0].visible === true; }, { timeout: 15000 });
  const ton = await page.evaluate(() => { const t = window.__app.layers.trails;
    return { on: t.on(), group: t.group(), vis: t.meshes()[0].visible, cb: document.getElementById('lyTrail').checked }; });
  check('徒步路线图层开关可关闭 / 恢复',
    toff.on === false && toff.group === false && toff.vis === false && toff.cb === false &&
    ton.on === true && ton.group === true && ton.vis === true && ton.cb === true,
    JSON.stringify({ off: toff, on: ton }));

  // 切到河南：路线分组 / 图例行隐藏；榜单选择器隐藏
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForTimeout(800);
  const hn = await page.evaluate(() => {
    const a = window.__app, t = a.layers.trails;
    return { view: a.currentView(), group: t.group(), row: t.rowShown(), rankProv: a.rankings.prov(),
      rankUi: a.rankings.ui(), visible: a.rankings.visibleCount() };
  });
  check('切回河南：路线组隐藏 / 图例行隐藏 / 榜单选择器隐藏（不残留港澳筛选）',
    hn.view === 'henan' && hn.group === false && hn.row === false && hn.rankProv === '' &&
    hn.rankUi.rowShown === false && hn.visible === 349, JSON.stringify(hn));

  // ---------- 5. 澳门视图：默认 mo-must 12 站，放大全显 32 站 ----------
  await page.evaluate(() => window.__app.applyView('aomen', { instant: true }));
  await page.waitForTimeout(1200);
  const mo = await page.evaluate(() => {
    const a = window.__app;
    const vis = a.spots.filter(a.spotVisible);
    return { view: a.currentView(), prov: a.rankings.prov(), current: a.rankings.current(), active: a.rankings.active(),
      visible: vis.length, ids: vis.map(s => s.id), total: a.spots.filter(s => s.prov === 'aomen').length,
      ui: a.rankings.ui(), stat: document.getElementById('stat').textContent, trailRow: a.layers.trails.rowShown() };
  });
  const moList = await page.evaluate(() => window.__app.rankings.list().find(r => r.id === 'mo-must'));
  check('澳门视图默认「澳门必打卡景点榜」12 站（选择器 2 项）',
    mo.view === 'aomen' && mo.prov === 'aomen' && mo.current === 'mo-must' && mo.active === 'mo-must' &&
    mo.visible === 12 && JSON.stringify(mo.ids.slice().sort()) === JSON.stringify(moList.spots.slice().sort()) &&
    mo.total === 32 && mo.ui.options === 2 && mo.ui.value === 'mo-must' && /12 站/.test(mo.stat),
    JSON.stringify({ visible: mo.visible, ui: mo.ui, stat: mo.stat }));
  check('澳门视图不显示香港徒步路线行', mo.trailRow === false, mo.trailRow);
  await page.screenshot({ path: path.join(OUT, 'n20_mo_rank.png') });
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 15; a.state.cur.dist = 15; });
  await page.waitForFunction('window.__app.rankings.zoomAll() === true', { timeout: 8000 });
  await page.waitForTimeout(500);
  const moz = await page.evaluate(() => {
    const a = window.__app;
    return { zoomAll: a.rankings.zoomAll(), active: a.rankings.active(), visible: a.rankings.visibleCount(),
      stat: document.getElementById('stat').textContent };
  });
  check('澳门放大（dist=15 ≤ 26×0.62=16.12）：显示全部 32 站',
    moz.zoomAll === true && moz.active === '' && moz.visible === 32 && /32 站/.test(moz.stat),
    JSON.stringify(moz));

  check('console error = 0', consoleErrors.length === 0, consoleErrors.slice(0, 5).join(' | ') || 'none');

  await browser.close();
  const fail = results.filter(r => !r.ok).length;
  console.log(`\n=== N20 PROBE: ${results.length - fail}/${results.length} PASS (ready ${readyMs}ms) ===`);
  fs.writeFileSync(path.join(OUT, 'n20_probe.json'), JSON.stringify({ readyMs, results }, null, 2));
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('ERROR', e); process.exit(2); });
