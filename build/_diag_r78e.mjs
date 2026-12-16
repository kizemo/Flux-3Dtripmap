// 2026-12-16 诊断：定位「深海域内仍出现浅蓝像素」的成因。
// 运行：node build\_diag_r78e.mjs
// 对每个「海闸门 ≥0.95 且四邻也 ≥0.95」的采样点，输出 mask / sea / 截图A / 背景B / 最近图钉距离，
// 用来区分：① 陆岛/公路被正确画出（允许）② 底图水色没被闸门盖住（缺陷）。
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
async function shootPair() {
  await hideDom(); await page.waitForTimeout(700);
  const a = await page.screenshot({ type: 'png' });
  await page.evaluate(() => { document.getElementById('gl').style.visibility = 'hidden'; });
  await page.waitForTimeout(700);
  const b = await page.screenshot({ type: 'png' });
  await page.evaluate(() => { document.getElementById('gl').style.visibility = ''; });
  await showDom(); await page.waitForTimeout(400);
  return { a, b };
}

const grid = [];
for (let lon = elev.lon_left + 0.05; lon < elev.lon_right - 0.05; lon += 0.12)
  for (let lat = elev.lat_bot + 0.05; lat < elev.lat_top - 0.05; lat += 0.12)
    grid.push([+lon.toFixed(3), +lat.toFixed(3)]);

async function scan(label) {
  const { a, b } = await shootPair();
  const rows = await page.evaluate(async ({ A, B, pts }) => {
    const load = src => new Promise(r => { const im = new Image(); im.onload = () => r(im); im.src = src; });
    const [ia, ib] = await Promise.all([load(A), load(B)]);
    const mkc = im => { const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
      const g = c.getContext('2d'); g.drawImage(im, 0, 0); return g.getImageData(0, 0, c.width, c.height); };
    const da = mkc(ia), db = mkc(ib), W = da.width, H = da.height;
    const avg = (d, x, y) => { let r = 0, g = 0, bl = 0, n = 0;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        const k = ((y + dy) * W + (x + dx)) * 4; r += d.data[k]; g += d.data[k + 1]; bl += d.data[k + 2]; n++; }
      return [r / n, g / n, bl / n]; };
    const pins = window.__app.pins.filter(p => p.screen && p.screen.vis).map(p => [p.screen.x, p.screen.y]);
    const pinDist = (x, y) => pins.reduce((m, q) => Math.min(m, Math.hypot(q[0] - x, q[1] - y)), 1e9);
    const out = [];
    for (const [lon, lat] of pts) {
      const sc = window.__app.projectGeo(lon, lat);
      const x = Math.round(sc.x), y = Math.round(sc.y);
      if (!sc.vis || x < 3 || y < 3 || x > W - 4 || y > H - 4) continue;
      const m = window.__app.maskAtGeo, s = window.__app.seaAtGeo;
      const nb = (f, a2, b2) => [f(a2 + 0.05, b2), f(a2 - 0.05, b2), f(a2, b2 + 0.05), f(a2, b2 - 0.05)];
      const mask = m(lon, lat), sea = s(lon, lat);
      const maskNb = nb(m, lon, lat), seaNb = nb(s, lon, lat);
      const seaMin = Math.min(sea, ...seaNb);
      const maskMax = Math.max(mask, ...maskNb);
      const deepSea = sea >= 0.95 && seaMin >= 0.95;
      const deepOut = mask >= 0.95 && Math.min(mask, ...maskNb) >= 0.95;
      const pa = avg(da, x, y), pb = avg(db, x, y);
      const diff = Math.abs(pa[0] - pb[0]) + Math.abs(pa[1] - pb[1]) + Math.abs(pa[2] - pb[2]);
      const lightBlue = pa[2] > 95 && pa[1] > 70 && pa[2] - pa[0] > 30;
      out.push({ lon, lat, x, y, mask, sea, deepSea, deepOut, pa, pb, diff, lightBlue, pd: pinDist(x, y) });
    }
    return out;
  }, { A: 'data:image/png;base64,' + a.toString('base64'), B: 'data:image/png;base64,' + b.toString('base64'), pts: grid });

  const sea = rows.filter(r => r.deepSea);
  const blue = sea.filter(r => r.lightBlue);
  const outBad = rows.filter(r => r.deepOut && r.diff > 8);
  const seaBad = sea.filter(r => r.diff > 8 && !r.lightBlue);
  const f = v => '[' + v.map(n => n.toFixed(0)).join(',') + ']';
  console.log(`\n=== ${label} === 采样 ${rows.length} / 深海域 ${sea.length} / 浅蓝 ${blue.length} / 海域其它超差 ${seaBad.length} / 圈外超差 ${outBad.length}`);
  console.log('  -- 深海域内浅蓝（按 diff 降序前 20）--');
  for (const r of [...blue].sort((p, q) => q.diff - p.diff).slice(0, 20))
    console.log(`   lon=${r.lon} lat=${r.lat} mask=${r.mask.toFixed(2)} sea=${r.sea.toFixed(2)} A=${f(r.pa)} B=${f(r.pb)} diff=${r.diff.toFixed(1)} pinDist=${r.pd.toFixed(0)}`);
  console.log('  -- 深海域内非浅蓝超差（前 12）--');
  for (const r of [...seaBad].sort((p, q) => q.diff - p.diff).slice(0, 12))
    console.log(`   lon=${r.lon} lat=${r.lat} mask=${r.mask.toFixed(2)} sea=${r.sea.toFixed(2)} A=${f(r.pa)} B=${f(r.pb)} diff=${r.diff.toFixed(1)} pinDist=${r.pd.toFixed(0)}`);
  console.log('  -- 深圈外超差（全部）--');
  for (const r of outBad)
    console.log(`   lon=${r.lon} lat=${r.lat} mask=${r.mask.toFixed(2)} sea=${r.sea.toFixed(2)} A=${f(r.pa)} B=${f(r.pb)} diff=${r.diff.toFixed(1)} pinDist=${r.pd.toFixed(0)}`);
}

await setCam({ lon: 122.0, lat: 30.6, dist: 260, pitch: 0.74, bearing: -0.35 });
await scan('近景 dist=260  lon=122.0 lat=30.6');
await setCam({ lon: (elev.lon_left + elev.lon_right) / 2, lat: (elev.lat_top + elev.lat_bot) / 2 - 0.6, dist: 1200, pitch: 0.74, bearing: -0.35 });
await scan('全景 dist=1200');
await browser.close();
