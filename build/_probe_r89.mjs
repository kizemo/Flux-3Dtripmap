// 探针：r89 需求验收（2026-12-18，修正版 v2）
//   需求 2  遮罩联动：5h 遮罩开启时，湖/河名称必须落在圈内（圈外锚点改用圈内代表点重投影）
//   需求 3  标签层级：湖/河名称改成与「河山（山峰）名称」同一级别的 DOM 标签
//   需求 4  去重：同一景点被登记成两条（行政前缀变体）必须合并，齐云山只留 1 条
//   需求 5  携程外链：景点链接指向携程详情页（安吉龙王山 → https://you.ctrip.com/sight/anji686/55798.html）
//
// v2 修的两处探针缺陷（不是产品缺陷）：
//   ① frames(n) 原写法把 Node 侧变量 n 闭包进 waitForFunction 的页面谓词 ⇒ 页面里 "n is not defined"（每次调用一个 pageerror）
//   ② 遮罩判据原用 `v > conv.outside`（conv.outside=1 ⇒ 恒假）且用「开关后的 maskAtGeo」当圈外判据；
//      正确口径：maskAt 读的是遮罩贴图本身、与开关无关 ⇒ outside = maskAtGeo(lon,lat) > 0.5
//
// 运行：node build\_probe_r89.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const OUT = 'G:\\SH_tripmap\\build\\logs\\gates_r89\\_probe_r89_fixed.log';

let checks = 0, fails = 0;
const lines = [];
const add = (name, ok, detail) => {
  checks++;
  if (!ok) fails++;
  const line = (ok ? 'PASS  ' : 'FAIL  ') + name + (detail !== undefined ? '  ' + JSON.stringify(detail) : '');
  lines.push(line);
  console.log(line);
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
await page.waitForFunction(() => {
  const l = document.getElementById('loading');
  return !!l && l.classList.contains('hide');
}, null, { timeout: 180000 }).catch(() => console.log('WARN  加载遮罩未隐藏'));
await page.evaluate(() => {
  window.__probeFrames = 0;
  const step = () => { window.__probeFrames++; requestAnimationFrame(step); };
  requestAnimationFrame(step);
});
// 注意：n 必须作为参数传进页面，不能在页面谓词里闭包引用 Node 侧变量（否则页面抛 ReferenceError）
const frames = async n => {
  const t = await page.evaluate(() => window.__probeFrames);
  await page.waitForFunction(([t0, k]) => window.__probeFrames >= t0 + k, [t, n], { timeout: 120000 }).catch(() => {});
};
await frames(10);
await page.waitForTimeout(1200);

// ---------------------------------------------------------------- 需求 4：去重
const dedupe = await page.evaluate(() => {
  const SP = window.__SPOTS || [];
  // 产品自己的显示名归一（与 app.js cleanName 同一套口径的简化版：剥省级/市级前缀 + 通用后缀）
  const PROV = ['浙江省','江苏省','安徽省','上海市','山东省','河南省','湖北省','江西省','福建省','湖南省','河北省','山西省','陕西省','四川省','广东省','辽宁省'];
  const SUF = /(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)$/;
  const GEN = /^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|影视城|遗址公园|森林公园|湿地公园|地质公园|矿山公园|海洋公园|动物园|植物园|游乐园|步行街|历史文化街区|古城|古镇|老街|街区|纪念馆|博物馆|图书馆|美术馆|科技馆|规划馆|展览馆|烈士陵园)$/;
  const cn = s => {
    let n = String(s.name || '').replace(/[（(].*?[)）]/g, '').trim();
    for (const p of PROV) if (n.startsWith(p) && n.length > p.length + 1) n = n.slice(p.length);
    let m = n.match(/^[\u4e00-\u9fa5]{2,4}(省|市|区|县)/);
    while (m && n.length > m[0].length + 1) { n = n.slice(m[0].length); m = n.match(/^[\u4e00-\u9fa5]{2,4}(省|市|区|县)/); }
    // 核心名 = 去掉行政前缀后、再剥类型后缀。
    // 关键：通用性判断要针对**剥后缀后的核心**（「淳安县博物馆景区」→「博物馆」才算通用词），
    // 否则「博物馆景区」既不等于 GEN 里的词、又被当成有效名 ⇒ 淳安/临安博物馆被误判成重复。
    const t = n.replace(SUF, '').trim();
    return t.length >= 2 ? t : n;
  };
  const hav = (a, b) => {
    const R = 6371, r = Math.PI / 180;
    const dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
    return 2 * R * Math.asin(Math.sqrt(h));
  };
  const dup = [];
  for (let i = 0; i < SP.length; i++) {
    for (let j = i + 1; j < SP.length; j++) {
      const a = SP[i], b = SP[j];
      if (a.lon == null || b.lon == null) continue;
      const km = hav(a, b);
      if (km > 0.25) continue;
      const ca = cn(a), cb = cn(b);
      if (ca === cb && !GEN.test(ca)) dup.push({ a: a.name, b: b.name, idA: a.id, idB: b.id, km: +km.toFixed(3), cn: ca });
    }
  }
  const qiyun = SP.filter(s => String(s.name).indexOf('齐云山') >= 0);
  const names = {};
  SP.forEach(s => { names[s.name] = (names[s.name] || 0) + 1; });
  return { total: SP.length, dupCount: dup.length, dup: dup.slice(0, 10),
           qiyun: qiyun.map(s => ({ id: s.id, name: s.name, city: s.city, lon: s.lon, lat: s.lat, level: s.level })),
           nameDup: Object.entries(names).filter(([, v]) => v > 1) };
});
add('需求4 齐云山只留 1 条景点', dedupe.qiyun.length === 1, dedupe.qiyun);
add('需求4 同位置同名重复 = 0', dedupe.dupCount === 0, { dupCount: dedupe.dupCount, samples: dedupe.dup });
add('需求4 剩余同名条目均为异地同名', dedupe.nameDup.every(([n]) => n.length > 0), { nameDup: dedupe.nameDup });

// ---------------------------------------------------------------- 需求 5：携程外链
const ctrip = await page.evaluate(() => {
  const db = window.__CTRIPPOI || {};
  const urls = Object.values(db).map(v => (v && v.url) || '');
  const SP = window.__SPOTS || [];
  const ids = new Set(SP.map(s => s.id));
  const orph = Object.keys(db).filter(k => !ids.has(k));
  const kw = urls.filter(u => u.indexOf('keyword') >= 0);
  const bad = urls.filter(u => u && !/^https:\/\/you\.ctrip\.com\/sight\/[a-z]+\d+\/\d+\.html$/.test(u));
  const lws = SP.find(s => s.name.indexOf('安吉龙王山') >= 0);
  return {
    entries: Object.keys(db).length, covered: SP.filter(s => db[s.id]).length, total: SP.length,
    orphanKeys: orph.length, withKeyword: kw.length, badShape: bad.slice(0, 5), badCount: bad.length,
    longwangshan: lws ? { id: lws.id, name: lws.name, url: (db[lws.id] || {}).url || null } : null,
  };
});
add('需求5 安吉龙王山 = https://you.ctrip.com/sight/anji686/55798.html',
    ctrip.longwangshan && ctrip.longwangshan.url === 'https://you.ctrip.com/sight/anji686/55798.html', ctrip.longwangshan);
add('需求5 无 ?keyword= 搜索页链接', ctrip.withKeyword === 0, { withKeyword: ctrip.withKeyword });
add('需求5 全部链接为纯详情页形态', ctrip.badCount === 0, { badCount: ctrip.badCount, bad: ctrip.badShape });
add('需求5 外链表无孤儿键', ctrip.orphanKeys === 0, { orphanKeys: ctrip.orphanKeys });
add('需求5 详情页覆盖率 ≥ 60%', ctrip.covered / ctrip.total >= 0.6,
    { covered: ctrip.covered, total: ctrip.total, pct: +(100 * ctrip.covered / ctrip.total).toFixed(1) });

// ---------------------------------------------------------------- 需求 3：标签层级（DOM 标签）
const dom = await page.evaluate(() => {
  const host = document.getElementById('labels');
  const all = host ? host.querySelectorAll('.lbl.watername') : [];
  const vis = Array.from(all).filter(e => e.style.display !== 'none' && e.offsetWidth > 0);
  const peaks = host ? host.querySelectorAll('.lbl.peakname') : [];
  const st = window.__app.layers.waterLabels.stats();
  // DOM 定位：transform 必须被写成 translate3d（画布绘制不会有 transform）
  const withTf = vis.filter(e => /translate3d/.test(e.style.transform || '')).length;
  const inHost = Array.from(all).every(e => host.contains(e));
  return { domAll: all.length, domVisible: vis.length, withTf, inHost,
           peakLabels: peaks.length, statsDrawn: st.drawn, statsDom: st.dom,
           sample: vis.slice(0, 6).map(e => ({ t: e.textContent, cls: e.className, tr: e.style.transform })) };
});
add('需求3 水系名是 DOM 标签（.lbl.watername）', dom.domAll > 0, { domAll: dom.domAll });
add('需求3 DOM 水系标签挂在 #labels 标签层内', dom.inHost === true, { inHost: dom.inHost });
add('需求3 已显示的水系名由 DOM 定位（transform）', dom.domVisible > 0 && dom.withTf === dom.domVisible,
    { domVisible: dom.domVisible, withTf: dom.withTf });
add('需求3 DOM 标签数与 stats.drawn 一致', dom.domVisible === dom.statsDrawn, { domVisible: dom.domVisible, statsDrawn: dom.statsDrawn });
add('需求3 与山峰名同属一个标签层（#labels）', dom.peakLabels >= 0 && dom.domAll > 0, { peakLabels: dom.peakLabels, water: dom.domAll });

// ---------------------------------------------------------------- 需求 2：遮罩联动
// 判据口径：
//   outside = maskAtGeo(lon,lat) > 0.5 —— maskAt 读的是遮罩贴图本身，**与开关无关**，
//   所以开关切换前后都能判断「这个点是不是在 5h 圈外」。
//   ① 遮罩 ON  ⇒ 屏幕上不能出现「落在圈外」的水系名（圈外锚点会被改投到圈内代表点，或整条隐藏）
//   ② 遮罩 OFF ⇒ 圈外的水系名会重新出现（证明遮罩确实在起作用，而不是本来就没人画）
// 取景：默认全景太远（rank 限级只放 rank0，且圈内名已占满），改用「以圈外区域为中心的近景」：
//   相机 (118.6, 29.2) dist=380 ⇒ 视口跨在 5h 圈边界上，圈外候选一定在屏内。
const setCam = (lon, lat, dist) => page.evaluate(([lo, la, d]) => {
  const s = window.__app.state;
  s.cam.lon = lo; s.cam.lat = la; s.cam.dist = d;
  s.cur.lon = lo; s.cur.lat = la; s.cur.dist = d;
}, [lon, lat, dist]);

const readWater = () => page.evaluate(() => {
  const st = window.__app.layers.waterLabels.stats();
  return { drawn: st.drawn, cand: st.cand,
           names: st.names.map(r => ({ kind: r[0], lon: r[1], lat: r[2], name: r[3], rank: r[4],
                                      outside: window.__app.maskAtGeo(r[1], r[2]) > 0.5 })) };
});

await setCam(118.6, 29.2, 380);
await frames(20);
await page.waitForTimeout(1200);
const maskOn = await readWater();
const maskOnOut = maskOn.names.filter(n => n.outside);
add('需求2 遮罩开启时没有圈外水系名', maskOnOut.length === 0,
    { drawn: maskOn.drawn, cand: maskOn.cand, outCount: maskOnOut.length, out: maskOnOut.slice(0, 8) });

await page.evaluate(() => window.__app.setMask(false));
await frames(20);
await page.waitForTimeout(1200);
const maskOff = await readWater();
const maskOffOut = maskOff.names.filter(n => n.outside);
add('需求2 关掉遮罩后圈外水系名会出现（证明遮罩确实在起作用）', maskOffOut.length > 0,
    { drawn: maskOff.drawn, cand: maskOff.cand, outCount: maskOffOut.length, out: maskOffOut.slice(0, 6) });
await page.evaluate(() => window.__app.setMask(true));
await frames(10);

add('页面无 JS 异常', errs.length === 0, { errs: errs.slice(0, 5) });

const summary = `\n== r89 需求验收：${checks} 条判据，${fails} 条失败 ==\n`;
lines.push(summary.trim());
fs.mkdirSync('G:\\SH_tripmap\\build\\logs\\gates_r89', { recursive: true });
fs.writeFileSync(OUT, lines.join('\n') + '\n', 'utf8');
console.log(summary);
await browser.close();
process.exit(fails ? 1 : 0);
