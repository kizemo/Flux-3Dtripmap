// 探针：r90 需求验收（2026-12-18）
//   需求 1  水系标签（湖 / 河）名称前加一个**代表水系的水滴图标**
//   需求 2  山标签图标改成**圆角三角形**的山形（原来是 ⛰ 字符）
//   需求 3  去掉地图左侧、安庆市范围内那块被遮罩后残留的**飞地**
//            （铜陵市在安庆潜山县境内的行政飞地，≈8.8 km²，lon 116.922..116.977 / lat 30.629..30.657）
//
// 运行：node build\_probe_r90.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const DIR = 'G:\\SH_tripmap\\build\\logs\\gates_r90';
const OUT = DIR + '\\_probe_r90.log';

let checks = 0, fails = 0;
const lines = [];
const add = (name, ok, detail) => {
  checks++;
  if (!ok) fails++;
  const line = (ok ? 'PASS  ' : 'FAIL  ') + name + (detail !== undefined ? '  ' + JSON.stringify(detail) : '');
  lines.push(line);
  console.log(line);
};

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
fs.mkdirSync(DIR, { recursive: true });
await page.goto(PAGE, { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
await page.waitForFunction(() => {
  const l = document.getElementById('loading');
  return !!l && l.classList.contains('hide');
}, null, { timeout: 180000 }).catch(() => console.log('WARN  加载遮罩未隐藏'));
await page.evaluate(() => {
  window.__probeFrames = 0;
  const step = () => { window.__probeFrames++; requestAnimationFrame(step); };
  requestAnimationFrame(step);
});
// n 必须作为参数传进页面，不能在页面谓词里闭包引用 Node 侧变量（否则页面抛 ReferenceError）
const frames = async n => {
  const t = await page.evaluate(() => window.__probeFrames);
  await page.waitForFunction(([t0, k]) => window.__probeFrames >= t0 + k, [t, n], { timeout: 120000 }).catch(() => {});
};
await frames(10);
await page.waitForTimeout(1200);

// ---------------------------------------------------------------- 需求 1：水系标签图标
const water = await page.evaluate(() => {
  const host = document.getElementById('labels');
  const all = host ? Array.from(host.querySelectorAll('.lbl.watername')) : [];
  const withIcon = all.filter(e => !!e.querySelector('svg.wicon')).length;
  const vis = all.filter(e => e.style.display !== 'none' && e.offsetWidth > 0);
  const visIconOk = vis.filter(e => {
    const s = e.querySelector('svg.wicon');
    return s && s.getBoundingClientRect().width > 0 && s.getBoundingClientRect().height > 0;
  }).length;
  const st = window.__app.layers.waterLabels.stats();
  // 图标不得污染名称文本：textContent 仍等于水系名本身（名字从 app 自己的 stats 取，避免依赖全局变量名）
  const names = (st.names || []).map(r => r[3]);
  const badText = vis.filter(e => {
    const t = (e.textContent || '').trim();
    return !names.includes(t);
  }).map(e => e.textContent);
  return { domAll: all.length, withIcon, vis: vis.length, visIconOk,
           badText: badText.slice(0, 5), badTextCount: badText.length,
           lake: all.filter(e => e.classList.contains('lake')).length,
           river: all.filter(e => e.classList.contains('river')).length,
           statsDrawn: st.drawn, statsTotal: st.total };
});
add('需求1 水系标签全部带水滴图标（svg.wicon）', water.domAll > 0 && water.withIcon === water.domAll,
    { domAll: water.domAll, withIcon: water.withIcon });
add('需求1 已显示的水系标签图标有实际尺寸', water.vis > 0 && water.visIconOk === water.vis,
    { vis: water.vis, visIconOk: water.visIconOk });
add('需求1 图标不影响名称文本（textContent 仍是水系名）', water.badTextCount === 0,
    { badTextCount: water.badTextCount, badText: water.badText });
add('需求1 水系标签总数与数据一致（DOM 元素数 = 数据总数）',
    water.domAll === water.statsTotal && water.statsDrawn > 0 && water.statsTotal === water.lake + water.river,
    { domAll: water.domAll, statsTotal: water.statsTotal, statsDrawn: water.statsDrawn, lake: water.lake, river: water.river });

// ---------------------------------------------------------------- 需求 2：山标签圆角三角形图标
const peak = await page.evaluate(() => {
  const host = document.getElementById('labels');
  const names = host ? Array.from(host.querySelectorAll('.lbl.peakname')) : [];
  const alts = host ? Array.from(host.querySelectorAll('.lbl.peak')) : [];
  const iconOf = e => e.querySelector('svg.micon');
  // 「圆角三角形」的判据：三角 path 带 stroke-linejoin="round"（三个角被磨圆）
  const roundJoin = e => {
    const s = iconOf(e);
    if (!s) return false;
    const p = s.querySelector('path');
    return !!(p && /round/.test(p.getAttribute('stroke-linejoin') || ''));
  };
  const withIcon = names.filter(e => !!iconOf(e)).length;
  const withRound = names.filter(roundJoin).length;
  const altWithIcon = alts.filter(e => !!iconOf(e)).length;
  const texts = names.map(e => (e.textContent || '').trim());
  return {
    nameTotal: names.length, withIcon, withRound,
    altTotal: alts.length, altWithIcon,
    stillMountainChar: texts.filter(t => t.indexOf('⛰') >= 0).length,
    withElevNumber: texts.filter(t => /\d+\s*m/.test(t)).length,
    samples: texts.slice(0, 6),
    iconBox: names.length ? (() => { const r = iconOf(names[0]).getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })() : null
  };
});
add('需求2 山名标签全部带山形图标（svg.micon）', peak.nameTotal > 0 && peak.withIcon === peak.nameTotal,
    { nameTotal: peak.nameTotal, withIcon: peak.withIcon });
add('需求2 山形图标是圆角三角形（stroke-linejoin=round）', peak.withRound === peak.nameTotal && peak.withRound > 0,
    { withRound: peak.withRound, nameTotal: peak.nameTotal });
add('需求2 海拔标签同样带圆角三角形图标', peak.altWithIcon === peak.altTotal, { altWithIcon: peak.altWithIcon, altTotal: peak.altTotal });
add('需求2 标签文本不再含 ⛰ 字符，也不含海拔数字', peak.stillMountainChar === 0 && peak.withElevNumber === 0,
    { stillMountainChar: peak.stillMountainChar, withElevNumber: peak.withElevNumber, samples: peak.samples });

// ---------------------------------------------------------------- 需求 3：安庆一带的飞地
// 判据：飞地 bbox（lon 116.922..116.977 / lat 30.6285..30.6571）内的点必须**全部**在 5h 圈外；
//       旁边仍在圈内的主体（铜陵市主体 / 池州市）必须仍是圈内 ⇒ 说明没有把真范围误伤。
const geo = await page.evaluate(() => {
  const m = window.__app.maskAtGeo;
  const grid = (lon0, lon1, lat0, lat1, n) => {
    const out = [];
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      const lon = lon0 + (lon1 - lon0) * (i + 0.5) / n;
      const lat = lat0 + (lat1 - lat0) * (j + 0.5) / n;
      out.push({ lon, lat, v: m(lon, lat) });
    }
    return out;
  };
  const enclave = grid(116.925, 116.974, 30.630, 30.656, 8);
  const tongling = grid(117.40, 117.70, 30.85, 31.05, 5);   // 铜陵市主体（圈内）
  const chizhou = grid(117.34, 117.58, 30.49, 30.61, 4);    // 池州市（圈内，16 个已核对的陆地点）
  // 注：原参考网格最西一列 (117.24, 30.54) 恰好落在池州/安庆的行政边界上（属安庆潜山县，本来就在范围外），
  //     会被误判成「误伤池州市」；已换成严格位于池州市陆地内的 16 个点（mask.png 逐一核对过）。
  const ratio = window.__app.region.outsideRatio;
  return {
    enclaveTotal: enclave.length,
    enclaveInside: enclave.filter(p => p.v <= 0.5).length,
    enclaveSample: enclave.slice(0, 4),
    tonglingInside: tongling.filter(p => p.v <= 0.5).length,
    tonglingTotal: tongling.length,
    chizhouInside: chizhou.filter(p => p.v <= 0.5).length,
    chizhouTotal: chizhou.length,
    outsideRatio: ratio
  };
});
add('需求3 安庆飞地范围已全部被遮罩（圈内点 = 0）', geo.enclaveInside === 0,
    { enclaveTotal: geo.enclaveTotal, enclaveInside: geo.enclaveInside, sample: geo.enclaveSample });
add('需求3 铜陵市主体仍在圈内（未误伤）', geo.tonglingInside === geo.tonglingTotal,
    { inside: geo.tonglingInside, total: geo.tonglingTotal });
add('需求3 池州市仍在圈内（未误伤）', geo.chizhouInside === geo.chizhouTotal,
    { inside: geo.chizhouInside, total: geo.chizhouTotal });
add('需求3 遮罩范围比例基本不变（0.5685 ± 0.002）', Math.abs(geo.outsideRatio - 0.5685) < 0.002,
    { outsideRatio: geo.outsideRatio });

// ---------------------------------------------------------------- 截图取证
const setCam = (lon, lat, dist) => page.evaluate(([lo, la, d]) => {
  const s = window.__app.state;
  s.cam.lon = lo; s.cam.lat = la; s.cam.dist = d;
  s.cur.lon = lo; s.cur.lat = la; s.cur.dist = d;
}, [lon, lat, dist]);

await setCam(116.95, 30.64, 150);
await frames(20);
await page.waitForTimeout(1500);
await page.screenshot({ path: DIR + '\\r90_anqing_exclave.png' });

await setCam(119.6, 30.6, 190);
await frames(20);
await page.waitForTimeout(1500);
await page.screenshot({ path: DIR + '\\r90_labels_icons.png' });

add('页面无 JS 异常', errs.length === 0, { errs: errs.slice(0, 5) });

const summary = `\n== r90 需求验收：${checks} 条判据，${fails} 条失败 ==\n`;
lines.push(summary.trim());
fs.writeFileSync(OUT, lines.join('\n') + '\n', 'utf8');
console.log(summary);
await browser.close();
process.exit(fails ? 1 : 0);
