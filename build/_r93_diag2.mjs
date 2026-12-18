// r93 诊断：定位 _probe_mask_south 的 A4 失败点（119.92,28.45）在默认视图下到底画了什么
// 用法：node build\_r93_diag2.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(4000);

const PTS = [[121.47, 31.23], [119.92, 28.45], [121.30, 28.60]];

const info = await page.evaluate((pts) => {
  const A = window.__app;
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const out = {
    canvas: { cw: c.clientWidth, ch: c.clientHeight, aw: c.width, ah: c.height, dpr: window.devicePixelRatio },
    cam: { ...A.state.cam },
    pts: []
  };
  for (const [lon, lat] of pts) {
    const s = A.projectGeo(lon, lat);
    const x = Math.round(s.x), y = Math.round(s.y);
    const el = document.elementsFromPoint(x, y).map(e => e.tagName + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ').join('.') : ''));
    let gl = null;
    if (x >= 0 && y >= 0 && x < t.width && y < t.height) {
      const d = g.getImageData(x, y, 1, 1).data;
      gl = [d[0], d[1], d[2], d[3]];
    }
    out.pts.push({ lon, lat, x, y, vis: s.vis, mask: A.maskAtGeo(lon, lat), gl, els: el });
  }
  return out;
}, PTS);

console.log(JSON.stringify(info, null, 1));

// 截图后在 Python 侧比对该坐标的合成像素
const shot = await page.screenshot({ path: ROOT + '\\build\\_r93_diag2_shot.png', timeout: 180000, animations: 'disabled' });
console.log('shot bytes=' + shot.length);
await browser.close();
