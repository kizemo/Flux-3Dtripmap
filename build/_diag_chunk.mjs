// 诊断：列表分片第二次滚动为什么没续载
import { chromium } from 'playwright-core';
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';
const b = await chromium.launch({ executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
const page = await b.newPage({ viewport: { width: 1600, height: 900 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e)));
await page.goto(PAGE, { waitUntil: 'load', timeout: 300000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 240000 });
const out = await page.evaluate(async () => {
  const list = document.getElementById('list');
  let ev = 0;
  list.addEventListener('scroll', () => { ev++; });
  const snap = tag => ({ tag, items: list.querySelectorAll('.item').length, top: Math.round(list.scrollTop),
    sh: list.scrollHeight, ch: list.clientHeight, limit: window.__app.state.listLimit, ev,
    cnt: document.getElementById('cnt').textContent });
  const log = [snap('init')];
  for (let i = 1; i <= 4; i++) {
    list.scrollTop = list.scrollHeight;
    await new Promise(r => setTimeout(r, 300));
    log.push(snap('after scroll ' + i));
  }
  return log;
});
console.log(JSON.stringify(out, null, 1));
console.log('errs=' + JSON.stringify(errs));
await b.close();
