# -*- coding: utf-8 -*-
"""N47 round27 第二轮补丁：被拒后首次点击「定位」先弹获取权限指引，看过指引后再点 = 手动选点。
按 CRLF 归一化后精确替换；每个 old 串必须恰好命中 1 次，否则 PATCH_FAIL 退出。"""
import sys, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load(rel):
    p = os.path.join(ROOT, rel)
    b = open(p, 'rb').read()
    bom = b.startswith(b'\xef\xbb\xbf')
    t = b.decode('utf-8-sig')
    crlf = '\r\n' in t
    t = t.replace('\r\n', '\n')
    return p, t, crlf, bom

def save(p, t, crlf, bom):
    if crlf:
        t = t.replace('\n', '\r\n')
    data = t.encode('utf-8')
    if bom:
        data = b'\xef\xbb\xbf' + data
    open(p, 'wb').write(data)

def rep(t, old, new, tag):
    n = t.count(old)
    if n != 1:
        print('PATCH_FAIL %s: count=%d' % (tag, n))
        sys.exit(1)
    print('  ok %s' % tag)
    return t.replace(old, new)

# ============================ shared/app.js ============================
p, t, crlf, bom = load('shared/app.js')

t = rep(t, """const GEO_TITLE_MANUAL = '手动选点：点击地图选择当前位置（按 Esc 取消）';""",
"""const GEO_TITLE_MANUAL = '手动选点：点击地图选择当前位置（按 Esc 取消）';
const GEO_TITLE_DENIED = '定位权限被拒绝 · 点击查看如何开启定位权限（看过指引后再点即手动选点）';""", 'app:title-denied')

t = rep(t, """  state.geo.err = errCode || 0;
  syncGeoUI();""",
"""  state.geo.err = errCode || 0;
  if (status === 'denied') geoGuideShown = false;   // N47 round27：新的拒绝 ⇒ 下次点击先重新给出获取权限指引
  syncGeoUI();""", 'app:geofail-reset-guide')

t = rep(t, """  b.innerHTML = GEO_ICO_SVG + (manual ? '手动选点' : (busy ? '定位中…' : '定位'));""",
"""  const needGuide = (s === 'denied' && !geoGuideShown);   // N47 round27：被拒且还没看过指引 ⇒ 按钮仍是「定位」，首次点击弹指引
  b.innerHTML = GEO_ICO_SVG + (needGuide ? '定位' : (manual ? '手动选点' : (busy ? '定位中…' : '定位')));""", 'app:syncgui-label')

t = rep(t, """  const title = state.geoPicking ? '当前为手动选点：点击地图选择当前位置（按 Esc 取消）'
    : manual ? GEO_TITLE_MANUAL : (busy ? '正在定位当前位置…' : GEO_TITLE_DEFAULT);""",
"""  const title = state.geoPicking ? '当前为手动选点：点击地图选择当前位置（按 Esc 取消）'
    : needGuide ? GEO_TITLE_DENIED : (manual ? GEO_TITLE_MANUAL : (busy ? '正在定位当前位置…' : GEO_TITLE_DEFAULT));""", 'app:syncgui-title')

t = rep(t, """      const s = state.geo.status;
      if (s === 'denied' || s === 'unavailable' || s === 'timeout') {
        if (state.geoPicking) stopGeoPick(); else startGeoPick();
      } else {""",
"""      const s = state.geo.status;
      // N47 round27：被拒且还没看过获取权限指引 ⇒ 首次点击先弹指引（讲清为什么没弹授权框 + 怎么开启）；看过之后再点 = 手动选点
      if (s === 'denied' && !geoGuideShown) { openGeoPermGuide(); return; }
      if (s === 'denied' || s === 'unavailable' || s === 'timeout') {
        if (state.geoPicking) stopGeoPick(); else { closeGeoPermGuide(); startGeoPick(); }
      } else {""", 'app:btn-guide-first')

t = rep(t, """  geoGuideShown = true;
  const kind = geoOriginKind();""",
"""  geoGuideShown = true;
  try { syncGeoUI(); } catch (_) {}   // N47 round27：看过指引后按钮切回「手动选点」
  const kind = geoOriginKind();""", 'app:guide-sync-ui')

save(p, t, crlf, bom)
print('saved shared/app.js')

# ============================ reports/n47_probe.mjs ============================
p, t, crlf, bom = load('reports/n47_probe.mjs')

t = rep(t, """    chk('B1', st.status === 'denied' && mk.shown === false && mk.btnText === '手动选点' && mk.toastShown === true && /拒绝/.test(mk.toastText) && t.calls === 1 && /手动选点/.test(mk.btnTitle),""",
"""    chk('B1', st.status === 'denied' && mk.shown === false && mk.btnText === '定位' && mk.toastShown === true && /拒绝/.test(mk.toastText) && t.calls === 1 && /定位权限被拒绝/.test(mk.btnTitle),""", 'probe:B1')

t = rep(t, """  await B.click('#geoBtn');
  await frameWait(B, 4);
  {
    const p = await B.evaluate(() => ({ picking: window.__app.geo.state().picking, cls: document.body.classList.contains('geo-picking'),
      cur: getComputedStyle(document.getElementById('gl')).cursor, toast: (document.getElementById('geoToast') || {}).textContent || '',
      on: document.getElementById('geoToast').classList.contains('on') }));
    chk('B2', p.picking === true && p.cls === true && p.cur === 'crosshair' && p.on === true && /点击地图选择当前位置/.test(p.toast) && /Esc/.test(p.toast),
      `picking=${p.picking} bodyCls=${p.cls} cursor=${p.cur} toast=${p.toast}`);
  }""",
"""  await B.click('#geoBtn');
  await B.waitForFunction(() => { const d = document.getElementById('geoPermDlg'); return !!d && d.style.display === 'flex'; }, { timeout: 10000, polling: 100 }).catch(() => {});
  await frameWait(B, 3);
  {
    const p = await B.evaluate(() => ({ picking: window.__app.geo.state().picking, open: document.getElementById('geoPermDlg').style.display === 'flex',
      btn: (document.getElementById('geoBtn') || {}).textContent || '', toast: (document.getElementById('geoToast') || {}).textContent || '' }));
    chk('B2', p.picking === false && p.open === true && p.btn === '手动选点' && /拒绝/.test(p.toast),
      `picking=${p.picking} open=${p.open} btn=${p.btn} toast=${p.toast}`);
  }
  await B.click('#geoPermPick');
  await frameWait(B, 4);
  {
    const p = await B.evaluate(() => ({ picking: window.__app.geo.state().picking, cls: document.body.classList.contains('geo-picking'),
      cur: getComputedStyle(document.getElementById('gl')).cursor, toast: (document.getElementById('geoToast') || {}).textContent || '',
      on: document.getElementById('geoToast').classList.contains('on') }));
    chk('B2b', p.picking === true && p.cls === true && p.cur === 'crosshair' && p.on === true && /点击地图选择当前位置/.test(p.toast) && /Esc/.test(p.toast),
      `picking=${p.picking} bodyCls=${p.cls} cursor=${p.cur} toast=${p.toast}`);
  }""", 'probe:B2-guide-first')

save(p, t, crlf, bom)
print('saved reports/n47_probe.mjs')
print('PATCH_ALL_OK')
