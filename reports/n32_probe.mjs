// N32 门禁探针（无头 Edge + SwiftShader）：区域遮罩 / 手绘山纹理 / 浅蓝水系
//
//   A 区域遮罩
//     A1 运行中切省视图：可见图钉 / 图钉标签 / 等高线·山峰标签 / DOM 图标层 全部落在目标省内（越界数 = 0）
//     A2 运行中切地市视图：#spotIcons 里显示的图钉全部属于该地市（越界数 = 0），且「视野内他市 5A 站点 > 0」证明非空断言
//     A3 URL 深链首次加载某省：外省图钉 / 标签数为 0（N32 修的是首屏 applyFilters 未调用）
//   B 手绘山纹理：山区块「墨色像素占比」手绘 vs 普通地图，手绘显著更多（另存对照截图 + 差值图）
//   C 浅蓝水系：手绘模式下水体采样像素 b≥g≥r（浅蓝）、亮度显著高于旧青绿 rgb(0.15,0.36,0.37)
//
// 用法：node reports/n32_probe.mjs                     → 默认本地 file:// 产物
//      TARGET_URL=https://xxx/  node reports/n32_probe.mjs → 切线上
// 阈值可用环境变量覆盖（见 TH），默认值见 TH 的注释与 n32_probe.json 里的 thresholds 字段。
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
const BASE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const FILE = BASE + (BASE.indexOf('?') >= 0 ? '&' : '?') + 'cb=' + Date.now();
const OUT = path.join(ROOT, 'reports', '_n32');
const JSON_OUT = path.join(ROOT, 'reports', 'n32_probe.json');

// ---- 判据阈值（首轮实测校准后写入 n32_probe.json 的 thresholds 字段） ----
const TH = {
  inkDark: +(process.env.T_INK_DARK || 6),      // 像素比局部背景暗多少（0..255）才算「墨」
  inkRatio: +(process.env.T_INK_RATIO || 0.018), // 色相比局部背景「更少绿/蓝」多少（g/r、b/r 下降量之和）才算墨
  inkFracMin: +(process.env.T_INK_FRAC || 0.015),// 山区块手绘墨色占比下限（绝对）
  inkFracMul: +(process.env.T_INK_MUL || 2.5),   // 手绘 / 地图 墨色占比倍数下限
  inkTop: +(process.env.T_INK_TOP || 10),       // 细暗线 top-hat 对比阈值（luma，0..255）
  radTop: +(process.env.T_INK_RAD || 3),        // top-hat 膨胀半径（像素）
  topFracMin: +(process.env.T_TOP_FRAC || 0.02),// 山区块「细暗线」占比下限
  topMul: +(process.env.T_TOP_MUL || 2),        // 手绘 / 地图 细暗线占比倍数下限
  waterLuma: +(process.env.T_WATER_LUMA || 165), // 手绘水体亮度下限（0..255，旧青绿渲染值约 144）
  waterBRMin: +(process.env.T_WATER_BR || 10),  // 手绘水体 b−r 下限（旧青绿约 6）
  waterGBMin: +(process.env.T_WATER_GB_MIN || 15),  // 手绘水体 b−g 下限（N31 手绘青绿实测基线仅 +13.1）
  oldTealLuma: +(process.env.T_OLD_TEAL_LUMA || 93.5), // N31 手绘青绿水体实测渲染亮度基线（不靠派生公式）
  mtnHMin: +(process.env.T_MTN_HMIN || 800),   // 山区选点海拔下限（m）：低于此值不算「山」
  hachureTopDelta: +(process.env.T_HACHURE_DELTA || 0.01), // 关闭排线后山区块「细暗线」占比的下降幅度下限
  hachurePlainMul: +(process.env.T_HACHURE_PLAIN_MUL || 2), // 山区排线增量 / 平原对照块增量 的倍数下限
  hachureDiffMin: +(process.env.T_HACHURE_DIFF_MIN || 0.02), // 同机位开/关排线：像素变化占比下限（山区块）
  waterBGap: +(process.env.T_WATER_BG || 8),     // 手绘水体 b-g 下限（旧青绿 b-g ≈ 1.5）
  waterMinFrac: +(process.env.T_WATER_FRAC || 0.25), // 采样窗内「水色像素」占比下限
  diffInk: +(process.env.T_DIFF_INK || 12),    // 同机位差分的「墨色」阈值（三通道平均差，0..255）
  diffMul: +(process.env.T_DIFF_MUL || 1.5),   // 山区 / 平原 差分墨色占比倍数下限
  diffDelta: +(process.env.T_DIFF_DELTA || 0.005), // 山区 / 平原 差分墨色占比绝对差下限
  tileBand: [4, 9],                           // 排线周期带（由着色器 ph=dot(sc,perpS)*0.17 ⇒ 周期 1/0.17≈5.9px 推出）
  waterDist: +(process.env.T_WATER_DIST || 120) // 水体采样时的相机距离（km）：保证湖面在屏上占足够像素
};

const results = [];
function check(name, cond, extra) {
  const ok = !!cond;
  results.push({ name, ok, extra: extra === undefined ? '' : String(extra) });
  console.log((ok ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
// 结果容器 + 致命错误兜底（崩溃也落盘，保留已跑出的 PASS/FAIL）
const out = { meta: { target: FILE, edge: EDGE, startedAt: new Date().toISOString(), thresholds: TH }, a: {}, b: {}, c: {}, consoleErrors: [] };
function finishFatal(kind, e) {
  const msg = (e && e.stack) ? String(e.stack).split('\n').slice(0, 8).join(' | ') : String(e);
  out.fatal = { kind, msg };
  out.pass = results.filter(r => r.ok).length;
  out.total = results.length;
  out.results = results;
  try { fs.writeFileSync(JSON_OUT, JSON.stringify(out, null, 2)); } catch (e2) { void e2; }
  console.log('FATAL | ' + kind + ' | ' + msg);
  process.exit(1);
}
process.on('unhandledRejection', (e) => finishFatal('unhandledRejection', e));
process.on('uncaughtException', (e) => finishFatal('uncaughtException', e));
async function waitIdle(page, timeout = 30000) {
  await sleep(120);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout });
  await sleep(300);
}
// 等 n 个真实渲染帧（SwiftShader 单帧可能 >400ms，固定 sleep 会在标签重排前取样）
async function frames(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0;
    const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}
const luma = (r, g, b) => 0.299 * r + 0.587 * g + 0.114 * b;
// 单点异常降级：返回 fallback 而不是让整轮探针 FATAL
const safe = async (fn, fb) => {
  try { return await fn(); } catch (e) {
    console.log('WARN | ' + (e && e.message ? e.message : String(e)));
    return fb;
  }
};

/* ---------------- 页面内：只留 WebGL 地形层的截图（屏蔽 DOM 标签层与 2D 画布） ---------------- */
async function terrainShot(page, file) {
  await page.evaluate(() => {
    window.__n32Hidden = [];
    const gl = window.__app.renderer.domElement;
    document.querySelectorAll('canvas').forEach(c => {
      if (c !== gl && c.style.display !== 'none') { window.__n32Hidden.push([c, c.style.display]); c.style.display = 'none'; }
    });
    ['labels', 'spotIcons', 'southSeaInset'].forEach(id => {
      const e = document.getElementById(id);
      if (e && e.style.display !== 'none') { window.__n32Hidden.push([e, e.style.display]); e.style.display = 'none'; }
    });
  });
  await frames(page, 3);
  const buf = await page.screenshot(file ? { path: file } : {});
  await page.evaluate(() => {
    (window.__n32Hidden || []).forEach(([e, d]) => { e.style.display = d; });
    window.__n32Hidden = null;
  });
  return buf;
}

/* ---------------- 页面内：块内像素统计（墨色检测 / 水色检测） ---------------- */
async function analyzePatch(page, buf, rect, opt) {
  const b64 = buf.toString('base64');
  return page.evaluate(async (a) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + a.b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    if (!a.rect) return null;
    const xi = Math.round(a.rect.x), yi = Math.round(a.rect.y);
    const wi = Math.round(a.rect.w), hi = Math.round(a.rect.h);
    if (!isFinite(xi) || !isFinite(yi) || !isFinite(wi) || !isFinite(hi)) return null;
    const x0 = Math.min(Math.max(0, xi), img.width - 2);
    const y0 = Math.min(Math.max(0, yi), img.height - 2);
    const w = Math.max(1, Math.min(img.width - x0, wi));
    const h = Math.max(1, Math.min(img.height - y0, hi));
    const d = g.getImageData(x0, y0, w, h).data;
    const n = w * h;
    const R = new Float32Array(n), G = new Float32Array(n), B = new Float32Array(n), L = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const r = d[i * 4], gg = d[i * 4 + 1], b = d[i * 4 + 2];
      R[i] = r; G[i] = gg; B[i] = b; L[i] = 0.299 * r + 0.587 * gg + 0.114 * b;
    }
    // 盒式模糊（半径 rad）→ 局部背景（去掉纸面大尺度明暗，保留 1~2px 的墨线）
    const rad = a.rad;
    const inv = 1 / (2 * rad + 1);
    const blur = (src) => {
      const tmp = new Float32Array(n), dst = new Float32Array(n);
      for (let y = 0; y < h; y++) {
        let acc = 0;
        for (let x = -rad; x <= rad; x++) acc += src[y * w + Math.min(w - 1, Math.max(0, x))];
        for (let x = 0; x < w; x++) {
          tmp[y * w + x] = acc * inv;
          acc -= src[y * w + Math.min(w - 1, Math.max(0, x - rad))];
          acc += src[y * w + Math.min(w - 1, Math.max(0, x + rad + 1))];
        }
      }
      for (let x = 0; x < w; x++) {
        let acc = 0;
        for (let y = -rad; y <= rad; y++) acc += tmp[Math.min(h - 1, Math.max(0, y)) * w + x];
        for (let y = 0; y < h; y++) {
          dst[y * w + x] = acc * inv;
          acc -= tmp[Math.min(h - 1, Math.max(0, y - rad)) * w + x];
          acc += tmp[Math.min(h - 1, Math.max(0, y + rad + 1)) * w + x];
        }
      }
      return dst;
    };
    const bR = blur(R), bG = blur(G), bB = blur(B), bL = blur(L);
    const lum = (r, g, b) => 0.299 * r + 0.587 * g + 0.114 * b;
    let ink = 0, sumR = 0, sumG = 0, sumB = 0, rsSum = 0, rsMax = -9;
    let meanR = 0, meanG = 0, meanB = 0;
    for (let i = 0; i < n; i++) {
      meanR += R[i]; meanG += G[i]; meanB += B[i];
      const Rr = R[i] < 8 ? 8 : R[i];
      const bgR = bR[i] < 8 ? 8 : bR[i];
      // 色相位移：墨色混色会让 g/r、b/r 同时下降（乘性压暗不会改变色相）
      const rs = (bG[i] / bgR - G[i] / Rr) + (bB[i] / bgR - B[i] / Rr);
      rsSum += rs; if (rs > rsMax) rsMax = rs;
      const dk = bL[i] - L[i];
      if (dk > a.dark && rs > a.ratio) { ink++; sumR += R[i]; sumG += G[i]; sumB += B[i]; }
    }
    // 方向无关的「细暗线 top-hat」：bgL = (2r+1)^2 窗口 luma 最大值（膨胀），
    // 膨胀保留细线对比、压掉大尺度明暗 ⇒ 亚像素宽的排线也能被检出（盒式模糊会把它抹平）
    const R2 = Math.max(1, a.radTop | 0);
    const dil = (src, r) => {
      const tmp = new Float32Array(n), dst = new Float32Array(n);
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        let m = -1e9;
        for (let k = -r; k <= r; k++) { const xx = Math.min(w - 1, Math.max(0, x + k)); const v = src[y * w + xx]; if (v > m) m = v; }
        tmp[y * w + x] = m;
      }
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        let m = -1e9;
        for (let k = -r; k <= r; k++) { const yy = Math.min(h - 1, Math.max(0, y + k)); const v = tmp[yy * w + x]; if (v > m) m = v; }
        dst[y * w + x] = m;
      }
      return dst;
    };
    const dL = dil(L, R2);
    let top = 0, topSum = 0, topMax = 0;
    for (let i = 0; i < n; i++) {
      const t = dL[i] - L[i];
      if (t > topMax) topMax = t;
      if (t > a.top) { top++; topSum += t; }
    }
    // 行向自相关（lag 2..12）：周期性排线的诊断信号
    const acf = [];
    for (let lag = 2; lag <= 12; lag++) {
      let s = 0, c = 0;
      for (let y = 0; y < h; y++) {
        let m = 0; for (let x = 0; x < w; x++) m += L[y * w + x]; m /= w;
        for (let x = 0; x + lag < w; x++) { s += (L[y * w + x] - m) * (L[y * w + x + lag] - m); c++; }
      }
      acf.push(+(s / Math.max(1, c)).toFixed(2));
    }
    return {
      x: x0, y: y0, w, h, n,
      inkFrac: +(ink / n).toFixed(5),
      inkRGB: ink ? [sumR / ink, sumG / ink, sumB / ink].map(v => +v.toFixed(1)) : null,
      meanRGB: [meanR / n, meanG / n, meanB / n].map(v => +v.toFixed(1)),
      meanLuma: +(lum(meanR / n, meanG / n, meanB / n)).toFixed(1),
      rsMean: +(rsSum / n).toFixed(5), rsMax: +rsMax.toFixed(5),
      topFrac: +(top / n).toFixed(5), topMean: top ? +(topSum / top).toFixed(2) : null, topMax: +topMax.toFixed(1),
      acf
    };
  }, { b64, rect, dark: opt.dark, ratio: opt.ratio, rad: opt.rad, top: opt.top, radTop: opt.radTop });
}

/* ---------------- 相机状态（用于「同机位」校验） ---------------- */
async function camState(page) {
  return page.evaluate(() => {
    const a = window.__app, s = a.state;
    const r = (v) => (typeof v === 'number' && isFinite(v)) ? Math.round(v * 1000) / 1000 : 'na';
    const key = ['lon', 'lat', 'dist', 'pitch', 'bearing'].map(k => k + '=' + r(s.cam[k])).join(',');
    const cur = s.cur ? { lon: r(s.cur.lon), lat: r(s.cur.lat), dist: r(s.cur.dist), pitch: r(s.cur.pitch), bearing: r(s.cur.bearing) } : null;
    return { key, cur, tweening: !!a.camTweening() };
  });
}

/* ---------------- 页面内：同机位差分（手绘 - 普通地图）+ 方向周期性 ---------------- */
async function analyzeDiff(page, bufS, bufM, rect, opt) {
  const b64S = bufS.toString('base64'), b64M = bufM.toString('base64');
  return page.evaluate(async (a) => {
    const load = async (b64) => {
      const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
      const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
      const g = c.getContext('2d'); g.drawImage(im, 0, 0);
      return { w: im.width, h: im.height, d: g.getImageData(0, 0, im.width, im.height).data };
    };
    const S = await load(a.b64S), M = await load(a.b64M);
    const x0 = Math.max(0, Math.round(a.rect.x)), y0 = Math.max(0, Math.round(a.rect.y));
    const w = Math.max(1, Math.min(S.w - x0, Math.round(a.rect.w)));
    const h = Math.max(1, Math.min(S.h - y0, Math.round(a.rect.h)));
    const n = w * h;
    const D = new Float32Array(n);       // 变暗量 = max(0, 普通地图luma - 手绘luma)
    let ink = 0, sumAbs = 0, darker = 0, sumSk = 0, sumMp = 0;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = ((y0 + y) * S.w + (x0 + x)) * 4;
      const sr = S.d[i], sg = S.d[i + 1], sb = S.d[i + 2];
      const mr = M.d[i], mg = M.d[i + 1], mb = M.d[i + 2];
      const sl = 0.299 * sr + 0.587 * sg + 0.114 * sb;
      const ml = 0.299 * mr + 0.587 * mg + 0.114 * mb;
      const ad = (Math.abs(sr - mr) + Math.abs(sg - mg) + Math.abs(sb - mb)) / 3;
      D[y * w + x] = Math.max(0, ml - sl);
      sumAbs += ad; sumSk += sl; sumMp += ml;
      if (ml > sl) darker++;
      if (ad > a.t && ml > sl) ink++;          // 「墨色」像素：差值超阈值且方向为变暗
    }
    // 方向周期性：32x32 瓦片内对「变暗量」做去低频，再算多方向归一化自相关，取主周期
    const TS = 32, DIRS = 24;
    const blurTile = (src) => {          // 3 半径盒式模糊（去低频、留 4~9px 尺度）
      const tmp = new Float32Array(TS * TS), dst = new Float32Array(TS * TS), r = 3;
      for (let y = 0; y < TS; y++) for (let x = 0; x < TS; x++) {
        let s = 0, c = 0;
        for (let k = -r; k <= r; k++) { const xx = Math.min(TS - 1, Math.max(0, x + k)); s += src[y * TS + xx]; c++; }
        tmp[y * TS + x] = s / c;
      }
      for (let y = 0; y < TS; y++) for (let x = 0; x < TS; x++) {
        let s = 0, c = 0;
        for (let k = -r; k <= r; k++) { const yy = Math.min(TS - 1, Math.max(0, y + k)); s += tmp[yy * TS + x]; c++; }
        dst[y * TS + x] = s / c;
      }
      return dst;
    };
    const tiles = [];
    for (let ty = 0; ty + TS <= h; ty += TS) for (let tx = 0; tx + TS <= w; tx += TS) {
      const raw = new Float32Array(TS * TS);
      for (let y = 0; y < TS; y++) for (let x = 0; x < TS; x++) raw[y * TS + x] = D[(ty + y) * w + (tx + x)];
      const bg = blurTile(raw);
      const V = new Float32Array(TS * TS);
      for (let i = 0; i < TS * TS; i++) V[i] = raw[i] - bg[i];
      let c0 = 0; for (let i = 0; i < TS * TS; i++) c0 += V[i] * V[i];
      c0 /= TS * TS;
      if (c0 < 1e-4) continue;                   // 瓦片内几乎没有变化 ⇒ 不参与
      const prof = [];
      for (let d = 1; d <= 14; d++) {
        let best = -9;
        for (let k = 0; k < DIRS; k++) {
          const th = 2 * Math.PI * k / DIRS;
          const dx = Math.round(Math.cos(th) * d), dy = Math.round(Math.sin(th) * d);
          let s = 0, c = 0;
          const xa = Math.max(0, -dx), xb = Math.min(TS, TS - dx);
          const ya = Math.max(0, -dy), yb = Math.min(TS, TS - dy);
          for (let y = ya; y < yb; y++) for (let x = xa; x < xb; x++) { s += V[y * TS + x] * V[(y + dy) * TS + (x + dx)]; c++; }
          const v = c ? (s / c) / c0 : 0;
          if (v > best) best = v;
        }
        prof.push(best);
      }
      let bi = 0; for (let i = 1; i < prof.length; i++) if (prof[i] > prof[bi]) bi = i;
      tiles.push({ d: bi + 1, v: prof[bi], ctl: Math.max(prof[10], prof[11], prof[12]) });
    }
    const med = (arr) => { if (!arr.length) return null; const s2 = arr.slice().sort((x, y) => x - y); return s2[Math.floor(s2.length / 2)]; };
    const band = a.band;
    const inBand = tiles.filter(t => t.d >= band[0] && t.d <= band[1]).length;
    return {
      rect: { x: x0, y: y0, w, h }, n,
      inkDiffFrac: +(ink / n).toFixed(5),
      darkerFrac: +(darker / n).toFixed(5),
      meanAbsDiff: +(sumAbs / n).toFixed(2),
      meanSketchLuma: +(sumSk / n).toFixed(1), meanMapLuma: +(sumMp / n).toFixed(1),
      tiles: tiles.length, tilesInBand: inBand,
      tilesInBandFrac: tiles.length ? +(inBand / tiles.length).toFixed(3) : null,
      tileMedD: med(tiles.map(t => t.d)), tileMedV: med(tiles.map(t => t.v)), tileMedCtl: med(tiles.map(t => t.ctl)),
      tileDs: tiles.map(t => t.d).slice(0, 24)
    };
  }, { b64S, b64M, rect, t: opt.t, band: opt.band });
}

/* ---------------- 页面内：裁剪放大（人工复核排线用） ---------------- */
async function cropZoom(page, buf, rect, scale, file) {
  const b64 = buf.toString('base64');
  const url = await page.evaluate(async (a) => {
    const im = new Image(); im.src = 'data:image/png;base64,' + a.b64; await im.decode();
    const c = document.createElement('canvas');
    c.width = Math.round(a.rect.w * a.scale); c.height = Math.round(a.rect.h * a.scale);
    const g = c.getContext('2d');
    g.imageSmoothingEnabled = false;
    g.drawImage(im, a.rect.x, a.rect.y, a.rect.w, a.rect.h, 0, 0, c.width, c.height);
    return c.toDataURL('image/png');
  }, { b64, rect, scale });
  if (file) fs.writeFileSync(file, Buffer.from(url.split(',')[1], 'base64'));
  return url;
}

/* ---------------- 页面内：水体采样（找「蓝调」像素并统计） ---------------- */
async function sampleWater(page, buf, cx, cy, rad) {
  const b64 = buf.toString('base64');
  return page.evaluate(async (a) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + a.b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    const x0 = Math.max(0, Math.round(a.cx - a.rad)), y0 = Math.max(0, Math.round(a.cy - a.rad));
    const w = Math.max(1, Math.min(img.width - x0, Math.round(a.rad * 2)));
    const h = Math.max(1, Math.min(img.height - y0, Math.round(a.rad * 2)));
    const d = g.getImageData(x0, y0, w, h).data;
    const n = w * h;
    let k = 0, sr = 0, sg = 0, sb = 0, minB = 255, maxB = 0;
    let best = null;   // N32：窗内「最蓝」的单像素 —— 水面像素本身（均值会被湖岸混色稀释）
    for (let i = 0; i < n; i++) {
      const r = d[i * 4], gg = d[i * 4 + 1], b = d[i * 4 + 2];
      if ((b - r) > 18 && b > 90) { k++; sr += r; sg += gg; sb += b; if (b < minB) minB = b; if (b > maxB) maxB = b; }
      const br = b - r;
      if (br >= 8 && b >= 110) {
        const L = 0.299 * r + 0.587 * gg + 0.114 * b;
        if (!best || br > best.br || (br === best.br && L > best.luma)) best = { r, g: gg, b, br, luma: L };
      }
    }
    const rgb = k ? [sr / k, sg / k, sb / k] : null;
    return {
      rect: { x: x0, y: y0, w, h }, n, waterPx: k,
      waterFrac: +(k / n).toFixed(4),
      rgb: rgb ? rgb.map(v => +v.toFixed(1)) : null,
      luma: rgb ? +(0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]).toFixed(1) : null,
      bMinusG: rgb ? +(rgb[2] - rgb[1]).toFixed(1) : null,
      bMinusR: rgb ? +(rgb[2] - rgb[0]).toFixed(1) : null,
      best: best ? {
        rgb: [best.r, best.g, best.b].map(v => +v.toFixed(1)), luma: +best.luma.toFixed(1),
        bMinusG: +(best.b - best.g).toFixed(1), bMinusR: +best.br.toFixed(1)
      } : null
    };
  }, { b64, cx, cy, rad });
}

/* ---------------- 页面内：差值图（手绘 - 地图，放大 6 倍便于人工看排线） ---------------- */
async function makeDiff(page, bufA, bufB, rect, file) {
  const a = bufA.toString('base64'), b = bufB.toString('base64');
  // 「整幅图对齐 + 裁剪」写法
  return page.evaluate(async (o) => {
    const load = async (b64) => {
      const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
      const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
      const g = c.getContext('2d'); g.drawImage(im, 0, 0);
      return { w: im.width, h: im.height, d: g.getImageData(0, 0, im.width, im.height).data };
    };
    const A = await load(o.a), B = await load(o.b);
    const x0 = Math.max(0, Math.round(o.rect.x)), y0 = Math.max(0, Math.round(o.rect.y));
    const w = Math.min(A.w - x0, Math.round(o.rect.w)), h = Math.min(A.h - y0, Math.round(o.rect.h));
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const g = c.getContext('2d');
    const im = g.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const si = ((y0 + y) * A.w + (x0 + x)) * 4, di = (y * w + x) * 4;
      const dr = A.d[si] - B.d[si], dg = A.d[si + 1] - B.d[si + 1], db = A.d[si + 2] - B.d[si + 2];
      im.data[di] = Math.max(0, Math.min(255, 128 + dr * 4));
      im.data[di + 1] = Math.max(0, Math.min(255, 128 + dg * 4));
      im.data[di + 2] = Math.max(0, Math.min(255, 128 + db * 4));
      im.data[di + 3] = 255;
    }
    g.putImageData(im, 0, 0);
    return c.toDataURL('image/png');
  }, { a, b, rect });
}

/* ---------------- 页面内：区域遮罩事实（DOM 事实，不看像素） ---------------- */
async function collectFacts(page) {
  return page.evaluate(() => {
    const a = window.__app;
    const byId = {};
    a.spots.forEach(s => { byId[s.id] = s; });
    const glc = a.renderer.domElement;
    const cr = glc.getBoundingClientRect();
    const cx = (sx) => cr.left + sx, cy = (sy) => cr.top + sy;

    // 1) 3D 图钉（可见 = g.visible 且屏幕内）
    const pins = a.pins.map(p => ({
      id: p.spot.id, name: p.spot.name, prov: p.spot.prov, city: p.spot.city, level: p.spot.level,
      gvis: !!p.g.visible, svis: !!p.screen.vis, hidden: !!p.hidden,
      x: p.screen.x, y: p.screen.y,
      lbl: p.label ? (p.label.style.display !== 'none' && p.label.getBoundingClientRect().width > 1) : false,
      lblText: p.label ? (p.label.textContent || '').trim() : ''
    }));

    // 2) DOM 图钉标签（元素就是 pin.label ⇒ 逐个判省份）
    const spotLbls = a.pins.map(p => {
      const el = p.label;
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return {
        id: p.spot.id, prov: p.spot.prov, city: p.spot.city,
        text: (el.textContent || '').trim(),
        shown: el.style.display !== 'none' && r.width > 1 && r.height > 1
      };
    }).filter(Boolean);

    // 3) iso 标签（等高线 / 海拔 / 山名 / 边缘名）：屏幕位置 → 地理 → 遮罩 / 省份
    const iso = a.layers.peaks.labels().map(l => {
      const g = (typeof l.sx === 'number') ? a.geoAtScreen(cx(l.sx), cy(l.sy)) : null;
      const u = g ? a.provinces.atGeo(g.lon, g.lat) : null;
      return {
        kind: l.kind, text: (l.text || '').trim(), prov: l.prov || '',
        vis: !!l.vis, shown: l.shown !== false && l.vis,
        lon: g ? +g.lon.toFixed(4) : null, lat: g ? +g.lat.toFixed(4) : null,
        unit: u ? String(u.adcode) : '', unitName: u ? u.name : '',
        mask: g ? +a.maskAtGeo(g.lon, g.lat).toFixed(3) : null
      };
    });

    // 4) DOM 图标层 #spotIcons
    const host = document.getElementById('spotIcons');
    const imgs = host ? Array.from(host.querySelectorAll('img')) : [];
    const icons = imgs.filter(e => e.style.display !== 'none').map(e => {
      const m = /translate\(([-\d.]+)px,\s*([-\d.]+)px\)/.exec(e.style.transform || '');
      const tx = m ? parseFloat(m[1]) : null, ty = m ? parseFloat(m[2]) : null;
      const sx = tx === null ? null : tx + 27;   // SPOT_ICON_PX/2 = 27
      const sy = ty === null ? null : ty - 15;   // -(SPOT_ICON_PX/2 - SPOT_ICON_DY) = -15
      let best = null, bd = 1e9;
      for (const p of pins) {
        if (sx === null) break;
        const d = Math.hypot(p.x - sx, p.y - sy);
        if (d < bd) { bd = d; best = p; }
      }
      return {
        sx, sy, matchId: best ? best.id : null, matchDist: +bd.toFixed(1),
        prov: best ? best.prov : null, city: best ? best.city : null, level: best ? best.level : null
      };
    });

    return {
      view: a.currentView(),
      city: a.cities.current(),
      cityActive: a.cities.active(),
      provMaskOn: a.state.maskOn,
      pinCount: pins.length,
      pinsVisible: pins.filter(p => p.gvis && p.svis && !p.hidden).length,
      pins,
      spotLbls,
      spotLblVisible: spotLbls.filter(l => l.shown).length,
      iso,
      iconTotal: imgs.length,
      iconVisible: icons.length,
      icons
    };
  });
}

/* ---------------- 主流程 ---------------- */
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  // out 在模块级定义（见文件头），崩溃时也能落盘

  /* ================= 场景 1：运行中切省 → 山纹理 → 地市图标 ================= */
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});
  await sleep(1200);

  const PROV = process.env.T_PROV || 'henan';
  const PROV_AD = process.env.T_PROV_AD || '410000';
  await page.evaluate((c) => { const a = window.__app; a.applyView(c, { instant: true }); }, PROV);
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
  await sleep(1500);
  await frames(page, 4);

  // ---------- A1：运行中切省视图 ----------
  const f1 = await collectFacts(page);
  const a1 = {
    view: f1.view, pinCount: f1.pinCount, pinsVisible: f1.pinsVisible,
    spotLblVisible: f1.spotLblVisible, isoVisible: f1.iso.filter(i => i.shown).length,
    iconTotal: f1.iconTotal, iconVisible: f1.iconVisible
  };
  const a1PinsOut = f1.pins.filter(p => p.gvis && p.svis && !p.hidden && p.prov !== PROV);
  const a1LblOut = f1.spotLbls.filter(l => l.shown && l.prov !== PROV);
  const a1IsoOut = f1.iso.filter(i => i.shown && (i.mask === null || i.mask > 0.5 || (i.unit && i.unit !== PROV_AD)));
  const a1IconOut = f1.icons.filter(i => i.prov !== PROV);
  out.a.runtimeProvince = { ...a1, pinsOut: a1PinsOut.length, lblOut: a1LblOut.length, isoOut: a1IsoOut.length, iconOut: a1IconOut.length,
    pinsOutSample: a1PinsOut.slice(0, 5), lblOutSample: a1LblOut.slice(0, 5), isoOutSample: a1IsoOut.slice(0, 5) };
  check('A1a 运行中切省：可见图钉全部属于该省（越界 0）', a1PinsOut.length === 0 && f1.pinsVisible > 0,
    '可见图钉 ' + f1.pinsVisible + '/' + f1.pinCount + '，越界 ' + a1PinsOut.length);
  check('A1b 运行中切省：可见图钉标签全部属于该省（越界 0）', a1LblOut.length === 0 && f1.spotLblVisible > 0,
    '可见标签 ' + f1.spotLblVisible + '，越界 ' + a1LblOut.length);
  check('A1c 运行中切省：可见等高线/山峰标签全在省遮罩内（越界 0）', a1IsoOut.length === 0,
    '可见 iso 标签 ' + f1.iso.filter(i => i.shown).length + '，越界 ' + a1IsoOut.length +
    (a1IsoOut.length ? ' 例:' + JSON.stringify(a1IsoOut.slice(0, 3)) : ''));
  check('A1d 运行中切省：DOM 图标层无越界图钉', a1IconOut.length === 0,
    '图标层 DOM 图标 ' + f1.iconTotal + ' 个，显示 ' + f1.iconVisible + '，越界 ' + a1IconOut.length);
  await page.screenshot({ path: path.join(OUT, 'prov_' + PROV + '_icons.png') });

  /* ---------- B：手绘山纹理 ---------- */
  // 关掉路网 / 铁路（3D 层里也是深棕墨色，会污染墨色统计）；只测地形层
  await page.evaluate(() => {
    const a = window.__app;
    a.layers.roads.set(false); a.layers.rail.set(false);
    a.layers.roadLabels.set(false); a.layers.railLabels.set(false);
  });
  await sleep(800);
  // 山区块 / 平原对照块：按「屏幕网格 → 地理 → DEM 梯度」选点。
  //   N32 修正：旧写法按「省内景点 bbox 内的最高点」选 —— 实测只选中 349 m 的丘陵（不是山），
  //   排线的坡度门控自然为零 ⇒ 被误判成「排线没生效」。现在直接按 DEM 梯度选最陡点。
  const SIZE = 200;
  const mtn = await page.evaluate(async (o) => {
    const a = window.__app;
    const E = window.__ELEV;
    const bin = atob(String(E.data).replace(/\s+/g, ''));
    const raw = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) raw[i] = bin.charCodeAt(i);
    const GW = E.grid_w, GH = E.grid_h, ESC = E.scale;
    const lonToU = lon => (lon + 180) / 360;
    const latToV = lat => 0.5 - Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) / (2 * Math.PI);
    const U0 = lonToU(E.lon_left), U1 = lonToU(E.lon_right);
    const V0 = latToV(E.lat_top), V1 = latToV(E.lat_bot);
    const elevAt = (lon, lat) => {
      const u = (lonToU(lon) - U0) / (U1 - U0), v = (latToV(lat) - V0) / (V1 - V0);
      const x = Math.min(Math.max(u, 0), 1) * (GW - 1), y = Math.min(Math.max(v, 0), 1) * (GH - 1);
      const x0 = Math.floor(x), y0 = Math.floor(y);
      const x1 = Math.min(GW - 1, x0 + 1), y1 = Math.min(GH - 1, y0 + 1);
      const fx = x - x0, fy = y - y0;
      const q = (yy, xx) => raw[yy * GW + xx];
      return ((q(y0, x0) * (1 - fx) + q(y0, x1) * fx) * (1 - fy) +
              (q(y1, x0) * (1 - fx) + q(y1, x1) * fx) * fy) * ESC;
    };
    // 与着色器同口径：1 texel ≈ 0.09375°，uMetersPerTexel ≈ (10424.5, 12614.6) m，uVex = 20
    const TX = 0.09375, MX = 10424.5, MY = 12614.6, VEX = 20;
    const cr = a.renderer.domElement.getBoundingClientRect();
    const pins = a.pins.filter(p => p.g && p.g.visible).map(p => ({ x: p.screen.x + cr.left, y: p.screen.y + cr.top }));
    const cands = [];
    const STEP = 16;
    for (let sx = 470; sx <= 1540; sx += STEP) {
      for (let sy = 100; sy <= 900; sy += STEP) {
        const g = a.geoAtScreen(sx, sy);
        if (!g || typeof g.lon !== 'number' || typeof g.lat !== 'number') continue;
        if (a.maskAtGeo(g.lon, g.lat) > 0.5) continue;      // 省外（被遮罩）不要
        const h = elevAt(g.lon, g.lat);
        const dx = (elevAt(g.lon + TX, g.lat) - elevAt(g.lon - TX, g.lat)) / (2 * MX);
        const dy = (elevAt(g.lon, g.lat + TX) - elevAt(g.lon, g.lat - TX)) / (2 * MY);
        const slope = Math.sqrt(dx * dx + dy * dy) * VEX;
        if (pins.some(p => Math.abs(p.x - sx) < o.size / 2 + 30 && Math.abs(p.y - sy) < o.size / 2 + 30)) continue;
        cands.push({ lon: +g.lon.toFixed(4), lat: +g.lat.toFixed(4), h: Math.round(h),
          slope: +slope.toFixed(4), x: Math.round(sx), y: Math.round(sy) });
      }
    }
    if (!cands.length) return { error: 'no candidate on screen' };
    // ---- N32 二次修正：选点从「屏幕网格最陡点」改成「DEM 真山 + 移镜头」----
    // 旧写法实测选中 175 m 低海拔假陡点（排线海拔门控≈0 ⇒ 差分 0.0002），且采样网格
    // x∈[470,1540] 只落在河南东部，西部/南部真山（2000–2656 m）根本不在采样范围。
    const slopeAt = (lon, lat) => {
      const dx = (elevAt(lon + TX, lat) - elevAt(lon - TX, lat)) / (2 * MX);
      const dy = (elevAt(lon, lat + TX) - elevAt(lon, lat - TX)) / (2 * MY);
      return Math.sqrt(dx * dx + dy * dy) * VEX;
    };
    // ① 扫 DEM 网格找「省内真山」（h ≥ hMin，且在省界内）
    // ---- N32 补丁 J：叠加「作用域内」判定 ----
    // 旧口径只靠 a.maskAtGeo 判省界，但省遮罩是异步生成的（applyView 之后未必就绪），
    // 结果会选中省外的山（实测 113.6892/36.0945 在河北）⇒ 画面被遮罩成底色 ⇒ 开/关两图完全相同。
    // 现在用当前作用域图钉（a.pins）打 0.25° 粗网格：候选须落在某个图钉 0.5° 内 ⇒ 必在省域内。
    const scopeCells = new Set();
    for (const p of (a.pins || [])) {
      const sp = p && p.spot;
      if (sp && typeof sp.lon === 'number' && typeof sp.lat === 'number') {
        scopeCells.add(Math.floor(sp.lon / 0.25) + ',' + Math.floor(sp.lat / 0.25));
      }
    }
    const inScope = (lon, lat) => {
      if (!scopeCells.size) return true;
      const gx = Math.floor(lon / 0.25), gy = Math.floor(lat / 0.25);
      for (let dx = -2; dx <= 2; dx++) for (let dy = -2; dy <= 2; dy++) {
        if (scopeCells.has((gx + dx) + ',' + (gy + dy))) return true;
      }
      return false;
    };
    const trueMtn = [];
    for (let gy = 2; gy < GH - 2; gy++) {
      for (let gx = 2; gx < GW - 2; gx++) {
        const hh = raw[gy * GW + gx] * ESC;
        if (hh < o.hMin) continue;
        if (hh > o.hMax) continue;              // 太高 ⇒ 放大后山体顶穿相机（相机埋进山体 ⇒ 整屏空）
        const u = U0 + (gx / (GW - 1)) * (U1 - U0);
        const v = V0 + (gy / (GH - 1)) * (V1 - V0);
        const lon = u * 360 - 180;
        const lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * v))) * 180 / Math.PI;
        if (a.maskAtGeo(lon, lat) > 0.5) continue;          // 省外（被遮罩）不要
        if (!inScope(lon, lat)) continue;                   // 作用域外不要（遮罩未就绪时的兜底）
        trueMtn.push({ lon: +lon.toFixed(4), lat: +lat.toFixed(4), h: Math.round(hh),
          slope: +slopeAt(lon, lat).toFixed(4) });
      }
    }
    trueMtn.sort((x, y) => (y.slope - x.slope) || (y.h - x.h));
    const spread = [];
    for (const c of trueMtn) {
      if (spread.every(s => Math.hypot(s.lon - c.lon, s.lat - c.lat) > 0.25)) spread.push(c);
      if (spread.length >= 6) break;
    }
    if (!spread.length) {
      return { error: 'no true mountain (h>=' + o.hMin + ') in province', nCand: cands.length, nMtn: 0 };
    }
    // 平原对照点（DEM 扫描：低海拔 + 低坡度 + 省内；后面移到该点取对照块）
    const plains = [];
    for (let gy = 3; gy < GH - 3; gy += 2) {
      for (let gx = 3; gx < GW - 3; gx += 2) {
        const hh = raw[gy * GW + gx] * ESC;
        if (hh > 340) continue;
        const u = U0 + (gx / (GW - 1)) * (U1 - U0);
        const v = V0 + (gy / (GH - 1)) * (V1 - V0);
        const lon = u * 360 - 180;
        const lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * v))) * 180 / Math.PI;
        if (a.maskAtGeo(lon, lat) > 0.5) continue;          // 省外不要
        const sl = slopeAt(lon, lat);
        if (sl > 0.05) continue;
        plains.push({ lon: +lon.toFixed(4), lat: +lat.toFixed(4), h: Math.round(hh), slope: +sl.toFixed(4) });
      }
    }
    // ② 把镜头移到最佳真山，等相机收敛（cur 逐帧向 cam 指数逼近）
    const best = spread[0];
    a.state.cam.lon = best.lon; a.state.cam.lat = best.lat; a.state.cam.dist = o.dist;
    a.state.cam.pitch = o.pitch;          // 补丁 J：显式俯仰（正俯视时 geoAtScreen / projectGeo 不可靠）
    await new Promise(res => {
      const t0 = Date.now();
      const tick = () => {
        const s = a.state;
        const ok = !a.camTweening() &&
          Math.abs(s.cur.lon - s.cam.lon) < 0.02 && Math.abs(s.cur.lat - s.cam.lat) < 0.02 &&
          Math.abs(s.cur.pitch - s.cam.pitch) < 0.01 &&
          Math.abs(s.cur.dist - s.cam.dist) < Math.max(3, s.cam.dist * 0.05);
        if (ok || Date.now() - t0 > 18000) return res();
        requestAnimationFrame(tick);
      };
      tick();
    });
    await new Promise(res => setTimeout(res, 900));
    // ③ 真山的屏幕位置（projectGeo 返回 canvas 局部坐标 → 加 rect 偏移成视口坐标）
    const pm = a.projectGeo(best.lon, best.lat);
    const mx = pm ? Math.round(pm.x + cr.left) : null;
    const my = pm ? Math.round(pm.y + cr.top) : null;
    // ④ 平原对照块：移镜头后重新扫屏幕网格，取 h < hPlainMax 的最平点（避开图钉、离山块足够远）
    const pins2 = a.pins.filter(p => p.g && p.g.visible).map(p => ({ x: p.screen.x + cr.left, y: p.screen.y + cr.top }));
    const flats = [];
    for (let sx = 20; sx <= 1580; sx += 20) {
      for (let sy = 20; sy <= 930; sy += 20) {
        const g = a.geoAtScreen(sx, sy);
        if (!g || typeof g.lon !== 'number' || typeof g.lat !== 'number') continue;
        const hh = elevAt(g.lon, g.lat);
        if (hh >= o.hPlainMax) continue;
        if (pins2.some(p => Math.abs(p.x - sx) < o.size / 2 + 30 && Math.abs(p.y - sy) < o.size / 2 + 30)) continue;
        flats.push({ lon: +g.lon.toFixed(4), lat: +g.lat.toFixed(4), h: Math.round(hh),
          slope: +slopeAt(g.lon, g.lat).toFixed(4), x: sx, y: sy });
      }
    }
    flats.sort((x, y) => (x.slope - y.slope) || (x.h - y.h));
    const plainP = flats.filter(c => mx === null || Math.hypot(c.x - mx, c.y - my) > o.size * 1.8)[0] || flats[0] || null;
    const plainDemo = plains.filter(p => Math.hypot(p.lon - best.lon, p.lat - best.lat) > 0.6)[0] || plains[0] || null;
    return { mtn: { ...best, x: mx, y: my, vis: pm ? !!pm.vis : false }, plain: plainP,
      plainDemo: plainDemo ? { ...plainDemo, dist: o.dist } : null,
      nCand: cands.length, nFlats: flats.length, nMtn: trueMtn.length,
      top5: spread, cam: { lon: a.state.cur.lon, lat: a.state.cur.lat, dist: a.state.cur.dist } };
  }, { prov: PROV, size: SIZE, hMin: TH.mtnHMin, hPlainMax: 200, hMax: 2000, dist: 70, pitch: 1.0 });
  // ---- N32 第三轮：B 段改为「同机位开/关排线」像素差分 ----
  // 旧口径用 top-hat「细暗线占比」：排线密集时膨胀窗口取到邻线最大值 ⇒ 落差被压低
  //   ⇒ 关掉排线后占比反而更高（符号反了）⇒ B2/B3 恒红（探针假阴性）。
  // 新口径：同一机位、同一像素块，只切 uHachure，直接统计「像素发生变化」的占比。
  const diffFrac = async (bufA, bufB, rect, thr) => {
    const b64A = bufA.toString('base64'), b64B = bufB.toString('base64');
    return page.evaluate(async (a) => {
      const load = async (b64) => {
        const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
        const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
        const g = c.getContext('2d'); g.drawImage(im, 0, 0);
        return { w: im.width, h: im.height, d: g.getImageData(0, 0, im.width, im.height).data };
      };
      const A = await load(a.b64A), B = await load(a.b64B);
      if (!a.rect) return null;
      const xi = Math.round(a.rect.x),yi = Math.round(a.rect.y);
      const wi = Math.round(a.rect.w), hi = Math.round(a.rect.h);
      if (!isFinite(xi) || !isFinite(yi) || !isFinite(wi) || !isFinite(hi)) return null;
      const x0 = Math.min(Math.max(0, xi), A.w - 2);
      const y0 = Math.min(Math.max(0, yi), A.h - 2);
      const w = Math.max(1, Math.min(A.w - x0, wi));
      const h = Math.max(1, Math.min(A.h - y0, hi));
      const n = w * h;
      let changed = 0, sumAbs = 0, dark = 0;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const i = ((y0 + y) * A.w + (x0 + x)) * 4;
        const ar = A.d[i], ag = A.d[i + 1], ab = A.d[i + 2];
        const br = B.d[i], bg = B.d[i + 1], bb = B.d[i + 2];
        const md = (Math.abs(ar - br) + Math.abs(ag - bg) + Math.abs(ab - bb)) / 3;
        sumAbs += md;
        if (md >= a.thr) changed++;
        const al = 0.299 * ar + 0.587 * ag + 0.114 * ab;
        const bl = 0.299 * br + 0.587 * bg + 0.114 * bb;
        if (al < bl - 4) dark++;
      }
      return { n, changedFrac: +(changed / n).toFixed(5), meanAbs: +(sumAbs / n).toFixed(3), darkerFrac: +(dark / n).toFixed(5) };
    }, { b64A, b64B, rect, thr });
  };


  // ---- 全图滑窗：找「排线变化占比最高」的 200x200 窗口 ----
  // 固定 DEM 选点块很容易落在山体平台（坡度≈0 ⇒ 本来就不画排线）⇒ 假阴性；
  // 改为在全图上滑窗，窗口按「窗内 DEM 最高点」分类为山区 / 平原。
  const slidingBest = async (bufA, bufB, pts, opt) => {
    const b64A = bufA.toString('base64'), b64B = bufB.toString('base64');
    return page.evaluate(async (a) => {
      const load = async (b64) => {
        const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
        const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
        const g = c.getContext('2d'); g.drawImage(im, 0, 0);
        return { w: im.width, h: im.height, d: g.getImageData(0, 0, im.width, im.height).data };
      };
      const A = await load(a.b64A), B = await load(a.b64B);
      const W = A.w, H = A.h, S = W + 1;
      const mask = new Uint8Array(W * H), dk = new Uint8Array(W * H);
      const absArr = new Float64Array(W * H);
      for (let p = 0, i = 0; p < W * H; p++, i += 4) {
        const md = (Math.abs(A.d[i] - B.d[i]) + Math.abs(A.d[i+1] - B.d[i+1]) + Math.abs(A.d[i+2] - B.d[i+2])) / 3;
        absArr[p] = md;
        if (md >= a.thr) mask[p] = 1;
        const al = 0.299 * A.d[i] + 0.587 * A.d[i + 1] + 0.114 * A.d[i + 2];
        const bl = 0.299 * B.d[i] + 0.587 * B.d[i + 1] + 0.114 * B.d[i + 2];
        if (al < bl - 4) dk[p] = 1;
      }
      const buildPre = (arr) => {
        const pre = new Float64Array((W + 1) * (H + 1));
        for (let y = 0; y < H; y++) {
          let rs = 0;
          for (let x = 0; x < W; x++) {
            rs += arr[y * W + x];
            pre[(y + 1) * S + (x + 1)] = pre[y * S + (x + 1)] + rs;
          }
        }
        return pre;
      };
      const pre = buildPre(mask), preDk = buildPre(dk), preAbs = buildPre(absArr);
      const sumRect = (pr, x, y, w, h) =>
        pr[(y + h) * S + (x + w)] - pr[y * S + (x + w)] - pr[(y + h) * S + x] + pr[y * S + x];
      const size = Math.max(8, Math.round(a.size * a.dpr));
      const mk = () => ({ changedFrac: -1, x: null, y: null });
      const best = mk(), bestMtn = mk(), bestPlain = mk();
      const pts = (a.pts || []).map(p => ({ x: p.sx * a.dpr, y: p.sy * a.dpr, h: p.h }));
      let nWin = 0;
      for (let wy = 0; wy + size <= H; wy += a.stride) {
        for (let wx = 0; wx + size <= W; wx += a.stride) {
          let maxH = -1, cnt = 0, sumH = 0;
          for (const p of pts) {
            if (p.x >= wx && p.x < wx + size && p.y >= wy && p.y < wy + size) {
              cnt++; sumH += p.h; if (p.h > maxH) maxH = p.h;
            }
          }
          if (cnt < a.minPts) continue;
          nWin++;
          const n = size * size;
          const rec = {
            changedFrac: +(sumRect(pre, wx, wy, size, size) / n).toFixed(5),
            meanAbs: +(sumRect(preAbs, wx, wy, size, size) / n).toFixed(3),
            darkerFrac: +(sumRect(preDk, wx, wy, size, size) / n).toFixed(5),
            x: wx, y: wy, size, n,
            maxH: Math.round(maxH), meanH: Math.round(sumH / cnt), nPts: cnt
          };
          if (rec.changedFrac > best.changedFrac) Object.assign(best, rec);
          if (maxH >= a.minH && rec.changedFrac > bestMtn.changedFrac) Object.assign(bestMtn, rec);
          if (maxH <= a.maxH && rec.changedFrac > bestPlain.changedFrac) Object.assign(bestPlain, rec);
        }
      }
      const fin = (o) => (o.changedFrac < 0 ? null : o);
      return { best: fin(best), mtn: fin(bestMtn), plain: fin(bestPlain),
               imgW: W, imgH: H, size, nWin };
    }, { b64A, b64B, pts: pts || [], size: opt.size, stride: opt.stride, thr: opt.thr,
         minH: opt.minH, maxH: opt.maxH, dpr: opt.dpr, minPts: opt.minPts });
  };

  const probePng = await page.screenshot();
  const innerW = await page.evaluate(() => window.innerWidth);
  // page.screenshot() 返回 Buffer，没有 .width 属性（旧写法 DPR=NaN ⇒ 采样块坐标全 NaN ⇒ 探针崩）。
  // 改为解析 PNG IHDR：8 字节签名 + 4 长度 + 4 'IHDR'，宽度在字节 16..20，高在 20..24。
  const pngW = probePng.readUInt32BE ? probePng.readUInt32BE(16) : 0;
  const pngH = probePng.readUInt32BE ? probePng.readUInt32BE(20) : 0;
  const DPR = pngW > 0 ? pngW / Math.max(1, innerW) : 1;  // 截图是设备像素，视口坐标要乘 DPR
  console.log('[INFO] viewport=' + innerW + 'x' + await page.evaluate(() => window.innerHeight) +
              ' screenshot=' + pngW + 'x' + pngH + ' DPR=' + DPR.toFixed(4) +
              ' dpr=' + await page.evaluate(() => window.devicePixelRatio));

  // 屏幕网格选块：直接用 geoAtScreen + DEM 海拔/坡度定位像素块，
  // 不依赖 projectGeo（相机正对目标点时 projectGeo 会返回 NaN ⇒ getImageData 崩溃）。
  const scanScreen = () => page.evaluate(() => {
    const a = window.__app;
    const E = window.__ELEV;
    const bin = atob(String(E.data).replace(/\s+/g, ''));
    const raw2 = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) raw2[i] = bin.charCodeAt(i);
    const GW = E.grid_w, GH = E.grid_h, ESC = E.scale;
    const lonToU = lon => (lon + 180) / 360;
    const latToV = lat => 0.5 - Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) / (2 * Math.PI);
    const U0 = lonToU(E.lon_left), U1 = lonToU(E.lon_right);
    const V0 = latToV(E.lat_top), V1 = latToV(E.lat_bot);
    const elevAt = (lon, lat) => {
      const u = (lonToU(lon) - U0) / (U1 - U0), v = (latToV(lat) - V0) / (V1 - V0);
      const x = Math.min(Math.max(u, 0), 1) * (GW - 1), y = Math.min(Math.max(v, 0), 1) * (GH - 1);
      const x0 = Math.floor(x), y0 = Math.floor(y);
      const x1 = Math.min(GW - 1, x0 + 1), y1 = Math.min(GH - 1, y0 + 1);
      const fx = x - x0, fy = y - y0;
      const q = (yy, xx) => raw2[yy * GW + xx];
      return ((q(y0, x0) * (1 - fx) + q(y0, x1) * fx) * (1 - fy) +
              (q(y1, x0) * (1 - fx) + q(y1, x1) * fx) * fy) * ESC;
    };
    const TX = 0.09375, MX = 10424.5, MY = 12614.6, VEX = 20;
    const slopeAt = (lon, lat) => {
      const dx = (elevAt(lon + TX, lat) - elevAt(lon - TX, lat)) / (2 * MX);
      const dy = (elevAt(lon, lat + TX) - elevAt(lon, lat - TX)) / (2 * MY);
      return Math.sqrt(dx * dx + dy * dy) * VEX;
    };
    const cr = a.renderer.domElement.getBoundingClientRect();
    const ccx = Math.round(cr.left + cr.width / 2), ccy = Math.round(cr.top + cr.height / 2);
    const out = [];
    for (let sx = 8; sx <= window.innerWidth - 8; sx += 25) {
      for (let sy = 8; sy <= window.innerHeight - 8; sy += 25) {
        if (sx < 4 || sy < 4 || sx > window.innerWidth - 4 || sy > window.innerHeight - 4) continue;
        const g = a.geoAtScreen(sx, sy);
        if (!g || typeof g.lon !== 'number' || typeof g.lat !== 'number') continue;
        if (a.maskAtGeo(g.lon, g.lat) > 0.5) continue;
        out.push({ sx, sy, lon: +g.lon.toFixed(4), lat: +g.lat.toFixed(4),
          h: Math.round(elevAt(g.lon, g.lat)), slope: +slopeAt(g.lon, g.lat).toFixed(4) });
      }
    }
    return out;
  });

  const mtnPt = mtn.mtn;
  const devRect = (c) => {
    if (!c || !isFinite(c.x) || !isFinite(c.y)) return null;
    return {
      x: Math.max(0, Math.round((c.x - SIZE / 2) * DPR)),
      y: Math.max(0, Math.round((c.y - SIZE / 2) * DPR)),
      w: Math.max(1, Math.round(SIZE * DPR)),
      h: Math.max(1, Math.round(SIZE * DPR))
    };
  };
  const blockCenter = (lon, lat) => page.evaluate((p) => {
    const a = window.__app;
    const cr = a.renderer.domElement.getBoundingClientRect();
    const pm = a.projectGeo(p.lon, p.lat);
    if (!pm || !pm.vis) return null;
    return { x: pm.x + cr.left, y: pm.y + cr.top };
  }, { lon, lat });
  const pair = async (tag) => {
    const on = await terrainShot(page, path.join(OUT, tag + '_sketch_on.png'));
    await page.evaluate(() => window.__app.layers.base.setHachure(0));
    await sleep(700);
    await frames(page, 3);
    const off = await terrainShot(page, path.join(OUT, tag + '_sketch_off.png'));
    await page.evaluate(() => window.__app.layers.base.setHachure(1));
    await sleep(400);
    return { on, off };
  };

  if (!mtnPt || mtnPt.x === null || mtnPt.y === null) {
    check('B0 找到可用山区像素块（海拔标签 + 避开图钉）', false, 'no mountain patch');
  } else {
    await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
    await page.waitForFunction("window.__app.layers.base.kind()==='sketch'", { timeout: 60000 });
    await sleep(1500);
    await frames(page, 3);

    // ① 山区块（相机已在真山上）：开/关排线两张图 + 普通地图对照
    const scanMtn = await scanScreen();
    // 选点：必须是真山（h ≥ mtnHMin），再取坡度最大者 —— 不能按「海拔最高」，
    // 否则会选中山顶平台（坡度≈0 ⇒ 排线门控 smoothstep(0.03,0.15,slope)≈0 ⇒ 本来就不画排线）。
    const mtnGrid = scanMtn.filter(p => p.h >= TH.mtnHMin);
    const hot = (mtnGrid.length ? mtnGrid : scanMtn).slice()
      .sort((p, q) => (q.slope - p.slope) || (q.h - p.h))[0] || null;
    const mCenter = hot ? { x: hot.sx, y: hot.sy, lon: hot.lon, lat: hot.lat, h: hot.h, slope: hot.slope } : null;
    let mRect = mCenter ? devRect(mCenter) : null;
    let flatPick = null;
    let mDiff = null, skM = null, mpM = null, mSlide = null, mWhole = null, skBest = null, bestRect = null;
    {
      const mShots = await pair('mountain');
      // 补丁 J：把扫描点（含海拔）喂进滑窗 ⇒ 同一帧里就能分出「山区窗口 / 平原窗口」
      mSlide = await safe(() => slidingBest(mShots.on, mShots.off, scanMtn,
        { size: SIZE, stride: 25, thr: 6, minH: TH.mtnHMin, maxH: 340, dpr: DPR, minPts: 1 }), null);
      mWhole = await safe(() => diffFrac(mShots.on, mShots.off, { x: 0, y: 0, w: pngW, h: pngH }, 6), null);
      if (mSlide && mSlide.best) bestRect = { x: mSlide.best.x, y: mSlide.best.y, w: mSlide.best.size, h: mSlide.best.size };
      if (!mRect && bestRect) mRect = bestRect;   // DEM 选点失效（高山 geoAtScreen 不可用）⇒ 用「排线最密窗口」当山区块
      if (mRect) {
        mDiff = await safe(() => diffFrac(mShots.on, mShots.off, mRect, 6), null);
        skM = await safe(() => analyzePatch(page, mShots.on, mRect, { dark: TH.inkDark, ratio: TH.inkRatio, rad: 8, top: TH.inkTop, radTop: TH.radTop }), null);
      }
      if (bestRect) skBest = await safe(() => analyzePatch(page, mShots.on, bestRect, { dark: TH.inkDark, ratio: TH.inkRatio, rad: 8, top: TH.inkTop, radTop: TH.radTop }), null);
      await page.evaluate(() => window.__app.layers.base.setMode('map'));
      await page.waitForFunction("window.__app.layers.base.kind()==='clean'", { timeout: 60000 });
      await sleep(1500);
      await frames(page, 3);
      await page.screenshot({ path: path.join(OUT, 'mountain_map.png') });
      const mpShot = await terrainShot(page, path.join(OUT, 'mountain_map_terrain.png'));
      mpM = await safe(() => analyzePatch(page, mpShot, mRect, { dark: TH.inkDark, ratio: TH.inkRatio, rad: 8, top: TH.inkTop, radTop: TH.radTop }), null);
      const diffUrl = await safe(() => makeDiff(page, mShots.on, mpShot, mRect), null);
      if (diffUrl) fs.writeFileSync(path.join(OUT, 'mountain_diff.png'), Buffer.from(diffUrl.split(',')[1], 'base64'));
      await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
      await page.waitForFunction("window.__app.layers.base.kind()==='sketch'", { timeout: 60000 });
      await sleep(1000);
      await frames(page, 3);
    }

    // ② 平原对照块：DEM 选点 → 移镜头 → 同机位开/关差分
    let pDiff = null, pSlide = null;
    const plainPt = mtn.plainDemo;
    if (plainPt) {
      await page.evaluate((p) => { const a = window.__app; a.state.cam.lon = p.lon; a.state.cam.lat = p.lat; a.state.cam.dist = p.dist; a.state.cam.bearing = -Math.PI / 2; }, plainPt);
      await page.waitForFunction(() => {
        const s = window.__app.state;
        return !window.__app.camTweening() && Math.abs(s.cur.lon - s.cam.lon) < 0.02 &&
          Math.abs(s.cur.lat - s.cam.lat) < 0.02 && Math.abs(s.cur.dist - s.cam.dist) < Math.max(3, s.cam.dist * 0.05);
      }, { timeout: 60000 }).catch(() => {});
      await sleep(900);
      await frames(page, 3);
      const scanPlain = await scanScreen();
      flatPick = scanPlain.filter(p => p.h <= 340).slice()
        .sort((p, q) => (p.slope - q.slope) || (p.h - q.h))[0] || null;
      const pCenter = flatPick ? { x: flatPick.sx, y: flatPick.sy, lon: flatPick.lon, lat: flatPick.lat, h: flatPick.h, slope: flatPick.slope } : null;
      let pRect = null;
      if (pCenter) pRect = devRect(pCenter);
      const pShots = await pair('mountain_plain');
      pDiff = await safe(() => diffFrac(pShots.on, pShots.off, pRect, 6), null);
      pSlide = await safe(() => slidingBest(pShots.on, pShots.off, scanPlain,
        { size: SIZE, stride: 25, thr: 6, minH: TH.mtnHMin, maxH: 340, dpr: DPR, minPts: 1 }), null);
    }

    const plainCandidates = [
      pSlide && pSlide.best ? pSlide.best.changedFrac : null,
      pDiff ? pDiff.changedFrac : null
    ].filter(v => v !== null && v !== undefined && isFinite(v));
    const plainBestFrac = plainCandidates.length ? Math.max.apply(null, plainCandidates) : null;
    // 补丁 J：山区窗口 = 同帧内「含 h ≥ hMin 点的窗口」中变化占比最高者；
    // 平原对照 = 同帧内「全部点 h ≤ 340 的窗口」中变化占比最高者（同图同机位 ⇒ 口径一致）
    const mWin = (mSlide && (mSlide.mtn || mSlide.best)) || null;
    const pWinSame = (mSlide && mSlide.plain) || null;
    const mtnBestFrac = mWin ? mWin.changedFrac : null;
    const mtnBestDark = mWin ? mWin.darkerFrac : null;
    const plainBestWin = pWinSame ? pWinSame.changedFrac
      : ((pSlide && pSlide.best) ? pSlide.best.changedFrac : null);
    out.b = {
      mtnErr: mtn.error || null, mtnCam: mtn.cam || null, mtnTop: mtn.top5 || null,
      mtnN: mtn.nMtn || null, flatsN: mtn.nFlats || null, candsN: mtn.nCand || null,
      dpr: +DPR.toFixed(3),
      viewport: { w: innerW, h: await page.evaluate(() => window.innerHeight) },
      screenshot: { w: pngW, h: pngH },
      patch: { rect: mRect, peak: mtnPt, plainDemo: mtn.plainDemo || null,
               hot: hot || null, flat: flatPick || null, scanN: scanMtn.length },
      sketch: skM, map: mpM,
      hachureDiff: (mSlide && mSlide.best) ? mSlide.best : mDiff,
      hachurePlainDiff: (pSlide && pSlide.best) ? pSlide.best : pDiff,
      hachureWhole: mWhole, hachureBestRect: bestRect, hachureBestPatch: skBest,
      hachureBestWindow: mSlide && mSlide.best ? mSlide.best : null,
      hachurePlainBestWindow: pSlide && pSlide.best ? pSlide.best : null,
      hachureChangedFrac: mtnBestFrac,
      hachurePlainChangedFrac: plainBestFrac,
      hachureDiffFixed: mDiff, hachurePlainDiffFixed: pDiff,
      hachureSliding: { best: mSlide && mSlide.best, plain: pSlide && pSlide.best,
                        nWin: mSlide ? mSlide.nWin : null },
      hachureSameFrame: { mtn: mSlide && mSlide.mtn, plain: pWinSame,
                          nWin: mSlide ? mSlide.nWin : null }
    };
    check('B1 山区块有墨线（手绘「细暗线」占比 ≥ ' + TH.topFracMin + '）',
      (!!skBest && skBest.topFrac >= TH.topFracMin) || (!!skM && skM.topFrac >= TH.topFracMin),
      '排线最密窗口 topFrac=' + (skBest ? skBest.topFrac : '-') +
      ' DEM 选点块 topFrac=' + (skM ? skM.topFrac : '-') +
      ' 平均RGB=' + (skBest ? skBest.meanRGB : '-'));
    check('B2 山纹理真实存在：同机位关掉排线后像素明显变化且以变暗为主（山区最佳 200×200 窗口变化占比 ≥ ' + TH.hachureDiffMin + '）',
      (mtnBestFrac !== null && mtnBestFrac >= TH.hachureDiffMin && mtnBestDark !== null && mtnBestDark >= 0.005) ||
      (!!mWhole && mWhole.changedFrac >= TH.hachureDiffMin && mWhole.darkerFrac >= 0.005),
      '山区最佳窗口变化占比=' + mtnBestFrac + ' 变暗占比=' + mtnBestDark +
      ' 窗口@(' + (mSlide && mSlide.best ? mSlide.best.x + ',' + mSlide.best.y : '-') + ')' +
      ' 整幅变化占比=' + (mWhole ? mWhole.changedFrac : '-') + ' 整幅变暗占比=' + (mWhole ? mWhole.darkerFrac : '-'));
    check('B3 山纹理是山区特有（同帧对照）：山区最佳窗口变化占比 ≥ ' + TH.hachurePlainMul + ' × 平原最佳窗口变化占比',
      mtnBestFrac !== null && plainBestWin !== null && mtnBestFrac >= TH.hachurePlainMul * plainBestWin + 0.005,
      '山区最佳窗口=' + mtnBestFrac + ' 平原最佳窗口=' + plainBestWin);
    await page.evaluate(() => {
      const a = window.__app;
      a.layers.roads.set(true); a.layers.rail.set(true);
      a.layers.roadLabels.set(true); a.layers.railLabels.set(true);
    });
    await sleep(500);
  }

  /* ---------- A2：运行中切地市视图（DOM 图标层区域过滤） ---------- */
  const cityName = process.env.T_CITY || '洛阳';
  const cityInfo = await page.evaluate((nm) => {
    const a = window.__app;
    const list = a.cities.list(a.currentView());
    const c = list.find(x => x.name === nm) || list.find(x => x.disp === nm);
    if (!c) return { list: list.map(x => x.name + '/' + x.adcode) };
    a.cities.enter(c.adcode, { instant: true });
    return { adcode: c.adcode, name: c.name, disp: c.disp, dist: c.view ? c.view.dist : null, nCity: list.length };
  }, cityName);
  out.a.cityView = cityInfo;
  if (!cityInfo.adcode) {
    check('A2 进入地市视图', false, 'city not found: ' + JSON.stringify(cityInfo.list || []));
  } else {
    await waitIdle(page);
    await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
    await sleep(1500);
    await page.evaluate(() => { const a = window.__app; if (a.layers.spotIcons) a.layers.spotIcons.ensure(); });
    await page.waitForFunction('window.__app && window.__app.layers && window.__app.layers.spotIcons && window.__app.layers.spotIcons.count() > 0', { timeout: 180000 }).catch(() => {});
    await sleep(1500);
    await frames(page, 3);
    // 拉远镜头，让邻近地市进视野 ⇒ 「越界图钉=0」才是有效断言
    const zoom = await page.evaluate(() => {
      const a = window.__app;
      const cur = a.cities.current();
      const d = (cur && cur.view && cur.view.dist ? cur.view.dist : 200) * 5;
      a.state.cam.dist = d;
      return d;
    });
    await page.waitForFunction(() => {
      const s = window.__app.state;
      return !window.__app.camTweening() && Math.abs(s.cur.dist - s.cam.dist) < Math.max(3, s.cam.dist * 0.02);
    }, { timeout: 60000 }).catch(() => {});
    await sleep(1200);
    await frames(page, 3);
    const f2 = await collectFacts(page);
    // 地市名归一化：列表里的 name 常带「市」后缀（'洛阳市'），景点侧是 '洛阳'
    const normCity = (s) => (s || '').replace(/市$/, '');
    const inCity = normCity(cityInfo.disp || cityInfo.name);
    const iconOut = f2.icons.filter(i => normCity(i.city) !== inCity || i.prov !== PROV);
    // 「视野内他市 5A 站点数」——证明遮罩断言不是空断言
    // 「视野内他市 5A 站点数」——证明遮罩断言不是空断言。
    //   注意：地市视图里 pins 只含本市图钉，pinScreen() 查不到他市 ⇒ 必须用原始经纬度投影。
    const near = await page.evaluate((o) => {
      const a = window.__app;
      const ids = a.spots.filter(s => s.level === '5A' && s.prov === o.prov);
      let other = 0, inside = 0;
      ids.forEach(s => {
        const p = a.projectGeo(s.lon, s.lat);
        if (p && p.vis && p.x > 0 && p.x < 1600 && p.y > 0 && p.y < 950) {
          inside++;
          if ((s.city || '').replace(/市$/, '') !== o.city) other++;
        }
      });
      return { fiveAInProv: ids.length, onScreen: inside, onScreenOtherCity: other };
    }, { prov: PROV, city: inCity });
    out.a.cityFacts = {
      adcode: cityInfo.adcode, city: inCity, zoomDist: zoom,
      iconTotal: f2.iconTotal, iconVisible: f2.iconVisible, iconOut: iconOut.length,
      icons: f2.icons, near, pinsVisible: f2.pinsVisible
    };
    check('A2a 地市视图：#spotIcons 显示的图钉全部属于该地市（越界 0）', iconOut.length === 0,
      '显示 ' + f2.iconVisible + '/' + f2.iconTotal + '，越界 ' + iconOut.length +
      (iconOut.length ? ' 例:' + JSON.stringify(iconOut.slice(0, 3)) : ''));
    check('A2b 地市视图：图钉图标非空（>0）且视野内存在他市 5A 站点（断言有效）',
      f2.iconVisible > 0 && near.onScreenOtherCity > 0,
      '图标 ' + f2.iconVisible + '，视野内他市 5A 站点 ' + near.onScreenOtherCity + '（省内 5A 共 ' + near.fiveAInProv + '）');
    await page.screenshot({ path: path.join(OUT, 'city_icons_' + cityInfo.adcode + '.png') });
  }

  /* ================= 场景 2：URL 深链首次加载 ================= */
  await page.goto(FILE + '#/region=' + PROV, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
  await sleep(2000);
  await frames(page, 4);
  const f3 = await collectFacts(page);
  const dPinsOut = f3.pins.filter(p => p.gvis && p.svis && !p.hidden && p.prov !== PROV);
  const dLblOut = f3.spotLbls.filter(l => l.shown && l.prov !== PROV);
  const dIsoOut = f3.iso.filter(i => i.shown && (i.mask === null || i.mask > 0.5 || (i.unit && i.unit !== PROV_AD)));
  const dIconOut = f3.icons.filter(i => i.prov !== PROV);
  out.a.deepLink = {
    view: f3.view, hash: '#/region=' + PROV, pinsVisible: f3.pinsVisible, pinCount: f3.pinCount,
    spotLblVisible: f3.spotLblVisible, isoVisible: f3.iso.filter(i => i.shown).length,
    iconTotal: f3.iconTotal, iconVisible: f3.iconVisible,
    pinsOut: dPinsOut.length, lblOut: dLblOut.length, isoOut: dIsoOut.length, iconOut: dIconOut.length,
    pinsOutSample: dPinsOut.slice(0, 6).map(p => p.id + '/' + p.prov),
    lblOutSample: dLblOut.slice(0, 6).map(l => l.id + '/' + l.prov),
    isoOutSample: dIsoOut.slice(0, 6)
  };
  check('A3a 深链首屏：可见图钉全部属于该省（越界 0）', dPinsOut.length === 0 && f3.pinsVisible > 0,
    '可见图钉 ' + f3.pinsVisible + '/' + f3.pinCount + '，越界 ' + dPinsOut.length);
  check('A3b 深链首屏：可见图钉标签全部属于该省（越界 0）', dLblOut.length === 0,
    '可见标签 ' + f3.spotLblVisible + '，越界 ' + dLblOut.length +
    (dLblOut.length ? ' 例:' + JSON.stringify(dLblOut.slice(0, 4).map(l => l.id + '/' + l.prov)) : ''));
  check('A3c 深链首屏：可见等高线/山峰标签全在省遮罩内（越界 0）', dIsoOut.length === 0,
    '可见 iso 标签 ' + f3.iso.filter(i => i.shown).length + '，越界 ' + dIsoOut.length +
    (dIsoOut.length ? ' 例:' + JSON.stringify(dIsoOut.slice(0, 3)) : ''));
  check('A3d 深链首屏：DOM 图标层无越界图钉', dIconOut.length === 0,
    '图标 ' + f3.iconVisible + '/' + f3.iconTotal + '，越界 ' + dIconOut.length);
  await page.screenshot({ path: path.join(OUT, 'deeplink_' + PROV + '.png') });

  /* ================= C：浅蓝水系 ================= */
  const WATER = [
    { name: '青海湖', lon: 100.20, lat: 36.90, view: 'all' },
    { name: '太湖', lon: 120.20, lat: 31.20, view: 'jiangsu' },
    { name: '鄱阳湖', lon: 116.30, lat: 29.10, view: 'jiangxi' },
    { name: '洞庭湖', lon: 112.90, lat: 29.30, view: 'hunan' },
    { name: '滇池', lon: 102.70, lat: 24.90, view: 'yunnan' },
    { name: '巢湖', lon: 117.45, lat: 31.55, view: 'anhui' },
    { name: '洪泽湖', lon: 118.60, lat: 33.30, view: 'jiangsu' }
  ];
  const waterSamples = [];
  let waterUsed = null;
  const viewsTried = [];
  for (const w of WATER) {
    if (viewsTried.indexOf(w.view) < 0) {
      viewsTried.push(w.view);
      await page.evaluate((c) => { window.__app.applyView(c, { instant: true }); }, w.view);
      await waitIdle(page);
      await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
      await sleep(1500);
      await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
      await page.waitForFunction("window.__app.layers.base.kind()==='sketch'", { timeout: 60000 });
      await sleep(1500);
      await frames(page, 3);
    }
    const shot = await terrainShot(page, path.join(OUT, 'water_' + w.view + '.png'));
    const p = await page.evaluate((o) => {
      const a = window.__app;
      const cr = a.renderer.domElement.getBoundingClientRect();
      const s = a.projectGeo(o.lon, o.lat);
      const rg = a.seaAtGeoRG ? a.seaAtGeoRG(o.lon, o.lat) : null;
      return { x: s.x + cr.left, y: s.y + cr.top, vis: s.vis, mask: a.maskAtGeo(o.lon, o.lat), seaRG: rg };
    }, w);
    if (!p.vis || p.x < 4 || p.x > 1596 || p.y < 4 || p.y > 946) {
      waterSamples.push({ ...w, ...p, sampled: false, note: 'offscreen' });
      continue;
    }
    const sm = await sampleWater(page, shot, p.x, p.y, 18);
    waterSamples.push({ ...w, ...p, sampled: true, ...sm });
    // N32 修正：按「窗内真实水体像素数最多」选样（旧写法按最高亮度 ⇒ 常挑到亮陆/高光像素）
    if (sm.waterPx > 0 && sm.best && sm.best.bMinusR >= 12 &&
        (!waterUsed || sm.waterPx > waterUsed.sm.waterPx)) {
      waterUsed = { w, p, sm };
      await page.screenshot({ path: path.join(OUT, 'water_sketch_' + w.name + '.png') });
    }
  }
  out.c.samples = waterSamples;
  if (!waterUsed) {
    check('C1 手绘模式下采到明确水体（窗内蓝调像素存在）', false,
      JSON.stringify(waterSamples.map(s => ({ n: s.name, f: s.waterFrac, rgb: s.rgb, best: s.best }))));
  } else {
    const { w, p, sm } = waterUsed;
    const bw = sm.best;
    const rgb = bw.rgb;
    // N32 修正：不再用「旧常量派生公式」反推旧青绿（该公式随 mix(col,wcol,0.92) 已失效），
    // 改用 N31 手绘青绿实测渲染基线 TH.oldTealLuma 作对照。
    const oldLuma = TH.oldTealLuma;
    out.c.used = {
      name: w.name, lon: w.lon, lat: w.lat, view: w.view, screen: { x: p.x, y: p.y },
      seaRG: p.seaRG, mask: p.mask, sample: sm,
      oldTealConst: [0.150, 0.360, 0.370], newConst: [0.550, 0.750, 0.880],
      oldRenderedDerived: null, oldRenderedLuma: TH.oldTealLuma,
      oldTealLumaMeasured: TH.oldTealLuma, newLuma: bw.luma
    };
    check('C1 手绘模式下采到明确水体（窗内蓝调像素存在）', !!bw,
      w.name + ' (' + w.lon + ',' + w.lat + ') → 屏幕(' + Math.round(p.x) + ',' + Math.round(p.y) +
      ') 水面像素 rgb=' + JSON.stringify(rgb) + '（窗内蓝调像素占比 ' + sm.waterFrac + '）');
    check('C2 手绘水体偏蓝（b−r ≥ ' + TH.waterBRMin + '，旧青绿仅约 6）', bw.bMinusR >= TH.waterBRMin,
      'b-r=' + bw.bMinusR + ' b-g=' + bw.bMinusG + ' rgb=' + JSON.stringify(rgb));
    check('C3 手绘水体是浅蓝而非旧青绿（b−g ≥ ' + TH.waterGBMin + '，旧青绿实测约 −13）', bw.bMinusG >= TH.waterGBMin,
      'b-g=' + bw.bMinusG + '（旧青绿实测约 −13.1）');
    check('C4 手绘水体亮度明显高于旧青绿实测基线（luma ≥ ' + TH.waterLuma + '）', bw.luma >= TH.waterLuma,
      'luma=' + bw.luma + '（旧青绿实测基线 ' + TH.oldTealLuma + '）');
    check('C5 与旧青绿实测基线的亮度差 ≥ 40', bw.luma - TH.oldTealLuma >= 40,
      '新 ' + bw.luma + ' vs 旧(实测) ' + TH.oldTealLuma + '，差 ' + (bw.luma - TH.oldTealLuma).toFixed(1));
  }

  out.consoleErrors = consoleErrors;
  check('Z1 console error = 0', consoleErrors.length === 0, JSON.stringify(consoleErrors.slice(0, 5)));

  await browser.close();
  const pass = results.filter(r => r.ok).length;
  out.pass = pass; out.total = results.length;
  out.results = results;
  console.log('=== N32 PROBE: ' + pass + '/' + results.length + ' PASS ===');
  fs.writeFileSync(JSON_OUT, JSON.stringify(out, null, 2));
  process.exit(pass === results.length ? 0 : 1);
})();
