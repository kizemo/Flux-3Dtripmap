// N37 取证脚本（一次性，非门禁）：回答两个问题
//   ① 手绘地市视图里，「图标 + 名称」标签上的 5A 徽标到底有几处、位置在哪？
//   ② 页面上还有没有第二处渲染 "5A" 的元素叠在图标下方？
// 用法：node reports/_n37_evidence.mjs   （可切线上：TARGET_URL=... ）
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const CAND = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports', '_n37');
fs.mkdirSync(OUT, { recursive: true });

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitIdle(page, timeout = 90000) {
  await sleep(120);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout }).catch(() => {});
  await sleep(400);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console:' + m.text()); });

  await page.goto(CAND, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('!!window.__READY', { timeout: 120000 });
  await waitIdle(page);

  // 进江苏 → 苏州地市视图 → 手绘模式
  await page.evaluate(() => window.__app.applyView('jiangsu', { instant: true }));
  await waitIdle(page); await sleep(900);
  await page.evaluate(() => window.__app.cities.ensure('jiangsu'));
  await page.evaluate(() => window.__app.cities.enter('jiangsu-suzhou', {}));
  await waitIdle(page); await sleep(2200);
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await waitIdle(page); await sleep(1500);

  const dump = await page.evaluate(() => {
    const R = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
    const vis = e => {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
      const r = e.getBoundingClientRect();
      return r.width > 1 && r.height > 1;
    };
    // ① 全页面所有「可见且文本里含 5A」的元素
    const all5a = [];
    document.querySelectorAll('*').forEach(e => {
      if (e.children.length) return;                     // 只看叶子节点
      const t = (e.textContent || '').trim();
      if (!/5A/i.test(t)) return;
      const r = R(e);
      all5a.push({ tag: e.tagName, cls: e.className && e.className.toString().slice(0, 60), text: t.slice(0, 24), vis: vis(e), rect: r, parent: e.parentElement ? (e.parentElement.tagName + '.' + (e.parentElement.className || '').toString().slice(0, 40)) : '' });
    });
    // ② 每个 hascr 标签的内部几何
    const labels = [];
    document.querySelectorAll('#labels .lbl.hascr').forEach(el => {
      const img = el.querySelector('img.spoticon'), lv = el.querySelector('.lv'), nm = el.querySelector('.nm');
      labels.push({
        name: nm ? (nm.textContent || '').trim() : '',
        lvText: lv ? (lv.textContent || '').trim() : '',
        lvCount: el.querySelectorAll('.lv').length,
        iconCount: el.querySelectorAll('img.spoticon').length,
        elRect: R(el), imgRect: img ? R(img) : null, lvRect: lv ? R(lv) : null, nmRect: nm ? R(nm) : null,
        lvDisplay: lv ? getComputedStyle(lv).display : null,
        nmDisplay: nm ? getComputedStyle(nm).display : null,
        cls: el.className, visible: vis(el)
      });
    });
    return { all5a, labels, vw: innerWidth, vh: innerHeight, sketch: document.body.classList.contains('sketch-mode') };
  });

  fs.writeFileSync(path.join(OUT, 'n37_evidence.json'), JSON.stringify(dump, null, 2));
  console.log('=== 全页面含 5A 的叶子元素 ===');
  dump.all5a.forEach(e => console.log(JSON.stringify(e)));
  console.log('=== hascr 标签几何 ===');
  dump.labels.forEach(l => console.log(JSON.stringify(l)));

  // ③ 对第一个 5A 标签做特写截图（含 ±60px 上下文）
  const target = dump.labels.find(l => /^5A$/i.test(l.lvText) && l.visible) || dump.labels[0];
  if (target) {
    const b = target.elRect;
    const clip = {
      x: Math.max(0, Math.round(b.l - 70)), y: Math.max(0, Math.round(b.t - 34)),
      width: Math.min(1600, Math.round(b.w + 140)), height: Math.min(950, Math.round(b.h + 68))
    };
    await page.screenshot({ path: path.join(OUT, 'n37_badge_crop.png'), clip, timeout: 120000 });
    await page.screenshot({ path: path.join(OUT, 'n37_city_sketch.png'), timeout: 120000 });
    console.log('CROP | ' + JSON.stringify(clip) + ' | ' + target.name + ' | ' + target.lvText);
  }
  console.log('ERRS | ' + (errs.slice(0, 5).join(' | ') || 'none'));
  await browser.close();
})().catch(e => { console.log('FATAL | ' + (e && e.stack ? e.stack : String(e))); process.exit(2); });
