// 公路网连续性判定探针 v4（headless Edge + SwiftShader）—— 用网格真实顶点做精确投影
// v2/v3 的缺陷：用 projectGeo（按经纬度投影）取样，与实际绘制位置在近景/山区有十几像素偏差，结论被污染。
// v4 直接读 motorway 网格的 position 属性，按着色器同一变换（z*uVex + uLift）投影到屏幕，
// 再用遮罩纹理（uMask.image.data）剔除范围外顶点，判据不受投影误差影响。
// 变体：depth（默认，开深度测试）/ nodepth（关深度测试）—— 若关深度后命中率大幅上升 ⇒ 公路被地形埋掉。
// 运行：node build\_probe_road_continuity.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_probe_road_continuity.log';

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

const setCam = c => page.evaluate(v => {
  const s = window.__app.state; Object.assign(s.cam, v); Object.assign(s.cur, v);
}, c);
const frames = (n = 3) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

const measure = variant => page.evaluate(variant => {
  const a = window.__app;
  const meshes = [];
  a.scene.traverse(o => {
    if (o.isMesh && o.material && o.material.uniforms && o.material.uniforms.uRoadW) meshes.push(o);
  });
  const mw = meshes.find(m => m.material.uniforms.uColor && m.material.uniforms.uColor.value.getHexString() === 'ff4b3e') || meshes[0];
  const mt = mw.material, u = mt.uniforms;
  if (mt.__od === undefined) mt.__od = mt.depthTest;
  mt.depthTest = variant === 'nodepth' ? false : mt.__od;
  mt.needsUpdate = true;

  const c = document.getElementById('gl');
  const W = c.clientWidth, H = c.clientHeight;
  const grab = () => {
    a.renderer.render(a.scene, a.camera);
    const t = document.createElement('canvas'); t.width = W; t.height = H;
    const g = t.getContext('2d'); g.drawImage(c, 0, 0);
    return g.getImageData(0, 0, W, H).data;
  };
  const all = meshes;
  all.forEach(m => { m.visible = true; });
  const on = grab();
  all.forEach(m => { m.visible = false; });
  const off = grab();
  all.forEach(m => { m.visible = true; });

  const RGB = [255, 75, 62];
  const changed = (x, y) => {
    if (x < 0 || y < 0 || x >= W || y >= H) return false;
    const i = (y * W + x) * 4;
    return Math.abs(on[i] - off[i]) + Math.abs(on[i + 1] - off[i + 1]) + Math.abs(on[i + 2] - off[i + 2]) > 40;
  };
  const roadColor = (x, y) => {
    if (x < 0 || y < 0 || x >= W || y >= H) return false;
    const i = (y * W + x) * 4;
    return Math.abs(on[i] - RGB[0]) < 26 && Math.abs(on[i + 1] - RGB[1]) < 30 && Math.abs(on[i + 2] - RGB[2]) < 30;
  };
  const scan = (x, y, r, fn) => {
    const xi = Math.round(x), yi = Math.round(y);
    for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) if (fn(xi + dx, yi + dy)) return true;
    return false;
  };
  const ink = (x, y, r) => {
    const xi = Math.round(x), yi = Math.round(y); let n = 0;
    for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) if (changed(xi + dx, yi + dy)) n++;
    return n;
  };

  // 遮罩：与着色器同口径（vUv = x/MW+0.5, 0.5-y/MH），白(255)=范围外
  const maskImg = u.uMask.value.image, MD = maskImg.data, MW_ = maskImg.width, MH_ = maskImg.height;
  const size = u.uSize.value;
  const maskAtWorld = (x, y) => {
    const uu = x / size.x + 0.5, vv = 0.5 - y / size.y;
    const px = Math.min(MW_ - 1, Math.max(0, Math.floor(uu * MW_)));
    const py = Math.min(MH_ - 1, Math.max(0, Math.floor(vv * MH_)));
    return MD[py * MW_ + px] / 255;
  };

  const pos = mw.geometry.attributes.position.array;
  const pts = pos.length / 6;
  let samples = 0, c1 = 0, c3 = 0, d3 = 0, inkSum = 0, clipped = 0;
  for (let i = 0; i < pts; i++) {
    const x = pos[i * 6], y = pos[i * 6 + 1], z = pos[i * 6 + 2];
    if (maskAtWorld(x, y) > 0.5) { clipped++; continue; }
    const s = a.screenOf({ x, y, z: z * u.uVex.value + u.uLift.value });
    if (!s || s.z >= 1) continue;
    if (s.x < 30 || s.x > W - 30 || s.y < 30 || s.y > H - 30) continue;
    samples++;
    if (scan(s.x, s.y, 1, roadColor)) c1++;
    if (scan(s.x, s.y, 3, roadColor)) c3++;
    if (scan(s.x, s.y, 3, changed)) d3++;
    inkSum += ink(s.x, s.y, 10);
  }
  const r4 = v => samples ? +(v / samples).toFixed(4) : null;
  return {
    variant, points: pts, samples, clipped,
    colorHit1: r4(c1), colorHit3: r4(c3), diffHit3: r4(d3),
    widthPx: samples ? +(inkSum / samples / 21).toFixed(2) : null,
    vex: +u.uVex.value.toFixed(3), lift: +u.uLift.value.toFixed(4), roadW: +u.uRoadW.value.toFixed(4),
    dist: +a.state.cur.dist.toFixed(1), pitch: +a.state.cur.pitch.toFixed(3)
  };
}, variant);

const cams = [
  { name: 'overview', cam: { lon: 119.9, lat: 31.6, dist: 1080, pitch: 0.74, bearing: 0 } },
  { name: 'mid', cam: { lon: 120.2, lat: 30.6, dist: 320, pitch: 0.85, bearing: 0 } },
  { name: 'close', cam: { lon: 120.2, lat: 30.6, dist: 120, pitch: 0.85, bearing: 0 } }
];
const out = [];
for (const { name, cam } of cams) {
  await setCam(cam);
  await frames(4);
  for (const v of ['depth', 'nodepth']) {
    const r = await measure(v);
    r.cam = name;
    out.push(r);
    console.log(`${name.padEnd(9)} ${v.padEnd(8)} n=${String(r.samples).padStart(6)} color1=${r.colorHit1} color3=${r.colorHit3} diff3=${r.diffHit3} width=${r.widthPx}px clipped=${r.clipped} vex=${r.vex} lift=${r.lift}`);
    await frames(2);
  }
}
fs.writeFileSync(OUT, JSON.stringify({ errs, out }, null, 2) + '\n', 'utf8');
console.log('pageErrors=' + errs.length, '→ ' + OUT);
await browser.close();
