// 公路网图层 / 地名图层 / 底图开关 的专项验收脚本
// 判据设计原则：每条断言都有「好 / 坏」两侧样本，且不依赖人工看图。
// 运行：node build\verify_layers.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
import { fileURLToPath as __f2p, pathToFileURL as __p2u } from 'node:url';
import __np from 'node:path';
const ROOT = __np.resolve(__np.dirname(__f2p(import.meta.url)), '..');
const PAGE = __p2u(__np.join(ROOT, 'dist/sh/index.html')).href;
const OUT = __np.join(ROOT, 'build', 'verify');
fs.mkdirSync(OUT, { recursive: true });

const ROAD_RGB = {
  motorway: [255, 75, 62],     // #ff4b3e
  trunk: [255, 159, 28],      // #ff9f1c
  primary: [255, 224, 102],   // #ffe066
  secondary: [242, 246, 250]  // #f2f6fa
};

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 400)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);

const settle = (ms = 60000) => page.evaluate(timeout => new Promise(res => {
  const s = window.__app.state, t = performance.now();
  const chk = () => {
    const c = s.cur, g = s.cam;
    const d = Math.abs(Math.log(c.dist / g.dist)) + Math.abs(c.lon - g.lon) * 1e-3 +
              Math.abs(c.lat - g.lat) * 1e-3 + Math.abs(c.bearing - g.bearing) * 1e-2;
    if (d < 0.0015 || performance.now() - t > timeout) res({ d: +d.toFixed(5), ms: Math.round(performance.now() - t) });
    else requestAnimationFrame(chk);
  };
  chk();
}), ms);

const frames = (n = 3) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

const frameMs = () => page.evaluate(() => new Promise(res => {
  const ts = []; let last = performance.now(), n = 0;
  const f = t => {
    ts.push(t - last); last = t;
    if (++n < 14) requestAnimationFrame(f);
    else { ts.shift(); res(Math.round(ts.reduce((a, b) => a + b, 0) / ts.length)); }
  };
  requestAnimationFrame(f);
}));

// 与 verify_iso.mjs 一致：同时设 cam 与 cur，跳过缓动，判据在静止相机上取样
const setCam = c => page.evaluate(v => {
  const s = window.__app.state;
  Object.assign(s.cam, v); Object.assign(s.cur, v);
}, c);

const checks = [];
const add = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail ?? ''}`); };

/* ---------- 1. 运行期无错误 ---------- */
add('no page errors', errs.length === 0, `pageErrors=${errs.length}`);
add('no console errors', cerrs.length === 0, `consoleErrors=${cerrs.length}`);
if (errs.length) console.log('  pageErrors:', errs.slice(0, 5));
if (cerrs.length) console.log('  consoleErrors:', cerrs.slice(0, 5));

/* ---------- 2. 公路网图层：存在 / 规模 / 四个等级各有网格 ---------- */
await page.evaluate(() => window.__app.layers.roads.lod(false));   // 本节按「四级全画」验收；缩放分级见 2c
await frames(3);                                                    // 可见性由 tick 每帧合成，必须先渲染几帧再读
const roadMeta = await page.evaluate(() => {
  const a = window.__app, L = a.layers.roads;
  return {
    present: L.present, on: L.on(), segments: L.segments, points: L.points, tol: L.tol,
    meshes: L.meshes(), tris: a.renderer.info.render.triangles,
    legend: Array.from(document.querySelectorAll('#roadCls input')).map(i => i.dataset.cls),
    legendText: document.getElementById('roadCls').textContent.replace(/\s+/g, ' ').trim(),
    btn: !!document.getElementById('roadBtn')
  };
});
add('roads layer present', roadMeta.present === true, `segments=${roadMeta.segments} points=${roadMeta.points} tol=${roadMeta.tol}`);
add('roads default ON', roadMeta.on === true, `on=${roadMeta.on}`);
add('roads 4 class meshes, all visible', roadMeta.meshes.length === 4 && roadMeta.meshes.every(m => m.visible && m.tris > 0),
    roadMeta.meshes.map(m => `${m.cls}:${m.tris}tri`).join(' '));
const expectTris = (roadMeta.points - roadMeta.segments) * 2;
add('roads triangle count = (points - segments) * 2', roadMeta.meshes.reduce((s, m) => s + m.tris, 0) === expectTris,
    `tris=${roadMeta.meshes.reduce((s, m) => s + m.tris, 0)} expect=${expectTris}`);
add('road legend has 4 class checkboxes', roadMeta.legend.length === 4 && roadMeta.btn,
    `cls=[${roadMeta.legend.join(',')}] btn=${roadMeta.btn} text="${roadMeta.legendText}"`);

/* ---------- 2c. 缩放分级：默认只画高速，放大后依次淡入 国道 → 省道 → 县道 ---------- */
const cam0 = await page.evaluate(() => Object.assign({}, window.__app.state.cam));
const lodCheck = async (dist) => {
  await setCam({ lon: 120.4, lat: 31.15, dist, bearing: -0.42, pitch: 0.92 });
  await settle();
  await frames(3);
  return page.evaluate(() => {
    const L = window.__app.layers.roads;
    return { vis: L.meshes().filter(m => m.visible).map(m => m.cls), fade: L.fade(), lodOn: L.lodOn() };
  });
};
await page.evaluate(() => window.__app.layers.roads.lod(true));
const lod760 = await lodCheck(760);
add('LOD default view (dist 760) draws motorway only',
    lod760.lodOn === true && lod760.vis.join() === 'motorway' && lod760.fade.motorway === 1,
    `vis=[${lod760.vis}] fade=${JSON.stringify(lod760.fade)}`);
const lod600 = await lodCheck(600);
add('LOD dist 600 adds trunk, still no primary/secondary',
    lod600.vis.includes('motorway') && lod600.vis.includes('trunk') && !lod600.vis.includes('primary') && !lod600.vis.includes('secondary'),
    `vis=[${lod600.vis}] fade=${JSON.stringify(lod600.fade)}`);
const lod430 = await lodCheck(430);
add('LOD dist 430 adds primary, still no secondary',
    lod430.vis.includes('primary') && !lod430.vis.includes('secondary'), `vis=[${lod430.vis}] fade=${JSON.stringify(lod430.fade)}`);
const lod260 = await lodCheck(260);
add('LOD dist 260 draws all four classes', lod260.vis.length === 4, `vis=[${lod260.vis}] fade=${JSON.stringify(lod260.fade)}`);
await setCam(cam0);
await settle();
await frames(3);
await page.evaluate(() => window.__app.layers.roads.lod(false));   // 后续像素判据沿用「四级全画」

/* ---------- 2b. 图例可点性回归：控件必须在最上层，且不压导览条 ---------- */
const legendHit = await page.evaluate(() => {
  const el = document.querySelector('#roadCls input[data-cls="motorway"]');
  const r = el.getBoundingClientRect();
  const cx = Math.round(r.left + r.width / 2), cy = Math.round(r.top + r.height / 2);
  const top = document.elementFromPoint(cx, cy);
  const a = document.getElementById('legend').getBoundingClientRect();
  const b = document.getElementById('tourbar').getBoundingClientRect();
  const sb = document.getElementById('sidebar').getBoundingClientRect();
  return {
    cx, cy, inView: r.top >= 0 && r.bottom <= window.innerHeight,
    topTag: top ? top.tagName : null,
    isLegend: !!(top && top.closest('#legend')),
    overlapTourbar: a.right > b.left && b.right > a.left && a.bottom > b.top && b.bottom > a.top,
    overlapSidebar: a.left < sb.right && sb.left < a.right && a.top < sb.bottom && sb.top < a.bottom
  };
});
add('legend controls are topmost and reachable', legendHit.isLegend && legendHit.inView, JSON.stringify(legendHit));
add('legend overlaps neither sidebar nor tour bar', !legendHit.overlapTourbar && !legendHit.overlapSidebar,
    `tourbar=${legendHit.overlapTourbar} sidebar=${legendHit.overlapSidebar}`);

/* ---------- 3. 性能：开 / 关公路网的单帧耗时（软件渲染） ---------- */
await setCam({ lon: 119.9, lat: 31.6, dist: 260, pitch: 0.85, bearing: 0 });
const st0 = await settle();
await frames(3);
const msOn = await frameMs();
await page.evaluate(() => window.__app.layers.roads.set(false));
await frames(3);
const msOff = await frameMs();
await page.evaluate(() => window.__app.layers.roads.set(true));
await frames(3);
console.log(`INFO  frame ms  roadsON=${msOn}  roadsOFF=${msOff}  settle=${JSON.stringify(st0)}`);
add('frame time stays usable with roads on (software GL)', msOn < 2500, `on=${msOn}ms off=${msOff}ms`);

/* ---------- 4. 像素判据：公路真的画出来了（开=有色块 / 关=零命中） ---------- */
const roadProbe = (cls) => page.evaluate(({ cls, rgb }) => {
  const a = window.__app, c = document.getElementById('gl');
  const samples = a.layers.roads.samples(cls);
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const W = t.width, H = t.height, img = g.getImageData(0, 0, W, H).data;
  let cand = 0, best = null;
  for (const [lon, lat] of samples) {
    if (a.maskAtGeo(lon, lat) > 0.5) continue;                 // 范围外被遮罩吃掉，不作判据
    const s = a.projectGeo(lon, lat);
    if (!s.vis || s.x < 30 || s.x > W - 30 || s.y < 90 || s.y > H - 30) continue;
    cand++;
    let hit = 0;
    const x0 = Math.round(s.x) - 14, y0 = Math.round(s.y) - 14;
    for (let y = Math.max(0, y0); y < Math.min(H, y0 + 28); y++) {
      for (let x = Math.max(0, x0); x < Math.min(W, x0 + 28); x++) {
        const i = (y * W + x) * 4;
        if (Math.abs(img[i] - rgb[0]) < 26 && Math.abs(img[i + 1] - rgb[1]) < 30 && Math.abs(img[i + 2] - rgb[2]) < 30) hit++;
      }
    }
    if (!best || hit > best.hit) best = { lon: +lon.toFixed(4), lat: +lat.toFixed(4), x: Math.round(s.x), y: Math.round(s.y), hit };
  }
  return { cand, best, samples: samples.length };
}, { cls, rgb: ROAD_RGB[cls] });

const mwOn = await roadProbe('motorway');
await page.evaluate(() => window.__app.layers.roads.set(false));
await frames(3);
const mwOff = await roadProbe('motorway');
await page.evaluate(() => window.__app.layers.roads.set(true));
await frames(3);
add('motorway pixels present when ON', mwOn.cand > 0 && mwOn.best && mwOn.best.hit >= 6,
    `cand=${mwOn.cand}/${mwOn.samples} best=${JSON.stringify(mwOn.best)}`);
add('motorway pixels absent when OFF (坏侧)', mwOff.cand === mwOn.cand && mwOff.best.hit === 0,
    `cand=${mwOff.cand} best=${JSON.stringify(mwOff.best)}`);

const priOn = await roadProbe('primary');
add('primary pixels present (等级配色可区分)', priOn.cand > 0 && priOn.best && priOn.best.hit >= 4,
    `cand=${priOn.cand} best=${JSON.stringify(priOn.best)}`);

/* ---------- 5. 顶栏按钮 + 图例勾选：真实 DOM 点击 ---------- */
await page.click('#roadBtn');
await frames(3);
const afterBtnOff = await page.evaluate(() => ({ on: window.__app.layers.roads.on(), cls: document.getElementById('roadBtn').classList.contains('on') }));
add('roadBtn click hides layer', afterBtnOff.on === false && afterBtnOff.cls === false, JSON.stringify(afterBtnOff));
await page.click('#roadBtn');
await frames(3);
const afterBtnOn = await page.evaluate(() => ({ on: window.__app.layers.roads.on(), cls: document.getElementById('roadBtn').classList.contains('on') }));
add('roadBtn click shows layer again', afterBtnOn.on === true && afterBtnOn.cls === true, JSON.stringify(afterBtnOn));

await page.click('#roadCls input[data-cls="motorway"]');
await frames(3);
const clsOff = await page.evaluate(() => window.__app.layers.roads.meshes().filter(m => m.cls === 'motorway')[0].visible);
const mwClsOff = await roadProbe('motorway');
add('uncheck motorway hides only that class', clsOff === false && mwClsOff.best.hit === 0,
    `visible=${clsOff} cand=${mwClsOff.cand} best=${JSON.stringify(mwClsOff.best)}`);
const priStill = await roadProbe('primary');
add('other classes stay visible after unchecking motorway', priStill.best && priStill.best.hit >= 4,
    `cand=${priStill.cand} best=${JSON.stringify(priStill.best)}`);
await page.click('#roadCls input[data-cls="motorway"]');
await frames(3);
const clsOn = await page.evaluate(() => window.__app.layers.roads.meshes().filter(m => m.cls === 'motorway')[0].visible);
add('re-check motorway restores it', clsOn === true, `visible=${clsOn}`);

/* ---------- 6. 地名图层：规模 / 分级 / 级别选择 ---------- */
// 取样视角 = 打开地图时的默认全景；近景以图钉标签为主，省名会让位给图钉
await setCam({ lon: 119.53, lat: 31.74, dist: 1080, pitch: 0.74, bearing: -0.35 });
await frames(4);
const geoStats = () => page.evaluate(() => {
  const a = window.__app, L = a.layers.places, st = L.stats();
  const c = document.getElementById('geo');
  const t = document.createElement('canvas'); t.width = c.width; t.height = c.height;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const d = g.getImageData(0, 0, t.width, t.height).data;
  let ink = 0;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 40) ink++;
  return {
    lv: L.lv(), total: L.total, counts: L.counts(), maskedOut: L.maskedOut(),
    cand: st.cand, drawn: st.drawn, byLv: st.byLv, names: st.names, boxes: st.boxes, ink,
    segOn: Array.from(document.querySelectorAll('#placeSeg button')).map(b => b.dataset.lv + (b.classList.contains('on') ? '*' : ''))
  };
});

const p0 = await geoStats();
// 期望值随 2026-12-13h 图幅南扩（elev lat_bot 28.304 → 27.372）更新：
// places.json 由 4183 条（9/45/330/3799）变为 4666 条（9/48/359/4250）。
add('places layer present, 4666 items', p0.total === 4666, `total=${p0.total} counts=${JSON.stringify(p0.counts)}`);
add('places split 省9 / 市48 / 县359 / 镇4250',
    p0.counts[1] === 9 && p0.counts[2] === 48 && p0.counts[3] === 359 && p0.counts[4] === 4250,
    JSON.stringify(p0.counts));
add('places default level = 市(2)', p0.lv === 2 && p0.segOn.includes('2*'), `lv=${p0.lv} seg=${p0.segOn.join(',')}`);
add('dataset has places outside 5h range (判据非空)', p0.maskedOut > 0, `maskedOut=${p0.maskedOut}`);

const byLv = {};
// 底图改成「无路无字」后，路名标注在地图模式也会画到同一块文本画布（#geo）上。
// 量地名级别墨迹前先关掉路名标注，量完再打开，避免把路名墨迹算成地名墨迹。
await page.evaluate(() => window.__app.layers.places.set(0));
// 2026-12-18 起水系名（湖泊 / 河流）已改成 DOM 标签层（.lbl.watername，与山峰名同级），
// 不再画在 #geo 文本画布上。下面这两次开关是为兼容旧口径保留的隔离：理论上已不影响墨迹，
// 仍然保留，万一水系名回退到画布实现时这条判据不会被打破。
await page.evaluate(() => window.__app.layers.waterLabels.set(false));
await frames(3);
const rlOnLv0 = await geoStats();
await page.evaluate(() => window.__app.layers.roadLabels.set(false));
await frames(3);
const rlOffLv0 = await geoStats();
add('map mode: road labels share the text canvas (places lv=0 -> ink>0 with labels, 0 without)',
    rlOnLv0.drawn === 0 && rlOnLv0.ink > 0 && rlOffLv0.ink === 0 && rlOffLv0.drawn === 0,
    `ink_on=${rlOnLv0.ink} ink_off=${rlOffLv0.ink} drawn=${rlOnLv0.drawn}`);
for (const lv of [0, 1, 2, 3, 4]) {
  await page.evaluate(v => window.__app.layers.places.set(v), lv);
  await frames(3);
  byLv[lv] = await geoStats();
}
await page.evaluate(() => window.__app.layers.roadLabels.set(true));
await page.evaluate(() => window.__app.layers.waterLabels.set(true));   // 量完墨迹把水系标注恢复
await frames(3);
add('lv=0 draws nothing', byLv[0].drawn === 0 && byLv[0].ink === 0, `drawn=${byLv[0].drawn} ink=${byLv[0].ink}`);
add('lv=1 only provinces', byLv[1].drawn > 0 && byLv[1].byLv[1] > 0 && byLv[1].byLv[2] === 0 && byLv[1].byLv[3] === 0 && byLv[1].byLv[4] === 0,
    `drawn=${byLv[1].drawn} byLv=${JSON.stringify(byLv[1].byLv)}`);
add('lv=2 provinces+cities only', byLv[2].byLv[1] > 0 && byLv[2].byLv[2] > 0 && byLv[2].byLv[3] === 0 && byLv[2].byLv[4] === 0,
    `drawn=${byLv[2].drawn} byLv=${JSON.stringify(byLv[2].byLv)}`);
add('lv=3 adds counties, still no towns', byLv[3].byLv[3] > 0 && byLv[3].byLv[4] === 0,
    `drawn=${byLv[3].drawn} byLv=${JSON.stringify(byLv[3].byLv)}`);
add('lv=4 adds towns', byLv[4].byLv[4] > 0, `drawn=${byLv[4].drawn} byLv=${JSON.stringify(byLv[4].byLv)}`);
add('drawn count strictly increases with level',
    byLv[0].drawn < byLv[1].drawn && byLv[1].drawn < byLv[2].drawn && byLv[2].drawn < byLv[3].drawn && byLv[3].drawn < byLv[4].drawn,
    [0, 1, 2, 3, 4].map(v => `lv${v}=${byLv[v].drawn}`).join(' '));
add('geo canvas ink increases with level',
    byLv[0].ink === 0 && byLv[1].ink > 0 && byLv[4].ink > byLv[2].ink && byLv[2].ink > byLv[1].ink,
    [0, 1, 2, 3, 4].map(v => `lv${v}=${byLv[v].ink}`).join(' '));

/* ---------- 7. 地名：范围外不标 + 标签互不重叠 ---------- */
const lv4 = byLv[4];
const outsideDrawn = await page.evaluate(names => names.filter(n => window.__app.maskAtGeo(n[1], n[2]) > 0.5).length, lv4.names);
add('no place name drawn outside 5h range', outsideDrawn === 0, `drawn=${lv4.names.length} outside=${outsideDrawn} maskedOutTotal=${lv4.maskedOut}`);

let overlap = 0, pairChecked = 0;
for (let i = 0; i < lv4.boxes.length; i++) {
  for (let j = i + 1; j < lv4.boxes.length; j++) {
    const A = lv4.boxes[i], B = lv4.boxes[j];
    pairChecked++;
    if (A[2] - B[0] > 0.5 && B[2] - A[0] > 0.5 && A[3] - B[1] > 0.5 && B[3] - A[1] > 0.5) overlap++;
  }
}
add('place labels never overlap each other (lv=4)', overlap === 0,
    `boxes=${lv4.boxes.length}/${lv4.drawn} pairs=${pairChecked} overlap=${overlap}`);

/* ---------- 8. 地名级别：真实 DOM 分段按钮 ---------- */
await page.click('#placeSeg button[data-lv="4"]');
await frames(3);
const seg4 = await page.evaluate(() => ({ lv: window.__app.layers.places.lv(), on: document.querySelector('#placeSeg button[data-lv="4"]').classList.contains('on') }));
add('placeSeg button sets level 4', seg4.lv === 4 && seg4.on === true, JSON.stringify(seg4));
await page.click('#placeSeg button[data-lv="0"]');
await frames(3);
const seg0 = await page.evaluate(() => ({ lv: window.__app.layers.places.lv(), drawn: window.__app.layers.places.stats().drawn }));
add('placeSeg button turns names off', seg0.lv === 0 && seg0.drawn === 0, JSON.stringify(seg0));
await page.click('#placeSeg button[data-lv="2"]');
await frames(3);

/* ---------- 9. 底图影像开关 ---------- */
await setCam({ lon: 121.47, lat: 31.23, dist: 120, pitch: 0.9, bearing: 0 });
await page.evaluate(() => window.__app.layers.roads.set(false));   // 先关公路，避免干扰饱和度判据
await settle();
await frames(3);
const satSample = () => page.evaluate(() => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const W = t.width, H = t.height;
  const x0 = Math.round(W / 2) - 220, y0 = Math.round(H / 2) - 160;
  const d = g.getImageData(x0, y0, 440, 320).data;
  let sum = 0, n = 0;
  for (let i = 0; i < d.length; i += 4) {
    const r = d[i], gg = d[i + 1], b = d[i + 2];
    const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b);
    if (mx < 8) continue;
    sum += (mx - mn) / mx; n++;
  }
  return { sat: n ? +(sum / n).toFixed(4) : 0, n };
});
const satOn = await satSample();
const baseDefault = await page.evaluate(() => window.__app.layers.base.on());
await page.click('#lyBase');
await frames(3);
const satOff = await satSample();
const baseAfter = await page.evaluate(() => window.__app.layers.base.on());
add('base imagery default ON', baseDefault === true, `on=${baseDefault}`);
add('uncheck base imagery -> pure hypsometric tint (more saturated)', baseAfter === false && satOff.sat > satOn.sat,
    `sat_on=${satOn.sat}(n=${satOn.n}) sat_off=${satOff.sat}(n=${satOff.n})`);
await page.click('#lyBase');
await frames(3);
const baseRestored = await page.evaluate(() => window.__app.layers.base.on());
add('re-check base imagery restores it', baseRestored === true, `on=${baseRestored}`);

/* ---------- 10. 存证截图 ---------- */
await setCam({ lon: 119.9, lat: 31.6, dist: 420, pitch: 0.85, bearing: 0 });
await page.evaluate(() => { window.__app.layers.roads.set(true); window.__app.layers.places.set(4); });
await settle();
await page.waitForTimeout(800);
await page.screenshot({ path: OUT + '\\layers_roads_places_lv4.png' });

await page.evaluate(() => { window.__app.layers.roads.set(false); window.__app.layers.places.set(0); });
await frames(4);
await page.screenshot({ path: OUT + '\\layers_off.png' });

await page.evaluate(() => {
  window.__app.layers.roads.set(true); window.__app.layers.places.set(3);
  window.__app.layers.base.set(false);
});
await frames(4);
await page.screenshot({ path: OUT + '\\layers_baseoff.png' });

await page.evaluate(() => { window.__app.layers.base.set(true); window.__app.layers.places.set(2); });
await frames(3);

const fail = checks.filter(c => !c.ok);
console.log(`\n==== verify_layers: ${checks.length - fail.length}/${checks.length} PASS ====`);
if (fail.length) console.log('FAILED:\n' + fail.map(f => '  - ' + f.name + '  ' + (f.detail ?? '')).join('\n'));
try {
  fs.writeFileSync(ROOT + '\\build\\verify_layers.log',
    checks.map(c => `${c.ok ? 'PASS' : 'FAIL'}  ${c.name}  ${c.detail ?? ''}`).join('\n') + '\n', 'utf8');
} catch (e) {
  // 自带固定路径日志写失败（文件被占用等）不应把全绿的门禁拖成非零退出；判据结果以 stdout 为准
  console.log('WARN  写 build/verify_layers.log 失败：' + e.message);
}

await browser.close();
process.exit(fail.length ? 1 : 0);
