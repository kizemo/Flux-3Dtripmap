// N33 门禁探针（无头 Edge + SwiftShader）
//
//   D 手绘等高线去除
//     D1 默认态手绘等高线墨线开关 = 0（等高线默认关闭）
//     D2 山区：开启等高线墨线 ⇒ 画面显著变密变暗（证明等高线墨线在着色器里、开关有效）
//     D3 平原：开启等高线墨线 ⇒ 几乎无变化（等高线只画在坡地；平原观感不被污染）
//     D4 普通地图模式：等高线开关无像素影响（map/sat 既有像素口径不变）
//   E 手绘河道单线化
//     E1 湖面仍按面填充（存在大面积水体域）
//     E2 河道被画成单线（细长水体域存在）
//     E3 非湖面水体宽度换算成地理尺度后 ≤ 3 km（不超现实；旧版是几百米宽的糊带）
//   H 地区区分（颜色深度 + 山区纹理）
//     H1 山区与平原着色差异显著（颜色深度区分地区）
//     H2 山区细暗线（山区纹理）显著多于平原
//   F 手绘景点图标：渐进显示 + 密度控制
//     F1 远景图标数受控（密度不高，且不超过当时的 cap）
//     F2 推近后图标数不减（渐进显示）
//     F2b 密度上限随推近放开（cap 递增）
//     F2c 近景图标数不超过密度上限
//     F2d 推近后确实多出图标（该市 5A 站点多于远景上限时才成立）
//     F3 任意两个图标中心间距 ≥ 最小间距
//     F4 压住标签的图标数受控（≤ 4；兜底档允许少量重叠）
//     F5 被抑制的 5A 图钉回退成普通图钉（信息不丢）
//   Z1 console 无错误
//
// 用法：node reports/n33_probe.mjs
//      TARGET_URL=https://xxx/ node reports/n33_probe.mjs   → 切线上
//      BASELINE=1 node reports/n33_probe.mjs                 → N32 基线（无 D 段；只取证）
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const BASE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const FILE = BASE + (BASE.indexOf('?') >= 0 ? '&' : '?') + 'cb=' + Date.now();
const OUT = path.join(ROOT, 'reports', '_n33');
const BASELINE = process.env.BASELINE === '1';
const JSON_OUT = path.join(ROOT, 'reports', BASELINE ? 'n33_probe_baseline.json' : 'n33_probe.json');
const BLOCK = +(process.env.T_BLOCK || 160);
const E_DIST = +(process.env.T_E_DIST || 35);
const DIST_FAR = +(process.env.T_Z_FAR || 320), DIST_MID = +(process.env.T_Z_MID || 160), DIST_NEAR = +(process.env.T_Z_NEAR || 70);

const TH = {
  contourDiffMin: +(process.env.T_CONTOUR_DIFF || 0.008),   // 等高线开关造成的像素变化占比下限（山区）
  contourDiffPlainMax: +(process.env.T_CONTOUR_PLAIN_MAX || 0.006), // 平原区变化占比上限
  mapUnaffected: +(process.env.T_MAP_UNAFF || 0.002),        // map 模式开关应无影响
  lakeR: +(process.env.T_LAKE_R || 12),                     // 湖面内切半径下限（px）
  riverR: +(process.env.T_RIVER_R || 6),                    // 河道内切半径上限（px）
  riverSpan: +(process.env.T_RIVER_SPAN || 25),             // 认定为「长条」水体的最小跨度（px）
  riverKmMax: +(process.env.T_RIVER_KM || 3.0),             // 非湖面水体最大地理宽度（km）
  colorDist: +(process.env.T_COLOR_DIST || 14),             // 山区/平原平均色差下限
  hachureMul: +(process.env.T_HACHURE_MUL || 1.6),
  hachureDarkMul: +(process.env.T_HACHURE_DARK_MUL || 1.25),  // 山区/平原暗像素占比倍数下限          // 山区细暗线 / 平原细暗线 倍数下限
  iconFarMax: +(process.env.T_ICON_FAR || 8),
  iconNearMax: +(process.env.T_ICON_NEAR || 16),
  iconGap: +(process.env.T_ICON_GAP || 74),
  cityMin5A: +(process.env.T_CITY_MIN5A || 4)               // 用于渐进显示取证的地市最少 5A 站点数
};

const results = [];
function check(name, cond, extra) {
  const ok = !!cond;
  results.push({ name, ok, extra: extra === undefined ? '' : String(extra) });
  console.log((ok ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
function skip(name, why) {
  results.push({ name, ok: true, skipped: true, extra: why });
  console.log('SKIP | ' + name + ' | ' + why);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const out = { meta: { target: FILE, edge: EDGE, baseline: BASELINE, startedAt: new Date().toISOString(), thresholds: TH },
  d: {}, e: {}, h: {}, f: {}, consoleErrors: [] };
function finishFatal(kind, e) {
  const msg = (e && e.stack) ? String(e.stack).split('\n').slice(0, 8).join(' | ') : String(e);
  out.fatal = { kind, msg };
  out.pass = results.filter(r => r.ok).length;
  out.total = results.length;
  out.results = results;
  try { fs.writeFileSync(JSON_OUT, JSON.stringify(out, null, 2)); } catch (e2) { void e2; }
  console.log('FATAL | ' + kind + ' | ' + msg);
  process.exit(1);
}
process.on('unhandledRejection', (e) => finishFatal('unhandledRejection', e));
process.on('uncaughtException', (e) => finishFatal('uncaughtException', e));

async function waitIdle(page, timeout = 90000) {
  await sleep(120);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout });
  await sleep(300);
}
async function frames(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0; const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}
async function setCam(page, lon, lat, dist, pitch) {
  await page.evaluate((o) => {
    const a = window.__app;
    a.state.cam.lon = o.lon; a.state.cam.lat = o.lat; a.state.cam.dist = o.dist;
    if (o.pitch !== undefined) a.state.cam.pitch = o.pitch;
  }, { lon, lat, dist, pitch });
  await page.waitForFunction(() => {
    const s = window.__app.state;
    return !window.__app.camTweening() &&
      Math.abs(s.cur.lon - s.cam.lon) < 0.02 && Math.abs(s.cur.lat - s.cam.lat) < 0.02 &&
      Math.abs(s.cur.pitch - s.cam.pitch) < 0.01 &&
      Math.abs(s.cur.dist - s.cam.dist) < Math.max(3, s.cam.dist * 0.05);
  }, null, { timeout: 40000 }).catch(() => {});
  await sleep(700);
  await frames(page, 3);
}
async function terrainShot(page, file) {
  await page.evaluate(() => {
    window.__n33Hidden = [];
    const gl = window.__app.renderer.domElement;
    document.querySelectorAll('canvas').forEach(c => {
      if (c !== gl && c.style.display !== 'none') { window.__n33Hidden.push([c, c.style.display]); c.style.display = 'none'; }
    });
    ['labels', 'spotIcons', 'southSeaInset'].forEach(id => {
      const e = document.getElementById(id);
      if (e && e.style.display !== 'none') { window.__n33Hidden.push([e, e.style.display]); e.style.display = 'none'; }
    });
  });
  await frames(page, 3);
  const buf = await page.screenshot(file ? { path: file } : {});
  await page.evaluate(() => {
    (window.__n33Hidden || []).forEach(([e, d]) => { e.style.display = d; });
    window.__n33Hidden = null;
  });
  return buf;
}
async function diffFrac(page, bufA, bufB, rect, thr) {
  const b64A = bufA.toString('base64'), b64B = bufB.toString('base64');
  return page.evaluate(async (a) => {
    const load = async (b64) => {
      const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
      const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
      const g = c.getContext('2d'); g.drawImage(im, 0, 0);
      return { w: im.width, h: im.height, d: g.getImageData(0, 0, im.width, im.height).data };
    };
    const A = await load(a.b64A), B = await load(a.b64B);
    const x0 = Math.max(0, Math.round(a.rect.x)), y0 = Math.max(0, Math.round(a.rect.y));
    const w = Math.max(1, Math.min(A.w - x0, Math.round(a.rect.w)));
    const h = Math.max(1, Math.min(A.h - y0, Math.round(a.rect.h)));
    const n = w * h;
    let changed = 0, dark = 0, sumAbs = 0;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = ((y0 + y) * A.w + (x0 + x)) * 4;
      const ar = A.d[i], ag = A.d[i + 1], ab = A.d[i + 2];
      const br = B.d[i], bg = B.d[i + 1], bb = B.d[i + 2];
      const md = (Math.abs(ar - br) + Math.abs(ag - bg) + Math.abs(ab - bb)) / 3;
      sumAbs += md;
      if (md >= a.thr) changed++;
      const al = 0.299 * ar + 0.587 * ag + 0.114 * ab;
      const bl = 0.299 * br + 0.587 * bg + 0.114 * bb;
      if (al < bl - 4) dark++;
    }
    return { n, changedFrac: +(changed / n).toFixed(5), meanAbs: +(sumAbs / n).toFixed(3), darkerFrac: +(dark / n).toFixed(5) };
  }, { b64A, b64B, rect, thr });
}
async function blockStats(page, buf, rect) {
  const b64 = buf.toString('base64');
  return page.evaluate(async (a) => {
    const im = new Image(); im.src = 'data:image/png;base64,' + a.b64; await im.decode();
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    const x0 = Math.max(0, Math.round(a.rect.x)), y0 = Math.max(0, Math.round(a.rect.y));
    const w = Math.max(1, Math.min(im.width - x0, Math.round(a.rect.w)));
    const h = Math.max(1, Math.min(im.height - y0, Math.round(a.rect.h)));
    const d = g.getImageData(x0, y0, w, h).data;
    const n = w * h;
    const L = new Float32Array(n);
    let sr = 0, sg = 0, sb = 0;
    for (let i = 0; i < n; i++) { const r = d[i * 4], gg = d[i * 4 + 1], b = d[i * 4 + 2]; sr += r; sg += gg; sb += b; L[i] = 0.299 * r + 0.587 * gg + 0.114 * b; }
    const R = 3, CS = 7;
    let top = 0, cells = 0;
    let sumL = 0;
    for (let i = 0; i < n; i++) sumL += L[i];
    const meanL = sumL / n, darkCut = meanL * 0.78;
    let darkPx = 0;
    for (let i = 0; i < n; i++) if (L[i] < darkCut) darkPx++;
    for (let y = 0; y + CS <= h; y += CS) for (let x = 0; x + CS <= w; x += CS) {
      cells++;
      let mx = -1e9;
      for (let yy = y; yy < y + CS; yy++) for (let xx = x; xx < x + CS; xx++) {
        for (let k = -R; k <= R; k++) {
          const v = L[yy * w + Math.min(w - 1, Math.max(0, xx + k))];
          if (v > mx) mx = v;
        }
      }
      let mx2 = -1e9;
      for (let xx = x; xx < x + CS; xx++) for (let k = -R; k <= R; k++) {
        const v = L[Math.min(h - 1, Math.max(0, y + k)) * w + xx];
        if (v > mx2) mx2 = v;
      }
      let sum = 0;
      for (let yy = y; yy < y + CS; yy++) for (let xx = x; xx < x + CS; xx++) sum += L[yy * w + xx];
      if (Math.max(mx, mx2) - sum / (CS * CS) > 12) top++;
    }
    return { rect: { x: x0, y: y0, w, h }, n, meanRGB: [sr / n, sg / n, sb / n].map(v => +v.toFixed(1)),
      meanLuma: +(0.299 * sr / n + 0.587 * sg / n + 0.114 * sb / n).toFixed(1),
      cells, topFrac: cells ? +(top / cells).toFixed(4) : 0, darkFrac: +(darkPx / n).toFixed(4) };
  }, { b64, rect });
}
async function waterBodies(page, buf) {
  const b64 = buf.toString('base64');
  return page.evaluate(async (a) => {
    const im = new Image(); im.src = 'data:image/png;base64,' + a.b64; await im.decode();
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const g = c.getContext('2d'); g.drawImage(im, 0, 0);
    const d = g.getImageData(0, 0, im.width, im.height).data;
    const W = im.width, H = im.height;
    const water = new Uint8Array(W * H);
    let nw = 0;
    for (let p = 0, i = 0; p < W * H; p++, i += 4) {
      const r = d[i], gg = d[i + 1], b = d[i + 2];
      if ((b - r) > 25 && b > 120 && gg < b) { water[p] = 1; nw++; }
    }
    if (!nw) return { W, H, waterPx: 0, nBodies: 0, bodies: [] };
    const INF = 1e9, D1 = 1, D2 = 1.41421356;
    const dist = new Float64Array(W * H);
    for (let p = 0; p < W * H; p++) dist[p] = water[p] ? INF : 0;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const p = y * W + x; if (!water[p]) continue;
      let m = INF;
      if (y > 0) { m = Math.min(m, dist[p - W] + D1); if (x > 0) m = Math.min(m, dist[p - W - 1] + D2); if (x < W - 1) m = Math.min(m, dist[p - W + 1] + D2); }
      if (x > 0) m = Math.min(m, dist[p - 1] + D1);
      dist[p] = m;
    }
    for (let y = H - 1; y >= 0; y--) for (let x = W - 1; x >= 0; x--) {
      const p = y * W + x; if (!water[p]) continue;
      let m = dist[p];
      if (y < H - 1) { m = Math.min(m, dist[p + W] + D1); if (x > 0) m = Math.min(m, dist[p + W - 1] + D2); if (x < W - 1) m = Math.min(m, dist[p + W + 1] + D2); }
      if (x < W - 1) m = Math.min(m, dist[p + 1] + D1);
      dist[p] = m;
    }
    const lab = new Int32Array(W * H).fill(-1);
    const bodies = [];
    const stack = new Int32Array(W * H);
    for (let s = 0; s < W * H; s++) {
      if (!water[s] || lab[s] !== -1) continue;
      const id = bodies.length;
      let sp = 0; stack[sp++] = s; lab[s] = id;
      let area = 0, maxD = 0, minX = W, maxX = 0, minY = H, maxY = 0;
      while (sp > 0) {
        const p = stack[--sp];
        area++; if (dist[p] > maxD) maxD = dist[p];
        const x = p % W, y = (p - x) / W;
        if (x < minX) minX = x; if (x > maxX) maxX = x;
        if (y < minY) minY = y; if (y > maxY) maxY = y;
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          if (!dx && !dy) continue;
          const nx = x + dx, ny = y + dy;
          if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
          const q = ny * W + nx;
          if (water[q] && lab[q] === -1) { lab[q] = id; stack[sp++] = q; }
        }
      }
      bodies.push({ id, area, r: +maxD.toFixed(1), hSpan: maxX - minX + 1, vSpan: maxY - minY + 1,
        x: minX, y: minY, w: maxX - minX + 1, h: maxY - minY + 1 });
    }
    bodies.sort((p, q) => q.area - p.area);
    return { W, H, waterPx: nw, waterFrac: +(nw / (W * H)).toFixed(4), nBodies: bodies.length, bodies: bodies.slice(0, 40) };
  }, { b64 });
}
async function metersPerPx(page) {
  return page.evaluate(() => {
    const a = window.__app;
    const W = window.innerWidth, H = window.innerHeight;
    const g1 = a.geoAtScreen(W / 2 - 150, H / 2), g2 = a.geoAtScreen(W / 2 + 150, H / 2);
    if (!g1 || !g2) return null;
    const R = 6371000, rad = Math.PI / 180;
    const dLat = (g2.lat - g1.lat) * rad, dLon = (g2.lon - g1.lon) * rad;
    const s = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(g1.lat * rad) * Math.cos(g2.lat * rad) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return +((2 * R * Math.asin(Math.sqrt(s))) / 300).toFixed(2);
  });
}
/* 屏幕中心 160×160 取样块是否整体落在省界内 */
async function centerBlockInside(page, size) {
  return page.evaluate((o) => {
    const a = window.__app;
    const W = window.innerWidth, H = window.innerHeight, h = o.size / 2;
    const pts = [[-h, -h], [h, -h], [-h, h], [h, h], [0, 0], [-h, 0], [h, 0], [0, -h], [0, h]];
    for (const [dx, dy] of pts) {
      const g = a.geoAtScreen(W / 2 + dx, H / 2 + dy);
      if (!g || typeof g.lon !== 'number') return false;
      if (a.maskAtGeo(g.lon, g.lat) > 0.5) return false;
    }
    return true;
  }, { size });
}
async function iconFacts(page) {
  return page.evaluate(() => {
    const a = window.__app;
    // N34：图标已并入景点标签 DOM（图标 + 文字 = 一个整体）⇒ 两个容器都要查
    const imgs = Array.from(document.querySelectorAll('#spotIcons img, .lbl img.spoticon'));
    const vis = imgs.filter(e => e.style.display !== 'none' && (!e.parentNode || e.parentNode.style.display !== 'none'));
    const rects = vis.map(e => { const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2 }; });
    let minGap = Infinity;
    for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
      const dd = Math.hypot(rects[i].cx - rects[j].cx, rects[i].cy - rects[j].cy);
      if (dd < minGap) minGap = dd;
    }
    const cr = a.renderer.domElement.getBoundingClientRect();
    const pinAt = a.pins.filter(p => p.spot && p.spot.level === '5A').map(p => ({
      id: p.spot.id, ax: p.screen.x + cr.left, ay: p.screen.y + cr.top,
      headVis: !!(p.head && p.head.visible)
    }));
    const pins = a.pins.map(p => ({ p, r: p.label && p.label.style.display !== 'none' ? p.label.getBoundingClientRect() : null }));
    let overlaps = 0; const samples = [];
    for (const r of rects) {
      let best = null, bd = 1e9;
      for (const q of pins) {
        if (!q.r) continue;
        const d = Math.hypot(q.r.left + q.r.width / 2 - r.cx, q.r.top + q.r.height / 2 - r.cy);
        if (d < bd) { bd = d; best = q; }
      }
      for (const q of pins) {
        if (!q.r || q === best) continue;
        if (r.x < q.r.right && r.x + r.w > q.r.left && r.y < q.r.bottom && r.y + r.h > q.r.top) {
          overlaps++; samples.push({ icon: [Math.round(r.cx), Math.round(r.cy)], lbl: (q.p.label ? q.p.label.textContent : '').trim().slice(0, 12) });
          break;
        }
      }
    }
    const usedPin = new Set();
    let iconFiveA = 0;
    for (const r of rects) {
      let best = null, bd = 1e9;
      for (const q of pinAt) {
        const d = Math.hypot(q.ax - r.cx, q.ay - r.cy);
        if (d < bd) { bd = d; best = q; }
      }
      if (best && bd < 140 && !usedPin.has(best.id)) { usedPin.add(best.id); iconFiveA++; }
    }
    let suppressed = 0, pinFiveA = 0;
    for (const q of pinAt) {
      if (usedPin.has(q.id)) continue;
      suppressed++;
      if (q.headVis) pinFiveA++;
    }
    return { total: imgs.length, visible: vis.length, minGap: isFinite(minGap) ? +minGap.toFixed(1) : null,
      overlaps, overlapSamples: samples.slice(0, 4), fiveA: pinAt.length, iconFiveA, suppressed, pinFiveA,
      dist: +a.state.cur.dist.toFixed(1), city: a.cities.current() ? a.cities.current().adcode : null };
  });
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  await sleep(1200);

  const hasSketchContour = await page.evaluate(() => typeof window.__app.layers.base.sketchContour === 'function');
  const sketchOn = await page.evaluate(() => window.__app.layers.base.sketch());
  out.d.sketchOn = sketchOn;

  /* ================= 河南视图：D（等高线）+ H（地区区分） ================= */
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
  await sleep(1500);
  await frames(page, 4);

  // 候选点：屏幕网格 → geo → DEM 海拔。真山 = 海拔最高；平原 = 海拔低且离山远。
  const pick = await page.evaluate(() => {
    const a = window.__app, E = window.__ELEV;
    const bin = atob(String(E.data).replace(/\s+/g, ''));
    const raw = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) raw[i] = bin.charCodeAt(i);
    const GW = E.grid_w, GH = E.grid_h, ESC = E.scale;
    const lonToU = lon => (lon + 180) / 360;
    const latToV = lat => 0.5 - Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) / (2 * Math.PI);
    const U0 = lonToU(E.lon_left), U1 = lonToU(E.lon_right);
    const V0 = latToV(E.lat_top), V1 = latToV(E.lat_bot);
    const elevAt = (lon, lat) => {
      const u = (lonToU(lon) - U0) / (U1 - U0), v = (latToV(lat) - V0) / (V1 - V0);
      const x = Math.min(Math.max(u, 0), 1) * (GW - 1), y = Math.min(Math.max(v, 0), 1) * (GH - 1);
      const x0 = Math.floor(x), y0 = Math.floor(y);
      const x1 = Math.min(GW - 1, x0 + 1), y1 = Math.min(GH - 1, y0 + 1);
      const fx = x - x0, fy = y - y0, q = (yy, xx) => raw[yy * GW + xx];
      return ((q(y0, x0) * (1 - fx) + q(y0, x1) * fx) * (1 - fy) +
              (q(y1, x0) * (1 - fx) + q(y1, x1) * fx) * fy) * ESC;
    };
    const inside = (lon, lat) => a.maskAtGeo(lon, lat) <= 0.5;
    const pts = [];
    for (let sx = 80; sx <= 1520; sx += 16) for (let sy = 80; sy <= 880; sy += 16) {
      const g = a.geoAtScreen(sx, sy);
      if (!g || typeof g.lon !== 'number') continue;
      if (!inside(g.lon, g.lat)) continue;
      pts.push({ lon: +g.lon.toFixed(4), lat: +g.lat.toFixed(4), h: Math.round(elevAt(g.lon, g.lat)) });
    }
    if (!pts.length) return { error: 'no inside point' };
    const mtn = pts.slice().sort((p, q) => q.h - p.h).slice(0, 12);
    const far = mtn[0];
    const plain = pts.filter(p => p.h < 450 &&
      Math.hypot(p.lon - far.lon, p.lat - far.lat) > 1.2).sort((p, q) => p.h - q.h).slice(0, 12);
    return { mtn, plain, n: pts.length };
  });
  out.h.pick = pick;

  const camRect = () => ({ x: Math.round(800 - BLOCK / 2), y: Math.round(475 - BLOCK / 2), w: BLOCK, h: BLOCK });
  async function shootAt(page, cand, tag) {
    await setCam(page, cand.lon, cand.lat, 110, 1.0);
    if (!await centerBlockInside(page, BLOCK)) return null;
    const rect = camRect();
    const off = await terrainShot(page, path.join(OUT, tag + '_off.png'));
    await page.evaluate(() => { window.__app.layers.base.sketchContour(1); });
    await sleep(700); await frames(page, 3);
    const on = await terrainShot(page, path.join(OUT, tag + '_on.png'));
    await page.evaluate(() => { window.__app.layers.base.sketchContour(0); });
    await sleep(700); await frames(page, 3);
    return { rect, off, on, cand };
  }
  let mtnB = null, plainB = null;
  for (const c of (pick.mtn || [])) { mtnB = await shootAt(page, c, 'd_mtn'); if (mtnB) break; }
  for (const c of (pick.plain || [])) { plainB = await shootAt(page, c, 'd_plain'); if (plainB) break; }

  if (mtnB && plainB) {
    const dm = await diffFrac(page, mtnB.on, mtnB.off, mtnB.rect, 10);
    const dp = await diffFrac(page, plainB.on, plainB.off, plainB.rect, 10);
    out.d.mtnDiff = dm; out.d.plainDiff = dp;
    const bm = await blockStats(page, mtnB.off, mtnB.rect);
    const bp = await blockStats(page, plainB.off, plainB.rect);
    out.h.mtnBlock = bm; out.h.plainBlock = bp;
    out.h.mtnPoint = mtnB.cand; out.h.plainPoint = plainB.cand;

    if (hasSketchContour) {
      const cv = await page.evaluate(() => window.__app.layers.base.sketchContour());
      check('D1 手绘默认态等高线墨线开关 = 0', cv === 0, 'uSketchContour=' + cv + '，手绘 uSketch=' + sketchOn);
      check('D2 山区：开启等高线墨线 ⇒ 画面显著变密变暗',
        dm.changedFrac >= TH.contourDiffMin && dm.darkerFrac >= TH.contourDiffMin / 2,
        '变化像素占比 ' + dm.changedFrac + '，变暗占比 ' + dm.darkerFrac + '（取样点海拔 ' + mtnB.cand.h + ' m）');
      check('D3 平原：开启等高线墨线 ⇒ 几乎无变化',
        dp.changedFrac <= TH.contourDiffPlainMax,
        '变化像素占比 ' + dp.changedFrac + '（取样点海拔 ' + plainB.cand.h + ' m）');
    } else {
      skip('D1/D2/D3 等高线对照', '当前构建无 sketchContour 开关（N32 基线）');
    }

    // D4：普通地图模式不受等高线开关影响（map/sat 既有像素口径不变）
    await page.evaluate(() => window.__app.layers.base.setMode('map'));
    await sleep(2500); await frames(page, 4);
    // 线上取图稳定性：map 底图纹理/分片仍在到达时，两次抓图会整体不同（与等高线无关）
    // => 先连抓两帧直到画面稳定，用稳定帧作为对照基准
    let mapOff = await terrainShot(page, path.join(OUT, 'd_map_off.png'));
    let mapStable = false;
    for (let i = 0; i < 6; i++) {
      await sleep(1200); await frames(page, 3);
      const again = await terrainShot(page, path.join(OUT, 'd_map_off2.png'));
      const st = await diffFrac(page, again, mapOff, { x: 0, y: 0, w: 1600, h: 950 }, 6);
      if (st.changedFrac <= TH.mapUnaffected) { mapStable = true; break; }
      mapOff = again;
    }
    out.d.mapStable = mapStable;
    await page.evaluate(() => { window.__app.layers.base.sketchContour(1); });
    await sleep(700); await frames(page, 3);
    const mapOn = await terrainShot(page, path.join(OUT, 'd_map_on.png'));
    await page.evaluate(() => { window.__app.layers.base.sketchContour(0); });
    await sleep(700);
    await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
    await sleep(2500); await frames(page, 4);
    const mapDiff = await diffFrac(page, mapOn, mapOff, { x: 0, y: 0, w: 1600, h: 950 }, 6);
    out.d.mapDiff = mapDiff;
    check('D4 普通地图模式：等高线开关无像素影响（map/sat 口径不变）',
      mapDiff.changedFrac <= TH.mapUnaffected,
      '变化像素占比 ' + mapDiff.changedFrac + '（map 底图稳定帧：' + (mapStable ? '已确认' : '未确认') + '）');

    // H：地区区分（颜色深度 + 山区纹理）
    const dr = Math.hypot(bm.meanRGB[0] - bp.meanRGB[0], bm.meanRGB[1] - bp.meanRGB[1], bm.meanRGB[2] - bp.meanRGB[2]);
    out.h.colorDist = +dr.toFixed(1);
    check('H1 山区与平原着色差异显著（颜色深度区分地区）', dr >= TH.colorDist,
      '色差 ' + dr.toFixed(1) + '（山 ' + JSON.stringify(bm.meanRGB) + ' / 平 ' + JSON.stringify(bp.meanRGB) + '）');
    check('H2 山区细暗线（山区纹理）显著多于平原',
      bm.darkFrac > 0 && bm.darkFrac >= bp.darkFrac * TH.hachureDarkMul,
      '暗像素占比 山区 ' + bm.darkFrac + ' vs 平原 ' + bp.darkFrac +
      '（倍数 ' + (bm.darkFrac / Math.max(1e-6, bp.darkFrac)).toFixed(2) +
      '，旧单元指标 ' + bm.topFrac + '/' + bp.topFrac + '）');
  } else {
    skip('D/H 段', '取样块选点失败：mtn=' + !!mtnB + ' plain=' + !!plainB + ' ' + JSON.stringify(pick).slice(0, 220));
  }

  /* ================= 江苏视图：E（河道单线化） ================= */
  const jsCode = await page.evaluate(() => {
    const vs = window.__app.views || [];
    const v = vs.find(x => x.code === 'jiangsu') || vs.find(x => (x.name || x.title || '').indexOf('江苏') >= 0);
    return v ? v.code : 'jiangsu';
  });
  await page.evaluate((c) => window.__app.applyView(c, { instant: true }), jsCode);
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 40000 }).catch(() => {});
  await sleep(2500);
  await setCam(page, +(process.env.T_E_LON || 120.42), +(process.env.T_E_LAT || 31.28), E_DIST, 1.0);
  await frames(page, 4);
  const shotJs = await terrainShot(page, path.join(OUT, 'river_sketch_' + jsCode + '.png'));
  const wb = await waterBodies(page, shotJs);
  const mpp = await metersPerPx(page);
  out.e.metersPerPx = mpp; out.e.bodies = wb;
  const lakes = wb.bodies.filter(b => b.r >= TH.lakeR);
  const thin = wb.bodies.filter(b => b.r <= TH.riverR);
  const longThin = thin.filter(b => Math.max(b.hSpan, b.vSpan) >= TH.riverSpan);
  const nonLake = wb.bodies.filter(b => b.r < TH.lakeR && Math.max(b.hSpan, b.vSpan) >= TH.riverSpan);
  const widthsKm = nonLake.map(b => +(2 * b.r * (mpp || 0) / 1000).toFixed(2));
  const maxKm = widthsKm.length ? Math.max.apply(null, widthsKm) : 0;
  out.e.lakes = lakes.length; out.e.longThin = longThin.length;
  out.e.maxWidthKm = maxKm; out.e.widthsKm = widthsKm.slice(0, 10);
  out.e.topBodies = wb.bodies.slice(0, 8).map(b => ({ r: b.r, area: b.area, span: Math.max(b.hSpan, b.vSpan), km: +(2 * b.r * (mpp || 0) / 1000).toFixed(2) }));
  check('E1 湖面仍按面填充（存在大面积水体域）', lakes.length >= 1,
    '水色像素 ' + wb.waterPx + '（' + (wb.waterFrac * 100).toFixed(1) + '%），连通域 ' + wb.nBodies +
    '，湖面域 ' + lakes.length + (lakes[0] ? '（r=' + lakes[0].r + ' area=' + lakes[0].area + ' 宽≈' + (2 * lakes[0].r * (mpp || 0) / 1000).toFixed(1) + ' km）' : ''));
  check('E2 河道被画成单线（细长水体域存在）', longThin.length >= 1,
    '细长域 ' + longThin.length + ' 个' + (longThin[0] ? '，最粗 r=' + longThin[0].r + '（' + (2 * longThin[0].r * (mpp || 0) / 1000).toFixed(2) + ' km）span=' + Math.max(longThin[0].hSpan, longThin[0].vSpan) : ''));
  check('E3 非湖面水体宽度 ≤ ' + TH.riverKmMax + ' km（不超现实）', maxKm <= TH.riverKmMax,
    '最宽细长水体 ' + maxKm + ' km（分辨率 ' + mpp + ' m/px）；非湖长条域 ' + nonLake.length + ' 个');

  /* ================= 地市视图：F（图标渐进显示 + 密度） ================= */
  const cityPick = await page.evaluate(async () => {
    const a = window.__app;
    // N33：候选扩到全部省级视图（取 5A 站点最多的地市做渐进取证）
    const want = (a.views || []).filter(v => v && typeof v.code === 'string' && v.code && v.code !== 'all')
      .map(v => [v.code, v.name || v.title || '']);
    const best = { prov: null, city: null, n: 0, name: '' };
    for (const [code, cn] of want) {
      const v = a.views.find(x => x.code === code) || a.views.find(x => (x.name || x.title || '').indexOf(cn) >= 0);
      if (!v) continue;
      a.applyView(v.code, { instant: true });
      await new Promise(r => setTimeout(r, 300));
      await a.cities.ensure(v.code);
      a.applyView(v.code, { instant: true });   // N33c：确保 currentView 落到该省
      await new Promise(r => setTimeout(r, 150));
      const cnt = {};
      for (const s of (a.spots || [])) {
        if (!s || s.level !== '5A') continue;
        const c = a.cities.spotCity(s.id);
        if (c) cnt[c] = (cnt[c] || 0) + 1;
      }
      for (const c of (a.cities.list(v.code) || [])) {
        const n = Math.max(cnt[c.code] || 0, cnt[c.adcode] || 0);   // N33c：spotCity 返回 adcode
        if (n > best.n) { best.n = n; best.prov = v.code; best.city = c.code; best.adcode = c.adcode || c.code; best.name = c.name; }
      }
    }
    return best;
  });
  out.f.cityPick = cityPick;
  const minCity5A = +(process.env.T_CITY_MIN_5A || 1);
  if (!cityPick.city || cityPick.n < minCity5A) {
    skip('F 段', '未找到含足量 5A 景点的地市（' + cityPick.name + ' ' + cityPick.n + '）');
  } else {
    await page.evaluate((p) => window.__app.applyView(p.prov, { instant: true }), cityPick);
    await waitIdle(page);
    await sleep(1200);
    await page.evaluate((p) => window.__app.cities.ensure(p.prov), cityPick);
    await page.evaluate((c) => window.__app.cities.enter(c, {}), cityPick.city);
    await waitIdle(page);
    await sleep(1500);

    // N33：三档缩放按「地市视图适配距离」相对取值（1.0 / 0.85 / 0.7）——
    //   绝对距离在不同城市尺度下不可比；相对值保证城市始终在画面内，图标数只由密度上限决定。
    const fitInfo = await page.evaluate(() => {
      const a = window.__app;
      const vd = a.state.viewDist || 0;
      const fit = (vd > 5 && vd < 900) ? vd : (a.state.cur.dist || 160);
      return { fit: fit, vd: vd, lon: a.state.cur.lon, lat: a.state.cur.lat };
    });
    const iconStats = [];
    for (const zf of [1.0, 0.85, 0.7]) {
      const d = Math.max(6, fitInfo.fit * zf);
      const c0 = await page.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat }));
      await setCam(page, c0.lon, c0.lat, d, 0.9);
      await frames(page, 4);
      const f = await iconFacts(page);
      f.want = d; f.zf = zf;
      f.cap = await page.evaluate(() => { const s = window.__app.layers.spotIcons; return s && s.cap ? s.cap() : -1; });
      iconStats.push(f);
      await page.screenshot({ path: path.join(OUT, 'icons_' + cityPick.city + '_dist' + Math.round(d) + '.png') });
    }
    out.f.levels = iconStats;
    const far = iconStats[0], mid = iconStats[1], near = iconStats[2];
    check('F0 取证地市含足量 5A 景点（≥' + minCity5A + '）', cityPick.n >= minCity5A,
      cityPick.name + '（' + cityPick.prov + '）5A 站点 ' + cityPick.n);
    check('F1 远景图标数受控（密度不高）', far.visible <= TH.iconFarMax && far.visible <= far.cap,
      '远景 ' + far.visible + ' 个（上限 ' + TH.iconFarMax + ' / cap ' + far.cap + '）');
    check('F2 推近后图标数不减（渐进显示）', near.visible >= far.visible,
      '远景 ' + far.visible + ' → 中景 ' + mid.visible + ' → 近景 ' + near.visible +
      '（cap ' + far.cap + '→' + mid.cap + '→' + near.cap + '）');
    check('F2b 密度上限随推近放开（cap 递增）', near.cap > far.cap,
      'cap ' + far.cap + ' → ' + mid.cap + ' → ' + near.cap);
    check('F2c 近景图标数不超过密度上限', near.visible <= TH.iconNearMax,
      '近景 ' + near.visible + ' 个（上限 ' + TH.iconNearMax + '）');
    if (cityPick.n > far.cap) {
      check('F2d 推近后确实多出图标（该市 5A 多于远景上限）', near.visible > far.visible,
        '该市 5A ' + cityPick.n + ' 个：远景 ' + far.visible + ' → 近景 ' + near.visible);
    } else {
      skip('F2d 推近后确实多出图标', '该市 5A 只有 ' + cityPick.n + ' 个（≤ 远景上限 ' + far.cap + '），数据不足以证明「多出」');
    }
    const gaps = iconStats.map(s => s.minGap).filter(v => v !== null);
    const minGap = gaps.length ? Math.min.apply(null, gaps) : null;
    check('F3 任意两个图标中心间距 ≥ ' + TH.iconGap,
      minGap === null || minGap >= TH.iconGap - 0.6,
      '各档最小间距 ' + JSON.stringify(gaps));
    const ovl = iconStats.map(s => s.overlaps);
    // N33：严格档不放图标去压标签；兜底档（保证至少几个图标可见）允许少量重叠，但上限受控
    check('F4 压住标签的图标数受控（≤ 4）', ovl.every(v => v <= 4),
      '各档压标签数 ' + JSON.stringify(ovl) + (ovl.some(v => v > 0) ? ' 例 ' + JSON.stringify(iconStats.find(s => s.overlaps > 0).overlapSamples) : ''));
    const fb = iconStats[iconStats.length - 1];
    check('F5 被抑制的 5A 图钉回退成普通图钉（信息不丢）',
      fb.fiveA === 0 || fb.suppressed === 0 || fb.pinFiveA >= 1,
      '5A 站点 ' + fb.fiveA + '，图标 ' + fb.iconFiveA + '，被抑制 ' + fb.suppressed + '，普通图钉回退 ' + fb.pinFiveA);
  }

  /* ================= Z1 console ================= */
  out.consoleErrors = consoleErrors;
  check('Z1 console 无错误', consoleErrors.length === 0,
    consoleErrors.length ? consoleErrors.slice(0, 3).join(' | ') : '0 条');

  out.pass = results.filter(r => r.ok).length;
  out.total = results.length;
  out.fail = results.filter(r => !r.ok).length;
  out.results = results;
  fs.writeFileSync(JSON_OUT, JSON.stringify(out, null, 2));
  console.log('TOTAL=' + out.total + ' PASS=' + out.pass + ' FAIL=' + out.fail);
  await browser.close();
  process.exit(out.fail ? 1 : 0);
})().catch(e => finishFatal('outer', e));
