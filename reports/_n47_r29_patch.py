# -*- coding: utf-8 -*-
"""N47 round29：定位只标点、不改变视图。
1) shared/app.js     —— 定位成功不再调用 flyToGeo（不飞镜头、不缩放、不切区域）
2) reports/n47_probe.mjs —— A3a 改为「定位后相机完全不动」、A4 去掉「视口中心」条件、
                            A7 前置把相机瞬移到定位点附近（保证标记可点）、E4 拆成 E4a/E4b
行尾自适应：按原文件风格写回（app.js = CRLF，.mjs = LF）。
"""
import os
import sys

ROOT = r"F:\soft\00selfmade\Flux_3Dtripmap"


def patch(rel, pairs):
    p = os.path.join(ROOT, rel)
    with open(p, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8")
    crlf = "\r\n" in text
    norm = text.replace("\r\n", "\n")
    for i, (old, new) in enumerate(pairs):
        c = norm.count(old)
        if c != 1:
            print("ABORT %s pair#%d hit=%d (需恰好 1 次)" % (rel, i, c))
            print("---- old 片段 ----")
            print(old[:300])
            sys.exit(2)
        norm = norm.replace(old, new, 1)
    out = norm.replace("\n", "\r\n") if crlf else norm
    with open(p, "wb") as f:
        f.write(out.encode("utf-8"))
    print("OK %-28s bytes=%d crlf=%s" % (rel, len(out.encode("utf-8")), crlf))


APP = os.path.join("shared", "app.js")
PROBE = os.path.join("reports", "n47_probe.mjs")

# ---------------- shared/app.js ----------------
app_pairs = [
    (
        """      geoSetToast('已定位当前位置（' + (netPhase ? '网络定位 · ' : '') + '仅本机显示' + accTxt + '）');
      flyToGeo();
""",
        """      // N47 round29：定位只标点、不动视图 —— 不飞镜头、不缩放、不切区域/省/市视图。
      // 聚焦改由用户点击「当前位置」标记触发（flyToGeo），或用户自行拖动/缩放地图。
      geoSetToast('已定位当前位置（' + (netPhase ? '网络定位 · ' : '') + '仅本机显示' + accTxt + '）· 视图未改变');
""",
    ),
]
patch(APP, app_pairs)

# ---------------- reports/n47_probe.mjs ----------------
probe_pairs = [
    # 头部判据说明
    (
        "//       A3 镜头飞到该点（cam/cur 收敛 < 1e-3 度）、不切省/市视图、pitch/bearing/topLock 不变、dist = geo.flyDist()\n",
        "//       A3 定位不改变视图：cam/cur 的 lon/lat/dist/pitch/bearing 全不动、无镜头补间；不切省/市视图、overview 不变\n",
    ),
    (
        "//       A4 标记屏幕位置与 projectGeo 换算一致（< 2.5 px）、位于视口中心附近、opacity=1\n",
        "//       A4 标记屏幕位置与 projectGeo 换算一致（< 2.5 px）、可见且未越界、opacity=1\n",
    ),
    # A3a：定位后相机必须原地不动
    (
        """  chk('A3a', Math.abs(after.tlon - LON) < 1e-6 && Math.abs(after.tlat - LAT) < 1e-6 && Math.abs(after.clon - LON) < 1e-3 && Math.abs(after.clat - LAT) < 1e-3 &&
    Math.abs(after.dist - after.flyDist) < 1e-6 && Math.abs(after.cdist - after.flyDist) < 1e-2,
    `cam=${after.tlon},${after.tlat} cur=${after.clon?.toFixed(5)},${after.clat?.toFixed(5)} dist=${after.dist} cdist=${after.cdist?.toFixed(3)} flyDist=${after.flyDist} tweeningAfterClick=${tweeningRightAfter}`);
""",
        """  // N47 round29：定位成功不得改变视图 —— 相机 lon/lat/dist 完全不动，也不挂镜头补间
  chk('A3a', Math.abs(after.tlon - before.lon) < 1e-9 && Math.abs(after.tlat - before.lat) < 1e-9 &&
    Math.abs(after.clon - before.lon) < 1e-6 && Math.abs(after.clat - before.lat) < 1e-6 &&
    Math.abs(after.dist - before.dist) < 1e-6 && Math.abs(after.cdist - before.dist) < 1e-3 &&
    tweeningRightAfter === false,
    `cam ${before.lon},${before.lat}@${before.dist} -> ${after.tlon},${after.tlat}@${after.dist} cur=${after.clon?.toFixed(5)},${after.clat?.toFixed(5)} cdist=${after.cdist?.toFixed(3)} tweeningAfterClick=${tweeningRightAfter} flyDist=${after.flyDist}`);
""",
    ),
    # A4：去掉「视口中心附近」（定位不再飞到点位，标记不会在屏幕中心）
    (
        """    chk('A4', mk.shown === true && mk.out === false && mk.opacity === '1' && dx < 2.5 && dy < 2.5 && cx < 140 && cy < 140 && /当前位置/.test(mk.labelText),
""",
        """    chk('A4', mk.shown === true && mk.out === false && mk.opacity === '1' && dx < 2.5 && dy < 2.5 && /当前位置/.test(mk.labelText),
""",
    ),
    # A7 前置：定位已不飞镜头 ⇒ 先把相机瞬移到定位点附近，保证标记可点
    (
        """  /* A7 点标记再飞（镜头往西移：标记向右下移到视口空白区，避开左下图层栏 #legend 的遮挡） */
""",
        """  /* A7 前置：定位已不再飞镜头 ⇒ 先把相机瞬移到定位点附近，保证标记落在视口内且可点 */
  const flyD = await A.evaluate(() => window.__app.geo.flyDist());
  await A.evaluate(([lo, la, d]) => { const a = window.__app;
    a.state.cam.lon = lo; a.state.cam.lat = la; a.state.cam.dist = d;
    a.state.cur.lon = lo; a.state.cur.lat = la; a.state.cur.dist = d; }, [LON, LAT, flyD]);
  await frameWait(A, 6);
  /* A7 点标记再飞（镜头往西移：标记向右下移到视口空白区，避开左下图层栏 #legend 的遮挡） */
""",
    ),
    # E4：定位不再飞行 ⇒ 拆成 E4a（定位不动相机）与 E4b（显式 fly 在 reducedMotion 下瞬移）
    (
        """  /* E4 reducedMotion：飞行瞬移 */
  await A.evaluate(() => { const a = window.__app.state; a.cam.lon = 100; a.cam.lat = 30; a.cam.dist = 800; a.cur.lon = 100; a.cur.lat = 30; a.cur.dist = 800; });
  await frameWait(A, 6);
  await A.emulateMedia({ reducedMotion: 'reduce' });
  await sleep(80);
  const tA = Date.now();
  await A.evaluate(() => window.__app.geo.locate());
  await waitStatus(A, 'ok');
  const tw0 = await A.evaluate(() => window.__app.camTweening());
  await A.waitForFunction('window.__app.camTweening() === false', { timeout: 8000, polling: 100 }).catch(() => {});
  const tw1 = await A.evaluate(() => window.__app.camTweening());
  const dtMs = Date.now() - tA;
  const endRm = await A.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat, dist: window.__app.state.cur.dist }));
  const flyRm = await A.evaluate(() => window.__app.geo.flyDist());
  chk('E4', tw1 === false && dtMs < 4000 && Math.abs(endRm.lon - 116.397128) < 1e-3 && Math.abs(endRm.lat - 39.908729) < 1e-3 && Math.abs(endRm.dist - flyRm) < 1e-2,
    `tweenRightAfterOk=${tw0} tweenEnd=${tw1} elapsed=${dtMs}ms cur=${endRm.lon?.toFixed(5)},${endRm.lat?.toFixed(5)} dist=${endRm.dist} fly=${flyRm}`);
""",
        """  /* E4 reducedMotion：定位不动视图；显式 fly（或点标记）才飞行，且 reducedMotion 下瞬移 */
  await A.evaluate(() => { const a = window.__app.state; a.cam.lon = 100; a.cam.lat = 30; a.cam.dist = 800; a.cur.lon = 100; a.cur.lat = 30; a.cur.dist = 800; });
  await frameWait(A, 6);
  await A.emulateMedia({ reducedMotion: 'reduce' });
  await sleep(80);
  const tA = Date.now();
  await A.evaluate(() => window.__app.geo.locate());
  await waitStatus(A, 'ok');
  const keepRm = await A.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat, dist: window.__app.state.cur.dist }));
  chk('E4a', Math.abs(keepRm.lon - 100) < 1e-3 && Math.abs(keepRm.lat - 30) < 1e-3 && Math.abs(keepRm.dist - 800) < 1e-3,
    `locate kept camera=${keepRm.lon?.toFixed(5)},${keepRm.lat?.toFixed(5)}@${keepRm.dist?.toFixed(1)}`);
  await A.evaluate(() => window.__app.geo.fly());
  const tw0 = await A.evaluate(() => window.__app.camTweening());
  await A.waitForFunction('window.__app.camTweening() === false', { timeout: 8000, polling: 100 }).catch(() => {});
  const tw1 = await A.evaluate(() => window.__app.camTweening());
  const dtMs = Date.now() - tA;
  const endRm = await A.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat, dist: window.__app.state.cur.dist }));
  const flyRm = await A.evaluate(() => window.__app.geo.flyDist());
  chk('E4b', tw1 === false && dtMs < 4000 && Math.abs(endRm.lon - 116.397128) < 1e-3 && Math.abs(endRm.lat - 39.908729) < 1e-3 && Math.abs(endRm.dist - flyRm) < 1e-2,
    `tweenRightAfterFly=${tw0} tweenEnd=${tw1} elapsed=${dtMs}ms cur=${endRm.lon?.toFixed(5)},${endRm.lat?.toFixed(5)} dist=${endRm.dist} fly=${flyRm}`);
""",
    ),
]
patch(PROBE, probe_pairs)
print("PATCH DONE")
