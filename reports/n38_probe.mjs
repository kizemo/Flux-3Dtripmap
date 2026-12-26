// N38 门禁探针（无头 Edge + SwiftShader）
//   背景：N37 下一棒候选① —— 手绘景点图标右下角的**实心干红方印**与名称前的
//         5A 方形徽标并排，观感上是「两块方记」（N37 取证 reports/_n37/n37_badge_crop.png）。
//         N38 把印章改成**朱文圆印**（空心红圈 + 红字）、收小并角标化；
//         同时把 --txt2 / --txt3 的亮度档位拉开一档（--txt2 由 #9fb3c4 → #b6c8d6）。
//   判据：
//     A1 图标贴图里不再有实心干红块（印章区干红占比 ≤ 35%）
//     A2 印章是空心的（圆心半径 6.5 内非干红像素 ≥ 50%）
//     A3 印章已收小（干红外接框 ≤ 24px，按 72px 设计尺寸计）
//     A4 印章不是实心横条（单行连续干红 ≤ 16px）
//   「干红」严格定义 V2：alpha≥120 且 到 DRYRED 的距离²≤1163（DRYRED 与调色板
//   次近色 TERRA 的距离平方）。V1 口径（只看「最近调色板色 == dryred」）会把主景
//   的深棕描边 (111,87,58) 误判成干红 ⇒ A4 把主景地平线当成印章实心横条（已由
//   「关掉印章重画、该行像素原样存在」实验坐实属主景，不属印章）。
//     B1 --txt2 与 --txt3 亮度差 ≥ 0.15（档位拉开）
//     B2 --txt3 对比度 ≥ 4.5:1（不得因本轮改动回退）
//     B3 --txt2 对比度 ≥ 4.5:1
//     C1 每个带图标的标签仍只有 1 徽标 1 图标，且徽标仍在名称之前
//     C2 5A 徽标底色仍透明（继承 N37 B1）
//     D1 页面无 JS 报错
// 用法：node reports/n38_probe.mjs
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const CAND = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports', '_n38');
fs.mkdirSync(OUT, { recursive: true });

let PASS = 0, FAIL = 0;
function chk(id, ok, msg) {
  if (ok) PASS++; else FAIL++;
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitIdle(page, timeout = 90000) {
  await sleep(120);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout }).catch(() => {});
  await sleep(400);
}
/* 面板底色（--panel rgba(13,26,40,.86) 叠在深色地图上的等效实底，N37 实测 6.95:1 同口径） */
const PANEL = { r: 13, g: 26, b: 42 };
function lum(c) {
  const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
}
function ratio(a, b) { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
function parseCss(s) {
  const m = /rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)/.exec(s || '');
  return m ? { r: +m[1], g: +m[2], b: +m[3] } : { r: 0, g: 0, b: 0 };
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console:' + m.text()); });

  await page.goto(CAND + (CAND.indexOf('?') >= 0 ? '&' : '?') + 'cb=' + Date.now(), { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);

  /* 进江苏 → 苏州地市视图 → 手绘模式（N37 取证同路径） */
  await page.evaluate(() => window.__app.applyView('jiangsu', { instant: true }));
  await waitIdle(page); await sleep(900);
  await page.evaluate(() => window.__app.cities.ensure('jiangsu'));
  await page.evaluate(() => window.__app.cities.enter('jiangsu-suzhou', {}));
  await waitIdle(page); await sleep(2200);
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await waitIdle(page); await sleep(1500);

  /* ================= A 段：印章不再是实心方块 ================= */
  const seal = await page.evaluate(async () => {
    const PAL = { dryred: [156, 74, 60], terra: [181, 97, 63], ink: [58, 36, 18], paper: [247, 238, 212],
                  celadon: [124, 154, 134], ochre: [199, 154, 78], slate: [107, 127, 156], sand: [217, 192, 138] };
    const nearest = (r, g, b) => { let best = null, bd = 1e9; for (const k in PAL) { const c = PAL[k]; const d = (r - c[0]) ** 2 + (g - c[1]) ** 2 + (b - c[2]) ** 2; if (d < bd) { bd = d; best = k; } } return best; };
    const imgs = Array.from(document.querySelectorAll('#labels .lbl.hascr img.spoticon'));
    if (!imgs.length) return { n: 0 };
    const out = [];
    for (const el of imgs.slice(0, 6)) {
      const im = new Image();
      try { await new Promise((res, rej) => { im.onload = res; im.onerror = rej; im.src = el.src; }); }
      catch (e) { continue; }
      const k = im.width / 72;                       // 设计尺寸 72px
      const c = document.createElement('canvas');
      c.width = im.width; c.height = im.height;
      const g = c.getContext('2d', { willReadFrequently: true });
      g.drawImage(im, 0, 0);
      const data = g.getImageData(0, 0, c.width, c.height).data;
      const RED_MAX_D2 = 1163;                 // DRYRED 与调色板次近色 TERRA 的距离平方
      const isRed = (x, y) => {
        const i = (y * c.width + x) * 4;
        if (data[i + 3] < 120) return false;
        const r = data[i], g = data[i + 1], b = data[i + 2];
        if ((r - 156) ** 2 + (g - 74) ** 2 + (b - 60) ** 2 > RED_MAX_D2) return false;
        return nearest(r, g, b) === 'dryred';
      };
      const x0 = Math.round(44 * k), y0 = Math.round(44 * k), x1 = Math.round(70 * k), y1 = Math.round(70 * k);
      let boxRed = 0, boxArea = 0, maxRun = 0;
      const xs = [], ys = [];
      for (let y = y0; y < y1; y++) {
        let run = 0;
        for (let x = x0; x < x1; x++) {
          boxArea++;
          if (isRed(x, y)) { boxRed++; run++; xs.push(x / k); ys.push(y / k); } else run = 0;
          if (run > maxRun) maxRun = run;
        }
      }
      let holeTot = 0, holeRed = 0;
      const cx = 57.0 * k, cy = 56.5 * k, hr = 6.5 * k;
      for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) {
        if ((x - cx) ** 2 + (y - cy) ** 2 <= hr * hr) { holeTot++; if (isRed(x, y)) holeRed++; }
      }
      out.push({
        fill: boxArea ? boxRed / boxArea : 0,
        holeFree: holeTot ? (holeTot - holeRed) / holeTot : 0,
        maxRun: maxRun / k,
        totalRed: (() => { let n = 0; for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) if (isRed(x, y)) n++; return n; })(),
        span: xs.length ? (Math.max.apply(null, xs) - Math.min.apply(null, xs) + 1) : 0,
        spanH: ys.length ? (Math.max.apply(null, ys) - Math.min.apply(ys) + 1) : 0
      });
    }
    return { n: imgs.length, out };
  });

  if (!seal.n || !seal.out.length) {
    chk('A1 图标贴图里不再有实心干红块', false, '页面上没有带图标的标签，无法取样');
  } else {
    const worstFill = Math.max.apply(null, seal.out.map(s => s.fill));
    chk('A1 图标贴图里不再有实心干红块（印章区不透明干红占比 ≤ 35%）', worstFill <= 0.35,
      'n=' + seal.n + ' worstFill=' + worstFill.toFixed(3) + ' fills=' + seal.out.map(s => s.fill.toFixed(3)).join(','));
    const worstHole = Math.min.apply(null, seal.out.map(s => s.holeFree));
    chk('A2 印章是空心的（圆心 6.5 内非干红 ≥ 50%）', worstHole >= 0.50,
      'worstHoleFree=' + worstHole.toFixed(3));
    const worstSpan = Math.max.apply(null, seal.out.map(s => Math.max(s.span, s.spanH)));
    chk('A3 印章已收小（干红外接框 ≤ 24px）', worstSpan <= 24,
      'worstSpan=' + worstSpan.toFixed(1) + ' spans=' + seal.out.map(s => Math.max(s.span, s.spanH).toFixed(1)).join(','));
    const worstRun = Math.max.apply(null, seal.out.map(s => s.maxRun));
    chk('A4 印章不是实心横条（单行连续干红 ≤ 16px）', worstRun <= 16,
      'worstRun=' + worstRun.toFixed(1) + ' runs=' + seal.out.map(s => s.maxRun.toFixed(1)).join(','));
  }

  /* ================= B 段：文字档位 ================= */
  const txt = await page.evaluate(() => {
    const cs = getComputedStyle(document.documentElement);
    return { txt: cs.getPropertyValue('--txt').trim(), txt2: cs.getPropertyValue('--txt2').trim(), txt3: cs.getPropertyValue('--txt3').trim() };
  });
  const hex2rgb = h => { let s = h.replace('#', ''); if (s.length === 3) s = s.split('').map(c => c + c).join(''); const n = parseInt(s, 16); return { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255 }; };
  const c2 = hex2rgb(txt.txt2), c3 = hex2rgb(txt.txt3);
  const gap = lum(c2) - lum(c3);
  chk('B1 --txt2 与 --txt3 亮度差 ≥ 0.15（档位拉开一档）', gap >= 0.15,
    'txt2=' + txt.txt2 + ' txt3=' + txt.txt3 + ' gap=' + gap.toFixed(3));
  const cr3 = ratio(c3, PANEL);
  chk('B2 --txt3 对比度 ≥ 4.5:1（不得回退）', cr3 >= 4.5, 'cr=' + cr3.toFixed(2) + ' txt3=' + txt.txt3);
  const cr2 = ratio(c2, PANEL);
  chk('B3 --txt2 对比度 ≥ 4.5:1', cr2 >= 4.5, 'cr=' + cr2.toFixed(2) + ' txt2=' + txt.txt2);

  /* ================= C 段：标签结构（继承 N36/N37） ================= */
  const dom = await page.evaluate(() => {
    const R = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
    const labels = [];
    document.querySelectorAll('#labels .lbl.hascr').forEach(el => {
      const img = el.querySelector('img.spoticon'), lv = el.querySelector('.lv'), nm = el.querySelector('.nm');
      if (!img || !lv || !nm) return;
      const cs = getComputedStyle(lv);
      labels.push({
        name: (nm.textContent || '').trim(), lvText: (lv.textContent || '').trim(),
        lvN: el.querySelectorAll('.lv').length, icN: el.querySelectorAll('img.spoticon').length,
        lvBg: cs.backgroundColor, lvColor: cs.color, lvBorder: cs.borderTopColor,
        iconFirst: el.firstElementChild === img,
        lvBeforeName: (lv.compareDocumentPosition(nm) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0,
        iconRect: R(img), lvRect: R(lv), nmRect: R(nm), elRect: R(el),
        vis: getComputedStyle(el).display !== 'none'
      });
    });
    return labels;
  });
  const multi = dom.filter(d => d.lvN !== 1 || d.icN !== 1);
  chk('C1 每个带图标的标签仍只有 1 徽标 1 图标', multi.length === 0,
    'labels=' + dom.length + ' bad=' + multi.length);
  const orderBad = dom.filter(d => !d.iconFirst || !d.lvBeforeName);
  chk('C1b 图标仍是首子元素且徽标仍在名称之前', orderBad.length === 0, 'bad=' + orderBad.length);
  const bgBad = dom.filter(d => d.lvBg !== 'rgba(0, 0, 0, 0)');
  chk('C2 5A 徽标底色仍透明（不是实心方块）', bgBad.length === 0,
    'bad=' + bgBad.length + ' ' + JSON.stringify(bgBad.slice(0, 2).map(d => d.lvBg)));

  /* 原始诉求「重复出现的 5A 标志」的结构性回归守卫：#labels 里每个 5A 文字都必须
     是某个徽标自己的文字，不得有游离的第二处 5A */
  const fiveA = await page.evaluate(() => {
    let texts = 0, badges = 0;
    document.querySelectorAll('#labels *').forEach(e => {
      if (e.children.length) return;
      if (/^5A$/i.test((e.textContent || '').trim())) texts++;
    });
    document.querySelectorAll('#labels .lbl .lv').forEach(e => {
      if (/^5A$/i.test((e.textContent || '').trim())) badges++;
    });
    return { texts, badges };
  });
  chk('C3 #labels 里没有游离的 5A 文字（每个 5A 都只出现在徽标里）', fiveA.texts === fiveA.badges,
    'texts=' + fiveA.texts + ' badges=' + fiveA.badges);

  /* ================= D1：无 JS 报错 ================= */
  chk('D1 页面无 JS 报错', errs.length === 0, errs.slice(0, 3).join(' | ') || 'none');

  /* 特写截图（人工肉眼复核用） */
  const target = dom.find(d => /^5A$/i.test(d.lvText) && d.vis) || dom[0];
  if (target) {
    const b = target.elRect;
    const clip = {
      x: Math.max(0, Math.round(b.l - 70)), y: Math.max(0, Math.round(b.t - 34)),
      width: Math.min(1600, Math.round(b.w + 140)), height: Math.min(950, Math.round(b.h + 68))
    };
    await page.screenshot({ path: path.join(OUT, 'n38_label_crop.png'), clip, timeout: 120000 });
    await page.screenshot({ path: path.join(OUT, 'n38_city_sketch.png'), timeout: 120000 });
    console.log('CROP | ' + JSON.stringify(clip) + ' | ' + target.name + ' | ' + target.lvText);
  }

  console.log('TOTAL=' + (PASS + FAIL) + ' PASS=' + PASS + ' FAIL=' + FAIL);
  fs.writeFileSync(path.join(OUT, 'n38_probe.json'),
    JSON.stringify({ total: PASS + FAIL, pass: PASS, fail: FAIL, seal, txt, dom, errs }, null, 2));
  await browser.close();
  process.exit(FAIL === 0 ? 0 : 1);
})().catch(e => { console.log('FATAL | ' + (e && e.stack ? e.stack : String(e))); process.exit(2); });
