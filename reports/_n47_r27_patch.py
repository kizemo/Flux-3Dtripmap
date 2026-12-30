# -*- coding: utf-8 -*-
"""N47 round27 补丁：定位权限指引弹窗 + 根因区分（file:// / 非安全来源 / 浏览器记住拒绝）。
只做精确文本替换；每个 old 串必须恰好命中 1 次，否则报错退出。
仓库文本为 CRLF：统一按 CRLF 归一化后再替换。
"""
import io, os, sys

ROOT = r'F:\soft\00selfmade\Flux_3Dtripmap'


def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


def crlf(s):
    return s.replace('\r\n', '\n').replace('\n', '\r\n')


def patch(rel, pairs):
    p = os.path.join(ROOT, rel)
    s = read(p)
    orig = s
    for i, (old, new) in enumerate(pairs):
        o, n = crlf(old), crlf(new)
        cnt = s.count(o)
        if cnt != 1:
            raise SystemExit('PATCH_FAIL %s pair#%d hits=%d :: %s' % (rel, i, cnt, old.split('\n')[0][:70]))
        s = s.replace(o, n, 1)
    write(p, s)
    print('PATCHED %-26s %d -> %d bytes' % (rel, len(orig), len(s)))


# ============================================================ app.js
APP_JS = []

APP_JS.append((
r"""  geo: { status: 'idle', lon: null, lat: null, acc: null, ts: 0, manual: false, src: '' }""",
r"""  geo: { status: 'idle', lon: null, lat: null, acc: null, ts: 0, manual: false, src: '', err: 0 }"""))

APP_JS.append((
r"""  denied: '定位权限被拒绝 · 点击「手动选点」在地图上选择当前位置',""",
r"""  denied: '定位权限被拒绝 · 点此查看如何开启定位权限',"""))

# 1) 新增：来源判定 / 权限状态 / 指引弹窗（N47 round27）
APP_JS.append((
r"""function geoContextOk() {
  try {
    if (window.isSecureContext) return true;
    const p = (location && location.protocol) || '';
    if (p === 'file:' || p === 'https:') return true;
    const h = (location && location.hostname) || '';
    return h === 'localhost' || h === '127.0.0.1' || h === '[::1]';
  } catch (_) { return false; }
}""",
r"""function geoContextOk() {
  try {
    if (window.isSecureContext) return true;
    const p = (location && location.protocol) || '';
    if (p === 'file:' || p === 'https:') return true;
    const h = (location && location.hostname) || '';
    return h === 'localhost' || h === '127.0.0.1' || h === '[::1]';
  } catch (_) { return false; }
}

/* ---------- N47 round27：定位权限指引（浏览器不弹授权框时给出可执行办法） ----------
   浏览器对定位的三种「不弹窗就拒绝」：
     ① 本地文件（file://）—— Chrome / Edge 一律拒绝且不弹窗（isSecureContext 为 true，但来源不授予定位）；
     ② 非安全来源（http 且非 localhost）—— 浏览器不弹授权框，直接判定为拒绝；
     ③ 用户此前点过「拒绝 / 阻止」—— 浏览器记住该站点选择，之后任何请求立刻返回拒绝，不再弹窗。
   三者的解决办法不同，页面必须分别给出对应步骤，而不是笼统提示「权限被拒绝」。 */
let geoGuideShown = false;
const GEO_ONLINE_BASE = 'https://www.aiec.fun/tripmap/';

function geoOriginKind() {
  let p = '', h = '';
  try { p = (location && location.protocol) || ''; h = (location && location.hostname) || ''; } catch (_) {}
  const loop = h === 'localhost' || h === '127.0.0.1' || h === '::1' || h === '[::1]' || /\.localhost$/i.test(h);
  if (p === 'https:') return 'https';
  if (p === 'http:' && loop) return 'loopback';
  if (p === 'http:') return 'insecure';
  if (p === 'file:') return 'file';
  return 'other';
}
function geoIsChromium() {
  const ua = (navigator && navigator.userAgent) || '';
  if (/Firefox\//.test(ua)) return false;
  return /Chrome\//.test(ua) || /Chromium\//.test(ua) || /Edg\//.test(ua);
}
function geoDesktopShell() {
  let h = '';
  try { h = (location && location.hostname) || ''; } catch (_) {}
  return /(^|\.)local$/i.test(h);
}
function geoRegionCode() {
  try {
    const p = (location && location.pathname) || '';
    const m = p.match(/\/(cn|sh|henan)\/index\.html/i) || p.match(/\/(cn|sh|henan)\//i);
    if (m) return m[1].toLowerCase();
  } catch (_) {}
  return 'cn';
}
function geoLocalUrl() {
  let rel = '';
  try {
    const p = (location && location.pathname) || '';
    const i = p.indexOf('/dist/');
    if (i >= 0) rel = p.slice(i + 6);
  } catch (_) {}
  if (!rel) rel = geoRegionCode() + '/index.html';
  return 'http://127.0.0.1:8765/' + rel;
}
function geoOnlineUrl() { return GEO_ONLINE_BASE + geoRegionCode() + '/index.html'; }
function geoSettingsUrl() {
  const ua = (navigator && navigator.userAgent) || '';
  if (/Edg\//.test(ua)) return 'edge://settings/content/location';
  if (/Firefox\//.test(ua)) return 'about:preferences#privacy';
  if (/Chrome\//.test(ua) || /Chromium\//.test(ua)) return 'chrome://settings/content/location';
  return 'edge://settings/content/location';
}
async function geoPermState() {
  try {
    if (navigator.permissions && navigator.permissions.query) {
      const r = await navigator.permissions.query({ name: 'geolocation' });
      return (r && r.state) ? r.state : 'unknown';
    }
  } catch (_) {}
  return 'unknown';
}
function geoPermLabel(st) {
  if (st === 'granted') return '已允许';
  if (st === 'denied') return '已拒绝（浏览器已记住，不会再弹授权框）';
  if (st === 'prompt') return '尚未询问（浏览器本应弹出授权框）';
  return '未知';
}
function geoOriginLabel(kind) {
  let p = '', h = '';
  try { p = (location && location.protocol) || ''; h = (location && location.hostname) || ''; } catch (_) {}
  if (kind === 'file') return '本地文件（' + p + '// 开头，Chrome / Edge 不给本地文件授予定位）';
  if (kind === 'insecure') return '普通 http 地址（' + h + '，非安全来源）';
  if (kind === 'loopback') return '本机地址（' + h + '，localhost 属安全来源）';
  if (kind === 'https') return '加密地址（' + h + '）';
  return '来源（' + p + '//' + h + '）';
}
function geoDeniedMessage() {
  const k = geoOriginKind();
  if (k === 'file' && geoIsChromium())
    return '定位权限被拒绝（本地文件方式打开，浏览器不会弹授权框）· 点此查看如何开启定位权限';
  if (k === 'insecure')
    return '定位权限被拒绝（当前地址不是安全来源，浏览器不会弹授权框）· 点此查看如何开启定位权限';
  return '定位权限被拒绝 · 点此查看如何重新允许定位权限';
}
function geoGuideContent(kind, perm) {
  const online = geoOnlineUrl(), local = geoLocalUrl(), setUrl = geoSettingsUrl();
  if (kind === 'file' && geoIsChromium()) return {
    why: '你是在本地文件上打开本页的（地址以 file:// 开头）。Chrome / Edge 的安全策略禁止本地文件网页读取位置，所以浏览器不会弹出定位授权框，直接返回「权限被拒绝」——这不是系统权限没开，改系统设置也没用。',
    steps: [
      '改用线上地址打开（https 才会弹授权框）：' + online,
      '或在本机起一个本地服务再打开（localhost 也算安全来源）：运行项目里的 app\\serve_local.cmd，然后访问 ' + local,
      '不想改打开方式：点「手动选点」，在地图上直接点一下你的位置（坐标只在本机计算与显示，不上传、不留存）。'
    ],
    extra: '浏览器差异：Chrome / Edge 对 file:// 页面的定位请求一律拒绝且不弹授权框；Firefox 策略不同，可点「重新申请定位」试一次。'
  };
  if (kind === 'insecure') return {
    why: geoDesktopShell()
      ? '桌面版运行在 http://tripmap.local/ 上，不是浏览器认可的安全来源，所以不会弹定位授权框，直接判定为拒绝。'
      : '当前页面通过普通 http 打开（不是 localhost，也不是 https）。浏览器只允许在安全来源下申请定位，所以不会弹授权框，直接判定为拒绝。',
    steps: [
      '换用线上地址：' + online,
      '或用本机服务打开：运行 app\\serve_local.cmd 后访问 ' + local,
      '或点「手动选点」在地图上直接指定当前位置。'
    ],
    extra: '系统层面：Windows 设置 → 隐私和安全性 → 位置 → 打开「定位服务」，并允许浏览器访问位置。'
  };
  if (perm === 'denied') return {
    why: '浏览器记住了这个网站的位置权限是「拒绝」，之后不会再弹授权框，任何定位请求都会立刻返回拒绝。要恢复必须先在浏览器里把权限改回「允许」。',
    steps: [
      '点地址栏左侧的图标（锁形 / 调谐图标）→「网站设置」→「位置」→ 改成「允许」。',
      '刷新页面（F5）后，再点顶栏「定位」，此时浏览器会重新弹出授权框，选「允许」。',
      '也可以把下面的网址复制到地址栏打开，直接检查该站点的位置权限：' + setUrl,
      '仍然不弹框时，检查系统定位服务：Windows 设置 → 隐私和安全性 → 位置 → 打开「定位服务」。',
      '不想折腾权限：点「手动选点」在地图上直接指定当前位置。'
    ],
    extra: '提示：浏览器只记录「允许 / 拒绝」两种结果，拒绝后不会自动恢复；必须由你在网站设置里手动改回允许，页面代码无法代劳。'
  };
  return {
    why: '浏览器这次没有弹出定位授权框。常见原因：地址栏左侧图标里位置被设为「阻止」、系统定位服务没开，或当前来源不被浏览器允许申请定位。',
    steps: [
      '点「重新申请定位」再试一次（若浏览器仍不弹框，看下面几条）。',
      '点地址栏左侧图标 →「网站设置」→「位置」，确认不是「阻止」。',
      'Windows 设置 → 隐私和安全性 → 位置 → 打开「定位服务」，并允许浏览器访问位置。',
      '确认打开方式：线上 https 地址或本机 localhost 地址（' + local + '）；本地文件 file:// 不会被 Chrome / Edge 授予定位。',
      '或者点「手动选点」在地图上直接指定当前位置。'
    ],
    extra: '当前定位权限状态：' + geoPermLabel(perm) + '。坐标只在本机浏览器内计算与显示，不上传、不留存。'
  };
}
async function openGeoPermGuide() {
  const dlg = document.getElementById('geoPermDlg');
  if (!dlg) return;
  geoGuideShown = true;
  const kind = geoOriginKind();
  const perm = await geoPermState();
  const c = geoGuideContent(kind, perm);
  const why = document.getElementById('geoPermWhy');
  const stEl = document.getElementById('geoPermState');
  const steps = document.getElementById('geoPermSteps');
  const extra = document.getElementById('geoPermExtra');
  const ua = (navigator && navigator.userAgent) || '';
  const bn = (ua.match(/(Edg|Chrome|Chromium|Firefox|Safari)\/[\d.]+/) || ['未知浏览器'])[0];
  if (why) why.textContent = c.why;
  if (stEl) stEl.textContent = '来源：' + geoOriginLabel(kind) + '　·　浏览器：' + bn + '　·　定位权限：' + geoPermLabel(perm) + (state.geo.err ? '　·　错误码：' + state.geo.err : '');
  if (steps) {
    steps.textContent = '';
    c.steps.forEach(t => { const li = document.createElement('li'); li.textContent = t; steps.appendChild(li); });
  }
  if (extra) extra.textContent = c.extra;
  const on = document.getElementById('geoPermOnline');
  if (on) on.style.display = (kind === 'file' || kind === 'insecure') ? '' : 'none';
  dlg.style.display = 'flex';
}
function closeGeoPermGuide() {
  const dlg = document.getElementById('geoPermDlg');
  if (dlg) dlg.style.display = 'none';
}
function openSystemLocationSettings() {
  try {
    const a = document.createElement('a');
    a.href = 'ms-settings:privacy-location';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { try { a.remove(); } catch (_) {} }, 2000);
    geoSetToast('已尝试打开 Windows「位置」设置；若没反应请手动到 设置 → 隐私和安全性 → 位置');
  } catch (_) {
    geoSetToast('请手动打开：Windows 设置 → 隐私和安全性 → 位置');
  }
}
async function copyGeoSettingsUrl() {
  const url = geoSettingsUrl();
  let ok = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) { await navigator.clipboard.writeText(url); ok = true; }
  } catch (_) {}
  if (!ok) {
    try {
      const ta = document.createElement('textarea');
      ta.value = url; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      ok = document.execCommand('copy');
      ta.remove();
    } catch (_) {}
  }
  geoSetToast(ok ? ('已复制设置网址：' + url + '（粘贴到地址栏打开）') : ('请手动复制并在地址栏打开：' + url));
}
function initGeoPermDlg() {
  const dlg = document.getElementById('geoPermDlg');
  if (!dlg || dlg.__inited) return;
  dlg.__inited = true;
  const on = (id, fn) => { const b = document.getElementById(id); if (b) b.addEventListener('click', fn); };
  on('geoPermClose', () => closeGeoPermGuide());
  on('geoPermRetry', () => { closeGeoPermGuide(); geoLocate(true); });
  on('geoPermSys', () => openSystemLocationSettings());
  on('geoPermCopy', () => copyGeoSettingsUrl());
  on('geoPermPick', () => { closeGeoPermGuide(); startGeoPick(); });
  const online = document.getElementById('geoPermOnline');
  if (online) online.addEventListener('click', () => { try { location.href = geoOnlineUrl(); } catch (_) {} });
  dlg.addEventListener('click', e => { if (e.target === dlg) closeGeoPermGuide(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && dlg.style.display === 'flex') closeGeoPermGuide(); });
}"""))

# 2) geoFail：记录错误码
APP_JS.append((
r"""function geoFail(status, msg) {
  geoReqId++;
  state.geo.status = status;
  state.geo.lon = null; state.geo.lat = null; state.geo.acc = null; state.geo.ts = 0; state.geo.manual = false; state.geo.src = '';
  syncGeoUI();
  geoSetToast(msg || GEO_STATUS_TEXT[status] || '定位失败 · 可手动选点');
}""",
r"""function geoFail(status, msg, errCode) {
  geoReqId++;
  state.geo.status = status;
  state.geo.lon = null; state.geo.lat = null; state.geo.acc = null; state.geo.ts = 0; state.geo.manual = false; state.geo.src = '';
  state.geo.err = errCode || 0;
  syncGeoUI();
  geoSetToast(msg || GEO_STATUS_TEXT[status] || '定位失败 · 可手动选点');
}"""))

# 3) syncGeoUI：拒绝态时提示条可点
APP_JS.append((
r"""  b.innerHTML = GEO_ICO_SVG + (manual ? '手动选点' : (busy ? '定位中…' : '定位'));""",
r"""  b.innerHTML = GEO_ICO_SVG + (manual ? '手动选点' : (busy ? '定位中…' : '定位'));
  const tEl = document.getElementById('geoToast');
  if (tEl) tEl.classList.toggle('act', s === 'denied');"""))

# 4) geoLocate：用户主动点击时，被拒后自动弹出指引
APP_JS.append((
r"""function geoLocate() {
  if (!geoEnabled() || state.geoOn === false) return;""",
r"""function geoLocate(fromUser) {
  if (!geoEnabled() || state.geoOn === false) return;"""))

APP_JS.append((
r"""      state.geo.src = netPhase ? 'net' : 'gps';""",
r"""      state.geo.src = netPhase ? 'net' : 'gps';
      state.geo.err = 0;
      geoGuideShown = false;"""))

APP_JS.append((
r"""      done = true;
      const st = code === 1 ? 'denied' : (code === 3 ? 'timeout' : 'unavailable');
      const msg = st === 'denied' ? GEO_STATUS_TEXT.denied
        : st === 'timeout' ? GEO_STATUS_TEXT.timeout : GEO_STATUS_TEXT.unavailable;
      geoFail(st, msg);""",
r"""      done = true;
      const st = code === 1 ? 'denied' : (code === 3 ? 'timeout' : 'unavailable');
      const msg = st === 'denied' ? geoDeniedMessage()
        : st === 'timeout' ? GEO_STATUS_TEXT.timeout : GEO_STATUS_TEXT.unavailable;
      geoFail(st, msg, code);
      if (st === 'denied' && fromUser) setTimeout(() => openGeoPermGuide(), 260);"""))

# 5) 按钮：用户点击 = geoLocate(true)
APP_JS.append((
r"""        if (state.geoPicking) { stopGeoPick(); return; }
        geoLocate();""",
r"""        if (state.geoPicking) { stopGeoPick(); return; }
        geoLocate(true);"""))

# 6) initGeoUI：提示条点击 -> 指引；初始化指引弹窗
APP_JS.append((
r"""  const mark = document.getElementById('geoMark');
  if (mark) {
    mark.__skInit = true; mark.__skRot = '';
    mark.addEventListener('click', e => { e.stopPropagation(); flyToGeo(); });""",
r"""  const toastEl = document.getElementById('geoToast');
  if (toastEl) toastEl.addEventListener('click', () => { if (state.geo.status === 'denied') openGeoPermGuide(); });
  initGeoPermDlg();
  const mark = document.getElementById('geoMark');
  if (mark) {
    mark.__skInit = true; mark.__skRot = '';
    mark.addEventListener('click', e => { e.stopPropagation(); flyToGeo(); });"""))

# 7) 自动申请：非用户触发
APP_JS.append((
r"""    if (state.geo.status !== 'idle' || state.geoPicking) return;
    geoLocate();""",
r"""    if (state.geo.status !== 'idle' || state.geoPicking) return;
    geoLocate(false);"""))

# 8) __app.geo：暴露来源 / 权限状态 / 指引
APP_JS.append((
r"""      probe: () => geoProbe(),
      contextOk: () => geoContextOk(),""",
r"""      probe: () => geoProbe(),
      contextOk: () => geoContextOk(),
      origin: () => geoOriginKind(),
      permState: () => geoPermState(),
      guide: () => openGeoPermGuide(),
      guideOpen: () => { const d = document.getElementById('geoPermDlg'); return !!(d && d.style.display === 'flex'); },"""))

APP_JS.append((
r"""        on: state.geoOn !== false, picking: !!state.geoPicking""",
r"""        on: state.geoOn !== false, picking: !!state.geoPicking,
        guideShown: !!geoGuideShown, err: state.geo.err || 0"""))

# ============================================================ index_template.html
TPL = []

TPL.append((
r"""  <div id="geoToast" role="status" aria-live="polite"></div>""",
r"""  <div id="geoToast" role="status" aria-live="polite"></div>

  <div id="geoPermDlg" role="dialog" aria-modal="true" aria-labelledby="geoPermTitle" style="position:absolute;inset:0;background:rgba(4,10,18,.82);backdrop-filter:blur(8px);z-index:72;display:none;align-items:center;justify-content:center;padding:28px">
    <div id="geoPermCard" style="max-width:660px;width:100%;max-height:86vh;display:flex;flex-direction:column;background:#132030;border:1px solid rgba(255,255,255,.16);border-radius:16px;line-height:1.8;font-size:13px">
      <div style="padding:20px 26px 0">
        <h3 id="geoPermTitle" style="font-size:16px;margin:0 0 8px;color:#eaf2fa">如何开启定位权限</h3>
        <div id="geoPermWhy" style="color:#c9d8e6;font-size:12.5px;line-height:1.8"></div>
        <div id="geoPermState" style="margin-top:8px;font-size:11.5px;color:#9fb3c6;line-height:1.7"></div>
      </div>
      <div style="flex:1;overflow-y:auto;padding:12px 26px">
        <ol id="geoPermSteps" style="margin:0;padding-left:20px;color:#dce8f2;font-size:12.5px"></ol>
        <div id="geoPermExtra" style="margin-top:12px;padding-top:10px;border-top:1px dashed rgba(255,255,255,.16);color:#9fb3c6;font-size:11.5px;line-height:1.8"></div>
      </div>
      <div style="padding:12px 26px 18px;border-top:1px solid rgba(255,255,255,.08);flex:none;display:flex;gap:8px;flex-wrap:wrap">
        <button class="tbtn" id="geoPermRetry" title="再次向浏览器申请定位权限（浏览器已记住拒绝时，需先在网站设置里改回允许）">重新申请定位</button>
        <button class="tbtn" id="geoPermOnline" title="用线上地址打开本页（https 才会弹定位授权框）" style="display:none">打开线上版</button>
        <button class="tbtn" id="geoPermSys" title="打开 Windows 系统定位设置">系统定位设置</button>
        <button class="tbtn" id="geoPermCopy" title="复制浏览器定位权限设置页网址，粘贴到地址栏打开">复制设置网址</button>
        <button class="tbtn" id="geoPermPick" title="不改权限，直接在地图上点选当前位置">手动选点</button>
        <button class="tbtn" id="geoPermClose">关闭</button>
      </div>
    </div>
  </div>"""))

# ============================================================ app.css
CSS = []

CSS.append((
r"""#geoToast.on{display:block}""",
r"""#geoToast.on{display:block}
#geoToast.act{pointer-events:auto;cursor:pointer;white-space:normal;max-width:min(560px,88vw);text-align:center;line-height:1.5}
#geoPermSteps li{margin-bottom:7px}
#geoPermSteps li::marker{color:#9fb3c6}
#geoPermCard h3{letter-spacing:.3px}"""))

# ============================================================ n47_probe.mjs
PRB = []

PRB.append((
r"""//     G 组 桌面版非安全上下文（http://tripmap.local/ 经 route 提供 dist/cn）：""",
r"""//     I 组 定位权限指引弹窗（N47 round27）：
//       I1 拒绝后提示条可点（act 类 + pointer-events:auto），指引弹窗不自动弹出
//       I2 指引内容命中 file:// 现状 + 本地服务办法（serve_local.cmd / 127.0.0.1:8765）+ 权限状态行 + 无 emoji
//       I3~I6 弹窗按钮：手动选点（关弹窗 + 进选点）/ Esc 取消 / 复制设置网址 / 关闭
//       I7~I8 关闭自动申请后，用户点击「定位」被拒 ⇒ 指引弹窗自动弹出
//     G 组 桌面版非安全上下文（http://tripmap.local/ 经 route 提供 dist/cn）："""))

PRB.append((
r"""/* ---- 不支持定位 ---- */""",
r"""/* ---- 关闭自动申请（用于验证「用户点击后」才弹指引） ---- */
const CFG_NOAUTO = `(() => {
  let v;
  Object.defineProperty(window, '__CFG', { configurable: true,
    get() { return v; },
    set(x) { v = Object.assign({}, x, { geoAuto: false }); } });
})();`;
/* ---- 不支持定位 ---- */"""))

PRB.append((
r"""  /* ===================== Z 组：零报错 ===================== */""",
r"""  /* ===================== I 组：定位权限指引弹窗（N47 round27） ===================== */
  {
    const { page: I1, rec: recI1 } = await newPage('I1', [geoStubScript({ mode: 'denied' })]);
    await waitStatus(I1, 'denied');
    await frameWait(I1, 4);
    const s1 = await I1.evaluate(() => {
      const t = document.getElementById('geoToast'), d = document.getElementById('geoPermDlg');
      return { toast: t ? t.textContent : '', act: !!(t && t.classList.contains('act')),
        pe: t ? getComputedStyle(t).pointerEvents : '', dlg: d ? d.style.display : 'none',
        origin: window.__app.geo.origin(), status: window.__app.geo.state().status };
    });
    chk('I1', /拒绝/.test(s1.toast) && s1.act === true && s1.pe === 'auto' && s1.dlg !== 'flex' && s1.status === 'denied',
      `toast=${s1.toast} act=${s1.act} pe=${s1.pe} dlg=${s1.dlg} origin=${s1.origin}`);

    await I1.click('#geoToast');
    await I1.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
    await frameWait(I1, 3);
    const g1 = await I1.evaluate(() => {
      const d = document.getElementById('geoPermDlg');
      const why = document.getElementById('geoPermWhy'), stEl = document.getElementById('geoPermState');
      const steps = document.getElementById('geoPermSteps'), extra = document.getElementById('geoPermExtra');
      const all = (why ? why.textContent : '') + '|' + (stEl ? stEl.textContent : '') + '|' + (steps ? steps.textContent : '') + '|' + (extra ? extra.textContent : '');
      return { open: !!d && d.style.display === 'flex', why: why ? why.textContent : '', state: stEl ? stEl.textContent : '',
        steps: steps ? Array.from(steps.querySelectorAll('li')).map(x => x.textContent) : [],
        shown: !!window.__app.geo.state().guideShown, emoji: /[\p{Extended_Pictographic}]/u.test(all) };
    });
    chk('I2', g1.open === true && /file:\/\//.test(g1.why) && /serve_local\.cmd/.test(g1.steps.join('|')) && /127\.0\.0\.1:8765/.test(g1.steps.join('|')) &&
      /来源/.test(g1.state) && g1.shown === true && g1.emoji === false,
      `open=${g1.open} why=${g1.why.slice(0, 46)} steps=${g1.steps.length} state=${g1.state.slice(0, 46)} emoji=${g1.emoji}`);

    await I1.click('#geoPermPick');
    await frameWait(I1, 3);
    const pk = await I1.evaluate(() => ({ open: document.getElementById('geoPermDlg').style.display === 'flex', picking: window.__app.geo.state().picking }));
    chk('I3', pk.open === false && pk.picking === true, `open=${pk.open} picking=${pk.picking}`);
    await I1.keyboard.press('Escape');
    await frameWait(I1, 3);
    const pk2 = await I1.evaluate(() => ({ picking: window.__app.geo.state().picking, open: document.getElementById('geoPermDlg').style.display === 'flex' }));
    chk('I4', pk2.picking === false && pk2.open === false, `picking=${pk2.picking} open=${pk2.open}`);

    await I1.evaluate(() => window.__app.geo.guide());
    await I1.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
    await I1.click('#geoPermCopy');
    await frameWait(I1, 3);
    const cp = await I1.evaluate(() => ({ toast: (document.getElementById('geoToast') || {}).textContent || '' }));
    chk('I5', /settings\/content\/location/.test(cp.toast), `toast=${cp.toast}`);
    await I1.click('#geoPermClose');
    await frameWait(I1, 3);
    const cl = await I1.evaluate(() => ({ open: document.getElementById('geoPermDlg').style.display === 'flex' }));
    chk('I6', cl.open === false, `open=${cl.open}`);
    allErrs.push(recI1);
    await I1.close();

    const { page: I2, rec: recI2 } = await newPage('I2', [CFG_NOAUTO, geoStubScript({ mode: 'denied' })]);
    await frameWait(I2, 4);
    const pre = await I2.evaluate(() => ({ status: window.__app.geo.state().status, auto: window.__app.cfg.geoAuto, calls: window.__geoTest.calls }));
    chk('I7', pre.status === 'idle' && pre.auto === false && pre.calls === 0, `status=${pre.status} auto=${pre.auto} calls=${pre.calls}`);
    await I2.click('#geoBtn');
    await I2.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
    await frameWait(I2, 3);
    const g2 = await I2.evaluate(() => ({ open: document.getElementById('geoPermDlg').style.display === 'flex', calls: window.__geoTest.calls, status: window.__app.geo.state().status }));
    chk('I8', g2.open === true && g2.calls === 1 && g2.status === 'denied', `open=${g2.open} calls=${g2.calls} status=${g2.status}`);
    allErrs.push(recI2);
    await I2.close();
  }

  /* ===================== Z 组：零报错 ===================== */"""))

# ============================================================ 执行
patch(r'shared\app.js', APP_JS)
patch(r'shared\index_template.html', TPL)
patch(r'shared\app.css', CSS)
patch(r'reports\n47_probe.mjs', PRB)

# 本地服务器启动器（纯 ASCII，CRLF）
cmd = r"""@echo off
REM ============================================================
REM  Flux 3D tripmap - local HTTP server for geolocation
REM  Browsers only grant geolocation on https / localhost.
REM  This script serves the project at http://127.0.0.1:8765/
REM  Usage: run this file, then open the URL it prints.
REM ============================================================
setlocal
cd /d "%~dp0.."
set "PORT=8765"
echo [Flux 3D tripmap] Serving %CD% on http://127.0.0.1:%PORT%/
where py >nul 2>nul
if not errorlevel 1 (
  start "tripmap-local" cmd /c "py -3 -m http.server %PORT% --bind 127.0.0.1"
  goto :open
)
where python >nul 2>nul
if not errorlevel 1 (
  start "tripmap-local" cmd /c "python -m http.server %PORT% --bind 127.0.0.1"
  goto :open
)
echo Python 3 not found. Install Python 3, or open the online version:
echo   https://www.aiec.fun/tripmap/cn/index.html
pause
exit /b 1
:open
timeout /t 3 >nul
start "" "http://127.0.0.1:%PORT%/cn/index.html"
echo If the browser does not ask for location, check the site permission
echo (address bar icon -^> Site settings -^> Location -^> Allow) and reload.
endlocal
"""
with io.open(os.path.join(ROOT, 'app', 'serve_local.cmd'), 'w', encoding='ascii', newline='') as f:
    f.write(crlf(cmd))
print('WROTE app/serve_local.cmd')
print('ALL PATCHES OK')
