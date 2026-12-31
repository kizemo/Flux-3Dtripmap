// N48 round30：README 新版截图（无头 Edge + SwiftShader）
//   产出 docs/img/*.png（随后由 PIL 转同名 .jpg）：
//     sketch-national        全国手绘总览
//     sketch-henan           省级手绘视图（河南）
//     sketch-kaifeng-city    地市手绘视图（开封，5A 手绘景点图标）
//     map-henan              矢量地图模式对照（河南）
//     phone-sketch           手机端（390×844）全国手绘 —— 本轮窄屏排版证据
//     phone-detail           手机端详情底部抽屉 —— 本轮窄屏排版证据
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
const IMG = path.join(ROOT, 'docs', 'img');
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function waitIdle(page, timeout = 20000) {
  await sleep(100);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout });
  await sleep(300);
}
async function frames(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0; const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}
async function centerAvg(page, buf) {
  return await page.evaluate(async (b64) => {
    const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const g = c.getContext('2d'); g.drawImage(img, 0, 0);
    const x0 = Math.round(img.width * 0.34), x1 = Math.round(img.width * 0.66);
    const y0 = Math.round(img.height * 0.30), y1 = Math.round(img.height * 0.72);
    const d = g.getImageData(x0, y0, x1 - x0, y1 - y0).data;
    let r = 0, gg = 0, b = 0, n = 0;
    for (let i = 0; i < d.length; i += 4) { r += d[i]; gg += d[i + 1]; b += d[i + 2]; n++; }
    return { r: r / n, g: gg / n, b: b / n };
  }, buf.toString('base64'));
}
const dist = (a, b) => Math.sqrt((a.r - b.r) ** 2 + (a.g - b.g) ** 2 + (a.b - b.b) ** 2);
async function stableShot(page, savePath) {
  // 无头浏览器里 geolocation 被拒 ⇒ #geoToast 常驻，压住地图；README 主图不拍这个环境态
  const hideToast = async () => await page.evaluate(() => {
    const t = document.getElementById('geoToast');
    if (t) { t.classList.remove('on', 'act'); t.textContent = ''; }
  });
  await hideToast();
  let shot = await page.screenshot(savePath ? { path: savePath, timeout: 120000 } : { timeout: 120000 });
  let avg = await centerAvg(page, shot), d = 99, tries = 0;
  for (; tries < 8; tries++) {
    await sleep(1500);
    await hideToast();
    const s2 = await page.screenshot({ timeout: 120000 });
    const a2 = await centerAvg(page, s2);
    d = dist(a2, avg); shot = s2; avg = a2;
    if (d < 0.5) break;
  }
  console.log('shot ' + path.basename(savePath) + ' tries=' + tries + ' drift=' + d.toFixed(2));
  return { stable: d < 0.5 };
}

(async () => {
  fs.mkdirSync(IMG, { recursive: true });
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });

  // ---------- 桌面 1600×950 ----------
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});
  await sleep(1200);

  // ① 全国手绘总览（默认视图就是手绘）
  await stableShot(page, path.join(IMG, 'sketch-national.png'));

  // ② 省级手绘：河南
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});
  await sleep(2000);
  await stableShot(page, path.join(IMG, 'sketch-henan.png'));

  // ③ 地市手绘：开封（5A 手绘景点图标）
  await page.evaluate(() => window.__app.cities.enter('henan-kaifeng', {}));
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});
  await sleep(2500);
  await stableShot(page, path.join(IMG, 'sketch-kaifeng-city.png'));

  // ④ 矢量地图模式对照（河南）
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await waitIdle(page);
  await page.evaluate(() => window.__app.layers.base.setMode('map'));
  await page.waitForFunction("window.__app.layers.base.kind()==='clean'", { timeout: 30000 });
  await sleep(1500);
  await stableShot(page, path.join(IMG, 'map-henan.png'));
  await ctx.close();

  // ---------- 手机 390×844（本轮窄屏排版） ----------
  const mctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const mp = await mctx.newPage();
  mp.on('pageerror', e => errs.push('phone: ' + e.message));
  await mp.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await mp.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(mp);
  await mp.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});
  await sleep(1500);
  await stableShot(mp, path.join(IMG, 'phone-sketch.png'));

  // 手机端详情面板（底部抽屉）
  const opened = await mp.evaluate(() => {
    try {
      const a = window.__app;
      const it = document.querySelector('#list .item');
      const id = it && (it.dataset.id || it.getAttribute('data-id'));
      if (!id) return 'no-item';
      a.select(id, false);
      return 'ok:' + id;
    } catch (e) { return 'err:' + (e && e.message); }
  });
  await sleep(2500);
  await frames(mp, 3);
  await stableShot(mp, path.join(IMG, 'phone-detail.png'));
  console.log('phone detail opened=' + opened);
  await mctx.close();

  await browser.close();
  console.log('N48 SHOTS OK' + (errs.length ? ' pageerrors=' + errs.length : '') + (errs.length ? ' :: ' + errs.slice(0, 3).join(' | ') : ''));
  process.exit(errs.length ? 1 : 0);
})().catch(e => { console.error('N48 SHOTS ERROR: ' + (e && e.stack || e)); process.exit(2); });
