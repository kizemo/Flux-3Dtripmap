// 携程外链判定探针 v2（2026-12-16）：v1 证明 /search/ 与 /searchsite/all 是真 404，
// 而 /searchsite/?query= 被反爬验证页接管。v2 先在携程首页用**站内搜索框**实际搜一次，
// 拿到当前真实可用的搜索 URL 形态，再复测几个候选。
// 用法：node G:\SH_tripmap\build\_probe_ctrip.mjs
import { chromium } from 'playwright-core';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const NAME = '周庄古镇';
const Q = encodeURIComponent(NAME);

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--disable-blink-features=AutomationControlled', '--hide-scrollbars'],
});
const ctx = await browser.newContext({
  locale: 'zh-CN',
  userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0',
  viewport: { width: 1366, height: 900 },
});
const page = await ctx.newPage();
const snap = async (tag) => {
  const title = await page.title().catch(() => '');
  const txt = await page.evaluate(() => document.body ? document.body.innerText.slice(0, 30000) : '').catch(() => '');
  console.log(`${tag} | hit=${txt.includes('周庄')} | title=${title.slice(0, 50)} | url=${page.url().slice(0, 160)}`);
  return txt;
};

await page.goto('https://you.ctrip.com/', { waitUntil: 'domcontentloaded', timeout: 40000 });
await page.waitForTimeout(4000);
await snap('home       ');

// 找首页搜索框，列出候选
const boxes = await page.evaluate(() => {
  const out = [];
  document.querySelectorAll('input').forEach((el, i) => {
    const r = el.getBoundingClientRect();
    if (r.width < 40 || r.height < 10) return;
    out.push({ i, type: el.type, ph: el.placeholder || '', id: el.id || '', cls: (el.className || '').toString().slice(0, 40), w: Math.round(r.width) });
  });
  return out;
});
console.log('inputs: ' + JSON.stringify(boxes).slice(0, 900));

// 逐个尝试：填入关键词 + 回车
for (const b of boxes.slice(0, 6)) {
  try {
    const sel = b.id ? `#${CSS.escape(b.id)}` : `input >> nth=${b.i}`;
    const loc = page.locator('input').nth(b.i);
    await loc.fill(NAME, { timeout: 5000 });
    await page.waitForTimeout(600);
    await loc.press('Enter');
    await page.waitForTimeout(6000);
    const t = await snap(`search#${b.i}  `);
    if (t.includes('周庄')) { console.log('>>> 站内搜索可用，URL 形态见上'); break; }
    await page.goto('https://you.ctrip.com/', { waitUntil: 'domcontentloaded', timeout: 40000 });
    await page.waitForTimeout(2500);
  } catch (e) { console.log(`search#${b.i} ERR ${String(e).slice(0, 120)}`); }
}

// 复测候选 URL（此时已带 cookie，不应再撞验证页）
const URLS = [
  ['searchsite 简单名', `https://you.ctrip.com/searchsite/?query=${Q}`],
  ['www searchsite   ', `https://www.ctrip.com/searchsite/?query=${Q}`],
  ['you sight suzhou ', 'https://you.ctrip.com/sight/suzhou11.html'],
  ['you sight hangzhou', 'https://you.ctrip.com/sight/hangzhou14.html'],
];
for (const [tag, url] of URLS) {
  const p2 = await ctx.newPage();
  let st = -1, err = '';
  try {
    const resp = await p2.goto(url, { waitUntil: 'domcontentloaded', timeout: 40000 });
    st = resp ? resp.status() : -1;
    await p2.waitForTimeout(3000);
  } catch (e) { err = String(e).slice(0, 120); }
  const title = await p2.title().catch(() => '');
  const txt = await p2.evaluate(() => document.body ? document.body.innerText.slice(0, 20000) : '').catch(() => '');
  console.log(`${tag} | status=${st} | hit=${txt.includes('周庄')} | title=${title.slice(0, 50)} | url=${p2.url().slice(0, 150)}${err ? ' | ERR ' + err : ''}`);
  await p2.close();
}
await browser.close();
