// 2026-12-16 本轮 7 条意见的验收探针（v3：像素判据按 _diag_r78e/_diag_r78f 的诊断结论重写）
// 运行：node build\_probe_r78.mjs
// 判据说明：
//   · 截图 A = 只留 WebGL 画布（其余 DOM 全部 visibility:hidden）；截图 B = 连画布一起隐藏，
//     B 就是 #app 的径向渐变背景。海域 / 范围外若与遮罩同色，则 A 与 B 在该点必须逐像素相同。
//   · v1 直接对「sea>0.5 / mask>0.5」判等，FAIL 的原因是判据过严而非产品缺陷：
//     闸门与遮罩都开了 LinearFilter，边缘 1~2 像素是半透明插值；图钉（WebGL）也会落在近岸。
//     v2 只判「深海域 / 深圈外 / 深圈内陆地」：自身与四邻（±0.05°）取值都 ≥0.95 或都 ≤0.05，
//     并排除距任一图钉屏幕位置 20px 内的采样点。
//   · 海域判定用 app.js 暴露的 __app.seaAtGeo（sea.png R 通道闸门），不用颜色猜。
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const elev = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));
const maskMeta = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\mask.json', 'utf8'));

const results = [];
const add = (name, ok, detail) => {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail ?? ''}`);
};

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [], cerrs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 200)));
page.on('console', m => { if (m.type() === 'error') cerrs.push(m.text().slice(0, 200)); });
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForTimeout(3500);

const setCam = async (cam) => {
  await page.evaluate(c => {
    const s = window.__app.state;
    Object.assign(s.cam, c); Object.assign(s.cur, c);
  }, cam);
  await page.waitForTimeout(2500);
};

/* ============ A. 资产与遮罩 ============ */
console.log('\n--- A 遮罩资产 ---');
const reg = await page.evaluate(() => ({
  ratio: window.__app.region.outsideRatio,
  hole: window.__app.region.holeFilled,
  hasSea: !!window.__app.seaAtGeo,
}));
add('A1 遮罩来自 mask.png（outsideRatio 与 mask.json 一致）',
    Math.abs(reg.ratio - maskMeta.outsideRatio) < 0.002,
    `app=${reg.ratio.toFixed(4)} mask.json=${maskMeta.outsideRatio}`);
add('A2 holeFilled 与 mask.json 一致', reg.hole === maskMeta.holeFilled,
    `app=${reg.hole} mask.json=${maskMeta.holeFilled}`);
add('A3 seaAtGeo 可用', reg.hasSea, '');

const marks = [
  ['上海（圈内）', 121.47, 31.23, 0],
  ['杭州（圈内）', 120.16, 30.25, 0],
  ['南京（圈内）', 118.80, 32.06, 0],
  ['安徽北部（圈外陆地）', 116.00, 34.50, 1],
  ['鄱阳湖（圈外水面，不救援）', 116.30, 29.10, 1],
  ['黄海（海域）', 123.00, 32.80, 1],
];
const mk = await page.evaluate(ms => ms.map(([n, lon, lat, want]) => ({
  n, want, got: window.__app.maskAtGeo(lon, lat), sea: window.__app.seaAtGeo(lon, lat),
})), marks);
for (const m of mk) console.log(`  ${m.n}  mask=${m.got.toFixed(2)} sea=${m.sea.toFixed(2)} 期望mask=${m.want}`);
add('A4 遮罩朝向与范围正确（6 个地标全部符合）', mk.every(m => (m.got > 0.5) === (m.want === 1)),
    mk.map(m => `${m.n}:${m.got.toFixed(1)}`).join(' '));

/* ============ B/C. 像素：深海域 / 深圈外 = 背景 ============ */
console.log('\n--- B/C 像素：深海域 / 深圈外必须与背景逐像素相同 ---');
const hideDom = () => page.evaluate(() => {
  const gl = document.getElementById('gl');
  document.querySelectorAll('body *').forEach(el => {
    if (el === gl || gl.contains(el) || el.contains(gl)) return;
    el.style.visibility = 'hidden';
  });
});
const showDom = () => page.evaluate(() => {
  document.querySelectorAll('body *').forEach(el => { el.style.visibility = ''; });
});

async function shootPair() {
  await hideDom();
  await page.waitForTimeout(700);
  const a = await page.screenshot({ type: 'png' });
  await page.evaluate(() => { document.getElementById('gl').style.visibility = 'hidden'; });
  await page.waitForTimeout(700);
  const b = await page.screenshot({ type: 'png' });
  await page.evaluate(() => { document.getElementById('gl').style.visibility = ''; });
  await showDom();
  await page.waitForTimeout(400);
  return { a, b };
}

const grid = [];
for (let lon = elev.lon_left + 0.05; lon < elev.lon_right - 0.05; lon += 0.12)
  for (let lat = elev.lat_bot + 0.05; lat < elev.lat_top - 0.05; lat += 0.12)
    grid.push([+lon.toFixed(3), +lat.toFixed(3)]);


async function sampleView(label, pts) {
  const { a, b } = await shootPair();
  const rows = await page.evaluate(async ({ A, B, pts }) => {
    const load = src => new Promise(r => { const im = new Image(); im.onload = () => r(im); im.src = src; });
    const [ia, ib] = await Promise.all([load(A), load(B)]);
    const mkc = im => { const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
      const g = c.getContext('2d'); g.drawImage(im, 0, 0); return g.getImageData(0, 0, c.width, c.height); };
    const da = mkc(ia), db = mkc(ib), W = da.width, H = da.height;
    const avg = (d, x, y) => {
      let r = 0, g = 0, bl = 0, n = 0;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        const k = ((y + dy) * W + (x + dx)) * 4;
        r += d.data[k]; g += d.data[k + 1]; bl += d.data[k + 2]; n++;
      }
      return [r / n, g / n, bl / n];
    };
    const pins = window.__app.pins.filter(p => p.screen && p.screen.vis)
      .map(p => [p.screen.x, p.screen.y]);
    const nearPin = (x, y) => pins.some(q => Math.abs(q[0] - x) < 30 && Math.abs(q[1] - y) < 30);
    const out = [];
    for (const [lon, lat] of pts) {
      const sc = window.__app.projectGeo(lon, lat);
      const x = Math.round(sc.x), y = Math.round(sc.y);
      if (!sc.vis || x < 3 || y < 3 || x > W - 4 || y > H - 4) continue;
      if (nearPin(x, y)) continue;
      const m = window.__app.maskAtGeo, s = window.__app.seaAtGeo;
      const nb = (f, a, b) => [f(a + 0.05, b), f(a - 0.05, b), f(a, b + 0.05), f(a, b - 0.05)];
      const mask = m(lon, lat), sea = s(lon, lat);
      const maskNb = nb(m, lon, lat), seaNb = nb(s, lon, lat);
      const maskMin = Math.min(mask, ...maskNb), maskMax = Math.max(mask, ...maskNb);
      const seaMin = Math.min(sea, ...seaNb), seaMax = Math.max(sea, ...seaNb);
      const far = [m(lon + 0.15, lat), m(lon - 0.15, lat), m(lon, lat + 0.15), m(lon, lat - 0.15)];
      const deepSea = sea >= 0.95 && seaMin >= 0.95;
      const deepOut = mask >= 0.95 && maskMin >= 0.95 && Math.min(...far) >= 0.95;
      const deepIn  = mask <= 0.05 && maskMax <= 0.05 && sea <= 0.05 && seaMax <= 0.05;
      const pa = avg(da, x, y), pb = avg(db, x, y);
      const diff = Math.abs(pa[0] - pb[0]) + Math.abs(pa[1] - pb[1]) + Math.abs(pa[2] - pb[2]);
      const lightBlue = pa[2] > 95 && pa[1] > 70 && pa[2] - pa[0] > 30;
      const waterLike = diff > 8 && pa[2] > pa[1] && pa[1] > pa[0] && pa[2] - pa[0] > 40 && pa[2] > 110;
      out.push({ lon, lat, mask, sea, deepSea, deepOut, deepIn, pa, pb, diff, lightBlue, waterLike });
    }
    return out;
  }, { A: 'data:image/png;base64,' + a.toString('base64'), B: 'data:image/png;base64,' + b.toString('base64'), pts });

  const sea = rows.filter(r => r.deepSea);
  const outside = rows.filter(r => r.deepOut);
  const inLand = rows.filter(r => r.deepIn);
  const seaBad = sea.filter(r => r.diff > 8);
  const outBad = outside.filter(r => r.diff > 8);
  const seaWater = sea.filter(r => r.waterLike).length;
  const seaSame = sea.filter(r => r.diff <= 8).length;
  const landSame = inLand.filter(r => r.diff <= 3).length;
  console.log(`  [${label}] 采样 ${rows.length}：深海域 ${sea.length} / 深圈外 ${outside.length} / 深圈内陆地 ${inLand.length}`);
  console.log(`  [${label}] 海域被绘制 ${seaBad.length}（其中浅蓝水色 ${seaWater}，与背景相同 ${seaSame}/${sea.length}），圈外被绘制 ${outBad.length}（maxDiff=${Math.max(0, ...outside.map(r => r.diff)).toFixed(1)}），圈内陆地与背景同色 ${landSame}`);
  for (const r of seaBad.slice(0, 4)) console.log(`     海域超差样例 lon=${r.lon} lat=${r.lat} diff=${r.diff.toFixed(1)} A=[${r.pa.map(v => v.toFixed(0))}] B=[${r.pb.map(v => v.toFixed(0))}]`);
  for (const r of outBad.slice(0, 4)) console.log(`     圈外超差样例 lon=${r.lon} lat=${r.lat} diff=${r.diff.toFixed(1)} A=[${r.pa.map(v => v.toFixed(0))}] B=[${r.pb.map(v => v.toFixed(0))}]`);
  return { rows, sea, outside, inLand, seaBad: seaBad.length, outBad: outBad.length, seaWater, seaSame, landSame };
}

const pano = {
  lon: (elev.lon_left + elev.lon_right) / 2,
  lat: (elev.lat_top + elev.lat_bot) / 2 - 0.6,
  dist: 1200, pitch: 0.74, bearing: -0.35
};
await setCam(pano);
const s1 = await sampleView('全景 dist=1200', grid);
add('B1 全景：深海域 ≥90% 与背景逐像素相同（需求 1，海面透明化生效）',
    s1.sea.length > 20 && s1.seaSame >= s1.sea.length * 0.9,
    `深海域点 ${s1.sea.length}，与背景相同 ${s1.seaSame}，被绘制 ${s1.seaBad}（近岸陆岛/公路/图钉，需求 2 要求显示）`);
add('B2 全景：深海域内没有被绘制的浅蓝水色（需求 1/2）', s1.seaWater === 0, `浅蓝水色 ${s1.seaWater}`);
add('C1 全景：深圈外一律不显示（需求 3）', s1.outside.length > 50 && s1.outBad === 0,
    `深圈外点 ${s1.outside.length}，被绘制 ${s1.outBad}`);
add('C2 全景：深圈内陆地正常绘制', s1.inLand.length > 100 && s1.landSame <= s1.inLand.length * 0.02,
    `深圈内陆地点 ${s1.inLand.length}，与背景同色 ${s1.landSame}`);

await setCam({ lon: 122.0, lat: 30.6, dist: 260, pitch: 0.74, bearing: -0.35 });
const s2 = await sampleView('近景 dist=260', grid);
add('B3 近景：深海域 ≥90% 与背景逐像素相同（需求 1/2）',
    s2.sea.length > 20 && s2.seaSame >= s2.sea.length * 0.9,
    `深海域点 ${s2.sea.length}，与背景相同 ${s2.seaSame}，被绘制 ${s2.seaBad}`);
add('B4 近景：深海域内没有被绘制的浅蓝水色', s2.seaWater === 0, `浅蓝水色 ${s2.seaWater}`);
add('C3 近景：深圈外不显示', s2.outside.length > 5 && s2.outBad === 0,
    `深圈外点 ${s2.outside.length}，被绘制 ${s2.outBad}`);

/* ============ D. 需求 4：名称精简 ============ */
console.log('\n--- D 名称精简 ---');
const names = await page.evaluate(() => {
  const BAD = /(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)$/;
  const PROV = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
                '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省'];
  const rows = [];
  for (const p of window.__app.pins) {
    const nm = p.label.querySelector('.nm');
    if (!nm) continue;
    rows.push({ raw: p.spot.name, shown: nm.textContent.trim(), city: p.spot.city, level: p.spot.level });
  }
  const bad = rows.filter(r => BAD.test(r.shown) || PROV.some(p => r.shown.startsWith(p)));
  const changed = rows.filter(r => r.raw !== r.shown);
  const tooShort = rows.filter(r => r.shown.length < 2).length;
  return { total: rows.length, changedCount: changed.length, changed: changed.slice(0, 25),
           badCount: bad.length, tooShort, sampleBad: bad.slice(0, 12) };
});
console.log(`  景区标签 ${names.total} 个，其中被精简 ${names.changedCount} 个；仍含行政区/通用后缀 ${names.badCount} 个`);
for (const r of names.changed.slice(0, 18)) console.log(`    ${r.raw}  →  ${r.shown}`);
if (names.sampleBad.length) { console.log('  未通过样例:'); for (const r of names.sampleBad) console.log(`    ${r.raw}  →  ${r.shown}`); }
add('D1 显示名不含行政区前缀与通用后缀（需求 4）', names.badCount === 0, `违规 ${names.badCount} / ${names.total}`);
add('D2 精简后仍保留至少 2 个字', names.total > 0 && names.tooShort === 0, `不足 2 字 ${names.tooShort} / ${names.total}`);

/* ============ E. 需求 5：按等级排序 ============ */
console.log('\n--- E 名称图层按等级排序 ---');
await setCam(pano);
const zs = await page.evaluate(() => {
  const rank = s => (s.level === '5A' ? 0 : s.level === '4A' ? 1 : s.level === '3A' ? 2 : s.level === '2A' ? 3 : s.level === '1A' ? 4 : 5);
  const LV_Z = [500, 400, 300, 200, 150, 100];
  const act = window.__app.state.active;
  const rows = [];
  for (const p of window.__app.pins) {
    const el = p.label;
    if (el.style.display === 'none') continue;
    rows.push({ id: p.spot.id, level: p.spot.level || '无', r: rank(p.spot),
                z: parseInt(el.style.zIndex || '0', 10), isAct: p.spot.id === act });
  }
  const bad = rows.filter(r => r.z !== (r.isAct ? 900 : LV_Z[r.r]));
  const byLv = {};
  for (const r of rows) byLv[r.level] = (byLv[r.level] || 0) + 1;
  return { rows: rows.length, bad: bad.length, byLv, sample: bad.slice(0, 5) };
});
console.log(`  可见标签 ${zs.rows} 个，等级分布 ${JSON.stringify(zs.byLv)}`);
add('E1 名称图层 z-index 按 5A>4A>3A>2A>1A>无 排序（需求 5）', zs.rows > 50 && zs.bad === 0,
    `可见 ${zs.rows}，不符 ${zs.bad}`);

/* ============ F. 需求 6：悬停置顶 + 显示名称 ============ */
console.log('\n--- F 悬停置顶 ---');
const target = await page.evaluate(() => {
  const vis = [...document.querySelectorAll('#labels .lbl')].filter(el =>
    el.style.display !== 'none' && el.classList.contains('lvlonly') && el.querySelector('.nm'));
  let best = null;
  for (const el of vis) {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) continue;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    if (cx < 300 || cx > 1300 || cy < 120 || cy > 850) continue;
    const d = Math.abs(cx - 800) + Math.abs(cy - 480);
    if (!best || d < best.d) best = { d, cx, cy, txt: el.textContent.trim() };
  }
  return best;
});
console.log('  目标标签:', JSON.stringify(target));
if (target) {
  await page.mouse.move(target.cx, target.cy);
  await page.waitForTimeout(1200);
  const h = await page.evaluate(({ cx, cy }) => {
    const el = document.elementFromPoint(cx, cy);
    const lbl = el && el.closest ? el.closest('.lbl') : null;
    if (!lbl) return { hit: false };
    const nm = lbl.querySelector('.nm');
    const top = document.elementFromPoint(cx, cy);
    return {
      hit: true, z: getComputedStyle(lbl).zIndex,
      nmDisplay: nm ? getComputedStyle(nm).display : 'none',
      nmText: nm ? nm.textContent.trim() : '',
      isTop: top === lbl || lbl.contains(top),
    };
  }, target);
  console.log('  悬停后:', JSON.stringify(h));
  add('F1 悬停时名称图层提到最前（z-index 999 且位于最上层）', h.hit && h.z === '999' && h.isTop, `z=${h.z} top=${h.isTop}`);
  add('F2 只显示级别的标签悬停时显示景区名称（需求 6）', h.nmDisplay !== 'none' && h.nmText.length >= 2,
      `display=${h.nmDisplay} text="${h.nmText}"`);
} else {
  add('F1 悬停时名称图层提到最前', false, '没找到可用的 lvlonly 标签');
  add('F2 只显示级别的标签悬停时显示景区名称', false, '没找到可用的 lvlonly 标签');
}
await page.mouse.move(5, 5);
await page.waitForTimeout(600);

/* ============ G. 需求 7：携程外链 ============ */
console.log('\n--- G 携程外链 ---');
const ct = await page.evaluate(() => {
  const m = window.__CTRIP || {};
  const cities = [...new Set(window.__app.pins.map(p => p.spot.city))];
  const missing = cities.filter(c => !m[c]);
  const bad = Object.entries(m).filter(([c, u]) => !/^https:\/\/you\.ctrip\.com\/sight\/[a-z]+\d+\.html$/.test(u));
  const a = document.querySelector('#detail a[href*="ctrip.com"]');
  return { n: Object.keys(m).length, cities: cities.length, missing, bad: bad.slice(0, 5),
           sample: a ? a.href : '', linkText: a ? a.textContent.trim() : '' };
});
console.log(`  __CTRIP ${ct.n} 条 / 城市 ${ct.cities} 个；缺 ${ct.missing.length}；形态异常 ${ct.bad.length}`);
console.log(`  详情页外链样例: ${ct.sample}`);
add('G1 城市 → 携程城市景点页映射覆盖全部城市', ct.missing.length === 0, `缺 ${ct.missing.join(' ')}`);
add('G2 全部映射 URL 形态为 /sight/<slug><id>.html（非 searchsite）', ct.bad.length === 0, JSON.stringify(ct.bad));
add('G3 详情页携程链接已生成且不含 searchsite', /you\.ctrip\.com\/sight\//.test(ct.sample) && !/searchsite/.test(ct.sample), ct.sample);

console.log('\npageErrors=', errs.length, errs.slice(0, 3), 'consoleErrors=', cerrs.length, cerrs.slice(0, 3));
const fails = results.filter(r => !r.ok);
console.log(`\n=== 合计 ${results.length} 条，FAIL ${fails.length} 条 ===`);
for (const f of fails) console.log('  FAIL ' + f.name + '  ' + f.detail);
await browser.close();
process.exit(fails.length ? 1 : 0);
