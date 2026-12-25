// N36 门禁探针（无头 Edge + SwiftShader）
//   背景：N36 round11 用户 4 条修改意见
//     ① 顶栏「公路网」右侧新增「铁路网」按钮（点击切换铁路网显示 / 隐藏）
//     ② 铁路网样式改造：普通地图式「斑马纹」；不同铁路不同配色；手绘铁路保留斑马纹但改手绘风配色
//     ③ 5A 景点标签「手绘图标 + 5A + 名称」排版：5A 放到名称前面，整体协调、对齐
//     ④ 省级地图不再显示「高速」字样以及路名
//   判据：
//     A1-A4 顶栏按钮：存在 / 位置在「公路网」右侧 / 状态同步 / 点击切换铁路 / 不误动公路网
//     B1-B3 配色：map 模式普速=深蓝、高铁=品红（两色不同）；sketch 模式=墨褐/砖红（去品红）；公路配色零改动
//     B4-B6 斑马纹：材质 uStripe=1（公路 uStripe=0）+ 像素级 A/B 对比（条纹真的画出来了）+ 图例色条是斑马纹
//     C1-C5 5A 标签：徽标可见 / 徽标在名称之前（正排 + 文字在左两种朝向）/ 图标仍是首子元素 / 垂直居中
//     D1-D4 路名：省级视图一条路名都不画（含「高速」泛称）/ 地市视图仍画真实路名 / 概览态不变
//     E1    页面无 JS 报错
// 用法：node reports/n36_probe.mjs   （TARGET_URL 环境变量可切线上）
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
const OUT = path.join(ROOT, 'reports', '_n36');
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

/* ---------------- 像素分析页（把截图当图片读进 canvas 做比较） ---------------- */
async function makeAnalyzer(ctx) {
  const p = await ctx.newPage();
  await p.goto('about:blank');
  return p;
}
async function analyzePixels(an, imgA, imgB, picks, colA, colB) {
  const b64a = imgA.toString('base64'), b64b = imgB.toString('base64');
  return await an.evaluate(async ([a, b, pk, ca, cb]) => {
    const load = (s) => new Promise((res, rej) => {
      const im = new Image(); im.onload = () => res(im); im.onerror = () => rej(new Error('img'));
      im.src = 'data:image/png;base64,' + s;
    });
    const [ia, ib] = await Promise.all([load(a), load(b)]);
    const c = document.createElement('canvas'); c.width = ia.width; c.height = ia.height;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(ia, 0, 0); const da = g.getImageData(0, 0, c.width, c.height).data;
    g.clearRect(0, 0, c.width, c.height);
    g.drawImage(ib, 0, 0); const db = g.getImageData(0, 0, c.width, c.height).data;
    let diff = 0;
    for (let i = 0; i < da.length; i += 4) {
      if (Math.abs(da[i] - db[i]) > 8 || Math.abs(da[i + 1] - db[i + 1]) > 8 || Math.abs(da[i + 2] - db[i + 2]) > 8) diff++;
    }
    const px = (d, x, y) => {
      const xi = Math.round(x), yi = Math.round(y);
      if (xi < 0 || yi < 0 || xi >= c.width || yi >= c.height) return null;
      const o = (yi * c.width + xi) * 4;
      return [d[o], d[o + 1], d[o + 2]];
    };
    const rgb = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
    const C1 = rgb(ca), C2 = rgb(cb);
    const dist = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
    // 沿铁路方向走一遍：斑马纹条带垂直于铁路方向 ⇒ 沿方向走会「亮带 / 暗带」交替
    //   判据用「开斑马纹帧 vs 关斑马纹帧」的像素差：亮带像素会变、暗带像素不变 ⇒ 沿线差值序列应交替
    const out = [];
    for (const k of pk) {
      const seq = [];
      let diffSteps = 0, dark = 0, light = 0;
      for (let t = -18; t <= 18; t += 0.5) {
        const bx = k.x + k.dx * t, by = k.y + k.dy * t;
        let isDiff = false, d1 = 1e9, d2 = 1e9;
        for (let o = -2; o <= 2; o++) {
          const px2 = px(da, bx - k.dy * o, by + k.dx * o);
          const pb2 = px(db, bx - k.dy * o, by + k.dx * o);
          if (!px2 || !pb2) continue;
          if (Math.abs(px2[0] - pb2[0]) > 8 || Math.abs(px2[1] - pb2[1]) > 8 || Math.abs(px2[2] - pb2[2]) > 8) isDiff = true;
          d1 = Math.min(d1, dist(px2, C1)); d2 = Math.min(d2, dist(px2, C2));
        }
        if (isDiff) diffSteps++;
        if (d1 < 110) dark++;
        if (d2 < 110) light++;
        seq.push(isDiff ? 1 : 0);
      }
      let trans = 0, last = null;
      for (const s of seq) { if (last !== null && s !== last) trans++; last = s; }
      out.push({ x: Math.round(k.x), y: Math.round(k.y), trans, dark, light, diffSteps });
    }
    return { diff, w: c.width, h: c.height, picks: out };
  }, [b64a, b64b, picks, colA, colB]);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const an = await makeAnalyzer(ctx);
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e.message)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console:' + m.text()); });

  await page.goto(CAND + (CAND.indexOf('?') >= 0 ? '&' : '?') + 'cb=' + Date.now(), { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY === true', { timeout: 180000 });
  await waitIdle(page); await sleep(1200);

  /* ================= A 顶栏「铁路网」按钮 ================= */
  const bar0 = await page.evaluate(() => {
    const rb = document.getElementById('railBtn'), road = document.getElementById('roadBtn');
    if (!rb) return { exists: false };
    const tbs = Array.from(document.querySelectorAll('#topbar .tbtn')).map(b => b.id || (b.textContent || '').trim());
    return {
      exists: true, text: (rb.textContent || '').trim(), cls: rb.className, on: rb.classList.contains('on'),
      afterRoad: road ? (road.compareDocumentPosition(rb) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0 : false,
      railOn: window.__app.layers.rail.on(), roadOn: window.__app.state.roadOn,
      tbs, legendCb: document.getElementById('lyRail') ? document.getElementById('lyRail').checked : null
    };
  });
  chk('A1 顶栏存在「铁路网」按钮，且排在「公路网」右侧', bar0.exists && /铁路网/.test(bar0.text) && bar0.afterRoad,
    JSON.stringify({ text: bar0.text, afterRoad: bar0.afterRoad, tbs: bar0.tbs }));
  chk('A2 按钮 on 状态与 state.railOn 一致（概览态两者皆关）', bar0.exists && bar0.on === bar0.railOn,
    'on=' + bar0.on + ' railOn=' + bar0.railOn);

  /* ---- 进河南（省级），铁路默认开 ---- */
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForFunction(() => {
    const a = window.__app, R = a.layers.rail;
    return a.currentView() === 'henan' && R.present === true && R.meshes().some(m => m.cls === 'rail' && m.tris > 0);
  }, { timeout: 180000 }).catch(() => {});
  await waitIdle(page); await sleep(1500);
  const hn = await page.evaluate(() => {
    const a = window.__app, R = a.layers.rail;
    return {
      view: a.currentView(), railOn: R.on(), meshes: R.meshes(),
      btnOn: document.getElementById('railBtn').classList.contains('on'),
      legendCb: document.getElementById('lyRail') ? document.getElementById('lyRail').checked : null,
      roadOn: a.state.roadOn
    };
  });
  chk('A3 河南省级：铁路默认开启，按钮亮起、图例复选框同步', hn.view === 'henan' && hn.railOn === true &&
    hn.btnOn === true && hn.legendCb === true, JSON.stringify(hn));

  // 点击「铁路网」→ 关；再点 → 开
  const clickRail = async () => {
    await page.evaluate(() => { const b = document.getElementById('railBtn'); if (b) b.click(); });
    await sleep(700); await frames(page, 3);
    return page.evaluate(() => {
      const a = window.__app, R = a.layers.rail;
      const rl = R.meshes().find(m => m.cls === 'rail') || {};
      return {
        railOn: R.on(), fade: R.fade(), visible: !!rl.visible,
        btnOn: document.getElementById('railBtn').classList.contains('on'),
        legendCb: document.getElementById('lyRail') ? document.getElementById('lyRail').checked : null,
        roadOn: a.state.roadOn
      };
    });
  };
  const off1 = await clickRail();
  chk('A4 点击「铁路网」按钮 → 铁路隐藏（状态 / 网格 / 图例 / 按钮四同步），公路网不受影响',
    off1.railOn === false && off1.fade === 0 && off1.visible === false &&
    off1.btnOn === false && off1.legendCb === false && off1.roadOn === true, JSON.stringify(off1));
  const on1 = await clickRail();
  chk('A5 再点一次 → 铁路恢复显示（不重复加载 rail.js）', on1.railOn === true && on1.fade === 1 &&
    on1.visible === true && on1.btnOn === true && on1.legendCb === true &&
    (await page.evaluate(() => document.querySelectorAll('script[src*="rail.js"]').length)) === 1,
    JSON.stringify(on1));
  await page.screenshot({ path: path.join(OUT, 'n36_topbar_railbtn.png'), clip: { x: 0, y: 0, width: 1600, height: 110 } });

  /* ================= B 铁路斑马纹 + 配色 ================= */
  const stylesMap = await page.evaluate(() => {
    window.__app.layers.base.setMode('map');
    return window.__app.layers.rail.styles ? window.__app.layers.rail.styles() : null;
  });
  await sleep(900);
  chk('B1 map 模式：普速=深蓝斑马纹 / 高铁=品红斑马纹（两类铁路配色不同），且都开斑马纹',
    !!stylesMap && stylesMap.rail && stylesMap.hsr &&
    stylesMap.rail.stripe === true && stylesMap.hsr.stripe === true &&
    String(stylesMap.rail.color).toLowerCase() === '#2f5fd0' && String(stylesMap.hsr.color).toLowerCase() === '#c0248f' &&
    String(stylesMap.rail.color).toLowerCase() !== String(stylesMap.hsr.color).toLowerCase(),
    JSON.stringify(stylesMap));
  const palMotor = await page.evaluate(() => {
    const rd = window.__app.layers.roads;
    return rd.palette ? rd.palette('motorway') : null;
  });
  chk('B2 公路网配色零改动（map 模式 motorway 芯色仍 #fff0ea）',
    !!palMotor && String(palMotor.color2).toLowerCase() === '#fff0ea', JSON.stringify(palMotor));

  // 材质层：uStripe / aDist
  const matInfo = await page.evaluate(() => {
    const a = window.__app;
    const rail = [], road = [];
    a.scene.traverse(o => {
      const m = o.material;
      if (!m || !m.uniforms || !m.userData || !m.userData.cls) return;
      const rec = { cls: m.userData.cls, uStripe: m.uniforms.uStripe ? m.uniforms.uStripe.value : null,
        uStripePx: m.uniforms.uStripePx ? m.uniforms.uStripePx.value : null,
        hasDist: !!(o.geometry && o.geometry.attributes && o.geometry.attributes.aDist),
        verts: o.geometry && o.geometry.attributes.position ? o.geometry.attributes.position.count : 0 };
      if (rec.cls === 'rail' || rec.cls === 'hsr') rail.push(rec); else road.push(rec);
    });
    return { rail, road: road.filter(r => ['motorway', 'trunk', 'primary', 'secondary'].indexOf(r.cls) >= 0) };
  });
  chk('B3 材质层：铁路 uStripe=1 且几何带 aDist（斑马纹相位），公路 uStripe=0（像素零改动）',
    matInfo.rail.length >= 1 && matInfo.rail.every(r => r.uStripe === 1 && r.hasDist) &&
    matInfo.road.length >= 1 && matInfo.road.every(r => r.uStripe === 0),
    JSON.stringify({ rail: matInfo.rail, road: matInfo.road }));

  /* ---- 像素级：A/B 对比（uStripe=1 vs uStripe=0）证明斑马纹真的画在屏幕上 ---- */
  // 机位说明：state.cam 每帧由 state.cur 派生，直接写 state.cam 会被覆盖 ⇒ 用省级默认机位（河南 dist=870）
  await waitIdle(page); await sleep(1500); await frames(page, 5);

  const picks = await page.evaluate(() => {
    const a = window.__app;
    let sm = null;
    a.scene.traverse(o => {
      const m = o.material;
      if (sm) return;
      if (m && m.userData && m.userData.cls === 'rail' && o.geometry && o.geometry.attributes && o.geometry.attributes.aDist) sm = o;
    });
    if (!sm) return [];
    const pos = sm.geometry.attributes.position;
    const samples = (a.layers.rail.samples('rail') || []);
    const out = [];
    for (let si = 0; si < samples.length && out.length < 12; si++) {
      const s = samples[si];
      const p = a.projectGeo(s[0], s[1]);
      if (!p || !p.vis || p.x < 20 || p.x > 1580 || p.y < 100 || p.y > 930) continue;
      let best = -1, bestD = 1e18;
      for (let v = 0; v < pos.count; v += 4) {
        const sc = a.screenOf({ x: pos.getX(v), y: pos.getY(v), z: pos.getZ(v) * a.state.vex });
        const d = (sc.x - p.x) * (sc.x - p.x) + (sc.y - p.y) * (sc.y - p.y);
        if (d < bestD) { bestD = d; best = v; }
      }
      if (best < 0 || bestD > 900) continue;
      const c0 = best & ~1;
      const cPrev = Math.max(c0 - 2, 0), cNext = Math.min(c0 + 2, pos.count - 2);
      const sp = a.screenOf({ x: pos.getX(cPrev), y: pos.getY(cPrev), z: pos.getZ(cPrev) * a.state.vex });
      const sn = a.screenOf({ x: pos.getX(cNext), y: pos.getY(cNext), z: pos.getZ(cNext) * a.state.vex });
      let dx = sn.x - sp.x, dy = sn.y - sp.y;
      const L = Math.hypot(dx, dy);
      if (!(L > 0.02)) continue;
      dx /= L; dy /= L;
      const cc = a.screenOf({ x: pos.getX(c0), y: pos.getY(c0), z: pos.getZ(c0) * a.state.vex });
      out.push({ x: cc.x, y: cc.y, dx, dy });
    }
    return out;
  });
  const stripeOn = await page.screenshot({ path: path.join(OUT, 'n36_rail_stripe_on.png') });
  await page.evaluate(() => {
    window.__app.scene.traverse(o => {
      const m = o.material;
      if (m && m.uniforms && m.uniforms.uStripe && m.userData && (m.userData.cls === 'rail' || m.userData.cls === 'hsr')) {
        m.uniforms.uStripe.value = 0;
      }
    });
  });
  await sleep(600); await frames(page, 4);
  const stripeOff = await page.screenshot({ path: path.join(OUT, 'n36_rail_stripe_off.png') });
  await page.evaluate(() => {
    window.__app.scene.traverse(o => {
      const m = o.material;
      if (m && m.uniforms && m.uniforms.uStripe && m.userData && (m.userData.cls === 'rail' || m.userData.cls === 'hsr')) {
        m.uniforms.uStripe.value = 1;
      }
    });
  });
  await sleep(600); await frames(page, 3);
  const px = await analyzePixels(an, stripeOn, stripeOff, picks, stylesMap.rail.color, stylesMap.rail.color2);
  const multiBand = px.picks.filter(p => p.trans >= 2).length;
  chk('B4 像素级：铁路线上真的出现深浅相间的斑马纹（uStripe 开/关 两帧差异显著，且沿线跨过 ≥2 条色带）',
    px.diff > 800 && picks.length >= 3 && multiBand >= 2,
    'diff=' + px.diff + ' picks=' + picks.length + ' 跨色带采样点=' + multiBand +
    ' 明细=' + JSON.stringify(px.picks.slice(0, 6).map(p => ({ x: p.x, y: p.y, trans: p.trans, dark: p.dark, light: p.light }))));
  await page.screenshot({ path: path.join(OUT, 'n36_rail_zebra_map.png') });

  // 图例色条
  const legend = await page.evaluate(() => {
    const bars = Array.from(document.querySelectorAll('#railCls .lg-bar')).map(b => b.getAttribute('style') || '');
    const roadBars = Array.from(document.querySelectorAll('#roadCls .lg-bar')).map(b => b.getAttribute('style') || '');
    const txt = document.getElementById('railCls') ? document.getElementById('railCls').textContent.replace(/\s+/g, ' ').trim() : '';
    return { bars, roadBars, txt };
  });
  chk('B5 铁路图例色条为斑马纹（repeating-linear-gradient），公路图例色条不受影响',
    legend.bars.length >= 1 && legend.bars.every(s => /repeating-linear-gradient/.test(s)) &&
    legend.roadBars.length >= 1 && legend.roadBars.every(s => !/repeating-linear-gradient/.test(s)),
    JSON.stringify({ rail: legend.bars, road: legend.roadBars.slice(0, 2) }));

  /* ---- 手绘模式：保留斑马纹但换成手绘风配色（去品红） ---- */
  const stylesSketch = await page.evaluate(() => {
    window.__app.layers.base.setMode('sketch');
    return window.__app.layers.rail.styles();
  });
  await sleep(1000);
  const matSketch = await page.evaluate(() => {
    const a = window.__app; const out = [];
    a.scene.traverse(o => {
      const m = o.material;
      if (m && m.userData && (m.userData.cls === 'rail' || m.userData.cls === 'hsr')) {
        out.push({ cls: m.userData.cls, uStripe: m.uniforms.uStripe.value, color: '#' + m.uniforms.uColor.value.getHexString() });
      }
    });
    return out;
  });
  chk('B6 手绘模式：铁路保留斑马纹（uStripe 仍为 1），配色换成淡墨褐 #6a5440 / 灰砖红 #8a5546（去品红，N37 再降一档饱和）',
    !!stylesSketch && stylesSketch.rail.stripe === true && stylesSketch.hsr.stripe === true &&
    String(stylesSketch.rail.color).toLowerCase() === '#6a5440' && String(stylesSketch.hsr.color).toLowerCase() === '#8a5546' &&
    matSketch.every(r => r.uStripe === 1) &&
    !matSketch.some(r => String(r.color).toLowerCase() === '#c0248f'),
    JSON.stringify({ styles: stylesSketch, mat: matSketch }));
  await page.screenshot({ path: path.join(OUT, 'n36_rail_zebra_sketch.png') });

  /* ================= C 5A 景点标签排版 ================= */
  await page.evaluate(() => window.__app.applyView('jiangsu', { instant: true }));
  await waitIdle(page); await sleep(900);
  await page.evaluate(() => window.__app.cities.ensure('jiangsu'));
  await page.evaluate(() => window.__app.cities.enter('jiangsu-suzhou', {}));
  await waitIdle(page); await sleep(1600);
  await page.evaluate(() => window.__app.layers.base.setMode('sketch'));
  await waitIdle(page); await sleep(1200);

  const lbl = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('#labels .lbl.hascr').forEach(el => {
      const img = el.querySelector('img.spoticon');
      const lv = el.querySelector('.lv');
      const nm = el.querySelector('.nm');
      if (!img || !lv || !nm) return;
      const ir = img.getBoundingClientRect(), lr = lv.getBoundingClientRect(), nr = nm.getBoundingClientRect();
      const csLv = getComputedStyle(lv), csNm = getComputedStyle(nm);
      out.push({
        lvText: (lv.textContent || '').trim(), lvVisible: csLv.display !== 'none' && csLv.visibility !== 'hidden' && lr.width > 1,
        nmText: (nm.textContent || '').trim(), nmVisible: csNm.display !== 'none' && nr.width > 1,
        lvLeft: lr.left, lvRight: lr.right, lvMidY: (lr.top + lr.bottom) / 2, lvH: lr.height,
        nmLeft: nr.left, nmRight: nr.right, nmMidY: (nr.top + nr.bottom) / 2, nmH: nr.height,
        iconFirst: el.firstElementChild === img, flip: el.classList.contains('flip'),
        imgMidY: (ir.top + ir.bottom) / 2, iconH: ir.height
      });
    });
    return out;
  });
  const lbl5a = lbl.filter(r => /^5A$/i.test(r.lvText));
  chk('C1 带手绘图标的景点标签上，5A 徽标重新可见（原来被 .hascr .lv{display:none} 隐藏）',
    lbl.length > 0 && lbl5a.length > 0 && lbl5a.every(r => r.lvVisible), 'hascr=' + lbl.length + ' 5A=' + lbl5a.length +
    ' 样本=' + JSON.stringify(lbl5a.slice(0, 3).map(r => r.lvText + '/' + r.nmText)));
  chk('C2 5A 徽标排在景点名称前面（正常朝向 + 「文字在左」朝向都成立）',
    lbl5a.length > 0 && lbl5a.every(r => r.lvLeft < r.nmLeft),
    '样本=' + JSON.stringify(lbl5a.slice(0, 5).map(r => ({ t: r.nmText, lv: Math.round(r.lvLeft), nm: Math.round(r.nmLeft), flip: r.flip }))));
  chk('C3 图标仍是标签 DOM 首子元素（n34 I3 门禁不破）',
    lbl.length > 0 && lbl.every(r => r.iconFirst), 'bad=' + lbl.filter(r => !r.iconFirst).length);
  const midDiff = lbl5a.map(r => Math.abs(r.lvMidY - r.nmMidY));
  chk('C4 徽标与名称垂直居中对齐（中心差 ≤ 3px），图标与文字同轴',
    lbl5a.length > 0 && Math.max(...midDiff) <= 3 && lbl5a.every(r => Math.abs(r.imgMidY - r.nmMidY) <= 12),
    'maxCenterDiff=' + (midDiff.length ? Math.max(...midDiff).toFixed(1) : 'n/a') + 'px');
  const gap = lbl5a.map(r => r.nmLeft - r.lvRight);
  chk('C5 徽标与名称之间留白协调（2~12px）', lbl5a.length > 0 && Math.max(...gap) <= 12 && Math.min(...gap) >= 2,
    'gap=' + JSON.stringify(gap.slice(0, 6).map(x => +x.toFixed(1))));
  await page.screenshot({ path: path.join(OUT, 'n36_label_5a.png') });

  /* ================= D 省级地图不显示路名 ================= */
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await waitIdle(page); await sleep(1600);
  const provRl = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels, S = L.stats();
    return { view: a.currentView(), cityView: !!a.state.cityView, active: L.active(), on: L.on(),
      cand: S.cand, drawn: S.drawn, names: S.names.map(n => n[3]).slice(0, 20),
      roadOn: a.state.roadOn, roadNameOn: a.state.roadNameOn };
  });
  chk('D1 省级视图（河南）：一条路名都不画（含 N31 的「高速」泛称）',
    provRl.view === 'henan' && provRl.drawn === 0 && provRl.cand === 0 &&
    !provRl.names.some(n => n === '高速'),
    JSON.stringify(provRl));
  await page.screenshot({ path: path.join(OUT, 'n36_province_no_roadnames.png') });

  // 地市视图验「真实路名照常绘制」：用郑州（henan-zhengzhou）——苏州在默认机位下只有 1 个路名候选
  // 且被景点标签挡住（drawn=0，既有碰撞口径）；郑州可稳定画出真实高速路名
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await waitIdle(page); await sleep(900);
  await page.evaluate(() => window.__app.cities.ensure('henan'));
  await page.evaluate(() => window.__app.cities.enter('henan-zhengzhou', {}));
  await waitIdle(page); await sleep(1800);
  const cityRl = await page.evaluate(() => {
    const a = window.__app, L = a.layers.roadLabels, S = L.stats();
    return { view: a.currentView(), cityView: !!a.state.cityView, active: L.active(),
      cand: S.cand, drawn: S.drawn, names: S.names.map(n => n[3]).slice(0, 12) };
  });
  chk('D2 地市视图（郑州）：真实路名照常绘制（未被省级口径误伤）',
    cityRl.cityView === true && cityRl.drawn > 0 && cityRl.names.length > 0 &&
    cityRl.names.some(n => n && n !== '高速'),
    JSON.stringify(cityRl));
  await page.screenshot({ path: path.join(OUT, 'n36_city_roadnames.png') });

  await page.evaluate(() => window.__app.applyView('all', { instant: true }));
  await waitIdle(page); await sleep(1500);
  const ovRl = await page.evaluate(() => {
    const L = window.__app.layers.roadLabels, S = L.stats();
    return { view: window.__app.currentView(), active: L.active(), drawn: S.drawn };
  });
  chk('D3 全国概览：路名仍随公路网隐藏（口径未变）', ovRl.view === 'all' && ovRl.drawn === 0, JSON.stringify(ovRl));

  chk('E1 页面无 JS 报错', errs.length === 0, errs.slice(0, 4).join(' | ') || 'none');

  const summary = { at: new Date().toISOString(), pass: PASS, fail: FAIL, total: PASS + FAIL, rows };
  fs.writeFileSync(path.join(ROOT, 'reports', 'n36_probe.json'), JSON.stringify(summary, null, 2));
  console.log('N36 TOTAL=' + (PASS + FAIL) + ' PASS=' + PASS + ' FAIL=' + FAIL);
  await browser.close();
  process.exit(FAIL === 0 ? 0 : 1);
})().catch(e => { console.log('FATAL | ' + (e && e.stack ? e.stack : String(e))); process.exit(2); });
