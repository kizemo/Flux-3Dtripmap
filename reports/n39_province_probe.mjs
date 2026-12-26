// N39 门禁探针（无头 Edge + SwiftShader）：旧省产物刷新后可用性冒烟
//   背景：N38 收口时，dist/sh（2026-12-19 的旧打包）与 dist/henan（同样是 12-19）
//         已落后 8 个轮次（N30~N38 的手绘路网、5A 徽标、印章朱文圆印、--txt2 档位、
//         UI-UX 优化等都在 shared/ 里）。本轮用 shared/build.py 重打包两个旧省产物，
//         必须证明「重打包后仍能正常打开、样式已更新到 N38 口径、无 JS 报错」，
//         否则不能提交、不能部署。
//   判据（每个省各 4 条）：
//     1  应用已启动（window.__app 存在且 camTweening 可调用；__READY 另行记录）
//     2 无 JS 报错（pageerror + console.error）
//     3 新版样式已进产物（--txt2 = #b6c8d6，即 N38 拉开后的档位）
//     4 画布存在且渲染出标签
// 用法：node reports/n39_province_probe.mjs
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const OUT = path.join(ROOT, 'reports', '_n39');
fs.mkdirSync(OUT, { recursive: true });

let PASS = 0, FAIL = 0;
function chk(id, ok, msg) {
  if (ok) PASS++; else FAIL++;
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const targets = [
    { code: 'sh', file: path.join(ROOT, 'dist', 'sh', 'index.html') },
    { code: 'henan', file: path.join(ROOT, 'dist', 'henan', 'index.html') }
  ];
  for (const t of targets) {
    const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    const errs = [];
    page.on('pageerror', e => errs.push('pageerror: ' + String(e.message)));
    page.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text()); });
    try {
      await page.goto(pathToFileURL(t.file).href, { waitUntil: 'load', timeout: 120000 });
      let booted = false;
      try {
        await page.waitForFunction(
          "window.__app && typeof window.__app.camTweening === 'function'",
          { timeout: 90000 });
        booted = true;
      } catch (e) { /* 下面按未启动记 FAIL */ }
      await sleep(1200);
      const info = await page.evaluate(() => {
        const cs = getComputedStyle(document.documentElement);
        const cv = document.querySelector('canvas');
        return {
          ready: window.__READY === true,
          txt2: (cs.getPropertyValue('--txt2') || '').trim(),
          txt3: (cs.getPropertyValue('--txt3') || '').trim(),
          labels: document.querySelectorAll('.lbl').length,
          canvas: !!cv,
          cw: cv ? cv.width : 0,
          ch: cv ? cv.height : 0
        };
      }).catch(e => ({ err: String(e) }));
      chk(t.code + '1 应用已启动（__app 存在）', booted, booted ? 'booted, __READY=' + info.ready : 'timeout');
      chk(t.code + '2 无 JS 报错', errs.length === 0,
        'errs=' + errs.length + ' ' + errs.slice(0, 2).join(' | '));
      chk(t.code + '3 新版样式已进产物（--txt2=#b6c8d6）', info.txt2 === '#b6c8d6',
        'txt2=' + info.txt2 + ' txt3=' + info.txt3);
      chk(t.code + '4 画布存在且渲染出标签', !!info.canvas && (info.labels || 0) > 0,
        'canvas=' + info.canvas + ' ' + info.cw + 'x' + info.ch + ' labels=' + info.labels);
      await page.screenshot({ path: path.join(OUT, 'n39_' + t.code + '.png') }).catch(() => {});
    } catch (e) {
      chk(t.code + '0 页面可加载', false, String(e).slice(0, 160));
    }
    await ctx.close();
  }
  await browser.close();
  console.log('TOTAL=' + (PASS + FAIL) + ' PASS=' + PASS + ' FAIL=' + FAIL);
  process.exit(FAIL === 0 ? 0 : 1);
})();
