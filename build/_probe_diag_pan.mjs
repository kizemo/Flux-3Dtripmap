// 2026-12-16 一次性诊断探针：左键平移 + 空白拖动取消选中
// 目的：
//   1) 判定「左键拖动不平移」到底是产品缺陷还是探针判据/钳制副作用
//      （已知 app.js 里 state.cam=目标、state.cur=渲染，setCamTargetWorld 会 clamp 到图幅边界）
//   2) 判定「空白拖动不清选中」是不是探针用了 select(id,true) 触发飞镜头导致点位漂移
// 运行：node G:/SH_tripmap/build/_probe_diag_pan.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\probe';
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 300)); });
await page.goto(PAGE, { waitUntil: 'load', timeout: 300000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 240000 });
await page.waitForTimeout(1500);

const V = { lon: 121.0, lat: 30.0, dist: 600, pitch: 0.74, bearing: 0 };
await page.evaluate(v => {
  const s = window.__app.state;
  for (const k of ['cam', 'cur']) {
    s[k].lon = v.lon; s[k].lat = v.lat; s[k].dist = v.dist; s[k].pitch = v.pitch; s[k].bearing = v.bearing;
  }
  window.__stateKeys = Object.keys(s);
}, V);
await page.waitForTimeout(1500);   // 等动画收敛 cam→cur

const snap = () => page.evaluate(() => {
  const s = window.__app.state;
  return {
    cam: { lon: s.cam.lon, lat: s.cam.lat, dist: s.cam.dist, pitch: s.cam.pitch, bearing: s.cam.bearing },
    cur: { lon: s.cur.lon, lat: s.cur.lat, dist: s.cur.dist, pitch: s.cur.pitch, bearing: s.cur.bearing },
    wc: window.__app.worldOfSpot({ lon: s.cam.lon, lat: s.cam.lat }),
    wu: window.__app.worldOfSpot({ lon: s.cur.lon, lat: s.cur.lat }),
    stateKeys: window.__stateKeys
  };
});

const findBlank = (margin) => page.evaluate((m) => {
  const cv = document.getElementById('gl'), r = cv.getBoundingClientRect();
  const pins = (window.__app.pins || []).filter(p => p.screen && p.screen.vis).map(p => ({ x: p.screen.x, y: p.screen.y }));
  for (let y = 200; y < innerHeight - 160; y += 25) {
    for (let x = 360; x < innerWidth - 460; x += 25) {
      const el = document.elementFromPoint(x, y);
      if (!el || el.id !== 'gl') continue;
      const cx = x - r.left, cy = y - r.top;
      if (pins.some(p => Math.hypot(p.x - cx, p.y - cy) < m)) continue;
      return { x, y, rel: { cx, cy }, pins: pins.length };
    }
  }
  return null;
}, margin);

/* ---------- 1) 左键平移 ---------- */
const before = await snap();
const blank = await findBlank(90);
await page.evaluate(() => {
  window.__ev = [];
  const cv = document.getElementById('gl');
  ['pointerdown', 'pointermove', 'pointerup'].forEach(t =>
    cv.addEventListener(t, e => window.__ev.push([t, e.clientX, e.clientY, e.button]), true));
});
if (blank) {
  await page.mouse.move(blank.x, blank.y);
  await page.mouse.down();
  await page.mouse.move(blank.x + 140, blank.y + 70, { steps: 10 });
  await page.mouse.up();
}
await page.waitForTimeout(1200);
const after = await snap();
const ev = await page.evaluate(() => window.__ev);

const sinP = Math.max(0.28, Math.sin(before.cur.pitch));
const ppk = 950 / (2 * before.cur.dist * Math.tan(Math.PI / 4));     // px / km
const b = before.cur.bearing;
const fx = -Math.sin(b), fy = Math.cos(b), rx = Math.cos(b), ry = Math.sin(b);
const dx = 140, dy = 70;
const expWx = (-dx * rx + dy * fx / sinP) / ppk;
const expWy = (-dx * ry + dy * fy / sinP) / ppk;
const dCam = { x: after.wc.x - before.wc.x, y: after.wc.y - before.wc.y };
const dCur = { x: after.wu.x - before.wu.x, y: after.wu.y - before.wu.y };

const pan = {
  blank, evCount: ev.length, evHead: ev.slice(0, 4), evTail: ev.slice(-2),
  before, after,
  expect: { wx: +expWx.toFixed(3), wy: +expWy.toFixed(3), ppk: +ppk.toFixed(4), sinP: +sinP.toFixed(4) },
  dCam: { x: +dCam.x.toFixed(3), y: +dCam.y.toFixed(3) },
  dCur: { x: +dCur.x.toFixed(3), y: +dCur.y.toFixed(3) },
  camRatio: +((Math.hypot(dCam.x, dCam.y)) / Math.hypot(expWx, expWy)).toFixed(4),
  curRatio: +((Math.hypot(dCur.x, dCur.y)) / Math.hypot(expWx, expWy)).toFixed(4)
};
console.log('DIAG_PAN ' + JSON.stringify(pan));

/* ---------- 2) 空白拖动取消选中（select 不飞镜头 + 拖前重新定位） ---------- */
const sel0 = await page.evaluate(async () => {
  const S = window.__SPOTS || [];
  const id = S[0].id;
  window.__app.select(id, false);
  await new Promise(r => setTimeout(r, 400));
  return { id, active: window.__app.state.active,
           hidden: document.getElementById('detail').classList.contains('hidden') };
});
const blank2 = await findBlank(90);
if (blank2) {
  await page.mouse.move(blank2.x, blank2.y);
  await page.mouse.down();
  await page.mouse.move(blank2.x + 70, blank2.y + 45, { steps: 8 });
  await page.mouse.up();
}
await page.waitForTimeout(400);
const sel1 = await page.evaluate(() => ({
  active: window.__app.state.active,
  hidden: document.getElementById('detail').classList.contains('hidden')
}));
console.log('DIAG_SEL ' + JSON.stringify({ sel0, blank2, sel1 }));

/* ---------- 3) 标签拖动不误选（先确认为空态，再在标签上拖 > 6px） ---------- */
const lbl = await page.evaluate(() => {
  const pins = (window.__app.pins || []).filter(p => p.screen && p.screen.vis && p.label);
  for (const p of pins) {
    const r = p.label.getBoundingClientRect();
    if (r.width > 30 && r.top > 140 && r.left > 360 && r.right < innerWidth - 460) {
      return { x: r.left + r.width / 2, y: r.top + r.height / 2, id: p.spot.id, text: p.label.textContent.trim() };
    }
  }
  return null;
});
if (lbl) {
  await page.mouse.move(lbl.x, lbl.y);
  await page.mouse.down();
  await page.mouse.move(lbl.x + 55, lbl.y + 35, { steps: 8 });
  await page.mouse.up();
}
await page.waitForTimeout(400);
const sel2 = await page.evaluate(() => ({
  active: window.__app.state.active,
  hidden: document.getElementById('detail').classList.contains('hidden')
}));
console.log('DIAG_LBL ' + JSON.stringify({ lbl, sel2 }));

const out = { pan, sel0, blank2, sel1, lbl, sel2, errs, cerrs };
fs.writeFileSync(OUT + '\\diag_pan.json', JSON.stringify(out, null, 2));
await browser.close();
console.log('DIAG_DONE errs=' + JSON.stringify(errs));
