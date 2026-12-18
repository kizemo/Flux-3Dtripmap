// r91 需求 4 专项：边缘区域（丽水/台州/上饶/温州/合肥/滁州 边缘县）可见度实测
// 口径：
//   1) 可见景点图钉：__app.pins 里 screen.vis 且标签 display!=='none' 的，按 spot.area 分组
//   2) 可见行政区注记：placeStats.names 里 lv=3(县) 的名字，核对目标县名是否画出
//   3) 可见山名标签：DOM 里 .lbl.peakname 且可见的文本
// 运行：node build\_probe_r91_county_labels.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\_r91_county_labels.txt';

// 用户点名的 17 个边缘区域（12 个下缘 + 5 个左缘）
const TARGETS = ['丽水市', '景宁畲族自治县', '龙泉市', '庆元县', '瑞安市', '台州市', '温岭市', '玉环市',
  '铅山县', '玉山县', '横峰县', '婺源县', '合肥市', '庐江县', '定远县', '凤阳县', '盱眙县'];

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
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(3000);

const frames = (n = 6) => page.evaluate(k => new Promise(res => {
  let i = 0; const f = () => { if (++i >= k) res(); else requestAnimationFrame(f); };
  requestAnimationFrame(f);
}), n);

// 默认全景视角（boot 自动 fit），地名注记开到镇级
await page.evaluate(() => { window.__app.layers.places.set(4); });
await frames(8);

const data = await page.evaluate(tgs => {
  const a = window.__app;
  const visPin = p => p.screen && p.screen.vis && p.label && p.label.style.display !== 'none' && p.label.offsetWidth > 0;
  const pinsByArea = {};
  let visPins = 0;
  for (const p of a.pins) {
    if (!visPin(p)) continue;
    visPins++;
    const ar = (p.spot && p.spot.area) || '(空)';
    (pinsByArea[ar] = pinsByArea[ar] || []).push({ n: p.spot.name, l: p.spot.level || '未评级' });
  }
  const st = a.layers.places.stats();
  const countyNames = st.names.filter(x => x[0] === 3).map(x => x[3]);
  const cityNames = st.names.filter(x => x[0] === 2).map(x => x[3]);
  const provNames = st.names.filter(x => x[0] === 1).map(x => x[3]);
  const mtn = Array.from(document.querySelectorAll('.lbl.peakname'))
    .filter(el => el.style.display !== 'none' && el.offsetWidth > 0)
    .map(el => (el.textContent || '').trim());
  const totByArea = {};
  for (const s of window.__SPOTS) { const ar = s.area || '(空)'; totByArea[ar] = (totByArea[ar] || 0) + 1; }
  return {
    camDist: Math.round(a.state.cur.dist),
    visPins, pinsByArea, totByArea,
    places: { prov: provNames, city: cityNames, county: countyNames },
    mtnCount: mtn.length, mtn,
    targetHit: tgs.map(t => {
      const key = Object.keys(totByArea).find(k => k === t || k.indexOf(t) >= 0);
      const vis = pinsByArea[t] ? pinsByArea[t].length : (key ? (pinsByArea[key] || []).length : 0);
      return { t, total: key ? totByArea[key] : 0, vis, inPlaces: countyNames.indexOf(t) >= 0 || cityNames.indexOf(t) >= 0 || provNames.indexOf(t) >= 0 };
    })
  };
}, TARGETS);

const L = [];
L.push(`camera dist=${data.camDist}  可见图钉=${data.visPins}  可见山名标签=${data.mtnCount}`);
L.push(`省注记(${data.places.prov.length}): ${data.places.prov.join(' ')}`);
L.push(`市注记(${data.places.city.length}): ${data.places.city.join(' ')}`);
L.push(`县注记(${data.places.county.length}): ${data.places.county.join(' ')}`);
L.push('--- 目标边缘县：总数 / 可见图钉 / 县名注记是否画出 ---');
for (const r of data.targetHit) L.push(`  ${r.t}\ttotal=${r.total}\tvisPins=${r.vis}\tinPlaces=${r.inPlaces}`);
const zero = data.targetHit.filter(r => r.total === 0).map(r => r.t);
L.push(`仍为 0 景点的目标县(${zero.length}): ${zero.join(' ') || '无'}`);
L.push(`新增三条山名是否可见: 敕木山=${data.mtn.indexOf('敕木山') >= 0} 怀玉山=${data.mtn.indexOf('怀玉山') >= 0} 圣井山=${data.mtn.indexOf('圣井山') >= 0}`);
L.push(`pageErrors=${errs.length} consoleErrors=${cerrs.length}`);

const txt = L.join('\n');
console.log(txt);
fs.writeFileSync(OUT, txt, 'utf8');
await browser.close();
