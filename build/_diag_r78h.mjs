// r78 诊断 h：围绕 C1 唯一 FAIL 点做密集 mask/sea 采样，判定是否存在「范围内碎片」
import { chromium } from 'playwright-core';
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const browser = await chromium.launch({ executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files','--use-gl=angle','--use-angle=swiftshader',
         '--enable-unsafe-swiftshader','--hide-scrollbars','--force-device-scale-factor=1'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
await page.goto('file:///G:/SH_tripmap/SH_tripmap.html');
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
const cfg = { c: [116.914, 30.662], step: 0.002, half: 30 };
const out = await page.evaluate((cfg) => {
  const app = window.__app;
  const half = cfg.half, step = cfg.step;
  const res = { center: cfg.c, samples: 0, inRange: 0, inRangeSea: 0, minMask: 1,
                bbox: null, nearest: null, rows: [] };
  let best = 1e9;
  for (let j = -half; j <= half; j++) for (let i = -half; i <= half; i++) {
    const lon = cfg.c[0] + i * step, lat = cfg.c[1] + j * step;
    const m = app.maskAtGeo(lon, lat), s = app.seaAtGeo(lon, lat);
    res.samples++;
    if (m < res.minMask) res.minMask = m;
    if (m < 0.5) {
      res.inRange++;
      if (s > 0.5) res.inRangeSea++;
      if (!res.bbox) res.bbox = [lon, lat, lon, lat];
      else {
        res.bbox[0] = Math.min(res.bbox[0], lon); res.bbox[1] = Math.min(res.bbox[1], lat);
        res.bbox[2] = Math.max(res.bbox[2], lon); res.bbox[3] = Math.max(res.bbox[3], lat);
      }
      const d = Math.hypot(lon - cfg.c[0], lat - cfg.c[1]);
      if (d < best) { best = d; res.nearest = [lon, lat, m, s]; }
    }
  }
  for (let j = half; j >= -half; j--) {
    let row = '';
    for (let i = -half; i <= half; i++) {
      const lon = cfg.c[0] + i * step, lat = cfg.c[1] + j * step;
      const m = app.maskAtGeo(lon, lat), s = app.seaAtGeo(lon, lat);
      row += m < 0.5 ? (s > 0.5 ? '~' : '#') : (s > 0.5 ? '-' : '.');
    }
    res.rows.push(row);
  }
  return res;
}, cfg);
const rows = out.rows; delete out.rows;
console.log(JSON.stringify(out));
console.log(rows.join('\n'));
await browser.close();
