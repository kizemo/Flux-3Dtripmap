// N34 门禁探针（无头 Edge + SwiftShader）：手绘路网样式 / 文字去投影与对比度 / 图标并入标签且不漂移
//   1) T 段：map / sketch 两种底图模式下，所有「直接含文字」的元素不得有 text-shadow / box-shadow；
//      有实底（芯片）的文字对比度 WCAG ≥ 4.5（大字号 ≥ 3）。
//   2) R 段：手绘底图公路配色为暖褐墨系（motorway 芯色仍锁 #fff3d4 供 n30 D1），
//      map 模式公路配色保持旧值 #fff0ea（证明 map/sat 像素零改动）；手绘截图里能数到暖褐墨线像素。
//   3) I 段：手绘景点图标已并入景点文字标签 DOM（.lbl.hascr，图标为首子元素）；
//      图标圆心始终落在景点地面点上；三档缩放之间偏移量恒定（= 不随页面放大漂移）；
//      不再残留 3D Sprite 图标层。
// 用法：node reports/n34_probe.mjs   （TARGET_URL 环境变量可切线上）
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import zlib from 'zlib';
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
const OUT = path.join(ROOT, 'reports', '_n34');
fs.mkdirSync(OUT, { recursive: true });

let PASS = 0, FAIL = 0;
const rows = [];
function chk(id, ok, msg) {
  rows.push({ id, ok: !!ok, msg: String(msg) });
  if (ok) PASS++; else FAIL++;
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitIdle(page, timeout = 90000) {
  await sleep(120);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout }).catch(() => {});
  await sleep(400);
}
async function frames(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0; const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}
async function setCam(page, lon, lat, dist, pitch) {
  await page.evaluate((o) => {
    const a = window.__app;
    a.state.cam.lon = o.lon; a.state.cam.lat = o.lat; a.state.cam.dist = o.dist;
    if (o.pitch !== undefined) a.state.cam.pitch = o.pitch;
  }, { lon, lat, dist, pitch });
  await page.waitForFunction(() => {
    const s = window.__app.state;
    return !window.__app.camTweening() &&
      Math.abs(s.cur.lon - s.cam.lon) < 0.02 && Math.abs(s.cur.lat - s.cam.lat) < 0.02 &&
      Math.abs(s.cur.pitch - s.cam.pitch) < 0.01 &&
      Math.abs(s.cur.dist - s.cam.dist) < Math.max(3, s.cam.dist * 0.05);
  }, null, { timeout: 40000 }).catch(() => {});
  await sleep(700);
  await frames(page, 4);
}

/* ---------------- 极简 PNG 解码（RGBA8 / RGB8，非隔行） ---------------- */
function decodePNG(buf) {
  if (buf.readUInt32BE(0) !== 0x89504e47) throw new Error('not png');
  let off = 8, w = 0, h = 0, bitDepth = 0, colorType = 0;
  const idat = [];
  while (off < buf.length) {
    const len = buf.readUInt32BE(off);
    const type = buf.toString('ascii', off + 4, off + 8);
    const data = buf.slice(off + 8, off + 8 + len);
    if (type === 'IHDR') {
      w = data.readUInt32BE(0); h = data.readUInt32BE(4);
      bitDepth = data[8]; colorType = data[9];
      if (data[12] !== 0) throw new Error('interlaced png unsupported');
    } else if (type === 'IDAT') idat.push(data);
    else if (type === 'IEND') break;
    off += 12 + len;
  }
  if (bitDepth !== 8 || (colorType !== 6 && colorType !== 2)) throw new Error('unsupported png ' + bitDepth + '/' + colorType);
  const bpp = colorType === 6 ? 4 : 3;
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = w * bpp;
  const out = Buffer.alloc(w * h * bpp);
  let p = 0;
  for (let y = 0; y < h; y++) {
    const ft = raw[p++];
    const line = raw.slice(p, p + stride); p += stride;
    const cur = out.slice(y * stride, (y + 1) * stride);
    const prev = y > 0 ? out.slice((y - 1) * stride, y * stride) : Buffer.alloc(stride);
    for (let x = 0; x < stride; x++) {
      const a = x >= bpp ? cur[x - bpp] : 0, b = prev[x], c = x >= bpp ? prev[x - bpp] : 0;
      let v = line[x];
      if (ft === 1) v += a; else if (ft === 2) v += b; else if (ft === 3) v += (a + b) >> 1;
      else if (ft === 4) {
        const pa = Math.abs(b - c), pb = Math.abs(a - c), pc = Math.abs(a + b - 2 * c);
        v += (pa <= pb && pa <= pc) ? a : (pb <= pc ? b : c);
      }
      cur[x] = v & 255;
    }
  }
  return { w, h, bpp, data: out };
}
function warmInkPixels(png, box) {
  // 手绘墨线特征：暖褐（R>G>B 且 R 明显大于 B），排除蓝灰底图与纸色高亮
  const x0 = Math.max(0, Math.floor(box.x)), y0 = Math.max(0, Math.floor(box.y));
  const x1 = Math.min(png.w, Math.ceil(box.x + box.w)), y1 = Math.min(png.h, Math.ceil(box.y + box.h));
  let n = 0, tot = 0;
  for (let y = y0; y < y1; y++) {
    for (let x = x0; x < x1; x++) {
      const i = (y * png.w + x) * png.bpp;
      const r = png.data[i], g = png.data[i + 1], b = png.data[i + 2];
      tot++;
      if (r >= 40 && r <= 190 && g >= 20 && g <= 140 && b <= 120 && r - b >= 30 && r - g >= 15) n++;
    }
  }
  return { n, tot, ratio: tot ? n / tot : 0 };
}

/* ---------------- 页面内取样 ---------------- */
async function textAudit(page) {
  return page.evaluate(() => {
    const parse = c => {
      const m = /rgba?\(([^)]+)\)/.exec(c || '');
      if (!m) return null;
      const p = m[1].split(',').map(s => parseFloat(s.trim()));
      return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
    };
    const over = (fg, bg) => ({ r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a), a: 1 });
    const lum = c => {
      const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
      return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
    };
    const ratio = (f, b) => { const l1 = lum(f), l2 = lum(b); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); };
    const hexRgb = h => {
      let s = h.slice(1);
      if (s.length === 3) s = s.split('').map(c => c + c).join('');
      if (s.length > 6) s = s.slice(0, 6);
      const n = parseInt(s, 16);
      return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',1)';
    };
    const bodyBase = () => {
      const c = parse(getComputedStyle(document.body).backgroundColor);
      return (c && c.a > 0) ? c : { r: 10, g: 22, b: 34, a: 1 };
    };
    const stopsOf = el => {
      const bi = getComputedStyle(el).backgroundImage;
      if (!bi || bi === 'none' || bi.indexOf('gradient') < 0) return null;
      const toks = bi.match(/#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)/g) || [];
      const out = [];
      for (const t of toks) { const c = parse(t.charAt(0) === '#' ? hexRgb(t) : t); if (c) out.push(c); }
      return out.length ? out : null;
    };
    const bgOf = el => {
      const stack = []; let n = el;
      while (n && n.nodeType === 1) {
        const c = parse(getComputedStyle(n).backgroundColor);
        if (c && c.a > 0) { stack.push(c); if (c.a >= 0.6) break; }
        n = n.parentElement;
      }
      // N34 探针修正：半透明层必须叠在「页面底色」上算，不能默认叠在纯白上
      let bg = bodyBase();
      for (let i = stack.length - 1; i >= 0; i--) bg = over(stack[i], bg);
      const stops = stopsOf(el);              // 渐变背景：取各色标里最差的那个
      return { bg, stops, solid: stack.length > 0 || !!stops };
    };
    const res = { shadows: [], boxes: [], lowContrast: [], counted: 0, chips: 0, worst: null };
    const all = Array.from(document.querySelectorAll('body *'));
    for (const el of all) {
      let hasText = false;
      for (const n of el.childNodes) if (n.nodeType === 3 && n.textContent.trim()) { hasText = true; break; }
      if (!hasText) continue;
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue;
      const r = el.getBoundingClientRect();
      if (!(r.width > 1 && r.height > 1)) continue;
      res.counted++;
      const tag = el.tagName + '.' + (el.className || '');
      const txt = (el.textContent || '').trim().slice(0, 16);
      if (cs.textShadow && cs.textShadow !== 'none') res.shadows.push({ tag, txt, v: cs.textShadow });
      if (cs.boxShadow && cs.boxShadow !== 'none') res.boxes.push({ tag, txt, v: cs.boxShadow });
      const fg = parse(cs.color); if (!fg) continue;
      const { bg, stops, solid } = bgOf(el);
      if (!solid) continue;                    // 悬在画布上的透明文字：底色不确定，不做对比度判定
      res.chips++;
      const size = parseFloat(cs.fontSize) || 12;
      const bold = (parseInt(cs.fontWeight, 10) || 400) >= 700;
      const large = size >= 24 || (size >= 18.66 && bold);
      const need = large ? 3 : 4.5;
      // N34 探针修正：渐变底色元素的「真实底色」就是渐变本身 —— 不能再拿祖先底色去比，
      //   否则深字配亮渐变会被误判成「深底深字」（cr≈1.0 的假阳性）。
      let cr;
      if (stops) {
        cr = Infinity;
        for (const st of stops) { const s2 = over(st, bg); const c2 = ratio(over(fg, s2), s2); if (c2 < cr) cr = c2; }
      } else {
        cr = ratio(over(fg, bg), bg);
      }
      if (!res.worst || cr < res.worst.cr) res.worst = { tag, txt, cr: +cr.toFixed(2), need, size };
      if (cr < need - 1e-6) res.lowContrast.push({ tag, txt, cr: +cr.toFixed(2), need, size });
    }
    return res;
  });
}

async function iconFacts(page) {
  return page.evaluate(() => {
    const a = window.__app;
    const glc = a.renderer.domElement;
    const cr = glc.getBoundingClientRect();
    const spots = {}; (a.spots || []).forEach(s => { spots[s.id] = s; });
    const imgs = Array.from(document.querySelectorAll('img.spoticon'));
    const vis = imgs.filter(e => {
      if (e.style.display === 'none') return false;
      const p = e.parentNode;
      if (p && p.style && p.style.display === 'none') return false;
      const r = e.getBoundingClientRect();
      return r.width > 1 && r.height > 1;
    });
    const list = vis.map(e => {
      const r = e.getBoundingClientRect();
      const lbl = e.closest('.lbl');
      const pin = (a.pins || []).find(p => p.spot && String(p.spot.id) === String(e.dataset.spot));
      const lr = lbl ? lbl.getBoundingClientRect() : null;
      return {
        spot: String(e.dataset.spot),
        name: spots[e.dataset.spot] ? spots[e.dataset.spot].name : '',
        cx: r.left - cr.left + r.width / 2,
        cy: r.top - cr.top + r.height / 2,
        ax: pin && pin.iconAnchor ? pin.iconAnchor.x : null,
        ay: pin && pin.iconAnchor ? pin.iconAnchor.y : null,
        inLabel: !!lbl,
        hascr: lbl ? lbl.classList.contains('hascr') : false,
        first: lbl ? (lbl.firstElementChild === e) : false,
        labelText: lbl ? (lbl.textContent || '').trim() : '',
        labelW: lr ? Math.round(lr.width) : 0,
        labelH: lr ? Math.round(lr.height) : 0,
        iconW: Math.round(r.width), iconH: Math.round(r.height)
      };
    });
    return {
      dist: +a.state.cur.dist.toFixed(1),
      mode: a.state.mapMode,
      n: list.length,
      spriteImgs: document.querySelectorAll('#spotIcons img').length,
      list
    };
  });
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console:' + m.text()); });
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  await sleep(1200);

  /* ============ 找 5A 最多的地市 ============ */
  const cityPick = await page.evaluate(async () => {
    const a = window.__app; const best = { n: 0 };
    for (const v of (a.views || [])) {
      const code = v.code; if (!code) continue;
      a.applyView(code, { instant: true });
      await new Promise(r => setTimeout(r, 220));
      await a.cities.ensure(code);
      const cnt = {};
      for (const s of (a.spots || [])) {
        if (!s || s.level !== '5A') continue;
        const c = a.cities.spotCity(s.id);
        if (c) cnt[c] = (cnt[c] || 0) + 1;
      }
      for (const c of (a.cities.list(code) || [])) {
        const n = Math.max(cnt[c.code] || 0, cnt[c.adcode] || 0);
        if (n > best.n) { best.n = n; best.prov = code; best.city = c.code; best.adcode = c.adcode || c.code; best.name = c.name; }
      }
    }
    return best;
  });
  console.log('CITY | ' + JSON.stringify(cityPick));
  await page.evaluate((p) => window.__app.applyView(p.prov, { instant: true }), cityPick);
  await waitIdle(page); await sleep(900);
  await page.evaluate((p) => window.__app.cities.ensure(p.prov), cityPick);
  await page.evaluate((c) => window.__app.cities.enter(c, {}), cityPick.city);
  await waitIdle(page); await sleep(1400);

  /* ============ T 段：文字无投影 + 对比度（map / sketch） ============ */
  for (const mode of ['map', 'sketch']) {
    await page.evaluate((m) => window.__app.layers.base.setMode(m), mode);
    await waitIdle(page); await sleep(900);
    const aud = await textAudit(page);
    chk('T1-' + mode + ' 文字元素无 text-shadow', aud.shadows.length === 0,
      'checked=' + aud.counted + ' bad=' + JSON.stringify(aud.shadows.slice(0, 3)));
    chk('T2-' + mode + ' 文字元素无 box-shadow', aud.boxes.length === 0,
      'checked=' + aud.counted + ' bad=' + JSON.stringify(aud.boxes.slice(0, 3)));
    chk('T3-' + mode + ' 实底文字对比度 ≥ WCAG AA', aud.lowContrast.length === 0,
      'chips=' + aud.chips + ' low=' + JSON.stringify(aud.lowContrast.slice(0, 4)) + ' worst=' + JSON.stringify(aud.worst));
    await page.screenshot({ path: path.join(OUT, 'city_' + mode + '.png') });
  }

  /* ============ R 段：手绘路网配色 + 墨线像素 ============ */
  const pal = await page.evaluate(() => {
    const rd = window.__app.layers.roads;
    const g = {};
    ['motorway', 'trunk', 'primary', 'rail', 'hsr', 'trail'].forEach(c => { g[c] = rd.palette ? rd.palette(c) : null; });
    return g;
  });
  const mapPal = await page.evaluate(() => {
    window.__app.layers.base.setMode('map');
    const rd = window.__app.layers.roads;
    const g = {};
    ['motorway', 'trunk', 'primary', 'rail', 'hsr', 'trail'].forEach(c => { g[c] = rd.palette ? rd.palette(c) : null; });
    return g;
  });
  console.log('PAL_SKETCH | ' + JSON.stringify(pal));
  console.log('PAL_MAP    | ' + JSON.stringify(mapPal));
  // N37：手绘路网整体降饱和（淡墨风）—— 门禁字面量同步为新色值
  const warm = { motorway: '#5c4838', trunk: '#78604a', primary: '#86705c', hsr: '#6e5346', trail: '#4a6350' };
  const warmBad = Object.keys(warm).filter(k => !pal[k] || String(pal[k].color).toLowerCase() !== warm[k]);
  chk('R1 手绘公路为暖褐墨系配色', warmBad.length === 0,
    'bad=' + JSON.stringify(warmBad.map(k => k + ':' + (pal[k] && pal[k].color))));
  chk('R2 sketch motorway has no double line (double=false, no cream core)',
    !!(pal.motorway && !pal.motorway.double &&
       String(pal.motorway.color2).toLowerCase() === String(pal.motorway.color).toLowerCase()),
    JSON.stringify(pal.motorway));
  chk('R3 map 模式公路配色未变（motorway 芯色 #fff0ea）',
    !!(mapPal.motorway && String(mapPal.motorway.color2).toLowerCase() === '#fff0ea'), JSON.stringify(mapPal.motorway));

  // 手绘 / 地图 两张同机位截图里数「暖褐墨线像素」
  const box = { x: 300, y: 200, w: 900, h: 500 };
  await page.evaluate((m) => window.__app.layers.base.setMode(m), 'map');
  await waitIdle(page); await sleep(900);
  const shotMap = await page.screenshot();
  await page.evaluate((m) => window.__app.layers.base.setMode(m), 'sketch');
  await waitIdle(page); await sleep(900);
  const shotSk = await page.screenshot({ path: path.join(OUT, 'city_sketch_roads.png') });
  const inkMap = warmInkPixels(decodePNG(shotMap), box);
  const inkSk = warmInkPixels(decodePNG(shotSk), box);
  chk('R4 手绘截图出现暖褐墨线像素（map 模式没有）',
    inkSk.ratio > inkMap.ratio * 2 + 0.002 && inkSk.n > 400,
    'sketch n=' + inkSk.n + ' ratio=' + inkSk.ratio.toFixed(4) + ' | map n=' + inkMap.n + ' ratio=' + inkMap.ratio.toFixed(4));

  /* ============ I 段：图标并入标签 + 无漂移 ============ */
  const zoomFacts = [];
  const fit = await page.evaluate(() => {
    const a = window.__app; const vd = a.state.viewDist || 0;
    return { fit: (vd > 5 && vd < 900) ? vd : (a.state.cur.dist || 160), lon: a.state.cur.lon, lat: a.state.cur.lat };
  });
  for (const zf of [1.0, 0.8, 0.62]) {
    const d = Math.max(6, fit.fit * zf);
    await setCam(page, fit.lon, fit.lat, d, 0.9);
    await frames(page, 4);
    const f = await iconFacts(page);
    zoomFacts.push({ zf, ...f });
    console.log('ZOOM zf=' + zf + ' dist=' + f.dist + ' icons=' + f.n);
    await page.screenshot({ path: path.join(OUT, 'icons_z' + String(zf).replace('.', '_') + '.png') });
  }
  const all = zoomFacts.flatMap(z => z.list.map(r => ({ zf: z.zf, ...r })));
  const orphan = all.filter(r => !r.inLabel);
  chk('I1 手绘景点图标全部并入景点文字标签', orphan.length === 0,
    'icons=' + all.length + ' orphan=' + JSON.stringify(orphan.slice(0, 3).map(r => r.name)));
  const notHas = all.filter(r => r.inLabel && !r.hascr);
  chk('I2 并入图标的标签带 hascr 标记', notHas.length === 0, 'bad=' + notHas.length);
  const notFirst = all.filter(r => r.inLabel && !r.first);
  chk('I3 图标是标签的首子元素（图标在左、文字在右）', notFirst.length === 0, 'bad=' + notFirst.length);
  const noAnchor = all.filter(r => r.ax === null);
  chk('I4 图标均带地面点锚点 iconAnchor', noAnchor.length === 0, 'bad=' + noAnchor.length);
  const offArr = all.filter(r => r.ax !== null).map(r => Math.hypot(r.cx - r.ax, r.cy - r.ay));
  const offMax = offArr.length ? Math.max(...offArr) : 999;
  chk('I5 图标圆心落在景点地面点上（偏移 ≤ 6px）', offMax <= 6,
    'max=' + offMax.toFixed(2) + 'px n=' + offArr.length + ' sample=' + JSON.stringify(offArr.slice(0, 5).map(v => +v.toFixed(2))));
  // 漂移：同一景点在三档缩放之间，图标相对地面点的偏移量必须恒定
  const bySpot = {};
  for (const r of all) { if (r.ax === null) continue; (bySpot[r.spot] = bySpot[r.spot] || []).push(r); }
  const spreads = [];
  for (const k in bySpot) {
    const g = bySpot[k];
    if (g.length < 2) continue;
    const dxs = g.map(r => r.cx - r.ax), dys = g.map(r => r.cy - r.ay);
    spreads.push({ spot: k, name: g[0].name, n: g.length, spread: Math.max(Math.max(...dxs) - Math.min(...dxs), Math.max(...dys) - Math.min(...dys)) });
  }
  const worstSpread = spreads.length ? Math.max(...spreads.map(s => s.spread)) : 999;
  chk('I6 图标不随页面放大漂移（三档缩放偏移量恒定 ≤ 2px）', worstSpread <= 2,
    'worst=' + worstSpread.toFixed(2) + 'px spots=' + spreads.length + ' sample=' + JSON.stringify(spreads.filter(s => s.spread > 0.5).slice(0, 3)));
  const sprite = zoomFacts.map(z => z.spriteImgs);
  chk('I7 不再残留 3D Sprite 图标层', sprite.every(n => n === 0), 'spriteImgs=' + JSON.stringify(sprite));
  const labelWid = all.map(r => r.labelW).filter(v => v > 0);
  chk('I8 图标标签同时含图标与文字（芯片宽度 > 图标宽度）',
    labelWid.length > 0 && labelWid.every(w => w > 36),
    'labelW=' + JSON.stringify([...new Set(labelWid)].slice(0, 6)));

  chk('Z1 页面无 JS 报错', errs.length === 0, errs.slice(0, 3).join(' | '));

  const summary = { pass: PASS, fail: FAIL, total: PASS + FAIL, city: cityPick, rows };
  fs.writeFileSync(path.join(ROOT, 'reports', 'n34_probe.json'), JSON.stringify(summary, null, 2));
  console.log('TOTAL=' + (PASS + FAIL) + ' PASS=' + PASS + ' FAIL=' + FAIL);
  await browser.close();
  process.exit(FAIL ? 1 : 0);
})().catch(e => { console.log('FATAL | ' + (e && e.stack ? e.stack : String(e))); process.exit(2); });
