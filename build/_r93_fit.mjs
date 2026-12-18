// r93：为「默认俯视 + 全景」搜一组能看全整个区域（所有景点都在视口内）的相机中心与距离
// 用法：node build\_r93_fit.mjs   →  build\_r93_fit.txt
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_r93_fit.txt';
const spots = JSON.parse(fs.readFileSync('G:/SH_tripmap/data/spots.json', 'utf8')).spots;
const LL = spots.map(s => [s.lon, s.lat]);

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2000);

async function measure(lon, lat, dist) {
  await page.evaluate(v => {
    const a = window.__app;
    for (const c of [a.state.cam, a.state.cur]) {
      c.lon = v.lon; c.lat = v.lat; c.dist = v.dist; c.bearing = -0.35; c.pitch = Math.PI / 2;
    }
  }, { lon, lat, dist });
  await page.evaluate(() => new Promise(r => {
    let i = 0; const f = () => { if (++i >= 5) r(); else requestAnimationFrame(f); }; requestAnimationFrame(f);
  }));
  await page.waitForTimeout(450);
  return await page.evaluate(pts => {
    const a = window.__app;
    const W = innerWidth, H = innerHeight;
    let minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9, out = 0, behind = 0;
    for (const [lo, la] of pts) {
      const s = a.projectGeo(lo, la);
      if (s.vis === false) { behind++; continue; }
      if (s.x < minX) minX = s.x; if (s.x > maxX) maxX = s.x;
      if (s.y < minY) minY = s.y; if (s.y > maxY) maxY = s.y;
      if (s.x < 0 || s.x > W || s.y < 0 || s.y > H) out++;
    }
    return { minX: +minX.toFixed(1), maxX: +maxX.toFixed(1), minY: +minY.toFixed(1), maxY: +maxY.toFixed(1), out, behind };
  }, LL);
}

const L = [];
L.push('候选：lon / lat / dist → 屏幕包围盒（视口 1600x950）+ 视口外景点数');
const lons = [119.53125, 119.75, 119.9155];
const lats = [30.6728, 30.9, 31.0982];
const dists = [1200, 1250, 1300, 1350, 1400];
for (const lon of lons) {
  for (const lat of lats) {
    for (const dist of dists) {
      const m = await measure(lon, lat, dist);
      const fit = m.out === 0 && m.minX > 8 && m.maxX < 1592 && m.minY > 8 && m.maxY < 942;
      L.push([lon, lat, dist].join(' / ') + ' → x[' + m.minX + ',' + m.maxX + '] y[' + m.minY + ',' + m.maxY +
        '] out=' + m.out + ' behind=' + m.behind + (fit ? '   *** 全在视口内' : ''));
    }
  }
}
fs.writeFileSync(OUT, L.join('\n'), 'utf8');
console.log(L.join('\n'));
await browser.close();
