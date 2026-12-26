// N42 目录页搜索/筛选门禁（无头 Edge + playwright-core）
// 用法：node reports/n42_index_probe.mjs [--html <file-url>] [--out <report.json>] [--shot-dir <dir>]
//
// 校验点（N42 给目录页加的搜索 / 类型筛选 / 实时计数 / 空态 / 快捷键）：
//   1. 工具条可见；input[type=search][aria-label] 存在；三枚 chip 文案与计数 = 全部 35 / 独立地图 3 / 全国图内视图 32
//   2. 默认态 35 卡 / 8 组可见，计数「显示 35 / 35 个区域」，空态隐藏
//   3. 搜索：中文「四川」、小写拼音「sichuan」、大写「SICHUAN」、带空格「  si chuan  」都只命中 sichuan 一张
//   4. 搜索：「jiangsu」→ jiangsu；「海」→ 至少含 sh / hainan / qinghai；「zzzz」→ 0 卡 + 空态可见 + 计数 0 / 35
//   5. 清空恢复 35 卡 / 8 组 / 组头文案还原；chip 独立地图 → 3 卡 3 组；全国图内视图 → 32 卡 7 组；chip+关键词可组合
//   6. 筛选后点卡片仍能进全国图：搜 zhejiang → 点 cardmain → __READY && currentView()==zhejiang && hash
//   7. 快捷键：/ 聚焦搜索框；Escape 清空关键词
//   8. 375px 窄屏：无横向溢出、工具条元素不超出视口、卡片不重叠、仍 35 卡
//   9. 全程无未捕获 JS 异常、无 console.error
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
const OUT = argOf('--out', path.join(__dirname, '_n42', 'n42_index_probe.json'));
const SHOT_DIR = argOf('--shot-dir', path.join(__dirname, '_n42'));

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
page.setDefaultTimeout(300000);
const consoleErrors = [];
const pageErrors = [];
page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
page.on('pageerror', e => pageErrors.push(String(e && e.message || e)));

const t0 = Date.now();

const snap = () => page.evaluate(() => {
  const cards = [...document.querySelectorAll('.card[data-code]')];
  const vis = cards.filter(c => !c.hasAttribute('hidden') && c.offsetParent !== null);
  const groups = [...document.querySelectorAll('section.grp')];
  const gv = groups.filter(g => !g.hasAttribute('hidden'));
  const qEl = document.getElementById('q');
  const eEl = document.getElementById('qempty');
  const tb = document.getElementById('toolbar');
  return {
    vis: vis.length,
    visCodes: vis.map(c => c.dataset.code),
    groups: gv.length,
    groupIds: gv.map(g => g.dataset.group),
    count: (document.getElementById('qcount') || {}).textContent || '',
    emptyHidden: eEl ? eEl.hasAttribute('hidden') : null,
    emptyVisible: eEl ? (!eEl.hasAttribute('hidden') && eEl.offsetParent !== null) : null,
    heads: gv.map(g => ((g.querySelector('.grp-n') || {}).textContent || '')),
    chips: [...document.querySelectorAll('.chip')].map(c => ({
      kind: c.dataset.kind, on: c.classList.contains('on'),
      text: (c.textContent || '').replace(/\s+/g, ' ').trim(),
    })),
    qVal: qEl ? qEl.value : null,
    tbDisplay: tb ? getComputedStyle(tb).display : null,
    qType: qEl ? qEl.getAttribute('type') : null,
    qAria: qEl ? qEl.getAttribute('aria-label') : null,
    active: document.activeElement ? (document.activeElement.id || document.activeElement.tagName) : '',
  };
});
const setQ = async (v) => { await page.fill('#q', v); await page.waitForTimeout(150); };
const clickChip = async (k) => {
  await page.evaluate(kind => document.querySelector('.chip[data-kind="' + kind + '"]').click(), k);
  await page.waitForTimeout(150);
};

await page.goto(HTML, { waitUntil: 'load', timeout: 120000 });
await page.waitForTimeout(500);
let st = await snap();
await page.screenshot({ path: path.join(SHOT_DIR, 'n42_index.png') });

// ── 1) 工具条结构 ──────────────────────────────────────────────────────────
check('工具条可见', st.tbDisplay === 'flex', st.tbDisplay);
check('输入框为 type=search 且带 aria-label', st.qType === 'search' && !!st.qAria, `${st.qType} aria=${st.qAria}`);
const chipTexts = st.chips.map(c => c.text).join(' | ');
check('三枚 chip 文案与计数 = 全部 35 / 独立地图 3 / 全国图内视图 32',
  st.chips.length === 3 && st.chips[0].text === '全部 35' && st.chips[1].text === '独立地图 3' && st.chips[2].text === '全国图内视图 32',
  chipTexts);
check('默认态：35 卡 / 8 组 / 计数 35/35 / 空态隐藏',
  st.vis === 35 && st.groups === 8 && st.count === '显示 35 / 35 个区域' && st.emptyHidden === true,
  `vis=${st.vis} groups=${st.groups} count=${st.count} emptyHidden=${st.emptyHidden}`);
const origHeads = st.heads.slice();

// ── 2) 搜索：四川 / sichuan / 大小写 / 空白 ────────────────────────────────
const isOnly = (s, code) => s.vis === 1 && s.visCodes[0] === code;
await setQ('四川');
st = await snap();
check('搜「四川」→ 仅 sichuan，1 组（xinan），计数 1/35',
  isOnly(st, 'sichuan') && st.groups === 1 && st.groupIds[0] === 'xinan' && st.count === '显示 1 / 35 个区域',
  `vis=${st.visCodes.join(',')} groups=${st.groupIds.join(',')} count=${st.count}`);
await page.screenshot({ path: path.join(SHOT_DIR, 'n42_search.png') });

await setQ('sichuan');
st = await snap();
check('搜拼音「sichuan」→ 仅 sichuan', isOnly(st, 'sichuan'), st.visCodes.join(','));

await setQ('SICHUAN');
st = await snap();
check('搜大写「SICHUAN」→ 仅 sichuan', isOnly(st, 'sichuan'), st.visCodes.join(','));

await setQ('  si chuan  ');
st = await snap();
check('搜带空格「  si chuan  」→ 仅 sichuan（忽略空白）', isOnly(st, 'sichuan'), st.visCodes.join(','));

await setQ('jiangsu');
st = await snap();
check('搜「jiangsu」→ 仅 jiangsu', isOnly(st, 'jiangsu'), st.visCodes.join(','));

await setQ('海');
st = await snap();
check('搜「海」→ 含 sh / hainan / qinghai 且 ≥3 张',
  st.vis >= 3 && ['sh', 'hainan', 'qinghai'].every(c => st.visCodes.includes(c)),
  `${st.vis} 张: ${st.visCodes.join(',')}`);

await setQ('zzzz');
st = await snap();
check('搜「zzzz」→ 0 卡 / 0 组 / 空态可见 / 计数 0/35',
  st.vis === 0 && st.groups === 0 && st.emptyVisible === true && st.count === '显示 0 / 35 个区域',
  `vis=${st.vis} groups=${st.groups} empty=${st.emptyVisible} count=${st.count}`);
await page.screenshot({ path: path.join(SHOT_DIR, 'n42_empty.png') });

// ── 3) 清空恢复 ────────────────────────────────────────────────────────────
await setQ('');
st = await snap();
check('清空恢复：35 卡 / 8 组 / 空态隐藏 / 计数 35/35',
  st.vis === 35 && st.groups === 8 && st.emptyHidden === true && st.count === '显示 35 / 35 个区域',
  `vis=${st.vis} groups=${st.groups} count=${st.count}`);
check('清空后组头文案还原', JSON.stringify(st.heads) === JSON.stringify(origHeads),
  st.heads.slice(0, 2).join(' / '));

// ── 4) 类型筛选 ─────────────────────────────────────────────────────────────
await clickChip('map');
st = await snap();
check('chip「独立地图」→ 3 卡（cn/sh/henan）/ 3 组 / 计数 3/35',
  st.vis === 3 && st.visCodes.sort().join(',') === 'cn,henan,sh' && st.groups === 3 && st.count === '显示 3 / 35 个区域',
  `vis=${st.visCodes.join(',')} groups=${st.groupIds.join(',')} count=${st.count}`);

await clickChip('view');
st = await snap();
check('chip「全国图内视图」→ 32 卡 / 7 组（national 组隐藏）/ 计数 32/35',
  st.vis === 32 && st.groups === 7 && !st.groupIds.includes('national') && st.count === '显示 32 / 35 个区域',
  `vis=${st.vis} groups=${st.groups} count=${st.count}`);

await setQ('河南');
st = await snap();
check('组合：chip 全国图内视图 + 搜「河南」→ 0 卡 / 空态可见', st.vis === 0 && st.emptyVisible === true,
  `vis=${st.vis} empty=${st.emptyVisible}`);

await clickChip('map');
st = await snap();
check('组合：chip 独立地图 + 搜「河南」→ 仅 henan', isOnly(st, 'henan'), st.visCodes.join(','));

await setQ('');
st = await snap();
check('chip 独立地图 + 清空关键词 → 仍 3 卡', st.vis === 3, st.visCodes.join(','));

await clickChip('all');
st = await snap();
check('点回「全部」→ 35 卡 / 8 组', st.vis === 35 && st.groups === 8 && st.chips.find(c => c.kind === 'all').on,
  `vis=${st.vis} groups=${st.groups}`);

// ── 5) 快捷键：/ 聚焦、Escape 清空 ──────────────────────────────────────────
await page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
await page.keyboard.press('/');
await page.waitForTimeout(120);
st = await snap();
check('按「/」聚焦搜索框', st.active === 'q', st.active);

await setQ('四川');
await page.evaluate(() => document.getElementById('q').focus());
await page.keyboard.press('Escape');
await page.waitForTimeout(150);
st = await snap();
check('按 Escape 清空关键词并恢复 35 卡', st.qVal === '' && st.vis === 35, `q=${JSON.stringify(st.qVal)} vis=${st.vis}`);

// ── 6) 筛选后点卡片仍能进全国图 ─────────────────────────────────────────────
await setQ('zhejiang');
st = await snap();
const filtOk = isOnly(st, 'zhejiang');
await page.evaluate(() => {
  const a = document.querySelector('.card[data-code="zhejiang"] a.cardmain');
  if (a) a.click();
});
let deep = { view: null, hash: null, ready: false };
try {
  await page.waitForFunction(
    `window.__READY === true && window.__app && typeof window.__app.currentView === 'function' && window.__app.currentView() === 'zhejiang'`,
    null, { timeout: 300000 });
  await page.waitForTimeout(800);
  deep = await page.evaluate(() => ({
    view: window.__app.currentView(), hash: location.hash, ready: window.__READY === true,
  }));
} catch (e) {
  deep = { view: null, hash: null, ready: false, err: String(e && e.message || e).slice(0, 160) };
}
check('筛选后点 zhejiang 卡片 → 进入全国图该省视图（__READY && currentView && hash）',
  filtOk && deep.ready && deep.view === 'zhejiang' && String(deep.hash).startsWith('#/region=zhejiang'),
  JSON.stringify(deep));

// ── 7) 375px 窄屏 ───────────────────────────────────────────────────────────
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
  const els = ['q', 'chips', 'qcount'].map(id => {
    const el = document.getElementById(id);
    if (!el) return { id, missing: true };
    const r = el.getBoundingClientRect();
    return { id, left: r.left, right: r.right, w: r.width, h: r.height };
  });
  return {
    overflowX: document.documentElement.scrollWidth - W,
    overlaps,
    cards: cards.length,
    outside: rects.filter(r => r.left < -0.5 || r.right > W + 0.5).length,
    els,
  };
});
await page.screenshot({ path: path.join(SHOT_DIR, 'n42_index_375.png') });
const elsIn = mobile.els.every(e => !e.missing && e.left >= -0.5 && e.right <= 375 + 0.5 && e.w > 0 && e.h > 0);
check('375px 无横向溢出且工具条元素在视口内', mobile.overflowX <= 0 && elsIn,
  `overflowX=${mobile.overflowX} els=${JSON.stringify(mobile.els)}`);
check('375px 卡片无重叠 / 不越界 / 仍 35 卡', mobile.overlaps === 0 && mobile.outside === 0 && mobile.cards === 35,
  `overlaps=${mobile.overlaps} outside=${mobile.outside} cards=${mobile.cards}`);

// ── 8) 异常 ────────────────────────────────────────────────────────────────
check('全程无未捕获 JS 异常', pageErrors.length === 0, pageErrors.slice(0, 3));
check('全程无 console.error', consoleErrors.length === 0, consoleErrors.slice(0, 3));

await browser.close();

const ok = checks.every(c => c.ok);
const report = {
  html: HTML, elapsedMs: Date.now() - t0, ok, checks,
  summary: { total: checks.length, pass: checks.filter(c => c.ok).length },
  deep, mobile, consoleErrors, pageErrors,
};
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(report, null, 2));
for (const c of checks) console.log(`${c.ok ? '[PASS]' : '[FAIL]'} ${c.name}${c.ok ? '' : ' -> ' + JSON.stringify(c.detail)}`);
console.log('SUMMARY', ok ? 'PASS' : 'FAIL', `(${checks.filter(c => c.ok).length}/${checks.length})`, `elapsed ${report.elapsedMs}ms`);
console.log('ALLDONE');
process.exit(ok ? 0 : 1);
