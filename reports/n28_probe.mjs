// N28 门禁探针（无头 Edge + SwiftShader）：
//   1) 全国地图：地名只显示到省级 —— 不再绘制地 / 市名称（places 层不画 lv2+，省名由 drawProvinces 绘制）；
//      地名控件默认「省」，在总览点 市/县/镇 仍收回到 省；切到省级视图恢复默认「市」级别。
//   2) 省级地图点击进入地市视图：遮罩只保留该地市（市界内 mask=0 / 市外省内=1 / 省外=1），只画该地市边界；
//      地市范围按 UI 可见区完整拟合居中；默认显示该地市全部景点（等级闸门全部放开 + 不做图钉遮挡剔除）。
//   3) 返回全省恢复省级遮罩与地名级别；切换其他地市遮罩跟随；深链 #/region=henan/city=410300 同样生效。
//   4) console error = 0
import { createRequire } from 'module';
import path from 'path';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE = 'C://Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const VIS = { x0: 330, y0: 56, x1: 1584, y1: 886 };
const VIS_CX = (VIS.x0 + VIS.x1) / 2, VIS_CY = (VIS.y0 + VIS.y1) / 2;
const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitIdle(page, timeout = 20000) {
  await sleep(80);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout });
  await sleep(120);
}
async function waitCities(page, n, timeout = 20000) {
  if (!n) return;
  await page.waitForFunction(k => window.__app.cities.stats().drawn === k, n, { timeout });
  await sleep(150);
}
function cityBounds(arg) {
  const prov = arg[0], adcode = arg[1];
  const a = window.__app;
  const sh = (window.__CITY && window.__CITY[prov]) ? window.__CITY[prov] : null;
  if (!sh) return null;
  const c = sh.cities.find(x => String(x.adcode) === String(adcode));
  if (!c) return null;
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, n = 0;
  c.polygons.forEach(r => r.forEach(p => {
    const s = a.projectGeo(p[0], p[1]);
    if (!s.vis) return;
    x0 = Math.min(x0, s.x); x1 = Math.max(x1, s.x); y0 = Math.min(y0, s.y); y1 = Math.max(y1, s.y); n++;
  }));
  return { x0, y0, x1, y1, n, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2,
    fillH: (y1 - y0) / (886 - 56), fillW: (x1 - x0) / (1584 - 330) };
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
  await sleep(500);

  // ---------- 1. 全国地图：地名只到省级 ----------
  const ov = await page.evaluate(() => {
    const a = window.__app;
    const ps = a.layers.places.stats();
    const pr = a.provinces.stats();
    const active = Array.from(document.querySelectorAll('#placeSeg button.on')).map(b => b.dataset.lv);
    const lv2 = ps.names.filter(n => n[0] >= 2).map(n => n[3]);
    return { view: a.currentView(), overview: a.isOverview(), placeLv: a.layers.places.lv(),
      byLv: ps.byLv, drawn: ps.drawn, provDrawn: pr.drawn, provNames: pr.names,
      provBoxes: pr.boxes.map(b => b[5]), active, lv2 };
  });
  check('全国总览：地名级别默认=省（placeLv=1，控件高亮「省」）',
    ov.view === 'all' && ov.overview && ov.placeLv === 1 && ov.active.length === 1 && ov.active[0] === '1',
    `view=${ov.view} placeLv=${ov.placeLv} active=${ov.active.join(',')}`);
  check('全国总览：不绘制地 / 市名称（places lv2+ = 0）',
    (ov.byLv['2'] || 0) === 0 && (ov.byLv['3'] || 0) === 0 && (ov.byLv['4'] || 0) === 0 && ov.lv2.length === 0,
    `byLv=${JSON.stringify(ov.byLv)}`);
  check('全国总览：省名由省级边界层绘制（≥ 30 个省名）',
    ov.provDrawn === 35 && ov.provNames >= 30 && ov.provBoxes.some(t => t === '河南') && ov.provBoxes.some(t => t === '四川'),
    `drawn=${ov.provDrawn} names=${ov.provNames}`);

  // 总览下点 市 / 县 / 镇 仍被收回到 省
  await page.evaluate(() => {
    const bs = Array.from(document.querySelectorAll('#placeSeg button'));
    bs.forEach(b => b.click());
  });
  await sleep(300);
  const ovClamp = await page.evaluate(() => {
    const a = window.__app;
    const ps = a.layers.places.stats();
    return { placeLv: a.layers.places.lv(), active: Array.from(document.querySelectorAll('#placeSeg button.on')).map(b => b.dataset.lv),
      byLv: ps.byLv };
  });
  check('全国总览点 市/县/镇：级别收回到 省，仍不出现地市名',
    ovClamp.placeLv === 1 && ovClamp.active.join(',') === '1' && !(ovClamp.byLv['2'] || 0) && !(ovClamp.byLv['3'] || 0),
    `placeLv=${ovClamp.placeLv} active=${ovClamp.active.join(',')} byLv=${JSON.stringify(ovClamp.byLv)}`);

  // ---------- 2. 省级视图：恢复「市」级地名 + 进入地市 ----------
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  const hnN = await page.evaluate(() => window.__app.cities.ensure('henan'));
  await waitCities(page, hnN);
  const hn = await page.evaluate(() => {
    const a = window.__app;
    const ps = a.layers.places.stats();
    return { placeLv: a.layers.places.lv(), byLv: ps.byLv, drawn: ps.drawn, citiesDrawn: a.cities.stats().drawn,
      cityMask: a.region.cityMask, mZz: a.maskAtGeo(113.625, 34.746), mLy: a.maskAtGeo(111.6838, 34.3144) };
  });
  check('省级视图：地名级别恢复为市（lv2 地市名可见）', hn.placeLv === 2 && (hn.byLv['2'] || 0) >= 15,
    `placeLv=${hn.placeLv} byLv=${JSON.stringify(hn.byLv)}`);
  check('省级视图：河南遮罩内郑州 / 洛阳均可见（mask=0）且绘制 18 地市',
    hn.mZz === 0 && hn.mLy === 0 && hn.citiesDrawn === 18 && !hn.cityMask,
    `mZz=${hn.mZz} mLy=${hn.mLy} drawn=${hn.citiesDrawn} cityMask=${hn.cityMask}`);

  await page.evaluate(() => window.__app.cities.enter('henan-luoyang', {}));
  await waitIdle(page);
  await sleep(250);
  const ly = await page.evaluate(() => {
    const a = window.__app;
    const st = a.cities.stats();
    const cv = a.cities.current();
    const vis = a.cities.visible();
    const pv = a.pinVis();
    return { cv, hash: location.hash, back: a.cities.backShown(),
      cam: { lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist },
      drawn: st.drawn, names: st.names, active: st.active,
      gate: a.gate(), visN: vis.length, pins: pv.length, pinShown: pv.filter(p => p.shown).length,
      pinIds: pv.map(p => p.id),
      mIn: a.maskAtGeo(111.6838, 34.3144), mOutCity: a.maskAtGeo(113.625, 34.746),
      mOutProv: a.maskAtGeo(116.4053, 39.905), cityMask: a.region.cityMask, regionCity: a.region.city,
      placeOut: a.layers.places.maskedOut(), placeTotal: a.layers.places.total,
      stat: document.getElementById('stat').textContent, tween: a.camTweening() };
  });
  const bd = await page.evaluate(cityBounds, ['henan', '410300']);
  check('点击进入洛阳地市视图（hash / 返回按钮 / 相机收敛）',
    ly.cv && ly.cv.code === 'henan-luoyang' && ly.hash === '#/region=henan/city=410300' && ly.back && !ly.tween &&
    Math.abs(ly.cam.dist - ly.cv.view.dist) < 0.6, JSON.stringify({ cv: ly.cv && ly.cv.code, hash: ly.hash, dist: ly.cam.dist }));
  check('地市视图遮罩：只显示该地市（市内=0 / 市外省内=1 / 省外=1）',
    ly.mIn === 0 && ly.mOutCity === 1 && ly.mOutProv === 1 && ly.cityMask && ly.regionCity === '410300',
    `in=${ly.mIn} outCity=${ly.mOutCity} outProv=${ly.mOutProv} cityMask=${ly.cityMask} city=${ly.regionCity}`);
  check('地市视图只绘制当前地市边界（drawn=1, active=410300）', ly.drawn === 1 && ly.active === '410300' && ly.names === 1,
    `drawn=${ly.drawn} names=${ly.names} active=${ly.active}`);
  check('地市范围适应屏幕：完整落在 UI 可见区且居中、尽量放大',
    bd && bd.x0 >= VIS.x0 - 2 && bd.x1 <= VIS.x1 + 2 && bd.y0 >= VIS.y0 - 2 && bd.y1 <= VIS.y1 + 2 &&
    Math.abs(bd.cx - VIS_CX) <= 26 && Math.abs(bd.cy - VIS_CY) <= 26 && bd.fillH >= 0.65,
    bd ? `bb=[${bd.x0.toFixed(0)},${bd.y0.toFixed(0)},${bd.x1.toFixed(0)},${bd.y1.toFixed(0)}] c=[${bd.cx.toFixed(0)},${bd.cy.toFixed(0)}] fillH=${bd.fillH.toFixed(2)} fillW=${bd.fillW.toFixed(2)}` : 'none');
  check('地市视图默认显示全部景点：闸门全部放开 + 图钉数=本市景点数（42/42）',
    ly.gate.lv.every(v => !Number.isFinite(v)) && ly.gate.name.every(v => !Number.isFinite(v)) &&
    ly.visN === 42 && ly.pins === 42 && ly.pins === ly.visN,
    `gate=${JSON.stringify(ly.gate.lv)} pins=${ly.pins} vis=${ly.visN}`);
  check('地市视图景点标签有显示（图钉标签不全被避让隐藏）', ly.pinShown >= 20, `pinShown=${ly.pinShown}/${ly.pins}`);
  check('地市视图统计收窄到洛阳', /^42 站/.test(ly.stat) && /洛阳/.test(ly.stat), ly.stat);

  // 地市视图点击遮罩空白 → 返回全省（找画布上未被标签 / 图钉 / 面板覆盖的遮罩区）
  const blank = await page.evaluate(() => {
    const a = window.__app;
    const lbls = Array.from(document.querySelectorAll('#labels .lbl'))
      .filter(el => el.style.display !== 'none')
      .map(el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; });
    for (let y = 80; y < 870; y += 14) {
      for (let x = 350; x < 1560; x += 14) {
        const top = document.elementFromPoint(x, y);
        if (!top || top.id !== 'gl') continue;
        if (a.cities.atScreen(x, y)) continue;
        if (lbls.some(b => x >= b[0] - 4 && x <= b[2] + 4 && y >= b[1] - 4 && y <= b[3] + 4)) continue;
        return { x, y };
      }
    }
    return null;
  });
  check('地市视图找到遮罩空白点（画布未被标签 / 图钉遮挡）', !!blank, blank ? `${blank.x},${blank.y}` : 'none');
  if (blank) await page.mouse.click(blank.x, blank.y);
  await waitIdle(page);
  const afterBlank = await page.evaluate(() => {
    const a = window.__app;
    return { cv: a.cities.current(), view: a.currentView(), mZz: a.maskAtGeo(113.625, 34.746),
      drawn: a.cities.stats().drawn, placeLv: a.layers.places.lv() };
  });
  check('地市视图点击遮罩空白 → 返回河南全省（省级遮罩恢复 / 18 地市重绘）',
    !afterBlank.cv && afterBlank.view === 'henan' && afterBlank.mZz === 0 && afterBlank.drawn === 18 && afterBlank.placeLv === 2,
    JSON.stringify(afterBlank));

  // ---------- 3. 切到郑州：遮罩跟随 ----------
  await page.evaluate(() => window.__app.cities.enter('henan-zhengzhou', {}));
  await waitIdle(page);
  await sleep(250);
  const zz = await page.evaluate(() => {
    const a = window.__app;
    const vis = a.cities.visible();
    return { cv: a.cities.current(), mIn: a.maskAtGeo(113.625, 34.746), mLy: a.maskAtGeo(111.6838, 34.3144),
      pins: a.pinVis().length, visN: vis.length, drawn: a.cities.stats().drawn, hash: location.hash };
  });
  check('切换到郑州：遮罩改为郑州（市内=0 / 洛阳=1），显示郑州全部景点',
    zz.cv && zz.cv.code === 'henan-zhengzhou' && zz.mIn === 0 && zz.mLy === 1 && zz.drawn === 1 &&
    zz.pins === zz.visN && zz.visN > 0 && /city=410100/.test(zz.hash),
    `in=${zz.mIn} ly=${zz.mLy} pins=${zz.pins}/${zz.visN} hash=${zz.hash}`);

  // ---------- 4. 深链直接进地市 ----------
  const page2 = await ctx.newPage();
  const err2 = [];
  page2.on('console', m => { if (m.type() === 'error') err2.push(m.text()); });
  page2.on('pageerror', e => err2.push('pageerror: ' + e.message));
  await page2.goto(FILE + '#/region=henan/city=410300', { waitUntil: 'load', timeout: 120000 });
  await page2.waitForFunction('window.__READY===true', { timeout: 180000 });
  await sleep(800);
  const deep = await page2.evaluate(() => {
    const a = window.__app;
    const cv = a.cities.current();
    return { cv: cv && cv.code, mIn: a.maskAtGeo(111.6838, 34.3144), mOut: a.maskAtGeo(113.625, 34.746),
      pins: a.pinVis().length, visN: a.cities.visible().length, drawn: a.cities.stats().drawn, gate: a.gate() };
  });
  check('深链 #/region=henan/city=410300：遮罩洛阳 + 全部景点显示',
    deep.cv === 'henan-luoyang' && deep.mIn === 0 && deep.mOut === 1 && deep.drawn === 1 &&
    deep.pins === 42 && deep.visN === 42 && deep.gate.lv.every(v => !Number.isFinite(v)),
    JSON.stringify(deep));
  check('深链页面 console error = 0', err2.length === 0, err2.join(' | '));
  await page2.close();

  check('console error = 0', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));
  const readyLimit = process.env.TARGET_URL ? 30000 : 20000;   // 线上走网络，与 online_verify 同口径 30s
  check('首屏 __READY ≤ ' + readyLimit + 'ms', readyMs <= readyLimit, readyMs + 'ms');
  const fails = results.filter(r => !r.ok);
  console.log(`\n=== N28 PROBE: ${results.length - fails.length}/${results.length} PASS (ready ${readyMs}ms) ===`);
  if (fails.length) console.log('FAILED:/n' + fails.map(f => ' - ' + f.name + ' | ' + f.extra).join('\n'));
  await browser.close();
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR:', e); process.exit(2); });
