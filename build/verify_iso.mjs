// 5 小时车程圈（黑区 + 边界）与海拔差异的专项验收脚本
// 判据设计原则：每个断言都有「好/坏」两侧样本，且不依赖人工看图。
// 运行：node build\verify_iso.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const OUT = ROOT + '\\build\\verify';
fs.mkdirSync(OUT, { recursive: true });

const regionSpec = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\region.json', 'utf8'));
const elevSpec = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));
const spots = JSON.parse(fs.readFileSync(ROOT + '\\data\\spots.json', 'utf8')).spots;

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
add('all 76 spots inside boundary (mask=0)', spotOut.length === 0,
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
    const px = Math.round(u * W), py = Math.round(v * H);
    if (px < 0 || py < 0 || px >= W || py >= H) return { name: p.name, want: p.want, oob: true };
    const i = (py * W + px) * 4;
    const r = d[i], g2 = d[i + 1], b = d[i + 2];
    return { name: p.name, want: p.want, rgb: [r, g2, b], blue: b > r + 8 && b > g2 + 2 && b > 90 };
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
    let blue = false;
    if (px >= 0 && py >= 0 && px < W && py < H) {
      const i = (py * W + px) * 4, r = d[i], g2 = d[i + 1], b = d[i + 2];
      blue = b > r + 8 && b > g2 + 2 && b > 90;
    }
    return { mask: window.__app.maskAtGeo(p.lon, p.lat), blue };
  });
}, { pts: samples, ext: { lon0: LON0, lon1: LON1, latTop: LAT_TOP, latBot: LAT_BOT } });

let vInsideMasked = 0, vOutsideNotMasked = 0, vNear = 0;
samples.forEach((p, i) => {
  if (nearBoundary(p.lon, p.lat)) { vNear++; return; }
  const ins = inRegion(p.lon, p.lat);
  const masked = grid[i].mask > 0.5;
  if (ins && masked) vInsideMasked++;
  if (!ins && !masked) vOutsideNotMasked++;
});
add('mask == admin-boundary union (non-edge samples)', vInsideMasked + vOutsideNotMasked === 0,
    `samples=${samples.length} edgeSkipped=${vNear} insideMasked=${vInsideMasked} outsideNotMasked=${vOutsideNotMasked}`);

/* ---------- 6. 渲染颜色：范围内正常着色 / 范围外深蓝（自动选点） ---------- */
const landIn = samples.filter((p, i) => inRegion(p.lon, p.lat) && !grid[i].blue);
const landOut = samples.filter(p => !inRegion(p.lon, p.lat));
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
    const v = [];
    let sr = 0, sg = 0, sb = 0;
    for (let i = 0; i < 25; i++) {
      v.push((d[i * 4] + d[i * 4 + 1] + d[i * 4 + 2]) / 3);
      sr += d[i * 4]; sg += d[i * 4 + 1]; sb += d[i * 4 + 2];
    }
    v.sort((a, b) => a - b);
    r.lum = Math.round(v[12]);
    r.rgb = [Math.round(sr / 25), Math.round(sg / 25), Math.round(sb / 25)];
    return r;
  };
  return { inside: ins.map(pick), outside: outs.map(pick) };
}, { ins: inPts, outs: outPts });

const insideVis = lum.inside.filter(p => p.vis && p.lum !== undefined);
const insideLum = insideVis.length ? Math.min(...insideVis.map(p => p.lum)) : -1;
add('inside region is not dark (lum>=40)', insideLum >= 40,
    `cand=${inPts.length} n=${insideVis.length} minLum=${insideLum}`);

const outVis = lum.outside.filter(p => p.vis && p.rgb && p.mask > 0.5);
const deepBlue = outVis.length > 0 && outVis.every(p => p.rgb[2] > p.rgb[0] + 12 && p.rgb[2] > p.rgb[1] + 4 && p.rgb[2] <= 120);
add('outside region renders deep blue', deepBlue,
    `cand=${outPts.length} n=${outVis.length} rgb=[${outVis.slice(0, 5).map(p => p.rgb.join('/')).join(' ')}]`);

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
  s.cam.lon = pt.lon; s.cam.lat = pt.lat; s.cam.dist = 400; s.cam.pitch = 0.50; s.cam.bearing = 0;
  // 相机是逐帧插值的（软件渲染 ~7fps），必须等它真正飞到近景，否则 Δy 会偏小
  await new Promise(res => {
    const t0 = performance.now();
    const chk = () => {
      const c = s.cur, g = s.cam;
      const done = Math.abs(c.dist - g.dist) < 1 && Math.abs(c.lon - g.lon) < 0.02 && Math.abs(c.lat - g.lat) < 0.02;
      if (done || performance.now() - t0 > 25000) return res();
      requestAnimationFrame(chk);
    };
    chk();
  });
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
const dragPt = await page.evaluate(() => {
  const c = document.getElementById('gl');
  for (let y = 0.45; y <= 0.85; y += 0.05) {
    for (let x = 0.45; x <= 0.85; x += 0.05) {
      const px = Math.round(c.clientWidth * x), py = Math.round(c.clientHeight * y);
      if (document.elementFromPoint(px, py) === c) return { x: px, y: py };
    }
  }
  return null;
});
const box = await page.locator('#gl').boundingBox();
const cx = Math.round(box.x + dragPt.x), cy = Math.round(box.y + dragPt.y);
async function dragTest(kind) {
  await page.evaluate(() => {
    const s = window.__app.state;
    s.cam.lon = 120.4; s.cam.lat = 31.2; s.cam.dist = 600; s.cam.pitch = 0.9; s.cam.bearing = -0.42;
  });
  await settle();
  const snap = () => page.evaluate(() => Object.assign({}, window.__app.state.cam));
  const before = await snap();
  const btn = kind === 'right' ? 'right' : 'left';
  if (kind === 'ctrl') await page.keyboard.down('Control');
  await page.mouse.move(cx, cy);
  await page.mouse.down({ button: btn });
  await page.mouse.move(cx + 140, cy + 70, { steps: 8 });
  await page.mouse.up({ button: btn });
  if (kind === 'ctrl') await page.keyboard.up('Control');
  const after = await snap();
  return { dLon: after.lon - before.lon, dLat: after.lat - before.lat, dBearing: after.bearing - before.bearing };
}
const dLeft = await dragTest('left');
add('left-drag pans (bearing unchanged)', Math.abs(dLeft.dLon) + Math.abs(dLeft.dLat) > 0.05 && Math.abs(dLeft.dBearing) < 1e-6,
    `dLon=${dLeft.dLon.toFixed(3)} dLat=${dLeft.dLat.toFixed(3)} dBearing=${dLeft.dBearing.toFixed(4)}`);
const dCtrl = await dragTest('ctrl');
add('ctrl+left-drag rotates heading', Math.abs(dCtrl.dBearing) > 0.05 && Math.abs(dCtrl.dLon) < 1e-6,
    `dBearing=${dCtrl.dBearing.toFixed(4)} dLon=${dCtrl.dLon.toFixed(4)}`);
const dRight = await dragTest('right');
add('right-drag rotates heading', Math.abs(dRight.dBearing) > 0.05 && Math.abs(dRight.dLon) < 1e-6,
    `dBearing=${dRight.dBearing.toFixed(4)} dLon=${dRight.dLon.toFixed(4)}`);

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
