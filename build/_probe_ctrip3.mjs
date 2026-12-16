// 携程外链 v5（2026-12-16）：扫描 you.ctrip.com/sight/<城市id>.html 的标题，建立「城市名 → 城市景点页 URL」。
// 依据：v4 实测 http://you.ctrip.com/sight/11/143974.html 可用（11 = 苏州），
//       且 you.ctrip.com/sight/suzhou11.html / hangzhou14.html 均 200。
// 用法：node G:\SH_tripmap\build\_probe_ctrip3.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const browser = await chromium.launch({
  executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless: true,
  args: ['--disable-blink-features=AutomationControlled', '--hide-scrollbars'],
});
const ctx = await browser.newContext({
  locale: 'zh-CN',
  userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0',
  viewport: { width: 1280, height: 800 },
});

const probeOne = async (id) => {
  const page = await ctx.newPage();
  let st = -1, title = '', url = '';
  try {
    const r = await page.goto(`https://you.ctrip.com/sight/${id}.html`, { waitUntil: 'domcontentloaded', timeout: 25000 });
    st = r ? r.status() : -1;
    await page.waitForTimeout(900);
    title = await page.title().catch(() => '');
    url = page.url();
  } catch (e) { /* ignore */ }
  await page.close();
  return { id, st, title, url };
};

// 先验证数字城市页形态
const t = await probeOne(11);
console.log('numeric city page test: ' + JSON.stringify(t));
const ok = t.st === 200 && /旅游景点|攻略/.test(t.title) && !/验证/.test(t.title);
const out = {};
if (ok) {
  const ids = [];
  for (let i = 1; i <= 300; i++) ids.push(i);
  const CONC = 4;
  for (let k = 0; k < ids.length; k += CONC) {
    const batch = ids.slice(k, k + CONC);
    const res = await Promise.all(batch.map(probeOne));
    for (const r of res) {
      if (r.st !== 200 || /验证/.test(r.title)) continue;
      const m = r.title.match(/^([^\s_]{2,8}?)旅游景点/);
      const name = m ? m[1] : '';
      if (name) out[name] = r.url.replace(/\?.*$/, '');
    }
    if (k % 60 === 0) console.log(`scanned ${k + batch.length}/300, cities so far ${Object.keys(out).length}`);
  }
} else {
  console.log('!! 数字城市页不可用，需要换形态');
}
fs.writeFileSync('G:\\SH_tripmap\\build\\_ctrip_cityids.json', JSON.stringify(out, null, 1), 'utf8');
console.log('cities found ' + Object.keys(out).length + ' -> build/_ctrip_cityids.json');
console.log(JSON.stringify(out).slice(0, 1800));
await browser.close();
