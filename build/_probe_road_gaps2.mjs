// 数据层断口体检 v2：端点到「别的折线线段」的最近距离（区分区域边界断头 vs 内部真断口）
// 用法：node G:/SH_tripmap/build/_probe_road_gaps2.mjs
import fs from 'node:fs';
const R = JSON.parse(fs.readFileSync('G:/SH_tripmap/build/assets/roads.json', 'utf8'));
const q = R.meta.quant || 10000;
const bin = Buffer.from(R.data, 'base64');
const dv = new DataView(bin.buffer, bin.byteOffset, bin.byteLength);
const n = bin.length;
const polys = [];
let p = 0;
while (p + 12 <= n) {
  const ci = dv.getUint16(p, true), cnt = dv.getUint16(p + 2, true);
  let qx = dv.getInt32(p + 4, true), qy = dv.getInt32(p + 8, true);
  p += 12;
  const cls = (R.meta.classes || [])[ci] || 'secondary';
  const pts = [[qx / q, qy / q]];
  for (let i = 1; i < cnt && p + 4 <= n; i++) {
    qx += dv.getInt16(p, true); qy += dv.getInt16(p + 2, true); p += 4;
    pts.push([qx / q, qy / q]);
  }
  polys.push({ cls, pts });
}
// 范围（从高程网格 meta 读）
const E = JSON.parse(fs.readFileSync('G:/SH_tripmap/build/assets/elev.json', 'utf8'));
const meta = E.meta || E;
const LON0 = meta.lon_left, LON1 = meta.lon_right, LAT_T = meta.lat_top, LAT_B = meta.lat_bot;
console.log('bbox', LON0, LON1, LAT_B, LAT_T, 'polys', polys.length);

const km = (a, b) => Math.hypot((a[0] - b[0]) * 111.32 * Math.cos((a[1] + b[1]) / 2 * Math.PI / 180), (a[1] - b[1]) * 110.57);
const CELL = 0.02;                                   // ~2 km 网格
const key = (x, y) => Math.floor(x / CELL) + '_' + Math.floor(y / CELL);
// 每格登记线段（按线段中点入格，长段跨格用包围盒登记）
const grid = new Map();
polys.forEach((pl, pi) => {
  for (let i = 0; i < pl.pts.length - 1; i++) {
    const a = pl.pts[i], b = pl.pts[i + 1];
    const x0 = Math.floor(Math.min(a[0], b[0]) / CELL), x1 = Math.floor(Math.max(a[0], b[0]) / CELL);
    const y0 = Math.floor(Math.min(a[1], b[1]) / CELL), y1 = Math.floor(Math.max(a[1], b[1]) / CELL);
    for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) {
      const k = x + '_' + y; let arr = grid.get(k); if (!arr) grid.set(k, arr = []);
      arr.push(pi, i);
    }
  }
});
const segDist = (pt, pi, i) => {                      // 点到线段距离（km）
  const pl = polys[pi], a = pl.pts[i], b = pl.pts[i + 1];
  const cos = Math.cos(pt[1] * Math.PI / 180);
  const ax = a[0] * 111.32 * cos, ay = a[1] * 110.57, bx = b[0] * 111.32 * cos, by = b[1] * 110.57;
  const px = pt[0] * 111.32 * cos, py = pt[1] * 110.57;
  const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
  let t = L2 > 0 ? ((px - ax) * dx + (py - ay) * dy) / L2 : 0; t = t < 0 ? 0 : t > 1 ? 1 : t;
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
};
const nearestSeg = (pt, self, sameClsOnly) => {
  const cx = Math.floor(pt[0] / CELL), cy = Math.floor(pt[1] / CELL);
  let best = Infinity;
  for (let r = 0; r <= 3 && best === Infinity; r++) {
    for (let i = -r; i <= r; i++) for (let j = -r; j <= r; j++) {
      if (Math.max(Math.abs(i), Math.abs(j)) !== r) continue;
      const arr = grid.get((cx + i) + '_' + (cy + j)); if (!arr) continue;
      for (let k = 0; k < arr.length; k += 2) {
        const pi = arr[k], si = arr[k + 1];
        if (pi === self) continue;
        if (sameClsOnly && polys[pi].cls !== polys[self].cls) continue;
        const d = segDist(pt, pi, si); if (d < best) best = d;
      }
    }
  }
  return best;
};
const edgeKm = pt => {                                // 到范围 bbox 边的距离（km）
  const cos = Math.cos(pt[1] * Math.PI / 180);
  return Math.min((pt[0] - LON0) * 111.32 * cos, (LON1 - pt[0]) * 111.32 * cos,
                  (pt[1] - LAT_B) * 110.57, (LAT_T - pt[1]) * 110.57);
};
const B = { '<0.03': 0, '0.03-0.1': 0, '0.1-0.3': 0, '0.3-1': 0, '1-3': 0, '>=3': 0, 'none': 0 };
const Binner = { '<0.03': 0, '0.03-0.1': 0, '0.1-0.3': 0, '0.3-1': 0, '1-3': 0, '>=3': 0, 'none': 0 };
const byCls = {}; let ends = 0, interiorFar = 0; const farSamples = [];
polys.forEach((pl, pi) => {
  for (const e of [0, pl.pts.length - 1]) {
    const pt = pl.pts[e]; ends++;
    const d = nearestSeg(pt, pi, false);
    const b = d === Infinity ? 'none' : d < 0.03 ? '<0.03' : d < 0.1 ? '0.03-0.1' : d < 0.3 ? '0.1-0.3' : d < 1 ? '0.3-1' : d < 3 ? '1-3' : '>=3';
    B[b]++;
    const ek = edgeKm(pt);
    const c = byCls[pl.cls] || (byCls[pl.cls] = { ends: 0, conn: 0, far: 0, interiorFar: 0 });
    c.ends++; if (d < 0.1) c.conn++; if (d >= 0.3) c.far++;
    if (ek > 3) {                                     // 离 bbox 边 3 km 以上才算"内部"
      Binner[b]++;
      if (d >= 0.3) { c.interiorFar++; interiorFar++;
        if (farSamples.length < 30) farSamples.push([pl.cls, +pt[0].toFixed(4), +pt[1].toFixed(4), +d.toFixed(2)]); }
    }
  }
});
console.log('endpoints', ends);
console.log('ALL   ', JSON.stringify(B));
console.log('INNER ', JSON.stringify(Binner), ' interiorFar(>=0.3km) =', interiorFar);
console.log('byCls ', JSON.stringify(byCls));
console.log('interior far samples', JSON.stringify(farSamples));

// 最长单段（判断是否有异常跳变）
const steps = [];
polys.forEach((pl, pi) => { for (let i = 0; i < pl.pts.length - 1; i++) steps.push([km(pl.pts[i], pl.pts[i + 1]), pl.cls, pi, i]); });
steps.sort((a, b) => b[0] - a[0]);
console.log('top steps', JSON.stringify(steps.slice(0, 12).map(s => [+s[0].toFixed(2), s[1], polys[s[2]].pts[s[3]].map(v => +v.toFixed(3))])));
console.log('steps>10km', steps.filter(s => s[0] > 10).length, 'steps>5km', steps.filter(s => s[0] > 5).length);
