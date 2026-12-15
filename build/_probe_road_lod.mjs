// 缩放分级验收（2026-12-13g）：默认全景只画高速；放大后依次淡入 国道 → 省道 → 县道
// 判据分两层：① 逻辑层（mesh.visible / fade）② 像素层（按等级差分的墨迹像素数）
// 运行：node G:/SH_tripmap/build/_probe_road_lod.mjs
// 2026-12-13g 修订：量像素前先关掉「当前站」光晕脉冲（app.js tick 里随 performance.now() 正弦变化），
//   否则两帧之间本来就有几百个像素在变，会被误算成「隐藏等级仍有墨迹」；并新增自稳判据（无状态变化两帧墨迹差 = 0）。
import { chromium } from 'playwright-core';
import fs from 'fs';
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\probe';
fs.mkdirSync(OUT, { recursive: true });
const ALL = ['motorway', 'trunk', 'primary', 'secondary'];

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 400)); });
await page.goto(PAGE, { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
await page.waitForTimeout(2500);
// 让画面静止：清掉「当前站」，tick 里 halo/ring/beam/head 就不再随时间脉动
await page.evaluate(() => { window.__app.state.active = -1; });
await page.waitForTimeout(1500);

await page.evaluate(() => {
  const ALL = ['motorway', 'trunk', 'primary', 'secondary'];   // 页面上下文里必须自带，不能引用 Node 侧常量
  const R = window.__ROADS, q = R.meta.quant || 10000;
  const bin = atob(R.data), n = bin.length, buf = new ArrayBuffer(n), u8 = new Uint8Array(buf);
  for (let i = 0; i < n; i++) u8[i] = bin.charCodeAt(i);
  const dv = new DataView(buf), lines = [];
  let p = 0;
  while (p + 12 <= n) {
    const ci = dv.getUint16(p, true), cnt = dv.getUint16(p + 2, true);
    let qx = dv.getInt32(p + 4, true), qy = dv.getInt32(p + 8, true); p += 12;
    const pts = [qx / q, qy / q];
    for (let i = 1; i < cnt && p + 4 <= n; i++) { qx += dv.getInt16(p, true); qy += dv.getInt16(p + 2, true); p += 4; pts.push(qx / q, qy / q); }
    lines.push({ cls: (R.meta.classes || [])[ci] || 'secondary', pts });
  }
  const gl = document.getElementById('gl'), c2 = document.createElement('canvas');
  c2.width = gl.width; c2.height = gl.height;
  const g2 = c2.getContext('2d', { willReadFrequently: true });
  const grab = () => { g2.clearRect(0, 0, c2.width, c2.height); g2.drawImage(gl, 0, 0);
    return { d: g2.getImageData(0, 0, c2.width, c2.height).data, W: c2.width, H: c2.height, dpr: c2.width / gl.clientWidth }; };
  const f = k => new Promise(res => { let i = 0; const t = () => { if (++i >= k) res(); else requestAnimationFrame(t); }; requestAnimationFrame(t); });
  const inkOf = (A, B) => { let ink = 0; const a = A.d, b = B.d;
    for (let j = 0; j < a.length; j += 4) if (Math.abs(a[j] - b[j]) + Math.abs(a[j + 1] - b[j + 1]) + Math.abs(a[j + 2] - b[j + 2]) + Math.abs(a[j + 3] - b[j + 3]) > 24) ink++;
    return ink; };
  window.__lod = {
    async state() {
      const L = window.__app.layers.roads;
      return { vis: L.meshes().filter(m => m.visible).map(m => m.cls), fade: L.fade(), lodOn: L.lodOn() };
    },
    // 逐级差分墨迹（分级保持当前设置，不干预）
    async inks() {
      const L = window.__app.layers.roads, out = {};
      L.set(false); await f(4); const B = grab();
      await f(3); const B2 = grab();
      out.noise = inkOf(B2, B);          // 状态不变连抓两帧：非 0 说明画面里还有东西在动，测量不可信
      L.set(true);
      for (const cls of ALL) {
        ALL.forEach(x => L.setClass(x, x === cls));
        await f(4); const A = grab();
        out[cls] = inkOf(A, B);
      }
      ALL.forEach(x => L.setClass(x, true)); await f(3);
      return out;
    },
    // 某等级在当前相机下的连续性：段中点 ±2 px 命中 / 最长缺口（px）
    continuity(cls) {
      const A = window.__lod._A, B = window.__lod._B;
      const a = A.d, b = B.d, W = A.W, H = A.H, dpr = A.dpr;
      const diff = new Uint8Array(W * H);
      for (let i = 0, j = 0; i < W * H; i++, j += 4) {
        if (Math.abs(a[j] - b[j]) + Math.abs(a[j + 1] - b[j + 1]) + Math.abs(a[j + 2] - b[j + 2]) + Math.abs(a[j + 3] - b[j + 3]) > 24) diff[i] = 1;
      }
      const hit = (x, y, r) => { const px = Math.round(x * dpr), py = Math.round(y * dpr);
        for (let yy = py - r; yy <= py + r; yy++) { if (yy < 0 || yy >= H) continue;
          for (let xx = px - r; xx <= px + r; xx++) { if (xx < 0 || xx >= W) continue; if (diff[yy * W + xx]) return true; } }
        return false; };
      const vw = window.innerWidth, vh = window.innerHeight;
      let seg = 0, hit0 = 0, hit2 = 0, run = 0, runMax = 0, px = 0;
      for (const ln of lines) {
        if (ln.cls !== cls) continue;
        const P = ln.pts, m = P.length >> 1; let r = 0;
        for (let k = 0; k < m - 1; k++) {
          const s0 = window.__app.projectGeo(P[2 * k], P[2 * k + 1]), s1 = window.__app.projectGeo(P[2 * k + 2], P[2 * k + 3]);
          if (!s0.vis || !s1.vis) { r = 0; continue; }
          const mx = (s0.x + s1.x) / 2, my = (s0.y + s1.y) / 2;
          if (mx < 6 || my < 6 || mx > vw - 6 || my > vh - 6) { r = 0; continue; }
          if (window.__app.maskAtGeo((P[2 * k] + P[2 * k + 2]) / 2, (P[2 * k + 1] + P[2 * k + 3]) / 2) > 0.5) { r = 0; continue; }
          const len = Math.hypot(s1.x - s0.x, s1.y - s0.y);
          seg++; px += len;
          if (hit(mx, my, 0)) hit0++;
          if (hit(mx, my, 2)) { hit2++; r = 0; } else { r += len; if (r > runMax) runMax = r; }
        }
        if (r > runMax) runMax = r;
      }
      return { cls, seg, hit0: +(hit0 / seg).toFixed(4), hit2: +(hit2 / seg).toFixed(4), longestGapPx: +runMax.toFixed(1), centerPx: Math.round(px) };
    },
    async grabPair(cls) {              // 只开 cls 的帧 A / 全关帧 B
      const L = window.__app.layers.roads;
      L.set(true); ALL.forEach(x => L.setClass(x, x === cls)); await f(4);
      window.__lod._A = grab();
      L.set(false); await f(4); window.__lod._B = grab();
      L.set(true); ALL.forEach(x => L.setClass(x, true)); await f(2);
    }
  };
});

const setCam = c => page.evaluate(v => { const s = window.__app.state; Object.assign(s.cam, v); Object.assign(s.cur, v); }, c);
const frames = (n = 3) => page.evaluate(k => new Promise(res => { let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); }; requestAnimationFrame(f); }), n);

const out = { errs, cerrs, checks: [] };
const check = (name, ok, detail) => { out.checks.push({ name, ok: !!ok, detail }); console.log((ok ? 'PASS ' : 'FAIL ') + name + '  ' + detail); };
const VIEWS = [
  { name: 'default760', dist: 760, expect: ['motorway'] },
  { name: 'd600', dist: 600, expect: ['motorway', 'trunk'] },
  { name: 'd430', dist: 430, expect: ['motorway', 'trunk', 'primary'] },
  { name: 'd260', dist: 260, expect: ['motorway', 'trunk', 'primary', 'secondary'] }
];
for (const v of VIEWS) {
  await setCam({ lon: 120.4, lat: 31.15, dist: v.dist, bearing: -0.42, pitch: 0.92 });
  await frames(6);
  const st = await page.evaluate(() => window.__lod.state());
  const inks = await page.evaluate(() => window.__lod.inks());
  const visOk = v.expect.every(c => st.vis.includes(c)) && st.vis.length === v.expect.length;
  const inkOk = ALL.every(c => (inks[c] > 0) === v.expect.includes(c));
  check(`[${v.name}] visible set = ${v.expect.join('+')}`, visOk, `vis=[${st.vis}] fade=${JSON.stringify(st.fade)}`);
  check(`[${v.name}] ink matches visibility`, inkOk, `ink=${JSON.stringify(inks)}`);
  check(`[${v.name}] 测量自稳（状态不变两帧墨迹差 = 0）`, inks.noise === 0, `noise=${inks.noise}`);
  if (v.name === 'default760') {
    await page.evaluate(() => window.__lod.grabPair('motorway'));
    const c = await page.evaluate(() => window.__lod.continuity('motorway'));
    out.continuityDefault = c;
    check('[default760] motorway continuity hit2 >= 0.97', c.hit2 >= 0.97, JSON.stringify(c));
  }
}
// 分级关闭时四级全画（门禁/探针用）
await page.evaluate(() => window.__app.layers.roads.lod(false));
await setCam({ lon: 120.4, lat: 31.15, dist: 760, bearing: -0.42, pitch: 0.92 });
await frames(6);
const stOff = await page.evaluate(() => window.__lod.state());
check('LOD off => all four classes drawn at default view', stOff.vis.length === 4, `vis=[${stOff.vis}]`);
await page.evaluate(() => window.__app.layers.roads.lod(true));
await page.screenshot({ path: OUT + '\\road_lod_default.png' });
await setCam({ lon: 120.4, lat: 31.15, dist: 260, bearing: -0.42, pitch: 0.92 });
await frames(6);
await page.screenshot({ path: OUT + '\\road_lod_d260.png' });
await browser.close();
fs.writeFileSync(OUT + '\\road_lod_probe.json', JSON.stringify(out, null, 2));
const fails = out.checks.filter(c => !c.ok).length;
console.log(`LOD_CHECKS=${out.checks.length} FAILS=${fails} errs=${JSON.stringify(errs)} cerrs=${JSON.stringify(cerrs)}`);
console.log('PROBE_DONE');
