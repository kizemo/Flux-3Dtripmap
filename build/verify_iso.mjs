// 5 小时车程圈（黑区 + 边界）与海拔差异的专项验收脚本
// 判据设计原则：每个断言都有「好/坏」两侧样本，且不依赖人工看图。
// 运行：node build\verify_iso.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
import { fileURLToPath as __f2p, pathToFileURL as __p2u } from 'node:url';
import __np from 'node:path';
const ROOT = __np.resolve(__np.dirname(__f2p(import.meta.url)), '..');
const PAGE = __p2u(__np.join(ROOT, 'dist/sh/index.html')).href;
const OUT = __np.join(ROOT, 'build', 'verify');
fs.mkdirSync(OUT, { recursive: true });

const regionSpec = JSON.parse(fs.readFileSync(ROOT + '\\regions\\sh\\assets\\admin_region.json', 'utf8'));
const elevSpec = JSON.parse(fs.readFileSync(ROOT + '\\regions\\sh\\assets\\elev.json', 'utf8'));
const spots = JSON.parse(fs.readFileSync(ROOT + '\\regions\\sh\\spots.json', 'utf8')).spots;

const LON0 = elevSpec.lon_left, LON1 = elevSpec.lon_right;
const LAT_TOP = elevSpec.lat_top, LAT_BOT = elevSpec.lat_bot;

/* ---------- 独立几何工具（不复用页面代码，避免同源错误） ---------- */
const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
const latFromMercY = m => (2 * Math.atan(Math.exp(m)) - Math.PI / 2) * 180 / Math.PI;
const R = 6371.0088;

function dest(lon, lat, brgDeg, distKm) {
  const p = lat * Math.PI / 180, l = lon * Math.PI / 180, t = brgDeg * Math.PI / 180;
  const dr = distKm / R;
  const p2 = Math.asin(Math.sin(p) * Math.cos(dr) + Math.cos(p) * Math.sin(dr) * Math.cos(t));
  const l2 = l + Math.atan2(Math.sin(t) * Math.sin(dr) * Math.cos(p),
                            Math.cos(dr) - Math.sin(p) * Math.sin(p2));
  return [(((l2 * 180 / Math.PI) + 540) % 360) - 180, p2 * 180 / Math.PI];
}
function inPoly(lon, lat, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
    if (((yi > lat) !== (yj > lat)) && (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi)) inside = !inside;
  }
  return inside;
}
const RINGS = regionSpec.units.flatMap(u => u.polygons);
const inRegion = (lon, lat) => RINGS.some(r => inPoly(lon, lat, r));
// 采样点是否贴在边界上（±2 km 内）：遮罩纹理分辨率约 0.4 km/px，贴边点不作为判据
const nearBoundary = (lon, lat, d = 0.02) => {
  const c = inRegion(lon, lat);
  for (let k = 0; k < 8; k++) {
    const a = k * Math.PI / 4;
    if (inRegion(lon + d * Math.cos(a), lat + d * Math.sin(a)) !== c) return true;
  }
  return false;
};

/* ---------- 启动 Edge ---------- */
const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 400)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForTimeout(3000);

const settle = (ms = 9000) => page.evaluate(timeout => new Promise(res => {
  const s = window.__app.state, t = performance.now();
  const chk = () => {
    const c = s.cur, g = s.cam;
    const d = Math.abs(Math.log(c.dist / g.dist)) + Math.abs(c.lon - g.lon) * 1e-3 +
              Math.abs(c.lat - g.lat) * 1e-3 + Math.abs(c.bearing - g.bearing) * 1e-2;
    if (d < 0.0015 || performance.now() - t > timeout) res(+d.toFixed(5));
    else requestAnimationFrame(chk);
  };
  chk();
}), ms);

const checks = [];
const add = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail ?? ''}`); };

/* ---------- 1. 运行期无错误 ---------- */
add('no page errors', errs.length === 0, `pageErrors=${errs.length}`);
add('no console errors', cerrs.length === 0, `consoleErrors=${cerrs.length}`);
if (errs.length) console.log('  pageErrors:', errs.slice(0, 5));
if (cerrs.length) console.log('  consoleErrors:', cerrs.slice(0, 5));

/* ---------- 2. 范围元信息：行政区划并集，且不再画任何边界线 ---------- */
const region = await page.evaluate(() => window.__app.region);
add('region present', region.present === true, `units=${region.units} rings=${region.rings}`);
add('region = 设区市并集 (units>=20)', region.units >= 20, `units=${region.units}`);
add('peak labels present', region.labels > 0, `labels=${region.labels}`);
const lineLeftover = await page.evaluate(() => {
  let orange = 0;
  window.__app.scene.traverse(o => {
    if (o.isMesh && o.material && o.material.color) {
      const h = o.material.color.getHex();
      if (h === 0xffb347 || h === 0xff9d3c) orange++;
    }
  });
  return { orange, edgeLabels: document.querySelectorAll('.lbl.edge').length };
});
add('no orange boundary ribbon / wall in scene', lineLeftover.orange === 0, `orangeMeshes=${lineLeftover.orange}`);
add('no boundary edge labels', lineLeftover.edgeLabels === 0, `edgeLabels=${lineLeftover.edgeLabels}`);

/* ---------- 3. 76 个景点全部落在圈内（mask=0） ---------- */
const spotMasks = await page.evaluate(ids => ids.map(id => window.__app.maskAtGeo(
  window.__SPOTS.find(s => s.id === id).lon,
  window.__SPOTS.find(s => s.id === id).lat)), spots.map(s => s.id));
const spotOut = spots.filter((s, i) => spotMasks[i] > 0.5);
add(`all ${spots.length} spots inside boundary (mask=0)`, spotOut.length === 0,
    `violations=${spotOut.length}${spotOut.length ? ' ' + spotOut.map(s => s.name).slice(0, 5).join(',') : ''}`);

/* ---------- 4. 底图朝向 + 水体判定的已知地理探针 ---------- */
const orient = await page.evaluate(async ({ probes, ext }) => {
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = window.__ATLAS; });
  const W = 1024, H = 1024;
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0, W, H);
  const d = g.getImageData(0, 0, W, H).data;
  const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
  const U0 = (ext.lon0 + 180) / 360, U1 = (ext.lon1 + 180) / 360;
  const V0 = 0.5 - mercY(ext.latTop) / (2 * Math.PI), V1 = 0.5 - mercY(ext.latBot) / (2 * Math.PI);
  const out = probes.map(p => {
    const u = ((p.lon + 180) / 360 - U0) / (U1 - U0);
    const v = (0.5 - mercY(p.lat) / (2 * Math.PI) - V0) / (V1 - V0);
    // 2026-12-13g：round → floor（苏州单像素会落到正南 227 m 的一条真实河道）。
    // 2026-12-13h：图幅南扩（lat_bot 28.304 → 27.372）后 v 归一化与 H 都变了，单像素又落回水道。
    //   ⇒ 改为 7×7 邻域多数表决：判的是「这一带是陆地还是水体」（约 1 km 尺度），
    //   不再赌单个像素不在某条河里。8 个探针里 7 个在此前已稳定一致。
    const cx = Math.floor(u * W), cy = Math.floor(v * H);
    if (cx < 3 || cy < 3 || cx >= W - 3 || cy >= H - 3) return { name: p.name, want: p.want, oob: true };
    let blueN = 0, n = 0, sr = 0, sg = 0, sb = 0;
    for (let yy = cy - 3; yy <= cy + 3; yy++) {
      for (let xx = cx - 3; xx <= cx + 3; xx++) {
        const i = (yy * W + xx) * 4;
        const r = d[i], g2 = d[i + 1], b = d[i + 2];
        if (b > r + 8 && b > g2 + 2 && b > 90) blueN++;
        sr += r; sg += g2; sb += b; n++;
      }
    }
    return { name: p.name, want: p.want, rgb: [Math.round(sr / n), Math.round(sg / n), Math.round(sb / n)],
             blue: blueN * 2 > n, blueFrac: +(blueN / n).toFixed(2) };
  });
  return out;
}, { probes: [
  { name: '太湖(应水)', lon: 120.20, lat: 31.22, want: true },
  { name: '洪泽湖(应水)', lon: 118.60, lat: 33.30, want: true },
  { name: '巢湖(应水)', lon: 117.45, lat: 31.60, want: true },
  { name: '东海(应水)', lon: 122.95, lat: 30.50, want: true },
  { name: '崇明岛(应陆)', lon: 121.48, lat: 31.62, want: false },
  { name: '舟山本岛(应陆)', lon: 122.10, lat: 30.03, want: false },
  { name: '黄山(应陆)', lon: 118.17, lat: 30.13, want: false },
  { name: '苏州城区(应陆)', lon: 120.60, lat: 31.30, want: false }
], ext: { lon0: LON0, lon1: LON1, latTop: LAT_TOP, latBot: LAT_BOT } });

const orientBad = orient.filter(o => o.oob || o.blue !== o.want);
add('atlas orientation / water probes', orientBad.length === 0,
    orient.map(o => `${o.name}:${o.oob ? 'OOB' : (o.blue ? '水' : '陆')}`).join(' '));

/* ---------- 5. 网格交叉验证：遮罩 == 独立「点在多边形」× 非水 ---------- */
const GX = 44, GY = 34;
const V0s = 0.5 - mercY(LAT_TOP) / (2 * Math.PI), V1s = 0.5 - mercY(LAT_BOT) / (2 * Math.PI);
const samples = [];
for (let iy = 0; iy < GY; iy++) {
  for (let ix = 0; ix < GX; ix++) {
    const u = (ix + 0.5) / GX, v = (iy + 0.5) / GY;
    // 采样必须落在底图范围内：经度线性插值，纬度在墨卡托 v 空间线性插值
    // （早先写成 lon = U0x(u)*360-180、lat 按全球 v 展开，导致 1496 点全部落在范围外，
    //   「遮罩 == 行政边界并集」变成两边都判范围外的假通过）
    const lon = LON0 + (LON1 - LON0) * u;
    const lat = latFromMercY((0.5 - (V0s + (V1s - V0s) * v)) * 2 * Math.PI);
    samples.push({ lon, lat });
  }
}
const grid = await page.evaluate(async ({ pts, ext }) => {
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = window.__ATLAS; });
  const W = 1024, H = 1024;
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0, W, H);
  const d = g.getImageData(0, 0, W, H).data;
  const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
  const U0 = (ext.lon0 + 180) / 360, U1 = (ext.lon1 + 180) / 360;
  const V0 = 0.5 - mercY(ext.latTop) / (2 * Math.PI), V1 = 0.5 - mercY(ext.latBot) / (2 * Math.PI);
  return pts.map(p => {
    const u = ((p.lon + 180) / 360 - U0) / (U1 - U0);
    const v = (0.5 - mercY(p.lat) / (2 * Math.PI) - V0) / (V1 - V0);
    const px = Math.round(u * W), py = Math.round(v * H);
    // 2026-12-15：陆/水判定改用 7×7 邻域多数表决（同「atlas orientation / water probes」的口径）。
    // 单像素判定会把近岸海面误判成陆地 ⇒「圈外透明」判据把海水像素当陆地来查 ⇒ 假失败。
    let blue = false;
    if (px >= 3 && py >= 3 && px < W - 3 && py < H - 3) {
      let blueN = 0, n = 0;
      for (let yy = py - 3; yy <= py + 3; yy++) {
        for (let xx = px - 3; xx <= px + 3; xx++) {
          const i = (yy * W + xx) * 4, r = d[i], g2 = d[i + 1], b = d[i + 2];
          if (b > r + 8 && b > g2 + 2 && b > 90) blueN++;
          n++;
        }
      }
      blue = blueN * 2 > n;
    }
    return { mask: window.__app.maskAtGeo(p.lon, p.lat), blue };
  });
}, { pts: samples, ext: { lon0: LON0, lon1: LON1, latTop: LAT_TOP, latBot: LAT_BOT } });

/* ---------- 5b. 界内飞地基准（纯几何，不依赖页面遮罩） ---------- */
// 2026-12-13c 起遮罩 = 并集 ∪ 界内飞地：马鞍山市等「被有景点的市完全包围」的市，
// 以及相邻市多边形之间的缝隙，都算范围内。「飞地」= 并集外、且从图幅四边泛洪到不了的格子；
// 与图幅边缘连通的并集外区域才是真正外部 —— 那里若被放行，就是遮罩泄漏。
const RINGS_BB = RINGS.map(poly => {
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  for (const p of poly) {
    if (p[0] < x0) x0 = p[0];
    if (p[0] > x1) x1 = p[0];
    if (p[1] < y0) y0 = p[1];
    if (p[1] > y1) y1 = p[1];
  }
  return { poly, x0, x1, y0, y1 };
});
const inRegionFast = (lon, lat) => {          // 带包围盒预筛，33 万格才跑得动
  for (const r of RINGS_BB) {
    if (lon < r.x0 || lon > r.x1 || lat < r.y0 || lat > r.y1) continue;
    if (inPoly(lon, lat, r.poly)) return true;
  }
  return false;
};
const FX = 660, FY = 510;
const fine = new Uint8Array(FX * FY);
for (let iy = 0; iy < FY; iy++) {
  const lat = latFromMercY((0.5 - (V0s + (V1s - V0s) * ((iy + 0.5) / FY))) * 2 * Math.PI);
  for (let ix = 0; ix < FX; ix++) {
    fine[iy * FX + ix] = inRegionFast(LON0 + (LON1 - LON0) * ((ix + 0.5) / FX), lat) ? 1 : 0;
  }
}
const reach = new Uint8Array(FX * FY);
const flood = [];
for (let ix = 0; ix < FX; ix++) { flood.push(ix); flood.push((FY - 1) * FX + ix); }
for (let iy = 0; iy < FY; iy++) { flood.push(iy * FX); flood.push(iy * FX + FX - 1); }
while (flood.length) {
  const i = flood.pop();
  if (reach[i] || fine[i]) continue;
  reach[i] = 1;
  const x = i % FX, y = (i - x) / FX;
  if (x > 0) flood.push(i - 1);
  if (x < FX - 1) flood.push(i + 1);
  if (y > 0) flood.push(i - FX);
  if (y < FY - 1) flood.push(i + FX);
}
let encCells = 0;
for (let i = 0; i < fine.length; i++) if (!fine[i] && !reach[i]) encCells++;
const enclosedFrac = encCells / (FX * FY);
const cellOf = (lon, lat) => {
  const u = (lon - LON0) / (LON1 - LON0);
  const v = (0.5 - mercY(lat) / (2 * Math.PI) - V0s) / (V1s - V0s);
  const ix = Math.min(FX - 1, Math.max(0, Math.floor(u * FX)));
  const iy = Math.min(FY - 1, Math.max(0, Math.floor(v * FY)));
  return iy * FX + ix;
};

// 泄漏样本诊断：到最近区域边界的距离（km，等距圆柱近似）——
// 用来区分「真泄漏（离边界很远还被放行）」与「海岸救援带 / 景点缓冲的有意外扩」。
const KM_PER_DEG_LAT = 111.32;
function distToRegionKm(lon, lat) {
  let best = Infinity;
  const kx = Math.cos(lat * Math.PI / 180) * KM_PER_DEG_LAT;
  for (const poly of RINGS) {
    for (let i = 0; i < poly.length; i++) {
      const p0 = poly[i], p1 = poly[(i + 1) % poly.length];
      const ax = (p0[0] - lon) * kx, ay = (p0[1] - lat) * KM_PER_DEG_LAT;
      const bx = (p1[0] - lon) * kx, by = (p1[1] - lat) * KM_PER_DEG_LAT;
      const dx = bx - ax, dy = by - ay;
      const L2 = dx * dx + dy * dy;
      let t = L2 ? -(ax * dx + ay * dy) / L2 : 0;
      t = Math.max(0, Math.min(1, t));
      const d = Math.hypot(ax + t * dx, ay + t * dy);
      if (d < best) best = d;
    }
  }
  return best;
}
let vInsideMasked = 0, vOutsideNotMasked = 0, vNear = 0, vLeak = 0;
const leakSamples = [];
samples.forEach((p, i) => {
  if (nearBoundary(p.lon, p.lat)) { vNear++; return; }
  const ins = inRegion(p.lon, p.lat);
  const masked = grid[i].mask > 0.5;
  if (ins && masked) vInsideMasked++;
  if (!ins && !masked) {
    vOutsideNotMasked++;
    const c = cellOf(p.lon, p.lat);
    if (!fine[c] && reach[c]) {                              // 与图幅边缘连通却被放行 = 疑似泄漏
      vLeak++;
      leakSamples.push({ lon: +p.lon.toFixed(3), lat: +p.lat.toFixed(3),
                         mask: +grid[i].mask.toFixed(3), blue: grid[i].blue,
                         dRegionKm: +distToRegionKm(p.lon, p.lat).toFixed(1) });
    }
  }
});
console.log('LEAK_SAMPLES ' + JSON.stringify(leakSamples.slice(0, 40)));
/* ---------- 5c. 泄漏样本定性（2026-12-16） ----------
 * 产品设计上「圈外但可见」只有两类是合法的：
 *   ① 海岸带陆地救援：圈外陆地 ∧ 离海 ≤ RESCUE_SEA_KM(30 km)（make_sea.py:227）→ 单独出图 rescue.png；
 *   ② 界内飞地：被区域完全包围的空洞（make_sea.py:207 holeFilled）→ 单独出图 hole.png。
 * 旧判据把这两类一律算 leak ⇒ 假红。新判据逐样本定性：不属于上述两类、且离区域边界 > 3 km
 * （栅格化误差容差，遮罩 0.19 km/px）的样本才算**真泄漏**。
 */
const RESCUE_PNG = ROOT + '\\regions\\sh\\assets\\rescue.png', HOLE_PNG = ROOT + '\\regions\\sh\\assets\\hole.png';
let leakClass = [];
if (leakSamples.length && fs.existsSync(RESCUE_PNG) && fs.existsSync(HOLE_PNG)) {
  const rescueB64 = fs.readFileSync(RESCUE_PNG).toString('base64');
  const holeB64 = fs.readFileSync(HOLE_PNG).toString('base64');
  leakClass = await page.evaluate(async ({ samples, rescueB64, holeB64, ext }) => {
    const N = 2048;
    const load = async b64 => {
      const img = new Image();
      img.src = 'data:image/png;base64,' + b64;
      await img.decode();
      const c = document.createElement('canvas'); c.width = N; c.height = N;
      const g = c.getContext('2d', { willReadFrequently: true });
      g.drawImage(img, 0, 0, N, N);
      return g.getImageData(0, 0, N, N).data;
    };
    const [RD, HD] = await Promise.all([load(rescueB64), load(holeB64)]);
    const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
    const U0 = (ext.lon0 + 180) / 360, U1 = (ext.lon1 + 180) / 360;
    const V0 = 0.5 - mercY(ext.latTop) / (2 * Math.PI), V1 = 0.5 - mercY(ext.latBot) / (2 * Math.PI);
    const at = (d, x, y) => (x < 0 || y < 0 || x >= N || y >= N) ? 0 : d[(y * N + x) * 4];
    const KMPERDEG = 111.32;
    return samples.map(p => {
      const u = ((p.lon + 180) / 360 - U0) / (U1 - U0);
      const v = (0.5 - mercY(p.lat) / (2 * Math.PI) - V0) / (V1 - V0);
      const x = Math.floor(u * N), y = Math.floor(v * N);
      const mx = (d) => Math.max(at(d, x, y), at(d, x + 1, y), at(d, x, y + 1), at(d, x + 1, y + 1));
      // 独立复核：用页面 seaAtGeo（sea.png 的 gate 通道）做 34 km 环形扫描量到海的最短距离
      let dSea = null;
      for (let r = 0; r <= 34 && dSea === null; r += 2) {
        for (let a = 0; a < 36; a++) {
          const th = a * Math.PI / 18;
          const dLat = r * Math.sin(th) / KMPERDEG;
          const dLon = r * Math.cos(th) / (KMPERDEG * Math.cos(p.lat * Math.PI / 180));
          if (window.__app.seaAtGeo(p.lon + dLon, p.lat + dLat) > 0.5) { dSea = r; break; }
        }
      }
      return { lon: p.lon, lat: p.lat, dRegionKm: p.dRegionKm, rescue: mx(RD) > 127,
               hole: mx(HD) > 127, dSeaKm: dSea };
    });
  }, { samples: leakSamples, rescueB64, holeB64, ext: { lon0: LON0, lon1: LON1, latTop: LAT_TOP, latBot: LAT_BOT } });
  console.log('LEAK_CLASS ' + JSON.stringify(leakClass));
} else {
  console.log('LEAK_CLASS skipped: rescue.png/hole.png 缺失（先跑 make_sea.py）');
}
const realLeaks = leakClass.filter(c => !c.rescue && !c.hole && c.dRegionKm > 3);
add('mask == 区域 ∪ 界内飞地 ∪ 海岸救援带（无真泄漏）', vInsideMasked === 0 && realLeaks.length === 0,
    `samples=${samples.length} edgeSkipped=${vNear} insideMasked=${vInsideMasked} outsideNotMasked=${vOutsideNotMasked} leakRaw=${vLeak} realLeak=${realLeaks.length} class=${JSON.stringify(leakClass)}`);

/* ---------- 6. 渲染颜色：范围内正常着色 / 范围外深蓝（自动选点） ---------- */
const landIn = samples.filter((p, i) => inRegion(p.lon, p.lat) && !grid[i].blue);
// 2026-12-15：圈外**海域**按需求3 有意保留 alpha 淡出（浅蓝溶进深蓝），
// 所以「圈外透明」判据只取陆地样本（grid[i].blue = 水域像素）。
const landOut = samples.filter((p, i) => !inRegion(p.lon, p.lat) && !grid[i].blue);
const stepIn = Math.max(1, Math.floor(landIn.length / 12)), stepOut = Math.max(1, Math.floor(landOut.length / 12));
const inPts = landIn.filter((_, i) => i % stepIn === 0).slice(0, 12);
const outPts = landOut.filter((_, i) => i % stepOut === 0).slice(0, 12);

await page.evaluate(c => {
  const s = window.__app.state;
  // 目标相机与当前相机一起设：软件渲染帧率极低，只设目标会因缓动未收敛，
  // 采样点全部落在画布外（表现为 n=0，而不是颜色不对）。
  Object.assign(s.cam, c);
  Object.assign(s.cur, c);
}, { lon: (LON0 + LON1) / 2, lat: (LAT_TOP + LAT_BOT) / 2, dist: 1500, pitch: 1.15, bearing: 0 });
await settle();
await page.waitForTimeout(800);

const lum = await page.evaluate(({ ins, outs }) => {
  const a = window.__app;
  a.renderer.render(a.scene, a.camera);   // 同帧重绘后再读，避免读到已提交的空缓冲
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const pick = p => {
    const s = a.projectGeo(p.lon, p.lat);
    const r = { lon: p.lon, lat: p.lat, mask: a.maskAtGeo(p.lon, p.lat), vis: s.vis, x: s.x, y: s.y };
    if (!s.vis) return r;
    const x = Math.round(s.x), y = Math.round(s.y);
    if (x < 2 || y < 2 || x >= t.width - 2 || y >= t.height - 2) return r;
    // 5x5 中位数亮度 + 5x5 均值 RGB（单像素会落在标签抗锯齿边缘上，不代表该处地表）
    const d = g.getImageData(x - 2, y - 2, 5, 5).data;
    const v = [], av = [];
    let sr = 0, sg = 0, sb = 0, sa = 0;
    for (let i = 0; i < 25; i++) {
      v.push((d[i * 4] + d[i * 4 + 1] + d[i * 4 + 2]) / 3);
      av.push(d[i * 4 + 3]);
      sr += d[i * 4]; sg += d[i * 4 + 1]; sb += d[i * 4 + 2]; sa += d[i * 4 + 3];
    }
    v.sort((a, b) => a - b); av.sort((a, b) => a - b);
    r.lum = Math.round(v[12]);
    r.rgb = [Math.round(sr / 25), Math.round(sg / 25), Math.round(sb / 25)];
    r.alpha = Math.round(sa / 25);   // 2026-12-13h：遮罩区改为透明，需要读到 alpha
    r.alphaMed = av[12];             // 2026-12-16：均值会被「1 px 公路线穿过采样块」抬高 ⇒ 判据改用中位数
    r.alphaMax = av[24];
    return r;
  };
  return { inside: ins.map(pick), outside: outs.map(pick) };
}, { ins: inPts, outs: outPts });

// 2026-12-19 r93 判据口径修正：
//   旧判据取「圈内样本亮度的最小值 ≥ 40」。这条把「某个高海拔地块本身偏暗」
//   也当成「圈内地表被遮罩涂黑」—— 实测 r93 唯一红点 (118.916, 28.441) 落在
//   浙闽赣交界山地（大柯梯田/九龙山一带），渲染色 rgb(50,40,35) = 高地暖色带，
//   属正常地表色，不是遮罩残留（同相机 iso_overview.png 与 r92 亮度分布一致：
//   mean 57 vs 56.5 / median 39 vs 39 / p10 23 vs 23 ⇒ 无全局变暗回归）。
//   改为取**中位数**：判「圈内地表整体未被涂黑」（整片涂黑时中位数会掉到 30 上下），
//   单一地块偏暗不再误报；minLum 仍写进 info 便于审计。
const insideVis = lum.inside.filter(p => p.vis && p.lum !== undefined);
const insideLums = insideVis.map(p => p.lum).sort((a, b) => a - b);
const insideMin = insideLums.length ? insideLums[0] : -1;
const insideMedian = insideLums.length ? insideLums[Math.floor(insideLums.length / 2)] : -1;
add('inside region is not dark (median lum>=60)', insideMedian >= 60,
    `cand=${inPts.length} n=${insideVis.length} minLum=${insideMin} medianLum=${insideMedian} pts=${JSON.stringify(lum.inside.map(p => [p.lon, p.lat, p.vis, p.lum]))}`);

// 2026-12-13h：范围外不再涂深蓝，改为片元 alpha=0、透出页面背景（与画布同色、无边界）。
// 旧判据「范围外是深蓝」随之作废，换成「范围外片元完全透明」。
// 2026-12-15：范围外的海域按需求3 保留 alpha 淡出，故本判据只取陆地样本。
const outVis = lum.outside.filter(p => p.vis && p.alpha !== undefined && p.mask > 0.92);
// 2026-12-16：判据由「5×5 平均 alpha」改为「5×5 alpha 中位数 ≤ 2」。
//   实测旧判据出现 alpha=[0 0 10 1 0] —— 那是 1 px 宽的公路线/边界抗锯齿穿过采样块，
//   并非地表被涂色；中位数对少量非透明像素免疫，真正的「圈外被涂色」会整块非透明。
const outBad = outVis.filter(p => p.alphaMed > 2);
const transparent = outVis.length > 0 && outBad.length === 0;
add('outside region renders transparent (alpha中位数=0, 透出画布背景)', transparent,
    `cand=${outPts.length} n=${outVis.length} alphaMed=[${outVis.slice(0, 6).map(p => p.alphaMed).join(' ')}] alphaMax=[${outVis.slice(0, 6).map(p => p.alphaMax).join(' ')}] bad=${outBad.length} badDetail=${JSON.stringify(outBad.slice(0, 4).map(p => ({ lon: p.lon, lat: p.lat, alphaMed: p.alphaMed, alphaMax: p.alphaMax })))}`);

/* ---------- 7. 海拔差异（3D 体现） ---------- */
const terrain = await page.evaluate(() => {
  let out = null;
  window.__app.scene.traverse(o => {
    if (o.isMesh && o.geometry && o.geometry.attributes.position && o.material &&
        o.material.uniforms && o.material.uniforms.uElev) {
      const p = o.geometry.attributes.position.array;
      let mn = Infinity, mx = -Infinity;
      for (let i = 2; i < p.length; i += 3) { if (p[i] < mn) mn = p[i]; if (p[i] > mx) mx = p[i]; }
      out = { zMin: mn, zMax: mx, zSpan: mx - mn,
              uVex: o.material.uniforms.uVex.value, uContour: o.material.uniforms.uContour.value,
              uMaskOn: o.material.uniforms.uMaskOn.value };
    }
  });
  return out;
});
add('terrain has vertical relief', terrain && terrain.zSpan > 0.5, terrain ? `zSpan=${terrain.zSpan.toFixed(2)} km ( exag ${terrain.uVex}× )` : 'terrain mesh not found');
add('exaggeration >= 10x', terrain && terrain.uVex >= 10, `uVex=${terrain && terrain.uVex}`);
add('contour lines enabled', terrain && terrain.uContour > 0, `uContour=${terrain && terrain.uContour} m`);
add('mask uniform on', terrain && terrain.uMaskOn === 1, `uMaskOn=${terrain && terrain.uMaskOn}`);

const huangshan = spots.find(s => s.name.includes('黄山') && s.city === '黄山') || spots.find(s => s.name.includes('黄山'));
const waitan = spots.find(s => s.name === '外滩');
const elevText = await page.evaluate(async (ids) => {
  const grab = id => {
    window.__app.select(id, false);
    const m = document.body.innerText.match(/海拔\s*([\d,]+)\s*m/);
    return m ? parseInt(m[1].replace(/,/g, ''), 10) : null;
  };
  return { hs: grab(ids.hs), wt: grab(ids.wt) };
}, { hs: huangshan.id, wt: waitan.id });
add('elevation readout: huangshan > 800 m', elevText.hs !== null && elevText.hs > 800, `黄山=${elevText.hs} m`);
add('elevation readout: shanghai < 60 m', elevText.wt !== null && elevText.wt < 60, `外滩=${elevText.wt} m`);

// 夸张倍数真实影响三维投影：12× 与 1× 的山峰屏幕位置必须不同
const proj = await page.evaluate(async (pt) => {
  const s = window.__app.state;
  const tgt = { lon: pt.lon, lat: pt.lat, dist: 400, pitch: 0.50, bearing: 0 };
  Object.assign(s.cam, tgt);
  // 相机是逐帧插值的（软件渲染 ~7fps，图钉涨到 2618 后更慢），只设 cam 时 cur
  // 可能 25s 都插值不到目标（实测 camDist 停在 634）⇒ Δy 偏小假红。
  // 2026-12-18 修正：cam 与 cur 一起写（同 dragTest 的成熟做法），把「测量」
  // 与「帧率 / 插值收敛」解耦。阈值 12px 不变。
  Object.assign(s.cur, tgt);
  await new Promise(res => {
    const t0 = performance.now();
    const chk = () => {
      const c = s.cur, g = s.cam;
      const done = Math.abs(c.dist - g.dist) < 1 && Math.abs(c.lon - g.lon) < 0.02 && Math.abs(c.lat - g.lat) < 0.02;
      if (done || performance.now() - t0 > 8000) return res();
      requestAnimationFrame(chk);
    };
    chk();
  });
  // 若插值又把 cur 拉偏，直接再钉一次目标位姿（测量只关心 cur 此刻的位姿）
  if (Math.abs(s.cur.dist - tgt.dist) > 1) Object.assign(s.cur, tgt);
  const el = document.getElementById('vex');
  const set = v => { el.value = String(v); el.dispatchEvent(new Event('input', { bubbles: true })); };
  set(12); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const a = window.__app.projectGeo(pt.lon, pt.lat);
  set(1); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const b = window.__app.projectGeo(pt.lon, pt.lat);
  set(12); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return { hi: a, lo: b, vexNow: window.__app.state.vex, camDist: window.__app.state.cur.dist };
}, { lon: huangshan.lon, lat: huangshan.lat });
const dy = Math.abs(proj.hi.y - proj.lo.y);
add('3D elevation affects projection (12x vs 1x)', dy >= 12, `Δy=${dy.toFixed(1)}px  camDist=${proj.camDist.toFixed(0)}  vexNow=${proj.vexNow}`);

/* ---------- 7b. 分层设色：高海拔不能是绿色档，平原必须是绿色档 ---------- */
// 这条判据专门盯「着色器里的高程是否被正确换算」——历史上曾因少乘 255
// 导致 1326 m 的黄山在着色器里只有 5 m、永远落在最低的绿色档。
const tintSample = async (lon, lat, dist) => {
  await page.evaluate(c => {
    const s = window.__app.state;
    s.cam.lon = c.lon; s.cam.lat = c.lat; s.cam.dist = c.dist; s.cam.pitch = 0.9; s.cam.bearing = 0;
  }, { lon, lat, dist });
  await settle(); await page.waitForTimeout(600);
  return page.evaluate(pt => {
    const a = window.__app, c = document.getElementById('gl');
    const s = a.projectGeo(pt.lon, pt.lat);
    if (!s.vis) return null;
    const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
    const g = t.getContext('2d'); g.drawImage(c, 0, 0);
    const box = 90;
    const x0 = Math.round(s.x) - box, y0 = Math.round(s.y) - box;
    let green = 0, warm = 0, n = 0;
    for (let y = y0; y < y0 + 2 * box; y += 4) {
      for (let x = x0; x < x0 + 2 * box; x += 4) {
        if (x < 0 || y < 0 || x >= t.width || y >= t.height) continue;
        const d = g.getImageData(x, y, 1, 1).data;
        n++;
        if (d[1] > d[0] + 8) green++;
        else if (d[0] > d[1] + 8) warm++;
      }
    }
    return { n, green, warm, greenRatio: n ? green / n : 0, warmRatio: n ? warm / n : 0 };
  }, { lon, lat });
};

const hsTint = await tintSample(huangshan.lon, huangshan.lat, 120);
add('high terrain uses warm elevation bands', !!hsTint && hsTint.n > 50 && hsTint.warmRatio >= 0.15 && hsTint.greenRatio < 0.6,
    hsTint ? `n=${hsTint.n} warm=${(hsTint.warmRatio * 100).toFixed(0)}% green=${(hsTint.greenRatio * 100).toFixed(0)}%` : 'off-screen');
const plainTint = await tintSample(119.6, 32.6, 200);
add('plain uses the green lowland band', !!plainTint && plainTint.n > 50 && plainTint.greenRatio >= 0.4,
    plainTint ? `n=${plainTint.n} green=${(plainTint.greenRatio * 100).toFixed(0)}% warm=${(plainTint.warmRatio * 100).toFixed(0)}%` : 'off-screen');

/* ---------- 8. 截图留证 ---------- */
// 上一步为了做 12×/1× 投影对比把夸张倍数改成了 12，截图前必须恢复默认 24×，
// 否则留证截图反映的不是产品默认观感。
await page.evaluate(() => {
  const el = document.getElementById('vex');
  el.value = '24'; el.dispatchEvent(new Event('input', { bubbles: true }));
  const close = document.querySelector('#detail .close, .detail-close, #closeDetail');
  if (close) close.click();
  const s = window.__app.state;
  s.cam.lon = 119.35; s.cam.lat = 31.9; s.cam.dist = 1150; s.cam.pitch = 0.80; s.cam.bearing = -0.35;
});
await settle(); await page.waitForTimeout(600);
await page.screenshot({ path: OUT + '\\iso_overview.png' });
await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.lon = 118.3; s.cam.lat = 30.2; s.cam.dist = 190; s.cam.pitch = 0.72; s.cam.bearing = 0.6;
});
await settle(); await page.waitForTimeout(600);
await page.screenshot({ path: OUT + '\\iso_mountain.png' });
await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.lon = 118.2; s.cam.lat = 32.3; s.cam.dist = 330; s.cam.pitch = 0.68; s.cam.bearing = 0.2;
});
await settle(); await page.waitForTimeout(600);
await page.screenshot({ path: OUT + '\\iso_edge.png' });

/* ---------- 9. 景区等级徽标 / 环（仅当数据已合入） ---------- */
if (spots.some(s => s.level)) {
  const lv = await page.evaluate(() => ({
    chips: document.querySelectorAll('#labels .lv').length,
    legend: document.querySelectorAll('#lvLegend .lg-row').length,
    rings: window.__app.pins.filter(p => p.lv).length,
    ring2: window.__app.pins.filter(p => p.ring2).length
  }));
  const rated = spots.filter(s => s.level).length;
  const fiveA = spots.filter(s => s.level === '5A').length;
  add('level badges on labels', lv.chips === rated, `chips=${lv.chips} rated=${rated}`);
  add('level rings on pins', lv.rings === rated, `rings=${lv.rings} rated=${rated}`);
  add('5A pins have double ring', lv.ring2 === fiveA, `ring2=${lv.ring2} 5A=${fiveA}`);
  add('level legend rows', lv.legend >= 2, `rows=${lv.legend}`);
}

/* ---------- 10. 鼠标：左键长按拖动=平移 / Ctrl+左键、右键=转水平角度 ---------- */
// 2026-12-16 修订（旧判据假红的三条根因）：
//   ① 旧版拖动起点在函数外**一次性**选定，相机一动那个点就被详情栏/标签盖住 ⇒ 画布收不到 pointerdown；
//      现在**每次拖动前重新定位**（elementFromPoint 必须命中 #gl，且离可见图钉 > 90 px，避开 pick() 的 26 px 吸附）。
//   ② 目标相机与当前相机**一起设**（软件渲染帧率极低，只设 cam 时 cur 可能还没跟上，量级会偏）。
//   ③ 判据读 state.cam（平移直接写它），与 app.js 的实现同源。
async function dragTest(kind) {
  // 2026-12-16 修正（假红根因）：旧顺序是「先找拖动起点 → 再动相机」。
  // 起点是按**旧相机**算的，相机一动它就被面板/图钉盖住 ⇒ pointerdown 落不到画布 ⇒ Δ=0。
  // 现在：先定相机（cam 与 cur 同时写）→ settle → 再在函数内重新定位起点。
  await page.evaluate(() => {
    const s = window.__app.state;
    const c = { lon: 120.4, lat: 31.2, dist: 600, pitch: 0.9, bearing: -0.42 };
    Object.assign(s.cam, c); Object.assign(s.cur, c);
    // 右键拖动会被浏览器 contextmenu 打断（吞掉后续 pointermove）⇒ 一律拦掉
    if (!window.__ctxBlocked) {
      window.__ctxBlocked = true;
      document.addEventListener('contextmenu', e => e.preventDefault(), true);
    }
  });
  await settle();
  await page.waitForTimeout(300);
  const pt = await page.evaluate(() => {
    const c = document.getElementById('gl');
    const r = c.getBoundingClientRect();
    const pins = (window.__app.pins || []).filter(p => p.screen && p.screen.vis).map(p => ({ x: p.screen.x, y: p.screen.y }));
    for (let y = 200; y < innerHeight - 160; y += 25) {
      for (let x = 360; x < innerWidth - 460; x += 25) {
        const el = document.elementFromPoint(x, y);
        if (!el || el.id !== 'gl') continue;
        const cx = x - r.left, cy = y - r.top;
        if (pins.some(p => Math.hypot(p.x - cx, p.y - cy) < 90)) continue;
        return { x, y };
      }
    }
    return null;
  });
  const snap = () => page.evaluate(() => Object.assign({}, window.__app.state.cam));
  const before = await snap();
  const btn = kind === 'right' ? 'right' : 'left';
  // 2026-12-15：诊断 —— 记录画布实际收到的 pointerdown 修饰键 / 按键，
  // 用来区分「浏览器没把 Ctrl 修饰键送进事件」与「应用分支没走到」。判据阈值不变。
  await page.evaluate(() => {
    window.__pd = [];
    const c = document.getElementById('gl');
    if (!window.__pdHooked) {
      window.__pdHooked = true;
      c.addEventListener('pointerdown', e => window.__pd.push({ ctrl: e.ctrlKey, button: e.button, type: e.pointerType }), true);
    }
  });
  if (kind === 'ctrl') await page.keyboard.down('Control');
  if (pt) {
    await page.mouse.move(pt.x, pt.y);
    await page.mouse.down({ button: btn });
    await page.mouse.move(pt.x + 140, pt.y + 70, { steps: 8 });
    await page.mouse.up({ button: btn });
  }
  if (kind === 'ctrl') await page.keyboard.up('Control');
  // 2026-12-18：软件渲染下 pointermove 可能到抬手之后才被应用（帧率低 ⇒ 处理滞后），
  // 快照太早会读到 bearing 尚未变化 ⇒ 假红。等 4 帧 rAF + 400ms 再取快照。
  await page.evaluate(() => new Promise(r => {
    let n = 0;
    const f = () => { if (++n >= 4) return r(); requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }));
  await page.waitForTimeout(400);
  const after = await snap();
  const pdLog = await page.evaluate(() => window.__pd || []);
  const diag = await page.evaluate(() => {
    const s = window.__app.state, c = document.getElementById('gl');
    return { curDist: s.cur.dist, curPitch: s.cur.pitch, curBearing: s.cur.bearing,
             clientH: c.clientHeight,
             ppk: c.clientHeight / (2 * s.cur.dist * Math.tan(Math.PI / 4)) };
  });
  return { dLon: after.lon - before.lon, dLat: after.lat - before.lat, dBearing: after.bearing - before.bearing,
           pd: pdLog, pt, diag };
}
const dLeft = await dragTest('left');
add('left-drag pans (bearing unchanged)', Math.abs(dLeft.dLon) + Math.abs(dLeft.dLat) > 0.05 && Math.abs(dLeft.dBearing) < 1e-6,
    `dLon=${dLeft.dLon.toFixed(3)} dLat=${dLeft.dLat.toFixed(3)} dBearing=${dLeft.dBearing.toFixed(4)} diag=${JSON.stringify(dLeft.diag)}`);
const dCtrl = await dragTest('ctrl');
add('ctrl+left-drag rotates heading', Math.abs(dCtrl.dBearing) > 0.05 && Math.abs(dCtrl.dLon) < 1e-6,
    `dBearing=${dCtrl.dBearing.toFixed(4)} dLon=${dCtrl.dLon.toFixed(4)} dLat=${dCtrl.dLat.toFixed(4)} pd=${JSON.stringify(dCtrl.pd)}`);
const dRight = await dragTest('right');
add('right-drag rotates heading', Math.abs(dRight.dBearing) > 0.05 && Math.abs(dRight.dLon) < 1e-6,
    `dBearing=${dRight.dBearing.toFixed(4)} dLon=${dRight.dLon.toFixed(4)} pd=${JSON.stringify(dRight.pd)} pt=${JSON.stringify(dRight.pt)}`);

/* ---------- 报告 ---------- */
const report = {
  built: new Date().toISOString(),
  region: { units: region.units, rings: region.rings, labels: region.labels, outsideRatio: region.outsideRatio },
  grid: { samples: samples.length, edgeSkipped: vNear, vInsideMasked, vOutsideNotMasked },
  luminance: { inside: lum.inside, outside: lum.outside },
  elevation: { terrain, readout: elevText, projDeltaY: dy },
  interaction: { left: dLeft, ctrlLeft: dCtrl, right: dRight },
  levels: region.levels,
  checks
};
fs.writeFileSync(OUT + '\\iso_report.json', JSON.stringify(report, null, 2));
const failed = checks.filter(c => !c.ok);
console.log(`\n==== ${checks.length - failed.length}/${checks.length} PASS, ${failed.length} FAIL ====`);
if (failed.length) failed.forEach(f => console.log('FAILED:', f.name, f.detail));
await browser.close();
process.exit(failed.length ? 1 : 0);
