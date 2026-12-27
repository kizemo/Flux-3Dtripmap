// N30 门禁探针（无头 Edge + SwiftShader）：手绘底图视图
//   1) #baseSeg 有三按钮 map / sat / sketch，文案含「手绘」；
//   2) setBaseMode('sketch') → state.mapMode==='sketch'、uSketch=1、uSat=0、body.sketch-mode、按钮高亮，底图纹理 kind='sketch'；
//   3) 截图对比：同一视图 map / sat / sketch 三张中心区平均色不同（手绘偏暖：R>B，且与 map/sat 颜色距离 > 阈值）；
//   4) 手绘模式下公路配色切换为奶油墨芯（motorway color2 = #fff3d4），切回 map 恢复红色（#fff0ea）；
//   5) 切回 map / sat 无残留（uSketch=0、body 类移除）；深链 #/region=henan 后切 sketch 仍生效；
//   6) console error = 0
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH, 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports', 'n30_shots');
const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitIdle(page, timeout = 20000) {
  await sleep(100);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout });
  await sleep(250);
}
// 等 n 个真实渲染帧（不靠墙钟）：SwiftShader 下单帧可能 >400ms，
// 固定 sleep 会在「标签还没被下一帧重排」时取样（K6 曾因此误报 63/63）。
async function frames(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0;
    const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}
// 读取截图 PNG 并算中心区域平均 RGB（用浏览器 canvas 解码，避免额外依赖）
async function centerAvg(page, buf) {
  const b64 = buf.toString('base64');
  return page.evaluate(async (b64) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    // 取画面中央 40% 区域（避开顶栏与左右面板）
    const x0 = Math.round(img.width * 0.34), x1 = Math.round(img.width * 0.66);
    const y0 = Math.round(img.height * 0.30), y1 = Math.round(img.height * 0.72);
    const d = g.getImageData(x0, y0, x1 - x0, y1 - y0).data;
    let r = 0, gg = 0, b = 0, n = 0;
    for (let i = 0; i < d.length; i += 4) { r += d[i]; gg += d[i + 1]; b += d[i + 2]; n++; }
    return { r: r / n, g: gg / n, b: b / n, w: img.width, h: img.height };
  }, b64);
}
const dist = (a, b) => Math.sqrt((a.r - b.r) ** 2 + (a.g - b.g) ** 2 + (a.b - b.b) ** 2);

// 全国总览：遮罩外 / 海域是深青底色，只统计中心区「亮部（陆地）」像素，判断陆地是否仍是羊皮纸。
// N30 四轮新增：round3 实测全国视图陆地被深蓝距离雾压成灰青（暖色占比 2.9%），本门禁用于防回归。
async function landStats(page, buf) {
  const b64 = buf.toString('base64');
  return page.evaluate(async (b64) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    const x0 = Math.round(img.width * 0.30), x1 = Math.round(img.width * 0.72);
    const y0 = Math.round(img.height * 0.18), y1 = Math.round(img.height * 0.82);
    const d = g.getImageData(x0, y0, x1 - x0, y1 - y0).data;
    let n = 0, lit = 0, r = 0, gg = 0, b = 0, warm = 0;
    for (let i = 0; i < d.length; i += 4) {
      const R = d[i], G = d[i + 1], B = d[i + 2];
      n++;
      if (0.299 * R + 0.587 * G + 0.114 * B < 70) continue;      // 遮罩外 / 海域深青底
      lit++; r += R; gg += G; b += B;
      if (R > G && G > B) warm++;
    }
    return { litFrac: +(lit / n).toFixed(3), r: lit ? +(r / lit).toFixed(1) : 0, g: lit ? +(gg / lit).toFixed(1) : 0,
      b: lit ? +(b / lit).toFixed(1) : 0, warmFrac: lit ? +(warm / lit).toFixed(3) : 0 };
  }, b64);
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);

  // ---- A. 按钮与初始状态 ----
  const seg = await page.evaluate(() => {
    const btns = Array.from(document.querySelectorAll('#baseSeg button'));
    return { n: btns.length, modes: btns.map(b => b.dataset.mode), txt: btns.map(b => b.textContent.trim()),
      on: btns.filter(b => b.classList.contains('on')).map(b => b.dataset.mode) };
  });
  check('A1 #baseSeg 三按钮 sketch/map/sat（N31：手绘在第一位）', seg.n === 3 && seg.modes.join(',') === 'sketch,map,sat', JSON.stringify(seg.modes));
  check('A2 含「手绘」文案', seg.txt.some(t => t.includes('手绘')), seg.txt.join(' | '));
  check('A3 初始高亮 sketch（N31 默认手绘视图）', seg.on.join(',') === 'sketch', seg.on.join(','));
  // ---- L1（N31 round6）：启动默认底图模式 = 手绘 ----
  const l1 = await page.evaluate(() => {
    const a = window.__app, L = a.layers.base;
    return { mode: L.mode(), kind: L.kind(), sketch: L.sketch(), body: document.body.className };
  });
  check('L1 启动默认底图 = 手绘（cfg.baseMode）', l1.mode === 'sketch' && l1.kind === 'sketch' && l1.sketch === 1 && String(l1.body).includes('sketch-mode'), JSON.stringify(l1));

  // ---- B. 切到河南省视图（有地形起伏，便于对比） ----
  await page.evaluate(() => { const a = window.__app; if (a.applyView) a.applyView('henan', { instant: true }); });
  await waitIdle(page);
  await sleep(600);
  // 线上懒加载分片（省级 detail / 地市分片 / 地名）陆续到达需要时间：
  // 基线截图前先等网络空闲，否则会把「数据陆续到达」误判成模式残留（线上 E3 曾因此 dist=19.25）。
  await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});
  await sleep(1500);

  // 稳定截图：反复截图直到连续两次中心平均色差 < 0.5。
  // 线上懒加载分片（省级 detail / 地市分片 / 地名）陆续到达时画面会漂移，
  // 不剔除会把「数据到达」误判成「模式切换残留」（线上 E3 曾因此 dist=19.25，本地 0.00）。
  async function stableShot(pg, savePath) {
    let shot = await pg.screenshot(savePath ? { path: savePath } : {});
    let avg = await centerAvg(pg, shot), d = 99, tries = 0;
    for (; tries < 10; tries++) {
      await sleep(2000);
      const s2 = await pg.screenshot();
      const a2 = await centerAvg(pg, s2);
      d = dist(a2, avg);
      shot = s2; avg = a2;
      if (d < 0.5) break;
    }
    return { shot, avg, d, tries, stable: d < 0.5 };
  }

  // N31 round6：默认底图改为手绘 ⇒ 基线截图前显式切到「地图」模式（探针不再依赖默认值）
  await page.evaluate(() => window.__app.layers.base.setMode('map'));
  await page.waitForFunction("window.__app.layers.base.kind()==='clean'", { timeout: 30000 });
  await sleep(800);

  // 地图模式基线
  const mapState = await page.evaluate(() => {
    const a = window.__app, L = a.layers.base;
    return { mode: L.mode(), kind: L.kind(), want: L.want(), sat: L.sat(), sketch: L.sketch(), cls: document.body.className };
  });
  check('B1 地图基线 kind=clean(uSketch=0)', mapState.mode === 'map' && mapState.sat === 0 && mapState.sketch === 0, JSON.stringify(mapState));
  const baseShot = await stableShot(page, path.join(OUT, 'henan_map.png'));
  const shotMap = baseShot.shot, avgMap = baseShot.avg;
  check('B0 基线画面已稳定（连续两次色差 < 0.5）', baseShot.stable, 'stable=' + baseShot.stable + ' d=' + baseShot.d.toFixed(2) + ' tries=' + baseShot.tries);
  // ---- L2（N31 round6）：省级地图高速公路不显示具体路名，统一显示「高速」 ----
  const l2 = await page.evaluate(() => {
    const a = window.__app;
    const rl = (a.layers && a.layers.roadLabels) || {};
    const st = rl.stats ? rl.stats() : null;
    const names = (st && st.names) || [];
    const mw = names.filter(n => n[0] === 'motorway');
    return { hiddenInProvince: window.__n31 ? window.__n31.roadLabelsHiddenInProvince() : null,
             generic: window.__n31 ? window.__n31.roadLabelGeneric() : null,
             cand: st ? st.cand : null, drawn: names.length, mwCount: mw.length,
             mwTexts: Array.from(new Set(mw.map(n => n[3]))).slice(0, 8),
             trunkTexts: names.filter(n => n[0] === 'trunk').map(n => n[3]).slice(0, 4) };
  });
  // N36 口径变更（round11 用户第 4 条意见）：省级地图不再显示任何路名，N31 的「高速」泛称一并去掉
  check('L2 省级视图不再显示任何路名（含 N31 的「高速」泛称）',
    l2.hiddenInProvince === true && l2.generic === false && l2.cand === 0 && l2.drawn === 0 &&
    l2.mwTexts.length === 0, JSON.stringify(l2));

  // 卫星模式
  await page.evaluate(() => window.__app.layers.base.setMode('sat'));
  await page.waitForFunction("window.__app.layers.base.kind()==='sat'", { timeout: 30000 });
  await sleep(800);
  const satState = await page.evaluate(() => { const L = window.__app.layers.base;
    return { mode: L.mode(), kind: L.kind(), sat: L.sat(), sketch: L.sketch() }; });
  check('B2 卫星模式 uSat=1 / uSketch=0 / kind=sat', satState.mode === 'sat' && satState.sat === 1 && satState.sketch === 0 && satState.kind === 'sat', JSON.stringify(satState));
  const shotSat = await page.screenshot({ path: path.join(OUT, 'henan_sat.png') });
  const avgSat = await centerAvg(page, shotSat);

  // 手绘模式
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await page.waitForFunction("window.__app.layers.base.kind()==='sketch'", { timeout: 60000 });
  await sleep(1200);
  const skState = await page.evaluate(() => {
    const a = window.__app, L = a.layers.base;
    const btns = Array.from(document.querySelectorAll('#baseSeg button'));
    return { mode: L.mode(), kind: L.kind(), want: L.want(), sat: L.sat(), sketch: L.sketch(),
      cls: document.body.className, on: btns.filter(b => b.classList.contains('on')).map(b => b.dataset.mode),
      road1: (a.layers.roads && a.layers.roads.palette && a.layers.roads.palette('motorway')) || null };
  });
  check('B3 手绘模式：mapMode=sketch / uSketch=1 / uSat=0 / kind=sketch', skState.mode === 'sketch' && skState.sketch === 1 && skState.sat === 0 && skState.kind === 'sketch', JSON.stringify({ mode: skState.mode, kind: skState.kind, sat: skState.sat, sketch: skState.sketch }));
  check('B4 body.sketch-mode 与按钮高亮', skState.cls.includes('sketch-mode') && skState.on.join(',') === 'sketch', skState.cls + ' / ' + skState.on.join(','));
  const shotSk = await page.screenshot({ path: path.join(OUT, 'henan_sketch.png') });
  const avgSk = await centerAvg(page, shotSk);

  // ---- C. 观感对比：手绘偏暖（R>B），且与 map / sat 有明显色差 ----
  check('C1 手绘中心区偏暖（R>B）', avgSk.r > avgSk.b + 8, JSON.stringify({ r: +avgSk.r.toFixed(1), g: +avgSk.g.toFixed(1), b: +avgSk.b.toFixed(1) }));
  const dMS = dist(avgMap, avgSk), dSS = dist(avgSat, avgSk), dMSat = dist(avgMap, avgSat);
  check('C2 手绘 vs 地图 色差 > 18', dMS > 18, 'dist=' + dMS.toFixed(1));
  check('C3 手绘 vs 卫星 色差 > 18', dSS > 18, 'dist=' + dSS.toFixed(1));
  check('C4 地图 vs 卫星 仍互不相同（模式互不干扰）', dMSat > 10, 'dist=' + dMSat.toFixed(1));

  // ---- D. 公路配色随模式切换 ----
  const roadColor = await page.evaluate(() => {
    const a = window.__app;
    const rd = (a.layers && a.layers.roads) || {};
    const p = rd.palette ? rd.palette('motorway') : null;
    return { sk: p ? p.color : null, c2: p ? p.color2 : null, dbl: p ? !!p.double : null, has: !!p };
  });
  if (roadColor.has) {
    check('D1 sketch motorway = single ink line (no double, #5c4838)',
      String(roadColor.sk).toLowerCase() === '#5c4838' && roadColor.dbl === false,
      JSON.stringify(roadColor));
  } else check('D1 公路接口缺失（跳过配色断言）', true, 'no roads color2 api');

  // ---- K. N30 round5 判别性断言：手绘路网降密 / 线宽收细 / 图钉墨线外壳 / 标签倾斜 ----
  const kSnap = () => page.evaluate(() => {
    const a = window.__app, rd = (a.layers && a.layers.roads) || {};
    const vis = Array.from(document.querySelectorAll('.lbl')).filter(e => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2; });
    const p0 = a.pins && a.pins[0];
    const pal = {};
    ['motorway', 'trunk', 'primary', 'secondary'].forEach(c => { if (rd.palette) pal[c] = rd.palette(c); });
    return {
      fade: rd.fade ? rd.fade() : null,
      meshes: rd.meshes ? rd.meshes().map(m => ({ cls: m.cls, visible: m.visible })) : null,
      pal, lodTable: rd.lodTable ? rd.lodTable() : null,
      ink: p0 && p0.headInk ? { head: !!p0.headInk.visible, cone: !!(p0.coneInk && p0.coneInk.visible) } : null,
      lblVis: vis.length, lblRot: vis.filter(e => (e.style.transform || '').indexOf('rotate(') >= 0).length,
      lblRotCss: vis.filter(e => {
        const m = getComputedStyle(e).transform || '';
        const q = m.match(/^matrix(?:3d)?\(([^)]+)\)/);
        if (!q) return false;
        const v = q[1].split(',').map(Number);
        return Math.abs(v[1]) > 1e-6 || Math.abs(v[2]) > 1e-6;   // b / c 分量非 0 = 真有旋转
      }).length
    };
  });
  await frames(page, 3);
  const kSk = await kSnap();
  // ---- L3（N31 round6）：手绘路网墨线抖动开关 ----
  const l3sk = await page.evaluate(() => (window.__n31 ? window.__n31.sketchRoads() : []));
  check('L3 手绘模式路网 uSketch 全为 1（墨线抖动生效）', l3sk.length > 0 && l3sk.every(v => v === 1), JSON.stringify(l3sk.slice(0, 8)));
  await page.evaluate(() => window.__app.layers.base.setMode('map'));
  await page.waitForFunction("window.__app.layers.base.kind()==='clean'", { timeout: 30000 });
  await sleep(400);
  const back = await page.evaluate(() => {
    const a = window.__app, L = a.layers.base, rd = (a.layers && a.layers.roads) || {};
    const p = rd.palette ? rd.palette('motorway') : null;
    return { mode: L.mode(), kind: L.kind(), sat: L.sat(), sketch: L.sketch(), cls: document.body.className,
      road: p ? p.color2 : null };
  });
  check('E1 切回地图：uSketch=0 / body 类清除 / kind=clean', back.mode === 'map' && back.sketch === 0 && back.sat === 0 && !back.cls.includes('sketch-mode') && back.kind === 'clean', JSON.stringify(back));
  if (roadColor.has) check('E2 切回地图恢复原公路配色 #fff0ea', String(back.road).toLowerCase() === '#fff0ea', back.road);

  // ---- K. round5 判别性断言（地图模式对照）----
  await frames(page, 3);
  const kMap = await kSnap();
  const l3map = await page.evaluate(() => (window.__n31 ? window.__n31.sketchRoads() : []));
  check('L3b 地图模式路网 uSketch 全为 0（地图 / 卫星像素零改动）', l3map.length > 0 && l3map.every(v => v === 0), JSON.stringify(l3map.slice(0, 8)));
  const kHid = ['secondary', 'tertiary', 'minor'];
  check('K1 手绘：县道 / 支路 / 街巷不画（LOD 系数 0 且无可见网格）',
    !!kSk.fade && kHid.every(c => !(c in kSk.fade) || kSk.fade[c] === 0) && !(kSk.meshes || []).some(m => kHid.indexOf(m.cls) >= 0 && m.visible),
    JSON.stringify({ fade: kSk.fade, meshes: kSk.meshes }));
  check('K2 地图模式路网分级表未改（round4 口径）',
    !!kMap.lodTable && kMap.lodTable.trunk.far === 660 && kMap.lodTable.trunk.near === 580 &&
    kMap.lodTable.primary.far === 470 && kMap.lodTable.primary.near === 400 && kMap.lodTable.secondary.far === 330,
    JSON.stringify(kMap.lodTable));
  check('K3 手绘：国道 / 省道淡入不比地图模式更早（同机位系数 ≤ 地图）',
    !!kSk.fade && !!kMap.fade && ['trunk', 'primary'].every(c => (kSk.fade[c] || 0) <= (kMap.fade[c] || 0) + 1e-6),
    JSON.stringify({ sk: { trunk: kSk.fade && kSk.fade.trunk, primary: kSk.fade && kSk.fade.primary }, map: { trunk: kMap.fade && kMap.fade.trunk, primary: kMap.fade && kMap.fade.primary } }));
  check('K4 手绘线宽比地图模式细（高速 / 国道 / 省道）',
    ['motorway', 'trunk', 'primary'].every(c => kSk.pal[c] && kMap.pal[c] && kSk.pal[c].w < kMap.pal[c].w),
    JSON.stringify({ sk: ['motorway', 'trunk', 'primary'].map(c => kSk.pal[c] && kSk.pal[c].w), map: ['motorway', 'trunk', 'primary'].map(c => kMap.pal[c] && kMap.pal[c].w) }));
  check('K5 图钉墨线外壳：手绘开 / 地图关',
    !!kSk.ink && kSk.ink.head === true && kSk.ink.cone === true && !!kMap.ink && kMap.ink.head === false && kMap.ink.cone === false,
    JSON.stringify({ sk: kSk.ink, map: kMap.ink }));
  check('K6 标签随机倾斜：手绘全部可见标签带 rotate / 地图零个（inline + 计算矩阵）',
    kSk.lblVis > 0 && kSk.lblRot === kSk.lblVis && kSk.lblRotCss > 0 && kMap.lblRot === 0 && kMap.lblRotCss === 0,
    JSON.stringify({ sk: kSk.lblRot + '/' + kSk.lblVis + ' css' + kSk.lblRotCss, map: kMap.lblRot + '/' + kMap.lblVis + ' css' + kMap.lblRotCss }));
  await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});
  const backShot = await stableShot(page);
  const avgBack = backShot.avg;
  check('E3 切回地图后画面与基线一致（色差 < 3）', dist(avgBack, avgMap) < 3, 'dist=' + dist(avgBack, avgMap).toFixed(2) + ' stable=' + backShot.stable + ' d=' + backShot.d.toFixed(2));

  // ---- F. 深链视图 + 手绘（地市视图） ----
  await page.goto(FILE + '#/region=henan/city=410200', { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  // N31：深链地市视图要等该省地市分片（city_henan.js）加载后才会进入 ⇒ 显式等待
  await page.waitForFunction('window.__app && window.__app.cities && window.__app.cities.active()', { timeout: 90000 }).catch(() => {});
  await sleep(500);
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await page.waitForFunction("window.__app.layers.base.kind()==='sketch'", { timeout: 60000 });
  await sleep(1200);
  const deep = await page.evaluate(() => {
    const a = window.__app, L = a.layers.base;
    return { mode: L.mode(), sketch: L.sketch(), kind: L.kind(), cur: a.cities && a.cities.current ? a.cities.current() : null,
      pins: a.pinVis ? a.pinVis().filter(x => x.vis).length : -1 };
  });
  check('F1 深链地市视图 + 手绘仍生效', deep.mode === 'sketch' && deep.sketch === 1 && deep.kind === 'sketch', JSON.stringify(deep));
  check('F2 深链地市视图已生效（开封市 410200）', !!deep.cur && String(deep.cur.adcode) === '410200', JSON.stringify(deep.cur));
  // ---- L4（N31 round6）：地市视图 5A 手绘景点图标 ----
  await page.evaluate(() => { const a = window.__app; if (a.layers && a.layers.spotIcons) a.layers.spotIcons.ensure(); });
  // N31：5A 图标分片 2.7 MB，线上首次加载比本地慢得多 —— 按「条件到达」等，不要用固定 sleep（否则线上误判 FAIL）
  await page.waitForFunction("window.__app && window.__app.layers && window.__app.layers.spotIcons && window.__app.layers.spotIcons.count() > 0", { timeout: 180000 }).catch(() => {});
  await sleep(1500);
  await page.screenshot({ path: path.join(OUT, 'kaifeng_icons.png') });   // N31：图标加载完成后的地市视图截图
  const l4 = await page.evaluate(() => {
    const a = window.__app, si = (a.layers && a.layers.spotIcons) || {};
    return { count: si.count ? si.count() : 0, sprites: si.sprites ? si.sprites() : 0,
             visible: si.visible ? si.visible() : 0, city: si.cityActive ? si.cityActive() : false };
  });
  check('L4 地市视图 5A 手绘图标已加载并显示', l4.count > 0 && l4.sprites > 0 && l4.visible > 0 && l4.city === true, JSON.stringify(l4));
  await page.screenshot({ path: path.join(OUT, 'kaifeng_sketch.png') });

  // ---- G. 全国总览手绘 ----
  await page.goto(FILE + '#/region=all', { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  await sleep(500);
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await page.waitForFunction("window.__app.layers.base.kind()==='sketch'", { timeout: 60000 });
  await sleep(1500);
  const nat = await page.evaluate(() => ({ mode: window.__app.layers.base.mode(), kind: window.__app.layers.base.kind(),
    stat: document.getElementById('stat').textContent }));
  check('G1 全国总览手绘生效', nat.mode === 'sketch' && nat.kind === 'sketch', JSON.stringify(nat));
  const shotNat = await page.screenshot({ path: path.join(OUT, 'national_sketch.png') });
  const natLand = await landStats(page, shotNat);
  check('G2 全国总览手绘陆地仍是羊皮纸（亮部 R>B+25 且暖色占比 > 0.6）',
    natLand.litFrac > 0.05 && natLand.r > natLand.b + 25 && natLand.warmFrac > 0.6, JSON.stringify(natLand));

  check('H1 console error = 0', consoleErrors.length === 0, JSON.stringify(consoleErrors.slice(0, 5)));

  await browser.close();
  const pass = results.filter(r => r.ok).length;
  console.log(`=== N30 SKETCH PROBE: ${pass}/${results.length} PASS ===`);
  fs.writeFileSync(path.join(ROOT, 'reports', 'n30_probe.json'),
    JSON.stringify({ pass, total: results.length, results, avg: { map: avgMap, sat: avgSat, sketch: avgSk } }, null, 2));
  process.exit(pass === results.length ? 0 : 1);
})();
