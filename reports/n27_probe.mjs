// N27 门禁探针（无头 Edge + SwiftShader）：省级视图地市边界 / 悬停高亮 / 点击空白进入地市全景
//   1) 懒加载：首屏不加载 city_*.js；切到省级视图才拉该省分片（33 省 / 475 地市）
//   2) 省级视图绘制该省全部地市边界（暗底 + 浅线），悬停命中地市 → hoverCity / stats.hover / 金色高亮 + 地名注记 + pointer
//   3) 点击景点标签 → 选中景点、不进入地市；点击山名 / 水系名标签 → 不进入地市
//   4) 点击地市空白 → 进入地市视图：hash #/region=<省>/city=<adcode>、返回按钮显示、相机=city.view、
//      地市边界完整落在 UI 可见区 x[330,1584]×y[56,886] 且居中、图钉 / 列表 / 统计按 spotCity 收窄
//   5) 地市视图「全景」= 重新完整显示该地市；「← 返回全省」回省视图；点击其他地市可切换；「全国」退出
//   6) 直辖市辖区注记（北京 16 区）、台湾（无地市数据）不报错、深链 #/region=henan/city=410300 直进洛阳
//   7) console error = 0
import { createRequire } from 'module';
import path from 'path';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports');
const VIS = { x0: 330, y0: 56, x1: 1584, y1: 886 };
const VIS_CX = (VIS.x0 + VIS.x1) / 2, VIS_CY = (VIS.y0 + VIS.y1) / 2;
const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
// 等相机 / 遮罩补间收敛（SwiftShader 帧率低，固定 sleep 不可靠）
async function waitIdle(page, timeout = 20000) {
  await sleep(80);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout });
  await sleep(120);
}
// 等地市分片绘制完成（drawn == 该省地市总数）
async function waitCities(page, n, timeout = 20000) {
  if (!n) return;
  await page.waitForFunction(k => window.__app.cities.stats().drawn === k, n, { timeout });
  await sleep(150);
}

// 页面内函数：找一个位于指定地市、且不被可见 DOM 标签 / 图钉覆盖的空白点
function findBlank(adcode) {
  const a = window.__app;
  const vis = { x0: 330, y0: 56, x1: 1584, y1: 886 };
  const lbls = Array.from(document.querySelectorAll('#labels .lbl'))
    .filter(el => el.style.display !== 'none')
    .map(el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; });
  const pins = a.pinVis();
  for (let y = vis.y0 + 30; y < vis.y1 - 20; y += 12) {
    for (let x = vis.x0 + 30; x < vis.x1 - 20; x += 12) {
      const c = a.cities.atScreen(x, y);
      if (!c || c.adcode !== String(adcode)) continue;
      const top = document.elementFromPoint(x, y);
      if (!top || top.id !== 'gl') continue;   // 被侧栏 / 图例 / 顶栏等面板遮住的位置不算空白
      if (lbls.some(b => x >= b[0] - 5 && x <= b[2] + 5 && y >= b[1] - 5 && y <= b[3] + 5)) continue;
      if (pins.some(p => p.vis && Math.hypot(p.x - x, p.y - y) < 32)) continue;
      return { x, y, city: c };
    }
  }
  return null;
}
// 页面内函数：地市边界屏幕包围盒（UI 可见区拟合核验）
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
  await sleep(400);

  // ---------- 1. 首屏懒加载 ----------
  const boot = await page.evaluate(() => {
    const a = window.__app, c = a.cities;
    return {
      meta: c.meta().length, urls: c.urls().length, loaded: c.loaded().length,
      scripts: document.querySelectorAll('script[src*="city_"]').length,
      overview: a.isOverview(), drawn: c.stats().drawn,
      metaHn: c.metaOf('henan'), metaTw: c.metaOf('taiwan')
    };
  });
  check('地市分片清单 33 省 + 元数据（河南 ≥15 市 / 台湾无）', boot.meta === 33 && boot.urls === 33 && boot.metaHn && boot.metaHn.count >= 15 && !boot.metaTw,
    `meta=${boot.meta} urls=${boot.urls} henan=${boot.metaHn && boot.metaHn.count} tw=${boot.metaTw}`);
  check('首屏不加载 city_*.js（懒加载）', boot.loaded === 0 && boot.scripts === 0 && boot.drawn === 0,
    `loaded=${boot.loaded} scripts=${boot.scripts} drawn=${boot.drawn}`);

  // ---------- 2. 河南视图：地市边界绘制 + 悬停 ----------
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  const hnN = await page.evaluate(() => window.__app.cities.ensure('henan'));
  await waitCities(page, hnN);
  const hn = await page.evaluate(() => {
    const a = window.__app, c = a.cities;
    const list = c.list('henan');
    const st = c.stats();
    const pts = list.reduce((s, x) => s + x.points, 0);
    return { total: list.length, pts, drawn: st.drawn, loaded: st.loaded, prov: st.prov,
      scripts: Array.from(document.querySelectorAll('script[src*="city_"]')).map(s => s.getAttribute('src')),
      metaPts: c.metaOf('henan').points,
      luoyang: list.find(x => x.name === '洛阳市'), zhengzhou: list.find(x => x.name === '郑州市') };
  });
  check('河南视图绘制全部地市边界（18 市）', hn.total >= 15 && hn.drawn === hn.total && hn.pts === hn.metaPts && hn.loaded,
    `total=${hn.total} drawn=${hn.drawn} pts=${hn.pts}/${hn.metaPts}`);
  check('仅懒加载当前省分片（1 个 city_henan.js）', hn.scripts.length === 1 && /city_henan\.js/.test(hn.scripts[0]), hn.scripts.join(','));
  check('洛阳 / 郑州地市视图预设存在（dist / 中心）', !!(hn.luoyang && hn.luoyang.view && hn.luoyang.view.dist > 100 && hn.zhengzhou && hn.zhengzhou.view),
    hn.luoyang ? `ly dist=${hn.luoyang.view.dist} zz dist=${hn.zhengzhou.view.dist}` : 'none');

  const blankLY = await page.evaluate(findBlank, hn.luoyang.adcode);
  check('河南视图找到洛阳市内空白点（非图钉 / 标签）', !!blankLY, blankLY ? `${Math.round(blankLY.x)},${Math.round(blankLY.y)}` : 'none');
  await page.mouse.move(blankLY.x, blankLY.y);
  await page.waitForFunction(ad => window.__app.cities.stats().hover === ad, String(hn.luoyang.adcode), { timeout: 8000 });
  await sleep(150);
  const hov = await page.evaluate(() => {
    const a = window.__app, st = a.cities.stats();
    return { hover: a.cities.hover(), statsHover: st.hover, boxes: st.boxes, cursor: document.getElementById('gl').style.cursor };
  });
  const hovBox = hov.boxes.find(b => b[4] === String(hn.luoyang.adcode));
  check('悬停洛阳：hoverCity=410300 + 绘制悬停记录 + 指针 pointer', hov.hover === String(hn.luoyang.adcode) && hov.statsHover === String(hn.luoyang.adcode) && hov.cursor === 'pointer',
    `hover=${hov.hover} stats=${hov.statsHover} cursor=${hov.cursor}`);
  check('悬停洛阳：显示地市名注记「洛阳」', !!hovBox && hovBox[5] === '洛阳', hovBox ? hovBox[5] : JSON.stringify(hov.boxes.slice(0, 3)));
  await page.screenshot({ path: path.join(OUT, '_n27_henan_hover.png') });
  await page.mouse.move(20, 500);
  await sleep(200);

  // ---------- 3. 点击景点标签 / 山 / 水标签不进入地市 ----------
  const spotLbl = await page.evaluate(() => {
    const a = window.__app;
    const els = Array.from(document.querySelectorAll('#labels .lbl'));
    for (const el of els) {
      if (el.style.display === 'none') continue;
      const cl = el.classList;
      if (cl.contains('peak') || cl.contains('watername') || cl.contains('edge') || cl.contains('peakname')) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 10 || r.height < 8) continue;
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      if (cx < 350 || cx > 1570 || cy < 70 || cy > 900) continue;
      const c = a.cities.atScreen(cx, cy);
      if (!c) continue;
      const top = document.elementFromPoint(cx, cy);
      if (!top || (top !== el && !el.contains(top))) continue;   // 被其它标签 / 面板遮住的不选
      return { text: (el.textContent || '').trim().slice(0, 16), cx, cy, city: c.adcode, cityName: c.name };
    }
    return null;
  });
  check('河南视图找到可见景点标签（且其下方为某地市）', !!spotLbl, spotLbl ? `「${spotLbl.text}」 @${Math.round(spotLbl.cx)},${Math.round(spotLbl.cy)} over ${spotLbl.cityName}` : 'none');
  if (spotLbl) {
    await page.mouse.click(spotLbl.cx, spotLbl.cy);
    await sleep(800);
    const after = await page.evaluate(() => {
      const a = window.__app;
      return { active: a.state.active, hasSpot: !!a.spots.find(s => s.id === a.state.active), city: a.cities.current(), view: a.currentView(), hash: location.hash };
    });
    check('点击景点标签 → 选中景点，不进入地市', after.active && after.hasSpot && !after.city && after.view === 'henan',
      `active=${after.active} city=${JSON.stringify(after.city)} view=${after.view} hash=${after.hash}`);
    await page.evaluate(() => {
      const a = window.__app;
      a.state.active = null;
      document.getElementById('detail').classList.add('hidden');
      a.applyView('henan', { instant: true });
    });
    await sleep(400);
  }

  // 3b 山 / 水标签（水系名 / 山名 / 海拔标签）
  let lblProv = '', isoLbl = null;
  for (const prov of ['henan', 'hubei', 'hunan', 'jiangsu']) {
    if (prov !== 'henan') {
      await page.evaluate(p => window.__app.applyView(p, { instant: true }), prov);
      const n2 = await page.evaluate(p => window.__app.cities.ensure(p), prov);
      if (n2) await waitCities(page, n2);
    }
    const r = await page.evaluate(() => {
      const els = Array.from(document.querySelectorAll('#labels .lbl.watername, #labels .lbl.peakname, #labels .lbl.peak, #labels .lbl.edge'));
      const a = window.__app;
      for (const el of els) {
        if (el.style.display === 'none') continue;
        const rc = el.getBoundingClientRect();
        if (rc.width < 8 || rc.height < 6) continue;
        const cx = rc.left + rc.width / 2, cy = rc.top + rc.height / 2;
        if (cx < 350 || cx > 1570 || cy < 70 || cy > 900) continue;
        const c = a.cities.atScreen(cx, cy);
        if (!c) continue;
        return { cls: el.className, text: (el.textContent || '').trim().slice(0, 16), cx, cy, city: c.adcode, cityName: c.name };
      }
      return null;
    });
    if (r) { isoLbl = r; lblProv = prov; break; }
  }
  check('找到可见山 / 水标签（用于验证不误跳地市）', !!isoLbl, isoLbl ? `${lblProv} ${isoLbl.cls}「${isoLbl.text}」 over ${isoLbl.cityName}` : 'none');
  if (isoLbl) {
    await page.mouse.click(isoLbl.cx, isoLbl.cy);
    await sleep(500);
    const after = await page.evaluate(() => {
      const a = window.__app;
      return { active: a.state.active, city: a.cities.current(), view: a.currentView() };
    });
    check('点击山 / 水标签 → 不进入地市', !after.city && after.view === lblProv,
      `city=${JSON.stringify(after.city)} view=${after.view} active=${after.active}`);
  }

  // ---------- 4. 点击地市空白 → 进入洛阳地市视图 ----------
  await page.evaluate(() => {
    const a = window.__app;
    a.state.active = null;
    document.getElementById('detail').classList.add('hidden');
    a.applyView('henan', { instant: true });
  });
  await page.evaluate(() => window.__app.cities.ensure('henan'));
  await waitCities(page, hnN);
  const blank2 = await page.evaluate(findBlank, hn.luoyang.adcode);
  check('河南视图定位洛阳市内空白点（进入前）', !!blank2, blank2 ? `${Math.round(blank2.x)},${Math.round(blank2.y)}` : 'none');
  const pre = await page.evaluate(() => ({ vis: window.__app.cities.visible().length, stat: document.getElementById('stat').textContent }));
  await page.mouse.click(blank2.x, blank2.y);
  await waitIdle(page);
  const ly = await page.evaluate(() => {
    const a = window.__app;
    const cv = a.cities.current();
    const cam = a.state.cam, cur = a.state.cur;
    const vis = a.cities.visible();
    const sh = window.__CITY.henan;
    const want = a.spots.filter(s => String(sh.spotCity[s.id] || '') === String(cv && cv.adcode)).map(s => s.id);
    const same = vis.length === want.length && want.every(id => vis.indexOf(id) >= 0);
    return { cv, cam: { lon: cam.lon, lat: cam.lat, dist: cam.dist, pitch: cam.pitch },
      cur: { lon: cur.lon, lat: cur.lat, dist: cur.dist },
      hash: location.hash, back: a.cities.backShown(), stat: document.getElementById('stat').textContent,
      visN: vis.length, wantN: want.length, same, tween: a.camTweening() };
  });
  const bd = await page.evaluate(cityBounds, ['henan', hn.luoyang.adcode]);
  check('点击洛阳空白 → 进入地市视图 henan-luoyang', !!ly.cv && ly.cv.code === 'henan-luoyang' && ly.cv.adcode === String(hn.luoyang.adcode),
    JSON.stringify(ly.cv && { code: ly.cv.code, name: ly.cv.name, disp: ly.cv.disp }));
  check('hash = #/region=henan/city=410300 且显示「← 返回全省」', ly.hash === '#/region=henan/city=410300' && ly.back, `hash=${ly.hash} back=${ly.back}`);
  check('相机 = 地市预设取景（全景适配，补间收敛）',
    !ly.tween && Math.abs(ly.cam.lon - hn.luoyang.view.lon) < 0.01 && Math.abs(ly.cam.lat - hn.luoyang.view.lat) < 0.01 &&
    Math.abs(ly.cam.dist - hn.luoyang.view.dist) < 0.6 && Math.abs(ly.cam.pitch - hn.luoyang.view.pitch) < 0.01 &&
    Math.abs(ly.cur.dist - ly.cam.dist) < 1,
    `cam=${JSON.stringify(ly.cam)} want=${JSON.stringify(hn.luoyang.view)}`);
  check('洛阳边界完整落在 UI 可见区 x[330,1584]×y[56,886] 且居中、尽量放大',
    bd && bd.x0 >= VIS.x0 - 2 && bd.x1 <= VIS.x1 + 2 && bd.y0 >= VIS.y0 - 2 && bd.y1 <= VIS.y1 + 2 &&
    Math.abs(bd.cx - VIS_CX) <= 26 && Math.abs(bd.cy - VIS_CY) <= 26 && bd.fillH >= 0.65,
    bd ? `bb=[${bd.x0.toFixed(0)},${bd.y0.toFixed(0)},${bd.x1.toFixed(0)},${bd.y1.toFixed(0)}] c=[${bd.cx.toFixed(0)},${bd.cy.toFixed(0)}] fillH=${bd.fillH.toFixed(2)} fillW=${bd.fillW.toFixed(2)}` : 'none');
  check('地市视图图钉 / 列表 / 统计按 spotCity 收窄（洛阳）', ly.same && ly.visN > 0 && ly.visN < pre.vis && /洛阳/.test(ly.stat),
    `vis=${ly.visN}/${ly.wantN} provVis=${pre.vis} stat=${ly.stat}`);
  await page.screenshot({ path: path.join(OUT, '_n27_luoyang.png') });

  // ---------- 5. 地市视图「全景」重取景 + 返回全省 + 切换其他地市 ----------
  await page.evaluate(() => { const a = window.__app; a.state.cam.dist *= 2.2; a.state.cur.dist = a.state.cam.dist; });
  await sleep(200);
  await page.click('#viewAll');
  await waitIdle(page);
  const pano = await page.evaluate(() => {
    const a = window.__app;
    const cv = a.cities.current();
    return { cv: cv && cv.code, cam: a.state.cam.dist, want: cv && cv.view.dist };
  });
  check('地市视图「全景」→ 重新完整显示该地市（仍在该地市）', pano.cv === 'henan-luoyang' && Math.abs(pano.cam - pano.want) < 0.6,
    `cv=${pano.cv} cam=${pano.cam} want=${pano.want}`);

  await page.click('#cityBack');
  await waitIdle(page);
  const back = await page.evaluate(() => {
    const a = window.__app;
    return { cv: a.cities.current(), view: a.currentView(), hash: location.hash, back: a.cities.backShown(),
      cam: a.state.cam.dist, want: a.views.find(v => v.code === 'henan').view.dist,
      vis: a.cities.visible().length, stat: document.getElementById('stat').textContent };
  });
  check('「← 返回全省」→ 回到河南省级视图（hash / 相机 / 统计 / 按钮复位）',
    !back.cv && back.view === 'henan' && back.hash === '#/region=henan' && !back.back &&
    Math.abs(back.cam - back.want) < 0.6 && back.vis === pre.vis && !/洛阳/.test(back.stat),
    `hash=${back.hash} cam=${back.cam}/${back.want} vis=${back.vis}/${pre.vis}`);

  const blankZZ = await page.evaluate(findBlank, hn.zhengzhou.adcode);
  check('河南视图定位郑州市内空白点', !!blankZZ, blankZZ ? `${Math.round(blankZZ.x)},${Math.round(blankZZ.y)}` : 'none');
  await page.mouse.click(blankZZ.x, blankZZ.y);
  await waitIdle(page);
  const zz = await page.evaluate(() => {
    const a = window.__app;
    const cv = a.cities.current();
    return { cv: cv && cv.code, hash: location.hash };
  });
  check('点击郑州空白 → 切换到郑州市地市视图', zz.cv === 'henan-zhengzhou' && /city=410100/.test(zz.hash), `${zz.cv} ${zz.hash}`);

  await page.click('#viewSH');
  await waitIdle(page);
  const all = await page.evaluate(() => {
    const a = window.__app;
    return { cv: a.cities.current(), ov: a.isOverview(), view: a.currentView(), hash: location.hash, back: a.cities.backShown(), drawn: a.cities.stats().drawn };
  });
  check('地市视图点「全国」→ 全国总览（地市高亮 / 边界清除）', !all.cv && all.ov && all.view === 'all' && !all.back && all.drawn === 0 && all.hash === '#/region=all',
    JSON.stringify(all));

  // ---------- 6. 北京辖区注记 / 台湾无地市数据 / 深链 ----------
  await page.evaluate(() => window.__app.applyView('beijing', { instant: true }));
  const bjN = await page.evaluate(() => window.__app.cities.ensure('beijing'));
  await waitCities(page, bjN);
  const bj = await page.evaluate(() => {
    const a = window.__app, c = a.cities, st = c.stats();
    const list = c.list('beijing');
    return { total: list.length, drawn: st.drawn, names: st.names, sample: st.boxes.slice(0, 4).map(b => b[5]),
      districts: list.filter(x => x.level === 'district').length };
  });
  check('北京视图绘制 16 区边界并补标辖区注记（地名层只标到市级）', bj.total === 16 && bj.drawn === 16 && bj.districts === 16 && bj.names >= 8,
    `total=${bj.total} drawn=${bj.drawn} names=${bj.names} sample=${bj.sample.join(' / ')}`);
  await page.screenshot({ path: path.join(OUT, '_n27_beijing.png') });

  await page.evaluate(() => window.__app.applyView('taiwan', { instant: true }));
  await sleep(700);
  const tw = await page.evaluate(() => {
    const a = window.__app, c = a.cities;
    return { total: c.total('taiwan'), drawn: c.stats().drawn, view: a.currentView(), meta: c.metaOf('taiwan') };
  });
  const twEnsure = await page.evaluate(() => window.__app.cities.ensure('taiwan'));
  check('台湾视图无地市数据：不绘制、不报错、ensure=0', tw.total === 0 && tw.drawn === 0 && !tw.meta && twEnsure === 0 && tw.view === 'taiwan',
    `total=${tw.total} drawn=${tw.drawn} ensure=${twEnsure}`);

  const page2 = await ctx.newPage();
  const err2 = [];
  page2.on('console', m => { if (m.type() === 'error') err2.push(m.text()); });
  page2.on('pageerror', e => err2.push('pageerror: ' + e.message));
  await page2.goto(FILE + '#/region=henan/city=410300', { waitUntil: 'load', timeout: 120000 });
  await page2.waitForFunction('window.__READY===true', { timeout: 180000 });
  await sleep(700);
  const deep = await page2.evaluate(() => {
    const a = window.__app;
    const cv = a.cities.current();
    return { cv: cv && { code: cv.code, adcode: cv.adcode, name: cv.name }, view: a.currentView(),
      hash: location.hash, cam: a.state.cam.dist, want: cv && cv.view && cv.view.dist,
      back: a.cities.backShown(), vis: a.cities.visible().length };
  });
  check('深链 #/region=henan/city=410300 直进洛阳地市全景', !!deep.cv && deep.cv.code === 'henan-luoyang' && deep.view === 'henan' &&
    /city=410300/.test(deep.hash) && Math.abs(deep.cam - deep.want) < 0.6 && deep.back && deep.vis > 0,
    JSON.stringify(deep));
  check('深链页面 console error = 0', err2.length === 0, err2.join(' | '));
  await page2.close();

  // ---------- 7. console error ----------
  check('console error = 0', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));
  check('首屏 __READY ≤ 20000ms', readyMs <= 20000, readyMs + 'ms');

  const fails = results.filter(r => !r.ok);
  console.log(`\n=== N27 PROBE: ${results.length - fails.length}/${results.length} PASS (ready ${readyMs}ms) ===`);
  if (fails.length) console.log('FAILED:\n' + fails.map(f => ' - ' + f.name + ' | ' + f.extra).join('\n'));
  await browser.close();
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR:', e); process.exit(2); });
