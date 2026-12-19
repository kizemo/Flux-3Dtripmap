// 底图双模式（地图 / 卫星）+「底图无路无字」+ 文本图层可单独关闭 + 山区景区名标签 的专项验收
// 判据原则：每条断言有好/坏两侧样本，不依赖人工看图。运行：node build\verify_basemap.mjs
//
// 2026-12-13e 行为变更：底图改为矢量渲染的「无路无字」干净底图（atlas_clean.jpg），
// 开关公路网不再切换底图（旧做法是在栅格上抹掉公路，会留下模糊抹痕与被抹残的地名）。
// 因此原来的 noroads / satnoroads 判据全部作废，改为：
//   ① 资产级：干净底图里没有任何深色像素 / OSM 栅格公路色像素（文字与道路描边都是深色）；
//   ② 运行时：矢量层隐藏时开关公路网画面几乎不变（底图里本来就没有路可关）；
//   ③ 反向好样本：矢量层可见时开关公路网，公路抽样窗口内画面大面积改变（路确实来自矢量层）；
//   ④ 文本图层：地名关掉后 drawn 归零，且 WebGL 画面不变（文本不在图片里）。
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
import { fileURLToPath as __f2p, pathToFileURL as __p2u } from 'node:url';
import __np from 'node:path';
const ROOT = __np.resolve(__np.dirname(__f2p(import.meta.url)), '..');
const PAGE = __p2u(__np.join(ROOT, 'dist/sh/index.html')).href;
const OUT = __np.join(ROOT, 'build', 'verify');
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
// 截图只是取证产物、不是判据。G: 盘偶发 open 失败（errno -4094 UNKNOWN，非磁盘空间问题），
// 这里重试 3 次；仍失败只打印 WARN，不让环境 I/O 抖动盖掉判据结果。
const shot = async name => {
  for (let i = 0; i < 3; i++) {
    try { await page.screenshot({ path: OUT + '\\' + name }); return true; }
    catch (e) {
      if (i === 2) { console.log(`WARN  截图写入失败（环境 I/O 抖动，非判据）：${name}  ${String(e.message).slice(0, 120)}`); return false; }
      await page.waitForTimeout(1000);
    }
  }
};
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 400)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
await page.waitForTimeout(2500);

const frames = (n = 3) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);
const setCam = c => page.evaluate(v => {
  const s = window.__app.state;
  Object.assign(s.cam, v); Object.assign(s.cur, v);
}, c);
const settleBase = async () => {
  for (let i = 0; i < 120; i++) {
    const k = await page.evaluate(() => ({ want: window.__app.layers.base.want(), kind: window.__app.layers.base.kind() }));
    if (k.want === k.kind) { await frames(3); return k.kind; }
    await page.waitForTimeout(250);
  }
  return page.evaluate(() => window.__app.layers.base.kind());
};
const baseInfo = () => page.evaluate(() => {
  const b = window.__app.layers.base;
  return { mode: b.mode(), kind: b.kind(), sat: b.sat(), roadOn: window.__app.layers.roads.on(),
           clean: b.clean(), satAsset: b.satAsset() };
});

// 全画面统计：平均亮度 / 平均饱和度
const stats = () => page.evaluate(() => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const W = t.width, H = t.height, d = g.getImageData(0, 0, W, H).data;
  let lum = 0, sat = 0, n = 0;
  for (let i = 0; i < d.length; i += 4) {
    const r = d[i], gg = d[i + 1], b = d[i + 2];
    const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b);
    lum += (0.299 * r + 0.587 * gg + 0.114 * b) / 255;
    sat += mx ? (mx - mn) / mx : 0;
    n++;
  }
  return { lum: +(lum / n).toFixed(4), sat: +(sat / n).toFixed(4), n };
});

// 资产级：直接读内联的干净底图，量最暗像素 / 深色像素 / OSM 栅格公路色像素
const assetStats = () => page.evaluate(async () => {
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = window.__ATLAS_CLEAN; });
  const W = img.width, H = img.height;   // 全分辨率：降采样会把相邻颜色混出新的「公路色」假阳性
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, W, H).data;
  let minLum = 999, dark = 0, roadish = 0, water = 0, n = 0;
  for (let i = 0; i < d.length; i += 4) {
    const r = d[i], gg = d[i + 1], b = d[i + 2];
    const lum = 0.299 * r + 0.587 * gg + 0.114 * b;
    if (lum < minLum) minLum = lum;
    if (lum < 150) dark++;
    if (r > 190 && gg > 110 && gg < 215 && b < 175 && r - b > 45) roadish++;
    if (b - r > 25 && b > 110) water++;
    n++;
  }
  return { w: img.width, h: img.height, minLum: +minLum.toFixed(1), dark, roadish,
           roadFrac: roadish / n, waterFrac: +(water / n).toFixed(4), n };
});

const snapTo = key => page.evaluate(k => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  window[k] = g.getImageData(0, 0, t.width, t.height);
  return { w: t.width, h: t.height };
}, key);
// 两张快照的差异：公路抽样窗口（四级全用）内的大幅改动比例 + 全画面大幅改动比例
const diffSnaps = (ka, kb) => page.evaluate(([ka, kb]) => {
  const A = window[ka], B = window[kb], app = window.__app;
  const W = A.width, H = A.height, da = A.data, db = B.data;
  let wChanged = 0, wTotal = 0, cand = 0;
  for (const cls of ['motorway', 'trunk', 'primary', 'secondary']) {
    for (const [lon, lat] of app.layers.roads.samples(cls)) {
      if (app.maskAtGeo(lon, lat) > 0.5) continue;
      const p = app.projectGeo(lon, lat);
      if (!p.vis || p.x < 30 || p.x > W - 30 || p.y < 90 || p.y > H - 30) continue;
      cand++;
      const x0 = Math.round(p.x) - 14, y0 = Math.round(p.y) - 14;
      for (let y = Math.max(0, y0); y < Math.min(H, y0 + 28); y++) {
        for (let x = Math.max(0, x0); x < Math.min(W, x0 + 28); x++) {
          const i = (y * W + x) * 4;
          const dd = Math.abs(da[i] - db[i]) + Math.abs(da[i + 1] - db[i + 1]) + Math.abs(da[i + 2] - db[i + 2]);
          wTotal++;
          if (dd > 45) wChanged++;
        }
      }
    }
  }
  let big = 0, n = 0;
  for (let i = 0; i < da.length; i += 4) {
    const dd = Math.abs(da[i] - db[i]) + Math.abs(da[i + 1] - db[i + 1]) + Math.abs(da[i + 2] - db[i + 2]);
    n++;
    if (dd > 45) big++;
  }
  return { wChanged, wTotal, cand, wRatio: +(wChanged / Math.max(wTotal, 1)).toFixed(5), bigRatio: +(big / n).toFixed(5) };
}, [ka, kb]);

// 图钉光环有呼吸动画，会给「画面是否不变」的判据带来噪声 ⇒ 量差异时把图钉整体隐藏
const hidePins = on => page.evaluate(v => {
  window.__app.pins.forEach(p => { p.forceHidden = v; });   // tick() 每帧重算可见性，须用 forceHidden 而不是直接改 g.visible
}, on);
const setAllClasses = on => page.evaluate(v => {
  window.__app.layers.roads.meshes().forEach(m => window.__app.layers.roads.setClass(m.cls, v));
}, on);
const settle = async () => { await page.waitForTimeout(400); await frames(5); };

const checks = [];
const add = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail ?? ''}`); };

const CAM_WIDE = { lon: 119.6, lat: 30.9, dist: 620, bearing: -0.42, pitch: 0.95 };
const CAM_NEAR = { lon: 121.25, lat: 31.25, dist: 210, bearing: -0.42, pitch: 0.95 };

/* ---------- 0. 运行环境 ---------- */
await setCam(CAM_WIDE);
await frames(3);
add('页面无 pageError / console.error', errs.length === 0 && cerrs.length === 0, `pageErrors=${errs.length} consoleErrors=${cerrs.length} ${errs[0] || ''}${cerrs[0] || ''}`);

/* ---------- 1. 默认是地图模式 + 干净底图 ---------- */
const b0 = await baseInfo();
add('默认底图模式 = 地图（map），纹理 = clean，uSat = 0，干净底图已内联',
    b0.mode === 'map' && b0.kind === 'clean' && b0.sat === 0 && b0.clean === true, JSON.stringify(b0));
const sMap = await stats();

/* ---------- 2. 资产级：底图里没有文字、没有道路 ---------- */
const asset = await assetStats();
// 期望值随 2026-12-13h 图幅南扩更新：底图高度 5888 → 6656（多 3 行瓦片）。
add('资产：干净底图尺寸 = 5632×6656（与高程 / 范围同网格）', asset.w === 5632 && asset.h === 6656, `${asset.w}×${asset.h}`);
add('资产级：底图不含任何深色像素（文字与道路描边都是深色）', asset.dark === 0 && asset.minLum > 150,
    `最暗像素亮度=${asset.minLum} 深色像素(<150)=${asset.dark} 水体占比=${asset.waterFrac}`);
// 公路色判据用「占比」而不是「= 0」：JPEG 压缩会在绿色地表覆盖边缘留下少量振铃像素
// （编码前内存原图 0 个；JPEG 解码后全分辨率 831 个 = 0.0025%）。
// 同一判据的坏样本：含路栅格 atlas.jpg 3.0368%、旧抹除版 atlas_noroads.jpg 0.0588%，
// 阈值 0.05% 仍能把干净底图与两者分开。
add('资产级：底图不含 OSM 栅格公路色像素（占比 < 0.05%）', asset.roadFrac < 5e-4,
    `公路色像素=${asset.roadish} 占比=${(asset.roadFrac * 100).toFixed(4)}%`);

/* ---------- 3. 真实点击切到卫星模式 ---------- */
await page.click('#baseSeg button[data-mode="sat"]');
const kSat = await settleBase();
const bSat = await baseInfo();
const sSat = await stats();
add('点击「卫星」后 mode=sat / 纹理=sat / uSat=1', bSat.mode === 'sat' && kSat === 'sat' && bSat.sat === 1, JSON.stringify(bSat));
add('卫星模式画面与地图模式明显不同（亮度差 > 0.05）', Math.abs(sSat.lum - sMap.lum) > 0.05,
    `map lum=${sMap.lum} sat=${sSat.lum} | map sat=${sMap.sat} sat=${sSat.sat}`);
await shot('basemap_sat.png');

/* ---------- 4. 卫星模式：开关公路网不再换底图 ----------
   坏样本侧：矢量四类全隐藏 + 公路网开关两种状态 ⇒ 画面应该几乎不变（底图里没有路可关，
   也没有抹除版底图可换）。好样本侧：矢量四类可见时开关 ⇒ 公路抽样窗口大面积改变。 */
await setCam(CAM_NEAR);
await hidePins(true);
await settle();
await setAllClasses(false);
await page.evaluate(() => window.__app.layers.roads.set(true));
const kSatOn = await settleBase();
await snapTo('__snapA');
await page.evaluate(() => window.__app.layers.roads.set(false));
const kSatOff = await settleBase();
await settle();
await snapTo('__snapB');
const dSat = await diffSnaps('__snapA', '__snapB');
add('卫星模式关公路网：底图仍为 sat（不再有抹除版），矢量层隐藏时画面几乎不变（窗口改动 < 2%）',
    kSatOn === 'sat' && kSatOff === 'sat' && dSat.cand > 0 && dSat.wRatio < 0.02,
    `开=${kSatOn} 关=${kSatOff} 窗口差分 ${dSat.wChanged}/${dSat.wTotal} = ${dSat.wRatio} cand=${dSat.cand} | 全画面大幅改动=${dSat.bigRatio}`);
await setAllClasses(true);
await page.evaluate(() => window.__app.layers.roads.set(true));
await settle();
await snapTo('__snapA');
await page.evaluate(() => window.__app.layers.roads.set(false));
await settle();
await snapTo('__snapB');
const dSat2 = await diffSnaps('__snapA', '__snapB');
add('卫星模式开/关公路网（矢量层可见）：公路抽样窗口内画面大面积改变（> 8%，路来自矢量层）',
    dSat2.cand > 0 && dSat2.wRatio > 0.08,
    `窗口差分 ${dSat2.wChanged}/${dSat2.wTotal} = ${dSat2.wRatio} cand=${dSat2.cand}`);
await page.evaluate(() => window.__app.layers.roads.set(true));
await setCam(CAM_WIDE);
await frames(3);
await shot('basemap_sat_roads.png');

/* ---------- 5. 地图模式：底图 = clean，开关公路网只切矢量层 ---------- */
await page.click('#baseSeg button[data-mode="map"]');
const kMap = await settleBase();
add('切回地图模式：底图 = clean（无路无字）', kMap === 'clean', `kind=${kMap}`);

await setCam(CAM_NEAR);
await settle();
await setAllClasses(false);
await page.evaluate(() => window.__app.layers.roads.set(true));
await settle();          // 必须等一帧：否则截到的是「四类还可见」的上一帧，判据会假失败
await snapTo('__snapA');
await page.evaluate(() => window.__app.layers.roads.set(false));
const kMapOff = await settleBase();
await settle();
await snapTo('__snapB');
const dMap = await diffSnaps('__snapA', '__snapB');
add('地图模式关公路网：底图不换（仍为 clean），矢量层隐藏时画面几乎不变（窗口改动 < 2%）',
    kMapOff === 'clean' && dMap.cand > 0 && dMap.wRatio < 0.02,
    `kind=${kMapOff} 窗口差分 ${dMap.wChanged}/${dMap.wTotal} = ${dMap.wRatio} cand=${dMap.cand} | 全画面大幅改动=${dMap.bigRatio}`);

await setAllClasses(true);
await page.evaluate(() => window.__app.layers.roads.set(true));
await settle();
await snapTo('__snapA');
await page.evaluate(() => window.__app.layers.roads.set(false));
await settle();
await snapTo('__snapB');
const dMap2 = await diffSnaps('__snapA', '__snapB');
add('地图模式开/关公路网（矢量层可见）：公路抽样窗口内画面大面积改变（> 8%，路只来自矢量层）',
    dMap2.cand > 0 && dMap2.wRatio > 0.08,
    `窗口差分 ${dMap2.wChanged}/${dMap2.wTotal} = ${dMap2.wRatio} cand=${dMap2.cand}`);
await page.evaluate(() => window.__app.layers.roads.set(true));
await setCam(CAM_WIDE);
await settle();
await shot('basemap_map_clean.png');

/* ---------- 6. 文本图层与底图分离：地名可单独关闭，关掉后底图画面不变 ---------- */
const pOn = await page.evaluate(() => window.__app.layers.places.stats().drawn);
await snapTo('__snapA');
await page.click('#placeSeg button[data-lv="0"]');
await settle();
const pOff = await page.evaluate(() => window.__app.layers.places.stats().drawn);
await snapTo('__snapB');
const dTxt = await diffSnaps('__snapA', '__snapB');
const kTxt = await page.evaluate(() => window.__app.layers.base.kind());
add('地名文本图层默认画出 > 0 条', pOn > 0, `drawn=${pOn}`);
add('「地名」切到「关」：drawn 归零，且 WebGL 画面不变（文本不在图片里）、底图纹理不变',
    pOff === 0 && dTxt.bigRatio < 0.005 && kTxt === 'clean',
    `drawn=${pOff} 全画面大幅改动=${dTxt.bigRatio} kind=${kTxt}`);
await page.click('#placeSeg button[data-lv="2"]');
await settle();
const pBack = await page.evaluate(() => window.__app.layers.places.stats().drawn);
add('「地名」切回「市」后恢复（drawn > 0）', pBack > 0, `drawn=${pBack}`);
await hidePins(false);

/* ---------- 7. 山区景区标签：显示景区名而不是海拔 ---------- */
const pk = await page.evaluate(() => ({
  stats: window.__app.layers.peaks.stats(),
  labels: window.__app.layers.peaks.labels(),
  // 2026-12-18 需求 2：山名 / 海拔标签的图标已从Murray 字符改成内联 SVG（圆角三角形的山形）
  nameIcons: document.querySelectorAll('.lbl.peakname svg.micon').length,
  nameTotal: document.querySelectorAll('.lbl.peakname').length,
  altIcons: document.querySelectorAll('.lbl.peak svg.micon').length,
  altTotal: document.querySelectorAll('.lbl.peak').length
}));
const names = pk.labels.filter(l => l.kind === 'peakname').map(l => l.text);
const alts = pk.labels.filter(l => l.kind === 'peak').map(l => l.text);
add('存在山区景区名标签（带圆角三角形山形图标）且不含海拔数字',
    names.length > 0 && pk.nameIcons > 0 && pk.nameIcons === pk.nameTotal && names.every(t => !/\d+\s*m/.test(t)),
    `mountains=${pk.stats.mountains} named=${pk.stats.named} alt=${pk.stats.alt} 图标=${pk.nameIcons}/${pk.nameTotal} 例：${names.slice(0, 8).join(' / ')}`);
add('海拔标签同样带圆角三角形图标', pk.altIcons === pk.altTotal, `图标=${pk.altIcons}/${pk.altTotal}`);
add('山区景区附近不再出现海拔标签（海拔标签数 < 景区名标签数）', alts.length < names.length, `alt=${alts.length} named=${names.length} 例：${alts.slice(0, 5).join(' / ')}`);
const must = ['黄山', '天目山', '莫干山', '九华山', '齐云山'];
const miss = must.filter(m => !names.some(t => t.includes(m)));
add('主要山区景区都有名字标签', miss.length === 0, `缺：${miss.join(',') || '无'}`);
const shown = await page.evaluate(() => [...document.querySelectorAll('.lbl.peakname')].filter(e => e.style.display !== 'none').length);
add('全景视角下山区景区名标签可见', shown > 0, `可见=${shown}`);
await shot('basemap_peaknames.png');

add('收尾：仍无 pageError / console.error', errs.length === 0 && cerrs.length === 0, `pageErrors=${errs.length} consoleErrors=${cerrs.length}`);

const fails = checks.filter(c => !c.ok);
console.log(`\n${checks.length - fails.length}/${checks.length} PASS`);
fs.writeFileSync(ROOT + '\\build\\verify_basemap.log',
  checks.map(c => `${c.ok ? 'PASS' : 'FAIL'}  ${c.name}  ${c.detail ?? ''}`).join('\n') + `\n\n${checks.length - fails.length}/${checks.length} PASS\n`, 'utf8');
await browser.close();
process.exit(fails.length ? 1 : 0);
