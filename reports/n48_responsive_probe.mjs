// N48 门禁探针（无头 Edge + SwiftShader）：窄屏 / 手机端排版
//   判据主线（直接对着用户的抱怨写：窄屏时控制栏/信息栏遮挡地图）：
//     R1 页面无横向溢出（任何视口下 scrollWidth ≤ innerWidth）
//     R2 顶栏内容溢出时能横向滚到末（按钮一个都不掉出屏幕）
//     R3 窄屏（≤900）侧栏默认收起且完全移出视口，开关按钮在视口内
//     R4 窄屏图层栏默认只留标题条（<60px 高）；宽屏 ≤1400 自动收起
//     R5 窄屏详情面板 = 贴底全宽抽屉（真实内容、确有内容、不压地图上半屏）
//     R6 地图内容区中心 5 点不被任何 UI 面板遮挡（命中地图标签算通过）
//     R7 窄屏浮层两两不重叠
//     R8 窄屏中心区非纯色（确实画出来了）
//     R9 全程无 JS 报错
//   两条实测踩坑（写死在这里，下一轮别再犯）：
//     ① 无头 Edge 里 CSS transition 不推进（对照元素设 transition 后 computed 值永不变化），
//        所以测量前统一禁用 transition / animation，否则量到的是「过渡起点」。
//     ② 打开详情抽屉后 SwiftShader 合成会变慢，截图可能超时 —— 截图必须在打开抽屉之前拍。
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH, 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const FILE = process.env.TARGET_URL || pathToFileURL(path.join(ROOT, 'dist', 'cn', 'index.html')).href;
const OUT = path.join(ROOT, 'reports', 'n48_shots');
const SHOT_TIMEOUT = 120000;
const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra === undefined ? '' : String(extra) });
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (extra !== undefined ? ' | ' + extra : ''));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

const VIEWS = [
  { w: 1600, h: 950, tag: 'desktop', narrow: false },
  { w: 1280, h: 800, tag: 'laptop', narrow: false },
  { w: 1024, h: 768, tag: 'small', narrow: false },
  { w: 900, h: 800, tag: 'tablet', narrow: true },
  { w: 768, h: 1024, tag: 'ipad-p', narrow: true },
  { w: 640, h: 800, tag: 'phone-l', narrow: true },
  { w: 390, h: 844, tag: 'phone', narrow: true },
  { w: 360, h: 740, tag: 'phone-s', narrow: true }
];

// 任何 UI 浮层都算「遮挡地图」
const PANEL_SEL = '#topbar,#sidebar,#legend,#detail,#tourbar,#mapNote,#southSeaInset,#sideToggle,' +
  '#geoToast,#geoPermCard,#about,#searchPanel,#searchInput,#geoPanel';

// 量一次默认态布局：视口尺寸、面板矩形、地图内容区中心命中最上层元素
async function measure(page) {
  return await page.evaluate(async (panelSel) => {
    const vw = window.innerWidth, vh = window.innerHeight;
    const rect = id => {
      const el = document.getElementById(id);
      if (!el) return null;
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) return null;
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) return null;
      return { id, x: +r.x.toFixed(1), y: +r.y.toFixed(1), w: +r.width.toFixed(1), h: +r.height.toFixed(1),
        right: +r.right.toFixed(1), bottom: +r.bottom.toFixed(1) };
    };
    const tb = document.getElementById('topbar');
    const tcs = tb ? getComputedStyle(tb) : null;
    const sb = document.getElementById('sidebar');
    const lg = document.getElementById('legend');

    // 顶栏：量溢出能力 + 能不能滚到末（按钮掉了就等于滚不到）
    let scrollLeftMax = 0, lastKidRight = null;
    if (tb) {
      const max = Math.max(0, tb.scrollWidth - tb.clientWidth);
      tb.scrollLeft = max;
      scrollLeftMax = tb.scrollLeft;
      const kids = Array.from(tb.children).filter(k => {
        const cs = getComputedStyle(k);
        return cs.display !== 'none' && cs.visibility !== 'hidden';
      });
      if (kids.length) {
        const kr = kids[kids.length - 1].getBoundingClientRect();
        lastKidRight = +kr.right.toFixed(1);
      }
      tb.scrollLeft = 0;
    }

    // 地图内容区：扣掉视口内的侧栏与顶栏（用户抱怨的就是「面板压住地图」）
    let cx0 = 0, cy0 = 0;
    if (sb) {
      const r = sb.getBoundingClientRect();
      if (r.width > 1 && r.right > 1 && r.right < vw) cx0 = Math.max(cx0, r.right);
    }
    if (tb) { const r = tb.getBoundingClientRect(); if (r.height > 1) cy0 = Math.max(cy0, r.bottom); }
    const cw = Math.max(120, vw - cx0), ch = Math.max(120, vh - cy0);
    const ccx = cx0 + cw / 2, ccy = cy0 + ch / 2;
    const pts = [[ccx, ccy],
      [ccx - cw * 0.12, ccy], [ccx + cw * 0.12, ccy],
      [ccx, ccy - ch * 0.12], [ccx, ccy + ch * 0.12]];
    const hits = pts.map(([x, y]) => {
      const el = document.elementFromPoint(x, y);
      if (!el) return { tag: 'none', id: '', cls: '', panel: false, panelId: '', map: false };
      const p = el.closest ? el.closest(panelSel) : null;
      const inMap = el.id === 'gl' || el.id === 'labels' || !!(el.closest && el.closest('#labels'));
      return { tag: el.tagName.toLowerCase(), id: el.id || '',
        cls: (typeof el.className === 'string' ? el.className : ''),
        panel: !!p, panelId: p ? (p.id || p.tagName.toLowerCase()) : '', map: inMap };
    });

    return {
      vw, vh,
      docScrollW: document.documentElement.scrollWidth,
      bodyScrollW: document.body.scrollWidth,
      topbar: { overflowX: tcs ? tcs.overflowX : '', clientW: tb ? tb.clientWidth : 0, scrollW: tb ? tb.scrollWidth : 0,
        scrollLeftMax, lastKidRight, rect: rect('topbar') },
      content: { x0: +cx0.toFixed(1), y0: +cy0.toFixed(1), w: +cw.toFixed(1), h: +ch.toFixed(1),
        cx: +ccx.toFixed(1), cy: +ccy.toFixed(1) },
      sidebarCollapsed: sb ? sb.classList.contains('collapsed') : null,
      sidebar: rect('sidebar'),
      sideToggle: rect('sideToggle'),
      legendCollapsed: lg ? lg.classList.contains('collapsed') : null,
      legend: rect('legend'),
      legendVisibleKids: lg ? Array.from(lg.children).filter(c => {
        const cs = getComputedStyle(c);
        return cs.display !== 'none' && !c.classList.contains('collapsed');
      }).length : 0,
      detail: rect('detail'),
      tourbar: rect('tourbar'),
      southSeaInset: rect('southSeaInset'),
      mapNote: rect('mapNote'),
      mapNoteText: (document.getElementById('mapNote') || {}).textContent || '',
      hits
    };
  }, PANEL_SEL);
}

// 量详情底部抽屉：走真实用户路径（选中一个景点 → 面板填入内容 → 变成底部抽屉），量完还原
async function measureDetail(page) {
  return await page.evaluate(async () => {
    const dt = document.getElementById('detail');
    if (!dt) return { detailBox: null, detailHasContent: false };
    const it = document.querySelector('#list .item');
    const sid = it && (it.dataset.id || it.getAttribute('data-id'));
    if (!sid || !window.__app || !window.__app.select) return { detailBox: null, detailHasContent: false };
    try { window.__app.select(sid, false); } catch (e) { /* 忽略 */ }
    await new Promise(r => setTimeout(r, 350));
    const r = dt.getBoundingClientRect();
    const out = {
      detailBox: { x: +r.x.toFixed(1), y: +r.y.toFixed(1), w: +r.width.toFixed(1), h: +r.height.toFixed(1),
        bottom: +r.bottom.toFixed(1) },
      detailHasContent: dt.innerHTML.length > 100
    };
    dt.classList.add('hidden');            // 还原（关掉抽屉、清内容），避免影响后续判据
    dt.innerHTML = '';
    await new Promise(r => setTimeout(r, 120));
    return out;
  });
}

function overlap(a, b) {
  if (!a || !b) return 0;
  const ox = Math.min(a.right, b.right) - Math.max(a.x, b.x);
  const oy = Math.min(a.bottom, b.bottom) - Math.max(a.y, b.y);
  return (ox > 1 && oy > 1) ? +(ox * oy).toFixed(0) : 0;
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'] });
  const report = { file: FILE, views: [] };
  const consoleErrors = [];

  for (const v of VIEWS) {
    const ctx = await browser.newContext({ viewport: { width: v.w, height: v.h }, hasTouch: v.narrow });
    const page = await ctx.newPage();
    page.on('console', m => { if (m.type() === 'error') consoleErrors.push(v.tag + ': ' + m.text()); });
    page.on('pageerror', e => consoleErrors.push(v.tag + ' pageerror: ' + e.message));
    await page.goto(FILE, { waitUntil: 'load', timeout: 120000 });
    await page.waitForFunction('window.__READY === true', { timeout: 180000 });
    // 无头 Edge 里 CSS transition 不推进 ⇒ 测量前统一禁用 transition / animation
    await page.addStyleTag({ content: '*{transition:none!important;animation:none!important}' });
    await sleep(800);
    const m = await measure(page);

    // R1 无横向溢出
    check(`R1 ${v.tag} ${v.w}x${v.h} 无横向溢出`,
      m.docScrollW <= v.w + 1 && m.bodyScrollW <= v.w + 1, `doc=${m.docScrollW} body=${m.bodyScrollW}`);
    // R2 顶栏：内容溢出时能横向滚到末（原来 1024/1280 宽时右侧按钮直接掉出屏幕）
    const needScroll = m.topbar.scrollW > m.topbar.clientW + 1;
    const tbScrollable = m.topbar.overflowX === 'auto' || m.topbar.overflowX === 'scroll';
    check(`R2 ${v.tag} 顶栏溢出时可横向滚动到末`,
      !needScroll || (tbScrollable && m.topbar.scrollLeftMax > 0),
      `need=${needScroll} overflowX=${m.topbar.overflowX} scrollW=${m.topbar.scrollW} clientW=${m.topbar.clientW} scrollLeftMax=${m.topbar.scrollLeftMax}`);
    if (needScroll) {
      check(`R2b ${v.tag} 滚到末尾后顶栏最后一个按钮在视口内`,
        m.topbar.lastKidRight !== null && m.topbar.rect &&
        m.topbar.lastKidRight <= m.topbar.rect.right + 2,
        `lastKidRight=${m.topbar.lastKidRight} barRight=${m.topbar.rect ? m.topbar.rect.right : 'n/a'}`);
    }
    // R3 窄屏侧栏默认收起
    if (v.narrow) {
      check(`R3 ${v.tag} 窄屏侧栏默认收起`, m.sidebarCollapsed === true, 'collapsed=' + m.sidebarCollapsed);
      check(`R3b ${v.tag} 收起后侧栏完全移出视口`,
        !m.sidebar || m.sidebar.right <= 1 || m.sidebar.x + m.sidebar.w <= 1, JSON.stringify(m.sidebar));
      check(`R3c ${v.tag} 侧栏开关按钮在视口内`,
        m.sideToggle && m.sideToggle.x >= 0 && m.sideToggle.right <= v.w + 1, JSON.stringify(m.sideToggle));
    } else {
      check(`R3 ${v.tag} 宽屏侧栏展开`, m.sidebarCollapsed === false, 'collapsed=' + m.sidebarCollapsed);
    }
    // R4 图层栏
    if (v.narrow) {
      check(`R4 ${v.tag} 窄屏图层栏默认折叠（只留标题条）`, m.legendCollapsed === true, 'collapsed=' + m.legendCollapsed);
      check(`R4b ${v.tag} 图层栏折叠后高度 < 60px`, !m.legend || m.legend.h < 60, JSON.stringify(m.legend));
    } else if (v.w <= 1400) {
      check(`R4w ${v.tag} ${v.w}px 宽时图层栏自动收起（280px 宽图层栏会压住地图左中）`,
        m.legendCollapsed === true, 'collapsed=' + m.legendCollapsed);
    }
    // R6 地图内容区中心 5 点没被浮层遮住（命中地图标签/画布算通过）
    const blocked = m.hits.filter(h => h.panel);
    const mapHits = m.hits.filter(h => h.map).length;
    check(`R6 ${v.tag} 地图内容区中心 5 点未被 UI 面板遮挡`,
      blocked.length === 0 && mapHits >= 3,
      `blocked=${blocked.map(h => h.panelId || h.id || h.tag).join(',') || '无'} mapHits=${mapHits}/5 ` +
      `hits=${m.hits.map(h => h.id || h.cls || h.tag).join(',')}`);
    // R7 窄屏浮层互不重叠
    if (v.narrow) {
      const panels = [
        ['sidebar', m.sidebar], ['legend', m.legend], ['mapNote', m.mapNote],
        ['southSeaInset', m.southSeaInset], ['sideToggle', m.sideToggle]
      ];
      const bad = [];
      for (let i = 0; i < panels.length; i++) {
        for (let j = i + 1; j < panels.length; j++) {
          const a = overlap(panels[i][1], panels[j][1]);
          if (a > 0) bad.push(panels[i][0] + '×' + panels[j][0] + '=' + a);
        }
      }
      check(`R7 ${v.tag} 窄屏浮层两两不重叠`, bad.length === 0, bad.join(' ') || '无重叠');
    }
    // R8 窄屏画得出来（中心区域不是纯色）—— 必须在打开抽屉之前拍（SwiftShader 合成会变慢）
    if (v.narrow) {
      const buf = await page.screenshot({ timeout: SHOT_TIMEOUT });
      const variety = await page.evaluate(async (b64) => {
        const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
        const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
        const g = c.getContext('2d'); g.drawImage(img, 0, 0);
        const x0 = Math.round(img.width * 0.3), x1 = Math.round(img.width * 0.7);
        const y0 = Math.round(img.height * 0.25), y1 = Math.round(img.height * 0.7);
        const d = g.getImageData(x0, y0, x1 - x0, y1 - y0).data;
        const set = new Set();
        for (let i = 0; i < d.length; i += 4 * 37) set.add(d[i] + ',' + d[i + 1] + ',' + d[i + 2]);
        return set.size;
      }, buf.toString('base64'));
      check(`R8 ${v.tag} 窄屏地图有实际画面（中心区非纯色）`, variety >= 4, 'distinctColors=' + variety);
      await page.screenshot({ path: path.join(OUT, `n48_${v.tag}_${v.w}x${v.h}.png`), timeout: SHOT_TIMEOUT });
    }
    // R5 窄屏详情面板 = 底部抽屉（量完再开抽屉，避免影响上面的截图）
    if (v.narrow) {
      const dd = await measureDetail(page);
      const d = dd.detailBox;
      check(`R5 ${v.tag} 详情面板为底部抽屉（贴底 + 全宽）`,
        d && Math.abs(d.bottom - v.h) <= 2 && Math.abs(d.w - v.w) <= 2 && d.x <= 1, JSON.stringify(d));
      check(`R5b ${v.tag} 详情抽屉确有真实内容`, dd.detailHasContent === true, 'hasContent=' + dd.detailHasContent);
      check(`R5c ${v.tag} 详情抽屉不压地图上半屏（≤65vh，地图上部 ≥35% 可见）`,
        d && d.h <= v.h * 0.65 + 2 && d.y >= v.h * 0.35 - 2, d ? 'h=' + d.h + ' y=' + d.y : 'none');
    }
    report.views.push({ tag: v.tag, w: v.w, h: v.h, narrow: v.narrow, m });
    await ctx.close();
  }

  check('R9 全程无 JS 报错', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | ') || '0 条');
  await browser.close();

  const fails = results.filter(r => !r.ok);
  report.summary = { pass: results.length - fails.length, total: results.length, fail: fails.length,
    failed: fails.map(f => f.name) };
  fs.writeFileSync(path.join(ROOT, 'reports', 'n48_responsive.json'),
    JSON.stringify(report, null, 2), 'utf8');
  console.log(`N48 RESPONSIVE: ${results.length - fails.length}/${results.length} PASS, FAIL=${fails.length}`);
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error('N48 PROBE ERROR: ' + (e && e.stack || e)); process.exit(2); });
