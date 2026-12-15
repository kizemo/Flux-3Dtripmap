// 定位 A3 残差来源：范围外（片元 alpha=0）位置仍与背景不同，枚举该点上的 DOM 覆盖层与 canvas 叠加层
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const out = [];
const log = (s) => { out.push(s); console.log(s); };

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'],
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
await page.goto('file:///G:/SH_tripmap/SH_tripmap.html', { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
await page.evaluate(() => { window.__app.state.active = -1; });
await page.waitForTimeout(1500);

const PTS = [[599, 800], [1123, 842], [1044, 290], [976, 885], [473, 447], [1092, 536]];

const info = await page.evaluate((PTS) => {
  const res = [];
  // 1) 每个点上的 DOM 栈
  for (const [x, y] of PTS) {
    const els = document.elementsFromPoint(x, y).map(e => ({
      tag: e.tagName, id: e.id || '', cls: (e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className) || '',
      z: getComputedStyle(e).zIndex, op: getComputedStyle(e).opacity,
      bg: getComputedStyle(e).backgroundColor, bd: getComputedStyle(e).backgroundImage.slice(0, 60),
    }));
    res.push({ pt: [x, y], els });
  }
  // 2) 所有覆盖在 app 之上的元素（fixed/absolute，pointer-events none 也算）
  const overlays = [];
  for (const e of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(e);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    if (cs.position !== 'fixed' && cs.position !== 'absolute') continue;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    const isCanvas = e.tagName === 'CANVAS';
    overlays.push({
      tag: e.tagName, id: e.id || '', cls: (e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className) || '',
      rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
      z: cs.zIndex, op: cs.opacity, pe: cs.pointerEvents,
      bg: cs.backgroundColor, bgi: cs.backgroundImage.slice(0, 70),
      isCanvas,
    });
  }
  // 3) canvas 清单
  const canvases = [...document.querySelectorAll('canvas')].map(c => {
    const r = c.getBoundingClientRect();
    const cs = getComputedStyle(c);
    return { id: c.id || '', cls: (c.className || ''), rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)], z: cs.zIndex, op: cs.opacity, mix: cs.mixBlendMode, filter: cs.filter };
  });
  return { res, overlays, canvases };
}, PTS);

log('=== DOM 栈（每个 A3 取样点）===');
for (const r of info.res) {
  log(`-- (${r.pt[0]},${r.pt[1]})`);
  for (const e of r.els) log(`   ${e.tag}#${e.id}.${e.cls} z=${e.z} op=${e.op} bg=${e.bg} bd=${e.bd}`);
}
log('=== 覆盖元素（fixed/absolute）===');
for (const o of info.overlays) log(JSON.stringify(o));
log('=== canvas 清单 ===');
for (const c of info.canvases) log(JSON.stringify(c));

fs.writeFileSync('G:/SH_tripmap/build/_probe_overlay.log', out.join('\n') + '\n');
await browser.close();
