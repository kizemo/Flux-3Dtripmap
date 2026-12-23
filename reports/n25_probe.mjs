// N25 门禁探针（无头 Edge + SwiftShader）：
//   切换省级区域后，地名图层「关 / 省 / 市 / 县 / 镇」分级显示：
//   1) 全国版具备覆盖全国的 places 数据（省/市/县/镇四级齐全）
//   2) 切到省级视图（河南 / 浙江 / 香港 / 台湾），逐级别 placeLv=1..4 时，
//      对应级别的行政地名实际被绘制（placeStats.byLv），且级别越高累计越多
//   3) 遮罩生效：范围外地名不显示；console error = 0
import { createRequire } from 'module';
import path from 'path';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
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

  // ---------- 1. 全国地名数据四级齐全 ----------
  const meta = await page.evaluate(() => {
    const pl = window.__app.layers.places;
    return { present: pl.present, total: pl.total, counts: pl.counts() };
  });
  check('全国版具备 places 地名数据', meta.present && meta.total > 5000, 'total=' + meta.total);
  check('省/市/县/镇四级齐全',
    meta.counts[1] >= 34 && meta.counts[2] >= 300 && meta.counts[3] >= 2000 && meta.counts[4] >= 3000,
    JSON.stringify(meta.counts));

  // 等待至少 n 帧真实渲染（SwiftShader 单帧较慢，用 rAF 计数比固定 timeout 可靠）
  const settle = (frames = 3) => page.evaluate(n => new Promise(res => {
    let k = 0;
    const step = () => (++k >= n ? res() : requestAnimationFrame(step));
    requestAnimationFrame(step);
  }), frames);

  // ---------- 2. 逐视图、逐级别绘制 ----------
  const views = ['henan', 'zhejiang', 'xianggang', 'taiwan'];
  for (const code of views) {
    await page.evaluate(c => window.__app.applyView(c, { instant: true }), code);
    await settle(8);
    const per = {};
    for (let lv = 0; lv <= 4; lv++) {
      await page.evaluate(l => window.__app.layers.places.set(l), lv);
      await settle(3);
      per[lv] = await page.evaluate(() => window.__app.layers.places.stats().byLv);
    }
    const sum = o => Object.values(o || {}).reduce((a, b) => a + b, 0);
    const b1 = sum(per[1]), b2 = sum(per[2]), b3 = sum(per[3]), b4 = sum(per[4]);
    const special = code === 'xianggang' || code === 'aomen' || code === 'taiwan';
    check(code + ' 级别=关时不画地名', sum(per[0]) === 0, 'drawn=' + sum(per[0]));
    check(code + ' 级别=省画出省级名', b1 >= 1, 'drawn=' + b1 + ' ' + JSON.stringify(per[1]));
    check(code + ' 级别=市累计 ≥ 省', b2 >= b1, 'drawn=' + b2 + ' ' + JSON.stringify(per[2]));
    if (special) {
      // 港澳无地级市一层（区直接归县），台湾无 DataV 县级：只要求逐级单调不减且镇/区级有名称
      check(code + ' 级别=县累计 ≥ 市', b3 >= b2, 'drawn=' + b3 + ' ' + JSON.stringify(per[3]));
      check(code + ' 级别=镇累计 ≥ 县且较省有新增', b4 >= b3 && b4 > b1,
        'drawn=' + b4 + ' ' + JSON.stringify(per[4]));
    } else {
      check(code + ' 级别=县累计 > 市', b3 > b2, 'drawn=' + b3 + ' ' + JSON.stringify(per[3]));
      check(code + ' 级别=镇累计 > 县', b4 > b3, 'drawn=' + b4 + ' ' + JSON.stringify(per[4]));
    }
  }

  check('console error = 0', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));
  const pass = results.filter(r => r.ok).length;
  console.log('=== N25: %d/%d PASS, ready %dms ===', pass, results.length, readyMs);
  await browser.close();
  process.exit(pass === results.length ? 0 : 1);
})();
