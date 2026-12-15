// 2026-12-15 出图看真实效果（Edge headless）
// 运行：node build\_shot.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\reports';
fs.mkdirSync(OUT, { recursive: true });
const elev = JSON.parse(fs.readFileSync('G:\\SH_tripmap\\build\\assets\\elev.json', 'utf8'));

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForTimeout(3000);

const setCam = async (cam) => {
  await page.evaluate(c => {
    const s = window.__app.state;
    Object.assign(s.cam, c); Object.assign(s.cur, c);
  }, cam);
  await page.waitForTimeout(1200);
};

const mid = { lon: (elev.lon_left + elev.lon_right) / 2, lat: (elev.lat_top + elev.lat_bot) / 2 };
const pano = { lon: mid.lon, lat: mid.lat - 0.6, dist: 1200, pitch: 0.74, bearing: -0.35 };

// 1) 带 UI 的默认视角（看需求1 标签 + 需求2 顶栏按钮）
await setCam({ lon: 121.0, lat: 30.9, dist: 760, pitch: 0.92, bearing: -0.42 });
await page.screenshot({ path: OUT + '\\shot_ui_760.png' });
await setCam({ lon: 121.0, lat: 30.9, dist: 300, pitch: 0.92, bearing: -0.42 });
await page.screenshot({ path: OUT + '\\shot_ui_300.png' });

// 2) 无 UI 的全景（看需求3 海域）
await page.addStyleTag({ content: '#sidebar,#legend,#topbar,#detail,#tourbar,#labels{display:none!important}' });
await page.waitForTimeout(500);
await setCam(pano);
await page.waitForTimeout(800);
await page.screenshot({ path: OUT + '\\shot_pano.png' });
await page.screenshot({ path: OUT + '\\shot_east.png', clip: { x: 860, y: 280, width: 740, height: 460 } });

// 3) 推近东海岸
await setCam({ lon: 121.9, lat: 30.3, dist: 420, pitch: 0.55, bearing: -0.6 });
await page.waitForTimeout(800);
await page.screenshot({ path: OUT + '\\shot_coast.png' });

console.log('zoomBtn=', await page.evaluate(() => document.getElementById('zoomBtn')?.textContent));
console.log('speedBtn=', await page.evaluate(() => document.getElementById('speedBtn')?.textContent));
console.log('pageErrors=', errs.length, errs.slice(0, 3));
await browser.close();
console.log('shots written to', OUT);
