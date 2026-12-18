// 探针：水系标注（湖泊 / 河流名称）+ 俯视锁定（2026-12-18 需求 2）
//
// 判据 A（水系标注）
//   A1 资产已注入且条数达标（A1b 湖泊条数 / A1c 河流条数）
//   A2 全景（远景）能画出水系名
//   A2b 远景只放 rank0 地标（长江 / 太湖 这一级别）
//   A3 推近后放开 rank1 / rank2（画出里出现非 rank0 的名字）
//   A4 关闭「水系标注」开关后不再画任何水系名
//   A5 资产里必须包含的湖泊 / 河流名（对照 OSM 实际收录情况）
//
// 判据 B（俯视锁定）
//   B1 点「俯视」⇒ 相机 pitch ≈ π/2，按钮变「恢复视角」
//   B2 俯视中点一个图钉 ⇒ pitch 仍是 π/2（改前会被 focusSpot 写成 0.95 ⇒ 红）
//   B3 俯视中右键拖动 ⇒ pitch 仍是 π/2，且水平角确实变了
//   B4 再点一次「恢复视角」⇒ pitch 回到按俯视前的角度
//
// 取样前置条件（2026-12-18 修）：window.__READY 早于遮罩隐藏 + 首帧真实渲染，
// 只等 __READY + 2.5s 会拍到加载页并读到 drawn=0 ⇒ 必须等 #loading.hide 且渲染循环跑过几帧。
// 注意：headless + SwiftShader 帧率只有个位数，必须等相机收敛再读数；
// 改相机时 state.cam 与 state.cur 要一起写（本项目既有家规）。
// 运行：node build\_probe_water_topdown.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\logs\\_probe_water_topdown.log';

// 区域内必须出现的「主要」水体（OSM 收录 + 面积/长度达标）。
// 按前缀分组匹配：OSM 里阳澄湖拆成阳澄西湖/阳澄中湖/阳澄东湖，不能硬造一个「阳澄湖」。
const MUST_LAKE_GROUPS = [['太湖'], ['淀山湖'], ['阳澄']];
const MUST_RIVER_GROUPS = [['长江'], ['京杭大运河'], ['黄浦江'], ['钱塘江']];
function groupHits(groups, names) {
  return groups.map(g => {
    const hit = names.find(n => g.some(p => n.indexOf(p) === 0));
    return { prefix: g.join('/'), hit: hit || null };
  });
}

let checks = 0, fails = 0;
const add = (name, ok, detail) => {
  checks++;
  if (!ok) fails++;
  console.log((ok ? 'PASS  ' : 'FAIL  ') + name + (detail !== undefined ? '  ' + JSON.stringify(detail) : ''));
};

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
await page.goto(PAGE, { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });

// ① 加载遮罩撤下（app.js 里 setTimeout(...,'hide'), 260）
await page.waitForFunction(() => {
  const l = document.getElementById('loading');
  return !!l && l.classList.contains('hide');
}, null, { timeout: 180000 }).catch(() => console.log('WARN  加载遮罩未隐藏'));
// ② 渲染循环真的跑过几帧（tick 每帧才刷新 waterLabelStats）
await page.evaluate(() => {
  window.__probeFrames = 0;
  const step = () => { window.__probeFrames++; requestAnimationFrame(step); };
  requestAnimationFrame(step);
});
await page.waitForFunction(() => window.__probeFrames >= 6, null, { timeout: 120000 }).catch(() => {});
await page.waitForTimeout(1500);

// ---------------------------------------------------------------- B0 默认态（r93 需求 3）
// 2026-12-18 需求 3：新开页面默认「俯视 + 全景」。把新默认态纳入门禁，
// 以后谁把它改回斜视默认，这一项就会红。
const boot0 = await page.evaluate(() => ({
  pitch: window.__app.state.cam.pitch,
  topPitch: window.__app.view.topPitch,
  locked: window.__app.view.locked(),
  dist: window.__app.state.cam.dist,
  btn: document.getElementById('topBtn').textContent.trim()
}));
add('B0 默认即俯视 + 全景',
    Math.abs(boot0.pitch - boot0.topPitch) < 0.001 && boot0.locked === true &&
    boot0.dist > 900 && boot0.btn.indexOf('恢复视角') >= 0, boot0);

const settle = (ms = 90000) => page.waitForFunction(() => {
  const s = window.__app.state;
  return Math.abs(s.cur.pitch - s.cam.pitch) < 0.004 && Math.abs(s.cur.dist - s.cam.dist) < 0.6;
}, null, { timeout: ms }).then(() => true).catch(() => false);

// 等渲染循环再跑 n 帧（软件渲染下单帧可能几百 ms）
const frames = async (n = 6) => {
  const t = await page.evaluate(() => window.__probeFrames);
  await page.waitForFunction(t0 => window.__probeFrames >= t0 + 6, t, { timeout: 120000 }).catch(() => {});
};
const readWater = () => page.evaluate(() => {
  const st = window.__app.layers.waterLabels.stats();
  return {
    dist: Math.round(window.__app.state.cur.dist),
    drawn: st.drawn, cand: st.cand,
    names: st.names.map(n => ({ name: n[3], rank: n[4], kind: n[0] }))
  };
});

// ---------------------------------------------------------------- A 水系标注
const asset = await page.evaluate(() => {
  const L = window.__app.layers.waterLabels;
  const st = L.stats();
  return {
    present: L.present, total: L.total, on: L.on(),
    drawn: st.drawn, cand: st.cand,
    names: st.names.map(n => n[3]),
    items: (window.__WATERLABELS && window.__WATERLABELS.items) || [],
    counts: (window.__WATERLABELS && window.__WATERLABELS.meta && window.__WATERLABELS.meta.counts) || {}
  };
});
const lakes = asset.items.filter(i => i[0] === 0).map(i => i[3]);
const rivers = asset.items.filter(i => i[0] === 1).map(i => i[3]);

add('A1 水系资产已注入', asset.present === true, { total: asset.total, counts: asset.counts });
add('A1b 湖泊条数 ≥ 20', lakes.length >= 20, { lakes: lakes.length });
add('A1c 河流条数 ≥ 25', rivers.length >= 25, { rivers: rivers.length });

// A2 全景（远景，dist>620 ⇒ 只放 rank0）能画出水系名
const far = await readWater();
add('A2 全景能画出水系名', far.drawn > 0, { dist: far.dist, drawn: far.drawn, cand: far.cand, names: far.names.slice(0, 24) });
add('A2b 远景只放 rank0 地标', far.drawn > 0 && far.names.every(n => n.rank === 0),
    { farRanks: far.names.map(n => n.rank) });
await page.screenshot({ path: 'G:\\SH_tripmap\\build\\logs\\shot_water_far.png' });

const lakeHits = groupHits(MUST_LAKE_GROUPS, lakes);
const riverHits = groupHits(MUST_RIVER_GROUPS, rivers);
add('A5 主要湖泊都在资产里', lakeHits.every(h => h.hit), { hits: lakeHits, have: lakes.slice(0, 40) });
add('A5b 主要河流都在资产里', riverHits.every(h => h.hit), { hits: riverHits, have: rivers.slice(0, 40) });

// A3 推近到苏州 / 太湖（dist≤260 ⇒ lim=2，全 rank 放开），应出现 rank≥1 的名字
await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.lon = 120.35; s.cur.lon = 120.35;
  s.cam.lat = 31.25; s.cur.lat = 31.25;
  s.cam.dist = 240; s.cur.dist = 240;
});
await frames(8);
await page.waitForTimeout(1200);
const near = await readWater();
add('A3 推近后放开 rank1/rank2', near.drawn > 0 && near.names.some(n => n.rank >= 1),
    { dist: near.dist, drawn: near.drawn, cand: near.cand,
      ranks: near.names.map(n => n.rank), names: near.names.slice(0, 24) });
await page.screenshot({ path: 'G:\\SH_tripmap\\build\\logs\\shot_water_near.png' });

// A4 关掉开关 ⇒ 不画
await page.evaluate(() => window.__app.layers.waterLabels.set(false));
await frames(4);
await page.waitForTimeout(600);
const off = await readWater();
add('A4 关闭开关后不再画', off.drawn === 0, { drawn: off.drawn });
await page.evaluate(() => window.__app.layers.waterLabels.set(true));
await frames(4);
await page.waitForTimeout(400);

// ---------------------------------------------------------------- B 俯视锁定
// 2026-12-18 r93：默认态已是「俯视 + 全景」（boot: topLock=true, pitch=TOP_PITCH），
// 于是「点一下 ⇒ 进入俯视」不再成立——第一击变成「退出俯视」，后面 5 项被连锁带崩
// （cur≈0.74 = PANO_PITCH 回落值、按钮回 ⤓ 俯视、locked=false）。
// 判据阈值一律不动，只补一条前置：先把相机放到确定的非俯视态，再测 进入 / 保持 / 恢复。
await page.evaluate(() => { const v = window.__app.view; if (v.locked()) v.setTopDown(false); });
await settle();
const pre = await page.evaluate(() => ({
  locked: window.__app.view.locked(),
  pitch: window.__app.state.cam.pitch,
  btn: document.getElementById('topBtn').textContent.trim()
}));
add('B0b 前置：已退出俯视（未锁定）',
    pre.locked === false && pre.pitch < 1.0 && pre.btn.indexOf('俯视') >= 0, pre);

const before = await page.evaluate(() => ({
  pitch: window.__app.state.cam.pitch, bearing: window.__app.state.cam.bearing,
  btn: document.getElementById('topBtn').textContent.trim()
}));
await page.click('#topBtn');
const s1 = await settle();
const top1 = await page.evaluate(() => ({
  cur: window.__app.state.cur.pitch, target: window.__app.state.cam.pitch,
  locked: window.__app.view.locked(), btn: document.getElementById('topBtn').textContent.trim()
}));
add('B1 点俯视 ⇒ pitch ≈ π/2', s1 && Math.abs(top1.cur - Math.PI / 2) < 0.03, { settled: s1, ...top1 });
add('B1b 按钮变为「恢复视角」', top1.btn.indexOf('恢复视角') >= 0, { btn: top1.btn });
await page.screenshot({ path: 'G:\\SH_tripmap\\build\\logs\\shot_topdown.png' });

// B2 俯视中点一个可见图钉
const pin = await page.evaluate(() => {
  const p = window.__app.pins.find(p => p.screen.vis && p.screen.x > 80 && p.screen.x < 1500 &&
                                        p.screen.y > 120 && p.screen.y < 860);
  return p ? { id: p.spot.id, name: p.spot.name, x: Math.round(p.screen.x), y: Math.round(p.screen.y) } : null;
});
let b2 = { skipped: 'no visible pin' };
if (pin) {
  await page.mouse.click(pin.x, pin.y);
  const s2 = await settle(120000);
  const after = await page.evaluate(() => ({
    cur: window.__app.state.cur.pitch, target: window.__app.state.cam.pitch,
    locked: window.__app.view.locked(), active: window.__app.state.active,
    btn: document.getElementById('topBtn').textContent.trim()
  }));
  b2 = { settled: s2, ...after };
  add('B2 俯视中点图钉 ⇒ 仍是正俯视', Math.abs(after.target - Math.PI / 2) < 0.001 && Math.abs(after.cur - Math.PI / 2) < 0.05,
      { pin, ...after });
  add('B2b 点图钉确实选中了景点', !!after.active, { active: after.active });
}

// B3 俯视中右键拖动 ⇒ 只转水平角
const b3before = await page.evaluate(() => ({ pitch: window.__app.state.cam.pitch, bearing: window.__app.state.cam.bearing }));
await page.mouse.move(700, 500);
await page.mouse.down({ button: 'right' });
await page.mouse.move(820, 560, { steps: 10 });
await page.mouse.up({ button: 'right' });
await page.waitForTimeout(1500);
const b3after = await page.evaluate(() => ({ pitch: window.__app.state.cam.pitch, bearing: window.__app.state.cam.bearing }));
add('B3 右键拖动后仍是正俯视', Math.abs(b3after.pitch - Math.PI / 2) < 0.001, { before: b3before, after: b3after });
add('B3b 右键拖动仍能转水平角', Math.abs(b3after.bearing - b3before.bearing) > 0.05,
    { dBearing: +(b3after.bearing - b3before.bearing).toFixed(4) });

// B4 恢复视角
await page.click('#topBtn');
const s4 = await settle();
const after4 = await page.evaluate(() => ({
  cur: window.__app.state.cur.pitch, target: window.__app.state.cam.pitch,
  locked: window.__app.view.locked(), btn: document.getElementById('topBtn').textContent.trim()
}));
add('B4 恢复视角 ⇒ 回到原角度', s4 && Math.abs(after4.target - before.pitch) < 0.01, { before: before.pitch, ...after4 });
add('B4b 锁定已解除、按钮复原', after4.locked === false && after4.btn.indexOf('俯视') >= 0, { ...after4 });

const out = { built: new Date().toISOString(), checks, fails, errs,
  asset: { total: asset.total, counts: asset.counts, lakes: lakes.slice(0, 60), rivers: rivers.slice(0, 80) },
  far, near, b2, b3before, b3after };
fs.writeFileSync(OUT, JSON.stringify(out, null, 1), 'utf8');
console.log(`\n${checks} 项判据 / ${fails} 项失败`);
console.log('errs', JSON.stringify(errs));
await browser.close();
