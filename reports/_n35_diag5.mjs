// N35 诊断 5：读取应用内埋点 window.__N35LOG，钉死图标标签降级的真实冲突者
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'
].find(p => fs.existsSync(p));
const URL_ = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitIdle(page, timeout = 90000) {
  await sleep(120);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout }).catch(() => {});
  await sleep(400);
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
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message)));
  await page.goto(URL_, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  const CITY = { prov: 'jiangsu', city: 'jiangsu-suzhou' };
  await page.evaluate((p) => window.__app.applyView(p.prov, { instant: true }), CITY);
  await waitIdle(page); await sleep(900);
  await page.evaluate((p) => window.__app.cities.ensure(p.prov), CITY);
  await page.evaluate((c) => window.__app.cities.enter(c, {}), CITY.city);
  await waitIdle(page); await sleep(1400);
  await page.evaluate((m) => window.__app.layers.base.setMode(m), 'sketch');
  await waitIdle(page); await sleep(900);
  const fit = await page.evaluate(() => {
    const a = window.__app; const vd = a.state.viewDist || 0;
    return { fit: (vd > 5 && vd < 900) ? vd : (a.state.cur.dist || 160), lon: a.state.cur.lon, lat: a.state.cur.lat };
  });

  for (const zf of [1.0, 0.62]) {
    await setCam(page, fit.lon, fit.lat, Math.max(6, fit.fit * zf), 0.9);
    await sleep(900);
    const out = await page.evaluate(() => {
      const a = window.__app;
      const log = (window.__N35LOG || []).slice();
      const pins = (a.pins || []).filter(p => p.spot && p.iconOn && p.iconAnchor)
        .map(p => ({ id: p.spot.id, name: p.spot.name, lmode: p.lmode || null }));
      return { log, pins };
    });
    console.log('=== zf=' + zf + ' logRows=' + out.log.length + ' ===');
    for (const p of out.pins) console.log('  PIN ' + p.id + ' ' + (p.name || '') + ' lmode=' + p.lmode);
    for (const r of out.log) {
      console.log('  TRY vi=' + r.vi + ' flip=' + r.flip + ' spot=' + r.spot +
        ' box=[' + r.box.map(v => Math.round(v)).join(',') + '] nBoxes=' + r.nBoxes +
        ' blocked=' + JSON.stringify(r.blocked));
    }
  }
  console.log('errs=' + JSON.stringify(errs));
  await browser.close();
})().catch(e => { console.log('FATAL | ' + (e && e.stack ? e.stack : String(e))); process.exit(2); });
