// r93 诊断：舟山近视角下「普陀山」出现 2 个可见实例（r92 探针判据 FAIL）的根因定位
// 用法：node build\_diag_r93_dup.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_r93_dup_diag.txt';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 300)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);

const frames = (n = 10) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

const L = [];

async function setView(lon, lat, dist, pitch, bearing) {
  await page.evaluate(v => {
    const a = window.__app;
    a.state.cam.lon = v.lon; a.state.cam.lat = v.lat; a.state.cam.dist = v.dist;
    a.state.cur.lon = v.lon; a.state.cur.lat = v.lat; a.state.cur.dist = v.dist;
    if (v.pitch != null) { a.state.cam.pitch = v.pitch; a.state.cur.pitch = v.pitch; }
    if (v.bearing != null) { a.state.cam.bearing = v.bearing; a.state.cur.bearing = v.bearing; }
    a.layers.places.set(4);
  }, { lon, lat, dist, pitch, bearing });
  await frames(60);
  await page.waitForTimeout(800);
  await frames(20);
}

async function dump(kw) {
  return await page.evaluate(k => {
    const out = [];
    document.querySelectorAll('#labels .lbl').forEach(el => {
      const nm = el.querySelector('.nm');
      const text = (nm ? nm.textContent : el.textContent || '').trim();
      if (!text.includes(k)) return;
      const r = el.getBoundingClientRect();
      const ds = {};
      for (const key of Object.keys(el.dataset || {})) ds[key] = el.dataset[key];
      const childDs = {};
      if (nm) for (const key of Object.keys(nm.dataset || {})) childDs[key] = nm.dataset[key];
      out.push({
        text, cls: el.className,
        display: el.style.display, hidden: el.style.display === 'none',
        x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2),
        w: Math.round(r.width), h: Math.round(r.height),
        ds, childDs,
        title: el.getAttribute('title') || '',
        html: el.outerHTML.slice(0, 260)
      });
    });
    return out;
  }, kw);
}

const ZS = { lon: 122.36, lat: 29.99, dist: 90 };

// 1) 逐档 pitch 扫描（默认 bearing 保持 -0.35）
for (const pitch of [Math.PI / 2, 1.2, 1.0, 0.8, 0.6]) {
  await setView(ZS.lon, ZS.lat, ZS.dist, pitch, null);
  const vis = (await dump('普陀山')).filter(o => !o.hidden && o.w > 0);
  L.push('pitch=' + pitch.toFixed(3) + ' → 「普陀山」可见实例=' + vis.length +
    '  位置=' + vis.map(o => o.x + ',' + o.y).join(' | '));
}

// 2) 在当前默认（俯视）姿态下 dump 详情
await setView(ZS.lon, ZS.lat, ZS.dist, Math.PI / 2, -0.35);
const det = await dump('普陀山');
L.push('\n---- 俯视(π/2, bearing=-0.35) 下所有含「普陀山」的标签元素 ----');
det.forEach((o, i) => {
  L.push('#' + (i + 1) + ' text=' + o.text + ' cls=' + o.cls + ' display=' + o.display +
    ' x=' + o.x + ' y=' + o.y + ' w=' + o.w + ' h=' + o.h);
  L.push('    dataset=' + JSON.stringify(o.ds) + ' nm.dataset=' + JSON.stringify(o.childDs));
  L.push('    title=' + o.title);
  L.push('    html=' + o.html);
});

// 3) 相机与闸门状态
const st = await page.evaluate(() => {
  const a = window.__app;
  return {
    cam: a.state.cam, cur: a.state.cur,
    isTopDown: a.view.isTopDown(), locked: a.view.locked()
  };
});
L.push('\n---- 相机状态 ----');
L.push(JSON.stringify(st, null, 2));

// 4) 全景视角下同一关键词
await setView(119.53125, 30.672788, 1200, Math.PI / 2, -0.35);
const pan = await dump('普陀山');
L.push('\n---- 全景(经度=全景中心, lat=30.6728, dist=1200) 下含「普陀山」的元素 ----');
pan.forEach((o, i) => L.push('#' + (i + 1) + ' text=' + o.text + ' cls=' + o.cls +
  ' display=' + o.display + ' x=' + o.x + ' y=' + o.y + ' dataset=' + JSON.stringify(o.ds)));

L.push('\npageErrors=' + errs.length + ' consoleErrors=' + cerrs.length);
if (errs.length) L.push(errs.join('\n'));

fs.writeFileSync(OUT, L.join('\n'), 'utf8');
console.log(L.join('\n'));
await browser.close();
