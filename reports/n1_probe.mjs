// N1 门禁探针（无头 Edge + SwiftShader）
// 覆盖：全国视图景点/清单数量、视图过滤收窄（省份口径）、图钉与名称阈值、
//       抽样站详情、深链 #/region=<code>/spot=<id>、console error = 0。
// 用法：node reports\n1_probe.mjs
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = 'file:///' + path.join(ROOT, 'dist', 'cn', 'index.html').replace(/\\/g, '/');
const OUT = path.join(ROOT, 'reports');

const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY===true', { timeout: 180000 });
  await page.waitForTimeout(2500);

  // ---- 1. 全国视图：景点总数 / 城市数 / 统计文本 ----
  const total = await page.evaluate(() => ({
    spots: window.__app.spots.length,
    cities: new Set(window.__app.spots.map(s => s.city)).size,
    stat: document.getElementById('stat').textContent,
    view: window.__app.currentView(),
    pins: window.__app.pins ? window.__app.pins.length : -1,
  }));
  check('全国 SPOTS=7809（N6 名录 + N16 港澳台 + N20 港澳必打卡 + N29 开封古迹）', total.spots === 7809, total.spots);
  check('全国城市数≥378（N16 港澳台城市 390）', total.cities >= 378, total.cities);
  check('图钉数=景点数', total.pins === total.spots, total.pins);
  check('全国统计显示 7809 站 / 390 城市', /7809 站/.test(total.stat) && /390 城市/.test(total.stat), total.stat);

  // ---- 2. 视图过滤：河南视图只留豫省景点 ----
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForTimeout(1200);
  const hn = await page.evaluate(() => ({
    visible: window.__app.spots.filter(s => window.__app.spotVisible(s)).length,
    prov: [...new Set(window.__app.spots.filter(s => window.__app.spotVisible(s)).map(s => s.prov))],
    listCnt: document.getElementById('cnt').textContent,
    stat: document.getElementById('stat').textContent,
    maskOn: window.__app.region.maskOn,
    visiblePins: window.__app.pins.filter(p => !p.hidden).length,
  }));
  check('河南视图可见景点=349', hn.visible === 349, hn.visible);
  check('河南视图省份仅 henan', hn.prov.length === 1 && hn.prov[0] === 'henan', hn.prov.join(','));
  check('河南视图清单计数=349 站', /349 站/.test(hn.listCnt), hn.listCnt);
  check('河南视图统计含 349', /349 站/.test(hn.stat), hn.stat);
  check('河南视图遮罩开启', hn.maskOn === true, hn.maskOn);
  check('河南视图图钉未隐藏=349', hn.visiblePins === 349, hn.visiblePins);
  await page.screenshot({ path: path.join(OUT, 'n1_henan.png') });

  // ---- 3. 上海周边视图：5 个省码全部命中 ----
  await page.evaluate(() => window.__app.applyView('sh', { instant: true }));
  await page.waitForTimeout(1200);
  const shv = await page.evaluate(() => ({
    visible: window.__app.spots.filter(s => window.__app.spotVisible(s)).length,
    prov: [...new Set(window.__app.spots.filter(s => window.__app.spotVisible(s)).map(s => s.prov))].sort(),
    maskOn: window.__app.region.maskOn,
  }));
  // N20：上海周边 filter 增加 provCities（江西只留上饶），可见 = 3036 - 江西非上饶 164 = 2872
  check('上海周边视图可见=2872（N20 收窄江西到上饶后）', shv.visible === 2872, shv.visible);
  check('上海周边命中 5 个省码',
    shv.prov.join(',') === 'anhui,jiangsu,jiangxi,sh,zhejiang', shv.prov.join(','));
  check('上海周边遮罩开启', shv.maskOn === true, shv.maskOn);
  await page.screenshot({ path: path.join(OUT, 'n1_sh.png') });

  // ---- 4. 浙江单省视图：只留浙江省 ----
  await page.evaluate(() => window.__app.applyView('zhejiang', { instant: true }));
  await page.waitForTimeout(1200);
  const zj = await page.evaluate(() => ({
    visible: window.__app.spots.filter(s => window.__app.spotVisible(s)).length,
    prov: [...new Set(window.__app.spots.filter(s => window.__app.spotVisible(s)).map(s => s.prov))],
  }));
  check('浙江视图可见=1261', zj.visible === 1261, zj.visible);
  check('浙江视图省份仅 zhejiang', zj.prov.length === 1 && zj.prov[0] === 'zhejiang', zj.prov.join(','));

  // ---- 5. 回到全国：恢复全部 ----
  await page.evaluate(() => window.__app.applyView('all', { instant: true }));
  await page.waitForTimeout(1500);
  const all = await page.evaluate(() => ({
    visible: window.__app.spots.filter(s => window.__app.spotVisible(s)).length,
    maskOn: window.__app.region.maskOn,
    stat: document.getElementById('stat').textContent,
  }));
  check('全国视图恢复 7809', all.visible === 7809, all.visible);
  check('全国视图遮罩开启（超出中国范围置为背景色）', all.maskOn === true, all.maskOn);
  check('全国统计不含总数后缀', !/全国共/.test(all.stat), all.stat);
  await page.screenshot({ path: path.join(OUT, 'n1_all.png') });

  // ---- 6. 图钉与名称阈值（全国尺度） ----
  const gates = await page.evaluate(() => ({
    cfgLv: window.__app.cfg.lvGate, cfgName: window.__app.cfg.nameGate,
    lvLabels: document.querySelectorAll('#labels .lbl').length,
  }));
  check('lvGate 已按全国尺度放宽', gates.cfgLv[2] >= 1200 && gates.cfgLv[5] >= 900, JSON.stringify(gates.cfgLv));
  check('nameGate 已按全国尺度放宽', gates.cfgName[0] >= 1200, JSON.stringify(gates.cfgName));

  // ---- 7. 抽样站详情（分层抽样：5A/4A/3A/无 × 不同省） ----
  const sample = await page.evaluate(() => {
    const S = window.__app.spots;
    const pick = (pred, n) => S.filter(pred).slice(0, n);
    const out = [];
    out.push(...pick(s => s.level === '5A' && s.prov === 'zhejiang', 2));
    out.push(...pick(s => s.level === '4A' && s.prov === 'jiangsu', 2));
    out.push(...pick(s => s.level === '3A' && s.prov === 'anhui', 2));
    out.push(...pick(s => s.level === '2A' && s.prov === 'henan', 1));
    out.push(...pick(s => !s.level && s.prov === 'sh', 2));
    out.push(...pick(s => !s.level && s.prov === 'jiangxi', 1));
    return out.map(s => ({ id: s.id, name: s.name, level: s.level, prov: s.prov, city: s.city }));
  });
  check('抽样站数≥10', sample.length >= 10, sample.length);
  const detailOk = [];
  for (const s of sample) {
    const r = await page.evaluate((id) => {
      window.__app.select(id, true);
      const d = document.getElementById('detail');
      return {
        hidden: d.classList.contains('hidden'),
        text: (d.textContent || '').slice(0, 400),
        hash: location.hash,
        active: window.__app.state.active,
      };
    }, s.id);
    const ok = !r.hidden && r.text.length > 20 && r.active === s.id && /spot=/.test(r.hash);
    detailOk.push({ id: s.id, name: s.name, level: s.level, prov: s.prov, ok, hash: r.hash, snippet: r.text.slice(0, 60) });
    await page.waitForTimeout(120);
  }
  const bad = detailOk.filter(d => !d.ok);
  check('抽样站详情全部可用', bad.length === 0, JSON.stringify(bad));

  // ---- 8. 深链冷启动：#/region=henan/spot=<id> ----
  const deepId = sample.find(s => s.prov === 'henan')?.id || 'hn-189';
  const p2 = await ctx.newPage();
  const ce2 = [];
  p2.on('console', m => { if (m.type() === 'error') ce2.push(m.text()); });
  p2.on('pageerror', e => ce2.push('pageerror: ' + e.message));
  await p2.goto(FILE + '#/region=henan/spot=' + encodeURIComponent(deepId), { waitUntil: 'load', timeout: 120000 });
  await p2.waitForFunction('window.__READY===true', { timeout: 180000 });
  await p2.waitForTimeout(2500);
  const deep = await p2.evaluate(() => ({
    view: window.__app.currentView(),
    active: window.__app.state.active,
    visible: window.__app.spots.filter(s => window.__app.spotVisible(s)).length,
    maskOn: window.__app.region.maskOn,
  }));
  check('深链视图=henan', deep.view === 'henan', deep.view);
  check('深链选中景点=' + deepId, deep.active === deepId, deep.active);
  check('深链视图过滤=349', deep.visible === 349, deep.visible);
  check('深链遮罩开启', deep.maskOn === true, deep.maskOn);
  check('深链页 console error=0', ce2.length === 0, ce2.join(' | '));
  await p2.screenshot({ path: path.join(OUT, 'n1_deeplink.png') });
  await p2.close();

  // ---- 9. 旧路径回归：hash 兼容裸 #<code> ----
  const p3 = await ctx.newPage();
  await p3.goto(FILE + '#henan', { waitUntil: 'load', timeout: 120000 });
  await p3.waitForFunction('window.__READY===true', { timeout: 180000 });
  await p3.waitForTimeout(2000);
  const bare = await p3.evaluate(() => window.__app.currentView());
  check('裸 #henan 深链可用', bare === 'henan', bare);
  await p3.close();

  // ---- 10. console error 总数 ----
  check('console error=0', consoleErrors.length === 0, consoleErrors.join(' | '));

  const fails = results.filter(r => !r.ok);
  const summary = {
    at: new Date().toISOString(),
    total: results.length,
    pass: results.length - fails.length,
    fail: fails.length,
    failures: fails,
    details: results,
    sampleDetails: detailOk,
  };
  fs.writeFileSync(path.join(OUT, 'n1_probe.json'), JSON.stringify(summary, null, 1));
  console.log('=== N1 PROBE: ' + summary.pass + '/' + summary.total + ' PASS ===');
  await browser.close();
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR', e); process.exit(2); });
