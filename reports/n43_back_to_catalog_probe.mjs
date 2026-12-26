// N43 门禁：地图页（全国图 / 上海周边 / 河南）侧栏「← 目录」返回入口（无头 Edge + playwright-core）
// 用法：node reports/n43_back_to_catalog_probe.mjs [--out <report.json>] [--shot-dir <dir>]
//
// 校验点（每页 5 条 × 3 页 + 收尾 1 条 = 16 条）：
//   1. 页面加载后存在 #toCatalog（在 #sidebar 的 .sb-title 行内）
//   2. 链接可见（尺寸 > 0 且在视口内）、文案含「目录」、href == ../index.html
//   3. 点击链接 → 落到目录页（URL 以 dist/index.html 结尾、#toolbar 存在、35 张卡片、标题为地图集）
//   4. 点击回目录过程无新增未捕获异常 / console.error
//   5. 三页（cn 用深链 #/region=henan 起，验证省级视图下也能回目录）各截一张侧栏小图
//   收尾：全程无未捕获 JS 异常
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const DIST = path.join(ROOT, 'dist');
const args = process.argv.slice(2);
const argOf = (k, d) => { const i = args.indexOf(k); return i >= 0 && args[i + 1] ? args[i + 1] : d; };
const OUT = argOf('--out', path.join(__dirname, '_n43', 'n43_back_to_catalog.json'));
const SHOT_DIR = argOf('--shot-dir', path.join(__dirname, '_n43'));
const PAGE_TIMEOUT = Number(argOf('--timeout', '300000')) || 300000;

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

// 三张地图页：cn 走省级深链（#/region=henan），验证在省级视图里也能回目录
// --base https://www.aiec.fun/tripmap 时可对线上实拍（不传则用本地 dist/ file URL）
const BASE = argOf('--base', '');
const BASE_ORIGIN = BASE ? BASE.replace(/\/+$/, '') : '';
const pageUrl = (code) => (BASE_ORIGIN
  ? `${BASE_ORIGIN}/${code}/index.html`
  : pathToFileURL(path.join(DIST, code, 'index.html')).href);
const TARGETS = [
  { code: 'cn', url: pageUrl('cn') + '#/region=henan', view: 'henan' },
  { code: 'sh', url: pageUrl('sh'), view: null },
  { code: 'henan', url: pageUrl('henan'), view: null },
];
const CATALOG_URL = BASE_ORIGIN ? `${BASE_ORIGIN}/index.html` : pathToFileURL(path.join(DIST, 'index.html')).href;
const CATALOG_PATH = new URL(CATALOG_URL).pathname;

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
         '--allow-file-access-from-files', '--hide-scrollbars', '--force-device-scale-factor=1'],
});
const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 1 });
const consoleErrors = [];
const pageErrors = [];
const attach = (p) => {
  p.setDefaultTimeout(PAGE_TIMEOUT);
  p.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  p.on('pageerror', e => pageErrors.push(String(e && e.message || e)));
  return p;
};
const newPage = async () => attach(await ctx.newPage());

const t0 = Date.now();
const rows = [];

for (const t of TARGETS) {
  const peBefore = pageErrors.length;
  const ceBefore = consoleErrors.length;
  // 每个目标页用全新页面（避免上一张大地图占用的内存 / GL 上下文拖累下一张）；
  // 慢链路下未到 __READY 再试一次（最多 2 次尝试），仍失败则记 FAIL 继续下一页。
  let page = await newPage();
  let navErr = null;
  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      await page.goto(t.url, { waitUntil: 'load', timeout: PAGE_TIMEOUT });
      await page.waitForFunction('window.__READY === true', null, { timeout: PAGE_TIMEOUT });
      navErr = null;
      break;
    } catch (e) {
      navErr = String(e && e.message || e).slice(0, 200);
      if (attempt < 2) { try { await page.close(); } catch (_) {} page = await newPage(); }
    }
  }
  if (navErr) {
    check(`[${t.code}] 页面加载到 __READY`, false, navErr);
    rows.push({ code: t.code, url: t.url, navErr });
    try { await page.close(); } catch (_) {}
    continue;
  }
  await page.waitForTimeout(900);

  const info = await page.evaluate(() => {
    const a = document.getElementById('toCatalog');
    if (!a) return { exists: false };
    const r = a.getBoundingClientRect();
    const title = a.closest('.sb-title');
    const sidebar = a.closest('#sidebar');
    return {
      exists: true,
      inSidebar: !!sidebar,
      inTitle: !!title,
      visible: r.width > 0 && r.height > 0 && r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
      text: (a.textContent || '').trim(),
      hrefAttr: a.getAttribute('href'),
      resolved: a.href,
      title: a.getAttribute('title') || '',
      view: (window.__app && typeof window.__app.currentView === 'function') ? window.__app.currentView() : null,
    };
  });

  check(`[${t.code}] 存在 #toCatalog 且在侧栏 .sb-title 行内`,
    info.exists && info.inSidebar && info.inTitle, JSON.stringify({ exists: info.exists, inSidebar: info.inSidebar, inTitle: info.inTitle }));
  check(`[${t.code}] 链接可见 / 文案含目录 / href=../index.html`,
    info.exists && info.visible && info.text.includes('目录') && info.hrefAttr === '../index.html' && info.resolved === CATALOG_URL,
    JSON.stringify({ visible: info.visible, text: info.text, href: info.hrefAttr, resolved: info.resolved, rect: info.rect }));

  // 侧栏局部小图（肉眼复核用）
  try {
    await page.screenshot({ path: path.join(SHOT_DIR, `n43_${t.code}_sidebar.png`), clip: { x: 0, y: 56, width: 360, height: 150 } });
  } catch (_) {}

  // 点击 → 回目录
  let after = { ok: false, err: null };
  try {
    await page.click('#toCatalog');
    await page.waitForFunction(
      () => document.getElementById('toolbar') && document.querySelectorAll('.card[data-code]').length === 35,
      null, { timeout: 60000 });
    after = await page.evaluate(() => ({
      ok: true,
      path: location.pathname,
      cards: document.querySelectorAll('.card[data-code]').length,
      hasToolbar: !!document.getElementById('toolbar'),
      h1: (document.querySelector('h1') || {}).textContent || '',
      emptyVisible: (() => { const e = document.getElementById('qempty'); return e ? !e.hasAttribute('hidden') : null; })(),
    }));
  } catch (e) {
    after = { ok: false, err: String(e && e.message || e).slice(0, 200) };
  }
  const landingOk = after.ok && after.path === CATALOG_PATH
    && after.cards === 35 && after.hasToolbar && (after.h1 || '').includes('旅行地图集');
  check(`[${t.code}] 点「← 目录」落到目录页（#toolbar / 35 卡 / 标题）`, landingOk, JSON.stringify(after));

  check(`[${t.code}] 回目录过程无新增异常`,
    pageErrors.length === peBefore && consoleErrors.length === ceBefore,
    JSON.stringify({ pageErrors: pageErrors.slice(peBefore), consoleErrors: consoleErrors.slice(ceBefore) }));

  if (t.code === 'henan') {
    try { await page.screenshot({ path: path.join(SHOT_DIR, 'n43_catalog_after_return.png') }); } catch (_) {}
  }
  rows.push({ code: t.code, url: t.url, info, after });
}

check('全程无未捕获 JS 异常', pageErrors.length === 0, pageErrors.slice(0, 3));

await browser.close();

const ok = checks.every(c => c.ok);
const report = {
  elapsedMs: Date.now() - t0, ok,
  summary: { total: checks.length, pass: checks.filter(c => c.ok).length },
  checks, rows, consoleErrors, pageErrors,
};
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(report, null, 2));
for (const c of checks) console.log(`${c.ok ? '[PASS]' : '[FAIL]'} ${c.name}${c.ok ? '' : ' -> ' + JSON.stringify(c.detail)}`);
console.log('SUMMARY', ok ? 'PASS' : 'FAIL', `(${checks.filter(c => c.ok).length}/${checks.length})`, `elapsed ${report.elapsedMs}ms`);
console.log('ALLDONE');
process.exit(ok ? 0 : 1);
