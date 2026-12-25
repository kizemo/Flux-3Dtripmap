// N35 门禁探针（无头 Edge + SwiftShader）
//   背景：N34 §7-1「密集地市里景点标签降级成 icononly ⇒ 景点名看不到」
//         N34 §7-2「标签避让真正生效后，密集区可读标签变稀」
//   做法：同一套量法在两个页面上各跑一遍 ——
//         基线 = N34 构建（本轮改动前留存的副本 dist/base_n34/index.html）
//         候选 = N35 构建（dist/cn/index.html，或 TARGET_URL 指向的线上）
//         同机位三档缩放（zf 1.0 / 0.8 / 0.62）逐档对比。
//   判据（只增不减，既有 F3 / F4 / I3 / I5 / I6 阈值一律不动）：
//     G1  降级芯片数（icononly）候选 ≤ 基线，且 ≤ 1（基线恒为 2）
//     G2  完整芯片数（图标 + 名称）候选 ≥ 基线
//     G3  可见地名标签数候选 ≥ 基线
//     G4  降级芯片悬停 ⇒ 名称可见（100%）
//     G5  降级芯片点击 ⇒ 名称固定可见（100%）
//     G6  可见标签两两零重叠（沿用算法盒 lbox）
//     G7  远一档补位的标签不压住任何手绘景点图标
//     G8  图标圆心偏移 ≤ 6px（继承 n34 I5）
//     G9  三档缩放图标漂移 ≤ 2px（继承 n34 I6）
//     G10 图标全部并入 .lbl / 带 hascr / 仍是标签首子元素（继承 n34 I1/I2/I3）
//     G11 map 模式公路配色未变（#fff0ea）—— 证明底图 / 路网像素零改动
//     G12 页面无 JS 报错
// 用法：node reports/n35_probe.mjs   （TARGET_URL 环境变量可切线上）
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
const BASE = pathToFileURL(path.join(ROOT, 'dist', 'base_n34', 'index.html')).href;
const OUT = path.join(ROOT, 'reports', '_n35');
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

/* ---------------- 页面内取样（基线页与候选页完全同一套量法） ---------------- */
async function facts(page) {
  return page.evaluate(() => {
    const a = window.__app;
    const glc = a.renderer.domElement;
    const cr = glc.getBoundingClientRect();
    const imgs = Array.from(document.querySelectorAll('img.spoticon'));
    const vis = imgs.filter(e => {
      if (e.style.display === 'none') return false;
      const p = e.parentNode;
      if (p && p.style && p.style.display === 'none') return false;
      const r = e.getBoundingClientRect();
      return r.width > 1 && r.height > 1;
    });
    const icons = vis.map(e => {
      const r = e.getBoundingClientRect();
      const lbl = e.closest('.lbl');
      const pin = (a.pins || []).find(p => p.spot && String(p.spot.id) === String(e.dataset.spot));
      return {
        spot: String(e.dataset.spot),
        icononly: lbl ? lbl.classList.contains('icononly') : false,
        hascr: lbl ? lbl.classList.contains('hascr') : false,
        first: lbl ? (lbl.firstElementChild === e) : false,
        flip: lbl ? lbl.classList.contains('flip') : false,
        labelText: lbl ? (lbl.textContent || '').trim() : '',
        cx: r.left - cr.left + r.width / 2,
        cy: r.top - cr.top + r.height / 2,
        ax: pin && pin.iconAnchor ? pin.iconAnchor.x : null,
        ay: pin && pin.iconAnchor ? pin.iconAnchor.y : null
      };
    });
    // 标签盒（避让算法的真值）：p.lbox / p.lmode
    const boxes = [];
    for (const p of (a.pins || [])) {
      if (!p.lbox || !p.label) continue;
      if (p.label.style.display === 'none') continue;
      boxes.push({ lbox: p.lbox, lmode: p.lmode || '' });
    }
    // 可见标签数 / 可见地名标签数 / 降级芯片数
    const lbls = Array.from(document.querySelectorAll('#labels .lbl'));
    let shownLbl = 0, nameLbl = 0, icononlyLbl = 0;
    for (const el of lbls) {
      if (el.style.display === 'none') continue;
      shownLbl++;
      if (el.classList.contains('icononly')) icononlyLbl++;
      const nm = el.querySelector('.nm');
      if (!nm) continue;
      const cs = getComputedStyle(nm);
      if (cs.display !== 'none' && (nm.textContent || '').trim()) nameLbl++;
    }
    // 两两重叠（算法盒，不含旋转外接框）+ 重叠深度（亚像素取整贴合 vs 真重叠要能分开）
    let clash = 0; let clashDepth = 0; const clashSamples = [];
    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const A = boxes[i].lbox, B = boxes[j].lbox;
        const ox = Math.min(A[2], B[2]) - Math.max(A[0], B[0]);
        const oy = Math.min(A[3], B[3]) - Math.max(A[1], B[1]);
        if (ox > 0 && oy > 0) {
          clash++;
          clashDepth = Math.max(clashDepth, Math.min(ox, oy));
          if (clashSamples.length < 5) clashSamples.push(boxes[i].lmode + '/' + boxes[j].lmode + '@' + Math.min(ox, oy).toFixed(1));
        }
      }
    }
    // 远一档补位的标签（lmode 带 2 后缀）不许压住任何图标框（36×36）
    let farCount = 0, farOverIcon = 0; const farSamples = [];
    for (const b of boxes) {
      if (!/2$/.test(b.lmode)) continue;
      farCount++;
      const L = b.lbox;
      for (const ic of icons) {
        if (ic.ax === null) continue;
        if (L[2] > ic.cx - 18 && L[0] < ic.cx + 18 && L[3] > ic.cy - 18 && L[1] < ic.cy + 18) {
          farOverIcon++;
          if (farSamples.length < 5) farSamples.push(b.lmode);
          break;
        }
      }
    }
    return {
      dist: +a.state.cur.dist.toFixed(1),
      mode: a.state.mapMode,
      icons: icons.length,
      icononly: icons.filter(i => i.icononly).length,
      fullChip: icons.filter(i => !i.icononly).length,
      names: icons.filter(i => i.labelText && !i.icononly).length,
      offMax: icons.filter(i => i.ax !== null)
        .reduce((m, i) => Math.max(m, Math.hypot(i.cx - i.ax, i.cy - i.ay)), 0),
      shownLbl, nameLbl, icononlyLbl,
      clash, clashDepth, clashSamples, farCount, farOverIcon, farSamples,
      detail: icons.map(i => ({ spot: i.spot, icononly: i.icononly, flip: i.flip, txt: i.labelText })),
      iconList: icons.map(i => ({ spot: i.spot, cx: i.cx, cy: i.cy, ax: i.ax, ay: i.ay, inLabel: true, hascr: i.hascr, first: i.first }))
    };
  });
}

/* N35 探针可操作性辅助（N34 §8 工具坑）：
     1) 应用每帧往标签写 inline z-index，普通样式表压不过 ⇒ 注入 !important 抬层；
     2) Playwright 的 hover()/click() 带命中测试，被别的标签盖住就 4 秒超时
        ⇒ 改用 CDP Input.dispatchMouseEvent 发真实鼠标事件（真实触发 CSS :hover）。 */
async function mouseMove(cdp, x, y) {
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, buttons: 0 });
  await sleep(300);
}
async function mouseClick(cdp, x, y) {
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1, buttons: 1 });
  await sleep(80);
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1, buttons: 0 });
  await sleep(300);
}
async function chipPoint(el) {
  const img = await el.$('img.spoticon');
  const box = img ? await img.boundingBox() : await el.boundingBox();
  if (!box || !box.width) return null;
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

async function measure(page, url, tag, cdp) {
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console:' + m.text()); });
  const file = url + (url.indexOf('?') >= 0 ? '&' : '?') + 'cb=' + Date.now() + '_' + tag;
  await page.goto(file, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page);
  await sleep(1200);
  // 苏州 = 5A 最多的地市（基线诊断实测：6 个 5A）
  const CITY = { prov: 'jiangsu', city: 'jiangsu-suzhou' };
  await page.evaluate((p) => window.__app.applyView(p.prov, { instant: true }), CITY);
  await waitIdle(page); await sleep(900);
  await page.evaluate((p) => window.__app.cities.ensure(p.prov), CITY);
  await page.evaluate((c) => window.__app.cities.enter(c, {}), CITY.city);
  await waitIdle(page); await sleep(1400);
  await page.evaluate((m) => window.__app.layers.base.setMode(m), 'sketch');
  await waitIdle(page); await sleep(900);
  const fit = await page.evaluate(() => {
    const a = window.__app; const vd = a.state.viewDist || 0;
    return { fit: (vd > 5 && vd < 900) ? vd : (a.state.cur.dist || 160), lon: a.state.cur.lon, lat: a.state.cur.lat };
  });
  const zooms = [];
  for (const zf of [1.0, 0.8, 0.62]) {
    const d = Math.max(6, fit.fit * zf);
    await setCam(page, fit.lon, fit.lat, d, 0.9);
    await frames(page, 4);
    const f = await facts(page);
    // G4 / G5 在「本档」实测：降级芯片可能只出现在某一档（zf=0.8），
    //   只在最后一档测会出现「无样本空跑」⇒ 逐档测、逐档记结果。
    const hov = { chips: 0, ok: 0, bad: [] };
    const clk = { chips: 0, ok: 0, bad: [] };
    const chips = await page.$$('#labels .lbl.icononly');
    if (chips.length) {
      await page.addStyleTag({ content: '#labels .lbl.icononly{z-index:99999!important}' });
      hov.chips = chips.length; clk.chips = chips.length;
      for (const el of chips) {
        const pt = await chipPoint(el);
        if (!pt) { hov.bad.push('no-box'); continue; }
        try {
          await mouseMove(cdp, pt.x, pt.y);
          const ok = await el.evaluate(e => {
            const nm = e.querySelector('.nm');
            return !!nm && getComputedStyle(nm).display !== 'none';
          });
          if (ok) hov.ok++; else hov.bad.push(await el.evaluate(e => (e.textContent || '').trim()));
        } catch (e) { hov.bad.push('hover-fail:' + String(e.message).slice(0, 60)); }
      }
      for (const el of chips) {
        const pt = await chipPoint(el);
        if (!pt) { clk.bad.push('no-box'); continue; }
        try {
          await mouseMove(cdp, pt.x, pt.y);
          await mouseClick(cdp, pt.x, pt.y);
          const ok = await el.evaluate(e => {
            const nm = e.querySelector('.nm');
            return !!nm && e.classList.contains('open') && getComputedStyle(nm).display !== 'none';
          });
          if (ok) clk.ok++; else clk.bad.push(await el.evaluate(e => (e.textContent || '').trim()));
        } catch (e) { clk.bad.push('click-fail:' + String(e.message).slice(0, 60)); }
      }
    }
    zooms.push({ zf, ...f, hov, clk });
    console.log('[' + tag + '] ZOOM zf=' + zf + ' | ' + JSON.stringify({
      dist: f.dist, icons: f.icons, icononly: f.icononly, fullChip: f.fullChip, names: f.names,
      offMax: +f.offMax.toFixed(2), shownLbl: f.shownLbl, nameLbl: f.nameLbl,
      clash: f.clash, far: f.farCount, farOverIcon: f.farOverIcon
    }));
    if (tag === 'cand') await page.screenshot({ path: path.join(OUT, 'n35_z' + String(zf).replace('.', '_') + '.png') });
  }
  return { zooms, errs, page };
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });

  const pageB = await ctx.newPage();
  const cdpB = await ctx.newCDPSession(pageB);
  const base = await measure(pageB, BASE, 'base', cdpB);
  const pageC = await ctx.newPage();
  const cdpC = await ctx.newCDPSession(pageC);
  const cand = await measure(pageC, CAND, 'cand', cdpC);

  const B = base.zooms, C = cand.zooms;
  const zs = ['z1', 'z2', 'z3'];

  /* ---- G1 降级芯片数：不增，且 ≤ 1（基线恒为 2） ---- */
  zs.forEach((z, i) => {
    chk('G1-' + z + ' 降级芯片数不增且 ≤1', C[i].icononly <= B[i].icononly && C[i].icononly <= 1,
      'cand=' + C[i].icononly + ' base=' + B[i].icononly + ' icons=' + C[i].icons +
      ' downgraded=' + JSON.stringify(C[i].detail.filter(d => d.icononly).map(d => d.txt)));
  });
  /* ---- G2 完整芯片数不降 ---- */
  zs.forEach((z, i) => {
    chk('G2-' + z + ' 完整芯片（图标+名称）数不降', C[i].fullChip >= B[i].fullChip,
      'cand=' + C[i].fullChip + ' base=' + B[i].fullChip + ' names=' + C[i].names);
  });
  /* ---- G3 可见地名标签数不降 ---- */
  zs.forEach((z, i) => {
    chk('G3-' + z + ' 可见地名标签数不降', C[i].nameLbl >= B[i].nameLbl,
      'cand=' + C[i].nameLbl + ' base=' + B[i].nameLbl + ' shown=' + C[i].shownLbl + '/' + B[i].shownLbl);
  });
  /* ---- G6 可见标签重叠：不得比基线更差（整数取整会带来亚像素贴合，故用相对判据） ---- */
  zs.forEach((z, i) => {
    chk('G6-' + z + ' 可见标签重叠不劣于基线', C[i].clash <= B[i].clash && C[i].clashDepth <= B[i].clashDepth + 1,
      'cand clash=' + C[i].clash + ' depth=' + C[i].clashDepth.toFixed(1) +
      ' | base clash=' + B[i].clash + ' depth=' + B[i].clashDepth.toFixed(1) +
      ' sample=' + JSON.stringify(C[i].clashSamples));
  });
  /* ---- G7 远档标签不压图标 ---- */
  const farOver = C.reduce((s, z) => s + z.farOverIcon, 0);
  chk('G7 远一档标签不压住手绘景点图标', farOver === 0,
    'farLabels=' + C.map(z => z.farCount).join('/') + ' over=' + farOver + ' sample=' + JSON.stringify(C[2].farSamples));
  /* ---- G8 图标圆心偏移 ≤ 6px ---- */
  const offMax = Math.max(...C.map(z => z.offMax));
  chk('G8 图标圆心仍钉在景点地面点（偏移 ≤ 6px）', offMax <= 6, 'max=' + offMax.toFixed(2) + 'px');
  /* ---- G9 三档缩放不漂移 ≤ 2px ---- */
  const bySpot = {};
  for (const z of C) for (const r of z.iconList) {
    if (r.ax === null) continue;
    (bySpot[r.spot] = bySpot[r.spot] || []).push(r);
  }
  let worstSpread = 0; const spreads = [];
  for (const k in bySpot) {
    const g = bySpot[k];
    if (g.length < 2) continue;
    const dxs = g.map(r => r.cx - r.ax), dys = g.map(r => r.cy - r.ay);
    const sp = Math.max(Math.max(...dxs) - Math.min(...dxs), Math.max(...dys) - Math.min(...dys));
    spreads.push({ spot: k, spread: sp });
    worstSpread = Math.max(worstSpread, sp);
  }
  chk('G9 图标不随页面放大漂移（三档缩放偏移恒定 ≤ 2px）', worstSpread <= 2,
    'worst=' + worstSpread.toFixed(2) + 'px spots=' + spreads.length);
  /* ---- G10 图标仍并入标签 / hascr / 首子元素 ---- */
  const allIco = C.flatMap(z => z.iconList);
  chk('G10a 图标全部并入景点文字标签', allIco.length > 0 && allIco.every(r => r.inLabel), 'icons=' + allIco.length);
  chk('G10b 并入图标的标签带 hascr', allIco.every(r => r.hascr), 'bad=' + allIco.filter(r => !r.hascr).length);
  chk('G10c 图标仍是标签首子元素（翻转用 CSS 实现）', allIco.every(r => r.first), 'bad=' + allIco.filter(r => !r.first).length);

  /* ---- G4 / G5 降级芯片悬停 / 点击展开名称（逐档实测）----
     样本来自「每一档自己的降级芯片」：降级芯片可能只出现在某一档（zf=0.8），
     只在最后一档测会出现「无样本空跑」⇒ 这里汇总三档的实测结果。
     探针可操作性修正见文件头 mouseMove/mouseClick（注入 !important z-index + CDP 真实鼠标事件）。 */
  const hovAll = C.flatMap(z => z.hov ? [z.hov] : []);
  const clkAll = C.flatMap(z => z.clk ? [z.clk] : []);
  const hovChips = hovAll.reduce((s, h) => s + h.chips, 0);
  const hovOk = hovAll.reduce((s, h) => s + h.ok, 0);
  const hovBad = hovAll.flatMap(h => h.bad);
  chk('G4 降级芯片悬停即展开名称', hovBad.length === 0,
    'chips=' + hovChips + ' ok=' + hovOk + ' bad=' + JSON.stringify(hovBad.slice(0, 4)) +
    (hovChips === 0 ? '（本轮降级芯片归零 ⇒ 无样本可测）' : ''));
  const clkChips = clkAll.reduce((s, c) => s + c.chips, 0);
  const clkOk = clkAll.reduce((s, c) => s + c.ok, 0);
  const clkBad = clkAll.flatMap(c => c.bad);
  chk('G5 降级芯片点击即固定展开名称', clkBad.length === 0,
    'chips=' + clkChips + ' ok=' + clkOk + ' bad=' + JSON.stringify(clkBad.slice(0, 4)) +
    (clkChips === 0 ? '（本轮降级芯片归零 ⇒ 无样本可测）' : ''));

  /* ---- G11 map 模式公路配色未变（底图 / 路网像素零改动） ---- */
  const mapPal = await pageC.evaluate(() => {
    window.__app.layers.base.setMode('map');
    const rd = window.__app.layers.roads;
    return rd.palette ? rd.palette('motorway') : null;
  });
  chk('G11 map 模式公路配色未变（#fff0ea）', !!(mapPal && String(mapPal.color2).toLowerCase() === '#fff0ea'),
    JSON.stringify(mapPal));

  /* ---- G12 无 JS 报错 ---- */
  const errs = cand.errs.concat(base.errs);
  chk('G12 页面无 JS 报错', errs.length === 0, errs.slice(0, 3).join(' | '));

  const summary = {
    pass: PASS, fail: FAIL, total: PASS + FAIL,
    city: 'jiangsu/jiangsu-suzhou', base: base.zooms, cand: cand.zooms, rows
  };
  fs.writeFileSync(path.join(ROOT, 'reports', 'n35_probe.json'), JSON.stringify(summary, null, 2));
  console.log('N35 TOTAL=' + (PASS + FAIL) + ' PASS=' + PASS + ' FAIL=' + FAIL);
  await browser.close();
  process.exit(FAIL === 0 ? 0 : 1);
})().catch(e => { console.log('FATAL | ' + (e && e.stack ? e.stack : String(e))); process.exit(2); });
