// r91 调试：定位「等级勾选框不生效」与「推近后 lvlonly 没清空」两条根因
import { chromium } from 'playwright-core';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'file:///G:/SH_tripmap/SH_tripmap.html';

const browser = await chromium.launch({
  executablePath: EDGE, headless: true,
  args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
         '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
});
const page = await browser.newPage({ viewport: { width: 1600, height: 950 } });
page.on('pageerror', e => console.log('PAGEERROR', String(e).slice(0, 300)));
page.on('console', m => { if (m.type() === 'error') console.log('CONSOLE', m.text().slice(0, 200)); });
await page.goto(PAGE, { waitUntil: 'load', timeout: 240000 });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 180000 });
await page.waitForTimeout(1500);

const a = await page.evaluate(() => {
  const c = document.querySelector('#lvLegend .lvchk[data-lv="5A"]');
  return {
    lvFilter0: JSON.stringify(window.__app.state.lvFilter),
    hasEl: !!c,
    outer: c ? c.outerHTML : null,
    curDist: window.__app.state.cur.dist,
    camDist: window.__app.state.cam.dist,
    lvlonly: document.querySelectorAll('#labels .lbl.lvlonly').length,
    appKeys: Object.keys(window.__app).slice(0, 40)
  };
});
console.log('BEFORE', JSON.stringify(a, null, 1));

// 方式 1：直接改 checked + 派发合成 change
const b1 = await page.evaluate(() => {
  const c = document.querySelector('#lvLegend .lvchk[data-lv="5A"]');
  c.checked = false;
  c.dispatchEvent(new Event('change', { bubbles: true }));
  return { lvFilter: JSON.stringify(window.__app.state.lvFilter), chk: c.checked };
});
console.log('AFTER_SYNTH_CHANGE', JSON.stringify(b1));

// 方式 2：原生 click()
const b2 = await page.evaluate(() => {
  const c = document.querySelector('#lvLegend .lvchk[data-lv="5A"]');
  c.click();
  return { lvFilter: JSON.stringify(window.__app.state.lvFilter), chk: c.checked };
});
console.log('AFTER_NATIVE_CLICK', JSON.stringify(b2));

// 相机：setCam 后 cur.dist 是否真的变
const c1 = await page.evaluate(() => {
  const s = window.__app.state;
  s.cam.dist = 200; s.cur.dist = 200;
  return { curDist: s.cur.dist, camDist: s.cam.dist, lvlonly: document.querySelectorAll('#labels .lbl.lvlonly').length };
});
console.log('CAM_SET', JSON.stringify(c1));
await page.waitForTimeout(1500);
const c2 = await page.evaluate(() => {
  const s = window.__app.state;
  return { curDist: s.cur.dist, camDist: s.cam.dist, lvlonly: document.querySelectorAll('#labels .lbl.lvlonly').length,
           gates: window.__app.state.lvFilter ? 'has' : 'no' };
});
console.log('CAM_AFTER_WAIT', JSON.stringify(c2));

// 页面上是否真的存在 toggleLv / setLvChecked 的绑定痕迹
const d = await page.evaluate(() => {
  const c = document.querySelector('#lvLegend .lvchk[data-lv="5A"]');
  // 用 playwright 无法看 listener，改为：手动调用 onclick 是否存在
  return { hasOnchange: !!c.onchange, cls: c.className, dataLv: c.dataset.lv };
});
console.log('EL', JSON.stringify(d));

await browser.close();
