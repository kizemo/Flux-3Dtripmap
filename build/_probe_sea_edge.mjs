// 东侧海域「浅蓝 → 遮罩深蓝」边界的像素级诊断 + 标签/缩放按钮现状盘点
// 运行：node build\_probe_sea_edge.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const elev = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForTimeout(3000);

const setCam = async (cam) => {
  await page.evaluate(c => {
    const s = window.__app.state;
    Object.assign(s.cam, c); Object.assign(s.cur, c);
  }, cam);
  await page.evaluate(() => new Promise(res => {
    const s = window.__app.state, t0 = performance.now();
    const chk = () => {
      const d = Math.abs(Math.log(s.cur.dist / s.cam.dist));
      if (d < 0.002 || performance.now() - t0 > 12000) return res();
      requestAnimationFrame(chk);
    };
    chk();
  }));
  await page.waitForTimeout(500);
};

/* ---------- A. 合成截图（页面背景 + 画布）沿扫描线取色带 ---------- */
const pano = {
  lon: (elev.lon_left + elev.lon_right) / 2,
  lat: (elev.lat_top + elev.lat_bot) / 2 - 0.6,
  dist: 1200, pitch: 0.74, bearing: -0.35
};
await setCam(pano);
const shot = await page.screenshot({ type: 'png' });
const b64 = shot.toString('base64');

const scan = await page.evaluate(async ({ dataUrl, ys }) => {
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = dataUrl; });
  const W = img.naturalWidth, H = img.naturalHeight;
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const out = [];
  for (const y of ys) {
    const d = g.getImageData(0, y, W, 1).data;
    const runs = [];
    let cur = null;
    for (let x = 0; x < W; x++) {
      const i = x * 4;
      const rgb = [d[i], d[i + 1], d[i + 2]];
      if (cur && Math.abs(rgb[0] - cur.rgb[0]) < 6 && Math.abs(rgb[1] - cur.rgb[1]) < 6 && Math.abs(rgb[2] - cur.rgb[2]) < 6) {
        cur.n++; cur.x1 = x;
      } else {
        if (cur) runs.push(cur);
        cur = { x0: x, x1: x, n: 1, rgb };
      }
    }
    runs.push(cur);
    // 只保留长度 >= 6 px 的色带，并标注最大跳变处的 ΔRGB
    const big = runs.filter(r => r.n >= 6);
    const steps = [];
    for (let i = 1; i < big.length; i++) {
      const a = big[i - 1].rgb, b = big[i].rgb;
      const dd = Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]);
      steps.push({ at: big[i].x0, d: dd, from: a, to: b, w: big[i].n });
    }
    out.push({ y, width: W, bands: big.map(r => `x${r.x0}-${r.x1}[${r.rgb.join(',')}]w${r.n}`),
               maxStep: steps.reduce((m, s) => s.d > (m ? m.d : 0) ? s : m, null) });
  }
  return out;
}, { dataUrl: 'data:image/png;base64,' + b64, ys: [430, 520, 610] });

console.log('=== A. 全景视图：横向色带（x 0..1600）===');
for (const s of scan) {
  console.log(`y=${s.y}  maxStep=${s.maxStep ? `Δ${s.maxStep.d} @x${s.maxStep.at} ${s.maxStep.from.join(',')}→${s.maxStep.to.join(',')}` : 'none'}`);
  console.log('   ' + s.bands.join(' '));
}

/* ---------- B. 标签现状盘点（各缩放级别） ---------- */
const levels = [1200, 760, 420, 300, 220];
const census = [];
for (const dist of levels) {
  await setCam({ ...pano, dist });
  const c = await page.evaluate(() => {
    const els = [...document.querySelectorAll('#labels .lbl')];
    let vis = 0, withName = 0, badgeOnly = 0, empty = 0;
    const sample = [];
    for (const el of els) {
      if (el.style.display === 'none') continue;
      vis++;
      const nm = el.querySelector('.nm');
      const name = nm ? nm.textContent : el.textContent.replace(/^[0-9A]+/, '');
      const hasBadge = !!el.querySelector('.lv');
      if (name && name.trim()) withName++; else if (hasBadge) badgeOnly++; else empty++;
      if (sample.length < 4) sample.push((hasBadge ? el.querySelector('.lv').textContent : '-') + '/' + (name || ''));
    }
    const t = document.getElementById('speedBtn');
    return { vis, withName, badgeOnly, empty, sample, speedText: t ? t.textContent : null };
  });
  census.push({ dist, ...c });
}
console.log('\n=== B. 标签现状（dist → 可见标签 / 含名 / 仅等级 / 空）===');
for (const c of census) console.log(`dist=${c.dist} vis=${c.vis} name=${c.withName} badgeOnly=${c.badgeOnly} empty=${c.empty} btn="${c.speedText}" e.g. ${c.sample.join(' ; ')}`);

console.log('\npageErrors=', errs.length, errs.slice(0, 3));
await browser.close();
