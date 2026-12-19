import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
import { fileURLToPath as __f2p, pathToFileURL as __p2u } from 'node:url';
import __np from 'node:path';
const ROOT = __np.resolve(__np.dirname(__f2p(import.meta.url)), '..');
const PAGE = __p2u(__np.join(ROOT, 'dist/sh/index.html')).href;
const OUT = __np.join(ROOT, 'build', 'smoke');
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 400)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForTimeout(3000);

const settle = (ms = 9000) => page.evaluate(timeout => new Promise(res => {
  const s = window.__app.state, t = performance.now();
  const chk = () => {
    const c = s.cur, g = s.cam;
    const d = Math.abs(Math.log(c.dist / g.dist)) + Math.abs(c.lon - g.lon) * 1e-3 +
              Math.abs(c.lat - g.lat) * 1e-3 + Math.abs(c.bearing - g.bearing) * 1e-2;
    if (d < 0.0015 || performance.now() - t > timeout) res(+d.toFixed(5));
    else requestAnimationFrame(chk);
  };
  chk();
}), ms);

const info = await page.evaluate(() => window.__app.iso);
console.log('ISO:', JSON.stringify(info));
console.log('errors:', errs.length, 'consoleErrors:', cerrs.length);
if (errs.length) console.log('pageErrors:', errs.slice(0, 5));
if (cerrs.length) console.log('consoleErrors:', cerrs.slice(0, 5));

// 遮罩采样：圈外应为 1，圈内应为 0
const probes = [
  ['圈外-西(阜阳)', 116.2, 32.9], ['圈外-北(连云港)', 119.4, 34.55], ['圈外-南(丽水)', 119.9, 28.6],
  ['圈内-苏州', 120.6, 31.3], ['圈内-南京', 118.79, 32.06], ['圈内-黄山', 118.17, 30.13],
  ['圈内-上海', 121.47, 31.23]
];
for (const [name, lon, lat] of probes) {
  const m = await page.evaluate(([lo, la]) => window.__app.maskAtGeo(lo, la), [lon, lat]);
  console.log(`  ${name} mask=${m}`);
}

// 视野：全景
await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.lon = 119.35; s.cam.lat = 31.9; s.cam.dist = 1150; s.cam.pitch = 0.80; s.cam.bearing = -0.35;
});
await settle();
await page.waitForTimeout(600);
await page.screenshot({ path: OUT + '\\smoke_overview.png' });

// 像素判据：同一画面上，圈内点与圈外点的亮度
const lum = await page.evaluate(() => {
  const a = window.__app;
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const pick = (lon, lat) => {
    const p = a.projectGeo(lon, lat);
    if (!p.vis) return { lon, lat, vis: false };
    const x = Math.round(p.x), y = Math.round(p.y);
    if (x < 0 || y < 0 || x >= t.width || y >= t.height) return { lon, lat, vis: false, x, y };
    const d = g.getImageData(x, y, 1, 1).data;
    return { lon, lat, vis: true, x, y, rgb: [d[0], d[1], d[2]], lum: Math.round((d[0] + d[1] + d[2]) / 3) };
  };
  return {
    insideSuzhou: pick(120.6, 31.3), insideNanjing: pick(118.79, 32.06),
    outsideWest: pick(116.2, 32.9), outsideNorth: pick(119.4, 34.55)
  };
});
console.log('PIXEL:', JSON.stringify(lum));

// 山地近景：看 3D 起伏与等高线
await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.lon = 118.3; s.cam.lat = 30.2; s.cam.dist = 190; s.cam.pitch = 0.72; s.cam.bearing = 0.6;
});
await settle();
await page.waitForTimeout(600);
await page.screenshot({ path: OUT + '\\smoke_mountain.png' });

// 边界近景（西侧边界）
await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.lon = 118.2; s.cam.lat = 32.3; s.cam.dist = 330; s.cam.pitch = 0.68; s.cam.bearing = 0.2;
});
await settle();
await page.waitForTimeout(600);
await page.screenshot({ path: OUT + '\\smoke_edge.png' });

// 关闭黑区对照
await page.evaluate(() => window.__app.setMask(false));
await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.lon = 119.35; s.cam.lat = 31.9; s.cam.dist = 1150; s.cam.pitch = 0.80; s.cam.bearing = -0.35;
});
await settle();
await page.waitForTimeout(600);
await page.screenshot({ path: OUT + '\\smoke_mask_off.png' });
await page.evaluate(() => window.__app.setMask(true));

console.log('done. errors=', errs.length, 'consoleErrors=', cerrs.length);
if (errs.length) console.log('pageErrors:', errs.slice(0, 6));
if (cerrs.length) console.log('consoleErrors:', cerrs.slice(0, 6));
await browser.close();
