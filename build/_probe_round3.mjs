// 第三轮探针：边界内空洞 / 景点名称显示 / 俯视按钮 —— 改前改后成对取证
// 判据：
//   1) cityMask：关键城市中心的遮罩值（>0.5 = 范围外，被渲染成深蓝）。马鞍山市应从 >0.5 变成 0。
//   2) baseline.byTier / anhui：默认全景（dist=1080）下各层级景点名称标签的显示数；安徽各站应全部 shown。
//   3) topBtn：是否存在俯视按钮；点击后等相机收敛，cur.pitch 应 ≈ π/2（1.5708，正俯视），再点一次恢复原角度。
// 注意：headless + SwiftShader 帧率只有个位数，固定等待会取到缓动中途的值 ⇒ 必须等收敛再读数。
// 运行：node build\_probe_round3.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_probe_round3.log';

const CITIES = [
  ['马鞍山市', 118.5079, 31.6894], ['合肥市', 117.283, 31.8612], ['滁州市', 118.3163, 32.3036],
  ['铜陵市', 117.8166, 30.9299], ['安庆市', 117.0436, 30.5088], ['六安市', 116.5077, 31.7529],
  ['金华市', 119.6495, 29.0895], ['丽水市', 119.9218, 28.452], ['淮安市', 119.0213, 33.5975],
  ['徐州市', 117.1848, 34.2618], ['杭州市', 120.1536, 30.2875], ['南京市', 118.7674, 32.0415],
  ['上海市', 121.4726, 31.2317]
];
const AHUI = ['合肥', '滁州', '芜湖', '宣城', '黄山', '池州'];

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e).slice(0, 300)));
await page.goto(PAGE, { waitUntil: 'load', timeout: 180000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(2500);

const snap = () => page.evaluate(ahui => {
  const a = window.__app;
  const pins = a.pins.map(p => ({
    name: p.spot.name, city: p.spot.city, tier: p.spot.tier, drive: p.spot.driveMin,
    vis: p.screen.vis, shown: p.label.style.display !== 'none',
    mode: p.lmode || null,
    mask: +a.maskAtGeo(p.spot.lon, p.spot.lat).toFixed(3)
  }));
  const byTier = {};
  pins.forEach(p => {
    const k = byTier[p.tier] || (byTier[p.tier] = { total: 0, vis: 0, shown: 0 });
    k.total++; if (p.vis) k.vis++; if (p.shown) k.shown++;
  });
  const modes = {};
  pins.forEach(p => { if (p.shown) modes[p.mode] = (modes[p.mode] || 0) + 1; });
  const b = document.getElementById('topBtn');
  return {
    cam: { dist: Math.round(a.state.cur.dist), pitch: +a.state.cur.pitch.toFixed(4), bearing: +a.state.cur.bearing.toFixed(3) },
    target: { dist: Math.round(a.state.cam.dist), pitch: +a.state.cam.pitch.toFixed(4) },
    region: a.region,
    byTier, modes, shownTotal: pins.filter(p => p.shown).length, pinTotal: pins.length,
    anhui: pins.filter(p => ahui.includes(p.city)).map(p => `${p.name}|${p.city}|${p.tier}|vis=${p.vis}|shown=${p.shown}|mode=${p.mode}|mask=${p.mask}`),
    hidden: pins.filter(p => !p.shown).map(p => `${p.name}|${p.city}|${p.tier}`),
    topBtn: b ? { exists: true, text: b.textContent.trim(), on: b.classList.contains('on') } : { exists: false }
  };
}, AHUI);

const cityMask = () => page.evaluate(cs => cs.map(c => ({
  name: c[0], mask: +window.__app.maskAtGeo(c[1], c[2]).toFixed(3)
})), CITIES);

// 等相机缓动收敛（headless 帧率极低，固定等待会取到中途值）
const settle = () => page.waitForFunction(() => {
  const s = window.__app.state;
  return Math.abs(s.cur.pitch - s.cam.pitch) < 0.004 && Math.abs(s.cur.dist - s.cam.dist) < 0.5;
}, null, { timeout: 90000 }).then(() => true).catch(() => false);

const out = { built: new Date().toISOString(), errs, baseline: await snap(), cityMask: await cityMask() };
if (out.baseline.topBtn.exists) {
  await page.click('#topBtn');
  out.settledTop = await settle();
  out.afterTop = await snap();
  await page.click('#topBtn');
  out.settledRestore = await settle();
  out.afterRestore = await snap();
}

fs.writeFileSync(OUT, JSON.stringify(out, null, 1), 'utf8');
console.log('written', OUT, fs.statSync(OUT).size, 'bytes');
console.log('errs', JSON.stringify(errs));
console.log('region', JSON.stringify(out.baseline.region));
console.log('cityMask', JSON.stringify(out.cityMask));
console.log('byTier', JSON.stringify(out.baseline.byTier), 'shown', out.baseline.shownTotal + '/' + out.baseline.pinTotal, 'modes', JSON.stringify(out.baseline.modes));
console.log('anhui', JSON.stringify(out.baseline.anhui));
console.log('hidden', JSON.stringify(out.baseline.hidden));
console.log('topBtn', JSON.stringify(out.baseline.topBtn));
if (out.afterTop) console.log('afterTop settled=' + out.settledTop, 'cur', out.afterTop.cam.pitch, 'target', out.afterTop.target.pitch, 'btn', JSON.stringify(out.afterTop.topBtn));
if (out.afterRestore) console.log('afterRestore settled=' + out.settledRestore, 'cur', out.afterRestore.cam.pitch, 'target', out.afterRestore.target.pitch, 'btn', JSON.stringify(out.afterRestore.topBtn));
await browser.close();
