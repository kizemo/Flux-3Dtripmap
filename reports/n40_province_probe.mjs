// N40 门禁探针（无头 Edge + SwiftShader）：旧省产物 dist/sh、dist/henan 的逐项功能验证
//
// 背景：N39 用 shared/build.py 重打包了两个旧省产物，并用 reports/n39_province_probe.mjs
//       做了「8/8 可用性冒烟」。但 N39 §6 明确留了一条推断未验证：
//       「旧省页面上 N30~N38 的其余改动（手绘路网降饱和、5A 徽标去重、emoji→SVG、
//         铁路斑马纹与分色、顶栏铁路开关、省级去路名、合规声明、--txt2/--txt3 档位…）
//         是否都按预期生效：本轮只验了 --txt2 一个 CSS 标记 + 零 JS 报错 + 有标签渲染，
//         未逐项验证」，且 n39_sh.png 因探针截图步的异常被 .catch(()=>{}) 吞掉、盘上无截图。
//       N40 把这条推断补成已验证：静态标记（产物里逐个找关键实现）+ 浏览器实测（点开开关、
//       打开合规声明、标签渲染、截图落盘）双口径。
//
// 判据（每省 10 条静态 + 8 条浏览器 = 18 条，两个省共 36 条）：
//   静态 P1~P13：N30~N38 的关键实现是否真的进了产物
//   浏览器 B1~B8：应用启动、零报错、档位、SVG 按钮、铁路开关、合规声明、标签渲染、截图落盘
//
// 用法：node reports/n40_province_probe.mjs
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(ROOT, 'build', 'package.json'));
const { chromium } = require('playwright-core');
const EDGE_PATHS = [process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'].filter(Boolean);
const EDGE = EDGE_PATHS.find(p => fs.existsSync(p)) || EDGE_PATHS[0];
const OUT = path.join(ROOT, 'reports', '_n40');
fs.mkdirSync(OUT, { recursive: true });

let PASS = 0, FAIL = 0;
const RESULTS = [];
function chk(id, ok, msg) {
  if (ok) PASS++; else FAIL++;
  RESULTS.push({ id, ok: !!ok, msg: String(msg) });
  console.log((ok ? 'PASS ' : 'FAIL ') + id + ' | ' + msg);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

// 等待画布真正渲染出内容。
// N39 的教训：sh（28MB 单文件）在 SwiftShader 下首帧很慢，N39 的截图步异常被 .catch(()=>{}) 吞掉，
//   盘上根本没图；N40 首跑虽然截到了图，但像素统计显示 99.9% 是同一个背景色 = 空白帧（10.6 KB）。
// 这里用「中心小区域截图的 PNG 体积」当内容代理：空白区压缩后只有 ~1-2 KB，有地形/路网的区域
// 会到几十 KB。体积达标后再截整页，保证落盘的图不是空白帧。
async function waitForCanvasContent(page, tries = 30, clip = { x: 500, y: 300, width: 300, height: 200 }) {
  for (let i = 0; i < tries; i++) {
    let bytes = 0;
    try {
      const buf = await page.screenshot({ clip, type: 'png', timeout: 30000 });
      bytes = buf.length;
    } catch (e) { bytes = 0; }
    if (bytes >= 8000) return { ok: true, waitedMs: i * 2000, clipBytes: bytes };
    await sleep(2000);
  }
  return { ok: false, waitedMs: tries * 2000, clipBytes: bytes };
}

// 顶栏 / 导览条里的 6 个图标按钮（N37 把 emoji 全换成内联 SVG）
const ICON_BTN = ['topBtn', 'roadBtn', 'railBtn', 'prevBtn', 'playBtn', 'nextBtn'];
const EMOJI_RE = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]/u;

// 静态标记：每一项对应 N30~N38 的一个具体改动
const MARKERS = [
  ['P1 --txt2 档位（N38）', ['--txt2:#b6c8d6']],
  ['P2 --txt3 档位（N37）', ['--txt3:#8fa5ba']],
  ['P3 顶栏铁路网开关（N36）', ['id="railBtn"']],
  ['P4 合规声明（N26）', ['id="mapNote"', '地图示意图']],
  ['P5 来源说明弹层（N26）', ['id="about"']],
  ['P6 省级隐藏路名（N36）', ['roadLabelsHiddenInProvinceView']],
  ['P7 铁路图例斑马纹（N36）', ['repeating-linear-gradient']],
  ['P8 手绘路网降饱和锁定色（N37）', ['SKETCH_ROAD_STYLE', '#4d3320', '#fff3d4']],
  ['P9 图标并入标签 + 漂移根治（N34/N35）', ['iconAnchor', 'hascr']],
  ['P10 铁路斑马纹 + 高铁分色（N36/N13）', ['RAIL_STRIPE_PX', 'uStripe', 'c0248f']]
];

function staticChecks(code, txt) {
  for (const [name, needles] of MARKERS) {
    const miss = needles.filter(n => !txt.includes(n));
    chk(code + ' ' + name, miss.length === 0, miss.length ? '缺: ' + miss.join(',') : 'ok');
  }
  // P11 文字无投影：所有 text-shadow 声明都必须是 none（注释里的 “（text-shadow）” 不带冒号，不匹配）
  const decls = [...txt.matchAll(/text-shadow\s*:\s*([^;}]+)/g)].map(m => m[1].trim());
  const real = decls.filter(v => !/^none\b/i.test(v));
  chk(code + ' P11 文字无投影（N34：text-shadow 只允许 none）', real.length === 0,
    '声明数=' + decls.length + ' 非 none=' + (real.length ? real.slice(0, 3).join(' | ') : '0'));

  // P12 图标按钮全部是内联 SVG、且按钮文本里没有 emoji（N37）
  const bad = [];
  for (const id of ICON_BTN) {
    const re = new RegExp('<button[^>]*id="' + id + '"[^>]*>([\\s\\S]*?)</button>');
    const m = txt.match(re);
    if (!m) { bad.push(id + ':按钮缺失'); continue; }
    const inner = m[1];
    if (!inner.includes('<svg')) bad.push(id + ':无内联SVG');
    if (EMOJI_RE.test(inner)) bad.push(id + ':残留emoji');
  }
  chk(code + ' P12 图标按钮=内联SVG且无 emoji（N37）', bad.length === 0,
    bad.length ? bad.join('; ') : '6 个按钮全部合规');

  // P13 导览条三键 + 俯视/公路/铁路 六个按钮的 SVG 总数（防止模板回退）
  const svgs = (txt.match(/<svg class="ico"/g) || []).length;
  chk(code + ' P13 内联 SVG 图标总数 >= 13（N37）', svgs >= 13, 'svg.ico 数=' + svgs);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: EDGE,
    args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1']
  });
  const targets = [
    { code: 'sh', file: path.join(ROOT, 'dist', 'sh', 'index.html') },
    { code: 'henan', file: path.join(ROOT, 'dist', 'henan', 'index.html') }
  ];
  for (const t of targets) {
    const c = t.code;
    // ---------- 静态：产物里逐个找关键实现 ----------
    let txt = '';
    try { txt = fs.readFileSync(t.file, 'utf8'); } catch (e) { /* 下面按缺失记 FAIL */ }
    staticChecks(c, txt);

    // ---------- 浏览器实测 ----------
    const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    const errs = [];
    page.on('pageerror', e => errs.push('pageerror: ' + String(e.message)));
    page.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text()); });
    try {
      await page.goto(pathToFileURL(t.file).href, { waitUntil: 'load', timeout: 180000 });
      let booted = false;
      try {
        await page.waitForFunction(
          "window.__app && typeof window.__app.camTweening === 'function'",
          { timeout: 120000 });
        booted = true;
      } catch (e) { /* 下面按未启动记 FAIL */ }
      await sleep(1500);

      const info = await page.evaluate(() => {
        const cs = getComputedStyle(document.documentElement);
        const cv = document.querySelector('canvas');
        const lbl = document.querySelector('.lbl');
        const note = document.getElementById('mapNote');
        const btnIds = ['topBtn', 'roadBtn', 'railBtn', 'prevBtn', 'playBtn', 'nextBtn'];
        const btns = btnIds.map(id => {
          const el = document.getElementById(id);
          if (!el) return { id, missing: true };
          return { id, missing: false, svg: !!el.querySelector('svg'), text: (el.textContent || '').trim() };
        });
        return {
          ready: window.__READY === true,
          txt2: (cs.getPropertyValue('--txt2') || '').trim(),
          txt3: (cs.getPropertyValue('--txt3') || '').trim(),
          labels: document.querySelectorAll('.lbl').length,
          lblShadow: lbl ? getComputedStyle(lbl).textShadow : 'no-label',
          canvas: !!cv, cw: cv ? cv.width : 0, ch: cv ? cv.height : 0,
          noteVisible: note ? getComputedStyle(note).display !== 'none' : false,
          noteText: note ? (note.textContent || '') : '',
          btns: btns
        };
      }).catch(e => ({ err: String(e) }));

      chk(c + ' B1 应用已启动（__READY）', booted && info.ready === true,
        'booted=' + booted + ' __READY=' + info.ready);
      chk(c + ' B2 无 JS 报错', errs.length === 0,
        'errs=' + errs.length + (errs.length ? ' | ' + errs.slice(0, 2).join(' | ') : ''));
      chk(c + ' B3 --txt2/--txt3 档位已是 N38/N37 口径',
        info.txt2 === '#b6c8d6' && info.txt3 === '#8fa5ba',
        'txt2=' + info.txt2 + ' txt3=' + info.txt3);
      const btnsBad = (info.btns || []).filter(b => b.missing || !b.svg || EMOJI_RE.test(b.text));
      chk(c + ' B4 六个图标按钮均含内联 SVG 且无 emoji', (info.btns || []).length === 6 && btnsBad.length === 0,
        btnsBad.length ? JSON.stringify(btnsBad) : '6/6 合规');

      // 铁路网开关：点一次应改变 #railBtn 的 on 状态
      // 用 DOM 派发点击（不依赖 hit-testing）：顶栏元素被浮层遮挡时 playwright 的
      // actionability 会超时，而我们要验的是「点击事件 → setRail → on 类同步」这条链路。
      const domClick = sel => page.evaluate(s => {
        const el = document.querySelector(s);
        if (!el) throw new Error('missing ' + s);
        el.click();
        return true;
      }, sel);
      let railMsg = '未执行';
      let railOk = false;
      try {
        const before = await page.evaluate(() => document.getElementById('railBtn').classList.contains('on'));
        await domClick('#railBtn');
        await sleep(1200);
        const after = await page.evaluate(() => document.getElementById('railBtn').classList.contains('on'));
        railOk = before !== after;
        railMsg = 'on: ' + before + ' -> ' + after;
        await domClick('#railBtn'); // 复位
        await sleep(400);
      } catch (e) { railMsg = String(e).slice(0, 140); }
      chk(c + ' B5 顶栏「铁路网」开关可切换（N36）', railOk, railMsg);

      // 合规声明：#mapNote 可见 + 点击打开 #about + 关闭按钮可用
      let noteMsg = '';
      let noteOk = false;
      try {
        const open = await page.evaluate(() => {
          const a = document.getElementById('about');
          return a ? getComputedStyle(a).display : 'missing';
        });
        await domClick('#mapNote');
        await sleep(700);
        const afterOpen = await page.evaluate(() => {
          const a = document.getElementById('about');
          return a ? getComputedStyle(a).display : 'missing';
        });
        let closed = 'n/a';
        try {
          await domClick('#aboutClose');
          await sleep(400);
          closed = await page.evaluate(() => {
            const a = document.getElementById('about');
            return a ? getComputedStyle(a).display : 'missing';
          });
        } catch (e) { closed = 'ERR ' + String(e).slice(0, 60); }
        noteOk = info.noteVisible && info.noteText.includes('非测绘地图') &&
          open === 'none' && afterOpen !== 'none' && closed === 'none';
        noteMsg = 'mapNote可见=' + info.noteVisible + ' 文案含非测绘地图=' +
          info.noteText.includes('非测绘地图') + ' about: ' + open + ' -> ' + afterOpen + ' -> close ' + closed;
      } catch (e) { noteMsg = String(e).slice(0, 160); }
      chk(c + ' B6 合规声明可见且可打开来源说明（N26）', noteOk, noteMsg);

      chk(c + ' B7 标签已渲染且文字无投影（N34）',
        !!info.canvas && (info.labels || 0) > 0 && info.lblShadow === 'none',
        'canvas=' + info.canvas + ' ' + info.cw + 'x' + info.ch + ' labels=' + info.labels +
        ' lbl.textShadow=' + info.lblShadow);

      // 截图：N39 的截图步被 .catch(()=>{}) 吞掉导致盘上无 sh 截图，这里显式落盘并断言；
      // 同时先等画布真的有内容，避免截到空白帧（sh 首帧慢）。
      const shot = path.join(OUT, 'n40_' + c + '.png');
      let shotMsg = '';
      let shotOk = false;
      try {
        if (fs.existsSync(shot)) fs.unlinkSync(shot);
        const waited = await waitForCanvasContent(page);
        await page.screenshot({ path: shot, timeout: 90000 });
        const sz = fs.existsSync(shot) ? fs.statSync(shot).size : 0;
        shotOk = sz > 10000 && waited.ok;
        shotMsg = shot.replace(ROOT + path.sep, '') + ' ' + sz + ' B | 画布内容等待 ' +
          waited.waitedMs + 'ms 中心区域截图 ' + waited.clipBytes + ' B' +
          (waited.ok ? '' : '（画布始终是空白帧）');
      } catch (e) { shotMsg = String(e).slice(0, 140); }
      chk(c + ' B8 截图落盘且画布非空白（修 N39 截图被吞 / 空白帧问题）', shotOk, shotMsg);
    } catch (e) {
      chk(c + ' B0 页面可加载', false, String(e).slice(0, 180));
    }
    await ctx.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(OUT, 'n40_province_probe.json'),
    JSON.stringify({ pass: PASS, fail: FAIL, results: RESULTS }, null, 2), 'utf8');
  console.log('TOTAL=' + (PASS + FAIL) + ' PASS=' + PASS + ' FAIL=' + FAIL);
  process.exit(FAIL === 0 ? 0 : 1);
})();
