// r93 专项探针：需求1 景区简称保留「保护区」 + 需求2 图层面板文案精简 + 需求3 默认「俯视 + 全景」
// 用法：node build\_probe_r93.mjs
// 输出：G:\SH_tripmap\build\_r93_probe.txt
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_r93_probe.txt';
const ROOT = 'G:\\SH_tripmap';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 300)); });

await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);

const frames = (n = 10) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

const L = [];
let FAILED = 0, PASSED = 0;
const check = (name, cond, detail) => {
  L.push((cond ? '[PASS] ' : '[FAIL] ') + name + (detail ? '  | ' + detail : ''));
  if (cond) PASSED++; else FAILED++;
};

// ---------- 数据侧基准（从盘上文件回读，不靠记忆） ----------
const spots = JSON.parse(fs.readFileSync(ROOT + '\\data\\spots.json', 'utf8')).spots;
const elev = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));
const panoLon = (elev.lon_left + elev.lon_right) / 2;
const panoLat = (elev.lat_top + elev.lat_bot) / 2 - 0.6;       // PANO_DLAT = -0.6
// 与 app.js 同一套墨卡托换算：地理坐标 → 世界坐标(km, 图幅中心为原点)
const R_EARTH = 6371.0, EARTH_CIRC = 40030.173;
const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
const MW = (elev.lon_right - elev.lon_left) / 360 * EARTH_CIRC;
const MH = (mercY(elev.lat_top) - mercY(elev.lat_bot)) * R_EARTH;
const U0 = (elev.lon_left + 180) / 360, U1 = (elev.lon_right + 180) / 360;
const V0 = 0.5 - mercY(elev.lat_top) / (2 * Math.PI), V1 = 0.5 - mercY(elev.lat_bot) / (2 * Math.PI);
const worldX = lon => (((lon + 180) / 360 - U0) / (U1 - U0) - 0.5) * MW;
const worldY = lat => (0.5 - ((0.5 - mercY(lat) / (2 * Math.PI) - V0) / (V1 - V0))) * MH;
const PROTEK = spots.filter(s => (s.name || '').includes('自然保护区'));
const byLat = [...spots].sort((a, b) => a.lat - b.lat);
const northmost = byLat[byLat.length - 1], southmost = byLat[0];
const byLon = [...spots].sort((a, b) => a.lon - b.lon);
const eastmost = byLon[byLon.length - 1], westmost = byLon[0];
const contentLat = (byLat[0].lat + byLat[byLat.length - 1].lat) / 2;   // 默认视角的纬度中心（内容范围中点）
const LL = spots.map(s => [s.lon, s.lat]);

L.push('=== r93 专项探针 ===');
L.push('spots=' + spots.length + ' | 含「自然保护区」的记录=' + PROTEK.length +
  ' | elev 范围 lon[' + elev.lon_left + ',' + elev.lon_right + '] lat[' + elev.lat_bot + ',' + elev.lat_top + ']');
L.push('全景取景中心 lon=' + panoLon.toFixed(6) + ' lat=' + panoLat.toFixed(6));
L.push('最北: ' + northmost.name + ' @' + northmost.lon + ',' + northmost.lat +
  ' | 最南: ' + southmost.name + ' @' + southmost.lon + ',' + southmost.lat);
L.push('最东: ' + eastmost.name + ' @' + eastmost.lon + ',' + eastmost.lat +
  ' | 最西: ' + westmost.name + ' @' + westmost.lon + ',' + westmost.lat);
L.push('');

// ================= 需求 3：默认「俯视 + 全景」 =================
L.push('---------------- 需求3 默认视角 ----------------');
const init = await page.evaluate(() => {
  const a = window.__app;
  const b = document.getElementById('topBtn');
  return {
    cam: { ...a.state.cam }, cur: { ...a.state.cur },
    isTop: a.view.isTopDown(), locked: a.view.locked(),
    btnText: b ? b.textContent.trim() : '(无按钮)', btnOn: b ? b.classList.contains('on') : false,
    pos: { x: a.camera.position.x, y: a.camera.position.y, z: a.camera.position.z },
    zoomBtn: (document.getElementById('zoomBtn') || {}).textContent || ''
  };
});
L.push('cam=' + JSON.stringify(init.cam) + ' | cur=' + JSON.stringify(init.cur));
L.push('isTopDown=' + init.isTop + ' | locked=' + init.locked + ' | 顶栏按钮="' + init.btnText + '" on=' + init.btnOn +
  ' | 缩放按钮="' + init.zoomBtn + '"');
L.push('相机世界坐标 x=' + init.pos.x.toFixed(2) + ' y=' + init.pos.y.toFixed(2) + ' z=' + init.pos.z.toFixed(2));

check('需求3 加载后即为正俯视（cam.pitch ≈ π/2）',
  Math.abs(init.cam.pitch - Math.PI / 2) < 0.01, 'pitch=' + init.cam.pitch.toFixed(5));
check('需求3 加载后即为正俯视（cur.pitch ≈ π/2）',
  Math.abs(init.cur.pitch - Math.PI / 2) < 0.01, 'cur.pitch=' + init.cur.pitch.toFixed(5));
check('需求3 isTopDown()=true', init.isTop === true, 'isTop=' + init.isTop);
check('需求3 俯视锁定默认开（locked()=true）', init.locked === true, 'locked=' + init.locked);
check('需求3 顶栏俯视按钮显示「⤒ 恢复视角」且高亮',
  init.btnText === '⤒ 恢复视角' && init.btnOn === true, 'text="' + init.btnText + '" on=' + init.btnOn);
check('需求3 默认取景：经度 = 全景取景中心，纬度 = 景点纬度范围中点',
  Math.abs(init.cam.lon - panoLon) < 0.01 && Math.abs(init.cam.lat - contentLat) < 0.01,
  'lon=' + init.cam.lon.toFixed(4) + ' lat=' + init.cam.lat.toFixed(4) + '（内容纬度中点 ' + contentLat.toFixed(4) + '）');
check('需求3 默认距离 = 全景取景距离（不小于 1200 km，保证俯视也看全）',
  init.cam.dist >= 1200, 'dist=' + init.cam.dist);
check('需求3 缩放按钮显示「缩放 1×」（1× = 默认视角）',
  init.zoomBtn.trim() === '缩放 1×', 'text="' + init.zoomBtn.trim() + '"');
// 相机必须悬在「当前目标点」正上方：世界坐标 = 目标地理坐标换算值，z = dist
const tX = worldX(init.cam.lon), tY = worldY(init.cam.lat);
check('需求3 相机在目标点正上方（水平偏移 <2 km，高度 ≈ dist）',
  Math.abs(init.pos.z - init.cur.dist) < 2 &&
  Math.abs(init.pos.x - tX) < 2 && Math.abs(init.pos.y - tY) < 2,
  'pos=' + JSON.stringify(init.pos) + ' target=(' + tX.toFixed(1) + ',' + tY.toFixed(1) + ')');

// 全景覆盖：用 projectGeo 把**全部景点**投影到屏幕（不受图钉等级闸门影响）
const cover = await page.evaluate(pts => {
  const a = window.__app;
  const W = innerWidth, H = innerHeight;
  let minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9, inside = 0, out = [], behind = 0;
  for (const [lo, la] of pts) {
    const s = a.projectGeo(lo, la);
    if (s.vis === false) { behind++; continue; }
    if (s.x < minX) minX = s.x; if (s.x > maxX) maxX = s.x;
    if (s.y < minY) minY = s.y; if (s.y > maxY) maxY = s.y;
    if (s.x > 0 && s.x < W && s.y > 0 && s.y < H) inside++;
    else if (out.length < 8) out.push(lo + ',' + la + '@' + Math.round(s.x) + ',' + Math.round(s.y));
  }
  return { minX: +minX.toFixed(1), maxX: +maxX.toFixed(1), minY: +minY.toFixed(1), maxY: +maxY.toFixed(1),
    inside, total: pts.length, out, behind, W, H };
}, LL);
L.push('默认视角下全部景点投影包围盒 x[' + cover.minX + ',' + cover.maxX + '] y[' + cover.minY + ',' + cover.maxY +
  ']（视口 ' + cover.W + 'x' + cover.H + '）');
L.push('落在视口内的景点 ' + cover.inside + '/' + cover.total + '（' + (cover.inside / cover.total * 100).toFixed(2) + '%），背后=' + cover.behind);
if (cover.out.length) L.push('  视口外样本: ' + cover.out.join(' | '));
check('需求3 默认「俯视 + 全景」看全整个区域（全部景点都在视口内）',
  cover.inside === cover.total && cover.behind === 0,
  cover.inside + '/' + cover.total + '，四边留白 L' + cover.minX.toFixed(0) + ' R' + (cover.W - cover.maxX).toFixed(0) +
  ' T' + cover.minY.toFixed(0) + ' B' + (cover.H - cover.maxY).toFixed(0));

for (const [tag, sp] of [['最北', northmost], ['最南', southmost], ['最东', eastmost], ['最西', westmost]]) {
  const ps = await page.evaluate(([lo, la]) => window.__app.projectGeo(lo, la), [sp.lon, sp.lat]);
  L.push('  ' + tag + '「' + sp.name + '」投影位置 = ' + (Math.round(ps.x) + ',' + Math.round(ps.y) + ' vis=' + ps.vis));
  check('需求3 ' + tag + '端景点在默认视口内',
    ps && ps.vis !== false && ps.x > 0 && ps.x < cover.W && ps.y > 0 && ps.y < cover.H,
    ps ? (Math.round(ps.x) + ',' + Math.round(ps.y)) : 'null');
}

// 默认视角下可见图钉（等级闸门：5A/4A 任何距离都显示）
const pinInfo = await page.evaluate(() => {
  const a = window.__app;
  let vis = 0, lv54 = 0, lv54vis = 0;
  a.pins.forEach(p => {
    if (p.screen.vis) vis++;
    const r = a.lvRank ? a.lvRank(p.spot) : null;
    if (p.spot.level === '5A' || p.spot.level === '4A') { lv54++; if (p.screen.vis) lv54vis++; }
  });
  return { vis, total: a.pins.length, lv54, lv54vis };
});
L.push('默认视角下可见图钉 ' + pinInfo.vis + '/' + pinInfo.total + '（其中 5A/4A ' + pinInfo.lv54vis + '/' + pinInfo.lv54 + ' 可见）');
check('需求3 默认视角能看见高等级景区图钉（5A/4A 有可见项）', pinInfo.lv54vis > 50,
  'lv54vis=' + pinInfo.lv54vis);

// 俯视锁定：右键拖动不改变俯仰（与 r91d 的真回归判据同源）
await page.mouse.move(800, 500);
await page.mouse.down({ button: 'right' });
await page.mouse.move(900, 540, { steps: 6 });
await page.mouse.up({ button: 'right' });
await frames(30);
const afterDrag = await page.evaluate(() => ({ pitch: window.__app.state.cur.pitch, locked: window.__app.view.locked() }));
L.push('俯视锁定下右键拖动后 cur.pitch=' + afterDrag.pitch.toFixed(5) + ' locked=' + afterDrag.locked);
check('需求3 俯视锁定：右键拖动后仍是正俯视',
  Math.abs(afterDrag.pitch - Math.PI / 2) < 0.01, 'pitch=' + afterDrag.pitch.toFixed(5));

// ================= 需求 2：图层面板文案精简 =================
L.push('');
L.push('---------------- 需求2 图层面板文案 ----------------');
const panel = await page.evaluate(() => {
  const t = document.body.innerText;
  const lg = document.getElementById('legend') || document.querySelector('.legend, #layerPanel') || document.body;
  return {
    hasBaseSep: t.includes('底图与文本分离'),
    hasChkHint: t.includes('勾选框 = 该等级是否显示'),
    lvRows: document.querySelectorAll('#lvLegend .lvrow').length,
    lvChk: document.querySelectorAll('#lvLegend .lvchk').length,
    lvLv: [...document.querySelectorAll('#lvLegend .lvrow')].map(r => r.dataset.lv).join(','),
    hasLvTitle: t.includes('景区等级（A 级旅游景区）'),
    switches: ['lyBase', 'lyRoadName', 'lyWaterName', 'lyPeakName'].filter(id => !!document.getElementById(id)),
    roadBtn: !!document.getElementById('roadBtn'),
    baseSeg: document.querySelectorAll('#baseSeg button').length,
    placeSeg: document.querySelectorAll('#placeSeg button').length,
    panelText: (lg.innerText || '').slice(0, 400)
  };
});
L.push('图层面板文本片段: ' + panel.panelText.replace(/\n+/g, ' / '));
L.push('等级图例行: ' + panel.lvLv);
check('需求2 已删除「底图与文本分离」说明段', panel.hasBaseSep === false, 'still there=' + panel.hasBaseSep);
check('需求2 已删除「勾选框 = 该等级是否显示…」说明段', panel.hasChkHint === false, 'still there=' + panel.hasChkHint);
check('需求2 「景区等级（A 级旅游景区）」标题保留', panel.hasLvTitle === true, 'title=' + panel.hasLvTitle);
check('需求2 等级图例仍是 6 行（5A/4A/3A/2A/1A + 未评级）且每行一个勾选框',
  panel.lvRows === 6 && panel.lvChk === 6,
  'rows=' + panel.lvRows + ' chk=' + panel.lvChk + ' lv=' + panel.lvLv);
check('需求2 四个图层开关仍在（底图/路名/水系名/山名）', panel.switches.length === 4,
  'switches=' + panel.switches.join(','));
check('需求2 底图模式分段与地名分段仍在', panel.baseSeg >= 2 && panel.placeSeg === 5,
  'baseSeg=' + panel.baseSeg + ' placeSeg=' + panel.placeSeg);

// ================= 需求 1：景区简称 =================
L.push('');
L.push('---------------- 需求1 景区简称 ----------------');
for (const s of PROTEK) {
  const txt = await page.evaluate(async id => {
    window.__app.select(id, true);
    await new Promise(r => setTimeout(r, 400));
    const d = document.getElementById('detail');
    const t = d ? d.innerText : '';
    const h = document.querySelector('#detail h2, #detail .d-title, #detail .d-name');
    return { detail: t.slice(0, 400), head: h ? h.textContent.trim() : '', hidden: d ? d.classList.contains('hidden') : true };
  }, s.id);
  L.push('  ' + s.id + ' 原始名=' + s.name);
  L.push('    详情标题=' + txt.head + ' | 详情含「自然保护区」=' + txt.detail.includes('自然保护区'));
  check('需求1 「' + s.name + '」显示名保留「保护区」',
    txt.detail.includes('自然保护区'), 'head=' + txt.head);
  check('需求1 「' + s.name + '」不再被截坏成「…国家级自然」',
    !/国家级自然(?!保护区)/.test(txt.detail), 'head=' + txt.head);
}

// 回归：景区/风景区类后缀照旧被剥掉（近景看名称标签）
const setView = async (c) => {
  await page.evaluate(v => {
    const a = window.__app;
    a.state.cam.lon = v.lon; a.state.cam.lat = v.lat; a.state.cam.dist = v.dist;
    a.state.cur.lon = v.lon; a.state.cur.lat = v.lat; a.state.cur.dist = v.dist;
  }, c);
  await frames(60);
  await page.waitForTimeout(700);
  await frames(20);
};
await setView({ lon: 122.30, lat: 29.95, dist: 90 });
const labels = await page.evaluate(() => {
  const out = [];
  document.querySelectorAll('#labels .lbl').forEach(el => {
    if (el.style.display === 'none' || !el.offsetWidth) return;
    const nm = el.querySelector('.nm');
    const text = (nm ? nm.textContent : el.textContent || '').trim();
    if (text) out.push(text);
  });
  return out;
});
L.push('舟山近景可见标签 ' + labels.length + ' 个');
const SUFFIXES = ['景区', '风景区', '风景名胜区', '旅游景区', '风景旅游区', '旅游度假区', '度假区',
  '森林公园', '湿地公园', '地质公园', '矿山公园', '水利风景区', '遗址公园', '生态旅游区', '文化产业园', '度假村'];
const bad = labels.filter(t => SUFFIXES.some(k => t.endsWith(k)));
L.push('仍以通用后缀结尾的标签: ' + (bad.length ? bad.join(' | ') : '(无)'));
check('需求1 回归：可见标签中不再有以「景区/风景区」等结尾的名字', bad.length === 0, 'bad=' + bad.length);
const broken = labels.filter(t => /自然$|国家级$|级$/.test(t));
L.push('截坏名（以 自然/国家级/级 结尾）: ' + (broken.length ? broken.join(' | ') : '(无)'));
check('需求1 回归：没有「…国家级自然」这类截坏名', broken.length === 0, 'broken=' + broken.length);

L.push('');
L.push('---- 页面异常 ----');
L.push('pageErrors=' + errs.length + ' consoleErrors=' + cerrs.length);
if (errs.length) L.push('  pageError: ' + errs.slice(0, 5).join(' || '));
if (cerrs.length) L.push('  consoleError: ' + cerrs.slice(0, 5).join(' || '));
check('页面无 JS 异常', errs.length === 0 && cerrs.length === 0,
  'pageErrors=' + errs.length + ' consoleErrors=' + cerrs.length);

L.push('');
L.push('==== 判据合计: PASS ' + PASSED + ' / FAIL ' + FAILED + ' ====');
L.push('==== ' + (FAILED === 0 ? 'ALL PASS' : 'HAS FAILURE') + ' ====');

fs.writeFileSync(OUT, L.join('\n'), 'utf8');
console.log(L.join('\n'));
await browser.close();
process.exit(FAILED === 0 ? 0 : 1);
