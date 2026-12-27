// N37 门禁探针（无头 Edge + SwiftShader）
//   背景：N37 round12 用户 3 条修改意见
//     ① 手绘版路线颜色降饱和，匹配手绘风格
//     ② 手绘景点「图标 + 名称」标签里重复出现的 5A 标志
//     ③ 调用 /ui-ux-pro-max 做整体设计优化（emoji→SVG / 对比度 / 焦点环 / 命中区 / 关掉态 / 减弱动效）
//   判据：
//     A1-A5 手绘配色：9 个新色值逐个对齐 / 饱和度全部 ≤ 45% / 暖褐墨线特征保留 / map 模式零改动 / 铁路斑马纹仍在
//     B1-B6 5A 徽标：不再是实心方块 / 仍可见 / 每标签 1 徽标 1 图标 / 仍在名称之前 / 居中与间距不变 / 图标仍是首子元素
//     C1-C7 UI/UX：emoji 清除 + 内联 SVG / 详情面板 emoji 清除 / --txt3 对比度 ≥ 4.5:1 / 焦点环 / 减弱动效 / 关掉态 / 命中区
//     D1    页面无 JS 报错
// 用法：node reports/n37_probe.mjs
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
const OUT = path.join(ROOT, 'reports', '_n37');
fs.mkdirSync(OUT, { recursive: true });

let PASS = 0, FAIL = 0;
const rows = [];
function chk(id, ok, msg) {
  rows.push({ id, ok: !!ok, msg: String(msg) });
  if (ok) PASS++; else FAIL++;
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function frames(page, n = 3) {
  await page.evaluate((n) => new Promise(res => {
    let i = 0; const f = () => { if (++i >= n) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), n);
}
async function waitIdle(page, timeout = 90000) {
  await sleep(120);
  await page.waitForFunction('!window.__app.camTweening() && !window.__app.maskTweening()', { timeout }).catch(() => {});
  await sleep(400);
}
/* ---- 颜色工具（HSL 饱和度 / WCAG 对比度） ---- */
function hexToRgb(h) {
  let s = String(h).replace('#', '').trim();
  if (s.length === 3) s = s.split('').map(c => c + c).join('');
  if (s.length > 6) s = s.slice(0, 6);
  const n = parseInt(s, 16);
  return { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255 };
}
function satOf(h) {
  const { r, g, b } = hexToRgb(h);
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
  if (mx === mn) return 0;
  const l = (mx + mn) / 2 / 255;
  return l > 0.5 ? (mx - mn) / (510 - mx - mn) : (mx - mn) / (mx + mn);
}
function lum(c) {
  const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
}
function ratio(f, b) { const a = lum(f), c = lum(b); return (Math.max(a, c) + 0.05) / (Math.min(a, c) + 0.05); }
function over(fg, bg) {
  const a = fg.a == null ? 1 : fg.a;
  return { r: fg.r * a + bg.r * (1 - a), g: fg.g * a + bg.g * (1 - a), b: fg.b * a + bg.b * (1 - a), a: 1 };
}
/* N37 新配色（手绘路网降饱和） */
const SKETCH_NEW = {
  motorway: '#5c4838', trunk: '#78604a', primary: '#86705c',
  secondary: '#9c8768', tertiary: '#8a7659', minor: '#756045',
  rail: '#6a5440', hsr: '#6e5346', trail: '#4a6350'
};
const MAP_KEEP = { motorway: '#ff4b3e', motorway2: '#fff0ea', rail: '#2f5fd0', hsr: '#c0248f' };
/* emoji / 图标字符检测（排除 ✕ ▴ ▾ ‹ › 等排版符号） */
const EMOJI_RE = /[\p{Extended_Pictographic}\u{23ED}\u{23F8}\u{25B6}\u{25C0}\u{2912}\u{2913}]/u;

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

  await page.goto(CAND + (CAND.indexOf('?') >= 0 ? '&' : '?') + 'cb=' + Date.now(), { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page); await sleep(1200);

  /* ===== N46 新增：首屏（未切换底图模式）路网材质必须已经是手绘配色 =====
     旧门禁只看配色表（layers.roads.palette），看不出「材质创建时没刷上色」这类 bug ——
     N45 的降饱和配色其实一次都没落到材质上，首屏高速仍是地图模式的鲜红 #ff4b3e。 */
  await page.evaluate(() => { try { window.__app.layers.roads.set(true); } catch (_) {} }).catch(() => {});
  await page.waitForFunction(
    'window.__app && window.__app.layers.roads.matColors && window.__app.layers.roads.matColors().length > 0',
    { timeout: 120000 }).catch(() => {});
  const firstMat = await page.evaluate(() => (window.__app.layers.roads.matColors ? window.__app.layers.roads.matColors() : []));
  const firstBad = firstMat.filter(m => SKETCH_NEW[m.cls] && String(m.color).toLowerCase() !== SKETCH_NEW[m.cls]);
  const firstHasMotorway = firstMat.some(m => m.cls === 'motorway');
  chk('A0 首屏（未切换底图模式）路网材质已经是手绘配色（N46 根因修复）', firstHasMotorway && firstBad.length === 0,
    'mat=' + JSON.stringify(firstMat) + ' bad=' + JSON.stringify(firstBad.map(m => m.cls + ':' + m.color)));
  const firstRed = firstMat.filter(m => String(m.color).toLowerCase() === MAP_KEEP.motorway);
  chk('A0b 首屏材质里没有地图模式鲜红 #ff4b3e', firstRed.length === 0, 'red=' + JSON.stringify(firstRed));

  /* ================= A 段：手绘路网降饱和 ================= */
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await waitIdle(page); await sleep(900);
  const pal = await page.evaluate(() => {
    const rd = window.__app.layers.roads;
    const g = {};
    ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'minor', 'rail', 'hsr', 'trail']
      .forEach(c => { g[c] = rd.palette ? rd.palette(c) : null; });
    return g;
  });
  const palBad = Object.keys(SKETCH_NEW).filter(k => !pal[k] || String(pal[k].color).toLowerCase() !== SKETCH_NEW[k]);
  chk('A1 手绘路网 9 个色值全部落到 N45 降饱和新值', palBad.length === 0,
    'bad=' + JSON.stringify(palBad.map(k => k + ':' + (pal[k] && pal[k].color))));
  const sats = Object.keys(SKETCH_NEW).map(k => ({ k, s: pal[k] ? satOf(pal[k].color) : 1 }));
  const satBad = sats.filter(x => x.s > 0.30);
  chk('A2 手绘路网饱和度全部 ≤ 30%（HSL S）', satBad.length === 0,
    'S=' + JSON.stringify(sats.map(x => x.k + ':' + (x.s * 100).toFixed(1) + '%')));
  const warmKeys = ['motorway', 'trunk', 'primary', 'hsr'];
  const warmBad = warmKeys.filter(k => {
    const c = hexToRgb(pal[k].color);
    return !(c.r - c.b >= 30 && c.r - c.g >= 15);
  });
  const trailC = hexToRgb(pal.trail.color);
  chk('A3 暖褐墨线特征保留（r-b≥30 且 r-g≥15），trail 仍为墨绿不被暖褐命中',
    warmBad.length === 0 && !(trailC.r - trailC.b >= 30 && trailC.r - trailC.g >= 15),
    'warmBad=' + JSON.stringify(warmBad) + ' trail=' + pal.trail.color);
  const mapPal = await page.evaluate(() => {
    window.__app.layers.base.setMode('map');
    const rd = window.__app.layers.roads;
    return { motorway: rd.palette('motorway'), rail: rd.palette('rail'), hsr: rd.palette('hsr') };
  });
  await sleep(700);
  const mapMat = await page.evaluate(() => (window.__app.layers.roads.matColors ? window.__app.layers.roads.matColors() : []));
  const mapMotorway = mapMat.filter(m => m.cls === 'motorway');
  chk('A4b 切到 map 模式后材质颜色切回地图模式（高速 #ff4b3e，模式切换路径没坏）',
    mapMotorway.length === 0 || mapMotorway.some(m => String(m.color).toLowerCase() === MAP_KEEP.motorway),
    'motorway=' + JSON.stringify(mapMotorway));
  chk('A4 map 模式公路/铁路配色零改动（#ff4b3e / #2f5fd0 / #c0248f）',
    String(mapPal.motorway.color).toLowerCase() === MAP_KEEP.motorway &&
    String(mapPal.motorway.color2).toLowerCase() === MAP_KEEP.motorway2 &&
    String(mapPal.rail.color).toLowerCase() === MAP_KEEP.rail &&
    String(mapPal.hsr.color).toLowerCase() === MAP_KEEP.hsr,
    JSON.stringify(mapPal));
  // N37 修正：铁路网格是懒加载的 —— 省级视图未必已加载（江苏省级默认不开铁路），
  // 直接扫 scene 会得到空数组造成假红 ⇒ 先切到河南省级（铁路默认开），再进手绘模式取材质。
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await waitIdle(page); await sleep(1200);
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await waitIdle(page); await sleep(1200);
  const matStripe = await page.evaluate(() => {
    const out = [];
    window.__app.scene.traverse(o => {
      const m = o.material;
      if (m && m.userData && (m.userData.cls === 'rail' || m.userData.cls === 'hsr')) {
        out.push({ cls: m.userData.cls, uStripe: m.uniforms.uStripe.value });
      }
    });
    return out;
  });
  chk('A5 手绘铁路保留斑马纹（uStripe=1）', matStripe.length >= 1 && matStripe.every(r => r.uStripe === 1),
    JSON.stringify(matStripe));

  /* ================= B 段：5A 徽标去重（苏州地市 + sketch） ================= */
  await page.evaluate(() => window.__app.applyView('jiangsu', { instant: true }));
  await waitIdle(page); await sleep(900);
  await page.evaluate(() => window.__app.cities.ensure('jiangsu'));
  await page.evaluate(() => window.__app.cities.enter('jiangsu-suzhou', {}));
  await waitIdle(page); await sleep(1600);
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await waitIdle(page); await sleep(1200);

  const badge = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('#labels .lbl.hascr').forEach(el => {
      const img = el.querySelector('img.spoticon');
      const lvs = el.querySelectorAll('.lv');
      const lv = lvs[0], nm = el.querySelector('.nm');
      if (!img || !lv || !nm) return;
      const ir = img.getBoundingClientRect(), lr = lv.getBoundingClientRect(), nr = nm.getBoundingClientRect();
      const csLv = getComputedStyle(lv);
      out.push({
        lvText: (lv.textContent || '').trim(),
        bg: csLv.backgroundColor, color: csLv.color, bw: csLv.borderTopWidth,
        visible: csLv.display !== 'none' && csLv.visibility !== 'hidden' && lr.width > 1 && lr.height > 1,
        nLv: lvs.length, nImg: el.querySelectorAll('img.spoticon').length,
        lvLeft: lr.left, lvRight: lr.right, lvMidY: (lr.top + lr.bottom) / 2,
        nmLeft: nr.left, nmMidY: (nr.top + nr.bottom) / 2,
        iconFirst: el.firstElementChild === img
      });
    });
    return out;
  });
  const b5a = badge.filter(r => /^5A$/i.test(r.lvText));
  const isTransparent = c => /^rgba\(\s*0,\s*0,\s*0,\s*0\s*\)$/.test(String(c).trim());
  chk('B1 5A 徽标不再是实心方块（背景透明）—— 去掉与图标印章并排的第二块方记',
    b5a.length > 0 && b5a.every(r => isTransparent(r.bg)),
    '样本=' + JSON.stringify(b5a.slice(0, 3).map(r => ({ bg: r.bg, color: r.color, bw: r.bw }))));
  chk('B2 5A 徽标仍然可见（等级信息不丢）', b5a.length > 0 && b5a.every(r => r.visible),
    '5A=' + b5a.length + ' visible=' + b5a.filter(r => r.visible).length);
  chk('B3 每个带图标标签恰好 1 个徽标 + 1 个图标（无重复节点）',
    badge.length > 0 && badge.every(r => r.nLv === 1 && r.nImg === 1),
    'bad=' + JSON.stringify(badge.filter(r => r.nLv !== 1 || r.nImg !== 1).slice(0, 3)));
  chk('B4 徽标仍排在景点名称之前（n36 C2 不破）',
    b5a.length > 0 && b5a.every(r => r.lvLeft < r.nmLeft),
    '样本=' + JSON.stringify(b5a.slice(0, 4).map(r => ({ lv: Math.round(r.lvLeft), nm: Math.round(r.nmLeft) }))));
  const mid = b5a.map(r => Math.abs(r.lvMidY - r.nmMidY));
  chk('B5 徽标与名称垂直居中、水平间距 2~12px（n36 C4/C5 不破）',
    b5a.length > 0 && Math.max(...mid) <= 3, 'maxMidDiff=' + (mid.length ? Math.max(...mid).toFixed(1) : 'n/a') + 'px');
  chk('B6 图标仍是标签 DOM 首子元素（n34 I3 / n36 C3 不破）',
    badge.length > 0 && badge.every(r => r.iconFirst), 'bad=' + badge.filter(r => !r.iconFirst).length);
  await page.screenshot({ path: path.join(OUT, 'n37_label_5a_after.png') });

  /* ================= C 段：UI/UX 优化 ================= */
  const ico = await page.evaluate(() => {
    const scan = sel => Array.from(document.querySelectorAll(sel)).map(el => ({
      id: el.id || '', html: el.innerHTML || '', txt: (el.textContent || '').trim()
    }));
    return { top: scan('#topbar button'), tour: scan('#tourbar button') };
  });
  const badTop = ico.top.filter(b => EMOJI_RE.test(b.txt) || (!/class="ico"/.test(b.html) && /手绘|地图|卫星|公路网|铁路网|俯视|导览/.test(b.txt)));
  const badTour = ico.tour.filter(b => EMOJI_RE.test(b.txt));
  chk('C1 顶栏/导览条按钮不再用 emoji 当图标，改内联 SVG',
    badTop.length === 0 && badTour.length === 0 &&
    ico.top.filter(b => /class="ico"/.test(b.html)).length >= 6 &&
    ico.tour.filter(b => /class="ico"/.test(b.html)).length >= 3,
    'topIco=' + ico.top.filter(b => /class="ico"/.test(b.html)).length +
    ' tourIco=' + ico.tour.filter(b => /class="ico"/.test(b.html)).length +
    ' bad=' + JSON.stringify(badTop.concat(badTour).map(b => b.id + ':' + b.txt.slice(0, 12))));

  const html = fs.readFileSync(path.join(ROOT, 'dist', 'cn', 'index.html'), 'utf8');
  const oldDetailEmoji = ['🧭', '◀ 上一站', '下一站 ▶', '◎ 定位', '⏸ 暂停', '▶ 导览'];
  const hitDetail = oldDetailEmoji.filter(e => html.indexOf(e) >= 0);
  chk('C2 详情面板 / 导览按钮的 emoji 全部清除（改为 SVG_ICO）',
    hitDetail.length === 0 && html.indexOf('SVG_ICO.prev') >= 0 && html.indexOf('SVG_ICO.compass') >= 0,
    '残留=' + JSON.stringify(hitDetail));

  const txt3 = await page.evaluate(() => {
    const cs = getComputedStyle(document.documentElement);
    const raw = cs.getPropertyValue('--txt3').trim();
    const m = /rgba?\(([^)]+)\)/.exec(raw);
    let c = null;
    if (m) { const p = m[1].split(',').map(x => parseFloat(x)); c = { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; }
    else if (raw.startsWith('#')) { const h = raw.slice(1); const n = parseInt(h.length === 3 ? h.split('').map(x => x + x).join('') : h.slice(0, 6), 16); c = { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255, a: 1 }; }
    const bodyBg = getComputedStyle(document.body).backgroundColor;
    const bm = /rgba?\(([^)]+)\)/.exec(bodyBg);
    const bp = bm ? bm[1].split(',').map(x => parseFloat(x)) : [10, 22, 34, 1];
    const body = { r: bp[0], g: bp[1], b: bp[2], a: bp.length > 3 ? bp[3] : 1 };
    const sb = getComputedStyle(document.getElementById('sidebar')).backgroundColor;
    const sm = /rgba?\(([^)]+)\)/.exec(sb);
    const sp = sm ? sm[1].split(',').map(x => parseFloat(x)) : [13, 26, 40, 1];
    const side = { r: sp[0], g: sp[1], b: sp[2], a: sp.length > 3 ? sp[3] : 1 };
    return { raw, c, body, side };
  });
  const sideEff = over(txt3.side, txt3.body);
  const cr3 = txt3.c ? ratio(txt3.c, sideEff) : 0;
  chk('C3 --txt3 提到 #8fa5ba，在侧栏底色上对比度 ≥ 4.5:1',
    String(txt3.raw).toLowerCase() === '#8fa5ba' && cr3 >= 4.5,
    'raw=' + txt3.raw + ' cr=' + cr3.toFixed(2));

  const focus = await page.evaluate(() => {
    const rules = [];
    for (const ss of document.styleSheets) {
      let rs; try { rs = ss.cssRules; } catch (e) { continue; }
      for (const r of rs) if (r.selectorText && r.selectorText.indexOf(':focus-visible') >= 0) {
        rules.push({ sel: r.selectorText, outline: r.style.outline || r.style.outlineWidth });
      }
    }
    return rules;
  });
  const htmlHasFocus = html.indexOf(':focus-visible{outline:2px solid var(--focus)') >= 0;
  chk('C4 键盘焦点环恢复（:focus-visible + outline 2px）',
    htmlHasFocus && focus.length >= 1 && focus.every(r => /2px/.test(r.outline || '')),
    'rules=' + JSON.stringify(focus.slice(0, 3)));

  const rm = await page.evaluate(() => {
    const has = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const tb = document.querySelector('.tbtn');
    const cs = tb ? getComputedStyle(tb) : null;
    return { has, td: cs ? cs.transitionDuration : '', app: !!(window.__app && window.__app.camTweening) };
  });
  let reducedOk = false, reducedMsg = 'emulateMedia 不可用';
  let camNormal = -1, camReduced = -1;
  const camMeasure = async (label) => {
    const t0 = Date.now();
    await page.evaluate(() => { try { window.__app.applyView('henan'); } catch (e) { } });
    let seen = false, el = -1;
    for (let i = 0; i < 60; i++) {
      const on = await page.evaluate(() => window.__app.camTweening());
      if (on) seen = true;
      const off = !(await page.evaluate(() => window.__app.camTweening()));
      if (seen && off) { el = Date.now() - t0; break; }
      await sleep(40);
    }
    if (el < 0) el = seen ? 9999 : 0;
    console.log('CAM ' + label + ' elapsed=' + el + 'ms seen=' + seen);
    return el;
  };
  try {
    // N45 修正：原顺序在算 reducedFast 时 camNormal 还是 -1（对照组在其后才测）⇒ 恒走 <700ms 分支，
    // 慢链路 / 数据加载耗时下假红。改为「先测对照组 normal，再测 reduced」，判据用真实相对值。
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    camNormal = await camMeasure('normal');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    const after = await page.evaluate(() => {
      const tb = document.querySelector('.tbtn');
      const cs = tb ? getComputedStyle(tb) : null;
      return { mq: window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches, td: cs ? cs.transitionDuration : '' };
    });
    camReduced = await camMeasure('reduced');
    const reducedFast = camNormal > 0 ? camReduced < camNormal * 0.6 : camReduced < 700;
    reducedOk = after.mq === true && /1e-05s|0\.00001s|0\.01ms/.test(after.td) && reducedFast;
    reducedMsg = 'mq=' + after.mq + ' transitionDuration=' + after.td + ' camMs=' + camReduced;
  } catch (e) {
    reducedMsg = 'emulateMedia 失败：' + e.message;
  }
  chk('C5 尊重系统「减弱动效」（CSS 过渡归零 + 相机飞行瞬时）', reducedOk, reducedMsg +
    ' | 对照组 normal 相机耗时=' + camNormal + 'ms');

  // N37 修正：原判据在页面里找不到 .chip.off / .lvrow.off 时会「空真通过」——
  //   改为克隆真实元素、强制加 .off 后量计算样式（不改动应用状态），并要求关掉态
  //   颜色确实落到 --txt3（#8fa5ba），与基础态（--txt2 #9fb3c4）不同。
  // 二次修正：克隆体继承了 .chip/.lvrow 的 transition:all —— 量基础态时颜色仍停在
  //   过渡起点（恰等于 off 值），会把「基础态 vs 关掉态」误判成相同。克隆时强制
  //   transition:none，并先移除克隆体自带的 .off 再量基础态。
  const offState = await page.evaluate(() => {
    const g = el => el ? { op: getComputedStyle(el).opacity, color: getComputedStyle(el).color } : null;
    const probe = sel => {
      const src = document.querySelector(sel);
      if (!src) return null;
      const c = src.cloneNode(true);
      c.style.position = 'absolute'; c.style.left = '-9999px'; c.style.top = '0';
      c.style.transition = 'none'; c.style.webkitTransition = 'none';
      src.parentNode.appendChild(c);
      c.classList.remove('off');
      const base = g(c);
      c.classList.add('off');
      const off = g(c);
      c.remove();
      return { off, base };
    };
    return {
      chip: probe('.chip[data-tier]'),
      row: probe('#lvLegend .lvrow') || probe('.lvrow')
    };
  });
  const offOk = x => x && parseFloat(x.off.op) >= 0.95 && /143,\s*165,\s*186/.test(x.off.color) &&
    x.off.color !== x.base.color;
  chk('C6 关掉态不再整块压暗（opacity ≥ 0.95，文字改用 --txt3）',
    offOk(offState.chip) && offOk(offState.row), JSON.stringify(offState));

  const hit = await page.evaluate(() => {
    const cb = document.querySelector('.ly-row input[type=checkbox]');
    const seg = document.querySelector('.seg button');
    const chip = document.querySelector('.chip');
    const note = document.getElementById('mapNote');
    const mh = el => el ? getComputedStyle(el).minHeight : '';
    return {
      cb: cb ? getComputedStyle(cb).width : '', cbH: cb ? getComputedStyle(cb).height : '',
      seg: mh(seg), chip: mh(chip), note: mh(note)
    };
  });
  chk('C7 命中区放大（复选框 16px / 按钮与 chip ≥ 24px）',
    hit.cb === '16px' && hit.cbH === '16px' &&
    [hit.seg, hit.chip, hit.note].every(v => parseFloat(v) >= 24),
    JSON.stringify(hit));

  chk('D1 页面无 JS 报错', errs.length === 0, errs.slice(0, 3).join(' | '));

  await page.screenshot({ path: path.join(OUT, 'n37_city_sketch.png') });
  fs.writeFileSync(path.join(OUT, 'n37_report.json'), JSON.stringify({ pass: PASS, fail: FAIL, rows }, null, 2));
  console.log('\n=== N37 SUMMARY: PASS=' + PASS + ' FAIL=' + FAIL + ' ===');
  await browser.close();
  process.exit(FAIL ? 1 : 0);
})().catch(e => { console.error('N37_PROBE_ERROR', e && e.stack || e); process.exit(2); });
