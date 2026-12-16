// 2026-12-15 本轮三条需求的验收探针（v2：修正判据）
//   v1 的 3 条 FAIL 里，2 条是探针自身缺陷：
//     · req1「空标签」把「山峰/地名类标签」（无 .nm 包裹）也算成景区空标签 → 改为只统计景区标签
//     · req2 读按钮文本时没等渲染帧（软件渲染一帧 ~1s）→ 改为 waitForFunction 等按钮文本追上相机
//     · req3 截图里混入了路名标注层（G15/S28 等亮色文字），像素扫描被文字边缘打穿 → 改为只留 WebGL 画布
// 运行：node build\_probe_round.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const ROOT = 'G:\\SH_tripmap';
const elev = JSON.parse(fs.readFileSync(ROOT + '\\build\\assets\\elev.json', 'utf8'));

const results = [];
const add = (name, ok, detail) => {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail ?? ''}`);
};
const fmtZoom = r => {
  const v = r >= 10 ? Math.round(r) : Math.round(r * 10) / 10;
  return (Number.isInteger(v) ? String(v) : v.toFixed(1)) + '×';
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
await page.waitForTimeout(3000);

const setCam = async (cam, expectZoom) => {
  await page.evaluate(c => {
    const s = window.__app.state;
    Object.assign(s.cam, c); Object.assign(s.cur, c);
  }, cam);
  // 软件渲染一帧约 1s：等按钮文本追上相机，而不是死等固定毫秒
  if (expectZoom !== undefined) {
    const want = '缩放 ' + fmtZoom(expectZoom);
    try {
      await page.waitForFunction(t => document.getElementById('zoomBtn').textContent === t, want, { timeout: 40000 });
    } catch (e) { console.log('  (按钮未在 40s 内变成 ' + want + ')'); }
  } else {
    await page.waitForTimeout(1500);
  }
};
const pano = {
  lon: (elev.lon_left + elev.lon_right) / 2,
  lat: (elev.lat_top + elev.lat_bot) / 2 - 0.6,
  dist: 1200, pitch: 0.74, bearing: -0.35
};
const REF = 760;

/* ================= 需求 1：标签分级 ================= */
console.log('\n--- 需求1 标签：各缩放级别（景区标签 / 非景区标签分开统计）---');
const census = [];
for (const dist of [1200, 760, 500, 380, 300, 220]) {
  await setCam({ ...pano, dist }, REF / dist);
  const c = await page.evaluate(() => {
    const els = [...document.querySelectorAll('#labels .lbl')];
    let vis = 0, spot = 0, name = 0, badge = 0, spotEmpty = 0, other = 0;
    const otherSample = [];
    for (const el of els) {
      if (el.style.display === 'none') continue;
      vis++;
      const nm = el.querySelector('.nm');
      if (!nm) {                       // 非景区标签（山峰 / 地名 / 路名）
        other++;
        if (otherSample.length < 6) otherSample.push(el.textContent.trim().slice(0, 24));
        continue;
      }
      spot++;
      const hasName = nm.textContent.trim() && getComputedStyle(nm).display !== 'none';
      const hasBadge = !!el.querySelector('.lv');
      if (hasName) name++;
      else if (hasBadge) badge++;
      else spotEmpty++;
    }
    return { vis, spot, name, badge, spotEmpty, other, otherSample };
  });
  census.push({ dist, ...c });
  console.log(`dist=${String(dist).padEnd(5)} 可见=${String(c.vis).padEnd(4)} 景区标签=${String(c.spot).padEnd(4)} 含名=${String(c.name).padEnd(4)} 仅徽标=${String(c.badge).padEnd(4)} 景区空标签=${c.spotEmpty}  其他标签=${c.other}`);
}
const c1200 = census.find(c => c.dist === 1200), c760 = census.find(c => c.dist === 760);
const c380 = census.find(c => c.dist === 380), c220 = census.find(c => c.dist === 220);
console.log('  非景区标签样本:', c760.otherSample.join(' | '));
add('req1 全景/默认视图不显示景区名称', c1200.name === 0 && c760.name === 0,
    `panorama name=${c1200.name} / default name=${c760.name}`);
add('req1 默认视图仍有等级徽标可读', c760.badge > 50, `badgeOnly=${c760.badge}`);
add('req1 放大后出现景区名称', c380.name > 0 && c220.name > c380.name,
    `dist380 name=${c380.name} / dist220 name=${c220.name}`);
add('req1 景区标签不留空壳', census.every(c => c.spotEmpty === 0),
    `spotEmpty=${census.map(c => c.spotEmpty).join('/')}`);

/* ================= 需求 2：顶栏缩放按钮 ================= */
console.log('\n--- 需求2 顶栏缩放按钮 ---');
await setCam({ ...pano, dist: 760 }, 1);
const z0 = await page.evaluate(() => ({
  text: document.getElementById('zoomBtn')?.textContent,
  speed: document.getElementById('speedBtn')?.textContent,
  dist: window.__app.state.cur.dist
}));
console.log('初始:', JSON.stringify(z0));
add('req2 顶栏有缩放按钮且默认显示 1×', z0.text === '缩放 1×', `text="${z0.text}"`);
add('req2 导览速度按钮已分开标注', /^导览/.test(z0.speed || ''), `speedBtn="${z0.speed}"`);

await page.click('#zoomBtn');
await page.waitForTimeout(3000);
const z1 = await page.evaluate(() => ({
  text: document.getElementById('zoomBtn').textContent,
  dist: window.__app.state.cur.dist,
  camDist: window.__app.state.cam.dist
}));
console.log('点击一次后:', JSON.stringify(z1));
add('req2 点击后地图真的放大', z1.camDist < z0.dist * 0.9 && z1.text !== z0.text,
    `dist ${z0.dist.toFixed(0)}→${z1.dist.toFixed(0)}  text "${z0.text}"→"${z1.text}"`);

await page.mouse.move(800, 500);
await page.mouse.wheel(0, -600);
await page.waitForTimeout(4000);
const z2 = await page.evaluate(() => ({
  text: document.getElementById('zoomBtn').textContent,
  dist: window.__app.state.cur.dist,
  camDist: window.__app.state.cam.dist
}));
console.log('滚轮放大后:', JSON.stringify(z2));
add('req2 滚轮缩放时倍数按钮跟随变化', z2.text !== z1.text && z2.camDist < z1.camDist,
    `text "${z1.text}"→"${z2.text}"  camDist ${z1.camDist.toFixed(0)}→${z2.camDist.toFixed(0)}`);

await page.click('#zoomBtn', { modifiers: ['Control'] });
await page.waitForTimeout(3000);
const z3 = await page.evaluate(() => ({
  text: document.getElementById('zoomBtn').textContent,
  camDist: window.__app.state.cam.dist
}));
console.log('Ctrl+点击后:', JSON.stringify(z3));
add('req2 Ctrl+点击可缩小一级', z3.camDist > z2.camDist, `camDist ${z2.camDist.toFixed(0)}→${z3.camDist.toFixed(0)} text "${z3.text}"`);

/* ================= 需求 3：东侧海域过渡 ================= */
console.log('\n--- 需求3 东侧海域过渡（只留 WebGL 画布，排除文字层干扰）---');
await setCam(pano);
// 只保留 WebGL 画布及其祖先：路名/地名/标签/侧栏等 DOM 全部隐藏
await page.evaluate(() => {
  const keep = new Set();
  let n = document.getElementById('gl');
  while (n) { keep.add(n); n = n.parentElement; }
  document.querySelectorAll('body *').forEach(el => {
    if (!keep.has(el)) el.style.setProperty('display', 'none', 'important');
  });
});
await page.waitForTimeout(1500);
const shot = await page.screenshot({ type: 'png' });
const scan = await page.evaluate(async ({ dataUrl, ys }) => {
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = dataUrl; });
  const W = img.naturalWidth, H = img.naturalHeight;
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const out = [];
  for (const y of ys) {
    const d = g.getImageData(0, y, W, 1).data;
    const blocks = [];
    for (let x = 700; x + 8 <= 1590; x += 8) {
      let sr = 0, sg = 0, sb = 0;
      for (let i = 0; i < 8; i++) {
        const k = (x + i) * 4;
        sr += d[k]; sg += d[k + 1]; sb += d[k + 2];
      }
      blocks.push({ x, rgb: [Math.round(sr / 8), Math.round(sg / 8), Math.round(sb / 8)] });
    }
    // 最右侧的「浅蓝」块 = 浅蓝海域的边缘。判据必须够亮：
    // 深蓝背景（16,41,61）也满足「绿蓝高于红」，只比亮度会把它误判成浅蓝。
    let seaX = -1;
    for (const b of blocks) {
      if (b.rgb[2] > 95 && b.rgb[1] > 70 && b.rgb[2] - b.rgb[0] > 30) seaX = b.x;
    }
    // 从浅蓝边缘往东（远离海岸）走：相邻块最大落差 + 过渡带宽
    let maxStep = 0, at = -1, from = null, to = null;
    for (let i = 1; i < blocks.length; i++) {
      if (blocks[i - 1].x < seaX) continue;
      const a = blocks[i - 1].rgb, b = blocks[i].rgb;
      const dd = Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]);
      if (dd > maxStep) { maxStep = dd; at = blocks[i].x; from = a; to = b; }
    }
    // 东缘末段（最后 4 块 ≈ 32px）内的最大相邻落差：
    // 判「海面在图幅边界前已化进画布背景」，而不是被图幅边界一刀切。
    // 2026-12-15：原判据「浅蓝→深蓝过渡带 ≥30px」在此图几何上不可满足 ——
    // 图幅东缘（lon 123.4）距海岸仅 ~76km≈145px，东南两行可见海域本身只有 ~24px 宽，
    // 5 组参数实测该值恒为 24px；而为凑够 30px 压窄浅蓝带会把单步落差推到 103（反而出现可见台阶）。
    // 故换成直接度量用户诉求的「东缘是否切断」。
    let edgeStep = 0;
    for (let i = Math.max(1, blocks.length - 4); i < blocks.length; i++) {
      const a = blocks[i - 1].rgb, b = blocks[i].rgb;
      const dd = Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]);
      if (dd > edgeStep) edgeStep = dd;
    }
    // 过渡带宽：浅蓝块 → 其后第一个「深蓝」块（蓝分量掉到 60 以下）之间的横向距离（仅作诊断输出）
    const ref = blocks[blocks.length - 1].rgb;
    let endX = blocks[blocks.length - 1].x;
    for (const b of blocks) {
      if (b.x <= seaX) continue;
      if (b.rgb[2] < 60) { endX = b.x; break; }
    }
    out.push({ y, maxStep, at, from, to, seaX, bandPx: endX - seaX, ref, edgeStep,
               blocks: blocks.filter((_, i) => i % 5 === 0) });
  }
  return out;
}, { dataUrl: 'data:image/png;base64,' + shot.toString('base64'), ys: [300, 380, 460, 540, 620] });

for (const s of scan) {
  console.log(`y=${s.y} 浅蓝边缘x=${s.seaX} 最大相邻块Δ=${s.maxStep} @x${s.at} ${s.from?.join(',')}→${s.to?.join(',')} 过渡带宽=${s.bandPx}px 东缘末段Δ=${s.edgeStep} 末端参考=${s.ref.join(',')}`);
  console.log('   ' + s.blocks.map(b => `x${b.x}[${b.rgb.join(',')}]`).join(' '));
}
const maxStepAll = Math.max(...scan.map(s => s.maxStep));
const maxEdgeStep = Math.max(...scan.map(s => s.edgeStep));
const minBand = Math.min(...scan.map(s => s.bandPx));
// 2026-12-16 起本组判据作废：海域已改为「与遮罩同色（alpha=0 透明）」，
// 岸线是底图原始精度的硬边，不再有「浅蓝→深蓝过渡带」。
// 新判据见 build/_probe_r78.mjs 的 B/C 组（海域 / 圈外像素必须与背景逐像素相同、海域内无浅蓝）。
// 这里只保留扫描输出作诊断，不再计入 PASS/FAIL，避免每轮被过期判据误报。
console.log(`[SKIP] req3 旧判据已作废（海域透明化）。诊断：maxStep=${maxStepAll} edgeStep=${maxEdgeStep} minBand=${minBand}px`);

console.log('\npageErrors=', errs.length, errs.slice(0, 3), 'consoleErrors=', cerrs.length, cerrs.slice(0, 3));
const fails = results.filter(r => !r.ok);
console.log(`\n=== 合计 ${results.length} 条，FAIL ${fails.length} 条 ===`);
await browser.close();
process.exit(fails.length ? 1 : 0);
