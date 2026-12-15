// 列出「被并集完全包围的飞地」的连通分量：面积 / 包围盒 / 质心（纯 Node 几何，不开浏览器）
import fs from 'fs';

const ROOT = 'G:\\SH_tripmap';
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

const FX = 660, FY = 510;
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
const cellKm2At = iy => {
  const cos = Math.cos(latAt((iy + 0.5) / FY) * Math.PI / 180);
  return dMerY * R * cos * dLonRad * R * cos;
};

const seen = new Uint8Array(FX * FY);
const comps = [];
for (let i = 0; i < fine.length; i++) {
  if (fine[i] || reach[i] || seen[i]) continue;
  const q = [i];
  seen[i] = 1;
  let cells = 0, km2 = 0, x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9, sx = 0, sy = 0;
  while (q.length) {
    const j = q.pop();
    const x = j % FX, y = (j - x) / FX;
    cells++;
    km2 += cellKm2At(y);
    sx += x; sy += y;
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
    const nb = [j - 1, j + 1, j - FX, j + FX];
    for (const k of nb) {
      if (k < 0 || k >= fine.length) continue;
      const kx = k % FX;
      if (Math.abs(kx - x) > 1) continue;           // 不跨行
      if (fine[k] || reach[k] || seen[k]) continue;
      seen[k] = 1;
      q.push(k);
    }
  }
  comps.push({
    cells, km2,
    lon0: lonAt(x0 / FX), lon1: lonAt((x1 + 1) / FX),
    lat0: latAt((y1 + 1) / FY), lat1: latAt(y0 / FY),
    clon: lonAt((sx / cells + 0.5) / FX), clat: latAt((sy / cells + 0.5) / FY)
  });
}
comps.sort((a, b) => b.km2 - a.km2);
const total = comps.reduce((s, c) => s + c.km2, 0);
console.log(`components=${comps.length} totalKm2=${total.toFixed(0)}`);
comps.slice(0, 12).forEach((c, i) => {
  console.log(`#${i + 1} km2=${c.km2.toFixed(1)} cells=${c.cells} lon[${c.lon0.toFixed(3)},${c.lon1.toFixed(3)}] lat[${c.lat0.toFixed(3)},${c.lat1.toFixed(3)}] centroid=${c.clon.toFixed(3)},${c.clat.toFixed(3)}`);
});
console.log('COMPONENTS_DONE');
