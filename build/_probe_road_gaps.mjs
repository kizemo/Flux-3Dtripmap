// 数据层断口体检：roads.json 的折线是否首尾相接（渲染"断断续续"的第一嫌疑）
// 用法：node G:/SH_tripmap/build/_probe_road_gaps.mjs
import fs from 'node:fs';
const R = JSON.parse(fs.readFileSync('G:/SH_tripmap/build/assets/roads.json', 'utf8'));
const q = R.meta.quant || 10000;
const bin = Buffer.from(R.data, 'base64');
const dv = new DataView(bin.buffer, bin.byteOffset, bin.byteLength);
const n = bin.length;
const polys = [];           // {cls, pts:[[lon,lat],...]}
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
console.log('polylines', polys.length, 'points', polys.reduce((a, b) => a + b.pts.length, 0));

// 1) 折线长度 / 点距 / 跳变
const stepHist = {}, lenByCls = {};
let bigStep = 0, dupPts = 0, maxStep = 0;
for (const pl of polys) {
  let len = 0;
  for (let i = 1; i < pl.pts.length; i++) {
    const dx = (pl.pts[i][0] - pl.pts[i - 1][0]) * 111.32 * Math.cos(pl.pts[i][1] * Math.PI / 180);
    const dy = (pl.pts[i][1] - pl.pts[i - 1][1]) * 110.57;
    const d = Math.hypot(dx, dy);
    len += d;
    if (d < 1e-4) dupPts++;
    if (d > maxStep) maxStep = d;
    if (d > 2) bigStep++;
    const k = d < 0.05 ? '<0.05km' : d < 0.2 ? '<0.2km' : d < 1 ? '<1km' : d < 5 ? '<5km' : '>=5km';
    stepHist[k] = (stepHist[k] || 0) + 1;
  }
  (lenByCls[pl.cls] || (lenByCls[pl.cls] = [])).push(len);
}
console.log('maxStep(km)', maxStep.toFixed(3), 'steps>2km', bigStep, 'dupPts', dupPts);
console.log('stepHist', JSON.stringify(stepHist));
for (const c of Object.keys(lenByCls)) {
  const a = lenByCls[c].slice().sort((x, y) => x - y);
  const tot = a.reduce((x, y) => x + y, 0);
  const qf = f => a[Math.min(a.length - 1, Math.floor(f * a.length))].toFixed(3);
  console.log('cls', c, 'n', a.length, 'totalKm', tot.toFixed(1), 'len p10/p50/p90/max', qf(.1), qf(.5), qf(.9), a[a.length - 1].toFixed(2),
    'tiny(<0.2km)', a.filter(v => v < 0.2).length);
}

// 2) 端点连通性：每个折线端点到"别的折线"最近点的距离
const CELL = 0.01;
const key = (x, y) => Math.floor(x / CELL) + '_' + Math.floor(y / CELL);
const grid = new Map();
polys.forEach((pl, pi) => {
  for (const pt of pl.pts) {
    const k = key(pt[0], pt[1]);
    let a = grid.get(k); if (!a) grid.set(k, a = []);
    a.push([pt[0], pt[1], pi]);
  }
});
const nearOther = (x, y, self) => {
  const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
  let best = Infinity;
  for (let r = 1; r <= 6 && best === Infinity; r++) {
    for (let i = -r; i <= r; i++) for (let j = -r; j <= r; j++) {
      const a = grid.get((cx + i) + '_' + (cy + j)); if (!a) continue;
      for (const it of a) {
        if (it[2] === self) continue;
        const dx = (it[0] - x) * 111.32 * Math.cos(y * Math.PI / 180), dy = (it[1] - y) * 110.57;
        const d = Math.hypot(dx, dy); if (d < best) best = d;
      }
    }
  }
  return best;
};
const buckets = { '<0.02km': 0, '<0.05km': 0, '<0.2km': 0, '<1km': 0, '>=1km': 0, 'none(>~6km)': 0 };
const byCls = {};
let ends = 0, dangling = [];
polys.forEach((pl, pi) => {
  for (const e of [0, pl.pts.length - 1]) {
    const pt = pl.pts[e]; ends++;
    const d = nearOther(pt[0], pt[1], pi);
    const b = d < 0.02 ? '<0.02km' : d < 0.05 ? '<0.05km' : d < 0.2 ? '<0.2km' : d < 1 ? '<1km' : d === Infinity ? 'none(>~6km)' : '>=1km';
    buckets[b]++;
    const c = byCls[pl.cls] || (byCls[pl.cls] = { ends: 0, far: 0 });
    c.ends++; if (d >= 0.2) c.far++;
    if (d >= 0.2 && d !== Infinity) dangling.push([pl.cls, pt[0].toFixed(4), pt[1].toFixed(4), d.toFixed(2)]);
  }
});
console.log('endpoints', ends, JSON.stringify(buckets));
console.log('byCls', JSON.stringify(byCls));
console.log('dangling>=0.2km sample', JSON.stringify(dangling.slice(0, 25)), 'total', dangling.length);

// 3) 同一等级内部：端点最近的是否同等级（判断等级错配造成的"层级断口"）
let same = 0, diff = 0;
polys.forEach((pl, pi) => {
  for (const e of [0, pl.pts.length - 1]) {
    const pt = pl.pts[e]; const cx = Math.floor(pt[0] / CELL), cy = Math.floor(pt[1] / CELL);
    let best = Infinity, bc = null;
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      const a = grid.get((cx + i) + '_' + (cy + j)); if (!a) continue;
      for (const it of a) {
        if (it[2] === pi) continue;
        const dx = (it[0] - pt[0]) * 111.32 * Math.cos(pt[1] * Math.PI / 180), dy = (it[1] - pt[1]) * 110.57;
        const d = Math.hypot(dx, dy); if (d < best) { best = d; bc = polys[it[2]].cls; }
      }
    }
    if (best < 0.05) { if (bc === pl.cls) same++; else diff++; }
  }
});
console.log('endpoint nearest(<0.05km) sameClass', same, 'diffClass', diff);
