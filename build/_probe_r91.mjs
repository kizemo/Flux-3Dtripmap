// 探针：r91 需求验收（2026-12-18）
//   需求 1  图层面板里给每个景区等级加**勾选框**，只有勾选的等级才显示
//          （缩放闸门不动：低级别景区仍然是「推近才显示名称」）
//   需求 2  图层面板里加**山名标签**勾选框，控制山名显示 / 隐藏
//   需求 3  山名标签判据 = **显示名以「山 / 峰」等结尾**（去掉径山寺 / 莫干山北野萤火虫 / 寒山湖 这类假山名）
//   需求 5  水系标签背景色与山系标签区分开
//
// 运行：node build\_probe_r91.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const DIR = 'G:\\SH_tripmap\\build\\logs\\gates_r91';
const OUT = DIR + '\\_probe_r91_report.txt';

let checks = 0, fails = 0;
const lines = [];
const add = (name, ok, detail) => {
  checks++;
  if (!ok) fails++;
  const line = (ok ? 'PASS  ' : 'FAIL  ') + name + (detail !== undefined ? '  ' + JSON.stringify(detail) : '');
  lines.push(line);
  console.log(line);
};

fs.mkdirSync(DIR, { recursive: true });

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
const frames = async n => {
  const t = await page.evaluate(() => window.__probeFrames);
  await page.waitForFunction(([t0, k]) => window.__probeFrames >= t0 + k, [t, n], { timeout: 120000 }).catch(() => {});
};
await frames(10);
await page.waitForTimeout(1200);

const setCam = (lon, lat, dist) => page.evaluate(([lo, la, d]) => {
  const s = window.__app.state;
  s.cam.lon = lo; s.cam.lat = la; s.cam.dist = d;
  s.cur.lon = lo; s.cur.lat = la; s.cur.dist = d;
}, [lon, lat, dist]);
const camNow = () => page.evaluate(() => ({ dist: window.__app.state.cur.dist, lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat }));

// ---------------------------------------------------------------- 需求 1：等级勾选框
const lvRows = await page.evaluate(() => {
  const rows = Array.from(document.querySelectorAll('#lvLegend .lvrow'));
  const chks = Array.from(document.querySelectorAll('#lvLegend .lvchk'));
  const vis = sel => Array.from(document.querySelectorAll(sel)).filter(e => e.style.display !== 'none' && e.offsetWidth > 0).length;
  return {
    rowCount: rows.length,
    chkCount: chks.length,
    allChecked: chks.every(c => c.checked),
    keys: chks.map(c => c.dataset.lv),
    visLv5: vis('#labels .lbl .lv5'),
    listLv5: document.querySelectorAll('#list .item .lv5').length,
    listItems: document.querySelectorAll('#list .item').length,
    chip5Off: (document.querySelector('.lvchip[data-lv="5A"]') || {}).className || ''
  };
});
add('需求1 图层面板每个景区等级都有勾选框', lvRows.rowCount > 0 && lvRows.rowCount === lvRows.chkCount,
    { rowCount: lvRows.rowCount, chkCount: lvRows.chkCount, keys: lvRows.keys });
add('需求1 勾选框初始全部为勾选状态', lvRows.allChecked, { allChecked: lvRows.allChecked });
add('需求1 勾选前 5A 图钉与列表都有内容（基线）', lvRows.visLv5 > 0 && lvRows.listLv5 > 0,
    { visLv5: lvRows.visLv5, listLv5: lvRows.listLv5, listItems: lvRows.listItems });

// 取消勾选 5A（真实点勾选框，不是直接改状态）
await page.evaluate(() => {
  const c = document.querySelector('#lvLegend .lvchk[data-lv="5A"]');
  if (c && c.checked) c.checked = false;
  if (c) c.dispatchEvent(new Event('change', { bubbles: true }));
});
await frames(8);
await page.waitForTimeout(400);
const afterOff = await page.evaluate(() => {
  const vis = sel => Array.from(document.querySelectorAll(sel)).filter(e => e.style.display !== 'none' && e.offsetWidth > 0).length;
  return {
    visLv5: vis('#labels .lbl .lv5'),
    listLv5: document.querySelectorAll('#list .item .lv5').length,
    visLv4: vis('#labels .lbl .lv4'),
    chk5: (document.querySelector('#lvLegend .lvchk[data-lv="5A"]') || {}).checked,
    row5Off: (document.querySelector('#lvLegend .lvrow[data-lv="5A"]') || {}).className || '',
    chip5: (document.querySelector('.lvchip[data-lv="5A"]') || {}).className || ''
  };
});
add('需求1 取消勾选 5A 后 5A 图钉全部隐藏', afterOff.visLv5 === 0, { visLv5: afterOff.visLv5 });
add('需求1 取消勾选 5A 后侧栏列表不再出现 5A 条目', afterOff.listLv5 === 0, { listLv5: afterOff.listLv5 });
add('需求1 取消勾选 5A 不影响其他等级（4A 仍在）', afterOff.visLv4 > 0, { visLv4: afterOff.visLv4 });
add('需求1 勾选框 / 等级行 / 侧栏 chip 三处状态同步（off 标记一致）',
    afterOff.chk5 === false && /off/.test(afterOff.row5Off) && /off/.test(afterOff.chip5),
    { chk5: afterOff.chk5, row5Off: afterOff.row5Off, chip5: afterOff.chip5 });

// 恢复勾选
await page.evaluate(() => {
  const c = document.querySelector('#lvLegend .lvchk[data-lv="5A"]');
  if (c) { c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); }
});
await frames(8);
await page.waitForTimeout(400);
const afterOn = await page.evaluate(() => {
  const vis = sel => Array.from(document.querySelectorAll(sel)).filter(e => e.style.display !== 'none' && e.offsetWidth > 0).length;
  return { visLv5: vis('#labels .lbl .lv5'), listLv5: document.querySelectorAll('#list .item .lv5').length };
});
add('需求1 重新勾选 5A 后图钉与列表恢复', afterOn.visLv5 > 0 && afterOn.listLv5 > 0,
    { visLv5: afterOn.visLv5, listLv5: afterOn.listLv5 });

// 缩放闸门未被改坏：默认镜头下低级别景区只显示等级徽标（lvlonly），推近后显示名称
// 只统计**当前可见**的标签（屏外标签会保留旧 class，不参与判据）
const gateCount = () => page.evaluate(() => Array.from(document.querySelectorAll('#labels .lbl.lvlonly'))
  .filter(e => e.style.display !== 'none' && e.offsetWidth > 0).length);
const gateFar = await gateCount();
await setCam(120.4, 31.15, 200);
await frames(12);
await page.waitForTimeout(900);
const gateNear = await gateCount();
const camDist = await page.evaluate(() => window.__app.state.cur.dist);
add('需求1 缩放闸门保留：远处低级别景区只显等级徽标，推近后显示名称',
    gateFar > 0 && gateNear === 0 && camDist <= 210, { lvlonlyFar: gateFar, lvlonlyNear: gateNear, camDist });
await setCam(120.4, 31.15, 1200);
await frames(12);
await page.waitForTimeout(500);

// ---------------------------------------------------------------- 需求 2：山名标签开关
const peakBefore = await page.evaluate(() => {
  const vis = sel => Array.from(document.querySelectorAll(sel)).filter(e => e.style.display !== 'none' && e.offsetWidth > 0).length;
  return {
    hasCb: !!document.getElementById('lyPeakName'),
    checked: (document.getElementById('lyPeakName') || {}).checked,
    on: window.__app.layers.peaks.on(),
    visPeakName: vis('#labels .lbl.peakname'),
    visAlt: vis('#labels .lbl.peak'),
    totalPeakName: document.querySelectorAll('#labels .lbl.peakname').length,
    totalAlt: document.querySelectorAll('#labels .lbl.peak').length
  };
});
add('需求2 图层面板存在「山名标签」勾选框且默认勾选', peakBefore.hasCb && peakBefore.checked && peakBefore.on === true,
    { hasCb: peakBefore.hasCb, checked: peakBefore.checked, on: peakBefore.on });
add('需求2 山名标签与海拔标签都存在', peakBefore.totalPeakName > 0 && peakBefore.totalAlt > 0,
    { totalPeakName: peakBefore.totalPeakName, totalAlt: peakBefore.totalAlt });

await page.evaluate(() => {
  const c = document.getElementById('lyPeakName');
  if (c) { c.checked = false; c.dispatchEvent(new Event('change', { bubbles: true })); }
});
await frames(8);
await page.waitForTimeout(400);
const peakOff = await page.evaluate(() => {
  const vis = sel => Array.from(document.querySelectorAll(sel)).filter(e => e.style.display !== 'none' && e.offsetWidth > 0).length;
  return { on: window.__app.layers.peaks.on(), visPeakName: vis('#labels .lbl.peakname'), visAlt: vis('#labels .lbl.peak') };
});
add('需求2 关闭山名标签后山名全部隐藏', peakOff.on === false && peakOff.visPeakName === 0,
    { on: peakOff.on, visPeakName: peakOff.visPeakName });
add('需求2 关闭山名标签不影响海拔标签', peakOff.visAlt === peakBefore.visAlt,
    { visAltBefore: peakBefore.visAlt, visAltAfter: peakOff.visAlt });

await page.evaluate(() => {
  const c = document.getElementById('lyPeakName');
  if (c) { c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); }
});
await frames(8);
await page.waitForTimeout(400);
const peakOn = await page.evaluate(() => {
  const vis = sel => Array.from(document.querySelectorAll(sel)).filter(e => e.style.display !== 'none' && e.offsetWidth > 0).length;
  return { on: window.__app.layers.peaks.on(), visPeakName: vis('#labels .lbl.peakname') };
});
add('需求2 重新打开山名标签后恢复显示', peakOn.on === true && peakOn.visPeakName > 0,
    { on: peakOn.on, visPeakName: peakOn.visPeakName });

// ---------------------------------------------------------------- 需求 3：山名判据 = 名字以山 / 峰结尾
const mtn = await page.evaluate(() => {
  const names = Array.from(document.querySelectorAll('#labels .lbl.peakname')).map(e => (e.textContent || '').trim());
  const SUF = /[山峰岭岗崖尖嶂崮岫]$/;
  const bad = names.filter(t => t && !SUF.test(t));
  const fake = ['径山寺', '北野萤火虫', '寒山湖'].filter(f => names.some(t => t.indexOf(f) >= 0));
  const famous = ['黄山', '三清山', '九华山', '莫干山', '天目山', '天台山', '雁荡山', '齐云山', '武夷山', '井冈山', '龙虎山', '四明山', '括苍山'];
  const found = famous.filter(f => names.some(t => t.indexOf(f) >= 0));
  return { total: names.length, bad: bad.slice(0, 12), badCount: bad.length, fake, found, samples: names.slice(0, 10),
           stats: window.__app.layers.peaks.stats() };
});
add('需求3 山名标签数量 > 0', mtn.total > 0, { total: mtn.total });
add('需求3 每个山名标签都以「山 / 峰 / 岭 / 岗 / 崖 / 尖 / 嶂 / 崮 / 岫」结尾', mtn.badCount === 0,
    { badCount: mtn.badCount, bad: mtn.bad, samples: mtn.samples });
add('需求3 假山名（径山寺 / 莫干山北野萤火虫 / 寒山湖）已消失', mtn.fake.length === 0, { fake: mtn.fake });
add('需求3 著名真山名仍在（黄山 / 三清山 …）', mtn.found.length > 0, { found: mtn.found });

// ---------------------------------------------------------------- 需求 5：水系标签配色与山系区分
const color = await page.evaluate(() => {
  const px = e => e ? getComputedStyle(e).backgroundColor : '';
  const bdr = e => e ? getComputedStyle(e).borderColor : '';
  const parse = s => {
    const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/.exec(s || '');
    return m ? { r: +m[1], g: +m[2], b: +m[3], a: m[4] === undefined ? 1 : +m[4] } : null;
  };
  const w = document.querySelector('#labels .lbl.watername');
  const p = document.querySelector('#labels .lbl.peakname');
  const wp = parse(px(w)), pp = parse(px(p));
  return { wBg: px(w), pBg: px(p), wBorder: bdr(w), pBorder: bdr(p), wp, pp };
});
const lum = c => c ? (c.r + c.g + c.b) / 3 : -1;
add('需求5 水系标签与山名标签背景色不同', !!color.wp && !!color.pp &&
    (color.wBg !== color.pBg), { water: color.wBg, peak: color.pBg });
add('需求5 山名标签 = 深绿系（G 最高），水系标签 = 蓝系（B 最高）',
    !!color.wp && !!color.pp && color.pp.g > color.pp.r && color.wp.b > color.wp.r &&
    color.wp.b > color.wp.g && color.pp.g > color.pp.b,
    { water: color.wp, peak: color.pp });
add('需求5 水系标签底色更亮（与深绿山名拉开观感）', lum(color.wp) > lum(color.pp),
    { waterLum: lum(color.wp), peakLum: lum(color.pp) });

// ---------------------------------------------------------------- 截图取证
await setCam(118.6, 29.6, 210);
await frames(20);
await page.waitForTimeout(1500);
await page.screenshot({ path: DIR + '\\r91_legend_panel.png' });
await setCam(119.6, 30.6, 190);
await frames(20);
await page.waitForTimeout(1500);
await page.screenshot({ path: DIR + '\\r91_labels_colors.png' });

add('页面无 JS 异常', errs.length === 0, { errs: errs.slice(0, 5) });

const summary = `\n== r91 需求验收：${checks} 条判据，${fails} 条失败 ==\n`;
lines.push(summary.trim());
fs.writeFileSync(OUT, lines.join('\n') + '\n', 'utf8');
console.log(summary);
await browser.close();
process.exit(fails ? 1 : 0);
