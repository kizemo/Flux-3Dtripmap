// 携程外链 v4（2026-12-16）：拿到「城市名 → you.ctrip.com/sight/<slug><id>.html」映射。
// 渠道：① sitemap；② 已确认可访问的城市景点页里的城市切换链接；③ 顺带打印 spots.json 的城市清单。
// 用法：node G:\SH_tripmap\build\_probe_ctrip2.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const spots = JSON.parse(fs.readFileSync('G:\\SH_tripmap\\data\\spots.json', 'utf8')).spots;
const cities = {};
spots.forEach(s => { const c = s.city || '(无)'; cities[c] = (cities[c] || 0) + 1; });
const cl = Object.entries(cities).sort((a, b) => b[1] - a[1]);
console.log('cities ' + cl.length + ': ' + cl.map(([c, n]) => `${c}(${n})`).join(' '));

const browser = await chromium.launch({
  executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless: true,
  args: ['--disable-blink-features=AutomationControlled', '--hide-scrollbars'],
});
const ctx = await browser.newContext({
  locale: 'zh-CN',
  userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0',
  viewport: { width: 1600, height: 1400 },
});
const found = new Map();   // 城市名 -> href
const addLinks = got => got.forEach(([t, h]) => { if (!found.has(t)) found.set(t, h); });

// ① sitemap（文本抓取，不走页面）
for (const sm of ['https://you.ctrip.com/sitemap.xml', 'https://you.ctrip.com/sitemap_index.xml',
                  'https://you.ctrip.com/robots.txt']) {
  try {
    const r = await ctx.request.get(sm, { timeout: 30000 });
    const body = await r.text();
    const urls = (body.match(/https?:\/\/[^\s<"']*\/sight\/[a-z]+\d+\.html/g) || []);
    console.log(`${sm} -> ${r.status()} len=${body.length} sightUrls=${urls.length}`);
    urls.slice(0, 400).forEach(u => { const m = u.match(/\/sight\/([a-z]+)(\d+)\.html/); if (m) found.set(m[1], u); });
    if (sm.endsWith('robots.txt')) console.log('robots: ' + body.slice(0, 600).replace(/\s+/g, ' '));
  } catch (e) { console.log(`${sm} ERR ${String(e).slice(0, 120)}`); }
}

// ② 城市景点页里的城市切换链接
const page = await ctx.newPage();
for (const url of ['https://you.ctrip.com/sight/shanghai2.html', 'https://you.ctrip.com/sight/suzhou11.html',
                   'https://you.ctrip.com/sight/hangzhou14.html', 'https://you.ctrip.com/sight/']) {
  try {
    const resp = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await page.waitForTimeout(4000);
    const got = await page.evaluate(() => {
      const out = [];
      document.querySelectorAll('a[href*="/sight/"]').forEach(a => {
        const t = (a.textContent || '').trim();
        if (t && t.length <= 12) out.push([t, a.href]);
      });
      return out;
    });
    console.log(`${url} -> status=${resp ? resp.status() : -1} links=${got.length}`);
    addLinks(got);
  } catch (e) { console.log(`${url} ERR ${String(e).slice(0, 120)}`); }
}

const arr = [...found.entries()].map(([name, href]) => ({ name, href }));
fs.writeFileSync('G:\\SH_tripmap\\build\\_ctrip_cities.json', JSON.stringify(arr, null, 1), 'utf8');
console.log('dumped ' + arr.length + ' -> build/_ctrip_cities.json');
console.log('sample: ' + JSON.stringify(arr.slice(0, 40)));
await browser.close();
