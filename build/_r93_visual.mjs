// r93 视觉复核：同一页面会话里出 3 张图（新默认俯视 / r92 旧默认相机 / verify_iso 采样相机）
// 用法：node build\_r93_visual.mjs
// 输出：build\_r93_shot_default.png / _r93_shot_r92cam.png / _r93_shot_iso_cam.png
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';

const elev = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));
const MID = {
  lon: (elev.lon_left + elev.lon_right) / 2,
  lat: (elev.lat_top + elev.lat_bot) / 2
};

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 200)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(3000);

const frames = (n = 30) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

const setCam = async (c) => {
  await page.evaluate(cc => {
    const s = window.__app.state;
    Object.assign(s.cam, cc); Object.assign(s.cur, cc);
  }, c);
  await frames(40);
  await page.waitForTimeout(900);
  await frames(20);
};

const shot = async (name) => {
  // SwiftShader 软件渲染下单帧很慢，截图默认 30s 超时会误杀
  await page.screenshot({ path: ROOT + '\\build\\_r93_shot_' + name + '.png', timeout: 180000, animations: 'disabled' });
  console.log('shot ' + name + ' ok');
};

const camNow = await page.evaluate(() => ({ ...window.__app.state.cam }));
console.log('default cam =', JSON.stringify(camNow));

await shot('default');                                  // r93 新默认（俯视 + 全景）

await setCam({ lon: 120.4, lat: 31.15, dist: 760, bearing: -0.42, pitch: 0.92 });
await shot('r92cam');                                   // r92 旧默认相机（斜视）

await setCam({ lon: MID.lon, lat: MID.lat, dist: 1500, pitch: 1.15, bearing: 0 });
await shot('iso_cam');                                  // verify_iso 的采样相机

console.log('pageErrors=' + errs.length + ' consoleErrors=' + cerrs.length);
await browser.close();
