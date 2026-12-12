import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\verify';
fs.mkdirSync(OUT, { recursive: true });

const report = { errors: [], consoleErrors: [], stations: [], fails: [], extra: {} };
const fail = m => { report.fails.push(m); console.log('FAIL:', m); };

const browser = await chromium.launch({
  executablePath: EDGE,
  headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
page.on('pageerror', e => report.errors.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') report.consoleErrors.push(m.text().slice(0, 400)); });

console.log('loading page…');
const t0 = Date.now();
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
try {
  await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
} catch (e) {
  console.log('NOT READY. pageErrors=', JSON.stringify(report.errors.slice(0, 8)));
  console.log('consoleErrors=', JSON.stringify(report.consoleErrors.slice(0, 8)));
  await page.screenshot({ path: OUT + '\\err_notready.png' });
  throw e;
}
console.log('ready in', ((Date.now() - t0) / 1000).toFixed(1), 's');
await page.waitForTimeout(2500);
await page.screenshot({ path: OUT + '\\00_overview.png' });

// ---------- 通用工具 ----------
const sample = () => page.evaluate(() => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = 200; t.height = 120;
  const g = t.getContext('2d');
  g.drawImage(c, 0, 0, 200, 120);
  const d = g.getImageData(0, 0, 200, 120).data;
  let sum = 0, sum2 = 0, n = 0, uniq = new Set();
  for (let i = 0; i < d.length; i += 4) {
    const v = (d[i] + d[i + 1] + d[i + 2]) / 3;
    sum += v; sum2 += v * v; n++;
    if (i % 400 === 0) uniq.add(d[i] + ',' + d[i + 1] + ',' + d[i + 2]);
  }
  const mean = sum / n;
  return { mean: +mean.toFixed(2), std: +Math.sqrt(sum2 / n - mean * mean).toFixed(2), uniq: uniq.size };
});

// 等待相机动画收敛（cur 追上 cam）
// 默认上限 60 s：软件渲染下本项目约 0.4–0.6 s/帧，缓动收敛要 40+ 帧，原先的 8 s 上限
// 只够跑 13 帧左右，相机没收敛就开始取样，会把「DOM 标签抖动」判据打成假失败。
const settle = (ms = 60000) => page.evaluate(timeout => new Promise(res => {
  const s = window.__app.state;
  const t = performance.now();
  const chk = () => {
    const c = s.cur, g = s.cam;
    const d = Math.abs(Math.log(c.dist / g.dist)) + Math.abs(c.lon - g.lon) * 1e-3 +
              Math.abs(c.lat - g.lat) * 1e-3 + Math.abs(c.bearing - g.bearing) * 1e-2;
    if (d < 0.0015 || performance.now() - t > timeout) res(+d.toFixed(5));
    else requestAnimationFrame(chk);
  };
  chk();
}), ms);

const s0 = await sample();
report.extra.initialSample = s0;
console.log('initial sample', JSON.stringify(s0));
if (s0.std < 5) fail('初始画面疑似空白/纯色: ' + JSON.stringify(s0));

// ---------- 逐站导览核对 ----------
const order = await page.evaluate(() => window.__tour.order);
console.log('stations:', order.length);
const shotIdx = new Set([0, 8, 20, 36, 52, 70]);
const waits = [];
for (let i = 0; i < order.length; i++) {
  await page.evaluate(i => window.__tour.goto(i), i);
  const tw = Date.now();
  let vis = false;
  for (let k = 0; k < 120; k++) {
    vis = await page.evaluate(() => {
      const a = window.__app, p = a.pinScreen(a.state.active);
      return !!(p && p.vis) && a.glow(a.state.active) > 0.15;
    });
    if (vis) break;
    await page.waitForTimeout(50);
  }
  const waitMs = Date.now() - tw;
  waits.push(waitMs);
  await page.waitForTimeout(200);
  const st = await page.evaluate(() => {
    const a = window.__app;
    const d = document.getElementById('detail');
    const img = d.querySelector('.d-photo img');
    const s = a.state;
    const pin = a.pinScreen(s.active);
    return {
      active: s.active,
      title: (d.querySelector('h2') || {}).textContent,
      cap: (d.querySelector('.d-cap') || {}).textContent,
      imgW: img ? img.naturalWidth : 0,
      glow: a.glow(s.active),
      pin, dist: s.cur.dist, vex: s.vex,
      shown: Array.from(document.querySelectorAll('#labels .lbl')).filter(e => e.style.display !== 'none').length
    };
  });
  const name = await page.evaluate(id => window.__SPOTS.find(s => s.id === id).name, st.active);
  report.stations.push({ i, id: st.active, name, title: st.title, imgW: st.imgW, glow: +st.glow.toFixed(2),
                         dist: Math.round(st.dist), shown: st.shown, waitMs, vis });
  if (st.title !== name) fail(`#${i} 标题不符: 面板「${st.title}」 vs 站点「${name}」`);
  if (!(st.imgW > 0)) fail(`#${i} ${name} 照片未加载`);
  if (!st.cap || st.cap.indexOf('来源') < 0) fail(`#${i} ${name} 缺少图片来源标注`);
  if (!(st.glow > 0.15)) fail(`#${i} ${name} 图钉未发光 glow=${st.glow}`);
  if (!st.pin || !st.pin.vis) fail(`#${i} ${name} 图钉不在视野内 (wait ${waitMs}ms)`);
  if (shotIdx.has(i)) await page.screenshot({ path: `${OUT}\\station_${String(i).padStart(2, '0')}_${name}.png` });
  if (i % 10 === 0) console.log(`  ...${i}/${order.length} ${name} wait=${waitMs}ms`);
}
waits.sort((a, b) => a - b);
report.extra.cameraWait = { p50: waits[Math.floor(waits.length / 2)], p90: waits[Math.floor(waits.length * 0.9)], max: waits[waits.length - 1] };

// ---------- 自动导览是否自己推进 ----------
await page.evaluate(() => window.__tour.play());
const idxA = await page.evaluate(() => window.__tour.index());
await page.waitForTimeout(7600);
const idxB = await page.evaluate(() => window.__tour.index());
report.extra.autoplay = { idxA, idxB };
if (idxB === idxA) fail('自动导览未自动推进');
await page.evaluate(() => window.__tour.pause());

// ---------- 侧栏收起后仍可操作地图 ----------
await page.click('#sideToggle');
await page.waitForTimeout(700);
const collapsed = await page.evaluate(() => document.getElementById('sidebar').classList.contains('collapsed'));
if (!collapsed) fail('侧栏未收起');
const snap = () => page.evaluate(() => { const c = window.__app.state.cam; return { b: c.bearing, d: c.dist, lon: c.lon, lat: c.lat }; });
const before = await snap();
// 左键长按 = 平移：经纬度变、方位角不变
await page.mouse.move(800, 500);
await page.mouse.down();
await page.mouse.move(980, 560, { steps: 12 });
await page.mouse.up();
await page.waitForTimeout(500);
const after = await snap();
if (Math.abs(after.lon - before.lon) + Math.abs(after.lat - before.lat) < 0.005) fail('侧栏收起后地图无法平移: ' + JSON.stringify({ before, after }));
if (Math.abs(after.b - before.b) > 0.01) fail('左键拖动不应改变方位角: ' + JSON.stringify({ before, after }));
// 右键长按 = 调水平角度
await page.mouse.move(800, 500);
await page.mouse.down({ button: 'right' });
await page.mouse.move(980, 560, { steps: 12 });
await page.mouse.up({ button: 'right' });
await page.waitForTimeout(500);
const afterRot = await snap();
if (Math.abs(afterRot.b - after.b) < 0.01) fail('侧栏收起后地图无法旋转: ' + JSON.stringify({ before: after.b, after: afterRot.b }));
await page.mouse.wheel(0, -400);
await page.waitForTimeout(400);
const after2 = await page.evaluate(() => window.__app.state.cam.dist);
if (!(after2 < after.d)) fail('侧栏收起后地图无法缩放: ' + after2);
await settle();
const s1 = await sample();
report.extra.collapsedSample = s1;
if (s1.std < 5) fail('侧栏收起后画面空白');
await page.screenshot({ path: OUT + '\\01_sidebar_collapsed.png' });
await page.click('#sideToggle');
await page.waitForTimeout(600);

// ---------- 闪烁检测（相机静止后连续取样） ----------
await settle();
// 相机缓动是指数衰减（app.js tick 里 k=0.14，无吸附到目标），settle 的阈值只保证「接近」，
// 残差在取样窗口里仍会把标签推走 1–2px（diag_drift 实测：settle 放行时 d=0.00143 → 漂移 1.42px；
// 相机硬冻结后漂移 0）。叠加 app.js:1078「运动时小数坐标、静止时取整」的切换跳变（≤1px）。
// 因此取样前先等标签 transform 连续 3 帧不变；判据阈值（0.12 / 1.2px）不动，
// 只保证「相机确实静止」。若标签真的持续抖动，等不到稳定就会超时进入取样，照样判失败。
const stableFrames = await page.evaluate(async () => {
  const snap = () => Array.from(document.querySelectorAll('#labels .lbl'))
    .map(e => (e.style.display === 'none' ? 'x' : (e.style.transform || ''))).join('|');
  let prev = snap(), same = 0;
  for (let i = 1; i <= 60 && same < 3; i++) {
    await new Promise(r => requestAnimationFrame(() => setTimeout(r, 60)));
    const cur = snap();
    same = cur === prev ? same + 1 : 0;
    prev = cur;
  }
  return same;
});
report.extra.flickerStableFrames = stableFrames;
console.log('flicker pre-stable frames =', stableFrames);
const flick = await page.evaluate(async () => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = 200; t.height = 120;
  const g = t.getContext('2d');
  const frames = [], labelPos = [];
  for (let i = 0; i < 20; i++) {
    g.drawImage(c, 0, 0, 200, 120);
    frames.push(g.getImageData(0, 0, 200, 120).data);
    labelPos.push(Array.from(document.querySelectorAll('#labels .lbl')).map(e => {
      const m = /translate3d\(([-\d.]+)px,\s*([-\d.]+)px/.exec(e.style.transform || '');
      return m ? { x: parseFloat(m[1]), y: parseFloat(m[2]), on: e.style.display !== 'none' } : { x: 0, y: 0, on: false };
    }));
    await new Promise(r => requestAnimationFrame(() => setTimeout(r, 90)));
  }
  let maxDiff = 0, maxRatio = 0, sumRatio = 0;
  for (let k = 1; k < frames.length; k++) {
    const a = frames[k - 1], b = frames[k];
    let changed = 0;
    for (let p = 0; p < a.length; p += 4) {
      const d = Math.abs(a[p] - b[p]) + Math.abs(a[p + 1] - b[p + 1]) + Math.abs(a[p + 2] - b[p + 2]);
      if (d > maxDiff) maxDiff = d;
      if (d > 12) changed++;
    }
    const r = changed / (200 * 120);
    if (r > maxRatio) maxRatio = r;
    sumRatio += r;
  }
  let drift = 0, driftLabel = '';
  const base = labelPos[0];
  for (let k = 1; k < labelPos.length; k++) {
    for (let j = 0; j < base.length; j++) {
      if (!base[j].on || !labelPos[k][j].on) continue;
      const dx = Math.abs(base[j].x - labelPos[k][j].x), dy = Math.abs(base[j].y - labelPos[k][j].y);
      if (dx + dy > drift) { drift = dx + dy; driftLabel = 'label#' + j; }
    }
  }
  return { maxDiff, maxChangedRatio: +maxRatio.toFixed(4), meanChangedRatio: +(sumRatio / (frames.length - 1)).toFixed(4),
           labelDriftPx: +drift.toFixed(2), driftLabel };
});
report.extra.flicker = flick;
console.log('flicker', JSON.stringify(flick));
if (flick.maxChangedRatio > 0.12) fail('画面大面积闪烁 changedRatio=' + flick.maxChangedRatio);
if (flick.labelDriftPx > 1.2) fail('DOM 标签抖动 ' + flick.labelDriftPx + 'px @' + flick.driftLabel);

// 帧率粗测（软件渲染，仅参考）
const fps = await page.evaluate(() => new Promise(res => {
  let n = 0; const t = performance.now();
  const f = () => { n++; if (performance.now() - t < 1500) requestAnimationFrame(f); else res(Math.round(n / ((performance.now() - t) / 1000))); };
  requestAnimationFrame(f);
}));
report.extra.fps = fps;
console.log('fps ~', fps);

fs.writeFileSync(OUT + '\\report.json', JSON.stringify(report, null, 1));
console.log('stations checked:', report.stations.length, '| fails:', report.fails.length,
  '| pageErrors:', report.errors.length, '| consoleErrors:', report.consoleErrors.length);
if (report.errors.length) console.log('pageErrors:', report.errors.slice(0, 5));
if (report.consoleErrors.length) console.log('consoleErrors:', report.consoleErrors.slice(0, 5));
await browser.close();
process.exit(report.fails.length ? 1 : 0);
