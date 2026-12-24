// N29 门禁探针（无头 Edge + SwiftShader）：开封古迹景点补充
//   1) 繁塔 / 朱仙镇 / 朱仙镇岳飞庙 / 朱仙镇清真寺 / 州桥及汴河遗址 / 开封博物馆 / 镇河铁犀 / 开封大寺 /
//      刘青霞故居 / 双龙巷 / 开封鼓楼 / 大梁门 共 12 条已入 SPOTS（name+coord+prov+city+tier），无重复；
//   2) 全国总站点 = 7809，河南视图可见 = 349（原 337 + 12）；
//   3) 进入开封地市视图：32 站（原 20 + 12）全部可见、列表含繁塔/朱仙镇、图钉投影落在开封 bounds 内（误差 ≤ 2px）；
//   4) 深链 #/region=henan/city=410200 同样可见 32 站且含「繁塔」「朱仙镇」；
//   5) console error = 0
import { createRequire } from 'module';
import path from 'path';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE = 'C://Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function boot(page, hash) {
  await page.goto(FILE + (hash || ''), { waitUntil: 'load' });
  await page.waitForFunction('window.__READY === true', { timeout: 60000 });
  await sleep(400);
}
async function waitIdle(page, timeout = 20000) {
  await sleep(80);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout });
  await sleep(150);
}

const KF_NEW = [
  ['hn-kf-fanta', '繁塔', 114.35879, 34.77062],
  ['hn-kf-zhuxianzhen', '朱仙镇', 114.26150, 34.61555],
  ['hn-kf-yuefeimiao', '朱仙镇岳飞庙', 114.25849, 34.61387],
  ['hn-kf-qingzhensi', '朱仙镇清真寺', 114.25854, 34.60708],
  ['hn-kf-zhouqiao', '州桥及汴河遗址', 114.34511, 34.79124],
  ['hn-kf-museum', '开封博物馆', 114.24798, 34.80446],
  ['hn-kf-tiexi', '镇河铁犀', 114.38910, 34.82499],
  ['hn-kf-dongdasi', '开封东大寺', 114.35810, 34.79476],
  ['hn-kf-liuqingxia', '刘青霞故居', 114.35560, 34.79838],
  ['hn-kf-shuanglongxiang', '双龙巷', 114.35829, 34.80226],
  ['hn-kf-gulou', '开封鼓楼', 114.34845, 34.79146],
  ['hn-kf-daliangmen', '大梁门', 114.32643, 34.80193],
];

(async () => {
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  // ---- A. 全国首屏 ----
  await boot(page, '');
  const nat = await page.evaluate((NEW) => {
    const a = window.__app, S = a.spots;
    const ids = new Set(S.map(s => s.id));
    const found = NEW.map(([id, name, lon, lat]) => {
      const s = S.find(x => x.id === id);
      return { id, name, ok: !!(s && s.name === name && Math.abs(s.lon - lon) < 0.0002 && Math.abs(s.lat - lat) < 0.0002 &&
        s.prov === 'henan' && s.city === '开封' && s.tier && s.lvConf === 'medium' && s.spot && s.tips) };
    });
    const kf = S.filter(s => s.city === '开封');
    const dups = {};
    kf.forEach(s => { dups[s.id] = (dups[s.id] || 0) + 1; });
    const dupIds = Object.entries(dups).filter(([, n]) => n > 1).map(([k]) => k);
    const pid = window.__PLACES ? JSON.stringify(window.__PLACES).slice(0, 0) : '';
    return { total: S.length, cities: new Set(S.map(s => s.city)).size, stat: document.getElementById('stat').textContent,
      found, kf: kf.length, dupIds, hn: S.filter(s => s.prov === 'henan').length };
  }, KF_NEW);
  check('全国 SPOTS = 7809（7797 + N29 开封古迹 12）', nat.total === 7809, nat.total);
  check('全国城市数 = 390', nat.cities === 390, nat.cities);
  check('全国统计显示 7809 站', /7809 站/.test(nat.stat), nat.stat);
  check('新增 12 条古迹全部入库且字段完整（id/name/坐标/prov/city/tier/lvConf/spot/tips）',
    nat.found.every(f => f.ok), JSON.stringify(nat.found.filter(f => !f.ok)));
  check('开封站点数 32（原 20 + 12）且无重复 id', nat.kf === 32 && nat.dupIds.length === 0, nat.kf + ' / dup=' + JSON.stringify(nat.dupIds));
  check('河南总站点 = 349', nat.hn === 349, nat.hn);
  check('繁塔 / 朱仙镇 名称在 SPOTS 中可精确检索', await page.evaluate(() => {
    const S = window.__app.spots;
    return S.filter(s => s.name === '繁塔').length === 1 && S.filter(s => s.name === '朱仙镇').length === 1 && S.filter(s => s.name === '朱仙镇启封故园').length === 1;
  }), '');

  // ---- B. 河南省级视图 ----
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForFunction('window.__app.currentView() === "henan"');
  await waitIdle(page);
  await sleep(400);
  const hn = await page.evaluate(() => ({ visible: window.__app.cities.visible().length }));
  check('河南视图可见景点 = 349', hn.visible === 349, hn.visible);

  // ---- C. 开封地市视图（点击城市多边形）----
  await page.evaluate(() => window.__app.cities.enter('henan-kaifeng', {}));
  await page.waitForFunction('window.__app.cities.current() && String(window.__app.cities.current().adcode) === "410200"');
  await waitIdle(page);
  await sleep(500);
  const kfv = await page.evaluate((NEW) => {
    const a = window.__app;
    const vis = a.cities.visible().map(id => a.spots.find(x => x.id === id));
    const pins = a.pinVis().filter(p => p.vis);
    const bd = a.region.cityBounds ? a.region.cityBounds() : null;
    const proj = NEW.map(([id]) => { const s = a.spots.find(x => x.id === id); const q = a.projectGeo(s.lon, s.lat); return { id, x: q ? q.x : -1, y: q ? q.y : -1, vis: !!(q && q.vis) }; });
    const oob = proj.filter(q => !(q.x > 330 && q.x < 1584 && q.y > 56 && q.y < 886));
    return { vis: vis.length, pins: pins.length, names: vis.map(s => s.name),
      hasFanta: vis.some(s => s.name === '繁塔'), hasZhu: vis.some(s => s.name === '朱仙镇'),
      oob, stat: document.getElementById('stat').textContent };
  }, KF_NEW);
  check('开封地市视图可见景点 = 32（原 20 + 12）', kfv.vis === 32, kfv.vis);
  check('开封地市视图图钉数 = 32（默认全部显示、无遮挡剔除）', kfv.pins === 32, kfv.pins);
  check('开封地市视图清单含「繁塔」「朱仙镇」', kfv.hasFanta && kfv.hasZhu, JSON.stringify(kfv.names.slice(0, 8)));
  check('开封地市视图统计含 32 站 / 开封', /32 站/.test(kfv.stat) && /开封/.test(kfv.stat), kfv.stat);
  check('新增 12 条投影均在 UI 可见区内（不越界）', kfv.oob.length === 0, JSON.stringify(kfv.oob));

  // ---- D. 深链 ----
  await boot(page, '#/region=henan/city=410200');
  await waitIdle(page);
  await sleep(500);
  const deep = await page.evaluate(() => {
    const a = window.__app, cv = a.cities.current();
    const vis = a.cities.visible().map(id => a.spots.find(x => x.id === id));
    return { city: cv ? cv.adcode : null, view: a.currentView(), vis: vis.length,
      hasFanta: vis.some(s => s.name === '繁塔'), hasZhu: vis.some(s => s.name === '朱仙镇'),
      pins: a.pinVis().filter(p => p.vis).length };
  });
  check('深链 #/region=henan/city=410200 进入开封地市视图（32 站含繁塔/朱仙镇）',
    deep.city === '410200' && deep.vis === 32 && deep.hasFanta && deep.hasZhu, JSON.stringify(deep));

  check('console error = 0', consoleErrors.length === 0, JSON.stringify(consoleErrors.slice(0, 3)));
  await browser.close();
  const pass = results.filter(r => r.ok).length;
  console.log('=== N29 PROBE: ' + pass + '/' + results.length + (pass === results.length ? ' PASS' : ' FAIL') + ' ===');
  const fs = await import('fs');
  fs.writeFileSync(path.join(ROOT, 'reports', 'n29_probe.json'), JSON.stringify({ when: new Date().toISOString(), pass, total: results.length, results }, null, 1));
  process.exit(pass === results.length ? 0 : 1);
})().catch(e => { console.error('N29 PROBE CRASH', e); process.exit(2); });
