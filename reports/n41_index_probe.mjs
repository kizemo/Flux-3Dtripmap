// N41 目录页深链门禁（无头 Edge + playwright-core）
// 用法：node reports/n41_index_probe.mjs [--html <file-url>] [--out <report.json>] [--shot-dir <dir>]
//
// 校验点（N41 引入的「目录页 ↔ 统一全国图」对齐）：
//   1. 35 张卡片 / 8 个分组；卡片 kind 分布 = map 3 + view 32（无「暂未收录」死卡片）
//   2. 每张卡片可见的景点/城市数字 == dist/regions.json 里该省 payload（DOM 与数据一致）
//   3. 32 张省视图卡片主链接 == ./cn/index.html#/region=<code>；map 卡片 == ./<code>/index.html
//   4. sh/henan 的次级链接「在全国图中查看」== ./cn/index.html#/region=<code>
//   5. 深链运行时：点进全国图后 window.__READY===true 且 window.__app.currentView()===<code>
//      （抽 5 个省：sh / henan / shanghai / sichuan / guangdong，覆盖直辖市、已上线省图、大省、南部沿海）
//   6. 全国图截图非空白（中心 300×200 clip：PNG ≥ 8 KB、唯一色 > 500、主色占比 < 95%）
//   7. 375px 窄屏：无横向溢出、卡片不重叠、卡片均在视口内、仍渲染 35 张卡片
//   8. 目录页与全国图页均无未捕获 JS 异常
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
const OUT = argOf('--out', path.join(__dirname, '_n41', 'n41_index_probe.json'));
const SHOT_DIR = argOf('--shot-dir', path.join(__dirname, '_n41'));

// 深链运行时抽检的卡片代码（必须是目录页里真实存在的 data-code：
// 上海的卡片代码是 sh（地图卡片），全国图里的「上海」单省视图代码才是 shanghai；
// 目录页没有 shanghai 卡片，抽检必须用卡片代码而不是视图代码）
const DEEP_CODES = ['sh', 'henan', 'zhejiang', 'sichuan', 'guangdong'];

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

// PNG 像素统计：把截图 base64 喂回浏览器 2D canvas 读像素（不引额外依赖）
async function shotStats(page, buf) {
  const b64 = buf.toString('base64');
  return await page.evaluate(async (data) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + data;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const ctx = c.getContext('2d');
    ctx.drawImage(img, 0, 0);
    const d = ctx.getImageData(0, 0, c.width, c.height).data;
    const counts = new Map();
    for (let i = 0; i < d.length; i += 4) {
      const k = (d[i] << 16) | (d[i + 1] << 8) | d[i + 2];
      counts.set(k, (counts.get(k) || 0) + 1);
    }
    let top = 0, total = 0;
    for (const v of counts.values()) { if (v > top) top = v; total += v; }
    return { w: c.width, h: c.height, unique: counts.size, topRatio: total ? top / total : 1 };
  }, b64);
}

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
         '--allow-file-access-from-files', '--hide-scrollbars', '--force-device-scale-factor=1'],
});
const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
page.setDefaultTimeout(300000);
const consoleErrors = [];
const pageErrors = [];
const failedReq = [];
page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
page.on('pageerror', e => pageErrors.push(String(e && e.message || e)));
page.on('requestfailed', r => failedReq.push(r.url()));

const t0 = Date.now();

// ── 1) 目录页 DOM 与数据一致性 ──────────────────────────────────────────────
await page.goto(HTML, { waitUntil: 'load', timeout: 120000 });
await page.waitForTimeout(500);
const dom = await page.evaluate(() => {
  const cards = [...document.querySelectorAll('.card[data-code]')];
  const groups = [...document.querySelectorAll('section.grp[data-group]')];
  return {
    title: document.title,
    cards: cards.length,
    groups: groups.length,
    groupNames: groups.map(g => (g.querySelector('h2') || {}).textContent || ''),
    rows: cards.map(c => ({
      code: c.dataset.code,
      kind: c.dataset.kind || '',
      status: c.dataset.status || '',
      mainHref: (c.querySelector('a.cardmain') || {}).getAttribute ? c.querySelector('a.cardmain').getAttribute('href') : '',
      altHref: c.querySelector('a.altlink') ? c.querySelector('a.altlink').getAttribute('href') : '',
      nums: [...c.querySelectorAll('.nums span')].map(s => s.textContent.trim()),
    })),
    summaryText: (document.getElementById('summary') || {}).innerText || '',
    heroText: (document.querySelector('.hero') || document.body).innerText.slice(0, 400),
  };
});
await page.screenshot({ path: path.join(SHOT_DIR, 'n41_index.png') });

const mapRows = dom.rows.filter(r => r.kind === 'map');
const viewRows = dom.rows.filter(r => r.kind === 'view');
check('目录页卡片数 = 35', dom.cards === 35, dom.cards);
check('目录页分组数 = 8', dom.groups === 8, dom.groupNames.join(' / '));
check('kind 分布 = map 3 + view 32', mapRows.length === 3 && viewRows.length === 32,
  `map=${mapRows.map(r => r.code).join(',')} view=${viewRows.length}`);
check('无「暂未收录」死卡片', dom.rows.every(r => r.kind === 'map' || r.kind === 'view'),
  dom.rows.filter(r => r.kind !== 'map' && r.kind !== 'view').map(r => r.code).join(','));

// regions.json 数字 vs 卡片可见数字
const rj = JSON.parse(fs.readFileSync(path.join(DIST, 'regions.json'), 'utf8'));
const payload = new Map();
for (const g of rj.groups) for (const r of g.regions) payload.set(r.code, r);
const numOf = (txt, unit) => {
  const m = String(txt || '').match(new RegExp('([\\d,]+)\\s*' + unit));
  return m ? Number(m[1].replace(/,/g, '')) : null;
};
const numMismatches = [];
for (const row of dom.rows) {
  const p = payload.get(row.code);
  if (!p) { numMismatches.push(`${row.code}:payload缺失`); continue; }
  const spots = numOf(row.nums.find(t => t.includes('景点')), '景点');
  const cities = numOf(row.nums.find(t => t.includes('城市')), '城市');
  if (spots !== p.spots || cities !== p.cities) {
    numMismatches.push(`${row.code}:dom=(${spots},${cities}) payload=(${p.spots},${p.cities})`);
  }
}
check('每张卡片可见数字 == regions.json', numMismatches.length === 0, numMismatches.join('; ') || '35 张全部一致');

const viewHrefBad = viewRows.filter(r => r.mainHref !== `./cn/index.html#/region=${r.code}`);
check('32 张省视图卡片深链形态正确', viewHrefBad.length === 0,
  viewHrefBad.map(r => `${r.code}→${r.mainHref}`).join('; ') || '全部为 ./cn/index.html#/region=<code>');
const mapHrefBad = mapRows.filter(r => r.mainHref !== `./${r.code}/index.html`);
check('3 张独立地图卡片链接形态正确', mapHrefBad.length === 0,
  mapHrefBad.map(r => `${r.code}→${r.mainHref}`).join('; ') || '全部为 ./<code>/index.html');
const altRows = dom.rows.filter(r => r.altHref);
check('次级链接仅 sh/henan 且指向全国图', altRows.length === 2 &&
  altRows.every(r => ['sh', 'henan'].includes(r.code) && r.altHref === `./cn/index.html#/region=${r.code}`),
  altRows.map(r => `${r.code}→${r.altHref}`).join(' '));

// ── 2) 深链运行时：进全国图后 currentView 必须等于目标 code ────────────────
const deepEntries = [];
for (const code of DEEP_CODES) {
  const row = dom.rows.find(r => r.code === code);
  if (!row) { check(`深链 ${code} 有对应卡片`, false, '卡片缺失'); continue; }
  const href = row.altHref || row.mainHref;
  const url = new URL(href, HTML).href;
  const pageErrBefore = pageErrors.length;
  const consoleErrBefore = consoleErrors.length;
  await page.goto(url, { waitUntil: 'load', timeout: 300000 });
  await page.waitForFunction(
    `window.__READY === true && window.__app && typeof window.__app.currentView === 'function' && window.__app.currentView() === ${JSON.stringify(code)}`,
    null, { timeout: 300000 });
  await page.waitForTimeout(1500);
  const info = await page.evaluate(() => ({
    hash: location.hash,
    view: window.__app.currentView(),
    ready: window.__READY === true,
    title: document.title,
  }));
  const shot = path.join(SHOT_DIR, `n41_deep_${code}.png`);
  await page.screenshot({ path: shot });
  const clip = await page.screenshot({ clip: { x: 650, y: 375, width: 300, height: 200 } });
  const stats = await shotStats(page, clip);
  const nonBlank = clip.length >= 8 * 1024 && stats.unique > 500 && stats.topRatio < 0.95;
  deepEntries.push({
    code, href, url, ...info, shotBytes: clip.length, stats,
    pageErrors: pageErrors.length - pageErrBefore,
    consoleErrors: consoleErrors.length - consoleErrBefore,
  });
  check(`深链 ${code} → currentView()==${code}`, info.view === code && info.ready, JSON.stringify(info));
  check(`深链 ${code} hash 为 #/region=${code}`, String(info.hash).startsWith(`#/region=${code}`), info.hash);
  check(`深链 ${code} 截图非空白`, nonBlank,
    `bytes=${clip.length} unique=${stats.unique} top=${stats.topRatio.toFixed(3)}`);
  check(`深链 ${code} 无未捕获异常`, pageErrors.length === pageErrBefore, pageErrors.slice(-2));
}

// ── 3) 375px 窄屏 ─────────────────────────────────────────────────────────
await page.setViewportSize({ width: 375, height: 812 });
await page.goto(HTML, { waitUntil: 'load', timeout: 120000 });
await page.waitForTimeout(500);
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
  return {
    overflowX: document.documentElement.scrollWidth - W,
    overlaps,
    outside: rects.filter(r => r.left < -0.5 || r.right > W + 0.5).length,
    cards: cards.length,
  };
});
await page.screenshot({ path: path.join(SHOT_DIR, 'n41_index_375.png') });
check('375px 窄屏无横向溢出', mobile.overflowX <= 0, mobile.overflowX);
check('375px 窄屏卡片无重叠', mobile.overlaps === 0, mobile.overlaps);
check('375px 窄屏卡片均在视口内', mobile.outside === 0, mobile.outside);
check('375px 窄屏仍渲染 35 张卡片', mobile.cards === 35, mobile.cards);

check('目录页/全国图页无未捕获 JS 异常', pageErrors.length === 0, pageErrors.slice(0, 3));

await browser.close();

const ok = checks.every(c => c.ok);
const report = {
  html: HTML, elapsedMs: Date.now() - t0, ok, checks,
  dom, deepEntries, mobile, consoleErrors, pageErrors, failedReq,
};
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(report, null, 2));
for (const c of checks) console.log(`${c.ok ? '[PASS]' : '[FAIL]'} ${c.name}${c.ok ? '' : ' -> ' + JSON.stringify(c.detail)}`);
console.log('SUMMARY', ok ? 'PASS' : 'FAIL', `(${checks.filter(c => c.ok).length}/${checks.length})`,
  `elapsed ${report.elapsedMs}ms`, 'deep', deepEntries.map(e => `${e.code}:${e.view}`).join(','));
console.log('ALLDONE');
process.exit(ok ? 0 : 1);
