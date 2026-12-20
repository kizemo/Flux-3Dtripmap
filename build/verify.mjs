import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
import { fileURLToPath as __f2p, pathToFileURL as __p2u } from 'node:url';
import __np from 'node:path';
const ROOT = __np.resolve(__np.dirname(__f2p(import.meta.url)), '..');
const PAGE = __p2u(__np.join(ROOT, 'dist/sh/index.html')).href;
const OUT = __np.join(ROOT, 'build', 'verify');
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
// 截图只是取证产物、不参与任何判据。G: 盘偶发 open 失败（errno -4094 UNKNOWN，非磁盘空间问题），
// 这里重试 3 次；仍失败只打印 WARN，不让环境 I/O 抖动盖掉判据结果。
const shot = async path => {
  for (let i = 0; i < 3; i++) {
    try { await page.screenshot({ path }); return true; }
    catch (e) {
      if (i === 2) { console.log(`WARN  截图写入失败（环境 I/O 抖动，非判据）：${path}  ${String(e.message).slice(0, 120)}`); return false; }
      await page.waitForTimeout(1000);
    }
  }
};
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
  await shot(OUT + '\\err_notready.png');
  throw e;
}
console.log('ready in', ((Date.now() - t0) / 1000).toFixed(1), 's');
await page.waitForTimeout(2500);
await shot(OUT + '\\00_overview.png');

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
// 等待「当前站图钉进入视野 + 发光」：按渲染帧计预算，不按墙钟。
// 相机缓动是每帧 k=0.14 的指数衰减（app.js:1463）；fly-to 跳得最远的三站
// （#72 黄山 592 / #61 象山 469 / #55 千岛湖 437 世界单位）实测要 12–13 帧
// 才能把图钉推进 app.js:1496 的 vis 判据范围。
// 软件 GL（SwiftShader）下本项目只有 ~1.8 fps，原先 120×50ms ≈ 6–7.7 s 只够跑 11–14 帧，
// 恰好卡在边界上 ⇒ 帧率一抖就是假失败（#55 千岛湖 已复现两次；相机收敛后图钉就在屏幕中心）。
// 改为页面内按 rAF 轮询：上限 60 帧（最坏站所需帧数的 ~4.6 倍）+ 120 s 墙钟兜底；
// 真有取景缺陷时照样会在上限后判失败，判据本身不变。
const waitPinInView = () => page.evaluate(() => new Promise(res => {
  const a = window.__app, t = performance.now();
  let n = 0;
  const chk = () => {
    const p = a.pinScreen(a.state.active);
    const ok = !!(p && p.vis) && a.glow(a.state.active) > 0.15;
    if (ok || ++n >= 60 || performance.now() - t > 120000) res(ok);
    else requestAnimationFrame(chk);
  };
  chk();
}));
for (let i = 0; i < order.length; i++) {
  await page.evaluate(i => window.__tour.goto(i), i);
  const tw = Date.now();
  const vis = await waitPinInView();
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
      hasPhoto: !!(window.__PHOTOS && window.__PHOTOS[s.active]),
      nophoto: !!d.querySelector('.d-nophoto'),
      glow: a.glow(s.active),
      pin, dist: s.cur.dist, vex: s.vex,
      shown: Array.from(document.querySelectorAll('#labels .lbl')).filter(e => e.style.display !== 'none').length
    };
  });
  const name = await page.evaluate(id => window.__SPOTS.find(s => s.id === id).name, st.active);
  report.stations.push({ i, id: st.active, name, title: st.title, imgW: st.imgW, glow: +st.glow.toFixed(2),
                         dist: Math.round(st.dist), shown: st.shown, waitMs, vis });
  if (st.title !== name) fail(`#${i} 标题不符: 面板「${st.title}」 vs 站点「${name}」`);
  // 2578 站里只有 76 站有实拍照片（其余走 .d-nophoto 占位卡）：有照片才要求照片加载与来源标注
  if (st.hasPhoto) {
    if (!(st.imgW > 0)) fail(`#${i} ${name} 照片未加载`);
    if (!st.cap || st.cap.indexOf('来源') < 0) fail(`#${i} ${name} 缺少图片来源标注`);
  } else if (!st.nophoto) {
    fail(`#${i} ${name} 无照片但缺少占位卡 .d-nophoto`);
  }
  if (!(st.glow > 0.15)) fail(`#${i} ${name} 图钉未发光 glow=${st.glow}`);
  if (!st.pin || !st.pin.vis) fail(`#${i} ${name} 图钉不在视野内 (wait ${waitMs}ms)`);
  if (shotIdx.has(i)) await shot(`${OUT}\\station_${String(i).padStart(2, '0')}_${name}.png`);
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
await shot(OUT + '\\01_sidebar_collapsed.png');
await page.click('#sideToggle');
await page.waitForTimeout(600);

// ---------- 闪烁检测（相机静止后连续取样） ----------
await settle();
// 相机缓动是指数衰减（app.js tick 里 k=0.14，无吸附到目标），settle 的阈值只保证「接近」，
// 残差在取样窗口里仍会把标签推走 1–2px（diag_drift 实测：settle 放行时 d=0.00143 → 漂移 1.42px；
// 相机硬冻结后漂移 0）。叠加 app.js:1078「运动时小数坐标、静止时取整」的切换跳变（≤1px）。
// 因此取样前先等标签 transform 连续 3 帧不变；判据阈值（0.12 / 1.2px）不动，
// 只保证「相机确实静止」。若标签真的持续抖动，等不到稳定就会超时进入取样，照样判失败。
// 2026-12-20：全量 verify 实测在 pre-stable 已报 3 帧不变之后仍出现 label#195 侧翻 50px
// （up→down = 28 + 标签高）。根因：settle 的 d<0.0015 放行时相机离目标还有 ~1.6px 残差
// （48.67×0.0014 世界单位 ×≈24px/单位），指数缓动尾段亚像素移动每帧还会让个别标签跨整数像素
// 取整边界；避让算法没有滞回，切线上的一个 1px 变化就会把某标签换到另一个候选位（up↔down 正好
// 50px）。冻结相机（cur←cam）后连测 60 帧 0 漂移，live 收敛到 1e-7 后 60 帧 0 漂移（reports/
// p4_flicker_probe2.log）。所以取样前先等「相机真正收敛」（相对残差 < 2e-5 ≈ 0.01px），再数 3 帧
// 标签不变——判据阈值（0.12 / 1.2px）不动。
await page.waitForFunction(() => {
  const s = window.__app.state, c = s.cur, g = s.cam;
  const r = Math.abs(Math.log(c.dist / g.dist)) + Math.abs(c.lon - g.lon) + Math.abs(c.lat - g.lat) +
            Math.abs(c.bearing - g.bearing) + Math.abs(c.pitch - g.pitch);
  return r < 2e-5;
}, null, { timeout: 120000 });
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
