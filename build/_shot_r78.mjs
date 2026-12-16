// 2026-12-16 诊断：把只留 WebGL 画布的截图落盘，肉眼确认圈外 / 海域是否还有残留。
// 运行：node build\_shot_r78.mjs   → build\_shots\*.png
import { chromium } from 'playwright-core';
import fs from 'fs';
import path from 'path';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const OUT = path.join(ROOT, 'build', '_shots');
fs.mkdirSync(OUT, { recursive: true });
const elev = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForTimeout(3500);

const setCam = async (cam) => {
  await page.evaluate(c => { const s = window.__app.state; Object.assign(s.cam, c); Object.assign(s.cur, c); }, cam);
  await page.waitForTimeout(2500);
};
const hideDom = () => page.evaluate(() => {
  const gl = document.getElementById('gl');
  document.querySelectorAll('body *').forEach(el => {
    if (el === gl || gl.contains(el) || el.contains(gl)) return;
    el.style.visibility = 'hidden';
  });
});

const pano = { lon: (elev.lon_left + elev.lon_right) / 2, lat: (elev.lat_top + elev.lat_bot) / 2 - 0.6,
               dist: 1200, pitch: 0.74, bearing: -0.35 };
const shots = [
  ['pano', pano],
  ['near', { lon: 122.0, lat: 30.6, dist: 260, pitch: 0.74, bearing: -0.35 }],
];
for (const [name, cam] of shots) {
  await setCam(cam);
  await hideDom();
  await page.waitForTimeout(800);
  const f = path.join(OUT, `r78_${name}_canvas.png`);
  fs.writeFileSync(f, await page.screenshot({ type: 'png' }));
  console.log('saved', f);
}
await browser.close();
