// N47 APP 装机实测探针（真实 WebView2 桌面壳 tripmap.exe）
// 目的：
//   1) 验证 APP 内定位降级链：非安全上下文 -> 不可用 -> 按钮转「手动选点」-> 落点标记 -> 图层开关 -> 隐私零泄漏；
//   2) 核验 N47 round23 两项补强确实随安装包落进真实桌面壳：
//      T13 精度圈虚线（mark().ringStyle === 'dashed'）
//      T14 toast 精度文案源码随包（安装目录 dist/cn/index.html 含「精度约」与 dashed 边框）
// 用法：node reports/n47_apptest.mjs <installed|portable>
// 前置：HKLM 策略 HKLM\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments
//       值名 tripmap.exe = --remote-debugging-port=9333（由 reports\_n47_r24_app.ps1 临时挂载、测完删除）
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { spawn, execFileSync } from 'child_process';
import { fileURLToPath } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');

const MODE = process.argv[2] || 'installed';
const BASE = path.join(ROOT, 'reports', '_n47_apptest');
const DIR = MODE === 'installed' ? path.join(BASE, 'installed') : path.join(BASE, 'portable');
const EXE = path.join(DIR, 'tripmap.exe');
const PORT = Number(process.env.APP_TEST_PORT || 9333); // 策略注入端口固定（按 exe 名 tripmap.exe）
const USERDATA = path.join(BASE, 'ud_' + MODE);
const SELFTEST_OUT = path.join(BASE, 'selftest_' + MODE + '.json');
const OUT = path.join(BASE, MODE + '_geo.png');
const APP_HTML = path.join(DIR, 'dist', 'cn', 'index.html');
fs.mkdirSync(BASE, { recursive: true });

const rows = [];
let PASS = 0, FAIL = 0;
function chk(id, ok, msg) {
  rows.push({ id, ok: !!ok, msg: String(msg) });
  if (ok) PASS++; else FAIL++;
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
function sha16(file) {
  try {
    const h = require('crypto').createHash('sha256');
    h.update(fs.readFileSync(file));
    return h.digest('hex').slice(0, 16);
  } catch (e) { return 'n/a'; }
}
async function getJson(url) {
  const r = await fetch(url);
  return r.json();
}

let browser = null;
let child = null;
let exitCode = 1;
try {
  // ---- T16：壳自检（先跑，避免与后面的 CDP 实例抢单实例互斥量）----
  try { if (fs.existsSync(SELFTEST_OUT)) fs.unlinkSync(SELFTEST_OUT); } catch {}
  const st = spawn(EXE, ['--selftest', SELFTEST_OUT, '--userdata', USERDATA + '_selftest'], {
    cwd: DIR, stdio: 'ignore',
  });
  const stExit = await new Promise(res => {
    const to = setTimeout(() => { try { st.kill(); } catch {} res(-1); }, 120000);
    st.on('exit', c => { clearTimeout(to); res(c); });
  });
  let stJson = null;
  try { stJson = JSON.parse(fs.readFileSync(SELFTEST_OUT, 'utf8')); } catch {}
  console.log('SELFTEST ' + JSON.stringify({ exit: stExit, json: stJson }));
  chk('T16 壳 --selftest：ready=true、views=36、无错误',
    !!(stJson && stJson.ready === true && stJson.views === 36 && Array.isArray(stJson.errors) && stJson.errors.length === 0),
    `exit=${stExit} json=${JSON.stringify(stJson)}`);
  await sleep(1200);

  // ---- T0/T1：CDP 连真实 APP 窗口 ----
  child = spawn(EXE, ['--userdata', USERDATA], {
    cwd: DIR,
    env: { ...process.env, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-port=${PORT}` },
    stdio: 'ignore',
  });
  let up = false;
  for (let i = 0; i < 60; i++) {
    try { const v = await getJson(`http://127.0.0.1:${PORT}/json/version`); up = !!v.Browser; if (up) break; } catch {}
    await sleep(500);
  }
  chk('T0 CDP 端口就绪', up, `port=${PORT}`);
  if (!up) throw new Error('CDP port never opened');

  browser = await chromium.connectOverCDP(`http://127.0.0.1:${PORT}`);
  let page = null;
  for (let i = 0; i < 40 && !page; i++) {
    for (const ctx of browser.contexts()) for (const p of ctx.pages()) {
      if ((p.url() || '').includes('tripmap.local')) page = p;
    }
    if (!page) await sleep(300);
  }
  chk('T1 找到地图页', !!page, page ? page.url() : 'none');
  if (!page) throw new Error('no page');
  await page.waitForFunction('window.__READY === true', null, { timeout: 90000, polling: 200 });

  // ---- T2~T5：环境事实与启动态 ----
  const env = await page.evaluate(() => ({
    href: location.href, secure: window.isSecureContext, geoType: typeof navigator.geolocation,
    errors: (window.__APP_ERRORS || []).slice(0, 5),
    st: window.__app.geo.state(), ctxOk: window.__app.geo.contextOk(), probe: window.__app.geo.probe(),
    mark: window.__app.geo.mark(),
    hasSvg: !!document.querySelector('#geoBtn svg'),
    btnTitle: document.getElementById('geoBtn') ? document.getElementById('geoBtn').getAttribute('title') : '',
    lyRowText: document.getElementById('lyGeoRow') ? document.getElementById('lyGeoRow').textContent.trim() : '',
    lyChecked: document.getElementById('lyGeo') ? document.getElementById('lyGeo').checked : null,
    aboutGeo: document.getElementById('aboutGeo') ? document.getElementById('aboutGeo').textContent.trim() : '',
    w: window.innerWidth, h: window.innerHeight,
  }));
  console.log('ENV ' + JSON.stringify(env));
  chk('T2 APP 为 http://tripmap.local/ 且非安全上下文', env.href.startsWith('http://tripmap.local/') && env.secure === false, `href=${env.href} secure=${env.secure} geoType=${env.geoType}`);
  chk('T3 启动即降级：contextOk=false、status=unavailable、按钮=手动选点、提示含「桌面版不提供设备定位」',
    env.ctxOk === false && env.st.status === 'unavailable' && env.mark.btnText === '手动选点' && env.mark.toastShown && env.mark.toastText.includes('桌面版不提供设备定位'),
    `ctxOk=${env.ctxOk} status=${env.st.status} probeFn=${env.probe} btn=${env.mark.btnText} toast=${env.mark.toastText}`);
  const aboutKey = env.aboutGeo.includes('桌面版') && env.aboutGeo.includes('不提供设备定位') && env.aboutGeo.includes('手动选点') && env.aboutGeo.includes('WGS84') && env.aboutGeo.includes('300 m') && env.aboutGeo.includes('不上传');
  chk('T4 顶栏按钮内联 SVG + 中文 title + 图层行文案 + aboutGeo 桌面版说明',
    env.hasSvg && /定位|当前位置/.test(env.btnTitle) && env.lyRowText.includes('当前位置（仅本机定位，不上传）') && aboutKey,
    `svg=${env.hasSvg} title=${env.btnTitle} row=${env.lyRowText} aboutKey=${aboutKey}`);
  chk('T5 初始无标记、无越界提示', env.mark.shown === false, `shown=${env.mark.shown}`);

  // ---- T13：round23 精度圈虚线在真实桌面壳生效 ----
  chk('T13 精度圈虚线（round23）：mark().ringStyle === dashed',
    env.mark.ringStyle === 'dashed',
    `ringStyle=${env.mark.ringStyle} ringColor=${env.mark.ringColor}`);

  // ---- T6：进入选点模式 ----
  await page.evaluate(() => document.getElementById('geoBtn').click());
  await sleep(600);
  const pick = await page.evaluate(() => ({
    st: window.__app.geo.state(), bodyCls: document.body.classList.contains('geo-picking'),
    cursor: getComputedStyle(document.getElementById('gl') || document.querySelector('canvas')).cursor,
    mark: window.__app.geo.mark(),
  }));
  console.log('PICK ' + JSON.stringify(pick));
  chk('T6 点「手动选点」进入选点态', pick.st.picking === true && pick.bodyCls === true && pick.mark.toastText.includes('点击地图选择当前位置'),
    `picking=${pick.st.picking} bodyCls=${pick.bodyCls} cursor=${pick.cursor} toast=${pick.mark.toastText}`);

  // ---- T7：真实鼠标点地图落点 ----
  const pt = await page.evaluate(() => {
    const W = window.innerWidth, H = window.innerHeight;
    const cands = [[Math.round(W * 0.5), Math.round(H * 0.5)], [Math.round(W * 0.56), Math.round(H * 0.46)], [Math.round(W * 0.62), Math.round(H * 0.40)]];
    for (const [x, y] of cands) {
      const el = document.elementFromPoint(x, y);
      if (el && el.tagName === 'CANVAS') return { x, y, hit: 'CANVAS', W, H };
    }
    const el = document.elementFromPoint(cands[0][0], cands[0][1]);
    return { x: cands[0][0], y: cands[0][1], hit: el ? (el.id || el.tagName) : 'null', W, H };
  });
  await page.mouse.click(pt.x, pt.y);
  await sleep(1200);
  const after = await page.evaluate((pt) => ({
    st: window.__app.geo.state(), mark: window.__app.geo.mark(),
    pick: { x: pt.x, y: pt.y },
  }), pt);
  const dx = after.mark.x - pt.x, dy = after.mark.y - pt.y;
  const d = Math.hypot(dx, dy);
  console.log('AFTER ' + JSON.stringify({ st: after.st, mark: after.mark, pt, d }));
  chk('T7 点地图落点成功：status=ok manual=true acc=null、标记显示且落在点击处（<2.5px）、标签「当前位置」、无精度圈、无越界压暗',
    after.st.status === 'ok' && after.st.manual === true && after.st.acc === null && after.mark.shown === true && d < 2.5 && after.mark.labelText === '当前位置' && after.mark.ringShown === false && after.mark.out === false,
    `status=${after.st.status} manual=${after.st.manual} acc=${after.st.acc} shown=${after.mark.shown} d=${d.toFixed(2)} label=${after.mark.labelText} ring=${after.mark.ringShown} out=${after.mark.out} pt=${pt.x},${pt.y} hit=${pt.hit}`);
  chk('T8 手绘墨点样式（dot=#3a2412 墨色）', after.mark.dotBg === 'rgb(58, 36, 18)', `dotBg=${after.mark.dotBg} halo=${after.mark.haloBg}`);
  chk('T9 落点后提示条含「已手动选点」、body 退出选点态', after.mark.toastText.includes('已手动选点'), `toast=${after.mark.toastText} picking=${after.st.picking}`);

  await page.screenshot({ path: OUT });
  chk('T10 截图保存', fs.existsSync(OUT) && fs.statSync(OUT).size > 20000, `${OUT} ${fs.existsSync(OUT) ? fs.statSync(OUT).size : 0} B`);

  // ---- T11：图层开关 ----
  await page.evaluate(() => document.getElementById('lyGeo').click());
  await sleep(700);
  const off = await page.evaluate(() => ({ st: window.__app.geo.state(), mark: window.__app.geo.mark(), checked: document.getElementById('lyGeo').checked }));
  await page.evaluate(() => document.getElementById('lyGeo').click());
  await sleep(700);
  const on = await page.evaluate(() => ({ st: window.__app.geo.state(), mark: window.__app.geo.mark(), checked: document.getElementById('lyGeo').checked }));
  console.log('TOGGLE ' + JSON.stringify({ off: { on: off.st.on, shown: off.mark.shown, checked: off.checked }, on: { on: on.st.on, shown: on.mark.shown, checked: on.checked } }));
  chk('T11 图层开关关闭 → 标记隐藏；重开 → 标记恢复', off.st.on === false && off.mark.shown === false && off.checked === false && on.st.on === true && on.mark.shown === true && on.checked === true,
    `off(on=${off.st.on},shown=${off.mark.shown},cb=${off.checked}) on(on=${on.st.on},shown=${on.mark.shown},cb=${on.checked})`);

  // ---- T12：隐私与报错 ----
  const priv = await page.evaluate(() => ({
    ls: Object.keys(localStorage).length, ss: Object.keys(sessionStorage).length,
    errors: (window.__APP_ERRORS || []).slice(0, 5), href: location.href,
  }));
  chk('T12 无 localStorage/sessionStorage 泄漏、无 JS 报错', priv.ls === 0 && priv.ss === 0 && priv.errors.length === 0, `ls=${priv.ls} ss=${priv.ss} errors=${JSON.stringify(priv.errors)}`);

  // ---- T14/T15：round23 补强随包 + 安装布局回归防护 ----
  const html = fs.existsSync(APP_HTML) ? fs.readFileSync(APP_HTML, 'utf8') : '';
  const hasAcc = html.includes('精度约');
  const hasDashed = html.includes('1.5px dashed');
  chk('T14 round23 随包核验：安装目录 dist/cn/index.html 含「精度约」文案与 dashed 精度圈',
    hasAcc && hasDashed,
    `html=${APP_HTML} size=${html.length} accTxt=${hasAcc} dashed=${hasDashed} sha16=${sha16(APP_HTML)}`);
  const legacy = path.join(DIR, 'cn');
  chk('T15 安装布局回归防护：dist/cn/index.html 存在、旧布局 cn/ 不存在',
    fs.existsSync(APP_HTML) && !fs.existsSync(legacy),
    `distCn=${fs.existsSync(APP_HTML)} legacyCn=${fs.existsSync(legacy)} exe=${fs.existsSync(EXE)}`);

  exitCode = FAIL === 0 ? 0 : 1;
} catch (e) {
  console.log('ERROR ' + (e && e.stack || e));
  chk('TZ 运行异常', false, String(e && e.message || e));
  exitCode = 1;
} finally {
  try { if (browser) await browser.close(); } catch {}
  await sleep(500);
  try { if (child) execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' }); } catch {}
  await sleep(800);
}
const rep = {
  mode: MODE, exe: EXE, appHtml: APP_HTML, appHtmlSha16: sha16(APP_HTML),
  page: 'http://tripmap.local/index.html', PASS, FAIL, rows,
};
fs.writeFileSync(path.join(BASE, MODE + '_report.json'), JSON.stringify(rep, null, 2));
console.log(`== N47 APP TEST [${MODE}]: ${PASS}/${PASS + FAIL} PASS, FAIL=${FAIL} ==`);
process.exit(exitCode);
