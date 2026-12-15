// 东侧海域：沿经度方向的「遮罩 / 海域场 / 实际着色」逐点对照
// 运行：node build\_probe_sea_line.mjs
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
await page.waitForTimeout(3000);

const pano = {
  lon: (elev.lon_left + elev.lon_right) / 2,
  lat: (elev.lat_top + elev.lat_bot) / 2 - 0.6,
  dist: 1200, pitch: 0.74, bearing: -0.35
};
await page.evaluate(c => {
  const s = window.__app.state;
  Object.assign(s.cam, c); Object.assign(s.cur, c);
}, pano);
await page.evaluate(() => new Promise(res => {
  const s = window.__app.state, t0 = performance.now();
  const chk = () => {
    if (Math.abs(Math.log(s.cur.dist / s.cam.dist)) < 0.002 || performance.now() - t0 > 12000) return res();
    requestAnimationFrame(chk);
  };
  chk();
}));
await page.waitForTimeout(800);

const data = await page.evaluate(async ({ ext, lines }) => {
  const a = window.__app;
  a.renderer.render(a.scene, a.camera);
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d', { willReadFrequently: true });
  g.drawImage(c, 0, 0);
  const px = (x, y) => {
    if (x < 0 || y < 0 || x >= t.width || y >= t.height) return null;
    const d = g.getImageData(Math.round(x), Math.round(y), 1, 1).data;
    return { rgb: [d[0], d[1], d[2]], a: d[3] };
  };
  // 海域场纹理（window.__SEA 是 PNG data URL）
  let seaImg = null;
  if (window.__SEA) {
    seaImg = await new Promise(res => { const i = new Image(); i.onload = () => res(i); i.src = window.__SEA; });
  }
  const seaCv = document.createElement('canvas');
  seaCv.width = seaImg.naturalWidth; seaCv.height = seaImg.naturalHeight;
  const sg = seaCv.getContext('2d', { willReadFrequently: true });
  sg.drawImage(seaImg, 0, 0);
  const sd = sg.getImageData(0, 0, seaCv.width, seaCv.height).data;
  const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
  const u0 = (ext.lon0 + 180) / 360, u1 = (ext.lon1 + 180) / 360;
  const v0 = 0.5 - mercY(ext.latTop) / (2 * Math.PI), v1 = 0.5 - mercY(ext.latBot) / (2 * Math.PI);
  const seaAt = (lon, lat) => {
    const u = ((lon + 180) / 360 - u0) / (u1 - u0);
    const v = (0.5 - mercY(lat) / (2 * Math.PI) - v0) / (v1 - v0);
    const ix = Math.min(seaCv.width - 1, Math.max(0, Math.round(u * seaCv.width)));
    const iy = Math.min(seaCv.height - 1, Math.max(0, Math.round(v * seaCv.height)));
    const i = (iy * seaCv.width + ix) * 4;
    return { r: sd[i], g: sd[i + 1], b: sd[i + 2] };
  };
  const out = [];
  for (const ln of lines) {
    const rows = [];
    for (let lon = ln.lon0; lon <= ln.lon1 + 1e-9; lon += ln.step) {
      const s = a.projectGeo(lon, ln.lat);
      const p = s.vis ? px(s.x, s.y) : null;
      rows.push({
        lon: +lon.toFixed(3),
        mask: +a.maskAtGeo(lon, ln.lat).toFixed(2),
        seaR: seaAt(lon, ln.lat).r, seaG: seaAt(lon, ln.lat).g, seaB: seaAt(lon, ln.lat).b,
        sx: s.vis ? Math.round(s.x) : null, sy: s.vis ? Math.round(s.y) : null,
        rgb: p ? p.rgb : null, alpha: p ? p.a : null
      });
    }
    out.push({ lat: ln.lat, rows });
  }
  return { out, seaSize: [seaCv.width, seaCv.height], canvas: [t.width, t.height] };
}, { ext: { lon0: elev.lon_left, lon1: elev.lon_right, latTop: elev.lat_top, latBot: elev.lat_bot },
     lines: [
       { lat: 29.60, lon0: 120.5, lon1: 123.6, step: 0.1 },
       { lat: 30.50, lon0: 120.5, lon1: 123.6, step: 0.1 },
       { lat: 31.40, lon0: 120.5, lon1: 123.6, step: 0.1 }
     ] });

console.log('sea texture size', data.seaSize, 'canvas', data.canvas);
for (const line of data.out) {
  console.log(`\n=== lat=${line.lat} (lon ↑) ===`);
  console.log('lon     mask seaR seaG seaB   sx   sy   rgb                 alpha');
  for (const r of line.rows) {
    console.log(`${String(r.lon).padEnd(7)} ${String(r.mask).padEnd(4)} ${String(r.seaR).padEnd(4)} ${String(r.seaG).padEnd(4)} ${String(r.seaB).padEnd(4)} ` +
      `${String(r.sx).padEnd(5)}${String(r.sy).padEnd(4)} ${r.rgb ? r.rgb.join(',').padEnd(19) : '-'.padEnd(19)} ${r.alpha}`);
  }
}
await browser.close();
