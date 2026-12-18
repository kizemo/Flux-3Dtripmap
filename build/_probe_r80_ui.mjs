// 2026-12-16 需求 2/3/4/6/8/9 界面门禁（Edge 无头 + SwiftShader）
// 判据：
//   ① 顶栏不再有导览按钮；底部导览条有 prev/play/next/speed，且没有重复的向右按钮
//   ② 标签层 z-index 低于 顶栏 / 左侧清单 / 图层栏 / 右侧详情 四个面板
//   ③ 图层栏「折叠」可收起正文、「全部显示」打开底图 + 路名 + 地名 + 公路网
//   ④ 右侧详情标题 = 全名（带省市县前缀 / 景区后缀），携程链接指向景点详情页
//   ⑤ 空白处拖动取消选中；标签上拖动 > 6px 不误选
// 运行：node G:/SH_tripmap/build/_probe_r80_ui.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\probe';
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
await page.goto(PAGE, { waitUntil: 'load', timeout: 300000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 240000 });
await page.waitForTimeout(2000);

const out = { errs, cerrs, checks: [] };
const check = (name, ok, detail) => {
  out.checks.push({ name, ok: !!ok, detail });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + '  ' + (detail === undefined ? '' : JSON.stringify(detail)));
};

/* ---------- ① 导览按钮归位 ---------- */
const tour = await page.evaluate(() => {
  const top = document.getElementById('topbar'), tb = document.getElementById('tourbar');
  const ids = ['playBtn', 'prevBtn', 'nextBtn', 'speedBtn'];
  const inTop = ids.filter(i => top.querySelector('#' + i));
  const inTour = ids.filter(i => tb.querySelector('#' + i));
  const old = ['tourPrev', 'tourPlay', 'tourNext'].filter(i => document.getElementById(i));
  const texts = inTour.map(i => (document.getElementById(i).textContent || '').trim());
  const rightArrows = texts.filter(t => /[▶⏭›»→]/.test(t));
  return { inTop, inTour, old, texts, rightArrows };
});
check('① 顶栏已无导览按钮', tour.inTop.length === 0, tour.inTop);
check('① 导览条含 prev/play/next/speed', tour.inTour.length === 4, tour.inTour);
check('① 旧重复导览按钮已删除', tour.old.length === 0, tour.old);
check('① 导览条无重复向右按钮', new Set(tour.rightArrows).size === tour.rightArrows.length
      && tour.rightArrows.length >= 1, tour.rightArrows);

/* ---------- ② 标签层 z-index 低于四个面板 ---------- */
const zs = await page.evaluate(() => {
  const g = id => parseInt(getComputedStyle(document.getElementById(id)).zIndex, 10) || 0;
  return { labels: g('labels'), topbar: g('topbar'), sidebar: g('sidebar'), legend: g('legend'), detail: g('detail'),
           isolation: getComputedStyle(document.getElementById('labels')).isolation };
});
check('② 标签层 z-index < 顶栏/清单/图层/详情',
  zs.labels < zs.topbar && zs.labels < zs.sidebar && zs.labels < zs.legend && zs.labels < zs.detail, zs);
check('② 标签层独立 stacking context', zs.isolation === 'isolate', zs.isolation);

/* ---------- ③ 图层栏折叠 / 全部显示 ---------- */
const fold = await page.evaluate(() => {
  const lg = document.getElementById('legend'), b = document.getElementById('lgFold');
  const body = document.getElementById('roadCls');
  const before = getComputedStyle(body).display;
  b.click();
  const collapsed = lg.classList.contains('collapsed');
  const hidden = getComputedStyle(body).display === 'none';
  const txt = b.textContent.trim();
  b.click();
  const back = getComputedStyle(body).display !== 'none';
  return { before, collapsed, hidden, txt, back };
});
check('③ 图层栏可折叠（正文隐藏）', fold.collapsed && fold.hidden && fold.before !== 'none', fold);
check('③ 再次点击可展开', fold.back, fold);

const all = await page.evaluate(() => {
  document.getElementById('lgAll').click();
  const road = [...document.querySelectorAll('#roadCls input')].map(i => i.checked);
  const lv4 = document.querySelector('#placeSeg button[data-lv="4"]');
  return { roadAll: road.length > 0 && road.every(Boolean), base: document.getElementById('lyBase').checked,
           roadName: document.getElementById('lyRoadName').checked, lv4on: lv4.classList.contains('on'),
           placeLv: window.__app.state.placeLv };
});
check('③ 全部显示：公路网/底图/路名/地名(镇) 全开',
  all.roadAll && all.base && all.roadName && all.lv4on && all.placeLv === 4, all);

/* ---------- ④ 详情全名 + 携程详情页链接 ---------- */
const det = await page.evaluate(async () => {
  const S = window.__SPOTS || [];
  const poi = window.__CTRIPPOI || {};
  const cand = S.find(s => s.name && s.name.length >= 8 && /[景区风景区村古镇山湖]/.test(s.name) && poi[s.id]);
  const plain = S.find(s => s.name && s.name.length >= 8 && /[景区风景区村古镇山湖]/.test(s.name) && !poi[s.id]);
  const pick = cand || plain;
  window.__app.select(pick.id, true);
  await new Promise(r => setTimeout(r, 400));
  const h2 = document.querySelector('#detail h2');
  const a = [...document.querySelectorAll('#detail a')].map(x => x.href).filter(h => h.includes('you.ctrip.com'));
  return { name: pick.name, h2: h2 ? h2.textContent.trim() : null, links: a,
           hasPoi: !!poi[pick.id], poiUrl: poi[pick.id] ? poi[pick.id].url : null };
});
check('④ 详情标题 = 景点全名', det.h2 === det.name, det);
const detailLink = det.links.find(h => /\/\d+\.html/.test(h));
check('④ 携程链接指向景点详情页（/数字.html）', !!detailLink, det.links);
if (det.hasPoi) check('④ 链接与 __CTRIPPOI 一致', detailLink === det.poiUrl, { detailLink, poiUrl: det.poiUrl });

/* ---------- ⑤ 空白拖动取消选中 / 标签拖动不误选 ----------
 * 判据要点（2026-12-16 修订）：
 *   app.js 的 pick(cx,cy) 以 **26 px 半径**吸附图钉，pointerdown 若落在该半径内，
 *   endDrag 会走「起点压在图钉上」分支而**不清除选中**（这是产品设计：图钉上起拖≠空白拖）。
 *   ⇒ 探针必须自己挑「距任一可见图钉 > 60 px 且 elementFromPoint 命中 #gl」的真空白点，
 *     否则测的是 pin 吸附而不是「空白拖动取消选中」。
 */
// 2026-12-16 修订：先造选中态，**不飞镜头** —— select(id,true) 会启动飞镜头动画，
// 图钉与「空白点」坐标在动画中漂移，拖动就落到图钉/标签上，判据必然假红。
await page.evaluate(() => { window.__app.select(window.__SPOTS[0].id, false); });
await page.waitForTimeout(300);
// 2026-12-18 修正（第二轮根因）：④ 的 select(id, true) 启动了飞镜头动画，只等 300ms 时镜头仍在飞，
// 图钉屏幕坐标持续漂移 ⇒ 搜到的「空白点」到 pointerdown 时可能已被图钉盖住，
// app.js 的 pick() 命中图钉 ⇒ dragStartPin=true ⇒ endDrag 按设计**不**走 clearSelection() ⇒ 假红。
// 修法：搜空白点之前先等「图钉屏幕坐标稳定」（等价于相机收敛），再用同一时刻的坐标搜点。
const camSettled = await page.evaluate(async () => {
  const snap = () => (window.__app.pins || [])
    .filter(p => p.screen && p.screen.vis)
    .map(p => p.screen.x.toFixed(2) + ',' + p.screen.y.toFixed(2)).join(';');
  for (let i = 0; i < 120; i++) {
    const a = snap();
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const b = snap();
    if (a.length > 0 && a === b) return { settled: true, rounds: i, pins: a.split(';').length };
  }
  return { settled: false, rounds: 120, pins: 0 };
});
check('⑤ 相机已收敛（空白点坐标不再漂移）', camSettled.settled, camSettled);
const beforeActive = await page.evaluate(() => window.__app.state.active);
// 空白点在**拖动前一刻**重新定位：离任一可见图钉 > 90 px（避开 pick() 的 26 px 吸附半径）
const blank = await page.evaluate(() => {
  const W = innerWidth, H = innerHeight;
  const cv = document.getElementById('gl');
  const r = cv.getBoundingClientRect();
  const pins = (window.__app.pins || [])
    .filter(p => p.screen && p.screen.vis)
    .map(p => ({ x: p.screen.x, y: p.screen.y }));
  for (let y = 180; y < H - 140; y += 25) {
    for (let x = 340; x < W - 430; x += 25) {
      const el = document.elementFromPoint(x, y);
      if (!el || el.id !== 'gl') continue;
      const cx = x - r.left, cy = y - r.top;
      let near = false;
      for (const p of pins) { if (Math.hypot(p.x - cx, p.y - cy) < 90) { near = true; break; } }
      if (near) continue;
      return { x, y, pinsVisible: pins.length };
    }
  }
  return null;
});
if (!blank) {
  check('⑤ 找到画布真空白点（离所有图钉 > 90 px）', false, null);
} else {
  check('⑤ 找到画布真空白点（离所有图钉 > 90 px）', true, blank);
  // pointerdown 之前再复核一次「此刻仍是真空白」：40px 内无可见图钉，且命中的是 #gl 画布
  const stillBlank = await page.evaluate((b) => {
    const cv = document.getElementById('gl');
    const r = cv.getBoundingClientRect();
    const cx = b.x - r.left, cy = b.y - r.top;
    let near = 0;
    (window.__app.pins || []).forEach(p => {
      if (!p.screen || !p.screen.vis) return;
      if (Math.hypot(p.screen.x - cx, p.screen.y - cy) < 40) near++;
    });
    const el = document.elementFromPoint(b.x, b.y);
    return { near, elId: el ? el.id : null, x: b.x, y: b.y };
  }, blank);
  check('⑤ pointerdown 前复核：该点仍是真空白', stillBlank.near === 0 && stillBlank.elId === 'gl', stillBlank);
  await page.mouse.move(blank.x, blank.y);
  await page.mouse.down();
  await page.mouse.move(blank.x + 70, blank.y + 45, { steps: 8 });
  await page.mouse.up();
  // 2026-12-18 修正（两轮）：① 先把固定 250ms 改成轮询等「选中被清掉」（上限 3s）——不够，真因不在等待时长；
  // ② 真因是④的 select(id, true) 飞镜头动画尚未结束，图钉屏幕坐标持续漂移，pointerdown 时那个
  //    「空白点」已被图钉盖住 ⇒ app.js pick() 命中图钉 ⇒ dragStartPin=true ⇒ 按设计**不**取消选中。
  //    已加：搜点前等「相机收敛（图钉屏幕坐标稳定）」+ pointerdown 前复核该点仍为真空白。
  //    判据语义不变：空白处拖动后必须取消选中。
  // 旁证：build/logs/_probe_r80_sel.log（独立取证探针：镜头静止时同一动作 after.active=null / detail hidden ⇒ 产品行为正确）。
  const cleared = await page.evaluate(async () => {
    for (let i = 0; i < 60; i++) {
      if (window.__app.state.active === null && document.getElementById('detail').classList.contains('hidden')) return true;
      await new Promise(r => setTimeout(r, 50));
    }
    return false;
  });
  const after = await page.evaluate(() => ({
    active: window.__app.state.active,
    hidden: document.getElementById('detail').classList.contains('hidden')
  }));
  check('⑤ 空白处拖动 ⇒ 取消选中', beforeActive !== null && cleared && after.active === null && after.hidden,
    { beforeActive, after, cleared });

  // 标签上拖动 > 6 px ⇒ 不得激活被拖标签对应的景点。
  // 前置：此时选中态必须已是 null（由上一条保证），否则该判据无法区分「误选」与「保持」。
  // 标签必须**当前可点**（没被详情栏/图层栏盖住）：用 elementFromPoint 复核，
  // 否则 pointerdown 落到面板上，测的就不是「标签拖动」。
  const lbl = await page.evaluate(() => {
    const pins = (window.__app.pins || []).filter(p => p.screen && p.screen.vis && p.label);
    for (const p of pins) {
      const r = p.label.getBoundingClientRect();
      if (r.width < 24 || r.height < 10) continue;
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      if (cx < 340 || cx > innerWidth - 380 || cy < 120 || cy > innerHeight - 140) continue;
      const el = document.elementFromPoint(cx, cy);
      if (!el) continue;
      if (el !== p.label && !p.label.contains(el)) continue;   // 被别的元素盖住 ⇒ 跳过
      return { x: cx, y: cy, id: p.spot.id, text: p.label.textContent.trim() };
    }
    return null;
  });
  if (!lbl) {
    check('⑤ 找到可拖动标签', false, null);
  } else {
    await page.mouse.move(lbl.x, lbl.y);
    await page.mouse.down();
    await page.mouse.move(lbl.x + 55, lbl.y + 35, { steps: 8 });
    await page.mouse.up();
    await page.waitForTimeout(250);
    const st = await page.evaluate(() => ({
      active: window.__app.state.active,
      hidden: document.getElementById('detail').classList.contains('hidden')
    }));
    check('⑤ 标签上拖动不误选（未激活被拖景点）', st.active === null && st.hidden,
      { lbl: lbl.text, lblId: lbl.id, preActive: after.active, st });
    // 需求 3（2026-12-16 用户复提）：拖动后不得留下浏览器原生文字选区
    const selTxt = await page.evaluate(() => String(window.getSelection() || ''));
    check('⑤ 标签上拖动后无原生文字选区（需求 3）', selTxt.trim() === '', { selected: selTxt.slice(0, 120) });
    // 需求 3 补充：从标签起拖应当照常平移地图（标签不再吞掉 pointerdown）
    const pan = await page.evaluate(() => ({ lon: window.__app.state.cam.lon, lat: window.__app.state.cam.lat }));
    await page.mouse.move(lbl.x, lbl.y);
    await page.mouse.down();
    await page.mouse.move(lbl.x - 90, lbl.y + 60, { steps: 10 });
    await page.mouse.up();
    await page.waitForTimeout(250);
    const pan2 = await page.evaluate(() => ({ lon: window.__app.state.cam.lon, lat: window.__app.state.cam.lat }));
    check('⑤ 从标签起拖可平移地图（需求 3）',
      Math.abs(pan2.lon - pan.lon) + Math.abs(pan2.lat - pan.lat) > 1e-4, { before: pan, after: pan2 });
  }
}

/* ---------- 附：诊断（不计入 PASS/FAIL，只输出事实） ---------- */
// D1 平移机制诊断（2026-12-16 重写）。旧判据的三个假红根因：
//   ① 期望值把公式结果又「km→m」乘了 1000 —— app.js 的世界坐标与 dist 本来就是 km（app.js:19）；
//   ② 相机停在图幅边缘，setCamTargetWorld 把目标钳制在 u∈[-0.15,1.15] ⇒ 位移被截断；
//   ③ 未冻结相机，state.cur.dist 在拖动途中缓动，期望值与实际用的 dist 不是同一个。
// 现在：相机**冻结在图幅中部**（cam 与 cur 同时写死），拖动前读 cur 的 dist/pitch/bearing，
// 用 **app.js 同一条公式**算期望地面位移（km），与实测（cam.lon/lat → 世界坐标 km）比。
await page.evaluate(() => {
  const s = window.__app.state;
  const c = { lon: 119.6, lat: 31.4, dist: 700, pitch: 0.85, bearing: 0.20 };
  Object.assign(s.cam, c); Object.assign(s.cur, c);
});
await page.waitForTimeout(700);
const panSetup = await page.evaluate(() => {
  const s = window.__app.state, cv = document.getElementById('gl');
  const r = cv.getBoundingClientRect();
  const pins = (window.__app.pins || []).filter(p => p.screen && p.screen.vis)
    .map(p => ({ x: p.screen.x, y: p.screen.y }));
  let pt = null;
  for (let y = 200; y < innerHeight - 160 && !pt; y += 25) {
    for (let x = 380; x < innerWidth - 460; x += 25) {
      const el = document.elementFromPoint(x, y);
      if (!el || el.id !== 'gl') continue;
      const cx = x - r.left, cy = y - r.top;
      if (pins.some(p => Math.hypot(p.x - cx, p.y - cy) < 90)) continue;
      pt = { x, y }; break;
    }
  }
  return { pt, clientH: cv.clientHeight, clientW: cv.clientWidth,
           curDist: s.cur.dist, pitch: s.cur.pitch, bearing: s.cur.bearing,
           camLon: s.cam.lon, camLat: s.cam.lat,
           w0: window.__app.worldOfSpot({ lon: s.cam.lon, lat: s.cam.lat }) };
});
const PDX = 140, PDY = 70;
if (panSetup.pt) {
  await page.mouse.move(panSetup.pt.x, panSetup.pt.y);
  await page.mouse.down({ button: 'left' });
  await page.mouse.move(panSetup.pt.x + PDX, panSetup.pt.y + PDY, { steps: 8 });
  await page.mouse.up({ button: 'left' });
} else {
  console.log('DIAG_PAN no blank point found');
}
await page.waitForTimeout(400);
const panAfter = await page.evaluate(() => {
  const s = window.__app.state;
  return { camLon: s.cam.lon, camLat: s.cam.lat, curLon: s.cur.lon, curLat: s.cur.lat,
           bearing: s.cam.bearing, dist: s.cam.dist,
           w1: window.__app.worldOfSpot({ lon: s.cam.lon, lat: s.cam.lat }) };
});
const b = panSetup.bearing, sinP = Math.max(0.28, Math.sin(panSetup.pitch));
const ppk = panSetup.clientH / (2 * panSetup.curDist * Math.tan(45 * Math.PI / 360));  // px/km（app.js:1366 同式）
const fx = -Math.sin(b), fy = Math.cos(b), rx = Math.cos(b), ry = Math.sin(b);
const expWx = (-PDX * rx + PDY * fx / sinP) / ppk, expWy = (-PDX * ry + PDY * fy / sinP) / ppk;
const expKm = Math.hypot(expWx, expWy);
const gotKm = Math.hypot(panAfter.w1.x - panSetup.w0.x, panAfter.w1.y - panSetup.w0.y);
const panDiag = { pt: panSetup.pt, clientH: panSetup.clientH, curDist: panSetup.curDist,
  pitch: panSetup.pitch, bearing: panSetup.bearing, ppk, expWx, expWy, expKm: +expKm.toFixed(3),
  gotKm: +gotKm.toFixed(3), ratio: +(gotKm / expKm).toFixed(4),
  dBearing: panAfter.bearing - panSetup.bearing, dDist: panAfter.dist - panSetup.curDist,
  camLon: panAfter.camLon, camLat: panAfter.camLat };
console.log('DIAG_PAN ' + JSON.stringify(panDiag));
out.diag = { pan: panDiag };
check('附 左键平移位移 = 像素位移对应的地面距离（km 同量纲）',
  !!panSetup.pt && gotKm > 1 && gotKm > expKm * 0.7 && gotKm < expKm * 1.3
  && Math.abs(panDiag.dBearing) < 1e-6 && Math.abs(panDiag.dDist) < 1e-6, panDiag);

// D2 4 个新增点位的 mask/sea 读数（verify_iso 报它们落在遮罩外）
const mask4 = await page.evaluate(() => {
  const names = ['大陈岛旅游度假区', '大鹿岛', '泽雅景区', '印象南塘'];
  const S = window.__SPOTS || [];
  const r = names.map(n => {
    const s = S.find(x => x.name === n);
    if (!s) return { n, missing: true };
    const o = { n, id: s.id, lat: s.lat, lon: s.lon, tier: s.tier, driveMin: s.driveMin,
                mask: window.__app.maskAtGeo ? window.__app.maskAtGeo(s.lon, s.lat) : null };
    if (window.__app.seaAtGeo) o.sea = window.__app.seaAtGeo(s.lon, s.lat);
    return o;
  });
  return { r, hasSeaFn: typeof window.__app.seaAtGeo === 'function' };
});
console.log('DIAG_MASK4 ' + JSON.stringify(mask4));
out.diag.mask4 = mask4;

await page.screenshot({ path: OUT + '\\r80_ui.png' });
await browser.close();
fs.writeFileSync(OUT + '\\r80_ui_probe.json', JSON.stringify(out, null, 2));
const fails = out.checks.filter(c => !c.ok).length;
console.log(`R80_CHECKS=${out.checks.length} FAILS=${fails} errs=${JSON.stringify(errs)} cerrs=${JSON.stringify(cerrs)}`);
console.log('PROBE_DONE');
