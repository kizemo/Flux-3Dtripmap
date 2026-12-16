// 扬州兜底（2026-12-16）：扫描 you.ctrip.com/sight/yangzhou<id>.html，取标题含「扬州」的页面。
import { chromium } from 'playwright-core';
import fs from 'fs';
const OUT = 'G:\\SH_tripmap\\build\\assets\\ctrip.json';
const browser = await chromium.launch({
  executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless: true, args: ['--disable-blink-features=AutomationControlled', '--hide-scrollbars'],
});
const ctx = await browser.newContext({
  locale: 'zh-CN',
  userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0',
  viewport: { width: 1280, height: 800 },
});
let hit = null;
for (const id of [15, 16, 17, 20, 21, 22, 23, 24, 25, 12, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35]) {
  const slug = 'yangzhou' + id;
  const page = await ctx.newPage();
  await page.setExtraHTTPHeaders({ Referer: 'https://you.ctrip.com/' }).catch(() => {});
  let st = -1, title = '', url = '';
  try {
    const r = await page.goto('https://you.ctrip.com/sight/' + slug + '.html',
      { waitUntil: 'domcontentloaded', timeout: 25000 });
    st = r ? r.status() : -1;
    await page.waitForTimeout(900);
    title = await page.title().catch(() => '');
    url = page.url();
  } catch (e) { title = 'ERR'; }
  await page.close();
  const ok = st === 200 && /you\.ctrip\.com\/sight\//.test(url) && !/验证/.test(title) && title.includes('扬州');
  console.log((ok ? 'OK   ' : '  -  ') + slug + '  st=' + st + '  title=' + title.slice(0, 40));
  if (ok) { hit = slug; break; }
}
if (hit) {
  const m = JSON.parse(fs.readFileSync(OUT, 'utf8'));
  m['扬州'] = 'https://you.ctrip.com/sight/' + hit + '.html';
  fs.writeFileSync(OUT, JSON.stringify(m, null, 1), 'utf8');
  console.log('written 扬州 -> ' + hit + '；ctrip.json 共 ' + Object.keys(m).length + ' 条');
} else {
  console.log('!! 扬州仍未找到');
}
await browser.close();
