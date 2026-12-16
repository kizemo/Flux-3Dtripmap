// 携程外链 v7（2026-12-16）：多查询变体 + 候选 slug 过滤 + 验证重试，复用已验证结果。
// 只接受「城市景点列表页」形态 you.ctrip.com/sight/<拼音><id>.html（实测 200），
// 拒绝景区详情页（slug 超长、含 district/tourist 等词）与验证页。
// 用法：node G:\SH_tripmap\build\_probe_ctrip4.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';

const ROOT = 'G:\\SH_tripmap';
const OUT = ROOT + '\\build\\assets\\ctrip.json';
const spots = JSON.parse(fs.readFileSync(ROOT + '\\data\\spots.json', 'utf8'));
const cities = [...new Set(spots.spots.map(s => s.city).filter(Boolean))];

let known = {};
try { known = JSON.parse(fs.readFileSync(OUT, 'utf8')); } catch (e) { /* 首次运行 */ }
// 已验证通过且 slug 形态正常的保留
const goodSlug = s => /^[a-z]{2,14}\d{1,5}$/.test(s);
const keep = {};
for (const [c, u] of Object.entries(known)) {
  const m = u.match(/\/sight\/([a-z]+\d+)\.html$/);
  if (m && goodSlug(m[1])) keep[c] = u;
}
console.log('cities ' + cities.length + '，已验证保留 ' + Object.keys(keep).length);
const todo = cities.filter(c => !keep[c]);
console.log('待补: ' + todo.join(' '));

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--disable-blink-features=AutomationControlled', '--hide-scrollbars'],
});
const ctx = await browser.newContext({
  locale: 'zh-CN',
  userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0',
  viewport: { width: 1280, height: 800 },
});

function decodeBing(href) {
  try {
    const u = new URL(href);
    const p = u.searchParams.get('u');
    if (!p) return null;
    let b = p.replace(/^a1/, '').replace(/-/g, '+').replace(/_/g, '/');
    while (b.length % 4) b += '=';
    const s = Buffer.from(b, 'base64').toString('utf8');
    return /^https?:\/\//.test(s) ? s : null;
  } catch (e) { return null; }
}

const QUERIES = c => [
  'site:you.ctrip.com/sight ' + c + ' 旅游景点',
  'site:you.ctrip.com ' + c + ' 景点攻略',
  c + ' 携程 景点 you.ctrip.com/sight',
];
const ENGINES = ['https://cn.bing.com/search?q=', 'https://www.bing.com/search?q=', 'https://www.baidu.com/s?wd='];

async function searchCity(city) {
  const page = await ctx.newPage();
  const cands = new Map();
  outer:
  for (const q of QUERIES(city)) {
    for (const base of ENGINES) {
      try {
        await page.goto(base + encodeURIComponent(q), { waitUntil: 'domcontentloaded', timeout: 30000 });
        await page.waitForTimeout(1400);
        const links = await page.$$eval('a', as => as.map(a => ({ h: a.href, mu: a.getAttribute('mu') || '' })));
        for (const { h, mu } of links) {
          for (let t of [mu, h]) {
            if (!t) continue;
            if (/bing\.com\/ck\//.test(t)) { const d = decodeBing(t); if (d) t = d; else continue; }
            const m = t.match(/^https?:\/\/you\.ctrip\.com\/sight\/([a-z]+\d+)\.html/);
            if (m) cands.set(m[1], (cands.get(m[1]) || 0) + 1);
          }
        }
        if (cands.size >= 3) break outer;
      } catch (e) { /* 换下一个引擎 */ }
    }
  }
  await page.close();
  // 短 slug（拼音+id）优先；超长 slug（景区详情页）排后面
  return [...cands.entries()]
    .sort((a, b) => (goodSlug(b[0]) ? 1 : 0) - (goodSlug(a[0]) ? 1 : 0) || b[1] - a[1])
    .map(e => e[0]);
}

async function verify(slug, city) {
  for (let attempt = 0; attempt < 3; attempt++) {
    const page = await ctx.newPage();
    await page.setExtraHTTPHeaders({ Referer: 'https://you.ctrip.com/' }).catch(() => {});
    const res = { ok: false, st: -1, title: '' };
    try {
      const r = await page.goto('https://you.ctrip.com/sight/' + slug + '.html',
        { waitUntil: 'domcontentloaded', timeout: 30000 });
      await page.waitForTimeout(1000);
      res.st = r ? r.status() : -1;
      res.title = await page.title().catch(() => '');
      res.url = page.url();
      res.ok = res.st === 200 && /you\.ctrip\.com\/sight\//.test(res.url)
        && !/验证/.test(res.title) && res.title.includes(city);
    } catch (e) { res.title = 'ERR ' + e.message; }
    await page.close();
    if (res.ok) return res;
    await new Promise(r => setTimeout(r, 2500));
  }
  return { ok: false, st: -1, title: '三次重试均未通过' };
}

const out = Object.assign({}, keep);
const report = [];
const CONC = 2;
for (let k = 0; k < todo.length; k += CONC) {
  const batch = todo.slice(k, k + CONC);
  await Promise.all(batch.map(async (city) => {
    const cands = await searchCity(city);
    const rec = { city, cands: cands.slice(0, 6), chosen: null, tried: [] };
    for (const slug of cands.slice(0, 6)) {
      const v = await verify(slug, city);
      rec.tried.push({ slug, st: v.st, title: (v.title || '').slice(0, 40), ok: v.ok });
      if (v.ok && goodSlug(slug)) { rec.chosen = slug; out[city] = 'https://you.ctrip.com/sight/' + slug + '.html'; break; }
    }
    report.push(rec);
    console.log((rec.chosen ? 'OK   ' : 'MISS ') + city + '  cands=' + cands.slice(0, 6).join(','));
  }));
}

fs.writeFileSync(OUT, JSON.stringify(out, null, 1), 'utf8');
fs.writeFileSync(ROOT + '\\build\\_ctrip_scan.json', JSON.stringify(report, null, 1), 'utf8');
const miss = cities.filter(c => !out[c]);
console.log('verified ' + (cities.length - miss.length) + '/' + cities.length + ' -> build/assets/ctrip.json');
if (miss.length) console.log('MISSING: ' + miss.join(' '));
await browser.close();
