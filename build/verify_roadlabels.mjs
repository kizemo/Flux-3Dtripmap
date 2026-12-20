// 公路名称标注（卫星模式）专项验收
// 判据原则：每条断言都有好/坏两侧样本（开/关、卫星/地图），不依赖人工看图。
// 运行：node build\verify_roadlabels.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
import { fileURLToPath as __f2p, pathToFileURL as __p2u } from 'node:url';
import __np from 'node:path';
const ROOT = __np.resolve(__np.dirname(__f2p(import.meta.url)), '..');
const PAGE = __p2u(__np.join(ROOT, 'dist/sh/index.html')).href;
const OUT = __np.join(ROOT, 'build', 'verify');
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

await page.goto(PAGE, { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
await page.waitForTimeout(2500);

const frames = (n = 3) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);
const setCam = c => page.evaluate(v => {
  const s = window.__app.state;
  Object.assign(s.cam, v); Object.assign(s.cur, v);
}, c);
const settleBase = async () => {
  for (let i = 0; i < 120; i++) {
    const k = await page.evaluate(() => ({ want: window.__app.layers.base.want(), kind: window.__app.layers.base.kind() }));
    if (k.want === k.kind) { await frames(3); return k.kind; }
    await page.waitForTimeout(250);
  }
  return page.evaluate(() => window.__app.layers.base.kind());
};
const rl = () => page.evaluate(() => {
  const L = window.__app.layers.roadLabels;
  return { present: L.present, total: L.total, on: L.on(), active: L.active(),
           mode: window.__app.layers.base.mode(), roadOn: window.__app.layers.roads.on(),
           stats: L.stats() };
});
// geo 画布上某个标注点附近是否真的落下了文字像素（不透明像素数）
const inkAt = pts => page.evaluate(list => {
  const c = document.getElementById('geo');
  const g = c.getContext('2d');
  const W = c.width, H = c.height, dpr = c.width / c.clientWidth;
  let ok = 0, ink = 0;
  for (const [x, y] of list) {
    const x0 = Math.round((x - 26) * dpr), y0 = Math.round((y - 16) * dpr);
    const w = Math.round(52 * dpr), h = Math.round(22 * dpr);
    if (x0 < 0 || y0 < 0 || x0 + w > W || y0 + h > H) continue;
    const d = g.getImageData(x0, y0, w, h).data;
    let n = 0;
    for (let i = 3; i < d.length; i += 4) if (d[i] > 40) n++;
    if (n > 20) ok++;
    ink += n;
  }
  return { ok, cand: list.length, ink };
}, pts);

const checks = [];
const add = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail ?? ''}`); };

/* ---------- 0. 运行环境 ---------- */
await setCam({ lon: 119.6, lat: 30.9, dist: 620, bearing: -0.42, pitch: 0.95 });
await frames(3);
add('页面无 pageError / console.error', errs.length === 0 && cerrs.length === 0, `pageErrors=${errs.length} consoleErrors=${cerrs.length}`);

/* ---------- 1. 资产已内联 ---------- */
const a0 = await rl();
add('路名标注资产已内联且非空', a0.present && a0.total > 100, `present=${a0.present} total=${a0.total}`);

/* ---------- 2. 地图模式也标（2026-12-13e：底图改为无路无字，路名只能来自这个文本图层） ---------- */
const m0 = await rl();
add('地图模式也画路名标注（底图不再烘焙路名）', m0.mode === 'map' && m0.active === true && m0.stats.drawn > 0,
    `mode=${m0.mode} active=${m0.active} cand=${m0.stats.cand} drawn=${m0.stats.drawn}`);

/* ---------- 3. 好样本侧：真实点击切卫星模式 ---------- */
await page.click('#baseSeg button[data-mode="sat"]');
await settleBase();
await frames(3);
const s1 = await rl();
add('点击「卫星」后路名标注生效（active=true 且实际画出 > 0 条）',
    s1.mode === 'sat' && s1.active === true && s1.stats.drawn > 0,
    `mode=${s1.mode} active=${s1.active} cand=${s1.stats.cand} drawn=${s1.stats.drawn}`);
const names1 = s1.stats.names;
add('画出的标注文字非空且格式合理（编号 G/S+数字 或 中文路名）',
    names1.length > 0 && names1.every(n => /^[A-Z]{1,2}\d{1,4}$/.test(n[3]) || /[\u4e00-\u9fa5]/.test(n[3])),
    `例：${names1.slice(0, 10).map(n => n[3]).join(' / ')}`);

/* ---------- 4. 画布像素：标注真的画上去了 ---------- */
const pts = names1.slice(0, 40).map(n => [n[4], n[5]]);
const ink = await inkAt(pts);
add('标注位置在叠加画布上确有文字像素（抽样窗口内不透明像素 > 20）',
    ink.cand > 0 && ink.ok >= Math.ceil(ink.cand * 0.9), `命中 ${ink.ok}/${ink.cand}，累计像素 ${ink.ink}`);

/* ---------- 5. 坏样本侧：真实点击关掉「路名标注」复选框 ---------- */
await page.click('#lyRoadName');
await frames(3);
const s2 = await rl();
add('关掉「路名标注」后 drawn 归零（机制可逆）', s2.on === false && s2.active === false && s2.stats.drawn === 0,
    `on=${s2.on} active=${s2.active} drawn=${s2.stats.drawn}`);
await page.click('#lyRoadName');
await frames(3);
const s3 = await rl();
add('重新打开后标注恢复（drawn 回到 > 0）', s3.on === true && s3.stats.drawn > 0, `drawn=${s3.stats.drawn}`);

/* ---------- 6. 关掉公路网 ⇒ 标注一并消失 ---------- */
await page.evaluate(() => window.__app.layers.roads.set(false));
await frames(3);
const s4 = await rl();
add('卫星模式关公路网后路名标注一并关闭', s4.roadOn === false && s4.active === false && s4.stats.drawn === 0,
    `roadOn=${s4.roadOn} active=${s4.active} drawn=${s4.stats.drawn}`);
await page.evaluate(() => window.__app.layers.roads.set(true));
await frames(3);
const s5 = await rl();
add('重新打开公路网后标注恢复', s5.roadOn === true && s5.stats.drawn > 0, `drawn=${s5.stats.drawn}`);

/* ---------- 7. 不与地名 / 图钉标签打架 ---------- */
const overlap = await page.evaluate(() => {
  const st = window.__app.layers.roadLabels.stats();     // 运行时导出的真实文字框
  const boxes = window.__app.layers.places.stats().boxes;
  let bad = 0;
  for (const b of st.boxes) {
    for (const p of boxes) {
      if (b[2] > p[0] && b[0] < p[2] && b[3] > p[1] && b[1] < p[3]) { bad++; break; }
    }
  }
  return { drawn: st.boxes.length, bad };
});
add('路名标注不与地名标签重叠', overlap.drawn > 0 && overlap.bad === 0, `drawn=${overlap.drawn} 重叠=${overlap.bad}`);

/* ---------- 8. 5 小时范围外不标 ---------- */
const outside = await page.evaluate(() => {
  const a = window.__app, st = a.layers.roadLabels.stats();
  let bad = 0;
  for (const n of st.names) if (a.maskAtGeo(n[1], n[2]) > 0.5) bad++;
  return { drawn: st.names.length, bad };
});
add('5 小时范围外（深蓝区）不画路名标注', outside.bad === 0, `drawn=${outside.drawn} 越界=${outside.bad}`);

/* ---------- 9. 资产侧：编号覆盖主要干线 ---------- */
const asset = JSON.parse(fs.readFileSync(ROOT + '\\regions\\sh\\assets\\road_labels.json', 'utf8'));
const texts = new Set(asset.items.map(i => i[3]));
const must = ['G2', 'G60', 'G15'];
const miss = must.filter(m => !texts.has(m));
add('资产包含主要干线编号（G2 / G60 / G15）', miss.length === 0, `共 ${asset.items.length} 条，缺：${miss.join(',') || '无'}`);

await page.screenshot({ path: OUT + '\\roadlabels_sat.png' });
add('收尾：仍无 pageError / console.error', errs.length === 0 && cerrs.length === 0, `pageErrors=${errs.length} consoleErrors=${cerrs.length}`);

const fails = checks.filter(c => !c.ok);
console.log(`\n${checks.length - fails.length}/${checks.length} PASS`);
fs.writeFileSync(ROOT + '\\build\\verify_roadlabels.log',
  checks.map(c => `${c.ok ? 'PASS' : 'FAIL'}  ${c.name}  ${c.detail ?? ''}`).join('\n') + `\n\n${checks.length - fails.length}/${checks.length} PASS\n`, 'utf8');
await browser.close();
process.exit(fails.length ? 1 : 0);
