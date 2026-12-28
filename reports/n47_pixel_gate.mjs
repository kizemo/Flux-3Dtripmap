// N47 像素门禁：map / sat 模式像素零改动（当前 dist/cn vs N47 之前基线 275900d^）
//   原理：N47 定位标记只存在于 DOM 层（#geoLayer），不进 WebGL 管线。
//   做法：隐藏 #gl 之外的所有 DOM 叠层（顶栏/侧栏/图例/标签/定位标记…），只截 WebGL 画布像素，
//         与 N47 之前的基线构建逐像素比较（解码 PNG 后按 RGBA 计数差异像素）。
//   判据：
//     P0 确定性：当前构建同一页面两次独立加载、map 模式截图逐像素一致（证明方法本身稳定）
//     P1 map：当前构建（无定位）== 基线
//     P2 sat：当前构建（无定位）== 基线
//     P3 map + 手动选点标记显示中：WebGL 画布仍 == 基线（标记在 DOM 层，不改 GL 像素）
//     P4 sat + 手动选点标记显示中：WebGL 画布仍 == 基线
//     P5 基线健全性：基线不含 geoBtn、当前含 geoBtn；选点后 #geoMark 显示中（证明确实有 N47 功能且画布仍一致）
//     Z  零 pageerror
// 用法：node reports/n47_pixel_gate.mjs
import { createRequire } from 'module';
import { execFileSync } from 'child_process';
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
const CUR_HTML = path.join(ROOT, 'dist', 'cn', 'index.html');
const OUT = path.join(ROOT, 'reports', '_n47_pixel_gate');
const BASE_DIR = path.join(OUT, 'baseline');
fs.mkdirSync(BASE_DIR, { recursive: true });
const BASE_REV = '275900d^'; // N47 实施提交的父提交（N46 末态）

let PASS = 0, FAIL = 0;
const rows = [];
function chk(id, ok, msg) {
  rows.push({ id, ok: !!ok, msg: String(msg) });
  if (ok) PASS++; else FAIL++;
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function frameWait(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0; const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}

/* ---- 取基线 index.html（N47 之前），并挂上 data 目录 ---- */
const baseHtml = execFileSync('git', ['show', BASE_REV + ':dist/cn/index.html'], { cwd: ROOT, maxBuffer: 64 * 1024 * 1024 });
const baseFile = path.join(BASE_DIR, 'index.html');
fs.writeFileSync(baseFile, baseHtml);
const dataLink = path.join(BASE_DIR, 'data');
if (!fs.existsSync(dataLink)) {
  try { fs.symlinkSync(path.join(ROOT, 'dist', 'cn', 'data'), dataLink, 'junction'); }
  catch (e) { fs.cpSync(path.join(ROOT, 'dist', 'cn', 'data'), dataLink, { recursive: true }); }
}
const BASE_URL = pathToFileURL(baseFile).href;
const CUR_URL = pathToFileURL(CUR_HTML).href;

/* ---- 隐藏 #gl 以外所有 DOM 叠层，只留 WebGL 画布 ---- */
async function hideUi(page) {
  await page.evaluate(() => {
    const cv = document.getElementById('gl');
    let el = cv;
    while (el && el.parentElement) {
      for (const sib of el.parentElement.children) {
        if (sib === el) continue;
        const t = sib.tagName;
        if (t === 'SCRIPT' || t === 'STYLE' || t === 'LINK') continue;
        sib.style.setProperty('visibility', 'hidden', 'important');
      }
      el = el.parentElement;
    }
  });
}

/* ---- 打开页面、切模式、可选手动选点、隐藏叠层、截图 ---- */
async function capture(ctx, tag, url, mode, opts = {}) {
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message)));
  await page.goto(url + (url.indexOf('?') >= 0 ? '&' : '?') + 'cb=' + Date.now(), { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 120000 });
  await frameWait(page, 5);
  await page.waitForFunction('window.__app.camTweening() === false && window.__app.maskTweening() === false', { timeout: 90000, polling: 100 }).catch(() => {});
  await sleep(500);
  await page.evaluate(m => window.__app.layers.base.setMode(m), mode);
  await sleep(2500);
  await frameWait(page, 8);
  const info = await page.evaluate(() => ({
    mode: window.__app.layers.base.mode(),
    geoBtn: !!document.getElementById('geoBtn'),
    cam: { lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat, dist: window.__app.state.cur.dist },
    cv: (() => { const c = document.getElementById('gl'); const r = c.getBoundingClientRect(); return { w: r.width, h: r.height, iw: c.width, ih: c.height }; })()
  }));
  let mark = null;
  if (opts.pick) {
    // 手动选点（不飞镜头 ⇒ 相机与基线一致，才能比较画布像素）
    await page.evaluate(() => window.__app.geo.pickAt(800, 475));
    await frameWait(page, 6);
    mark = await page.evaluate(() => { const m = window.__app.geo.mark(); return m ? { shown: m.shown, x: m.x, y: m.y, btn: m.btnShown } : null; });
  }
  await hideUi(page);
  await frameWait(page, 4);
  const shotPath = path.join(OUT, tag + '.png');
  const buf = await page.screenshot({ path: shotPath, type: 'png' });
  await page.close().catch(() => {});
  return { buf, shotPath, info, mark, errs };
}

/* ---- 在页面内解码两张 PNG 并逐像素比较 ---- */
async function diffPngs(page, bufA, bufB) {
  const a64 = bufA.toString('base64'), b64 = bufB.toString('base64');
  return await page.evaluate(async ([a, b]) => {
    async function dec(s) {
      const bin = atob(s); const u = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
      const bmp = await createImageBitmap(new Blob([u], { type: 'image/png' }));
      const c = new OffscreenCanvas(bmp.width, bmp.height);
      const g = c.getContext('2d', { willReadFrequently: true });
      g.drawImage(bmp, 0, 0);
      return { w: bmp.width, h: bmp.height, d: g.getImageData(0, 0, bmp.width, bmp.height).data };
    }
    const A = await dec(a), B = await dec(b);
    if (A.w !== B.w || A.h !== B.h) return { same: false, w: A.w, h: A.h, diff: -1, total: 0, max: 0, note: 'size ' + A.w + 'x' + A.h + ' vs ' + B.w + 'x' + B.h };
    let diff = 0, max = 0;
    for (let i = 0; i < A.d.length; i += 4) {
      const m = Math.max(Math.abs(A.d[i] - B.d[i]), Math.abs(A.d[i + 1] - B.d[i + 1]),
        Math.abs(A.d[i + 2] - B.d[i + 2]), Math.abs(A.d[i + 3] - B.d[i + 3]));
      if (m > 0) { diff++; if (m > max) max = m; }
    }
    return { same: diff === 0, w: A.w, h: A.h, diff, total: A.d.length / 4, max };
  }, [a64, b64]);
}
const fmt = d => `same=${d.same} diffPx=${d.diff}${d.total ? '/' + d.total : ''} maxDelta=${d.max} size=${d.w}x${d.h}${d.note ? ' ' + d.note : ''}`;

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  // 解码/比对用空白页（不放 WebGL，避免软件 GL 并发拖慢）
  const scratch = await ctx.newPage();
  await scratch.goto('about:blank');
  const allErrs = [];

  const bMap = await capture(ctx, 'base_map', BASE_URL, 'map');
  const bSat = await capture(ctx, 'base_sat', BASE_URL, 'sat');
  const cMap = await capture(ctx, 'cur_map', CUR_URL, 'map');
  const cMap2 = await capture(ctx, 'cur_map_r2', CUR_URL, 'map');
  const cSat = await capture(ctx, 'cur_sat', CUR_URL, 'sat');
  const gMap = await capture(ctx, 'geo_map', CUR_URL, 'map', { pick: true });
  const gSat = await capture(ctx, 'geo_sat', CUR_URL, 'sat', { pick: true });
  allErrs.push(...bMap.errs, ...bSat.errs, ...cMap.errs, ...cMap2.errs, ...cSat.errs, ...gMap.errs, ...gSat.errs);

  // P0 确定性：同一构建两次独立加载 map 截图应逐像素一致
  const d0 = await diffPngs(scratch, cMap.buf, cMap2.buf);
  chk('P0', d0.same === true, `determinism(cur_map vs cur_map_r2): ${fmt(d0)}`);

  // P5 基线健全性：基线无 geoBtn / 当前有 geoBtn；选点后标记显示
  chk('P5', bMap.info.geoBtn === false && cMap.info.geoBtn === true && gMap.info.geoBtn === true &&
    !!gMap.mark && gMap.mark.shown === true && gMap.info.mode === 'map' && gSat.info.mode === 'sat' &&
    Math.abs(gMap.info.cam.lon - bMap.info.cam.lon) < 1e-9 && Math.abs(gSat.info.cam.dist - bSat.info.cam.dist) < 1e-9,
    `baseGeoBtn=${bMap.info.geoBtn} curGeoBtn=${cMap.info.geoBtn} geoMarkShown=${gMap.mark && gMap.mark.shown} ` +
    `geoMarkAt=${gMap.mark && (gMap.mark.x?.toFixed(1) + ',' + gMap.mark.y?.toFixed(1))} modes=${gMap.info.mode}/${gSat.info.mode} ` +
    `cam=(${bMap.info.cam.lon?.toFixed(4)},${bMap.info.cam.lat?.toFixed(4)},${bMap.info.cam.dist}) ` +
    `canvas=${cMap.info.cv.iw}x${cMap.info.cv.ih}`);

  // P1 / P2 无定位时 map / sat 画布与基线逐像素一致
  const d1 = await diffPngs(scratch, cMap.buf, bMap.buf);
  chk('P1', d1.same === true, `map cur vs base: ${fmt(d1)}`);
  const d2 = await diffPngs(scratch, cSat.buf, bSat.buf);
  chk('P2', d2.same === true, `sat cur vs base: ${fmt(d2)}`);

  // P3 / P4 手动选点标记显示中，WebGL 画布仍与基线逐像素一致
  const d3 = await diffPngs(scratch, gMap.buf, bMap.buf);
  chk('P3', d3.same === true && gMap.mark && gMap.mark.shown === true, `map + geoMark cur vs base: ${fmt(d3)}`);
  const d4 = await diffPngs(scratch, gSat.buf, bSat.buf);
  chk('P4', d4.same === true && gSat.mark && gSat.mark.shown === true, `sat + geoMark cur vs base: ${fmt(d4)}`);

  // Z 零 pageerror
  chk('Z1', allErrs.length === 0, `pageErrors=${allErrs.length}` + (allErrs.length ? ' | ' + allErrs[0].slice(0, 160) : ''));

  fs.writeFileSync(path.join(OUT, 'pixel_report.json'), JSON.stringify({
    pass: PASS, fail: FAIL, baseRev: BASE_REV, rows,
    shots: { base_map: bMap.shotPath, base_sat: bSat.shotPath, cur_map: cMap.shotPath, cur_sat: cSat.shotPath, geo_map: gMap.shotPath, geo_sat: gSat.shotPath }
  }, null, 2));
  console.log(`\n== N47 PIXEL GATE: ${PASS}/${PASS + FAIL} PASS, FAIL=${FAIL} ==`);
  await browser.close();
  process.exit(FAIL ? 1 : 0);
})().catch(e => { console.error('N47 PIXEL GATE CRASH', e); process.exit(2); });
