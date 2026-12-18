// r91 归因诊断：行政区注记（省/市/县/镇）被挤掉，是「山名标签(peakname)」压的，还是图钉标签压的？
// 用法：node build\_r91_diag_places.mjs   （输出同时落盘 build\_r91_diag_places.txt）
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_r91_diag_places.txt';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 200)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);

const frames = (n = 4) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

const CAM = { lon: 119.53, lat: 31.74, dist: 1080, pitch: 0.74, bearing: -0.35 };
await page.evaluate(v => {
  const s = window.__app.state;
  Object.assign(s.cam, v); Object.assign(s.cur, v);
}, CAM);
await frames(8);

const geo = () => page.evaluate(() => {
  const a = window.__app, L = a.layers.places, st = L.stats();
  return { lv: L.lv(), drawn: st.drawn, cand: st.cand, byLv: st.byLv };
});

const setPeak = on => page.evaluate(v => {
  const a = window.__app;
  if (a.layers && a.layers.peaks && typeof a.layers.peaks.set === 'function') a.layers.peaks.set(v);
  a.state.peakNameOn = v;
  return a.state.peakNameOn;
}, on);

const rows = [];
for (const peak of [true, false]) {
  const st = await setPeak(peak);
  await frames(5);
  for (const lv of [1, 2, 3, 4]) {
    await page.evaluate(v => window.__app.layers.places.set(v), lv);
    await frames(5);
    rows.push({ peak, statePeakNameOn: st, lv, ...(await geo()) });
  }
}

const fmt = rs => rs.map(r => `lv${r.lv}:drawn=${r.drawn},cand=${r.cand},byLv=${JSON.stringify(r.byLv)}`).join('  ');
const out = [];
out.push(`pageErrors=${errs.length} consoleErrors=${cerrs.length}`);
out.push(`peakNameOn=true   ${fmt(rows.filter(r => r.peak))}`);
out.push(`peakNameOn=false  ${fmt(rows.filter(r => !r.peak))}`);
const txt = out.join('\n');
console.log(txt);
fs.writeFileSync(OUT, txt, 'utf8');
await browser.close();
