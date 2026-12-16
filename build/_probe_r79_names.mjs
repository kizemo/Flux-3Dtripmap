// 2026-12-16 需求 1 复核：读页面里实际渲染的景区标签文本（DOM .nm），核对样例与残留行政字。
import { chromium } from 'playwright-core';
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e)));
await page.goto('file:///G:/SH_tripmap/SH_tripmap.html');
await page.waitForFunction(() => window.__READY === true, null, { timeout: 120000 });
await page.waitForTimeout(1500);

const res = await page.evaluate(() => {
  const els = Array.from(document.querySelectorAll('.nm'));
  const texts = els.map(e => (e.textContent || '').trim()).filter(Boolean);
  const adminHead = texts.filter(t => /^[省市区县]/.test(t));
  const adminPre = texts.filter(t => /^[\u4e00-\u9fa5]{2,4}(省|市|区|县)/.test(t));
  const want = ['乌镇古镇', '天目山', '严子陵钓台', '宁海湾横山岛', '海湾横山岛'];
  const has = {};
  want.forEach(w => { has[w] = texts.filter(t => t === w).length; });
  const hits = {};
  ['乌镇', '天目山', '严子陵', '横山岛'].forEach(k => {
    hits[k] = Array.from(new Set(texts.filter(t => t.includes(k)))).slice(0, 8);
  });
  return { total: texts.length, adminHead, adminPre: adminPre.slice(0, 40), adminPreN: adminPre.length, has, hits };
});
console.log(JSON.stringify({ res, errs }, null, 1));
await browser.close();
