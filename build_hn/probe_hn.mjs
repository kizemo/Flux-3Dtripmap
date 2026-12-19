// 河南地图专项验收探针（无头 Edge + playwright-core）
// 用法：node build_hn/probe_hn.mjs [--html <file-url>]
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const args = process.argv.slice(2);
const argOf = (k, d) => { const i = args.indexOf(k); return i >= 0 && args[i + 1] ? args[i + 1] : d; };
const HTML = argOf('--html', pathToFileURL(path.join(ROOT, 'dist', 'henan', 'index.html')).href);
const OUT = argOf('--out', path.join(ROOT, 'build_hn', 'logs', 'probe_hn.json'));
const SHOT = argOf('--shot', path.join(ROOT, 'build_hn', 'logs', 'hn_default.png'));
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';

let chromium;
try { ({ chromium } = await import('playwright-core')); }
catch { ({ chromium } = createRequire(path.join(ROOT, 'build', 'package.json'))('playwright-core')); }

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
         '--allow-file-access-from-files', '--hide-scrollbars', '--force-device-scale-factor=1'],
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 1 });
const consoleErrors = [];
const pageErrors = [];
const failedReq = [];
page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
page.on('pageerror', e => pageErrors.push(String(e && e.message || e)));
page.on('requestfailed', r => failedReq.push(r.url()));

const t0 = Date.now();
await page.goto(HTML, { waitUntil: 'load', timeout: 120000 });
await page.waitForFunction('window.__READY === true', null, { timeout: 180000 });
await page.waitForTimeout(2500);

const res = await page.evaluate(() => {
  const W = window.innerWidth, H = window.innerHeight;
  const app = window.__app, S = window.__SPOTS || [];
  const P = (lon, lat) => app.projectGeo(lon, lat);
  const margins = S.map(s => {
    const p = P(s.lon, s.lat);
    return { name: s.name, city: s.city, id: s.id, x: Math.round(p.x), y: Math.round(p.y), vis: p.vis,
             m: Math.round(Math.min(p.x, p.y, W - p.x, H - p.y)) };
  }).sort((a, b) => a.m - b.m);
  const maskVals = S.map(s => ({ name: s.name, m: app.maskAtGeo(s.lon, s.lat) }));
  const maskMaxSpot = maskVals.slice().sort((a, b) => b.m - a.m)[0];
  const text = document.body.innerText || '';
  const forbid = ['上海', '5 小时', '5h 范围', '上海市区', '近程 ≤1.5h', '4.5h+', '太湖', '黄山', '三清山', '实拍照片'];
  const hits = forbid.filter(k => text.includes(k));
  const must = ['河南 · 3D 旅行地图', '郑州市区', '河南范围', '河南全域', '近程 ≤1h', '中程 1–2h', '远程 2–3.5h', '极限 3.5h+'];
  const miss = must.filter(k => !text.includes(k));
  // tiers 数据 vs 侧栏 chips 颜色一致性
  const chips = [...document.querySelectorAll('.chip[data-tier]')].map(c => ({
    tier: c.dataset.tier, color: (c.querySelector('i') || {}).style ? c.querySelector('i').style.background : '',
    label: c.textContent.trim() }));
  const cam = app.state.cam;
  const pinsVisible = app.pins.filter(p => p.g.visible).length;
  const pinsHidden = app.pins.length - pinsVisible;
  return {
    ready: window.__READY === true,
    viewport: { W, H },
    spots: S.length,
    cities: [...new Set(S.map(s => s.city))].length,
    levels: app.region.levels,
    region: { present: app.region.present, units: app.region.units, rings: app.region.rings,
              outsideRatio: app.region.outsideRatio, holeFilled: app.region.holeFilled,
              labels: app.region.labels, source: app.region.source },
    camera: { lon: cam.lon, lat: cam.lat, dist: cam.dist, pitch: cam.pitch, bearing: cam.bearing,
              pitchTarget: app.view.pitch().target, topLock: app.state.topLock, cur: app.state.cur },
    topPitch: app.view.topPitch,
    marginsWorst: margins.slice(0, 8),
    marginsOut: margins.filter(m => m.m < 24).length,
    marginsNotVis: margins.filter(m => !m.vis).length,
    maskMaxSpot, maskOutsideBeijing: app.maskAtGeo(116.407, 39.904),
    maskZhengzhou: app.maskAtGeo(113.6254, 34.7466),
    assets: {
      clean: !!window.__ATLAS_CLEAN, sat: !!window.__ATLAS_SAT, mask: !!window.__MASK, roadmask: !!window.__ROADMASK,
      elev: !!window.__ELEV, region: !!window.__REGION, roads: !!window.__ROADS, places: !!window.__PLACES,
      roadLabels: !!window.__ROADLABELS, waterLabels: !!window.__WATERLABELS, sea: !!window.__SEA,
      ctrip: !!window.__CTRIP, ctripPoi: !!window.__CTRIPPOI,
    },
    layers: {
      roads: app.layers.roads.present ? { segments: app.layers.roads.segments, points: app.layers.roads.points,
               meshes: app.layers.roads.meshes().length } : null,
      places: { total: app.layers.places.total, counts: app.layers.places.counts() },
      base: { kind: app.layers.base.kind(), clean: app.layers.base.clean(), satAsset: app.layers.base.satAsset() },
      peaks: app.layers.peaks.stats(),
      waterLabels: app.layers.waterLabels.total,
      roadLabels: app.layers.roadLabels.total,
    },
    pinsVisible, pinsHidden,
    stat: (document.getElementById('stat') || {}).textContent,
    chips, tiersData: window.__TIERS,
    forbidHits: hits, mustMiss: miss,
    title: document.title,
    geo: { ts: Date.now() },
  };
});

// 绘制完成后截默认视角图
await page.screenshot({ path: SHOT });

// 交互探针：范围开关、郑州市区按钮、底图切卫星再切回
const inter = await page.evaluate(async () => {
  const out = {};
  const app = window.__app, b = document.getElementById('isoBtn');
  const before = app.state.maskOn;
  b.click(); await new Promise(r => setTimeout(r, 300));
  out.maskOff = { was: before, now: app.state.maskOn, uMaskOn: app.scene ? undefined : undefined };
  b.click(); await new Promise(r => setTimeout(r, 300));
  out.maskBack = app.state.maskOn;
  document.getElementById('viewSH').click(); await new Promise(r => setTimeout(r, 500));
  out.viewSH = { lon: app.state.cam.lon, lat: app.state.cam.lat, dist: app.state.cam.dist, topLock: app.state.topLock };
  document.getElementById('viewAll').click(); await new Promise(r => setTimeout(r, 1200));
  out.viewAll = { lon: app.state.cam.lon, lat: app.state.cam.lat, dist: app.state.cam.dist };
  const satBtn = document.querySelector('#baseSeg [data-base="sat"]') || [...document.querySelectorAll('#baseSeg button')].find(x => /卫星/.test(x.textContent));
  if (satBtn) {
    satBtn.click();
    await new Promise(r => setTimeout(r, 2500));
    out.sat = { mode: app.layers.base.mode(), kind: app.layers.base.kind(), uSat: app.layers.base.sat() };
    out.satShot = true;
  }
  return out;
});
await page.waitForTimeout(800);
await page.screenshot({ path: SHOT.replace(/\.png$/, '_sat.png') });
const mapBtn = await page.$('#baseSeg [data-base="map"]');
if (mapBtn) { await mapBtn.click().catch(() => {}); await page.waitForTimeout(1200); }

const report = { html: HTML, elapsedMs: Date.now() - t0, consoleErrors, pageErrors, failedReq, res, inter };
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(report, null, 2));
console.log('READY', res.ready, '| spots', res.spots, '| cities', res.cities, '| units', res.region.units,
  '| dist', res.camera.dist, '| pitch', res.camera.pitch, '| topLock', res.camera.topLock,
  '| marginsOut', res.marginsOut, '| worst', res.marginsWorst[0],
  '| maskMaxSpot', res.maskMaxSpot, '| maskBJ', res.maskOutsideBeijing, '| maskZZ', res.maskZhengzhou);
console.log('assets', JSON.stringify(res.assets));
console.log('layers', JSON.stringify(res.layers).slice(0, 400));
console.log('forbid', res.forbidHits, '| mustMiss', res.mustMiss, '| pinsVis', res.pinsVisible, '| stat', res.stat);
console.log('consoleErrors', consoleErrors.length, consoleErrors.slice(0, 3), '| pageErrors', pageErrors.length, pageErrors.slice(0, 3));
console.log('inter', JSON.stringify(inter));
await browser.close();
console.log('ALLDONE');
