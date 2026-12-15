// 断口归因：瓦片是否缺失 / 断头是否聚在瓦片边界
// 用法：node G:/SH_tripmap/build/_probe_road_tiles.mjs
import fs from 'node:fs';
import path from 'node:path';
const ROOT = 'G:/SH_tripmap';
const Z = 10, N = 1 << Z;
const lon2x = lon => Math.floor((lon + 180) / 360 * N);
const lat2y = lat => Math.floor((1 - Math.log(Math.tan(lat * Math.PI / 180) + 1 / Math.cos(lat * Math.PI / 180)) / Math.PI) / 2 * N);
const x2lon = x => x / N * 360 - 180;
const y2lat = y => Math.atan(Math.sinh(Math.PI * (1 - 2 * y / N))) * 180 / Math.PI;

const E = JSON.parse(fs.readFileSync(ROOT + '/build/assets/elev.json', 'utf8'));
const m = E.meta || E;
const bbox = [m.lon_left, m.lat_bot, m.lon_right, m.lat_top];
const X0 = lon2x(bbox[0]), X1 = lon2x(bbox[2]), Y0 = lat2y(bbox[3]), Y1 = lat2y(bbox[1]);
console.log('bbox', bbox.map(v => +v.toFixed(4)), 'tile grid x', X0, '..', X1, 'y', Y0, '..', Y1,
  'expected', (X1 - X0 + 1) * (Y1 - Y0 + 1));

const dir = ROOT + '/build/cache/mvt';
const have = new Map();
if (fs.existsSync(dir)) {
  for (const f of fs.readdirSync(dir)) {
    const mm = /^(\d+)_(\d+)_(\d+)\.pbf$/.exec(f);
    if (mm) have.set(`${mm[1]}_${mm[2]}_${mm[3]}`, fs.statSync(path.join(dir, f)).size);
  }
}
console.log('cache tiles', have.size, 'z values', [...new Set([...have.keys()].map(k => k.split('_')[0]))].join(','));
const missing = [], small = [];
for (let x = X0; x <= X1; x++) for (let y = Y0; y <= Y1; y++) {
  const k = `${Z}_${x}_${y}`;
  if (!have.has(k)) missing.push(k);
  else if (have.get(k) < 2000) small.push([k, have.get(k)]);
}
console.log('missing tiles', missing.length, JSON.stringify(missing.slice(0, 40)));
console.log('tiny tiles(<2KB)', small.length, JSON.stringify(small.slice(0, 20)));

// 公路分布：每块瓦片内「起点落在其中」的折线数
const R = JSON.parse(fs.readFileSync(ROOT + '/build/assets/roads.json', 'utf8'));
const q = R.meta.quant || 10000;
const bin = Buffer.from(R.data, 'base64');
const dv = new DataView(bin.buffer, bin.byteOffset, bin.byteLength);
const polys = [];
let p = 0;
while (p + 12 <= bin.length) {
  const ci = dv.getUint16(p, true), cnt = dv.getUint16(p + 2, true);
  let qx = dv.getInt32(p + 4, true), qy = dv.getInt32(p + 8, true); p += 12;
  const pts = [[qx / q, qy / q]];
  for (let i = 1; i < cnt && p + 4 <= bin.length; i++) { qx += dv.getInt16(p, true); qy += dv.getInt16(p + 2, true); p += 4; pts.push([qx / q, qy / q]); }
  polys.push({ cls: (R.meta.classes || [])[ci] || 'secondary', pts });
}
const per = new Map();
for (const pl of polys) {
  const k = `${Z}_${lon2x(pl.pts[0][0])}_${lat2y(pl.pts[0][1])}`;
  per.set(k, (per.get(k) || 0) + 1);
}
const emptyTiles = [];
for (let x = X0; x <= X1; x++) for (let y = Y0; y <= Y1; y++) {
  const k = `${Z}_${x}_${y}`;
  if (!per.get(k)) emptyTiles.push([k, have.get(k) || -1]);
}
console.log('tiles with zero road starts', emptyTiles.length, JSON.stringify(emptyTiles.slice(0, 30)));

// 断头到瓦片边界的距离分布
const km = (a, b) => Math.hypot((a[0] - b[0]) * 111.32 * Math.cos((a[1] + b[1]) / 2 * Math.PI / 180), (a[1] - b[1]) * 110.57);
const CELL = 0.02, key = (x, y) => Math.floor(x / CELL) + '_' + Math.floor(y / CELL);
const grid = new Map();
polys.forEach((pl, pi) => { for (let i = 0; i < pl.pts.length - 1; i++) {
  const a = pl.pts[i], b = pl.pts[i + 1];
  for (let x = Math.floor(Math.min(a[0], b[0]) / CELL); x <= Math.floor(Math.max(a[0], b[0]) / CELL); x++)
    for (let y = Math.floor(Math.min(a[1], b[1]) / CELL); y <= Math.floor(Math.max(a[1], b[1]) / CELL); y++) {
      const k = x + '_' + y; let arr = grid.get(k); if (!arr) grid.set(k, arr = []); arr.push(pi, i);
    } } });
const segDist = (pt, pi, i) => { const pl = polys[pi], a = pl.pts[i], b = pl.pts[i + 1], cos = Math.cos(pt[1] * Math.PI / 180);
  const ax = a[0] * 111.32 * cos, ay = a[1] * 110.57, bx = b[0] * 111.32 * cos, by = b[1] * 110.57, px = pt[0] * 111.32 * cos, py = pt[1] * 110.57;
  const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy; let t = L2 > 0 ? ((px - ax) * dx + (py - ay) * dy) / L2 : 0; t = t < 0 ? 0 : t > 1 ? 1 : t;
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy)); };
const nearest = (pt, self) => { const cx = Math.floor(pt[0] / CELL), cy = Math.floor(pt[1] / CELL); let best = Infinity;
  for (let r = 0; r <= 3 && best === Infinity; r++) for (let i = -r; i <= r; i++) for (let j = -r; j <= r; j++) {
    if (Math.max(Math.abs(i), Math.abs(j)) !== r) continue; const arr = grid.get((cx + i) + '_' + (cy + j)); if (!arr) continue;
    for (let k = 0; k < arr.length; k += 2) { if (arr[k] === self) continue; const d = segDist(pt, arr[k], arr[k + 1]); if (d < best) best = d; } }
  return best; };
const tileEdgeKm = pt => {            // 到最近瓦片边界线的距离
  const fx = (pt[0] + 180) / 360 * N, fy = (1 - Math.log(Math.tan(pt[1] * Math.PI / 180) + 1 / Math.cos(pt[1] * Math.PI / 180)) / Math.PI) / 2 * N;
  const dx = Math.min(fx - Math.floor(fx), Math.ceil(fx) - fx) / N * 360 * 111.32 * Math.cos(pt[1] * Math.PI / 180);
  const yA = y2lat(Math.floor(fy)), yB = y2lat(Math.ceil(fy));
  const dy = Math.min(Math.abs(pt[1] - yA), Math.abs(pt[1] - yB)) * 110.57;
  return Math.min(dx, dy);
};
const hist = { '<0.5km': 0, '0.5-2km': 0, '2-5km': 0, '>=5km': 0 }, histAll = { '<0.5km': 0, '0.5-2km': 0, '2-5km': 0, '>=5km': 0 };
let far = 0, farOnEdge = 0, conn = 0, connOnEdge = 0;
polys.forEach((pl, pi) => { for (const e of [0, pl.pts.length - 1]) {
  const pt = pl.pts[e];
  const cos = Math.cos(pt[1] * Math.PI / 180);
  const ek = Math.min((pt[0] - bbox[0]) * 111.32 * cos, (bbox[2] - pt[0]) * 111.32 * cos, (pt[1] - bbox[1]) * 110.57, (bbox[3] - pt[1]) * 110.57);
  if (ek < 3) continue;                                 // 只看内部
  const d = nearest(pt, pi), te = tileEdgeKm(pt);
  const b = te < 0.5 ? '<0.5km' : te < 2 ? '0.5-2km' : te < 5 ? '2-5km' : '>=5km';
  histAll[b]++;
  if (d >= 0.3) { far++; hist[b]++; if (te < 0.5) farOnEdge++; }
  else { conn++; if (te < 0.5) connOnEdge++; }
} });
console.log('interior endpoints: connected', conn, '(onTileEdge', connOnEdge + ')', ' far>=0.3km', far, '(onTileEdge', farOnEdge + ')');
console.log('far  by tileEdgeDist', JSON.stringify(hist));
console.log('all  by tileEdgeDist', JSON.stringify(histAll));
