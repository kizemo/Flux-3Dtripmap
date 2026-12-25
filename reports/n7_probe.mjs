// N7 门禁探针（无头 Edge + SwiftShader）：全国默认全景 + 省界悬停/点击跳转 + 去遮罩按钮 + 平滑切换 + 公路懒加载
// 用法：node reports\n7_probe.mjs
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
  await page.waitForTimeout(1500);

  // ---- 1. 全国默认态：overview / 图层全关 / 无 isoBtn / 无 roads.js 首屏 ----
  const st = await page.evaluate(() => {
    const a = window.__app;
    return {
      view: a.currentView(), hash: location.hash, sel: document.getElementById('regionSel').value,
      overview: a.isOverview(), provOverview: a.provinces.overview(), maskOn: a.state.maskOn,
      isoBtn: !!document.getElementById('isoBtn'),
      roadOn: a.state.roadOn, roadNameOn: a.state.roadNameOn,
      waterNameOn: a.state.waterNameOn, peakNameOn: a.state.peakNameOn,
      roadsPresent: a.layers.roads.present, roadsScripts: document.querySelectorAll('script[src*="roads.js"]').length,
      roadsUrl: window.__ROADS_URL || '',
      wlVis: a.layers.waterLabels.visible().length,
      rgVis: a.layers.ranges.visible().length,
      pinsVis: a.pins.filter(p => p.screen.vis).length,
      pinElsShown: a.pins.filter(p => p.el && p.el.style.display !== 'none').length,
    };
  });
  check('首屏=全国视图 all', st.view === 'all' && st.hash === '#/region=all' && st.sel === 'all', JSON.stringify({ v: st.view, h: st.hash, s: st.sel }));
  check('默认 overview=true + maskOn=true', st.overview === true && st.provOverview === true && st.maskOn === true, JSON.stringify({ o: st.overview, m: st.maskOn }));
  check('#isoBtn 已从 DOM 移除', st.isoBtn === false, st.isoBtn);
  check('默认隐藏公路/路名/水系名/山系名', st.roadOn === false && st.roadNameOn === false && st.waterNameOn === false && st.peakNameOn === false,
    JSON.stringify({ r: st.roadOn, rn: st.roadNameOn, wn: st.waterNameOn, pn: st.peakNameOn }));
  check('默认不显示水系/山系标签与图钉', st.wlVis === 0 && st.rgVis === 0 && st.pinsVis === 0 && st.pinElsShown === 0,
    JSON.stringify({ wl: st.wlVis, rg: st.rgVis, pv: st.pinsVis, pe: st.pinElsShown }));
  check('公路懒加载：首屏未加载 roads.js', st.roadsPresent === false && st.roadsScripts === 0 && /data\/roads\.js(\?v=[0-9a-f]+)?$/.test(st.roadsUrl),
    JSON.stringify({ p: st.roadsPresent, s: st.roadsScripts, u: st.roadsUrl }));

  // 等相机初始飞行收敛，再取省界统计
  try {
    await page.waitForFunction(() => {
      const a = window.__app, c = a.state.cur, t = a.state.cam;
      return !a.camTweening() && Math.abs(c.lon - t.lon) < 0.05 && Math.abs(c.lat - t.lat) < 0.05 && Math.abs(c.dist - t.dist) < 5;
    }, { timeout: 60000 });
  } catch (e) { console.log('WARN: 初始相机未收敛'); }
  await page.waitForTimeout(400);

  // ---- 2. 省界绘制 + 索引映射 ----
  const pv = await page.evaluate(() => {
    const a = window.__app, ps = a.provinces.stats();
    return {
      total: a.provinces.total(), drawn: ps.drawn, names: ps.names,
      hn: a.provinces.atGeo(113.65, 34.75), sh: a.provinces.atGeo(121.47, 31.23),
      bj: a.provinces.atGeo(116.40, 39.90), tokyo: a.provinces.atGeo(139.70, 35.70),
      views: a.provinces.views(),
      shAtGeo: a.provinces.atGeo(117.95, 28.68),   // 上饶：无单省视图 → 应回退江西
    };
  });
  check('35 个省级单元边界全部绘制', pv.total === 35 && pv.drawn === 35, pv.drawn + '/' + pv.total);
  check('省名标注绘制 ≥ 30', pv.names >= 30, pv.names);
  check('atGeo 命中：河南/上海/北京；境外=null（N24 上海点击归属独立 shanghai 视图）', pv.hn && pv.hn.adcode === '410000' && pv.hn.view === 'henan' &&
    pv.sh && pv.sh.adcode === '310000' && pv.sh.view === 'shanghai' && pv.bj && pv.bj.adcode === '110000' && pv.tokyo === null,
    JSON.stringify({ hn: pv.hn && pv.hn.adcode, sh: pv.sh && pv.sh.adcode, bj: pv.bj && pv.bj.adcode, tk: pv.tokyo }));
  check('上饶(361100) 落入江西视图回退', pv.shAtGeo && pv.shAtGeo.view === 'jiangxi', JSON.stringify(pv.shAtGeo));
  const unmapped = Object.keys(pv.views).length;
  check('省级视图映射覆盖 34 省 + 上海', unmapped >= 34, unmapped);

  await page.screenshot({ path: path.join(OUT, 'n7_overview.png'), timeout: 120000 });

  // ---- 3. 悬停省份高亮 ----
  const hnScr = await page.evaluate(() => window.__app.projectGeo(113.65, 34.75));
  await page.mouse.move(hnScr.x, hnScr.y);
  await page.waitForTimeout(350);
  const hv = await page.evaluate((xy) => {
    const a = window.__app;
    const ps = a.provinces.stats();
    return {
      hover: a.provinces.hover(), statHover: ps.hover, cursor: document.querySelector('canvas').style.cursor,
      at: a.provinces.atScreen(xy.x, xy.y),
    };
  }, hnScr);
  check('悬停河南：hoverUnit=410000 + 高亮记录', hv.hover === '410000' && !!hv.at && hv.at.adcode === '410000',
    JSON.stringify({ h: hv.hover, at: hv.at && hv.at.adcode, sh: hv.statHover }));
  check('悬停时鼠标指针变 pointer', hv.cursor === 'pointer', hv.cursor);
  await page.screenshot({ path: path.join(OUT, 'n7_hover.png'), timeout: 120000 });

  // ---- 4. 点击省份 → 进入该区域地图（平滑相机 + 遮罩交叉淡入） ----
  const pre = await page.evaluate(() => ({ cur: Object.assign({}, window.__app.state.cur), cam: Object.assign({}, window.__app.state.cam) }));
  await page.mouse.click(hnScr.x, hnScr.y);
  // 无头 SwiftShader 单帧可 >1.1s（补间按墙钟推进，可能一帧内走完），所以「启动未瞬移」在 click 后立即读；
  // 中间态（0<maskMix<1）由下方下拉切上海那步在真实帧里验证。
  const mid = await page.evaluate(() => {
    const a = window.__app, c = a.state.cur, t = a.state.cam;
    return {
      view: a.currentView(), hash: location.hash, sel: document.getElementById('regionSel').value,
      title: document.title, regionTitle: a.region.title, overview: a.isOverview(),
      camTweening: a.camTweening(), maskTweening: a.maskTweening(), maskMix: a.maskMix(),
      cur: { lon: c.lon, lat: c.lat, dist: c.dist }, cam: { lon: t.lon, lat: t.lat, dist: t.dist },
      ctx: a.state.cam.dist,
    };
  });
  check('点击河南 → 视图/哈希/下拉/标题', mid.view === 'henan' && mid.hash === '#/region=henan' && mid.sel === 'henan' && /河南/.test(mid.regionTitle || ''),
    JSON.stringify({ v: mid.view, h: mid.hash, s: mid.sel, t: mid.regionTitle }));
  check('点击后退出 overview', mid.overview === false, mid.overview);
  check('平滑切换已启动：camTween + maskTween 同时挂起（maskMix<1）',
    mid.camTweening === true && mid.maskTweening === true && mid.maskMix < 1,
    JSON.stringify({ ct: mid.camTweening, mt: mid.maskTweening, mix: +mid.maskMix.toFixed(3) }));
  // 相机尚未瞬移到目标（cur 仍是起点，目标已是河南）
  const notSnapped = Math.abs(mid.cur.dist - pre.cur.dist) < 1 && Math.abs(mid.cam.dist - mid.cur.dist) > 1 && mid.cam.dist < 2000;
  check('相机补间：目标已切到河南、当前画面仍停在起点（非瞬移）', notSnapped,
    JSON.stringify({ from: Math.round(pre.cur.dist), now: Math.round(mid.cur.dist), to: Math.round(mid.cam.dist) }));

  // 等过渡结束
  let settle = null;
  try {
    await page.waitForFunction(() => {
      const a = window.__app, c = a.state.cur, t = a.state.cam;
      return !a.camTweening() && !a.maskTweening() && a.maskMix() === 1 &&
        Math.abs(c.lon - t.lon) < 0.02 && Math.abs(c.lat - t.lat) < 0.02 && Math.abs(c.dist - t.dist) < 2;
    }, { timeout: 60000 });
    settle = await page.evaluate(() => {
      const a = window.__app;
      return {
        camTweening: a.camTweening(), maskTweening: a.maskTweening(), maskMix: a.maskMix(),
        cur: { lon: +a.state.cur.lon.toFixed(3), lat: +a.state.cur.lat.toFixed(3), dist: Math.round(a.state.cur.dist) },
        lat: a.state.cam.lat,
        roadOn: a.state.roadOn, roadNameOn: a.state.roadNameOn, waterNameOn: a.state.waterNameOn, peakNameOn: a.state.peakNameOn,
        provDrawn: a.provinces.stats().drawn,
        maskIn: a.maskAtGeo(113.65, 34.75), maskOut: a.maskAtGeo(116.40, 39.90), maskOn: a.state.maskOn,
      };
    });
  } catch (e) { settle = null; }
  check('过渡收敛：tween 结束 + maskMix=1', !!settle && settle.camTweening === false && settle.maskTweening === false && settle.maskMix === 1,
    settle ? JSON.stringify({ ct: settle.camTweening, mt: settle.maskTweening, mix: settle.maskMix }) : 'timeout');
  check('河南聚焦相机目标（lon≈113.65 / dist 单省）', !!settle && Math.abs(settle.cur.lon - 113.65) < 0.2 && settle.cur.dist < 2000,
    settle ? JSON.stringify(settle.cur) : 'timeout');
  check('进入河南后图层恢复：公路/路名/水系/山系 开', !!settle && settle.roadOn && settle.roadNameOn && settle.waterNameOn && settle.peakNameOn,
    settle ? JSON.stringify({ r: settle.roadOn, rn: settle.roadNameOn, w: settle.waterNameOn, p: settle.peakNameOn }) : 'timeout');
  check('非概览视图不画省界', !!settle && settle.provDrawn === 0, settle && settle.provDrawn);
  check('自动遮罩：河南内=0 / 北京=1 / maskOn=true', !!settle && settle.maskIn === 0 && settle.maskOut === 1 && settle.maskOn === true,
    settle ? JSON.stringify({ i: settle.maskIn, o: settle.maskOut, m: settle.maskOn }) : 'timeout');
  await page.screenshot({ path: path.join(OUT, 'n7_henan.png'), timeout: 120000 });

  // ---- 5. 公路懒加载结果 ----
  let rd = null;
  try {
    await page.waitForFunction(() => window.__app.layers.roads.present === true, { timeout: 60000 });
    rd = await page.evaluate(() => {
      const a = window.__app, R = a.layers.roads;
      return {
        present: R.present, segments: R.segments, points: R.points, tol: R.tol,
        scripts: document.querySelectorAll('script[src*="roads.js"]').length,
        meshes: R.meshes(), legend: document.getElementById('roadLegend') ? document.getElementById('roadLegend').textContent.trim() : '',
        loading: R.loading,
      };
    });
  } catch (e) { rd = null; }
  check('roads.js 懒加载成功：present + segments>0 + 仅 1 个脚本标签', !!rd && rd.present && rd.segments > 0 && rd.scripts === 1,
    rd ? JSON.stringify({ p: rd.present, seg: rd.segments, s: rd.scripts }) : 'timeout');
  check('高速路网点数/容差入元数据', !!rd && rd.points > 0 && rd.tol > 0, rd ? JSON.stringify({ pts: rd.points, tol: rd.tol }) : 'timeout');
  check('公路网格已构建（motorway）', !!rd && rd.meshes.length >= 1 && rd.meshes.some(m => m.cls === 'motorway' && m.tris > 0),
    rd ? JSON.stringify(rd.meshes.map(m => ({ c: m.cls, t: m.tris }))) : 'timeout');

  // ---- 6. 切换另一个区域（下拉）→ 自动遮罩 + 平滑 ----
  await page.selectOption('#regionSel', 'sh');
  await page.waitForTimeout(150);
  const shMid = await page.evaluate(() => {
    const a = window.__app;
    return { view: a.currentView(), camTweening: a.camTweening(), maskTweening: a.maskTweening(), maskMix: a.maskMix() };
  });
  check('下拉切上海：平滑切换进行中', shMid.view === 'sh' && shMid.camTweening === true && shMid.maskTweening === true && shMid.maskMix < 1,
    JSON.stringify(shMid));
  let shS = null;
  try {
    await page.waitForFunction(() => {
      const a = window.__app;
      return !a.camTweening() && !a.maskTweening() && a.maskMix() === 1 && a.currentView() === 'sh';
    }, { timeout: 60000 });
    await page.waitForTimeout(200);
    shS = await page.evaluate(() => {
      const a = window.__app;
      return { maskOn: a.state.maskOn, inSh: a.maskAtGeo(121.47, 31.23), outZz: a.maskAtGeo(113.65, 34.75), outBj: a.maskAtGeo(116.40, 39.90),
        isoBtn: !!document.getElementById('isoBtn') };
    });
  } catch (e) { shS = null; }
  check('上海视图自动遮罩区域外（上海=0 / 郑州=1 / 北京=1，仍无 isoBtn）',
    !!shS && shS.maskOn === true && shS.inSh === 0 && shS.outZz === 1 && shS.outBj === 1 && shS.isoBtn === false,
    shS ? JSON.stringify(shS) : 'timeout');

  // ---- 7. 「全景」按钮：N20 起留在上海周边（相机回该视图默认取景）；再用区域下拉回全国 ----
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist = 600; a.state.cam.lon += 1.2; });
  await page.waitForTimeout(300);
  await page.click('#viewAll');
  await page.waitForTimeout(200);
  const backMid = await page.evaluate(() => {
    const a = window.__app;
    const want = a.views.find(v => v.code === 'sh').view;
    return { view: a.currentView(), overview: a.isOverview(), camTweening: a.camTweening(), maskTweening: a.maskTweening(),
      roadOn: a.state.roadOn, waterNameOn: a.state.waterNameOn,
      cam: { lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist },
      cur: { lon: a.state.cur.lon, lat: a.state.cur.lat, dist: a.state.cur.dist }, want };
  });
  // 低帧率环境（SwiftShader）下 200 ms 内补间可能已跑完：允许「正在补间」或「已收敛到目标取景」两种状态
  const shNear = Math.abs(backMid.cur.lon - backMid.want.lon) < 0.05 && Math.abs(backMid.cur.dist - backMid.want.dist) < 5;
  check('上海周边点「全景」：留在 sh + 平滑回位（不再跳回 all）',
    backMid.view === 'sh' && backMid.overview === false && (backMid.camTweening === true || shNear) &&
    Math.abs(backMid.cam.dist - backMid.want.dist) <= 1 && Math.abs(backMid.cam.lon - backMid.want.lon) < 1e-3,
    JSON.stringify(backMid));
  // 区域下拉切回全国
  await page.selectOption('#regionSel', 'all');
  await page.waitForTimeout(200);
  const allMid = await page.evaluate(() => {
    const a = window.__app;
    return { view: a.currentView(), overview: a.isOverview(), camTweening: a.camTweening(), maskTweening: a.maskTweening(),
      roadOn: a.state.roadOn, waterNameOn: a.state.waterNameOn };
  });
  check('下拉回全国：overview + 平滑 + 默认隐藏公路/水系',
    allMid.view === 'all' && allMid.overview === true && allMid.camTweening === true &&
    allMid.roadOn === false && allMid.waterNameOn === false, JSON.stringify(allMid));
  let backS = null;
  try {
    await page.waitForFunction(() => {
      const a = window.__app, c = a.state.cur, t = a.state.cam;
      return !a.camTweening() && !a.maskTweening() && a.maskMix() === 1 &&
        Math.abs(c.lon - t.lon) < 0.05 && Math.abs(c.lat - t.lat) < 0.05 && Math.abs(c.dist - t.dist) < 5;
    }, { timeout: 60000 });
    await page.waitForTimeout(300);
    backS = await page.evaluate(() => {
      const a = window.__app;
      return { view: a.currentView(), overview: a.isOverview(), provDrawn: a.provinces.stats().drawn,
        pinsVis: a.pins.filter(p => p.screen.vis).length, maskOn: a.state.maskOn };
    });
  } catch (e) { backS = null; }
  check('全国收口：省界重绘 35 + 图钉隐藏 + maskOn', !!backS && backS.view === 'all' && backS.overview === true &&
    backS.provDrawn === 35 && backS.pinsVis === 0 && backS.maskOn === true, backS ? JSON.stringify(backS) : 'timeout');
  await page.screenshot({ path: path.join(OUT, 'n7_overview_back.png'), timeout: 120000 });

  // ---- 8. 性能/错误 ----
  check('首屏 __READY ≤ 20000ms', readyMs <= 20000, readyMs + 'ms');
  check('console error=0', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));

  const fails = results.filter(r => !r.ok);
  const summary = {
    at: new Date().toISOString(), readyMs, total: results.length,
    pass: results.length - fails.length, fail: fails.length, failures: fails,
    details: results, boot: st, prov: { total: pv.total, drawn: pv.drawn, names: pv.names },
    hover: hv, clickMid: mid, settle, roads: rd, shMid, shS, backMid, allMid, backS,
  };
  fs.writeFileSync(path.join(OUT, 'n7_probe.json'), JSON.stringify(summary, null, 1));
  console.log('=== N7 PROBE: ' + summary.pass + '/' + summary.total + ' PASS (ready ' + readyMs + 'ms) ===');
  await browser.close();
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR', e); process.exit(2); });
