// 2026-12-13h 验收探针：
//  A. 范围外遮罩与画布背景同色（无边界）—— 遮罩区片元 alpha=0，合成后颜色 = 页面背景渐变的解析值
//  B. 南界按 5 小时范围收边 —— 范围不再被图幅底边水平切断；丽水 / 台州南缘在范围内；南界有明显起伏；
//     默认全景视角下南缘在视口内
// 运行：node G:/SH_tripmap/build/_probe_mask_south.mjs
//
// 口径说明（首版 3 项假失败已定性并修正）：
//  - A3 只取「不被 UI 面板覆盖」的屏幕位置：左侧栏（宽 326 px，半透明面板）与顶栏（高 56 px 渐变）
//    会盖在画布上，合成色自然不等于 #app 背景渐变 —— 那是 UI，不是遮罩边界。
//  - B1 取样点改为从实测南界剖面推出（该经度上范围内最南纬度 + 0.03°），不再凭猜测写死经纬度。
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
fs.mkdirSync('G:\\SH_tripmap\\build\\probe', { recursive: true });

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
await page.waitForTimeout(3000);
// #loading 遮罩（整屏 rgb(10,22,34)）必须完全淡出，否则会整体压暗合成色 → A3 假失败
const loading = await page.evaluate(async () => {
  const l = document.getElementById('loading');
  if (!l) return { present: false };
  const t0 = performance.now();
  while (performance.now() - t0 < 30000) {
    const cs = getComputedStyle(l);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) {
      return { present: true, ok: true, ms: Math.round(performance.now() - t0), cls: l.className };
    }
    await new Promise(r => setTimeout(r, 200));
  }
  const cs = getComputedStyle(l);
  return { present: true, ok: false, opacity: cs.opacity, display: cs.display, cls: l.className };
});
console.log('loading overlay:', JSON.stringify(loading));
await page.evaluate(() => { window.__app.state.active = -1; });      // 关掉图钉脉冲，画面静止
// 2026-12-15：景点从 76 涨到 611 后，图钉与标签会盖住 A2/A4 的固定取样点（uiFree 过滤后一个点都不剩）。
// 本探针只判遮罩 / 地形 / 南界，取样前把图钉（forceHidden）与标签（!important display:none）整体隐藏。
await page.evaluate(() => {
  window.__app.pins.forEach(p => { p.forceHidden = true; });
  const st = document.createElement('style');
  st.textContent = '#labels .lbl{display:none !important}';
  document.head.appendChild(st);
});
await page.waitForTimeout(1200);

// ---------- 页面内取样 ----------
const S = await page.evaluate(async () => {
  const A = window.__app, E = window.__ELEV;
  const lon0 = E.lon_left, lon1 = E.lon_right, latB = E.lat_bot, latT = E.lat_top;
  const W = window.innerWidth, H = window.innerHeight;
  // 2026-12-15（判据口径修正）：需求3 让「圈外海域」按「到 5 小时范围边界的距离」淡出
  // （浅蓝溶进遮罩深蓝），于是圈外**海域**片元不再 alpha=0 —— 这是设计意图，不是遮罩泄漏。
  // 与 verify_iso 的「圈外透明」判据同口径：A1 / A3 只约束**陆地**样本；
  // 海域样本照常取数并写进 info（可审计、可追溯）。
  const atlasImg = await new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = window.__ATLAS; });
  const AW = 1024, AH = 1024;
  const ac = document.createElement('canvas'); ac.width = AW; ac.height = AH;
  const ag = ac.getContext('2d', { willReadFrequently: true });
  ag.drawImage(atlasImg, 0, 0, AW, AH);
  const ad = ag.getImageData(0, 0, AW, AH).data;
  const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
  const U0 = (lon0 + 180) / 360, U1 = (lon1 + 180) / 360;
  const V0 = 0.5 - mercY(latT) / (2 * Math.PI), V1 = 0.5 - mercY(latB) / (2 * Math.PI);
  const isSea = (lon, lat) => {
    const u = ((lon + 180) / 360 - U0) / (U1 - U0);
    const v = (0.5 - mercY(lat) / (2 * Math.PI) - V0) / (V1 - V0);
    const ix = Math.round(u * AW), iy = Math.round(v * AH);
    if (ix < 0 || iy < 0 || ix >= AW || iy >= AH) return false;
    const i = (iy * AW + ix) * 4, r = ad[i], g2 = ad[i + 1], b = ad[i + 2];
    return b > r + 8 && b > g2 + 2 && b > 90;
  };
  const gl = document.getElementById('gl');
  const c2 = document.createElement('canvas'); c2.width = gl.width; c2.height = gl.height;
  const g2 = c2.getContext('2d', { willReadFrequently: true });
  g2.drawImage(gl, 0, 0);
  const k = gl.width / gl.clientWidth;
  const px = (x, y) => { const d = g2.getImageData(Math.round(x * k), Math.round(y * k), 1, 1).data; return [d[0], d[1], d[2], d[3]]; };
  // 「不被 UI 覆盖」= 该点不在任何 UI 面板的矩形内（外扩 24px 以排除 box-shadow / backdrop-filter 外溢），
  // 且 DOM 栈里只有画布与根容器。
  // 口径修正（第二/三轮）：
  //  - 第二轮：首版只排除了侧栏(x<340)/顶栏(y<70)，漏了默认展开的 #legend 图例面板
  //    （x 340–620, y 74–884，实测盖住 (473,447)/(599,800)）。
  //  - 第三轮：#tourbar（x 572–1028, y 886–934）带 box-shadow + backdrop-filter:blur，
  //    阴影外溢到其边框上方，实测把 (976,885)/(964,883) 压暗 4 级 —— 仍属 UI，不是遮罩边界。
  const uiRects = [];
  for (const e of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(e);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    if (cs.position !== 'fixed' && cs.position !== 'absolute') continue;
    if (e.tagName === 'CANVAS') continue;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    if (r.width >= W && r.height >= H) continue;          // 整屏遮罩（#loading）单独判定
    uiRects.push([r.left - 24, r.top - 24, r.right + 24, r.bottom + 24]);
  }
  // 2026-12-19 r93：标签层是 pointer-events:none ⇒ elementsFromPoint 根本看不见它，
  //   于是「取样点其实压在标签上」以前查不出来：合成像素取到的是标签的深色底（≈ 页面背景），
  //   A4「地形确实画出来了」就误判为 FAIL（实测 r93 默认视图下 (119.92,28.45)→屏幕(841,800)
  //   落在「丽水市」标签上：796-798 行是白字笔画、800 行是标签底色 (14,26,34)）。
  //   现在临时把 pointer-events:none 的元素置为 auto，再按「真的画了东西」判断遮挡。
  const painted = (x, y) => {
    const prev = [];
    for (const e of document.querySelectorAll('body *')) {
      if (getComputedStyle(e).pointerEvents === 'none') { prev.push(e); e.style.pointerEvents = 'auto'; }
    }
    let hit = null;
    try {
      for (const e of document.elementsFromPoint(x, y)) {
        if (e.tagName === 'CANVAS' || e === document.body || e === document.documentElement || e.id === 'app') continue;
        const cs = getComputedStyle(e);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        const m = /rgba?\(([^)]+)\)/.exec(cs.backgroundColor || '');
        let alpha = 0;
        if (m) { const p = m[1].split(','); alpha = p.length > 3 ? parseFloat(p[3]) : 1; }
        const name = e.tagName + (e.id ? '#' + e.id : '') +
          (typeof e.className === 'string' && e.className ? '.' + e.className.trim().replace(/\s+/g, '.') : '');
        if (alpha > 0.05) { hit = name; break; }                       // 有实心/半透明底 ⇒ 真的遮挡
        if (e.childElementCount === 0 && (e.textContent || '').trim()) { hit = name + '(text)'; break; }
      }
    } finally {
      for (const e of prev) e.style.pointerEvents = '';
    }
    return hit;
  };
  const free = (x, y) => {
    if (x < 2 || y < 2 || x > W - 2 || y > H - 2) return false;
    for (const [l, t, r, b] of uiRects) if (x >= l && x <= r && y >= t && y <= b) return false;
    return !painted(x, y);
  };

  const sample = (lon, lat) => {
    const m = A.maskAtGeo(lon, lat), s = A.projectGeo(lon, lat);
    return { lon, lat, mask: +m.toFixed(3), x: Math.round(s.x), y: Math.round(s.y), vis: s.vis,
             inView: s.x >= 2 && s.y >= 2 && s.x <= W - 2 && s.y <= H - 2,
             sea: isSea(lon, lat),
             uiFree: free(s.x, s.y), gl: px(s.x, s.y) };
  };
  const southLatAt = lon => {
    for (let lat = latB + 0.01; lat <= 31.0; lat += 0.01) if (A.maskAtGeo(lon, lat) < 0.5) return +lat.toFixed(3);
    return null;
  };
  const out = {
    extent: { lon0, lon1, latB, latT },
    region: A.region,
    view: { dist: A.state.cam.dist, pitch: A.state.cam.pitch, lat: A.state.cam.lat, lon: A.state.cam.lon },
    masked: [[118.0, 27.50], [122.5, 28.00], [123.0, 34.50], [121.0, 27.45], [116.6, 30.00], [122.9, 31.00],
             [116.0, 32.00], [116.2, 33.00], [123.2, 30.00], [123.3, 29.00], [116.0, 28.00], [120.9, 27.45], [122.0, 27.50]]
      .map(([a, b]) => sample(a, b)),
    // 2026-12-19 r93：A4 改用 GL 缓冲读像素（DOM 标签是 pointer-events:none，
    //   会把「合成截图」像素染成标签底色 ⇒ 地形明明画出来了也被判成「与背景无差别」）。
    //   GL 缓冲里没有 DOM 标签 ⇒ 不受标签污染；补 3 个区内陆地城市点，样本从 3 个增到 6 个。
    inside: [[121.47, 31.23], [119.92, 28.45], [121.30, 28.60],
             [118.78, 32.06], [120.15, 30.27], [120.62, 31.30]].map(([a, b]) => sample(a, b)),
  };
  // 南界剖面：每个经度上「范围内」的最南纬度
  const prof = [];
  for (let lon = 118.4; lon <= 122.21; lon += 0.1) prof.push({ lon: +lon.toFixed(2), southLat: southLatAt(lon) });
  out.southProfile = prof;
  const ss = prof.filter(p => p.southLat !== null).map(p => p.southLat);
  out.southSpread = ss.length ? { min: Math.min(...ss), max: Math.max(...ss), n: ss.length } : null;
  // B1：丽水（119.2）/ 台州（121.3）——取该经度实测南界以北 0.03°
  out.southPts = [[119.2, '丽水'], [121.3, '台州']].map(([lon, name]) => {
    const s = southLatAt(lon);
    return Object.assign({ name, southLat: s }, sample(lon, s === null ? latB + 0.05 : +(s + 0.03).toFixed(3)));
  });
  // 底边一行：范围内像素数（应为 0 —— 范围不再被底边水平切断）
  let bottomIn = 0, bottomN = 0;
  for (let lon = lon0 + 0.02; lon <= lon1 - 0.02; lon += 0.02) { bottomN++; if (A.maskAtGeo(lon, latB + 0.004) < 0.5) bottomIn++; }
  out.bottomRow = { samples: bottomN, inRange: bottomIn };
  // 全景下范围最南点在视口内
  let tip = null;
  for (let lon = 118.6; lon <= 121.6; lon += 0.05) {
    const s = southLatAt(lon);
    if (s !== null && (!tip || s < tip.lat)) tip = { lon: +lon.toFixed(2), lat: s };
  }
  out.tip = tip ? Object.assign({ name: '范围最南点' }, sample(tip.lon, tip.lat)) : null;
  return out;
});

// ---------- 合成截图 + 背景渐变解析值 ----------
const shot = await page.screenshot({ type: 'png' });
const helper = await browser.newPage();
await helper.setContent('<canvas id=c></canvas>');
await helper.evaluate(async (b64) => {
  const im = new Image();
  await new Promise((res, rej) => { im.onload = res; im.onerror = rej; im.src = 'data:image/png;base64,' + b64; });
  const c = document.getElementById('c'); c.width = im.width; c.height = im.height;
  const g = c.getContext('2d'); g.drawImage(im, 0, 0);
  window.__d = g.getImageData(0, 0, c.width, c.height).data; window.__W = c.width; window.__H = c.height;
}, shot.toString('base64'));

const all = [...S.masked, ...S.inside];
const cand = all.filter(p => p.inView && p.uiFree);
const compPts = await helper.evaluate((pts) => {
  const d = window.__d, W = window.__W, H = window.__H;
  // #app 背景：radial-gradient(120% 90% at 50% 8%, #1d4a6b 0%, #123047 38%, #0a1622 78%)
  const stops = [[0, [0x1d, 0x4a, 0x6b]], [0.38, [0x12, 0x30, 0x47]], [0.78, [0x0a, 0x16, 0x22]]];
  const bgAt = (x, y) => {
    const cx = 0.5 * W, cy = 0.08 * H, rx = 1.2 * W, ry = 0.9 * H;
    const t = Math.hypot((x - cx) / rx, (y - cy) / ry);
    let i = 0;
    while (i < stops.length - 1 && t > stops[i + 1][0]) i++;
    if (i >= stops.length - 1) return stops[stops.length - 1][1];
    const [t0, c0] = stops[i], [t1, c1] = stops[i + 1];
    const f = Math.min(1, Math.max(0, (t - t0) / (t1 - t0)));
    return [0, 1, 2].map(k => Math.round(c0[k] + (c1[k] - c0[k]) * f));
  };
  return pts.map(p => {
    const i = (Math.round(p.y) * W + Math.round(p.x)) * 4;
    const c = [d[i], d[i + 1], d[i + 2]], b = bgAt(p.x, p.y);
    return { lon: p.lon, lat: p.lat, x: p.x, y: p.y, mask: p.mask, sea: !!p.sea, comp: c, bg: b,
             diff: Math.max(Math.abs(c[0] - b[0]), Math.abs(c[1] - b[1]), Math.abs(c[2] - b[2])) };
  });
}, cand.map(p => ({ lon: p.lon, lat: p.lat, x: p.x, y: p.y, mask: p.mask, sea: p.sea })));

// A4 的样本：直接读 GL 缓冲（不含 DOM 标签），再与页面背景渐变比色差
const vp = page.viewportSize();
const bgAt = (x, y) => {
  const W = vp.width, H = vp.height;
  const cx = 0.5 * W, cy = 0.08 * H, rx = 1.2 * W, ry = 0.9 * H;
  const stops = [[0, [0x1d, 0x4a, 0x6b]], [0.38, [0x12, 0x30, 0x47]], [0.78, [0x0a, 0x16, 0x22]]];
  const t = Math.hypot((x - cx) / rx, (y - cy) / ry);
  let i = 0;
  while (i < stops.length - 1 && t > stops[i + 1][0]) i++;
  if (i >= stops.length - 1) return stops[stops.length - 1][1];
  const [t0, c0] = stops[i], [t1, c1] = stops[i + 1];
  const f = Math.min(1, Math.max(0, (t - t0) / (t1 - t0)));
  return [0, 1, 2].map(k => Math.round(c0[k] + (c1[k] - c0[k]) * f));
};
const insideGl = S.inside.filter(p => p.inView && !p.sea && p.mask < 0.05).map(p => {
  const bg = bgAt(p.x, p.y);
  const comp = p.gl.slice(0, 3);
  return { lon: p.lon, lat: p.lat, x: p.x, y: p.y, comp, bg,
           diff: Math.max(Math.abs(comp[0] - bg[0]), Math.abs(comp[1] - bg[1]), Math.abs(comp[2] - bg[2])) };
});

// ---------- 判据 ----------
const checks = [];
const add = (name, ok, info) => checks.push({ name, ok: !!ok, info });

const maskedInView = S.masked.filter(p => p.inView);
const maskedLand = maskedInView.filter(p => !p.sea);
const maskedSea = maskedInView.filter(p => p.sea);
add('A1 范围外陆地片元 alpha=0（透出画布背景）；海域按需求3 有意淡出，豁免',
  maskedLand.length > 0 && maskedLand.every(p => p.mask > 0.5 && p.gl[3] === 0),
  maskedLand.map(p => `${p.lon},${p.lat} mask=${p.mask} rgba=${p.gl.join('/')}`).join(' | ') +
  ' || 海域(豁免): ' + (maskedSea.map(p => `${p.lon},${p.lat} rgba=${p.gl.join('/')}`).join(' | ') || '无'));
const insideInView = S.inside.filter(p => p.inView);
add('A2 范围内片元不透明（alpha=255）',
  insideInView.length > 0 && insideInView.every(p => p.mask < 0.5 && p.gl[3] === 255),
  insideInView.map(p => `${p.lon},${p.lat} mask=${p.mask} rgba=${p.gl.join('/')}`).join(' | '));
const maskedComp = compPts.filter(p => p.mask > 0.5);
const maskedCompLand = maskedComp.filter(p => !p.sea);
const maskedCompSea = maskedComp.filter(p => p.sea);
add('A3 遮罩区陆地合成颜色 = 画布背景渐变（逐像素差 ≤ 3，仅取不被 UI 覆盖处）；海域豁免',
  maskedCompLand.every(p => p.diff <= 3),
  `陆地样本 n=${maskedCompLand.length} ` + maskedCompLand.map(p => `${p.lon},${p.lat}@${p.x},${p.y} comp=${p.comp.join('/')} bg=${p.bg.join('/')} diff=${p.diff}`).join(' | ') +
  ' || 海域(豁免): ' + (maskedCompSea.map(p => `${p.lon},${p.lat}@${p.x},${p.y} diff=${p.diff}`).join(' | ') || '无') +
  (maskedCompLand.length ? '' : '（本视口内遮罩样本全是海域，无陆地样本可判 ⇒ 真空通过；透明性由 A1 保证）'));
// 2026-12-19 r93：A4 改用 GL 缓冲读像素 —— DOM 标签层是 pointer-events:none，
//   会把「合成截图」的像素染成标签底色（实测 (119.92,28.45) 压在「丽水市」标签上），
//   地形明明画出来了也被判成「与背景无差别」⇒ 假红。
//   判据阈值不变：与页面背景（app.css 径向渐变）的逐通道最大差 ≥ 20。
add('A4 范围内颜色与背景明显不同（地形确实画出来了；读 GL 缓冲，避开 DOM 标签污染）',
    insideGl.length > 0 && insideGl.every(p => p.diff >= 20),
    insideGl.map(p => `${p.lon},${p.lat}@${p.x},${p.y} comp=${p.comp.join('/')} bg=${p.bg.join('/')} diff=${p.diff}`).join(' | '));
add('B1 丽水 / 台州南缘在 5 小时范围内（实测南界以北 0.03°）',
  S.southPts.every(p => p.southLat !== null && p.mask < 0.5),
  S.southPts.map(p => `${p.name} 南界 ${p.southLat} → 取样 ${p.lat} mask=${p.mask}`).join(' | '));
add('B2 图幅底边一行范围内像素 = 0（范围不被底边水平切断）',
  S.bottomRow.inRange === 0, `samples=${S.bottomRow.samples} inRange=${S.bottomRow.inRange}`);
add('B3 南界不是水平线（最南纬度极差 ≥ 0.5°）',
  S.southSpread && (S.southSpread.max - S.southSpread.min) >= 0.5,
  S.southSpread ? `min=${S.southSpread.min} max=${S.southSpread.max} n=${S.southSpread.n}` : 'no data');
add('B4 默认全景视角下范围最南点在视口内',
  S.tip && S.tip.inView, S.tip ? `${S.tip.lon},${S.tip.lat} → x=${S.tip.x} y=${S.tip.y} dist=${S.view.dist}` : 'no tip');

const fails = checks.filter(c => !c.ok).length;
const lines = [];
lines.push('=== _probe_mask_south ===');
lines.push(`extent lon ${S.extent.lon0}..${S.extent.lon1}  lat ${S.extent.latB}..${S.extent.latT}`);
lines.push(`default view dist=${S.view.dist} pitch=${S.view.pitch} lat=${S.view.lat} lon=${S.view.lon}`);
lines.push(`region outsideRatio=${S.region.outsideRatio} holeFilled=${S.region.holeFilled} units=${S.region.units}`);
lines.push('south profile: ' + S.southProfile.map(p => `${p.lon}:${p.southLat}`).join(' '));
for (const c of checks) lines.push(`${c.ok ? 'PASS' : 'FAIL'}: ${c.name} :: ${c.info}`);
lines.push(`CHECKS=${checks.length} FAILS=${fails} errs=${JSON.stringify(errs)} cerrs=${JSON.stringify(cerrs)}`);
const txt = lines.join('\n');
fs.writeFileSync('G:\\SH_tripmap\\build\\_probe_mask_south.log', txt + '\n');
console.log(txt);
await browser.close();
process.exit(fails ? 1 : 0);
