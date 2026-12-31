// N48 诊断二：判定「详情抽屉 opacity:0 / translateY(20px) 不动」是产品 bug 还是无头环境 transition 被冻结
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH, 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const sleep = ms => new Promise(r => setTimeout(r, ms));

const SAMPLE = () => {
  const d = document.getElementById('detail');
  if (!d) return { missing: true };
  const cs = getComputedStyle(d);
  const r = d.getBoundingClientRect();
  return {
    cls: d.className, inline: d.getAttribute('style'),
    op: cs.opacity, tr: cs.transform, disp: cs.display, vis: cs.visibility,
    h: +r.height.toFixed(1), y: +r.y.toFixed(1), b: +r.bottom.toFixed(1), x: +r.x.toFixed(1), w: +r.width.toFixed(1)
  };
};

(async () => {
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const page = await ctx.newPage();
  page.on('pageerror', e => console.log('pageerror: ' + e.message));
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await sleep(1500);

  // ---- 对照实验：普通 CSS transition 在这个无头环境里会不会推进？
  const ctl = await page.evaluate(async () => {
    const el = document.createElement('div');
    el.style.cssText = 'position:absolute;left:0;top:0;width:10px;height:10px;opacity:0;transition:opacity .3s linear';
    document.body.appendChild(el);
    el.getBoundingClientRect();
    requestAnimationFrame(() => { el.style.opacity = '1'; });
    await new Promise(r => setTimeout(r, 200));
    const during = getComputedStyle(el).opacity;
    await new Promise(r => setTimeout(r, 400));
    const after = getComputedStyle(el).opacity;
    el.remove();
    return { during, after, visibility: document.visibilityState,
      timeline: (document.timeline && document.timeline.currentTime) || null };
  });
  console.log('CONTROL   ' + JSON.stringify(ctl));

  // ---- 关掉所有 transition 后再看抽屉的真实几何
  await page.addStyleTag({ content: '*{transition:none!important;animation:none!important}' });
  await sleep(300);
  const sel = await page.evaluate(() => {
    const it = document.querySelector('#list .item');
    const id = it && (it.dataset.id || it.getAttribute('data-id'));
    if (!id) return 'no-item';
    window.__app.select(id, true);
    return 'ok:' + id;
  });
  console.log('SELECT    ' + sel);
  await sleep(600);
  console.log('NOTRANS   ' + JSON.stringify(await page.evaluate(SAMPLE)));

  // ---- 顺便看匹配到 #detail 的 CSS 规则（排除内联样式 / 隐藏规则）
  const rules = await page.evaluate(() => {
    const out = [];
    try {
      for (const sheet of document.styleSheets) {
        let list;
        try { list = sheet.cssRules; } catch (e) { out.push('SHEET blocked: ' + e.message); continue; }
        for (const r of list) {
          if (r.selectorText && /detail/.test(r.selectorText)) out.push(r.selectorText + ' { ' + r.style.cssText + ' }');
        }
      }
    } catch (e) { out.push('ERR ' + e.message); }
    return out;
  });
  console.log('RULES:\n  ' + rules.join('\n  '));
  await browser.close();
})().catch(e => { console.error('DIAG ERROR: ' + (e && e.stack || e)); process.exit(2); });
