// N6 门禁探针（无头 Edge + SwiftShader）：全国 3A/2A/1A 名录入库 + 全国范围遮罩 + 「全景」按钮验收
// 覆盖：站点总数/等级对账（7521 / 3A 1123 / 2A 210 / 1A 11）、123a 资产 917 条逐条落地（新建/认领/升级/跳过 5）、
//       低等级站字段完整与抽样详情（3A/2A/1A）、河南视图过滤 349、lvGate 重标定、全国视图遮罩（中国外=1）、
//       顶栏「全景」按钮从河南回全国（目标 + 收敛）、首屏 __READY ≤20000ms、console error=0。
// 用法：node reports\n6_probe.mjs
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const FILE = pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports');

const assetDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'regions', 'cn', 'assets', '123a_spots.json'), 'utf8'));
const mergeStats = JSON.parse(fs.readFileSync(path.join(ROOT, 'reports', 'n1_merge_report.json'), 'utf8'));
const assetSpots = assetDoc.spots;

const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));

  const t0 = Date.now();
  await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('window.__READY===true', { timeout: 180000 });
  const readyMs = Date.now() - t0;
  await page.waitForTimeout(2000);

  // ---- 1. 总数 / 等级 / 资产对账 ----
  const base = await page.evaluate((assetIds) => {
    const S = window.__app.spots;
    const lv = {};
    for (const s of S) { const k = s.level || '无'; lv[k] = (lv[k] || 0) + 1; }
    const byId = new Map(S.map(s => [s.id, s]));
    const byAsset = new Map();
    for (const s of S) if (s.n6AssetId) byAsset.set(s.n6AssetId, s);
    let claimed = 0, missing = [], badLv = [];
    for (const id of assetIds) {
      if (byId.has(id)) { claimed++; if (!/^cn(3a|2a|1a)-/.test(id)) badLv.push(id); continue; }
      const s = byAsset.get(id);
      if (s) { claimed++; continue; }
      missing.push(id);
    }
    const newLow = S.filter(s => /^cn(3a|2a|1a)-/.test(String(s.id)));
    const badFields = newLow.filter(s => !s.tag || !s.spot || !s.tips || s.lvConf !== 'high' ||
      !/^国家[123]A级旅游景区$/.test(s.tag) || /undefined/.test([s.tag, s.spot, s.tips].join('|')) ||
      !(s.driveMin >= 5) || !s.driveRef || !s.city || !s.prov).map(s => s.id);
    return {
      total: S.length, lv,
      idDup: S.length - new Set(S.map(s => s.id)).size,
      cn3a: S.filter(s => String(s.id).startsWith('cn3a-')).length,
      cn2a: S.filter(s => String(s.id).startsWith('cn2a-')).length,
      cn1a: S.filter(s => String(s.id).startsWith('cn1a-')).length,
      claimed, missing, badLv, badFields,
      provs: new Set(S.map(s => s.prov)).size,
      cities: new Set(S.map(s => s.city)).size,
      lvGate: window.__app.cfg.lvGate, maskOn: window.__app.state.maskOn,
      view: window.__app.currentView(),
      mask: {
        bj: window.__app.maskAtGeo(116.40, 39.90), zz: window.__app.maskAtGeo(113.65, 34.75),
        tokyo: window.__app.maskAtGeo(139.70, 35.70), ulaanbaatar: window.__app.maskAtGeo(106.90, 47.90),
        delhi: window.__app.maskAtGeo(77.20, 28.60), hanoi: window.__app.maskAtGeo(105.83, 21.03),
        seoul: window.__app.maskAtGeo(126.98, 37.57),
      },
      stat: document.getElementById('stat').textContent,
    };
  }, assetSpots.map(a => a.id));

  check('全国总站点=7809（N16 港澳台 + N20 港澳必打卡 + N29 开封古迹）', base.total === 7809, base.total);
  check('level=="5A"=359 / "4A"=4231', base.lv['5A'] === 359 && base.lv['4A'] === 4231, base.lv['5A'] + '/' + base.lv['4A']);
  check('level=="3A"=1123', base.lv['3A'] === 1123, base.lv['3A']);
  check('level=="2A"=210', base.lv['2A'] === 210, base.lv['2A']);
  check('level=="1A"=11', base.lv['1A'] === 11, base.lv['1A']);
  check('站点 id 无重复', base.idDup === 0, base.idDup);
  check('新建 cn3a=635 / cn2a=115 / cn1a=10', base.cn3a === 635 && base.cn2a === 115 && base.cn1a === 10,
    base.cn3a + '/' + base.cn2a + '/' + base.cn1a);
  check('123a 资产 917 条：落地=912 + 跳过(高等级重合)=5', assetSpots.length === 917 && base.claimed === 912 && base.missing.length === 5,
    'claimed=' + base.claimed + ' missing=' + base.missing.length + ' [' + base.missing.join(',') + ']');
  check('123a 资产 meta 计数=917（3A 775 / 2A 132 / 1A 10）',
    assetDoc.meta.count === 917 && assetDoc.meta.levels['3A'] === 775 && assetDoc.meta.levels['2A'] === 132 && assetDoc.meta.levels['1A'] === 10,
    JSON.stringify(assetDoc.meta.levels));
  check('跳过 5 条与合并在账一致', mergeStats.n6.skippedHigh.length === 5 && base.missing.length === mergeStats.n6.skippedHigh.length,
    mergeStats.n6.skippedHigh.map(x => x.name + '→' + x.highName).join(','));
  check('新建低等级站字段完整（tag/spot/tips/driveRef 等）', base.badFields.length === 0, base.badFields.slice(0, 5).join(','));
  check('覆盖 ≥31 省级行政区 / ≥378 城（N16 后 34/390）', base.provs >= 31 && base.cities >= 378, base.provs + '/' + base.cities);
  check('全国统计含 7809 站（N16 港澳台 + N20 港澳必打卡 + N29 开封古迹）', /7809 站/.test(base.stat), base.stat);
  check('lvGate 3A/2A/1A 重标定为 3600', base.lvGate[2] === 3600 && base.lvGate[3] === 3600 && base.lvGate[4] === 3600, JSON.stringify(base.lvGate));

  // ---- 2. 全国视图遮罩（超出中国范围 = 1）----
  check('全国视图 maskOn=true', base.view === 'all' && base.maskOn === true, base.view + '/' + base.maskOn);
  check('全国遮罩：北京/郑州=0；东京/乌兰巴托/德里/河内/首尔=1',
    base.mask.bj === 0 && base.mask.zz === 0 && base.mask.tokyo === 1 && base.mask.ulaanbaatar === 1 &&
    base.mask.delhi === 1 && base.mask.hanoi === 1 && base.mask.seoul === 1, JSON.stringify(base.mask));
  // 全国遮罩截图由第 5 节「全景」回位后的 reports/n6_pano_all.png 取证（首屏 loading 淡出前截图会被遮罩层挡住）

  // ---- 3. 抽样详情（3A / 2A / 1A 各 2 站）----
  const picks = await page.evaluate(() => {
    const S = window.__app.spots;
    const out = [];
    for (const lv of ['3A', '2A', '1A']) {
      const xs = S.filter(s => s.level === lv && String(s.id).startsWith('cn' + lv.toLowerCase() + '-'));
      const provs = [...new Set(xs.map(s => s.prov))];
      for (const p of provs.slice(0, 2)) {
        const s = xs.find(x => x.prov === p);
        out.push({ id: s.id, name: s.name, level: lv, prov: s.prov, city: s.city });
      }
    }
    return out;
  });
  check('抽样 3A/2A/1A 共 6 站', picks.length === 6, JSON.stringify(picks.map(p => p.id)));
  const detailBad = [];
  for (const s of picks) {
    const r = await page.evaluate((id) => {
      window.__app.select(id, true);
      const d = document.getElementById('detail');
      return { hidden: d.classList.contains('hidden'), text: (d.textContent || '').slice(0, 600),
               hash: location.hash, active: window.__app.state.active };
    }, s.id);
    const ok = !r.hidden && r.text.length > 20 && r.active === s.id && /spot=/.test(r.hash) &&
      r.text.includes('国家' + s.level + '级旅游景区');
    if (!ok) detailBad.push({ id: s.id, level: s.level, hidden: r.hidden, hash: r.hash, snip: r.text.slice(0, 80) });
    await page.waitForTimeout(80);
  }
  check('6 站详情可见且含对应等级标签', detailBad.length === 0, JSON.stringify(detailBad.slice(0, 2)));

  // ---- 4. 剖面视图过滤（河南 349：新增 3A/2A）----
  await page.evaluate(() => window.__app.applyView('henan', { instant: true }));
  await page.waitForTimeout(800);
  const hn = await page.evaluate(() => {
    const a = window.__app;
    const vis = a.spots.filter(s => a.spotVisible(s));
    const by = {};
    for (const s of vis) { const k = s.level || '无'; by[k] = (by[k] || 0) + 1; }
    return { view: a.currentView(), visible: vis.length, by, provs: [...new Set(vis.map(s => s.prov))],
             maskOn: a.state.maskOn, n6InHn: vis.filter(s => s.n6AssetId).length };
  });
  check('河南视图可见=349', hn.visible === 349, hn.visible);
  check('河南视图仅 henan 且遮罩开启', hn.provs.length === 1 && hn.provs[0] === 'henan' && hn.maskOn === true, hn.provs.join(','));
  check('河南视图 3A=40 / 2A=16（既有 + N6 新增）', hn.by['3A'] === 40 && hn.by['2A'] === 16, JSON.stringify(hn.by));
  check('河南视图含 N6 归属站（认领/升级/新建）', hn.n6InHn >= 40, hn.n6InHn);
  await page.screenshot({ path: path.join(OUT, 'n6_henan.png') });

  // ---- 5. 顶栏「全景」按钮：N20 起留在当前区域（河南 → 河南全景视角），不再跳回全国 ----
  await page.evaluate(() => { const a = window.__app; a.state.cam.lon += 2.0; a.state.cam.dist = 500; });
  await page.waitForTimeout(300);
  await page.click('#viewAll');
  await page.waitForTimeout(200);
  const hnView = await page.evaluate(() => {
    const a = window.__app;
    const want = a.views.find(v => v.code === 'henan').view;
    return { view: a.currentView(), hash: location.hash, sel: document.getElementById('regionSel').value,
             overview: a.isOverview(), maskOn: a.state.maskOn,
             cam: { lon: a.state.cam.lon, lat: a.state.cam.lat, dist: a.state.cam.dist }, want,
             targetEl: document.getElementById('viewAll').textContent };
  });
  check('「全景」留在当前区域：河南 → henan（view/hash/sel/maskOn，不再跳回 all）',
    hnView.view === 'henan' && hnView.hash === '#/region=henan' && hnView.sel === 'henan' &&
    hnView.overview === false && hnView.maskOn === true,
    JSON.stringify({ view: hnView.view, hash: hnView.hash, sel: hnView.sel, overview: hnView.overview }));
  check('「全景」目标相机 = 河南视图默认取景（views.json）',
    Math.abs(hnView.cam.lon - hnView.want.lon) < 1e-3 && Math.abs(hnView.cam.lat - hnView.want.lat) < 1e-3 &&
    Math.abs(hnView.cam.dist - hnView.want.dist) <= 1, JSON.stringify(hnView.cam) + ' want ' + JSON.stringify(hnView.want));
  let conv = null;
  const tp = Date.now();
  try {
    await page.waitForFunction(() => {
      const a = window.__app, c = a.state.cur, t = a.state.cam;
      return Math.abs(c.lon - t.lon) < 0.05 && Math.abs(c.lat - t.lat) < 0.05 && Math.abs(c.dist - t.dist) < 5;
    }, { timeout: 60000 });
    conv = await page.evaluate(() => {
      const a = window.__app;
      return { lon: +a.state.cur.lon.toFixed(3), lat: +a.state.cur.lat.toFixed(3), dist: Math.round(a.state.cur.dist),
               zoomBtn: document.getElementById('zoomBtn').textContent };
    });
  } catch (e) { conv = null; }
  check('「全景」相机缓动收敛到河南视图取景（cur==cam）',
    !!conv && Math.abs(conv.lon - hnView.want.lon) < 0.1 && Math.abs(conv.dist - hnView.want.dist) < 10,
    (conv ? JSON.stringify(conv) : 'timeout') + ' in ' + (Date.now() - tp) + 'ms');
  await page.screenshot({ path: path.join(OUT, 'n6_pano_henan.png') });
  // 区域下拉切回全国：overview + 省界重绘（n6_pano_all.png 继续作为全国遮罩取证）
  await page.selectOption('#regionSel', 'all');
  await page.waitForFunction(() => { const a = window.__app;
    return a.currentView() === 'all' && a.isOverview() && !a.camTweening() && a.maskMix() === 1; }, { timeout: 60000 });
  await page.waitForTimeout(400);
  const allBack = await page.evaluate(() => ({ view: window.__app.currentView(), overview: window.__app.isOverview(),
    provDrawn: window.__app.provinces.stats().drawn, maskOn: window.__app.state.maskOn }));
  check('下拉切回全国：overview + 省界重绘 35 + maskOn', allBack.view === 'all' && allBack.overview === true &&
    allBack.provDrawn === 35 && allBack.maskOn === true, JSON.stringify(allBack));
  await page.screenshot({ path: path.join(OUT, 'n6_pano_all.png') });

  // ---- 6. 首屏耗时与 console error ----
  check('首屏 __READY ≤ 20000ms', readyMs <= 20000, readyMs + 'ms');
  check('console error=0', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));

  const fails = results.filter(r => !r.ok);
  const summary = {
    at: new Date().toISOString(), readyMs, total: results.length,
    pass: results.length - fails.length, fail: fails.length, failures: fails,
    details: results, picks, pano: { hnView, conv, allBack },
  };
  fs.writeFileSync(path.join(OUT, 'n6_probe.json'), JSON.stringify(summary, null, 1));
  console.log('=== N6 PROBE: ' + summary.pass + '/' + summary.total + ' PASS (ready ' + readyMs + 'ms) ===');
  await browser.close();
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('PROBE ERROR', e); process.exit(2); });
