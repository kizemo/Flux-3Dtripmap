// N30 追加门禁：图钉与标签手绘化（仅 sketch 生效），并证明 map 模式零改动
// 沿用 n30_probe.mjs 的启动方式：build/package.json 里的 playwright-core + 本机 Edge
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
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports', 'n30_style_shots');

const results = [];
const check = (name, cond, extra = '') => {
  results.push({ name, ok: !!cond, extra: String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + ' | ' + String(extra));
};
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitIdle(page) {
  await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  await sleep(500);
}
const dist = (a, b) => Math.sqrt((a.r - b.r) ** 2 + (a.g - b.g) ** 2 + (a.b - b.b) ** 2);

async function avgOf(page, buf) {
  const b64 = buf.toString('base64');
  return await page.evaluate(async (s) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + s;
    await img.decode();
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const g = c.getContext('2d'); g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height).data;
    let r = 0, gg = 0, b = 0, n = 0;
    for (let i = 0; i < d.length; i += 4) { r += d[i]; gg += d[i + 1]; b += d[i + 2]; n++; }
    return { r: r / n, g: gg / n, b: b / n, w: c.width, h: c.height };
  }, b64);
}

// 页面快照：模式 / 标签计算样式 / 图钉头色 / canvas 注记补丁 / 免责文案
const snap = (page) => page.evaluate(() => {
  const L = window.__app.layers.base;
  const lbls = Array.from(document.querySelectorAll('.lbl'));
  const vis = lbls.filter(e => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2; });
  const l = vis[0] || lbls[0] || null;
  const cs = l ? getComputedStyle(l) : null;
  const cvs = Array.from(document.querySelectorAll('canvas'));
  let patched = 0;
  for (const c of cvs) { try { const g = c.getContext('2d'); if (g && g.__skPatched) patched++; } catch (e) { /* webgl 画布 */ } }
  const lv = document.querySelector('.lv');
  return {
    mode: L.mode(), kind: L.kind(), sketch: L.sketch(), cls: document.body.className,
    lblTotal: lbls.length, lblVis: vis.length,
    lblText: l ? l.textContent.trim().slice(0, 24) : null,
    font: cs ? cs.fontFamily : null,
    color: cs ? cs.color : null,
    bg: cs ? cs.backgroundColor : null,
    border: cs ? cs.borderTopColor : null,
    lvFont: lv ? getComputedStyle(lv).fontFamily : null,
    pin: L.pinSketch ? L.pinSketch() : null,
    patched,
    disclaimer: document.documentElement.outerHTML.includes('手绘视图为风格化示意图')
  };
});

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  await page.goto(FILE, { waitUntil: 'load' });
  await page.waitForFunction('window.__READY === true', { timeout: 60000 });
  // N31：默认底图改为手绘 ⇒ 基线截图前显式切到「地图」模式（探针不再依赖默认值）
  await page.evaluate(() => window.__app.layers.base.setMode('map'));
  await page.waitForFunction("window.__app.layers.base.kind()==='clean'", { timeout: 30000 });
  await page.waitForTimeout(900);
  await waitIdle(page);
  await page.evaluate(() => { const a = window.__app; if (a.applyView) a.applyView('henan', { instant: true }); });
  await waitIdle(page);
  await sleep(800);

  // ---------- 基线（地图模式） ----------
  const base = await snap(page);
  check('P0 地图模式基线可读（含可见 .lbl）', base.mode === 'map' && base.lblVis > 0,
    JSON.stringify({ mode: base.mode, lblVis: base.lblVis, text: base.lblText }));
  check('P1 基线标签未套楷体（地图模式零改动前提）', !(base.font || '').includes('KaiTi') && !(base.font || '').includes('STKaiti'), base.font);
  const box = await page.evaluate(() => {
    const l = Array.from(document.querySelectorAll('.lbl')).find(e => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2; });
    if (!l) return null;
    const r = l.getBoundingClientRect();
    return { x: Math.max(0, Math.floor(r.x)), y: Math.max(0, Math.floor(r.y)), width: Math.ceil(r.width), height: Math.ceil(r.height) };
  });
  const clipOk = !!box && box.x + box.width < 1600 && box.y + box.height < 950 && box.width > 4 && box.height > 4;
  const shotBase = clipOk ? await page.screenshot({ clip: box }) : await page.screenshot();
  const avgBase = await avgOf(page, shotBase);
  await page.screenshot({ path: path.join(OUT, 'henan_map_labels.png') });

  // ---------- 手绘模式 ----------
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await page.waitForFunction("window.__app.layers.base.kind()==='sketch'", { timeout: 60000 });
  await sleep(1200);
  const sk = await snap(page);
  check('S1 手绘模式生效', sk.mode === 'sketch' && sk.sketch === 1 && sk.cls.includes('sketch-mode'),
    JSON.stringify({ mode: sk.mode, sketch: sk.sketch, cls: sk.cls }));
  check('S2 标签字体切到楷体栈', /KaiTi|STKaiti/.test(sk.font || ''), sk.font);
  check('S3 标签文字墨色 #3a2412', sk.color === 'rgb(58, 36, 18)', sk.color);
  check('S4 标签羊皮纸底 rgba(247,238,212,.93)', sk.bg === 'rgba(247, 238, 212, 0.93)', sk.bg);
  check('S5 标签墨线描边 #5b3a1e', sk.border === 'rgb(91, 58, 30)', sk.border);
  check('S6 等级徽标 .lv 同步楷体', /KaiTi|STKaiti/.test(sk.lvFont || ''), sk.lvFont);
  check('S7 图钉头色 = 8a3f1c（赭石）', String(sk.pin).toLowerCase() === '8a3f1c', sk.pin);
  check('S8 图钉头色与地图模式不同', sk.pin !== base.pin, base.pin + ' -> ' + sk.pin);
  check('S9 canvas 注记补丁已安装', sk.patched >= 1, 'patched=' + sk.patched);
  check('S10 免责弹层含「手绘视图为风格化示意图」', sk.disclaimer === true, sk.disclaimer);
  const shotSk = clipOk ? await page.screenshot({ clip: box }) : await page.screenshot();
  const avgSk = await avgOf(page, shotSk);
  const dLbl = dist(avgBase, avgSk);
  check('S11 同一标签区域手绘前后像素确有变化（色差 > 12）', dLbl > 12,
    'dist=' + dLbl.toFixed(1) + (clipOk ? ' clip' : ' fullpage'));
  await page.screenshot({ path: path.join(OUT, 'henan_sketch_labels.png') });

  // ---------- 切回地图：必须完全还原 ----------
  await page.evaluate(() => window.__app.layers.base.setMode('map'));
  await page.waitForFunction("window.__app.layers.base.kind()==='clean'", { timeout: 30000 });
  await sleep(600);
  const back = await snap(page);
  check('R1 切回地图：模式与 body 类还原', back.mode === 'map' && back.sketch === 0 && !back.cls.includes('sketch-mode'),
    JSON.stringify({ mode: back.mode, sketch: back.sketch, cls: back.cls }));
  check('R2 切回地图：标签字体还原', back.font === base.font, base.font + ' / ' + back.font);
  check('R3 切回地图：标签底色还原', back.bg === base.bg, base.bg + ' / ' + back.bg);
  check('R4 切回地图：标签文字色还原', back.color === base.color, base.color + ' / ' + back.color);
  check('R5 切回地图：图钉头色还原', back.pin === base.pin, base.pin + ' / ' + back.pin);
  check('R6 切回地图：等级徽标字体还原', back.lvFont === base.lvFont, base.lvFont + ' / ' + back.lvFont);
  const shotBack = clipOk ? await page.screenshot({ clip: box }) : await page.screenshot();
  const avgBack = await avgOf(page, shotBack);
  check('R7 切回地图：标签区域像素与基线一致（色差 < 3）', dist(avgBack, avgBase) < 3, 'dist=' + dist(avgBack, avgBase).toFixed(2));

  check('X1 console error = 0', consoleErrors.length === 0, JSON.stringify(consoleErrors.slice(0, 5)));

  await browser.close();
  const pass = results.filter(r => r.ok).length;
  console.log(`=== N30 STYLE PROBE: ${pass}/${results.length} PASS ===`);
  fs.writeFileSync(path.join(ROOT, 'reports', 'n30_style_probe.json'),
    JSON.stringify({ pass, total: results.length, results, base, sketch: sk, back }, null, 2));
  process.exit(pass === results.length ? 0 : 1);
})();
