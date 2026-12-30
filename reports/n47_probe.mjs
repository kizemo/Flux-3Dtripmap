// N47 门禁探针（无头 Edge + SwiftShader + 可编程 geolocation stub）
//   计划：docs/plan-geolocation-2026-12-27.md（M1~M7）
//   判据：
//     A 组 成功定位（郑州 113.6254/34.7466 acc 85）：
//       A1 打开页面自动请求权限并定位成功（calls=1、高精度选项、src=gps）+ 按钮/开关/提示文案
//       A2 点击定位重新定位 → ok、坐标一致、getCurrentPosition 选项（HIGH_ACCURACY/timeout/maxAge）、累计 2 次、无 watchPosition
//       A3 定位不改变视图：cam/cur 的 lon/lat/dist/pitch/bearing 全不动、无镜头补间；不切省/市视图、overview 不变
//       A4 标记屏幕位置与 projectGeo 换算一致（< 2.5 px）、可见且未越界、opacity=1
//       A5 acc ≤ 300 → 精度圈显示（虚线 dashed）、半径合理（≈ acc 换算像素）
//       A6 toast 文案含「已定位」+「精度约 85 米」
//       A7 标记可点击再飞（移开镜头后点标记 → 回到定位点）
//       A8 越界：镜头移到远处 → 标记压暗 opacity≈0.38 + 提示条 + 不自动改视图
//     B 组 拒绝 + 手动选点 + 图层开关（stub code=1）：
//       B1 打开页面自动请求即被拒绝（calls=1、不触发网络回退）、无标记、按钮切「手动选点」、toast 含「拒绝」
//       B2 点按钮进入选点模式：body.geo-picking + canvas cursor=crosshair + 提示条
//       B3 Esc 取消选点：picking=false、无 geo-picking、toast 清空
//       B4 再次进入选点并点击地图：status=ok、manual=true、acc=null、标记落在点击点（往返 < 2.5 px）、镜头不变、toast 不含精度
//       B5 图层开关关闭：标记隐藏；geoBtn 点击与 geo.locate() 均不再发起请求；重新勾上标记恢复
//     C 组 超时 / 不可用（stub code=3 / code=2）：
//       C1 timeout 文案 + 按钮「手动选点」+ 无标记；高精度超时后自动回退网络定位（低精度选项），两次均超时
//       C2 unavailable 文案 + 按钮「手动选点」（两阶段 × 两次 = 4 次调用）
//     H 组 高精度超时 → 网络定位回退成功（enableHighAccuracy:false、src=net、toast 含「网络定位」）
//     D 组 浏览器不支持（navigator.geolocation = undefined）：
//       D1 初始即 unavailable + 文案含「不支持」+ 按钮「手动选点」+ probe()=false；点击按钮可进入手动选点并落点
//     E 组 精度 > 300 m / 配色 / reducedMotion / 隐私 / 文案：
//       E1 acc=520 → 不画精度圈（has-ring=false）；toast 仍显示「精度约 520 米」
//       E2 sketch 模式：墨点 rgb(58,36,18) + 纸晕 rgba(250,240,214,0.92)
//       E3 map / sat 模式：强调色 rgb(244,162,97) + 白边；map 公路配色 #ff4b3e 不变
//       E4 prefers-reduced-motion → 飞行瞬移（camTween 立即结束、镜头到位）
//       E5 隐私：console / localStorage / sessionStorage / hash / 网络请求均无坐标字样
//       E6 合规文案：#mapNote / #aboutGeo 关键词；按钮内联 SVG 无 emoji
//     F 组 回滚开关（__CFG.geoEnabled=false）：
//       F1 geo.enabled()=false、按钮与图层行隐藏、不发起请求
//     I 组 定位权限指引弹窗（N47 round27）：
//       I1 拒绝后提示条可点（act 类 + pointer-events:auto），指引弹窗不自动弹出
//       I2 指引内容命中 file:// 现状 + 本地服务办法（serve_local.cmd / 127.0.0.1:8765）+ 权限状态行 + 无 emoji
//       I3~I6 弹窗按钮：手动选点（关弹窗 + 进选点）/ Esc 取消 / 复制设置网址 / 关闭
//       I7~I8 关闭自动申请后，用户点击「定位」被拒 ⇒ 指引弹窗自动弹出
//     G 组 桌面版非安全上下文（http://tripmap.local/ 经 route 提供 dist/cn）：
//       G1 contextOk=false、启动即 unavailable + 文案含「桌面版不提供设备定位」、按钮「手动选点」、零请求
//       G2 手动选点走通（calls 仍 0）
//     Z 组 所有页面：无 pageerror、无 console error
// 用法：node reports/n47_probe.mjs
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const CN_HTML = path.join(ROOT, 'dist', 'cn', 'index.html');
const CAND = process.env.TARGET_URL || pathToFileURL(CN_HTML).href;
const OUT = path.join(ROOT, 'reports', '_n47');
fs.mkdirSync(OUT, { recursive: true });

let PASS = 0, FAIL = 0;
const rows = [];
function chk(id, ok, msg) {
  rows.push({ id, ok: !!ok, msg: String(msg) });
  if (ok) PASS++; else FAIL++;
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const LON = 113.6254, LAT = 34.7466;
const COORD_RE = /113\.6|34\.7|116\.39|39\.90/;
const EMOJI_RE = /[\p{Extended_Pictographic}\u{23ED}\u{23F8}\u{25B6}\u{25C0}\u{2912}\u{2913}]/u;

/* ---- navigator.geolocation 可编程 stub ---- */
function geoStubScript(init) {
  return `(() => {
    const st = Object.assign({ mode: 'ok', lon: ${LON}, lat: ${LAT}, acc: 85, calls: 0, watch: 0, lastOpts: null }, ${JSON.stringify(init || {})});
    window.__geoTest = st;
    const geo = {
      getCurrentPosition(ok, err, opts) {
        st.calls++;
        st.lastOpts = opts ? { enableHighAccuracy: !!opts.enableHighAccuracy, timeout: opts.timeout, maximumAge: opts.maximumAge } : null;
        (st.optsLog || (st.optsLog = [])).push(st.lastOpts);
        const m = (Array.isArray(st.modes) && st.modes.length) ? st.modes[Math.min(st.calls - 1, st.modes.length - 1)] : st.mode;
        setTimeout(() => {
          if (m === 'ok') ok({ coords: { longitude: st.lon, latitude: st.lat, accuracy: st.acc }, timestamp: Date.now() });
          else if (m === 'denied') err({ code: 1, message: 'denied' });
          else if (m === 'unavailable') err({ code: 2, message: 'unavailable' });
          else if (m === 'timeout') err({ code: 3, message: 'timeout' });
        }, 60);
      },
      watchPosition() { st.watch++; return 1; },
      clearWatch() {}
    };
    try { Object.defineProperty(navigator, 'geolocation', { configurable: true, get() { return geo; } }); } catch (e) {}
  })();`;
}
/* ---- __CFG 回滚注入（build.py 写入 window.__CFG 时合并 geoEnabled:false） ---- */
const CFG_ROLLBACK = `(() => {
  let v;
  Object.defineProperty(window, '__CFG', { configurable: true,
    get() { return v; },
    set(x) { v = Object.assign({}, x, { geoEnabled: false }); } });
})();`;
/* ---- 关闭自动申请（用于验证「用户点击后」才弹指引） ---- */
const CFG_NOAUTO = `(() => {
  let v;
  Object.defineProperty(window, '__CFG', { configurable: true,
    get() { return v; },
    set(x) { v = Object.assign({}, x, { geoAuto: false }); } });
})();`;
/* ---- 不支持定位 ---- */
const NO_GEO = `(() => { try { Object.defineProperty(navigator, 'geolocation', { configurable: true, get() { return undefined; } }); } catch (e) {} })();`;

async function frameWait(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0; const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}
async function waitIdle(page, timeout = 90000) {
  await sleep(120);
  await page.waitForFunction('window.__app.camTweening() === false && window.__app.maskTweening() === false', { timeout, polling: 100 }).catch(() => {});
  await sleep(500);
}
const G = page => page.evaluate(() => window.__app.geo.state());
const MK = page => page.evaluate(() => window.__app.geo.mark());
const T = page => page.evaluate(() => window.__geoTest || null);
async function waitStatus(page, s, timeout = 8000) {
  await page.waitForFunction(x => window.__app.geo.state().status === x, s, { timeout, polling: 100 }).catch(() => {});
}
/* 在视图内找一个元素命中 canvas#gl 的点击点 */
async function canvasPoint(page) {
  return await page.evaluate(() => {
    const W = innerWidth, H = innerHeight;
    const cands = [[0.5, 0.5], [0.45, 0.5], [0.55, 0.5], [0.5, 0.55], [0.42, 0.45], [0.58, 0.45], [0.4, 0.55]];
    for (const [fx, fy] of cands) {
      const x = Math.round(W * fx), y = Math.round(H * fy);
      const el = document.elementFromPoint(x, y);
      if (el && el.id === 'gl') return { x, y };
    }
    return null;
  });
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const allErrs = [];
  async function newPage(tag, initScripts, url) {
    const page = await ctx.newPage();
    const rec = { tag, console: [], reqs: [], pageErrors: [], consoleErrors: [] };
    page.on('pageerror', e => { rec.pageErrors.push(String(e.message)); });
    page.on('console', m => { rec.console.push(m.text()); if (m.type() === 'error') rec.consoleErrors.push(m.text()); });
    page.on('request', r => rec.reqs.push(r.url()));
    for (const s of initScripts) await page.addInitScript(s);
    await page.goto(url || CAND, { waitUntil: 'load', timeout: 120000 });
    await page.waitForFunction('window.__READY === true', { timeout: 120000 }).catch(() => {});
    await frameWait(page, 5);
    return { page, rec };
  }

  /* ===================== A 组：成功定位 ===================== */
  const { page: A, rec: recA } = await newPage('A', [geoStubScript()]);
  {
    await waitStatus(A, 'ok');
    await frameWait(A, 6);
    const st0 = await G(A), mk0 = await MK(A), t0 = await T(A);
    chk('A1a', st0.status === 'ok' && st0.enabled === true && st0.on === true && t0.calls === 1 && t0.watch === 0 &&
      Math.abs(st0.lon - LON) < 1e-4 && Math.abs(st0.lat - LAT) < 1e-4 && st0.acc === 85 && st0.manual === false && st0.src === 'gps' &&
      t0.lastOpts && t0.lastOpts.enableHighAccuracy === true && t0.lastOpts.timeout === 10000 && t0.lastOpts.maximumAge === 30000,
      `auto status=${st0.status} enabled=${st0.enabled} on=${st0.on} calls=${t0.calls} watch=${t0.watch} lon=${st0.lon} lat=${st0.lat} acc=${st0.acc} src=${st0.src} opts=${JSON.stringify(t0.lastOpts)}`);
    chk('A1b', mk0 && mk0.btnShown === true && mk0.btnText === '定位' &&
      /仅在本机/.test(mk0.btnTitle) && !EMOJI_RE.test(mk0.btnText),
      `btnShown=${mk0 && mk0.btnShown} btnText=${mk0 && mk0.btnText} markShown=${mk0 && mk0.shown} title=${mk0 && mk0.btnTitle}`);
    const pre = await A.evaluate(() => {
      const b = document.getElementById('geoBtn'), cb = document.getElementById('lyGeo'), row = document.getElementById('lyGeoRow');
      return { ico: !!(b && b.querySelector('svg.ico')), tab: b ? b.tabIndex : -99, aria: b ? b.getAttribute('aria-label') : '',
        cb: !!cb && cb.checked === true, row: !!row && row.classList.contains('ly-row'),
        focusRule: !!Array.from(document.styleSheets).some(ss => { try { return Array.from(ss.cssRules).some(r => /:focus-visible/.test(r.selectorText || '') && /--focus|f4a261/i.test(r.cssText)); } catch (e) { return false; } }) };
    });
    chk('A1c', pre.ico && pre.tab === 0 && !!pre.aria && pre.cb && pre.row && pre.focusRule,
      `svgIco=${pre.ico} tabIndex=${pre.tab} aria=${pre.aria} lyGeoChecked=${pre.cb} lyRow=${pre.row} focusRule=${pre.focusRule}`);
  }
  const before = await A.evaluate(() => { const a = window.__app; return {
    lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist, pitch: a.state.cam.pitch, bearing: a.state.cam.bearing,
    cv: a.currentView(), ov: a.isOverview(), locked: a.view.locked() }; });
  await A.click('#geoBtn');
  await A.waitForFunction(() => window.__geoTest && window.__geoTest.calls >= 2, { timeout: 8000, polling: 100 }).catch(() => {});
  await waitStatus(A, 'ok');
  const st1 = await G(A);
  const t1 = await T(A);
  chk('A2', st1.status === 'ok' && Math.abs(st1.lon - LON) < 1e-4 && Math.abs(st1.lat - LAT) < 1e-4 && st1.acc === 85 && st1.manual === false &&
    t1.calls === 2 && t1.watch === 0 && t1.lastOpts && t1.lastOpts.enableHighAccuracy === true && t1.lastOpts.timeout === 10000 && t1.lastOpts.maximumAge === 30000,
    `status=${st1.status} lon=${st1.lon} lat=${st1.lat} acc=${st1.acc} manual=${st1.manual} calls=${t1.calls} watch=${t1.watch} opts=${JSON.stringify(t1.lastOpts)}`);
  const tweeningRightAfter = await A.evaluate(() => window.__app.camTweening()).catch(() => null);
  await waitIdle(A);
  const after = await A.evaluate(() => { const a = window.__app; return {
    clon: a.state.cur.lon, clat: a.state.cur.lat, tlon: a.state.cam.lon, tlat: a.state.cam.lat, dist: a.state.cam.dist, cdist: a.state.cur.dist,
    pitch: a.state.cam.pitch, cpit: a.state.cur.pitch, bearing: a.state.cam.bearing, cbear: a.state.cur.bearing,
    cv: a.currentView(), ov: a.isOverview(), locked: a.view.locked(), flyDist: a.geo.flyDist() }; });
  // N47 round29：定位成功不得改变视图 —— 相机 lon/lat/dist 完全不动，也不挂镜头补间
  chk('A3a', Math.abs(after.tlon - before.lon) < 1e-9 && Math.abs(after.tlat - before.lat) < 1e-9 &&
    Math.abs(after.clon - before.lon) < 1e-6 && Math.abs(after.clat - before.lat) < 1e-6 &&
    Math.abs(after.dist - before.dist) < 1e-6 && Math.abs(after.cdist - before.dist) < 1e-3 &&
    tweeningRightAfter === false,
    `cam ${before.lon},${before.lat}@${before.dist} -> ${after.tlon},${after.tlat}@${after.dist} cur=${after.clon?.toFixed(5)},${after.clat?.toFixed(5)} cdist=${after.cdist?.toFixed(3)} tweeningAfterClick=${tweeningRightAfter} flyDist=${after.flyDist}`);
  chk('A3b', after.cv === before.cv && after.ov === before.ov && Math.abs(after.pitch - before.pitch) < 1e-9 && Math.abs(after.bearing - before.bearing) < 1e-9 && after.locked === before.locked,
    `view ${before.cv}->${after.cv} ov ${before.ov}->${after.ov} pitch ${before.pitch}->${after.pitch} bearing ${before.bearing}->${after.bearing} locked ${before.locked}->${after.locked}`);
  {
    const mk = await MK(A);
    const pg = await A.evaluate(([lo, la]) => window.__app.projectGeo(lo, la), [LON, LAT]);
    const dx = Math.abs(mk.x - pg.x), dy = Math.abs(mk.y - pg.y);
    const cx = Math.abs(mk.x - 800), cy = Math.abs(mk.y - 475);
    chk('A4', mk.shown === true && mk.out === false && mk.opacity === '1' && dx < 2.5 && dy < 2.5 && /当前位置/.test(mk.labelText),
      `shown=${mk.shown} out=${mk.out} opacity=${mk.opacity} mark=${mk.x?.toFixed(1)},${mk.y?.toFixed(1)} proj=${pg.x.toFixed(1)},${pg.y.toFixed(1)} d=${dx.toFixed(2)},${dy.toFixed(2)} centerD=${cx.toFixed(1)},${cy.toFixed(1)} label=${mk.labelText}`);
    const ppk = 950 / (2 * after.dist * Math.tan(22.5 * Math.PI / 180));
    const expW = Math.max(6, 0.085 * ppk) * 2;
    chk('A5', mk.ringShown === true && Math.abs(mk.ringW - expW) / expW < 0.06 && mk.ringStyle === 'dashed',
      `ringShown=${mk.ringShown} ringW=${mk.ringW?.toFixed(1)} expected≈${expW.toFixed(1)} ringStyle=${mk.ringStyle}`);
    chk('A6', mk.toastShown === true && /已定位/.test(mk.toastText) && /精度约 85 米/.test(mk.toastText), `toastShown=${mk.toastShown} text=${mk.toastText}`);
  }
  /* A7 前置：定位已不再飞镜头 ⇒ 先把相机瞬移到定位点附近，保证标记落在视口内且可点 */
  const flyD = await A.evaluate(() => window.__app.geo.flyDist());
  await A.evaluate(([lo, la, d]) => { const a = window.__app;
    a.state.cam.lon = lo; a.state.cam.lat = la; a.state.cam.dist = d;
    a.state.cur.lon = lo; a.state.cur.lat = la; a.state.cur.dist = d; }, [LON, LAT, flyD]);
  await frameWait(A, 6);
  /* A7 点标记再飞（镜头往西移：标记向右下移到视口空白区，避开左下图层栏 #legend 的遮挡） */
  await A.evaluate(() => { const a = window.__app.state; a.cam.lon -= 0.02; a.cam.lat -= 0.01; a.cur.lon = a.cam.lon; a.cur.lat = a.cam.lat; });
  await frameWait(A, 6);
  const mkMoved = await MK(A);
  const movedEnough = Math.hypot(mkMoved.x - 800, mkMoved.y - 475) > 60;
  const hitAt = await A.evaluate(([x, y]) => { const el = document.elementFromPoint(x, y); return el ? (el.id || el.className || el.tagName) : 'null'; }, [mkMoved.x, mkMoved.y]);
  await A.mouse.click(mkMoved.x, mkMoved.y);
  await waitIdle(A);
  const after2 = await A.evaluate(() => ({ lon: window.__app.state.cam.lon, lat: window.__app.state.cam.lat, dist: window.__app.state.cam.dist }));
  chk('A7', movedEnough && Math.abs(after2.lon - LON) < 1e-6 && Math.abs(after2.lat - LAT) < 1e-6 && Math.abs(after2.dist - after.flyDist) < 1e-6,
    `movedTo=${mkMoved.x.toFixed(1)},${mkMoved.y.toFixed(1)} movedEnough=${movedEnough} hit=${hitAt} backTo=${after2.lon},${after2.lat} dist=${after2.dist}`);
  /* A8 越界 */
  await A.evaluate(() => { const a = window.__app.state; a.cam.lon = 116.4; a.cam.lat = 39.9; a.cam.dist = 200; a.cur.lon = 116.4; a.cur.lat = 39.9; a.cur.dist = 200; });
  await frameWait(A, 6); await sleep(250);
  const mkOut = await MK(A);
  const camOut = await A.evaluate(() => ({ lon: window.__app.state.cam.lon, lat: window.__app.state.cam.lat }));
  chk('A8', mkOut.shown === true && mkOut.out === true && Math.abs(parseFloat(mkOut.opacity) - 0.38) < 0.02 &&
    mkOut.outShown === true && mkOut.outText === '当前位置不在当前视图范围内' && Math.abs(camOut.lon - 116.4) < 1e-9,
    `out=${mkOut.out} opacity=${mkOut.opacity} outShown=${mkOut.outShown} outText=${mkOut.outText} cam=${camOut.lon},${camOut.lat}`);

  /* ===================== E 组（复用 A 页） ===================== */
  /* E1 acc=520 不画圈 */
  await A.evaluate(() => { const t = window.__geoTest; t.lon = 116.397128; t.lat = 39.908729; t.acc = 520; t.mode = 'ok'; });
  await A.evaluate(() => window.__app.geo.locate());
  await waitStatus(A, 'ok');
  await frameWait(A, 6);
  const st520 = await G(A), mk520 = await MK(A);
  chk('E1', st520.status === 'ok' && st520.acc === 520 && mk520.shown === true && mk520.out === false && mk520.ringShown === false && /精度约 520 米/.test(mk520.toastText),
    `status=${st520.status} acc=${st520.acc} shown=${mk520.shown} out=${mk520.out} ringShown=${mk520.ringShown} toast=${mk520.toastText}`);
  /* E2 sketch 配色 */
  await A.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await frameWait(A, 6); await sleep(150);
  const mkSk = await MK(A);
  chk('E2', mkSk.dotBg === 'rgb(58, 36, 18)' && /rgba\(250, 240, 214, 0\.92\)/.test(mkSk.dotBorder) && /rgba\(250, 240, 214, 0\.92\)/.test(mkSk.haloBg),
    `sketch dot=${mkSk.dotBg} border=${mkSk.dotBorder} halo=${mkSk.haloBg}`);
  /* E3 map/sat 配色 + 公路配色零改动 */
  await A.evaluate(() => window.__app.layers.base.setMode('map'));
  await frameWait(A, 6); await sleep(100);
  const mkMap = await MK(A);
  const pal = await A.evaluate(() => ({ m: window.__app.layers.roads.palette('motorway'), mode: window.__app.layers.base.mode() }));
  await A.evaluate(() => window.__app.layers.base.setMode('sat'));
  await frameWait(A, 6); await sleep(100);
  const mkSat = await MK(A);
  chk('E3', mkMap.dotBg === 'rgb(244, 162, 97)' && mkMap.dotBorder === 'rgb(255, 255, 255)' &&
    mkSat.dotBg === 'rgb(244, 162, 97)' && pal.m && pal.m.color === '#ff4b3e',
    `map dot=${mkMap.dotBg}/${mkMap.dotBorder} sat dot=${mkSat.dotBg} roadsMotorway=${pal.m && pal.m.color}`);
  await A.evaluate(() => window.__app.layers.base.setMode('sketch'));
  /* E4 reducedMotion：定位不动视图；显式 fly（或点标记）才飞行，且 reducedMotion 下瞬移 */
  await A.evaluate(() => { const a = window.__app.state; a.cam.lon = 100; a.cam.lat = 30; a.cam.dist = 800; a.cur.lon = 100; a.cur.lat = 30; a.cur.dist = 800; });
  await frameWait(A, 6);
  await A.emulateMedia({ reducedMotion: 'reduce' });
  await sleep(80);
  const tA = Date.now();
  await A.evaluate(() => window.__app.geo.locate());
  await waitStatus(A, 'ok');
  const keepRm = await A.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat, dist: window.__app.state.cur.dist }));
  chk('E4a', Math.abs(keepRm.lon - 100) < 1e-3 && Math.abs(keepRm.lat - 30) < 1e-3 && Math.abs(keepRm.dist - 800) < 1e-3,
    `locate kept camera=${keepRm.lon?.toFixed(5)},${keepRm.lat?.toFixed(5)}@${keepRm.dist?.toFixed(1)}`);
  await A.evaluate(() => window.__app.geo.fly());
  const tw0 = await A.evaluate(() => window.__app.camTweening());
  await A.waitForFunction('window.__app.camTweening() === false', { timeout: 8000, polling: 100 }).catch(() => {});
  const tw1 = await A.evaluate(() => window.__app.camTweening());
  const dtMs = Date.now() - tA;
  const endRm = await A.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat, dist: window.__app.state.cur.dist }));
  const flyRm = await A.evaluate(() => window.__app.geo.flyDist());
  chk('E4b', tw1 === false && dtMs < 4000 && Math.abs(endRm.lon - 116.397128) < 1e-3 && Math.abs(endRm.lat - 39.908729) < 1e-3 && Math.abs(endRm.dist - flyRm) < 1e-2,
    `tweenRightAfterFly=${tw0} tweenEnd=${tw1} elapsed=${dtMs}ms cur=${endRm.lon?.toFixed(5)},${endRm.lat?.toFixed(5)} dist=${endRm.dist} fly=${flyRm}`);
  await A.emulateMedia({ reducedMotion: 'no-preference' });
  /* E5 隐私 */
  {
    const store = await A.evaluate(() => ({ l: Object.assign({}, localStorage), s: Object.assign({}, sessionStorage), h: location.hash, href: location.href }));
    const blob = JSON.stringify(store);
    const storeLeak = COORD_RE.test(blob);
    const consoleLeak = recA.console.some(x => COORD_RE.test(x));
    const reqLeak = recA.reqs.some(u => COORD_RE.test(u));
    chk('E5', !storeLeak && !consoleLeak && !reqLeak,
      `storageKeys=${Object.keys(store.l).length} storeLeak=${storeLeak} consoleMsgs=${recA.console.length} consoleLeak=${consoleLeak} reqs=${recA.reqs.length} reqLeak=${reqLeak}`);
  }
  /* E6 合规文案 */
  {
    const txt = await A.evaluate(() => ({
      note: (document.getElementById('mapNote') || {}).textContent || '',
      about: (document.getElementById('aboutGeo') || {}).textContent || '',
      aboutIn: !!(document.getElementById('about') && document.querySelector('#about #aboutGeo'))
    }));
    const okNote = /定位仅在本机计算与显示，不上传、不留存/.test(txt.note);
    const okAbout = ['WGS84', '不上传', '不留存', '偏移', '300 m', '手动选点', '桌面版'].every(k => txt.about.includes(k));
    chk('E6', okNote && okAbout && txt.aboutIn, `noteOK=${okNote} aboutOK=${okAbout} inAbout=${txt.aboutIn}`);
  }
  await A.screenshot({ path: path.join(OUT, 'A_sketch_geo.png') }).catch(() => {});
  await A.close().catch(() => {});

  /* ===================== B 组：拒绝 + 手动选点 + 图层开关 ===================== */
  const { page: B, rec: recB } = await newPage('B', [geoStubScript({ mode: 'denied' })]);
  {
    await waitStatus(B, 'denied');
    await frameWait(B, 4);
    await frameWait(B, 4);
    const st = await G(B), mk = await MK(B), t = await T(B);
    chk('B1', st.status === 'denied' && mk.shown === false && mk.btnText === '定位' && mk.toastShown === true && /拒绝/.test(mk.toastText) && t.calls === 1 && /定位权限被拒绝/.test(mk.btnTitle),
      `status=${st.status} markShown=${mk.shown} btnText=${mk.btnText} toast=${mk.toastText} calls=${t.calls}`);
  }
  await B.click('#geoBtn');
  await B.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
  await frameWait(B, 3);
  {
    const p = await B.evaluate(() => ({ picking: window.__app.geo.state().picking, open: document.getElementById('geoPermDlg').style.display === 'flex',
      btn: (document.getElementById('geoBtn') || {}).textContent || '', toast: (document.getElementById('geoToast') || {}).textContent || '' }));
    chk('B2', p.picking === false && p.open === true && p.btn === '手动选点' && /拒绝/.test(p.toast),
      `picking=${p.picking} open=${p.open} btn=${p.btn} toast=${p.toast}`);
  }
  await B.click('#geoPermPick');
  await frameWait(B, 4);
  {
    const p = await B.evaluate(() => ({ picking: window.__app.geo.state().picking, cls: document.body.classList.contains('geo-picking'),
      cur: getComputedStyle(document.getElementById('gl')).cursor, toast: (document.getElementById('geoToast') || {}).textContent || '',
      on: document.getElementById('geoToast').classList.contains('on') }));
    chk('B2b', p.picking === true && p.cls === true && p.cur === 'crosshair' && p.on === true && /点击地图选择当前位置/.test(p.toast) && /Esc/.test(p.toast),
      `picking=${p.picking} bodyCls=${p.cls} cursor=${p.cur} toast=${p.toast}`);
  }
  await B.keyboard.press('Escape');
  await frameWait(B, 4);
  {
    const p = await B.evaluate(() => ({ picking: window.__app.geo.state().picking, cls: document.body.classList.contains('geo-picking'),
      cur: getComputedStyle(document.getElementById('gl')).cursor, on: document.getElementById('geoToast').classList.contains('on') }));
    chk('B3', p.picking === false && p.cls === false && p.cur !== 'crosshair' && p.on === false,
      `picking=${p.picking} bodyCls=${p.cls} cursor=${p.cur} toastOn=${p.on}`);
  }
  await B.click('#geoBtn');
  await frameWait(B, 3);
  {
    const camBefore = await B.evaluate(() => ({ lon: window.__app.state.cam.lon, lat: window.__app.state.cam.lat, dist: window.__app.state.cam.dist }));
    const pt = await canvasPoint(B);
    await B.mouse.click(pt.x, pt.y);
    await frameWait(B, 6);
    const st = await G(B), mk = await MK(B);
    const camAfter = await B.evaluate(() => ({ lon: window.__app.state.cam.lon, lat: window.__app.state.cam.lat, dist: window.__app.state.cam.dist }));
    const dx = Math.abs(mk.x - pt.x), dy = Math.abs(mk.y - pt.y);
    chk('B4', st.status === 'ok' && st.manual === true && st.acc === null && mk.shown === true && mk.out === false && dx < 2.5 && dy < 2.5 &&
      Math.abs(camAfter.lon - camBefore.lon) < 1e-12 && Math.abs(camAfter.lat - camBefore.lat) < 1e-12 && Math.abs(camAfter.dist - camBefore.dist) < 1e-12,
      `status=${st.status} manual=${st.manual} acc=${st.acc} mark=${mk.x?.toFixed(1)},${mk.y?.toFixed(1)} click=${pt.x},${pt.y} d=${dx.toFixed(2)},${dy.toFixed(2)} camSame=${camAfter.lon === camBefore.lon && camAfter.dist === camBefore.dist}`);
    chk('B4b', st.lon != null && st.lat != null && st.lon > 67.5 && st.lon < 135 && st.lat > 17 && st.lat < 54 && /已手动选点/.test(mk.toastText) && !/精度/.test(mk.toastText),
      `lon=${st.lon?.toFixed(4)} lat=${st.lat?.toFixed(4)} toast=${mk.toastText}`);
  }
  {
    await B.evaluate(() => { const cb = document.getElementById('lyGeo'); cb.checked = false; cb.dispatchEvent(new Event('change', { bubbles: true })); });
    await frameWait(B, 5);
    const mkOff = await MK(B);
    const stOff = await G(B);
    const callsBefore = (await T(B)).calls;
    await B.click('#geoBtn');
    await sleep(250);
    await B.evaluate(() => window.__app.geo.locate());
    await sleep(250);
    const callsAfter = (await T(B)).calls;
    const stAfter = await G(B);
    chk('B5a', stOff.on === false && mkOff.shown === false && callsAfter === callsBefore && stAfter.status === 'ok',
      `on=${stOff.on} markShown=${mkOff.shown} callsBefore=${callsBefore} callsAfter=${callsAfter} status=${stAfter.status}`);
    await B.evaluate(() => { const cb = document.getElementById('lyGeo'); cb.checked = true; cb.dispatchEvent(new Event('change', { bubbles: true })); });
    await frameWait(B, 5);
    const mkOn = await MK(B), stOn = await G(B);
    chk('B5b', stOn.on === true && mkOn.shown === true, `on=${stOn.on} markShown=${mkOn.shown}`);
  }
  await B.screenshot({ path: path.join(OUT, 'B_manual_pick.png') }).catch(() => {});
  await B.close().catch(() => {});

  /* ===================== C 组：超时 / 不可用 ===================== */
  const { page: C, rec: recC } = await newPage('C', [geoStubScript({ mode: 'timeout' })]);
  {
    await waitStatus(C, 'timeout', 10000);
    const st = await G(C), mk = await MK(C), t = await T(C);
    const oL = t.optsLog || [];
    chk('C1', st.status === 'timeout' && mk.shown === false && mk.btnText === '手动选点' && /超时/.test(mk.toastText) && t.calls === 2 &&
      oL.length === 2 && oL[0].enableHighAccuracy === true && oL[1].enableHighAccuracy === false && oL[1].timeout === 15000 && oL[1].maximumAge === 300000,
      `status=${st.status} markShown=${mk.shown} btn=${mk.btnText} toast=${mk.toastText} calls=${t.calls} opts=${JSON.stringify(oL)}`);
    await C.evaluate(() => { window.__geoTest.mode = 'unavailable'; window.__app.geo.locate(); });
    await waitStatus(C, 'unavailable', 10000);
    const st2 = await G(C), mk2 = await MK(C), t2 = await T(C);
    chk('C2', st2.status === 'unavailable' && mk2.shown === false && mk2.btnText === '手动选点' && /不可用/.test(mk2.toastText) && t2.calls === 4,
      `status=${st2.status} markShown=${mk2.shown} btn=${mk2.btnText} toast=${mk2.toastText} calls=${t2.calls}`);
  }
  await C.close().catch(() => {});

  /* ===================== H 组：高精度超时 → 网络定位回退成功 ===================== */
  {
    const { page: H, rec: recH } = await newPage('H', [geoStubScript({ modes: ['timeout', 'ok'], lon: 121.4737, lat: 31.2304, acc: 1500 })]);
    await waitStatus(H, 'ok', 10000);
    await frameWait(H, 6);
    const st = await G(H), mk = await MK(H), t = await T(H);
    const oL = t.optsLog || [];
    chk('H1', st.status === 'ok' && st.src === 'net' && st.manual === false && Math.abs(st.lon - 121.4737) < 1e-4 && Math.abs(st.lat - 31.2304) < 1e-4 && st.acc === 1500 &&
      t.calls === 2 && oL.length === 2 && oL[0].enableHighAccuracy === true && oL[1].enableHighAccuracy === false && oL[1].timeout === 15000 && oL[1].maximumAge === 300000 &&
      mk.shown === true && /网络定位/.test(mk.toastText) && /精度约 1500 米/.test(mk.toastText),
      `status=${st.status} src=${st.src} lon=${st.lon} lat=${st.lat} acc=${st.acc} calls=${t.calls} opts=${JSON.stringify(oL)} toast=${mk.toastText}`);
    allErrs.push(recH);
    await H.close().catch(() => {});
  }

  /* ===================== D 组：浏览器不支持 ===================== */
  const { page: D, rec: recD } = await newPage('D', [NO_GEO]);
  {
    const st = await G(D), mk = await MK(D), pr = await D.evaluate(() => ({ probe: window.__app.geo.probe(), ctx: window.__app.geo.contextOk() }));
    chk('D1', st.status === 'unavailable' && pr.probe === false && mk.shown === false && mk.btnText === '手动选点' && /不支持/.test(mk.toastText) && mk.btnShown === true,
      `status=${st.status} probe=${pr.probe} markShown=${mk.shown} btn=${mk.btnText} toast=${mk.toastText}`);
    await D.click('#geoBtn');
    await frameWait(D, 3);
    const pickOn = await D.evaluate(() => window.__app.geo.state().picking);
    const pt = await canvasPoint(D);
    await D.mouse.click(pt.x, pt.y);
    await frameWait(D, 6);
    const st2 = await G(D), mk2 = await MK(D);
    chk('D2', pickOn === true && st2.status === 'ok' && st2.manual === true && mk2.shown === true && mk2.out === false,
      `picking=${pickOn} status=${st2.status} manual=${st2.manual} markShown=${mk2.shown}`);
  }
  await D.close().catch(() => {});

  /* ===================== F 组：回滚开关 ===================== */
  {
    const { page: F, rec: recF } = await newPage('F', [CFG_ROLLBACK, geoStubScript()]);
    await sleep(700);
    const en = await F.evaluate(() => ({ enabled: window.__app.geo.enabled(), cfg: window.__app.cfg.geoEnabled, st: window.__app.geo.state() }));
    const vis = await F.evaluate(() => {
      const b = document.getElementById('geoBtn'), row = document.getElementById('lyGeoRow');
      return { btnDisplay: getComputedStyle(b).display, rowDisplay: getComputedStyle(row).display, rowStyle: row.style.display, btnStyle: b.style.display };
    });
    await F.evaluate(() => window.__app.geo.locate());
    await sleep(250);
    const mk = await MK(F), t = await T(F);
    chk('F1', en.enabled === false && en.cfg === false && en.st.enabled === false && vis.btnDisplay === 'none' && vis.rowDisplay === 'none' &&
      t.calls === 0 && mk.shown === false && en.st.status === 'idle',
      `enabled=${en.enabled} cfg=${en.cfg} btnDisplay=${vis.btnDisplay} rowDisplay=${vis.rowDisplay} calls=${t.calls} markShown=${mk.shown} status=${en.st.status}`);
    recF && allErrs.push(recF);
    await F.close();
  }

  /* ===================== G 组：桌面版非安全上下文 ===================== */
  {
    const { page: Gp, rec: recG } = await newPage('G', [geoStubScript()], 'about:blank');
    const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
      '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.css': 'text/css; charset=utf-8' };
    await Gp.route('http://tripmap.local/**', route => {
      try {
        const u = new URL(route.request().url());
        let rel = decodeURIComponent(u.pathname);
        if (rel === '/' || rel === '') rel = '/index.html';
        const fp = path.join(ROOT, 'dist', 'cn', rel.replace(/^\/+/, ''));
        if (!fs.existsSync(fp) || fs.statSync(fp).isDirectory()) { route.fulfill({ status: 404, body: 'nf' }); return; }
        route.fulfill({ status: 200, contentType: MIME[path.extname(fp).toLowerCase()] || 'application/octet-stream', body: fs.readFileSync(fp) });
      } catch (e) { route.fulfill({ status: 500, body: String(e && e.message) }); }
    });
    await Gp.goto('http://tripmap.local/', { waitUntil: 'load', timeout: 120000 });
    await Gp.waitForFunction('window.__READY === true', { timeout: 120000 }).catch(() => {});
    await frameWait(Gp, 5);
    await sleep(700);
    const ctxOk = await Gp.evaluate(() => ({ ctx: window.__app.geo.contextOk(), secure: window.isSecureContext }));
    const st = await G(Gp), mk = await MK(Gp), t = await T(Gp);
    chk('G1', ctxOk.ctx === false && ctxOk.secure === false && st.status === 'unavailable' && mk.shown === false && mk.btnText === '手动选点' &&
      /桌面版不提供设备定位/.test(mk.toastText) && t.calls === 0,
      `contextOk=${ctxOk.ctx} secure=${ctxOk.secure} status=${st.status} btn=${mk.btnText} toast=${mk.toastText} calls=${t.calls}`);
    await Gp.click('#geoBtn');
    await frameWait(Gp, 3);
    const pickOn = await Gp.evaluate(() => window.__app.geo.state().picking);
    const pt = await canvasPoint(Gp);
    await Gp.mouse.click(pt.x, pt.y);
    await frameWait(Gp, 6);
    const st2 = await G(Gp), mk2 = await MK(Gp), t2 = await T(Gp);
    chk('G2', pickOn === true && st2.status === 'ok' && st2.manual === true && mk2.shown === true && t2.calls === 0,
      `picking=${pickOn} status=${st2.status} manual=${st2.manual} markShown=${mk2.shown} calls=${t2.calls}`);
    allErrs.push(recG);
    await Gp.close();
  }

  /* ===================== I 组：定位权限指引弹窗（N47 round27） ===================== */
  {
    const { page: I1, rec: recI1 } = await newPage('I1', [geoStubScript({ mode: 'denied' })]);
    await waitStatus(I1, 'denied');
    await frameWait(I1, 4);
    const s1 = await I1.evaluate(() => {
      const t = document.getElementById('geoToast'), d = document.getElementById('geoPermDlg');
      return { toast: t ? t.textContent : '', act: !!(t && t.classList.contains('act')),
        pe: t ? getComputedStyle(t).pointerEvents : '', dlg: d ? d.style.display : 'none',
        origin: window.__app.geo.origin(), status: window.__app.geo.state().status };
    });
    chk('I1', /拒绝/.test(s1.toast) && s1.act === true && s1.pe === 'auto' && s1.dlg !== 'flex' && s1.status === 'denied',
      `toast=${s1.toast} act=${s1.act} pe=${s1.pe} dlg=${s1.dlg} origin=${s1.origin}`);

    await I1.click('#geoToast');
    await I1.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
    await frameWait(I1, 3);
    const g1 = await I1.evaluate(() => {
      const d = document.getElementById('geoPermDlg');
      const why = document.getElementById('geoPermWhy'), stEl = document.getElementById('geoPermState');
      const steps = document.getElementById('geoPermSteps'), extra = document.getElementById('geoPermExtra');
      const all = (why ? why.textContent : '') + '|' + (stEl ? stEl.textContent : '') + '|' + (steps ? steps.textContent : '') + '|' + (extra ? extra.textContent : '');
      return { open: !!d && d.style.display === 'flex', why: why ? why.textContent : '', state: stEl ? stEl.textContent : '',
        steps: steps ? Array.from(steps.querySelectorAll('li')).map(x => x.textContent) : [],
        shown: !!window.__app.geo.state().guideShown, emoji: /[\p{Extended_Pictographic}]/u.test(all) };
    });
    chk('I2', g1.open === true && /file:\/\//.test(g1.why) && /serve_local\.cmd/.test(g1.steps.join('|')) && /127\.0\.0\.1:8765/.test(g1.steps.join('|')) &&
      /来源/.test(g1.state) && g1.shown === true && g1.emoji === false,
      `open=${g1.open} why=${g1.why.slice(0, 46)} steps=${g1.steps.length} state=${g1.state.slice(0, 46)} emoji=${g1.emoji}`);

    await I1.click('#geoPermPick');
    await frameWait(I1, 3);
    const pk = await I1.evaluate(() => ({ open: document.getElementById('geoPermDlg').style.display === 'flex', picking: window.__app.geo.state().picking }));
    chk('I3', pk.open === false && pk.picking === true, `open=${pk.open} picking=${pk.picking}`);
    await I1.keyboard.press('Escape');
    await frameWait(I1, 3);
    const pk2 = await I1.evaluate(() => ({ picking: window.__app.geo.state().picking, open: document.getElementById('geoPermDlg').style.display === 'flex' }));
    chk('I4', pk2.picking === false && pk2.open === false, `picking=${pk2.picking} open=${pk2.open}`);

    await I1.evaluate(() => window.__app.geo.guide());
    await I1.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
    await I1.click('#geoPermCopy');
    await frameWait(I1, 3);
    const cp = await I1.evaluate(() => ({ toast: (document.getElementById('geoToast') || {}).textContent || '' }));
    chk('I5', /settings\/content\/location/.test(cp.toast), `toast=${cp.toast}`);
    await I1.click('#geoPermClose');
    await frameWait(I1, 3);
    const cl = await I1.evaluate(() => ({ open: document.getElementById('geoPermDlg').style.display === 'flex' }));
    chk('I6', cl.open === false, `open=${cl.open}`);
    allErrs.push(recI1);
    await I1.close();

    const { page: I2, rec: recI2 } = await newPage('I2', [CFG_NOAUTO, geoStubScript({ mode: 'denied' })]);
    await frameWait(I2, 4);
    const pre = await I2.evaluate(() => ({ status: window.__app.geo.state().status, auto: window.__app.cfg.geoAuto, calls: window.__geoTest.calls }));
    chk('I7', pre.status === 'idle' && pre.auto === false && pre.calls === 0, `status=${pre.status} auto=${pre.auto} calls=${pre.calls}`);
    await I2.click('#geoBtn');
    await I2.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
    await frameWait(I2, 3);
    const g2 = await I2.evaluate(() => ({ open: document.getElementById('geoPermDlg').style.display === 'flex', calls: window.__geoTest.calls, status: window.__app.geo.state().status }));
    chk('I8', g2.open === true && g2.calls === 1 && g2.status === 'denied', `open=${g2.open} calls=${g2.calls} status=${g2.status}`);
    allErrs.push(recI2);
    await I2.close();
  }

  /* ===================== Z 组：零报错 ===================== */
  allErrs.push(recA, recB, recC, recD);
  const pe = allErrs.flatMap(r => r.pageErrors);
  const ce = allErrs.flatMap(r => r.consoleErrors);
  chk('Z1', pe.length === 0 && ce.length === 0, `pageErrors=${pe.length} consoleErrors=${ce.length}` + (pe.length ? ' | ' + pe[0].slice(0, 160) : '') + (ce.length ? ' | ' + ce[0].slice(0, 160) : ''));

  /* 截图（机读证据 · 各组已在本组末尾落盘） */
  fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify({ pass: PASS, fail: FAIL, rows }, null, 2));
  console.log(`\n== N47 PROBE: ${PASS}/${PASS + FAIL} PASS, FAIL=${FAIL} ==`);
  await browser.close();
  process.exit(FAIL ? 1 : 0);
})().catch(e => { console.error('N47 PROBE CRASH', e); process.exit(2); });
