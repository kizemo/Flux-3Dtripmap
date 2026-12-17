// r87：浮动控制区域的展开 / 收缩按钮一致性探针
// 运行：node build/_probe_r87_fold.mjs
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = 'file:///' + path.join(ROOT, 'SH_tripmap.html').replace(/\\/g, '/');
const OUT = path.join(ROOT, 'build', '_shots');
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  executablePath: EDGE,
  headless: true,
  args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto(URL);
await page.waitForFunction('window.__READY === true', null, { timeout: 180000 });

const probe = async (tag) => {
  const info = await page.evaluate(() => {
    const out = [];
    for (const el of document.querySelectorAll('.fold-btn')) {
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      out.push({
        id: el.id || '(no-id)',
        cls: el.className,
        text: (el.textContent || '').trim(),
        title: el.getAttribute('title') || '',
        aria: el.getAttribute('aria-label') || '',
        w: Math.round(r.width), h: Math.round(r.height),
        radius: cs.borderRadius, bg: cs.backgroundColor,
        border: cs.borderWidth + ' ' + cs.borderColor,
        color: cs.color, font: cs.fontSize, display: cs.display,
        visible: r.width > 0 && r.height > 0,
      });
    }
    return out;
  });
  await page.screenshot({ path: path.join(OUT, `r87_ui_${tag}.png`) });
  return info;
};

const lines = ['=== _probe_r87_fold ==='];
const s0 = await probe('0_initial');
lines.push('-- 初始 --');
for (const b of s0) lines.push(JSON.stringify(b));

await page.click('#sideToggle');
await page.waitForTimeout(400);
const s1 = await probe('1_side_collapsed');
lines.push('-- 侧栏收起后 --');
for (const b of s1) lines.push(JSON.stringify(b));

await page.click('#sideToggle');
await page.waitForTimeout(400);
await page.click('#lgFold');
await page.waitForTimeout(400);
const s2 = await probe('2_legend_collapsed');
lines.push('-- 图层栏收起后 --');
for (const b of s2) lines.push(JSON.stringify(b));

// 判据：所有 .fold-btn 尺寸 / 圆角 / 底色 / 描边 / 字号一致；字形只允许 ‹ › ▴ ▾ ✕
const vis = s0.filter((b) => b.visible);
const key = (b) => [b.w, b.h, b.radius, b.bg, b.border, b.font, b.color].join('|');
const uniq = [...new Set(vis.map(key))];
const glyphOk = vis.every((b) => ['‹', '›', '▴', '▾', '✕'].includes(b.text));
const checks = [
  ['可见 .fold-btn 数量 >= 2', vis.length >= 2],
  ['尺寸/圆角/底色/描边/字号完全一致', uniq.length === 1],
  ['字形全部来自箭头族 ‹ › ▴ ▾ ✕', glyphOk],
  ['侧栏按钮点击后字形切换', s0.find((b) => b.id === 'sideToggle')?.text !== s1.find((b) => b.id === 'sideToggle')?.text],
  ['图层栏按钮点击后字形切换', s0.find((b) => b.id === 'lgFold')?.text !== s2.find((b) => b.id === 'lgFold')?.text],
  ['侧栏收起后按钮仍可见且在视口内', s1.some((b) => b.id === 'sideToggle' && b.visible)],
];
let fails = 0;
lines.push('-- 判据 --');
for (const [name, ok] of checks) { lines.push(`${ok ? 'PASS' : 'FAIL'}: ${name}`); if (!ok) fails++; }
lines.push(`CHECKS=${checks.length} FAILS=${fails}`);
lines.push('variant: ' + uniq.join('  ||  '));
fs.writeFileSync(path.join(ROOT, 'build', 'logs', 'probe_r87_fold.log'), lines.join('\n') + '\n', 'utf8');
console.log(lines.join('\n'));
await browser.close();
process.exit(fails ? 1 : 0);
