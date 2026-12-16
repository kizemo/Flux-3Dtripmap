// 2026-12-16 需求 5 取证：海 → 内陆河流过渡色带定点截图 + 渲染像素转写
// 视角：钱塘江口（杭州湾）→ 内陆，钱塘江/曹娥江一线；另取 长江口（崇明东）
// 运行：node G:/SH_tripmap/build/_shot_sea_gradient.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_shots';
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1500, height: 900 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 200)); });
await page.goto(PAGE, { waitUntil: 'load', timeout: 300000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 240000 });
await page.waitForTimeout(2500);

// 隐藏覆盖面板，让海陆过渡带无遮挡
await page.evaluate(() => {
  for (const id of ['sidebar', 'legend', 'detail', 'topbar']) {
    const e = document.getElementById(id); if (e) e.style.display = 'none';
  }
  const lb = document.getElementById('labels'); if (lb) lb.style.display = 'none';
});

const views = [
  { name: 'qiantang', lon: 121.05, lat: 30.35, dist: 150, pitch: 1.05 },
  { name: 'changjiang', lon: 121.85, lat: 31.45, dist: 160, pitch: 1.05 }
];

for (const v of views) {
  await page.evaluate(v => {
    const s = window.__app.state;
    s.cam.lon = v.lon; s.cam.lat = v.lat; s.cam.dist = v.dist; s.cam.pitch = v.pitch;
    s.cam.bearing = 0;
  }, v);
  await page.waitForTimeout(3500);
  await page.screenshot({ path: OUT + '\\r81_sea_' + v.name + '.png' });
  console.log('SHOT ' + v.name);
}

// 渲染像素转写：沿屏幕竖线采样像素颜色（从海面往内陆），输出 hex
const px = await page.evaluate(async () => {
  const cv = document.getElementById('gl');
  const url = cv.toDataURL('image/png');
  const img = new Image();
  await new Promise(r => { img.onload = r; img.src = url; });
  const c = document.createElement('canvas');
  c.width = img.width; c.height = img.height;
  const g = c.getContext('2d');
  g.drawImage(img, 0, 0);
  const out = [];
  for (let x = Math.round(img.width * 0.5); x < img.width; x += Math.round(img.width * 0.06)) {
    for (let y = 0; y < img.height; y += Math.round(img.height * 0.12)) {
      const d = g.getImageData(x, y, 1, 1).data;
      out.push({ x, y, hex: '#' + [d[0], d[1], d[2]].map(v => v.toString(16).padStart(2, '0')).join('') });
    }
  }
  return out;
});
fs.writeFileSync(OUT + '\\r81_sea_pixels.json', JSON.stringify({ errs, cerrs, px }, null, 2));
console.log('PIXELS ' + px.length);
console.log('ERRS ' + JSON.stringify(errs) + ' CERRS ' + JSON.stringify(cerrs));
await browser.close();
console.log('SHOT_DONE');
