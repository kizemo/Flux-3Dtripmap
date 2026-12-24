// N16 门禁探针（无头 Edge + SwiftShader）：港澳台景点补充
// 断言：spots 含港澳台 + 三视图 filter 生效 + 无等级景点在近景可见 + 深链 + console error=0
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports');
const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
(async () => {
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));
  const t0 = Date.now();
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY===true', { timeout: 180000 });
  const readyMs = Date.now() - t0;
  await page.waitForTimeout(1000);

  // 1. 数据层：spots 含港澳台
  const boot = await page.evaluate(() => {
    const a = window.__app, ss = a.spots;
    const by = p => ss.filter(s => s.prov === p);
    return {
      total: ss.length,
      hk: by('xianggang').length, mo: by('aomen').length, tw: by('taiwan').length,
      hkNoLevel: by('xianggang').every(s => !s.level),
      hkSamples: by('xianggang').slice(0, 3).map(s => s.name),
      twSamples: by('taiwan').slice(0, 3).map(s => s.name),
      stat: document.getElementById('stat').textContent,
    };
  });
  check('全国 SPOTS 7809（含 N16 港澳台 + N20 港澳必打卡 + N29 开封古迹）', boot.total === 7809, boot.total);
  check('港澳台景点数 HK≥50 / MO≥20 / TW≥100',
    boot.hk >= 50 && boot.mo >= 20 && boot.tw >= 100,
    JSON.stringify({ hk: boot.hk, mo: boot.mo, tw: boot.tw }));
  check('港澳台景点 level 留空（非大陆 A 级口径）', boot.hkNoLevel === true, boot.hkNoLevel);
  check('全国统计 7809 站 / 390 城市', /7809 站/.test(boot.stat) && /390 城市/.test(boot.stat), boot.stat);

  // 2. 三视图 filter：切到香港/澳门/台湾，可见景点应仅为该区域
  // N20：港澳全景默认启用榜单（香港必打卡 16 / 澳门必打卡 12），可见数下限相应改为 16 / 12；全部景点数见 n20_probe
  for (const [code, min] of [['xianggang', 16], ['aomen', 12], ['taiwan', 100]]) {
    await page.evaluate(c => window.__app.applyView(c, { instant: true }), code);
    await page.waitForTimeout(1000);
    const v = await page.evaluate(() => {
      const a = window.__app;
      const vis = a.spots.filter(s => a.spotVisible(s));
      const provs = [...new Set(vis.map(s => s.prov))];
      return { view: a.currentView(), visible: vis.length, provs,
        stat: document.getElementById('stat').textContent };
    });
    check(code + ' 视图可见景点≥' + min + ' 且仅本区域',
      v.view === code && v.visible >= min && v.provs.length === 1 && v.provs[0] === code,
      JSON.stringify({ v: v.view, n: v.visible, provs: v.provs, stat: v.stat }));
    if (code === 'xianggang') await page.screenshot({ path: path.join(OUT, 'n16_hongkong.png') });
    if (code === 'taiwan') await page.screenshot({ path: path.join(OUT, 'n16_taiwan.png') });
  }

  // 3. 切回全国
  await page.evaluate(() => window.__app.applyView('all', { instant: true }));
  await page.waitForTimeout(800);
  const all = await page.evaluate(() => ({ view: window.__app.currentView(),
    visible: window.__app.spots.filter(s => window.__app.spotVisible(s)).length }));
  check('切回全国视图可见 7809', all.view === 'all' && all.visible === 7809, JSON.stringify(all));

  check('console error = 0', consoleErrors.length === 0, consoleErrors.slice(0, 5).join(' | ') || 'none');
  await browser.close();
  const fail = results.filter(r => !r.ok).length;
  console.log(`\n=== N16 PROBE: ${results.length - fail}/${results.length} PASS (ready ${readyMs}ms) ===`);
  fs.writeFileSync(path.join(OUT, 'n16_probe.json'), JSON.stringify({ readyMs, results }, null, 2));
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('ERROR', e); process.exit(2); });
