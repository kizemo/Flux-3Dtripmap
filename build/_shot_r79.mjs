// r79 诊断截图：跨海公路 / 宁海湾 / 乐清湾（只留 WebGL 画布）
// 运行：node build\_shot_r79.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';
import path from 'path';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const OUT = path.join(ROOT, 'build', '_shots');
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(3000);

const setCam = async (cam) => {
  await page.evaluate(c => { const s = window.__app.state; Object.assign(s.cam, c); Object.assign(s.cur, c); }, cam);
  await page.waitForTimeout(2200);
};
const hideDom = () => page.evaluate(() => {
  const gl = document.getElementById('gl');
  document.querySelectorAll('body *').forEach(el => {
    if (el === gl || gl.contains(el) || el.contains(gl)) return;
    el.style.visibility = 'hidden';
  });
});

const shots = [
  ['zhoushan', { lon: 121.95, lat: 30.05, dist: 110, pitch: 0.80, bearing: 0 }],
  ['donghai', { lon: 121.95, lat: 30.75, dist: 110, pitch: 0.80, bearing: 0 }],
  ['hangzhoubay', { lon: 121.15, lat: 30.35, dist: 140, pitch: 0.80, bearing: 0 }],
  ['xiangshan', { lon: 121.62, lat: 29.50, dist: 130, pitch: 0.80, bearing: 0 }],
  ['yueqing', { lon: 121.15, lat: 28.20, dist: 130, pitch: 0.80, bearing: 0 }],
  ['chongming', { lon: 121.60, lat: 31.55, dist: 140, pitch: 0.80, bearing: 0 }],
];
for (const [name, cam] of shots) {
  await setCam(cam);
  await hideDom();
  await page.waitForTimeout(600);
  const f = path.join(OUT, `r79_${name}.png`);
  fs.writeFileSync(f, await page.screenshot({ type: 'png' }));
  console.log('saved', f, fs.statSync(f).size);
}
console.log('pageErrors=' + errs.length, errs.slice(0, 3));
await browser.close();
