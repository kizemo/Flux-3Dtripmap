// 地图目录页（dist/index.html）验收探针（无头 Edge + playwright-core）
// 用法：node shared/probe_index.mjs [--html <file-url>] [--out <report.json>] [--shot-dir <dir>]
// 断言：34 张卡片 / 7 个分组 / 相对链接可解析 / 逐卡点击进入后 window.__READY===true /
//       375px 窄屏无横向溢出且卡片不重叠。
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
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';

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
  const links = cards.filter(c => c.tagName === 'A').map(c => ({ code: c.dataset.code, href: c.getAttribute('href') }));
  const statusCounts = {};
  for (const c of cards) statusCounts[c.dataset.status] = (statusCounts[c.dataset.status] || 0) + 1;
  return {
    title: document.title,
    cards: cards.length,
    groups: groups.map(g => ({ id: g.dataset.group, name: g.querySelector('h2')?.textContent, cards: g.querySelectorAll('.card').length })),
    links,
    statusCounts,
    registryCount: window.__REGIONS ? window.__REGIONS.groups.reduce((n, g) => n + g.regions.length, 0) : 0,
    summaryText: (document.getElementById('summary') || {}).innerText || '',
    overflowX: document.documentElement.scrollWidth - window.innerWidth,
  };
});
await page.screenshot({ path: path.join(SHOT_DIR, 'p3_index.png') });

check('标题为地图目录页', /3D 旅行地图集/.test(desktop.title), desktop.title);
check('卡片数 = 34', desktop.cards === 34, desktop.cards);
check('分组数 = 7', desktop.groups.length === 7, desktop.groups.map(g => `${g.name}:${g.cards}`).join(' '));
check('window.__REGIONS 注册数 = 34', desktop.registryCount === 34, desktop.registryCount);
check('可点击卡片 = 2（sh、henan）', desktop.links.length === 2 &&
  desktop.links.some(l => l.code === 'sh' && l.href === './sh/index.html') &&
  desktop.links.some(l => l.code === 'henan' && l.href === './henan/index.html'),
  JSON.stringify(desktop.links));
const linkFilesOk = desktop.links.every(l => fs.existsSync(path.resolve(DIST, l.href)));
check('相对链接目标文件均存在', linkFilesOk, desktop.links.map(l => l.href).join(', '));
check('桌面端无横向溢出', desktop.overflowX <= 0, desktop.overflowX);
const regionsJsonExists = fs.existsSync(path.join(DIST, 'regions.json'));
check('dist/regions.json 存在', regionsJsonExists, path.join(DIST, 'regions.json'));
if (regionsJsonExists) {
  const rj = JSON.parse(fs.readFileSync(path.join(DIST, 'regions.json'), 'utf8'));
  const rc = rj.groups.reduce((n, g) => n + g.regions.length, 0);
  check('regions.json 含 34 个区域', rc === 34 && rj.groups.length === 7, `groups=${rj.groups.length} regions=${rc}`);
}

// 2) 逐卡点击进入，断言 window.__READY === true
const entries = [];
for (const l of desktop.links) {
  const errBefore = consoleErrors.length;
  const pageErrBefore = pageErrors.length;
  await page.click(`a.card[data-code="${l.code}"]`);
  await page.waitForFunction('window.__READY === true', null, { timeout: 240000 });
  await page.waitForTimeout(1200);
  const info = await page.evaluate(() => ({
    url: location.pathname.split('/').slice(-2).join('/'),
    title: document.title,
    ready: window.__READY === true,
    spots: (window.__SPOTS || []).length,
    hasApp: !!window.__app,
  }));
  await page.screenshot({ path: path.join(SHOT_DIR, `p3_enter_${l.code}.png`) });
  entries.push({
    code: l.code, href: l.href, ...info,
    consoleErrors: consoleErrors.length - errBefore,
    pageErrors: pageErrors.length - pageErrBefore,
  });
  check(`点击 ${l.code} 进入后 __READY===true`, info.ready && info.hasApp, JSON.stringify(info));
  check(`点击 ${l.code} 进入后 URL 指向 ./${l.code}/index.html`, info.url === `${l.code}/index.html`, info.url);
  check(`点击 ${l.code} 进入无页面异常`, pageErrors.length === pageErrBefore, consoleErrors.slice(-2));
  await page.goBack({ waitUntil: 'load' });
  await page.waitForFunction("document.querySelectorAll('.card[data-code]').length === 34", null, { timeout: 30000 });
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
check('375px 窄屏仍渲染 34 张卡片', mobile.cards === 34, mobile.cards);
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
