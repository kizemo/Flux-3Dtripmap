// 地图目录页（dist/index.html）验收探针（无头 Edge + playwright-core）
// 用法：node shared/probe_index.mjs [--html <file-url>] [--out <report.json>] [--shot-dir <dir>]
//
// N41 新模型（2026-12-26）：
//   · 35 张卡片（1 张全国图 cn + 2 张独立省图 sh/henan + 32 张省视图深链）、8 个分组
//   · 卡片容器是 <div class="card" data-code data-kind data-status>，主链接是 <a class="cardmain">
//     （N40 之前整张卡就是 <a class="card">，故旧选择器 a.card[data-code] 已失效）
//   · 省视图卡片主链接 = ./cn/index.html#/region=<code>（进入统一全国图的区域深链）
//   · sh/henan 另带 <a class="altlink">「在全国图中查看 →」，同样指向 ./cn/index.html#/region=<code>
// 断言：卡片/分组/注册表数量、每类卡片的 href 形态、相对链接目标存在、
//       点进 cn/sh/henan 后 window.__READY===true、375px 窄屏无横向溢出且卡片不重叠、无 JS 错误。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const DIST = path.join(ROOT, 'dist');
const args = process.argv.slice(2);
const argOf = (k, d) => { const i = args.indexOf(k); return i >= 0 && args[i + 1] ? args[i + 1] : d; };
const HTML = argOf('--html', pathToFileURL(path.join(DIST, 'index.html')).href);
const OUT = argOf('--out', path.join(ROOT, 'build_hn', 'logs', 'probe_p3_index.json'));
const SHOT_DIR = argOf('--shot-dir', path.join(ROOT, 'build_hn', 'logs'));

const EDGE_CANDIDATES = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
];
const EDGE = EDGE_CANDIDATES.find(p => fs.existsSync(p)) || EDGE_CANDIDATES[0];

let chromium;
try { ({ chromium } = await import('playwright-core')); }
catch { ({ chromium } = createRequire(path.join(ROOT, 'build', 'package.json'))('playwright-core')); }

fs.mkdirSync(SHOT_DIR, { recursive: true });
const checks = [];
const check = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail }); };

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
         '--allow-file-access-from-files', '--hide-scrollbars', '--force-device-scale-factor=1'],
});
const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
page.setDefaultTimeout(240000);
const consoleErrors = [];
const pageErrors = [];
const failedReq = [];
page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
page.on('pageerror', e => pageErrors.push(String(e && e.message || e)));
page.on('requestfailed', r => failedReq.push(r.url()));

const t0 = Date.now();
await page.goto(HTML, { waitUntil: 'load', timeout: 120000 });
await page.waitForTimeout(400);

// 1) 目录页结构与链接（桌面 1600×950）
const desktop = await page.evaluate(() => {
  const cards = [...document.querySelectorAll('.card[data-code]')];
  const groups = [...document.querySelectorAll('section.grp[data-group]')];
  const rows = cards.map(c => {
    const main = c.querySelector('a.cardmain');
    const alt = c.querySelector('a.altlink');
    const nums = [...c.querySelectorAll('.nums span')].map(s => s.textContent.trim());
    return {
      code: c.dataset.code,
      kind: c.dataset.kind || '',
      status: c.dataset.status || '',
      name: (c.querySelector('.pname') || {}).textContent || '',
      mainHref: main ? main.getAttribute('href') : '',
      altHref: alt ? alt.getAttribute('href') : '',
      nums,
      hasMain: !!main,
    };
  });
  const statusCounts = {};
  const kindCounts = {};
  for (const r of rows) {
    statusCounts[r.status] = (statusCounts[r.status] || 0) + 1;
    kindCounts[r.kind] = (kindCounts[r.kind] || 0) + 1;
  }
  return {
    title: document.title,
    cards: cards.length,
    groups: groups.map(g => ({ id: g.dataset.group, name: g.querySelector('h2')?.textContent, cards: g.querySelectorAll('.card').length })),
    rows,
    statusCounts,
    kindCounts,
    registryCount: window.__REGIONS ? window.__REGIONS.groups.reduce((n, g) => n + g.regions.length, 0) : 0,
    summaryText: (document.getElementById('summary') || {}).innerText || '',
    overflowX: document.documentElement.scrollWidth - window.innerWidth,
  };
});
await page.screenshot({ path: path.join(SHOT_DIR, 'p3_index.png') });

const mapRows = desktop.rows.filter(r => r.kind === 'map');
const viewRows = desktop.rows.filter(r => r.kind === 'view');
const plannedRows = desktop.rows.filter(r => r.kind !== 'map' && r.kind !== 'view');

check('标题为地图目录页', /3D 旅行地图集/.test(desktop.title), desktop.title);
check('卡片数 = 35', desktop.cards === 35, desktop.cards);
check('分组数 = 8', desktop.groups.length === 8, desktop.groups.map(g => `${g.name}:${g.cards}`).join(' '));
check('window.__REGIONS 注册数 = 35', desktop.registryCount === 35, desktop.registryCount);
check('map 卡片 = 3（cn/sh/henan）', mapRows.length === 3, mapRows.map(r => r.code).join(','));
check('view 卡片 = 32', viewRows.length === 32, viewRows.length);
check('无 planned 死卡片', plannedRows.length === 0, plannedRows.map(r => r.code).join(','));
check('每张卡片都有可点主链接', desktop.rows.every(r => r.hasMain), desktop.rows.filter(r => !r.hasMain).map(r => r.code).join(','));
const mapHrefOk = mapRows.every(r => r.mainHref === `./${r.code}/index.html`);
check('map 卡片主链接 = ./<code>/index.html', mapHrefOk, mapRows.map(r => `${r.code}→${r.mainHref}`).join(' '));
const viewHrefOk = viewRows.every(r => r.mainHref === `./cn/index.html#/region=${r.code}`);
check('view 卡片主链接 = ./cn/index.html#/region=<code>', viewHrefOk,
  viewRows.filter(r => r.mainHref !== `./cn/index.html#/region=${r.code}`).map(r => `${r.code}→${r.mainHref}`).join(' '));
const altRows = desktop.rows.filter(r => r.altHref);
check('次级链接仅 sh/henan 且指向全国图视图', altRows.length === 2 &&
  altRows.every(r => ['sh', 'henan'].includes(r.code) && r.altHref === `./cn/index.html#/region=${r.code}`),
  altRows.map(r => `${r.code}→${r.altHref}`).join(' '));
const linkFilesOk = mapRows.every(r => fs.existsSync(path.resolve(DIST, r.mainHref)));
check('相对链接目标文件均存在', linkFilesOk && fs.existsSync(path.join(DIST, 'cn', 'index.html')),
  mapRows.map(r => r.mainHref).join(','));
check('桌面端无横向溢出', desktop.overflowX <= 0, desktop.overflowX);
const regionsJsonPath = path.join(DIST, 'regions.json');
check('dist/regions.json 存在', fs.existsSync(regionsJsonPath), regionsJsonPath);
if (fs.existsSync(regionsJsonPath)) {
  const rj = JSON.parse(fs.readFileSync(regionsJsonPath, 'utf8'));
  const rc = rj.groups.reduce((n, g) => n + g.regions.length, 0);
  check('regions.json 含 35 个区域 / 8 组', rc === 35 && rj.groups.length === 8, `groups=${rj.groups.length} regions=${rc}`);
}

// 2) 逐个点进独立地图（cn/sh/henan），断言 window.__READY === true
const entries = [];
for (const code of mapRows.map(r => r.code)) {
  const errBefore = consoleErrors.length;
  const pageErrBefore = pageErrors.length;
  await page.click(`.card[data-code="${code}"] a.cardmain`);
  await page.waitForFunction('window.__READY === true', null, { timeout: 240000 });
  await page.waitForTimeout(1200);
  const info = await page.evaluate(() => ({
    url: location.pathname.split('/').slice(-2).join('/'),
    title: document.title,
    ready: window.__READY === true,
    hasApp: !!window.__app,
    view: (window.__app && window.__app.currentView) ? window.__app.currentView() : '',
    spots: (window.__SPOTS || []).length,
  }));
  await page.screenshot({ path: path.join(SHOT_DIR, `p3_enter_${code}.png`) });
  entries.push({
    code, ...info,
    consoleErrors: consoleErrors.length - errBefore,
    pageErrors: pageErrors.length - pageErrBefore,
  });
  check(`点击 ${code} 进入后 __READY===true`, info.ready && info.hasApp, JSON.stringify(info));
  check(`点击 ${code} 进入后 URL 指向 ./${code}/index.html`, info.url === `${code}/index.html`, info.url);
  check(`点击 ${code} 进入无页面异常`, pageErrors.length === pageErrBefore, consoleErrors.slice(-2));
  await page.goBack({ waitUntil: 'load' });
  await page.waitForFunction("document.querySelectorAll('.card[data-code]').length === 35", null, { timeout: 30000 });
}

// 3) 375px 窄屏：无横向溢出、卡片两两不重叠
await page.setViewportSize({ width: 375, height: 812 });
await page.goto(HTML, { waitUntil: 'load', timeout: 120000 });
await page.waitForTimeout(400);
const mobile = await page.evaluate(() => {
  const W = window.innerWidth;
  const cards = [...document.querySelectorAll('.card[data-code]')];
  const rects = cards.map(c => c.getBoundingClientRect());
  let overlaps = 0;
  for (let i = 0; i < rects.length; i++) {
    for (let j = i + 1; j < rects.length; j++) {
      const a = rects[i], b = rects[j];
      if (a.left < b.right - 0.5 && a.right > b.left + 0.5 && a.top < b.bottom - 0.5 && a.bottom > b.top + 0.5) overlaps++;
    }
  }
  const outside = rects.filter(r => r.left < -0.5 || r.right > W + 0.5).length;
  return {
    innerWidth: W,
    scrollWidth: document.documentElement.scrollWidth,
    overflowX: document.documentElement.scrollWidth - W,
    overlaps,
    outside,
    cards: cards.length,
    cardWidths: [Math.round(Math.min(...rects.map(r => r.width))), Math.round(Math.max(...rects.map(r => r.width)))],
  };
});
await page.screenshot({ path: path.join(SHOT_DIR, 'p3_index_375.png') });
check('375px 窄屏无横向溢出', mobile.overflowX <= 0, mobile.overflowX);
check('375px 窄屏卡片无重叠', mobile.overlaps === 0, mobile.overlaps);
check('375px 窄屏卡片均在视口内', mobile.outside === 0, mobile.outside);
check('375px 窄屏仍渲染 35 张卡片', mobile.cards === 35, mobile.cards);
check('目录页无 JS 错误', pageErrors.length === 0, pageErrors);
check('目录页无 console error', consoleErrors.length === 0, consoleErrors.slice(0, 3));

await browser.close();

const ok = checks.every(c => c.ok);
const report = {
  html: HTML,
  elapsedMs: Date.now() - t0,
  ok,
  checks,
  desktop,
  entries,
  mobile,
  consoleErrors,
  pageErrors,
  failedReq,
};
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(report, null, 2));
for (const c of checks) console.log(`${c.ok ? '[PASS]' : '[FAIL]'} ${c.name}${c.ok ? '' : ' -> ' + JSON.stringify(c.detail)}`);
console.log('SUMMARY', ok ? 'PASS' : 'FAIL', `(${checks.filter(c => c.ok).length}/${checks.length})`,
  `elapsed ${report.elapsedMs}ms`, 'cards', desktop.cards, 'entries', entries.map(e => `${e.code}:${e.spots}`).join(','));
console.log('ALLDONE');
process.exit(ok ? 0 : 1);
