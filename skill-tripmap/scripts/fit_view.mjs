#!/usr/bin/env node
/* fit_view.mjs —— 默认视角取景搜索器（skill-tripmap 可复用脚本）
 *
 * 用途
 *   给定某区域的地图 HTML + 它的 spots.json，搜索一组「正俯视相机参数
 *   (lon, lat, dist, bearing)」，使得**所有景点都落在视口内**（四周留白 ≥ 8px），
 *   供新区域设定开页默认「俯视 + 全景」。
 *
 * 用法
 *   node fit_view.mjs --html file:///G:/x/map.html --spots G:/x/regions/<code>/spots.json --out G:/x/out.txt
 *                     [--lons 119.5,119.9] [--lats 30.6,31.0] [--dists 800,1200]
 *                     [--edge "C:\...\msedge.exe"] [--verbose]
 *
 * 约定
 *   * 无头浏览器固定 Edge + SwiftShader（不用 Chrome）；视口 1600x950。
 *   * playwright-core 从 node_modules 解析：先按普通 import，失败再从若干
 *     package.json（当前目录 / 脚本目录向上 8 层的 package.json 与 build\package.json）
 *     用 createRequire 兜底 —— 脚本放在任何目录都能跑。
 *   * 结果只写 --out；stdout 只打摘要行（推荐 lon/lat/dist + 候选数）。
 *   * Windows / PowerShell 7；临时文件请放 $env:TEMP，不要用 /tmp。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const DEFAULT_EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const VIEW_W = 1600;
const VIEW_H = 950;
const BEARING = -0.35;         // 与 app.js 默认视角一致
const PITCH = Math.PI / 2;     // 正俯视
const MARGIN = 8;              // 视口四周最小留白（px）
const FRAMES = 3;              // 改相机后等待的帧数（相机矩阵在下一帧就位，3 帧足够稳）
const MIN_DIST = 26;           // app.js 滚轮缩放下限（km），仅作提示
const MAX_DIST = 1700;         // app.js 滚轮缩放上限（km），仅作提示

/* ------------------------------------------------------------------ 参数 */

function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith('--')) { out._.push(t); continue; }
    const body = t.slice(2);
    const eq = body.indexOf('=');
    const key = body.replace(/-/g, '_');          // --foo-bar → foo_bar
    if (eq >= 0) out[key.slice(0, eq)] = body.slice(eq + 1);
    else if (i + 1 < argv.length && !argv[i + 1].startsWith('--')) out[key] = argv[++i];
    else out[key] = true;
  }
  return out;
}

function numList(v) {
  if (v === undefined || v === true) return null;
  const a = String(v).split(',').map(x => parseFloat(x.trim())).filter(Number.isFinite);
  return a.length ? a : null;
}

/* --------------------------------------------------- 解析 playwright-core */

async function loadChromium() {
  try {
    const m = await import('playwright-core');
    if (m && m.chromium) return m.chromium;
  } catch (e) { /* 继续兜底 */ }
  const scriptDir = path.dirname(fileURLToPath(import.meta.url));
  const bases = [];
  for (const root of [process.cwd(), scriptDir]) {
    let dir = path.resolve(root);
    for (let i = 0; i < 8; i++) {
      bases.push(path.join(dir, 'package.json'));
      bases.push(path.join(dir, 'build', 'package.json'));
      const up = path.dirname(dir);
      if (up === dir) break;
      dir = up;
    }
  }
  for (const b of bases) {
    try {
      if (!fs.existsSync(b)) continue;
      const req = createRequire(pathToFileURL(b).href);
      const m = req('playwright-core');
      if (m && m.chromium) return m.chromium;
    } catch (e) { /* 试下一个 */ }
  }
  throw new Error('解析不到 playwright-core。请在含 node_modules 的目录下运行，'
    + '或在 %NODE_PATH% 里指到 playwright-core。');
}

/* ------------------------------------------------------------- 数据准备 */

function loadSpots(file) {
  const raw = JSON.parse(fs.readFileSync(file, 'utf8'));
  let arr = raw;
  if (raw && !Array.isArray(raw)) {
    for (const k of ['spots', 'data', 'items', 'records', 'pois']) {
      if (Array.isArray(raw[k])) { arr = raw[k]; break; }
    }
  }
  if (!Array.isArray(arr)) throw new Error('spots.json 里找不到记录数组');
  const pts = [];
  for (const s of arr) {
    const lon = Number(s.lon ?? s.lng ?? s.longitude);
    const lat = Number(s.lat ?? s.latitude);
    if (Number.isFinite(lon) && Number.isFinite(lat)) pts.push([lon, lat]);
  }
  if (!pts.length) throw new Error('spots.json 里没有有效的经纬度');
  return { pts, total: arr.length };
}

/* --------------------------------------------------------- 页内测量 */

async function measure(page, lon, lat, dist) {
  return await page.evaluate(async (v) => {
    const a = window.__app;
    for (const c of [a.state.cam, a.state.cur]) {
      c.lon = v.lon; c.lat = v.lat; c.dist = v.dist; c.bearing = v.bearing; c.pitch = v.pitch;
    }
    await new Promise(r => {
      let i = 0;
      const f = () => { if (++i >= v.frames) r(); else requestAnimationFrame(f); };
      requestAnimationFrame(f);
    });
    const cv = document.getElementById('gl');
    const W = cv ? cv.clientWidth : innerWidth;
    const H = cv ? cv.clientHeight : innerHeight;
    const pts = window.__FIT_PTS || [];
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    let out = 0, behind = 0, bad = 0;
    for (const p of pts) {
      const s = a.projectGeo(p[0], p[1]);
      if (!s || typeof s.x !== 'number' || !isFinite(s.x) || !isFinite(s.y)) { bad++; out++; continue; }
      if (s.vis === false) { behind++; out++; continue; }
      if (s.x < minX) minX = s.x;
      if (s.x > maxX) maxX = s.x;
      if (s.y < minY) minY = s.y;
      if (s.y > maxY) maxY = s.y;
      if (s.x < 0 || s.x > W || s.y < 0 || s.y > H) out++;
    }
    if (minX > maxX) { minX = 0; maxX = 0; minY = 0; maxY = 0; }
    return {
      minX: +minX.toFixed(1), maxX: +maxX.toFixed(1),
      minY: +minY.toFixed(1), maxY: +maxY.toFixed(1),
      out, behind, bad, W, H,
      margin: +Math.min(minX, W - maxX, minY, H - maxY).toFixed(1)
    };
  }, { lon, lat, dist, bearing: BEARING, pitch: PITCH, frames: FRAMES });
}

/* 把「屏幕包围盒中心」反推成「地理中心」：在相机附近取两点做局部线性映射再解方程 */
async function invertCenter(page, lon, lat, bx, by) {
  return await page.evaluate((v) => {
    const a = window.__app;
    const dLon = 0.05, dLat = 0.05;
    const p0 = a.projectGeo(v.lon, v.lat);
    const p1 = a.projectGeo(v.lon + dLon, v.lat);
    const p2 = a.projectGeo(v.lon, v.lat + dLat);
    const a11 = (p1.x - p0.x) / dLon, a12 = (p2.x - p0.x) / dLat;
    const a21 = (p1.y - p0.y) / dLon, a22 = (p2.y - p0.y) / dLat;
    const det = a11 * a22 - a12 * a21;
    if (!isFinite(det) || Math.abs(det) < 1e-9) return null;
    const rx = v.bx - p0.x, ry = v.by - p0.y;
    const u = (rx * a22 - ry * a12) / det;
    const t = (a11 * ry - a21 * rx) / det;
    return { lon: v.lon + u * dLon, lat: v.lat + t * dLat };
  }, { lon, lat, bx, by });
}

/* ------------------------------------------------------------------ 主流程 */

const args = parseArgs(process.argv.slice(2));
if (!args.html || !args.spots || !args.out) {
  console.error('用法: node fit_view.mjs --html <file url> --spots <spots.json> --out <out.txt> '
    + '[--lons a,b] [--lats a,b] [--dists a,b] [--edge <msedge.exe>]');
  process.exit(2);
}

const EDGE = typeof args.edge === 'string' ? args.edge : DEFAULT_EDGE;
if (!fs.existsSync(EDGE)) {
  console.error(`!! 找不到 Edge：${EDGE}（可用 --edge 指定 msedge.exe 路径）`);
  process.exit(2);
}

const { pts, total } = loadSpots(args.spots);
const chromium = await loadChromium();

const browser = await chromium.launch({
  executablePath: EDGE,
  headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: VIEW_W, height: VIEW_H } });

const L = [];
let verdict = 'OK';
let best = null;
let rec = null;
let nCand = 0;

try {
  await page.goto(String(args.html), { waitUntil: 'load', timeout: 180000 });
  await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
  await page.waitForTimeout(1500);

  const hasApp = await page.evaluate(() => !!window.__app && !!window.__app.projectGeo);
  if (!hasApp) throw new Error('页面里没有 window.__app.projectGeo —— 这不是一个 tripmap 地图页');

  await page.evaluate(p => { window.__FIT_PTS = p; }, pts);
  const appCam = await page.evaluate(() => {
    const c = window.__app.state.cam;
    return { lon: +c.lon, lat: +c.lat, dist: +c.dist };
  });

  /* --- 候选网格 --- */
  const lons = numList(args.lons);
  const lats = numList(args.lats);
  let dists = numList(args.dists);

  let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
  for (const p of pts) {
    if (p[0] < minLon) minLon = p[0];
    if (p[0] > maxLon) maxLon = p[0];
    if (p[1] < minLat) minLat = p[1];
    if (p[1] > maxLat) maxLat = p[1];
  }
  const cLon = (minLon + maxLon) / 2, cLat = (minLat + maxLat) / 2;
  const spanLon = Math.max(maxLon - minLon, 1e-6), spanLat = Math.max(maxLat - minLat, 1e-6);
  const lonList = lons || [cLon - 0.5 * spanLon, cLon, cLon + 0.5 * spanLon];
  const latList = lats || [cLat - 0.5 * spanLat, cLat, cLat + 0.5 * spanLat];

  if (!dists) {
    /* 用页面自带默认距离做一次探针测量，按 1/dist 线性关系估出「刚好装下」的距离 */
    const d0 = appCam.dist > 0 ? appCam.dist : 1000;
    const probe = await measure(page, cLon, cLat, d0);
    const bw = probe.maxX - probe.minX, bh = probe.maxY - probe.minY;
    const need = Math.max(d0 * bw / Math.max(probe.W - 2 * MARGIN, 1),
      d0 * bh / Math.max(probe.H - 2 * MARGIN, 1));
    dists = [0.75, 0.88, 1.0, 1.15, 1.35].map(k => Math.max(MIN_DIST, Math.round(need * k)));
    dists = [...new Set(dists)];
  }

  nCand = lonList.length * latList.length * dists.length;
  L.push('=== tripmap 默认视角取景搜索 (fit_view) ===');
  L.push(`地图 HTML: ${args.html}`);
  L.push(`spots: ${path.basename(String(args.spots))}（记录 ${total} 条，有效坐标 ${pts.length} 个）`);
  L.push(`相机: pitch=π/2(正俯视) bearing=${BEARING} 视口=${VIEW_W}x${VIEW_H} 留白阈值=${MARGIN}px`
    + ` 缩放提示: ${MIN_DIST}~${MAX_DIST} km`);
  L.push(`景点经纬范围: lon[${minLon.toFixed(4)},${maxLon.toFixed(4)}] lat[${minLat.toFixed(4)},${maxLat.toFixed(4)}]`);
  L.push(`候选网格: lon × lat × dist = ${lonList.length} × ${latList.length} × ${dists.length} = ${nCand} 个`
    + '（dist 单位 km，随视口大小自适应估算）');
  L.push('');
  L.push('---- 候选明细（lon / lat / dist → 屏幕包围盒 + 视口外景点数）----');

  for (const lon of lonList) {
    for (const lat of latList) {
      for (const dist of dists) {
        const m = await measure(page, lon, lat, dist);
        const line = `${lon} / ${lat} / ${dist} → x[${m.minX},${m.maxX}] y[${m.minY},${m.maxY}] out=${m.out}`;
        L.push(line + (m.out === 0 && m.margin >= MARGIN ? '   [装得下]' : ''));
        if (m.out === 0 && m.margin >= MARGIN) {
          const near = Math.abs(lon - cLon) + Math.abs(lat - cLat);
          if (!best || dist < best.dist || (dist === best.dist && near < best.near)) {
            best = { lon, lat, dist, near, m };
          }
        }
      }
    }
  }

  /* --- 反推地理中心 + 收敛到「留白刚好 8px」的最小距离 --- */
  if (best) {
    let lon = best.lon, lat = best.lat, dist = best.dist;
    for (let it = 0; it < 4; it++) {
      const m = await measure(page, lon, lat, dist);
      const inv = await invertCenter(page, lon, lat, (m.minX + m.maxX) / 2, (m.minY + m.maxY) / 2);
      if (!inv) break;
      const dLon = inv.lon - lon, dLat = inv.lat - lat;
      lon = inv.lon; lat = inv.lat;
      if (Math.abs(dLon) < 1e-7 && Math.abs(dLat) < 1e-7) break;
    }
    const cm = await measure(page, lon, lat, dist);
    const bw = cm.maxX - cm.minX, bh = cm.maxY - cm.minY;
    let d = Math.max(MIN_DIST, Math.ceil(Math.max(
      dist * bw / Math.max(cm.W - 2 * MARGIN, 1),
      dist * bh / Math.max(cm.H - 2 * MARGIN, 1))));
    let fm = cm;
    for (let k = 0; k < 6; k++) {
      fm = await measure(page, lon, lat, d);
      if (fm.out === 0 && fm.margin >= MARGIN) break;
      d = Math.ceil(d * 1.03) + 1;
    }
    /* 二分收紧：找一个「装不下」的下界，再在 (下界, 上界] 里二分，收敛到最小可行距离 */
    const ok = m => m.out === 0 && m.margin >= MARGIN;
    let lo = null;
    let probeD = Math.max(MIN_DIST, Math.floor(d * 0.97));
    for (let k = 0; k < 5; k++) {
      const mt = await measure(page, lon, lat, probeD);
      if (!ok(mt)) { lo = probeD; break; }
      if (probeD <= MIN_DIST) break;
      probeD = Math.max(MIN_DIST, Math.floor(probeD * 0.97));
    }
    if (lo !== null && ok(fm)) {
      let hi = d;
      for (let k = 0; k < 6 && hi - lo > 1; k++) {
        const mid = Math.floor((lo + hi) / 2);
        if (mid <= lo || mid >= hi) break;
        const mm = await measure(page, lon, lat, mid);
        if (ok(mm)) hi = mid; else lo = mid;
      }
      d = hi;
      fm = await measure(page, lon, lat, d);
    }
    rec = { lon, lat, dist: d, m: fm, gridDist: dist };
    if (!ok(fm)) verdict = 'ISSUES';
  } else {
    verdict = 'ISSUES';
  }

  L.push('');
  L.push('---- 推荐 ----');
  if (rec) {
    L.push(`网格最佳候选: lon=${best.lon} lat=${best.lat} dist=${best.dist}（out=${best.m.out} 留白=${best.m.margin}px）`);
    L.push(`推荐中心(包围盒中心反推): lon=${rec.lon.toFixed(6)} lat=${rec.lat.toFixed(6)}`);
    L.push(`推荐距离(留白≥${MARGIN}px 的最小值): dist=${rec.dist} km`);
    L.push(`复核: x[${rec.m.minX},${rec.m.maxX}] y[${rec.m.minY},${rec.m.maxY}] out=${rec.m.out} 留白=${rec.m.margin}px（视口 ${rec.m.W}x${rec.m.H}）`);
    if (rec.dist < MIN_DIST) L.push(`提示: 推荐距离低于 app.js 缩放下限 ${MIN_DIST} km，实际下限按 ${MIN_DIST} 用`);
    if (rec.dist > MAX_DIST) L.push(`提示: 推荐距离高于 app.js 缩放上限 ${MAX_DIST} km，用户可能缩不回去`);
  } else {
    L.push(`没有任何候选满足「所有景点在视口内且留白≥${MARGIN}px」—— 需要放大候选网格（--lons/--lats/--dists）`);
  }
  L.push('');
  L.push(`VERDICT = ${verdict}`);
} catch (err) {
  L.push('');
  L.push(`!! 运行失败: ${err && err.message ? err.message : String(err)}`);
  L.push('VERDICT = ERROR');
  verdict = 'ERROR';
  console.error(`!! ${err && err.message ? err.message : String(err)}`);
} finally {
  await browser.close().catch(() => { });
}

const outDir = path.dirname(path.resolve(String(args.out)));
if (outDir && !fs.existsSync(outDir)) fs.mkdirSync(outDir, { recursive: true });
fs.writeFileSync(String(args.out), L.join('\n') + '\n', 'utf8');

if (rec) {
  console.log(`推荐 lon=${rec.lon.toFixed(6)} lat=${rec.lat.toFixed(6)} dist=${rec.dist} | 候选 ${nCand} 个 | out=${rec.m.out} 留白=${rec.m.margin}px | VERDICT=${verdict}`);
} else {
  console.log(`推荐: 无 | 候选 ${nCand} 个 | VERDICT=${verdict}`);
}
process.exit(verdict === 'ERROR' ? 2 : 0);
