// 南部边界体检：地图范围 / 行政区划并集 / 5h 等时圈 在南侧的覆盖差异
import fs from 'fs';
const rd = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const elev = rd('build/assets/elev.json');
console.log('ELEV extent lon', elev.lon_left, elev.lon_right, 'lat', elev.lat_bot, elev.lat_top,
  'grid', elev.grid_w, elev.grid_h, 'scale', elev.scale);

const reg = rd('build/assets/region.json');
console.log('units', reg.units.length, 'meta.units', (reg.meta.units || []).join('/'));
const rows = [];
for (const u of reg.units) {
  let minLat = 1e9, maxLat = -1e9, minLon = 1e9, maxLon = -1e9, pts = 0;
  for (const ring of (u.polygons || [])) for (const p of ring) {
    pts++;
    minLat = Math.min(minLat, p[1]); maxLat = Math.max(maxLat, p[1]);
    minLon = Math.min(minLon, p[0]); maxLon = Math.max(maxLon, p[0]);
  }
  rows.push({ name: u.name, rings: (u.polygons || []).length, pts, minLon, maxLon, minLat, maxLat });
}
rows.sort((a, b) => a.minLat - b.minLat);
for (const r of rows.slice(0, 8)) {
  console.log('  south-most unit', r.name, 'rings', r.rings, 'pts', r.pts,
    'lon', r.minLon.toFixed(3), r.maxLon.toFixed(3), 'lat', r.minLat.toFixed(3), r.maxLat.toFixed(3));
}
// 范围南缘处（v=1）被地图裁掉多少：统计 lat < elev.lat_bot 的点
let below = 0, total = 0;
for (const u of reg.units) for (const ring of (u.polygons || [])) for (const p of ring) {
  total++; if (p[1] < elev.lat_bot) below++;
}
console.log('region points below elev.lat_bot:', below, '/', total);

const iso = rd('build/assets/isochrone.json');
console.log('ISO target', iso.targetHours, 'origin', JSON.stringify(iso.origin));
for (const az of [120, 135, 150, 165, 180, 195, 210, 225, 240]) {
  const p = iso.polygon[az];
  console.log('  az', az, 'r_km', iso.radiusKm[az], 'lon', p[0], 'lat', p[1],
    iso.radiusKm[az] ? '' : '');
}
const south = iso.polygon.reduce((a, b) => (b[1] < a[1] ? b : a));
console.log('ISO southmost point', JSON.stringify(south));

const atlas = rd('build/assets/atlas.json');
console.log('ATLAS keys', Object.keys(atlas).join(','));
for (const k of Object.keys(atlas)) {
  const v = atlas[k];
  if (v && typeof v === 'object' && !Array.isArray(v)) console.log('  atlas.' + k, JSON.stringify(v).slice(0, 300));
  else console.log('  atlas.' + k, typeof v, Array.isArray(v) ? v.length : String(v).slice(0, 120));
}
