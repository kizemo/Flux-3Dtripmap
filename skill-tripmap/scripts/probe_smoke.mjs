#!/usr/bin/env node
/* probe_smoke.mjs —— 无头冒烟探针（skill-tripmap 可复用脚本）
 *
 * 用途
 *   新区域地图做完后的最小验收（比项目里的 16 步门禁轻量，适合先跑）：
 *   加载页面 → 看是否 READY → 有没有 JS 异常 → 图层面板/等级图例在不在
 *   → 默认相机能不能读 → 投影能不能用 → 关键文案在不在。
 *
 * 用法
 *   node probe_smoke.mjs --html file:///G:/x/map.html --out G:/x/smoke.txt
 *                       [--url-keywords "旅行地图,景区"] [--edge <msedge.exe>]
 *
 * 约定
 *   * 无头浏览器固定 Edge + SwiftShader（不用 Chrome）；视口 1600x950。
 *   * **只读**：不写、不改任何项目文件（HTML 只被打开，不被保存）。
 *   * playwright-core 的解析方式同 fit_view.mjs（import 失败就用 createRequire 兜底）。
 *   * 结果写 --out；stdout 打判据摘要行 + 合计。
 *   * 有任何一条 FAIL ⇒ 退出码 1；运行失败 ⇒ 退出码 2。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const DEFAULT_EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const VIEW_W = 1600;
const VIEW_H = 950;
const LAYER_SWITCHES = ['lyBase', 'lyRoadName', 'lyWaterName', 'lyPeakName'];

/* ------------------------------------------------------------------ 参数 */

function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith('--')) { out._.push(t); continue; }
    const body = t.slice(2);
    const eq = body.indexOf('=');
    const key = body.replace(/-/g, '_');          // --url-keywords → url_keywords
    if (eq >= 0) out[key.slice(0, eq)] = body.slice(eq + 1);
    else if (i + 1 < argv.length && !argv[i + 1].startsWith('--')) out[key] = argv[++i];
    else out[key] = true;
  }
  return out;
}

function splitList(v) {
  if (v === undefined || v === true) return [];
  return String(v).split(',').map(x => x.trim()).filter(Boolean);
}

/* --------------------------------------------------- 解析 playwright-core */

async function loadChromium() {
  try {
    const m = await import('playwright-core');
    if (m && m.chromium) return m.chromium;
  } catch (e) { /* 继续兜底 */ }
  const scriptDir = path.dirname(fileURLToPath(import.meta.url));
  const bases = [];
  for (const root of [process.cwd(), scriptDir]) {
    let dir = path.resolve(root);
    for (let i = 0; i < 8; i++) {
      bases.push(path.join(dir, 'package.json'));
      bases.push(path.join(dir, 'build', 'package.json'));
      const up = path.dirname(dir);
      if (up === dir) break;
      dir = up;
    }
  }
  for (const b of bases) {
    try {
      if (!fs.existsSync(b)) continue;
      const req = createRequire(pathToFileURL(b).href);
      const m = req('playwright-core');
      if (m && m.chromium) return m.chromium;
    } catch (e) { /* 试下一个 */ }
  }
  throw new Error('解析不到 playwright-core。请在含 node_modules 的目录下运行，'
    + '或在 %NODE_PATH% 里指到 playwright-core。');
}

/* ------------------------------------------------------------------ 主流程 */

const args = parseArgs(process.argv.slice(2));
if (!args.html || !args.out) {
  console.error('用法: node probe_smoke.mjs --html <file url> --out <out.txt> '
    + '[--url-keywords "a,b"] [--edge <msedge.exe>]');
  process.exit(2);
}

const EDGE = typeof args.edge === 'string' ? args.edge : DEFAULT_EDGE;
if (!fs.existsSync(EDGE)) {
  console.error(`!! 找不到 Edge：${EDGE}（可用 --edge 指定 msedge.exe 路径）`);
  process.exit(2);
}
const keywords = splitList(args.url_keywords);

const chromium = await loadChromium();
const browser = await chromium.launch({
  executablePath: EDGE,
  headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: VIEW_W, height: VIEW_H } });

const pageErrors = [];
const consoleErrors = [];
page.on('pageerror', e => pageErrors.push(String(e && e.message ? e.message : e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') consoleErrors.push(String(m.text()).slice(0, 300)); });

const L = [];
let PASSED = 0, FAILED = 0;
const check = (name, cond, detail) => {
  const ok = !!cond;
  L.push(`[${ok ? 'PASS' : 'FAIL'}] ${name}${detail ? '  | ' + detail : ''}`);
  if (ok) PASSED++; else FAILED++;
  return ok;
};

let fatal = null;
try {
  L.push('=== tripmap 冒烟探针 (probe_smoke) ===');
  L.push(`地图 HTML: ${args.html}`);
  L.push(`视口: ${VIEW_W}x${VIEW_H} | 关键词: ${keywords.length ? keywords.join(' / ') : '(未指定)'}`);
  L.push('');

  /* 1) 页面加载 + READY */
  let ready = false, loadErr = '';
  try {
    await page.goto(String(args.html), { waitUntil: 'load', timeout: 180000 });
    await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
    ready = true;
  } catch (e) {
    loadErr = String(e && e.message ? e.message : e).slice(0, 200);
  }
  check('页面加载成功且 window.__READY === true', ready, ready ? 'READY=true' : '加载/等待失败: ' + loadErr);
  if (!ready) throw new Error('页面没有进入 READY，后续判据无法执行');

  await page.waitForTimeout(1500);

  /* 2) JS 异常 */
  check('页面无 JS 运行时异常与 console error',
    pageErrors.length === 0 && consoleErrors.length === 0,
    `pageErrors=${pageErrors.length} consoleErrors=${consoleErrors.length}`);
  if (pageErrors.length) L.push('  pageError 样本: ' + pageErrors.slice(0, 5).join(' || '));
  if (consoleErrors.length) L.push('  consoleError 样本: ' + consoleErrors.slice(0, 5).join(' || '));

  /* 3) 图层面板：4 个图层开关 */
  const switches = await page.evaluate(ids => ids.filter(id => !!document.getElementById(id)), LAYER_SWITCHES);
  check(`存在图层面板（${LAYER_SWITCHES.join('/')} 四个开关）`,
    switches.length === LAYER_SWITCHES.length,
    `找到 ${switches.length}/${LAYER_SWITCHES.length}: ${switches.join(',') || '(无)'}`);

  /* 4) 景区等级图例：#lvLegend 里每个 .lvrow 都带 .lvchk */
  const legend = await page.evaluate(() => {
    const host = document.getElementById('lvLegend');
    if (!host) return { has: false, rows: 0, rowsWithChk: 0, chk: 0 };
    const rows = [...host.querySelectorAll('.lvrow')];
    return {
      has: true,
      rows: rows.length,
      rowsWithChk: rows.filter(r => !!r.querySelector('.lvchk')).length,
      chk: host.querySelectorAll('.lvchk').length
    };
  });
  check('存在景区等级图例容器 #lvLegend，且每个 .lvrow 都带 .lvchk 勾选框',
    legend.has && legend.rows > 0 && legend.rowsWithChk === legend.rows,
    `#lvLegend=${legend.has} rows=${legend.rows} 带勾选框=${legend.rowsWithChk} 勾选框总数=${legend.chk}`);

  /* 5) 默认相机参数可读 */
  const cam = await page.evaluate(() => {
    const c = window.__app && window.__app.state && window.__app.state.cam;
    if (!c) return null;
    return { lon: c.lon, lat: c.lat, dist: c.dist, bearing: c.bearing, pitch: c.pitch };
  });
  const camOk = !!cam && ['lon', 'lat', 'dist', 'bearing', 'pitch']
    .every(k => typeof cam[k] === 'number' && isFinite(cam[k]));
  L.push('默认相机: ' + (cam
    ? `lon=${cam.lon} lat=${cam.lat} dist=${cam.dist} bearing=${cam.bearing} pitch=${cam.pitch}`
    : '(读不到 window.__app.state.cam)'));
  check('默认相机参数可读（lon/lat/dist/bearing/pitch）', camOk,
    cam ? 'cam 字段齐全' : 'window.__app.state.cam 不可用');

  /* 6) 页面可交互：projectGeo 能把景点投影成数字 */
  const proj = await page.evaluate(() => {
    const a = window.__app;
    if (!a || typeof a.projectGeo !== 'function') return { n: 0, ok: 0, sample: '' };
    const pins = (a.pins || []).slice(0, 5);
    let ok = 0; const bad = [];
    for (const p of pins) {
      const s = a.projectGeo(p.spot.lon, p.spot.lat);
      if (s && typeof s.x === 'number' && typeof s.y === 'number' && isFinite(s.x) && isFinite(s.y)) ok++;
      else bad.push(p.spot.id);
    }
    const sample = pins.length ? a.projectGeo(pins[0].spot.lon, pins[0].spot.lat) : null;
    return { n: pins.length, ok, bad: bad.join(','), sample: sample ? `${sample.x},${sample.y}` : '' };
  });
  check('页面可交互（projectGeo 对若干景点投影成功）',
    proj.n > 0 && proj.ok === proj.n,
    `投影成功 ${proj.ok}/${proj.n}${proj.bad ? ' 失败: ' + proj.bad : ''}${proj.sample ? ' 样本=' + proj.sample : ''}`);

  /* 7) 关键词出现在页面正文里 */
  if (keywords.length) {
    const body = await page.evaluate(() => (document.body ? document.body.innerText : ''));
    const missing = keywords.filter(k => !body.includes(k));
    check('页面正文包含全部关键词', missing.length === 0,
      `命中 ${keywords.length - missing.length}/${keywords.length}${missing.length ? ' 缺: ' + missing.join(' | ') : ''}`);
  } else {
    check('页面正文包含全部关键词（未指定关键词，跳过）', true, '未指定 --url-keywords');
  }
} catch (err) {
  fatal = String(err && err.message ? err.message : err).slice(0, 300);
  L.push(`!! 探针中断: ${fatal}`);
  FAILED++;
} finally {
  await browser.close().catch(() => { });
}

L.push('');
L.push(`==== 判据合计: PASS ${PASSED} / FAIL ${FAILED} ====`);
L.push(`==== ${FAILED === 0 ? 'ALL PASS' : 'HAS FAILURE'} ====`);

const outDir = path.dirname(path.resolve(String(args.out)));
if (outDir && !fs.existsSync(outDir)) fs.mkdirSync(outDir, { recursive: true });
fs.writeFileSync(String(args.out), L.join('\n') + '\n', 'utf8');

console.log(`PASS ${PASSED} / FAIL ${FAILED} | ${FAILED === 0 ? 'ALL PASS' : 'HAS FAILURE'}`);
if (fatal) console.error('!! ' + fatal);
process.exit(FAILED > 0 ? 1 : 0);
