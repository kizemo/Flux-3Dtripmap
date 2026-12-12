// 底图双模式（地图 / 卫星）+ 无公路底图 + 山区景区名标签 的专项验收
// 判据原则：每条断言有好/坏两侧样本，不依赖人工看图。运行：node build\verify_basemap.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const OUT = ROOT + '\\build\\verify';
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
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
// 等底图纹理切换完成（applyBaseTexture 是异步的）
const settleBase = async () => {
  for (let i = 0; i < 120; i++) {
    const k = await page.evaluate(() => ({ want: window.__app.layers.base.want(), kind: window.__app.layers.base.kind() }));
    if (k.want === k.kind) { await frames(3); return k.kind; }
    await page.waitForTimeout(250);
  }
  return page.evaluate(() => window.__app.layers.base.kind());
};
const baseInfo = () => page.evaluate(() => ({
  mode: window.__app.layers.base.mode(),
  kind: window.__app.layers.base.kind(),
  sat: window.__app.layers.base.sat(),
  roadOn: window.__app.layers.roads.on()
}));

// 全画面统计：平均亮度 / 平均饱和度 / 「栅格公路色」像素数
const stats = () => page.evaluate(() => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const W = t.width, H = t.height, d = g.getImageData(0, 0, W, H).data;
  let lum = 0, sat = 0, n = 0, roadish = 0;
  for (let i = 0; i < d.length; i += 4) {
    const r = d[i], gg = d[i + 1], b = d[i + 2];
    const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b);
    lum += (0.299 * r + 0.587 * gg + 0.114 * b) / 255;
    sat += mx ? (mx - mn) / mx : 0;
    n++;
    // OSM 栅格公路色：粉红 / 橙 / 浅黄描边与填充（与矢量图层配色 #ff4b3e 等不同）
    if (r > 185 && gg > 95 && gg < 215 && b < 190 && r - b > 38) roadish++;
  }
  return { lum: +(lum / n).toFixed(4), sat: +(sat / n).toFixed(4), roadish, n };
});

// 只在公路抽样点窗口里数「栅格公路色」像素
const roadWin = cls => page.evaluate(cls => {
  const a = window.__app, c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  const W = t.width, H = t.height, d = g.getImageData(0, 0, W, H).data;
  let hit = 0, cand = 0;
  for (const [lon, lat] of a.layers.roads.samples(cls)) {
    if (a.maskAtGeo(lon, lat) > 0.5) continue;
    const s = a.projectGeo(lon, lat);
    if (!s.vis || s.x < 30 || s.x > W - 30 || s.y < 90 || s.y > H - 30) continue;
    cand++;
    const x0 = Math.round(s.x) - 14, y0 = Math.round(s.y) - 14;
    for (let y = Math.max(0, y0); y < Math.min(H, y0 + 28); y++) {
      for (let x = Math.max(0, x0); x < Math.min(W, x0 + 28); x++) {
        const i = (y * W + x) * 4, r = d[i], gg = d[i + 1], b = d[i + 2];
        if (r > 185 && gg > 95 && gg < 215 && b < 190 && r - b > 38) hit++;
      }
    }
  }
  return { hit, cand };
}, cls);

const checks = [];
const add = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail ?? ''}`); };

/* ---------- 0. 运行环境 ---------- */
await setCam({ lon: 119.6, lat: 30.9, dist: 620, bearing: -0.42, pitch: 0.95 });
await frames(3);
add('页面无 pageError / console.error', errs.length === 0 && cerrs.length === 0, `pageErrors=${errs.length} consoleErrors=${cerrs.length} ${errs[0] || ''}${cerrs[0] || ''}`);

/* ---------- 1. 默认是地图模式 ---------- */
const b0 = await baseInfo();
add('默认底图模式 = 地图（map），纹理 = map', b0.mode === 'map' && b0.kind === 'map' && b0.sat === 0, JSON.stringify(b0));
const sMap = await stats();

/* ---------- 2. 真实点击切到卫星模式 ---------- */
await page.click('#baseSeg button[data-mode="sat"]');
const kSat = await settleBase();
const bSat = await baseInfo();
const sSat = await stats();
add('点击「卫星」后 mode=sat / 纹理=sat / uSat=1', bSat.mode === 'sat' && kSat === 'sat' && bSat.sat === 1, JSON.stringify(bSat));
add('卫星模式画面与地图模式明显不同（亮度差 > 0.05）', Math.abs(sSat.lum - sMap.lum) > 0.05,
    `map lum=${sMap.lum} sat=${sSat.lum} | map sat=${sMap.sat} sat=${sSat.sat}`);
await page.screenshot({ path: OUT + '\\basemap_sat.png' });

/* ---------- 3. 卫星模式关掉公路网 ----------
   卫星影像本身就拍到了真实道路，所以这里不能判「公路色像素 = 0」（那是影像内容，不是图层）。
   判据改为：矢量公路图层确实关掉、底图没有被换走，且关掉后公路色像素不高于开着时。 */
const satOn = await roadWin('motorway');
await page.evaluate(() => window.__app.layers.roads.set(false));
await frames(3);
const satOff = await roadWin('motorway');
const kSatOff = await baseInfo();
add('卫星模式关公路网：矢量层已关、底图仍为 sat，且公路色像素不增加',
    satOff.cand > 0 && kSatOff.kind === 'sat' && kSatOff.roadOn === false && satOff.hit <= satOn.hit,
    `on=${satOn.hit} off=${satOff.hit} cand=${satOff.cand} ${JSON.stringify(kSatOff)}`);
await page.screenshot({ path: OUT + '\\basemap_sat_noroads.png' });

/* ---------- 4. 切回地图模式：公路网仍关 ⇒ 自动换无公路底图 ---------- */
await page.click('#baseSeg button[data-mode="map"]');
const kNo = await settleBase();
add('地图模式 + 公路网关闭 ⇒ 底图自动换成 noroads', kNo === 'noroads', `kind=${kNo}`);

/* ---------- 5. 判据核心：只留栅格公路时，开/关公路网的对比 ----------
   先把矢量 motorway 隐藏（此时画面上只有栅格底图里的高速），再分别量「公路网开（=map 底图）」与
   「公路网关（=noroads 底图）」。矢量层两次都不参与，差异只可能来自底图。

   注意：画布像素经过了晕渲 + 分层设色，暖色受光坡面也会落进「公路色」判据，所以这里不拿
   着色后的绝对像素数当唯一判据；无路与否的权威判据是构建期对图集本身的测量
   （build/measure_noroads.py，strict 口径残存 1.9%）。运行时判据是：
   ① 底图确实换成 noroads；② 同一批公路抽样窗口内，两次渲染出现大面积差异（底图真的换了内容）。 */
const snap = () => page.evaluate(() => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight;
  const g = t.getContext('2d'); g.drawImage(c, 0, 0);
  window.__snap = g.getImageData(0, 0, t.width, t.height);
  return { w: t.width, h: t.height };
});
const winDiff = () => page.evaluate(() => {
  const a = window.__app, s = window.__snap;
  const W = s.width, H = s.height, d = s.data;
  let changed = 0, total = 0, cand = 0;
  for (const [lon, lat] of a.layers.roads.samples('motorway')) {
    if (a.maskAtGeo(lon, lat) > 0.5) continue;
    const p = a.projectGeo(lon, lat);
    if (!p.vis || p.x < 30 || p.x > W - 30 || p.y < 90 || p.y > H - 30) continue;
    cand++;
    const x0 = Math.round(p.x) - 14, y0 = Math.round(p.y) - 14;
    for (let y = Math.max(0, y0); y < Math.min(H, y0 + 28); y++) {
      for (let x = Math.max(0, x0); x < Math.min(W, x0 + 28); x++) {
        const i = (y * W + x) * 4;
        const dd = Math.abs(d[i] - window.__snapOn.data[i]) + Math.abs(d[i + 1] - window.__snapOn.data[i + 1]) + Math.abs(d[i + 2] - window.__snapOn.data[i + 2]);
        total++;
        if (dd > 45) changed++;
      }
    }
  }
  return { changed, total, cand, ratio: +(changed / Math.max(total, 1)).toFixed(4) };
});
await page.evaluate(() => { window.__app.layers.roads.set(true); window.__app.layers.roads.setClass('motorway', false); });
const kOn = await settleBase();
const rasterOn = await roadWin('motorway');
const sOn = await stats();
await page.evaluate(() => { window.__snapOn = (() => { const c = document.getElementById('gl'); const t = document.createElement('canvas'); t.width = c.clientWidth; t.height = c.clientHeight; const g = t.getContext('2d'); g.drawImage(c, 0, 0); return g.getImageData(0, 0, t.width, t.height); })(); });
await page.evaluate(() => window.__app.layers.roads.set(false));
const kOff = await settleBase();
const rasterOff = await roadWin('motorway');
await snap();
const wd = await winDiff();
add('公路网开：底图 = map（含栅格公路）', kOn === 'map', `kind=${kOn}`);
add('公路网关：底图 = noroads，且公路抽样窗口内画面确实大面积改变（> 8%）',
    kOff === 'noroads' && wd.cand > 0 && wd.ratio > 0.08,
    `窗口差分 ${wd.changed}/${wd.total} = ${wd.ratio} cand=${wd.cand} | 宽口径公路色 on=${rasterOn.hit} off=${rasterOff.hit} | 全画面 on=${sOn.roadish} off=${(await stats()).roadish}`);
await page.screenshot({ path: OUT + '\\basemap_map_noroads.png' });

/* ---------- 6. 恢复默认 ---------- */
await page.evaluate(() => { window.__app.layers.roads.set(true); window.__app.layers.roads.setClass('motorway', true); });
const kBack = await settleBase();
add('恢复：公路网开 + 地图模式 ⇒ 底图回到 map', kBack === 'map', `kind=${kBack}`);

/* ---------- 7. 山区景区标签：显示景区名而不是海拔 ---------- */
const pk = await page.evaluate(() => ({
  stats: window.__app.layers.peaks.stats(),
  labels: window.__app.layers.peaks.labels()
}));
const names = pk.labels.filter(l => l.kind === 'peakname').map(l => l.text);
const alts = pk.labels.filter(l => l.kind === 'peak').map(l => l.text);
add('存在山区景区名标签（⛰ 开头）且不含海拔数字', names.length > 0 && names.every(t => t.startsWith('⛰') && !/\d+\s*m/.test(t)),
    `mountains=${pk.stats.mountains} named=${pk.stats.named} alt=${pk.stats.alt} 例：${names.slice(0, 8).join(' / ')}`);
add('山区景区附近不再出现海拔标签（海拔标签数 < 景区名标签数）', alts.length < names.length, `alt=${alts.length} named=${names.length} 例：${alts.slice(0, 5).join(' / ')}`);
const must = ['黄山', '天目山', '莫干山', '九华山', '齐云山'];
const miss = must.filter(m => !names.some(t => t.includes(m)));
add('主要山区景区都有名字标签', miss.length === 0, `缺：${miss.join(',') || '无'}`);
const shown = await page.evaluate(() => [...document.querySelectorAll('.lbl.peakname')].filter(e => e.style.display !== 'none').length);
add('全景视角下山区景区名标签可见', shown > 0, `可见=${shown}`);
await page.screenshot({ path: OUT + '\\basemap_peaknames.png' });

add('收尾：仍无 pageError / console.error', errs.length === 0 && cerrs.length === 0, `pageErrors=${errs.length} consoleErrors=${cerrs.length}`);

const fails = checks.filter(c => !c.ok);
console.log(`\n${checks.length - fails.length}/${checks.length} PASS`);
fs.writeFileSync(ROOT + '\\build\\verify_basemap.log',
  checks.map(c => `${c.ok ? 'PASS' : 'FAIL'}  ${c.name}  ${c.detail ?? ''}`).join('\n') + `\n\n${checks.length - fails.length}/${checks.length} PASS\n`, 'utf8');
await browser.close();
process.exit(fails.length ? 1 : 0);
