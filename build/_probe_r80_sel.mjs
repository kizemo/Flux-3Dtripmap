// 2026-12-18 取证探针：r80「⑤ 空白处拖动 ⇒ 取消选中」在 2618 图钉下 FAIL 的根因
// 只做取证，不改判据：记录 pointerdown/move/up 事件序列、取点处附近是否有图钉、
// 以及 pointerup 前后 state.active 的变化，用于区分「产品回归」与「探针时序/取点问题」。
import { chromium } from 'playwright-core';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
await page.goto(PAGE, { waitUntil: 'load', timeout: 300000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 240000 });
await page.waitForTimeout(2000);

// 1) 先选中一个景点，制造 active 态（对应 r80 的 beforeActive）
const sel = await page.evaluate(() => {
  const pins = (window.__app.pins || []).filter(p => p.screen && p.screen.vis);
  if (!pins.length) return null;
  const p = pins[0];
  window.__app.select(p.spot.id, false);
  return { id: p.spot.id };
});

// 2) 与 r80 完全相同的取点逻辑
const blank = await page.evaluate(() => {
  const W = innerWidth, H = innerHeight;
  const cv = document.getElementById('gl');
  const r = cv.getBoundingClientRect();
  const pins = (window.__app.pins || []).filter(p => p.screen && p.screen.vis)
    .map(p => ({ x: p.screen.x, y: p.screen.y }));
  for (let y = 180; y < H - 140; y += 25) {
    for (let x = 340; x < W - 430; x += 25) {
      const el = document.elementFromPoint(x, y);
      if (!el || el.id !== 'gl') continue;
      const cx = x - r.left, cy = y - r.top;
      let near = false;
      for (const p of pins) { if (Math.hypot(p.x - cx, p.y - cy) < 90) { near = true; break; } }
      if (near) continue;
      return { x, y, pinsVisible: pins.length };
    }
  }
  return null;
});

// 3) 取点附近的图钉（含不可见的）—— 判断 pick() 有没有可能命中
const near = await page.evaluate((b) => {
  if (!b) return null;
  const all = (window.__app.pins || []);
  const near30 = all.filter(p => p.screen && Math.hypot(p.screen.x - b.x, p.screen.y - b.y) < 30)
    .map(p => ({ id: p.spot.id, vis: !!p.screen.vis, dx: Math.round(p.screen.x - b.x), dy: Math.round(p.screen.y - b.y) }));
  const near90 = all.filter(p => p.screen && p.screen.vis && Math.hypot(p.screen.x - b.x, p.screen.y - b.y) < 90).length;
  const el = document.elementFromPoint(b.x, b.y);
  return { near30, near90, elId: el && (el.id || el.className), nPins: all.length };
}, blank);

// 4) 记录事件序列后复现拖动
await page.evaluate(() => {
  window.__ev = [];
  const c = document.getElementById('gl');
  const rec = (n) => (e) => window.__ev.push({ n, x: Math.round(e.clientX), y: Math.round(e.clientY), btn: e.button, tgt: (e.target && (e.target.id || e.target.className)) || '?' });
  c.addEventListener('pointerdown', rec('down'), true);
  c.addEventListener('pointermove', rec('move'), true);
  c.addEventListener('pointerup', rec('up'), true);
  document.addEventListener('pointerup', rec('dup'), true);
});
const before = await page.evaluate(() => ({ active: window.__app.state.active, hidden: document.getElementById('detail').classList.contains('hidden') }));
if (blank) {
  await page.mouse.move(blank.x, blank.y);
  await page.mouse.down();
  await page.mouse.move(blank.x + 70, blank.y + 45, { steps: 8 });
  await page.mouse.up();
}
await page.waitForTimeout(1200);
const after = await page.evaluate(() => ({
  active: window.__app.state.active,
  hidden: document.getElementById('detail').classList.contains('hidden'),
  evN: window.__ev.length,
  moves: window.__ev.filter(e => e.n === 'move').length,
  downs: window.__ev.filter(e => e.n === 'down').length,
  ups: window.__ev.filter(e => e.n === 'up').length,
  seq: window.__ev.slice(0, 14)
}));

console.log(JSON.stringify({ sel, blank, near, before, after }, null, 1));
await browser.close();
