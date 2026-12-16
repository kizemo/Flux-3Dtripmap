// 2026-12-16 诊断：把两个「圈外微弱超差点」周围的 A-B 差分打成 ASCII 图，判断是线（道路）还是团（图钉/光晕）。
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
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
const showDom = () => page.evaluate(() => { document.querySelectorAll('body *').forEach(el => { el.style.visibility = ''; }); });

await setCam({ lon: (elev.lon_left + elev.lon_right) / 2, lat: (elev.lat_top + elev.lat_bot) / 2 - 0.6,
               dist: 1200, pitch: 0.74, bearing: -0.35 });
await hideDom(); await page.waitForTimeout(700);
const a = await page.screenshot({ type: 'png' });
await page.evaluate(() => { document.getElementById('gl').style.visibility = 'hidden'; });
await page.waitForTimeout(700);
const b = await page.screenshot({ type: 'png' });
await page.evaluate(() => { document.getElementById('gl').style.visibility = ''; });
await showDom();

const pts = [[116.914, 30.662], [117.514, 29.582]];
const res = await page.evaluate(async ({ A, B, pts }) => {
  const load = src => new Promise(r => { const im = new Image(); im.onload = () => r(im); im.src = src; });
  const [ia, ib] = await Promise.all([load(A), load(B)]);
  const mkc = im => { const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0); return g.getImageData(0, 0, c.width, c.height); };
  const da = mkc(ia), db = mkc(ib), W = da.width;
  const pins = window.__app.pins.filter(p => p.screen && p.screen.vis).map(p => [p.screen.x, p.screen.y]);
  const out = [];
  for (const [lon, lat] of pts) {
    const sc = window.__app.projectGeo(lon, lat);
    const cx = Math.round(sc.x), cy = Math.round(sc.y);
    const R = 14, rows = [];
    for (let y = cy - R; y <= cy + R; y++) {
      let line = '';
      for (let x = cx - R; x <= cx + R; x++) {
        const k = (y * W + x) * 4;
        const d = Math.abs(da.data[k] - db.data[k]) + Math.abs(da.data[k + 1] - db.data[k + 1]) + Math.abs(da.data[k + 2] - db.data[k + 2]);
        line += d < 3 ? '.' : d < 10 ? ':' : d < 25 ? 'o' : d < 80 ? 'O' : '#';
      }
      rows.push(line);
    }
    const near = pins.map(q => Math.hypot(q[0] - cx, q[1] - cy)).sort((p, q) => p - q).slice(0, 3).map(v => v.toFixed(0));
    out.push({ lon, lat, cx, cy, rows, near, mask: window.__app.maskAtGeo(lon, lat), sea: window.__app.seaAtGeo(lon, lat) });
  }
  return out;
}, { A: 'data:image/png;base64,' + a.toString('base64'), B: 'data:image/png;base64,' + b.toString('base64'), pts });

for (const r of res) {
  console.log(`\nlon=${r.lon} lat=${r.lat}  screen=(${r.cx},${r.cy})  mask=${r.mask.toFixed(2)} sea=${r.sea.toFixed(2)}  最近图钉 px=${r.near.join('/')}`);
  console.log(r.rows.join('\n'));
}
await browser.close();
