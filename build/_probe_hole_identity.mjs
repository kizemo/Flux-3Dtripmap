// 界内飞地身份取证：verify_iso「遮罩 == 并集」失败的样本，是不是本轮有意回填的马鞍山空洞
// 判据：独立几何（region.json 射线法 + 图幅四边泛洪）算出「被并集完全包围的飞地」，
//       再核对页面遮罩里「并集外却未遮罩」的样本是否全部落在该飞地内；并跑一个坏样本证明判据有鉴别力。
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const LOG = ROOT + '\\build\\_probe_hole_identity.log';
const lines = [];
const say = s => { lines.push(s); console.log(s); };

const regionSpec = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\region.json', 'utf8'));
const elevSpec = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));
const LON0 = elevSpec.lon_left, LON1 = elevSpec.lon_right, LAT_TOP = elevSpec.lat_top, LAT_BOT = elevSpec.lat_bot;

const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
const latFromMercY = m => (2 * Math.atan(Math.exp(m)) - Math.PI / 2) * 180 / Math.PI;
const V0s = 0.5 - mercY(LAT_TOP) / (2 * Math.PI), V1s = 0.5 - mercY(LAT_BOT) / (2 * Math.PI);
const latAt = v => latFromMercY((0.5 - (V0s + (V1s - V0s) * v)) * 2 * Math.PI);
const lonAt = u => LON0 + (LON1 - LON0) * u;

function inPoly(lon, lat, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
    if (((yi > lat) !== (yj > lat)) && (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi)) inside = !inside;
  }
  return inside;
}
const RINGS = regionSpec.units.flatMap(u => u.polygons).map(poly => {
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  for (const p of poly) {
    if (p[0] < x0) x0 = p[0];
    if (p[0] > x1) x1 = p[0];
    if (p[1] < y0) y0 = p[1];
    if (p[1] > y1) y1 = p[1];
  }
  return { poly, x0, x1, y0, y1 };
});
const inRegion = (lon, lat) => {
  for (const r of RINGS) {
    if (lon < r.x0 || lon > r.x1 || lat < r.y0 || lat > r.y1) continue;
    if (inPoly(lon, lat, r.poly)) return true;
  }
  return false;
};
const nearBoundary = (lon, lat, d = 0.02) => {
  const c = inRegion(lon, lat);
  for (let k = 0; k < 8; k++) {
    const a = k * Math.PI / 4;
    if (inRegion(lon + d * Math.cos(a), lat + d * Math.sin(a)) !== c) return true;
  }
  return false;
};

/* ---------- 细网格：并集内外 + 从图幅四边泛洪求「被完全包围的飞地」 ---------- */
const FX = 660, FY = 510;
const t0 = Date.now();
const fine = new Uint8Array(FX * FY);
for (let iy = 0; iy < FY; iy++) {
  const lat = latAt((iy + 0.5) / FY);
  for (let ix = 0; ix < FX; ix++) fine[iy * FX + ix] = inRegion(lonAt((ix + 0.5) / FX), lat) ? 1 : 0;
}
const reach = new Uint8Array(FX * FY);
const stack = [];
for (let ix = 0; ix < FX; ix++) { stack.push(ix); stack.push((FY - 1) * FX + ix); }
for (let iy = 0; iy < FY; iy++) { stack.push(iy * FX); stack.push(iy * FX + FX - 1); }
while (stack.length) {
  const i = stack.pop();
  if (reach[i] || fine[i]) continue;
  reach[i] = 1;
  const x = i % FX, y = (i - x) / FX;
  if (x > 0) stack.push(i - 1);
  if (x < FX - 1) stack.push(i + 1);
  if (y > 0) stack.push(i - FX);
  if (y < FY - 1) stack.push(i + FX);
}
const R = 6371.0088;
const dMerY = (mercY(LAT_TOP) - mercY(LAT_BOT)) / FY;
const dLonRad = (LON1 - LON0) / FX * Math.PI / 180;
let encCells = 0, encKm2 = 0, totalKm2 = 0;
let ex0 = 1e9, ex1 = -1e9, ey0 = 1e9, ey1 = -1e9;
for (let iy = 0; iy < FY; iy++) {
  const lat = latAt((iy + 0.5) / FY);
  const cos = Math.cos(lat * Math.PI / 180);
  const cellKm2 = dMerY * R * cos * dLonRad * R * cos;
  for (let ix = 0; ix < FX; ix++) {
    const i = iy * FX + ix;
    totalKm2 += cellKm2;
    if (!fine[i] && !reach[i]) {
      encCells++;
      encKm2 += cellKm2;
      const lon = lonAt((ix + 0.5) / FX);
      if (lon < ex0) ex0 = lon;
      if (lon > ex1) ex1 = lon;
      if (lat < ey0) ey0 = lat;
      if (lat > ey1) ey1 = lat;
    }
  }
}
const cellOf = (lon, lat) => {
  const u = (lon - LON0) / (LON1 - LON0);
  const v = (0.5 - mercY(lat) / (2 * Math.PI) - V0s) / (V1s - V0s);
  const ix = Math.min(FX - 1, Math.max(0, Math.floor(u * FX)));
  const iy = Math.min(FY - 1, Math.max(0, Math.floor(v * FY)));
  return iy * FX + ix;
};
say(`extent lon[${LON0},${LON1}] lat[${LAT_BOT},${LAT_TOP}]  totalKm2=${totalKm2.toFixed(0)}  grid=${FX}x${FY} in ${Date.now() - t0}ms`);
say(`enclosed(飞地) cells=${encCells} km2=${encKm2.toFixed(0)} frac=${(encKm2 / totalKm2 * 100).toFixed(3)}%  bbox lon[${ex0.toFixed(3)},${ex1.toFixed(3)}] lat[${ey0.toFixed(3)},${ey1.toFixed(3)}]`);
say('reference: 马鞍山市面积约 4049 km2（行政区划面积，量级对照）');

/* ---------- 与 verify_iso 完全一致的 44x34 采样网格 ---------- */
const GX = 44, GY = 34;
const samples = [];
for (let iy = 0; iy < GY; iy++) {
  for (let ix = 0; ix < GX; ix++) samples.push({ lon: lonAt((ix + 0.5) / GX), lat: latAt((iy + 0.5) / GY) });
}

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
const masks = await page.evaluate(pts => pts.map(p => window.__app.maskAtGeo(p.lon, p.lat)), samples);
const region = await page.evaluate(() => window.__app.region);
await browser.close();

let near = 0, insideMasked = 0, outsideNotMasked = 0, leak = 0, badLeak = 0;
const mism = [], leaks = [];
samples.forEach((p, i) => {
  if (nearBoundary(p.lon, p.lat)) { near++; return; }
  const ins = inRegion(p.lon, p.lat);
  const masked = masks[i] > 0.5;
  const c = cellOf(p.lon, p.lat);
  const connected = !fine[c] && reach[c];       // 并集外且与图幅边缘连通 = 真正外部
  if (ins && masked) insideMasked++;
  if (!ins && !masked) {
    outsideNotMasked++;
    mism.push({ ...p, enclosed: !connected });
    if (connected) { leak++; leaks.push(p); }
  }
  if (!ins && connected) badLeak++;             // 坏样本：假设遮罩全放行（mask=0），应被判为泄漏
});
say(`region units=${region.units} rings=${region.rings} holeFilled=${region.holeFilled} outsideRatio=${region.outsideRatio}`);
say(`samples=${samples.length} edgeSkipped=${near} insideMasked=${insideMasked} outsideNotMasked=${outsideNotMasked} leak=${leak}`);
say(`bad-sample(假设遮罩全放行) leak=${badLeak}  ← 判据有鉴别力则应远大于 0`);
mism.forEach(p => say(`  mismatch lon=${p.lon.toFixed(4)} lat=${p.lat.toFixed(4)} enclosed=${p.enclosed}`));
if (leaks.length) leaks.forEach(p => say(`  LEAK lon=${p.lon.toFixed(4)} lat=${p.lat.toFixed(4)}`));
say(`errs=${JSON.stringify(errs)}`);
fs.writeFileSync(LOG, lines.join('\n') + '\n', 'utf8');
console.log('HOLE_PROBE_DONE');
