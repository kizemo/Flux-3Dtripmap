// 默认全景适配测量：给出若干 (lat 中心偏移, dist, pitch) 组合下
// 图幅四角 + 范围最南点 + 范围最北点的屏幕坐标，找出南缘不被视口底边切掉的默认视角。
import { chromium } from 'playwright-core';
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
await page.goto('file:///G:/SH_tripmap/SH_tripmap.html', { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
await page.waitForTimeout(2500);
await page.evaluate(() => { window.__app.state.active = -1; });

const combos = [
  { name: 'current(1080/0.74/mid)', dLat: 0, dist: 1080, pitch: 0.74 },
  { name: '1080/0.74/-0.6', dLat: -0.6, dist: 1080, pitch: 0.74 },
  { name: '1200/0.74/-0.6', dLat: -0.6, dist: 1200, pitch: 0.74 },
  { name: '1250/0.80/-0.7', dLat: -0.7, dist: 1250, pitch: 0.80 },
  { name: '1300/0.85/-0.8', dLat: -0.8, dist: 1300, pitch: 0.85 },
  { name: '1200/0.90/-0.6', dLat: -0.6, dist: 1200, pitch: 0.90 },
  { name: '1150/0.95/-0.6', dLat: -0.6, dist: 1150, pitch: 0.95 },
];
const rows = [];
for (const c of combos) {
  const r = await page.evaluate(async (c) => {
    const A = window.__app, E = window.__ELEV, st = A.state;
    const mid = (E.lat_top + E.lat_bot) / 2;
    st.cam.lon = (E.lon_left + E.lon_right) / 2; st.cam.lat = mid + c.dLat;
    st.cam.dist = c.dist; st.cam.pitch = c.pitch; st.cam.bearing = -0.35;
    st.cur.lon = st.cam.lon; st.cur.lat = st.cam.lat; st.cur.dist = c.dist; st.cur.pitch = c.pitch; st.cur.bearing = -0.35;
    for (let i = 0; i < 8; i++) await new Promise(r => requestAnimationFrame(r));
    const W = window.innerWidth, H = window.innerHeight;
    const pts = {
      boardSW: [E.lon_left, E.lat_bot], boardSE: [E.lon_right, E.lat_bot],
      boardNW: [E.lon_left, E.lat_top], boardNE: [E.lon_right, E.lat_top],
      liShuiS: [119.2, 27.45], taiZhouS: [121.3, 28.05], shanghai: [121.47, 31.23]
    };
    const out = {};
    for (const k of Object.keys(pts)) {
      const s = A.projectGeo(pts[k][0], pts[k][1]);
      out[k] = [Math.round(s.x), Math.round(s.y)];
    }
    // 范围内像素在视口内的覆盖率（粗采样）
    let inView = 0, total = 0;
    for (let lon = E.lon_left; lon <= E.lon_right; lon += 0.15) for (let lat = E.lat_bot; lat <= E.lat_top; lat += 0.15) {
      if (A.maskAtGeo(lon, lat) > 0.5) continue;
      total++;
      const s = A.projectGeo(lon, lat);
      if (s.x >= 330 && s.x <= W - 4 && s.y >= 60 && s.y <= H - 4) inView++;
    }
    return { out, inView, total, W, H };
  }, c);
  rows.push({ name: c.name, ...r });
}
const lines = ['=== fit probe ==='];
for (const r of rows) {
  lines.push(`${r.name}  inView=${r.inView}/${r.total}  ` +
    Object.keys(r.out).map(k => `${k}=${r.out[k].join(',')}`).join('  '));
}
lines.push('errs=' + JSON.stringify(errs));
console.log(lines.join('\n'));
await browser.close();
