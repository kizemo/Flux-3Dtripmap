// 公路 ribbon 连续性探针（2026-12-13f，修前 / 修后成对取证）
// 目的：量化「公路是否画成连续的线」，而不是凭肉眼判断（本模型读不了图）。
// 做法：同一相机下，对每个等级单独「只开这一级」抓一帧、再抓一帧全关，做像素差分得到该等级的墨迹；
//       把 roads.json 的折线逐段投影到屏幕，统计每段中点是否落在墨迹里（半径 0 = 正中心像素），
//       并与「中心线像素长 × 有效线宽」的期望墨迹做比。只统计 5 小时范围内（遮罩会隐藏范围外的路）且在视口内的段。
// 运行：node G:\SH_tripmap\build\_probe_road_render.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const OUT = ROOT + '\\build\\probe';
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
await page.evaluate(() => window.__app.layers.roads.lod(false));   // 逐级差分探针：先关掉缩放分级（否则低等级在全景下本就不画）
await page.evaluate(() => { window.__app.state.active = -1; });     // 关掉「当前站」光晕脉冲：tick 里 halo/ring/beam 随 performance.now() 正弦变化，会给差分墨迹带来几百像素噪声
await page.waitForTimeout(1500);

const frames = (n = 3) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);
const setCam = c => page.evaluate(v => {
  const s = window.__app.state;
  Object.assign(s.cam, v); Object.assign(s.cur, v);
}, c);

await page.evaluate(() => {
  const R = window.__ROADS;
  const q = R.meta.quant || 10000;
  const bin = atob(R.data), n = bin.length;
  const buf = new ArrayBuffer(n), u8 = new Uint8Array(buf);
  for (let i = 0; i < n; i++) u8[i] = bin.charCodeAt(i);
  const dv = new DataView(buf);
  const lines = [];
  let p = 0;
  while (p + 12 <= n) {
    const ci = dv.getUint16(p, true), cnt = dv.getUint16(p + 2, true);
    let qx = dv.getInt32(p + 4, true), qy = dv.getInt32(p + 8, true);
    p += 12;
    const cls = (R.meta.classes || [])[ci] || 'secondary';
    const pts = [qx / q, qy / q];
    for (let i = 1; i < cnt && p + 4 <= n; i++) {
      qx += dv.getInt16(p, true); qy += dv.getInt16(p + 2, true); p += 4;
      pts.push(qx / q, qy / q);
    }
    lines.push({ cls, pts });
  }
  const gl = document.getElementById('gl');
  const c2 = document.createElement('canvas');
  c2.width = gl.width; c2.height = gl.height;
  const g2 = c2.getContext('2d', { willReadFrequently: true });
  const grab = () => {
    g2.clearRect(0, 0, c2.width, c2.height);
    g2.drawImage(gl, 0, 0);
    return { d: g2.getImageData(0, 0, c2.width, c2.height).data, W: c2.width, H: c2.height,
             dpr: c2.width / gl.clientWidth };
  };
  const HEX2CLS = { ff4b3e: 'motorway', ff9f1c: 'trunk', ffe066: 'primary', f2f6fa: 'secondary' };
  const hwOf = () => {                      // 直接从材质 uniform 读，避免探针里写死线宽
    const o = {};
    window.__app.scene.traverse(m => {
      const u = m.material && m.material.uniforms;
      if (u && u.uW && u.uRoadPx && u.uColor) {
        const cls = HEX2CLS[u.uColor.value.getHexString()];
        if (cls) o[cls] = { hw: +(u.uW.value * u.uRoadPx.value).toFixed(3), dbl: u.uDouble ? +u.uDouble.value.toFixed(2) : -1 };
      }
    });
    return o;
  };
  window.__probe = {
    lines, grab, hwOf,
    // A = 只开 onlyCls 的帧，B = 全关帧
    measure(A, B, onlyCls) {
      const a = A.d, b = B.d, W = A.W, H = A.H, dpr = A.dpr;
      const diff = new Uint8Array(W * H);
      let ink = 0;
      for (let i = 0, j = 0; i < W * H; i++, j += 4) {
        const dv = Math.abs(a[j] - b[j]) + Math.abs(a[j + 1] - b[j + 1]) +
                   Math.abs(a[j + 2] - b[j + 2]) + Math.abs(a[j + 3] - b[j + 3]);
        if (dv > 24) { diff[i] = 1; ink++; }
      }
      const hitAt = (x, y, r) => {
        const px = Math.round(x * dpr), py = Math.round(y * dpr);
        for (let yy = py - r; yy <= py + r; yy++) {
          if (yy < 0 || yy >= H) continue;
          for (let xx = px - r; xx <= px + r; xx++) {
            if (xx < 0 || xx >= W) continue;
            if (diff[yy * W + xx]) return true;
          }
        }
        return false;
      };
      const vw = window.innerWidth, vh = window.innerHeight;
      const s = { seg: 0, hit: 0, hit0: 0, px: 0, lenSum: 0, lenMax: 0, runPx: 0 };
      for (const ln of lines) {
        if (ln.cls !== onlyCls) continue;
        const P = ln.pts, m = P.length >> 1;
        let runPx = 0;
        for (let k = 0; k < m - 1; k++) {
          const s0 = window.__app.projectGeo(P[2 * k], P[2 * k + 1]);
          const s1 = window.__app.projectGeo(P[2 * k + 2], P[2 * k + 3]);
          if (!s0.vis || !s1.vis) { runPx = 0; continue; }
          const mx = (s0.x + s1.x) / 2, my = (s0.y + s1.y) / 2;
          if (mx < 6 || my < 6 || mx > vw - 6 || my > vh - 6) { runPx = 0; continue; }
          if (window.__app.maskAtGeo((P[2 * k] + P[2 * k + 2]) / 2, (P[2 * k + 1] + P[2 * k + 3]) / 2) > 0.5) { runPx = 0; continue; }
          const len = Math.hypot(s1.x - s0.x, s1.y - s0.y);
          s.seg++; s.px += len; s.lenSum += len; if (len > s.lenMax) s.lenMax = len;
          if (hitAt(mx, my, 0)) s.hit0++;
          if (hitAt(mx, my, 2)) { s.hit++; runPx = 0; } else runPx += len;
        }
        if (runPx > s.runPx) s.runPx = runPx;
      }
      const info = window.__probe.hwOf()[onlyCls] || { hw: 0, dbl: -1 };
      s.hitRate = s.seg ? +(s.hit / s.seg).toFixed(4) : 0;
      s.hit0Rate = s.seg ? +(s.hit0 / s.seg).toFixed(4) : 0;
      s.avgLen = s.seg ? +(s.lenSum / s.seg).toFixed(2) : 0;
      s.lenMax = +s.lenMax.toFixed(1); s.runPx = +s.runPx.toFixed(1); s.px = Math.round(s.px);
      delete s.lenSum;
      const expInk = Math.round(s.px * 2 * info.hw * 0.9);      // 期望墨迹 = 中心线像素长 × 有效线宽
      return { cls: onlyCls, W, H, dpr, hw: info.hw, dbl: info.dbl, ...s, ink,
               expInk, inkRatio: expInk ? +(ink / expInk).toFixed(3) : 0 };
    },
    // 只开一个等级 → 抓帧 → 全关 → 抓帧 → 量（全程在页面内，避免传 6 MB 图像）
    async runClass(k, all) {
      const L = window.__app.layers.roads;
      const f = n => new Promise(res => { let i = 0; const t = () => { if (++i >= n) res(); else requestAnimationFrame(t); }; requestAnimationFrame(t); });
      L.set(true); all.forEach(x => L.setClass(x, x === k));
      await f(4);
      const A = window.__probe.grab();
      L.set(false);
      await f(4);
      const B = window.__probe.grab();
      L.set(true); all.forEach(x => L.setClass(x, true));
      await f(2);
      return window.__probe.measure(A, B, k);
    }
  };
});

const CAMS = [
  { name: 'overview', cam: { lon: 119.75, lat: 31.3, dist: 1080, pitch: 0.74, bearing: -0.42 } },
  { name: 'mid',      cam: { lon: 121.0, lat: 31.1, dist: 320,  pitch: 0.85, bearing: -0.42 } },
  { name: 'close',    cam: { lon: 121.0, lat: 31.1, dist: 120,  pitch: 0.85, bearing: -0.42 } }
];

const out = { errs, cerrs, runs: [] };
for (const c of CAMS) {
  await setCam(c.cam);
  await frames(6);
  const run = { name: c.name, cam: c.cam, classes: [] };
  for (const cls of ALL) {
    const r = await page.evaluate(([k, all]) => window.__probe.runClass(k, all), [cls, ALL]);
    run.classes.push(r);
    console.log(`[${c.name}] ${cls.padEnd(10)} hw=${r.hw}px dbl=${r.dbl} seg=${String(r.seg).padStart(6)} ` +
                `hit0=${r.hit0Rate} hit2=${r.hitRate} ink=${r.ink} exp=${r.expInk} ratio=${r.inkRatio} ` +
                `avgLen=${r.avgLen} longestGap=${r.runPx}px`);
  }
  await page.screenshot({ path: `${OUT}\\road_${c.name}_on.png` });
  run.info = await page.evaluate(() => {
    const s = window.__app.state;
    return { dist: s.cur.dist, pitch: s.cur.pitch, buf: [document.getElementById('gl').width, document.getElementById('gl').height],
             meshes: window.__app.layers.roads.meshes() };
  });
  out.runs.push(run);
}
await browser.close();
const tag = process.argv[2] || '';
fs.writeFileSync(`${OUT}\\road_render_probe${tag}.json`, JSON.stringify(out, null, 2));
console.log('errs=' + JSON.stringify(errs) + ' cerrs=' + JSON.stringify(cerrs));
console.log('PROBE_DONE');
