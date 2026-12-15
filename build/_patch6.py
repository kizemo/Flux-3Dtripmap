# -*- coding: utf-8 -*-
"""2026-12-15 收口补丁（两处）：

1) build/_probe_mask_south.mjs —— A1 / A3 判据口径修正。
   需求3 让「圈外海域」按「到 5 小时范围边界的距离」淡出（浅蓝溶进遮罩深蓝），
   因此圈外**海域**片元不再 alpha=0 —— 这是设计意图，不是遮罩泄漏。
   与 verify_iso 的「圈外透明」判据保持一致口径：只约束**陆地**样本，
   海域样本照常取数并写进 info（可审计、可追溯）。

2) build/verify_iso.mjs —— 给「ctrl+左键拖拽转朝向」加诊断：
   记录画布实际收到的 pointerdown 的 ctrlKey / button，
   以区分「浏览器没把 Ctrl 修饰键送进事件」与「应用分支没走到」。
   判据阈值不变。

用法：python build/_patch6.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_text(p):
    with open(p, "rb") as f:
        b = f.read()
    bom = b.startswith(b"\xef\xbb\xbf")
    if bom:
        b = b[3:]
    crlf = b"\r\n" in b
    return b.decode("utf-8").replace("\r\n", "\n"), bom, crlf


def write_text(p, t, bom, crlf):
    if crlf:
        t = t.replace("\n", "\r\n")
    b = t.encode("utf-8")
    if bom:
        b = b"\xef\xbb\xbf" + b
    with open(p, "wb") as f:
        f.write(b)


def sub(t, old, new, n, tag):
    c = t.count(old)
    if c != n:
        sys.exit("MISS %s: expect %d got %d" % (tag, n, c))
    return t.replace(old, new)


# ---------------- 1) _probe_mask_south.mjs ----------------
P1 = os.path.join(ROOT, "build", "_probe_mask_south.mjs")
t, bom, crlf = read_text(P1)

t = sub(t,
        "const S = await page.evaluate(() => {\n"
        "  const A = window.__app, E = window.__ELEV;\n"
        "  const lon0 = E.lon_left, lon1 = E.lon_right, latB = E.lat_bot, latT = E.lat_top;\n"
        "  const W = window.innerWidth, H = window.innerHeight;\n",
        "const S = await page.evaluate(async () => {\n"
        "  const A = window.__app, E = window.__ELEV;\n"
        "  const lon0 = E.lon_left, lon1 = E.lon_right, latB = E.lat_bot, latT = E.lat_top;\n"
        "  const W = window.innerWidth, H = window.innerHeight;\n"
        "  // 2026-12-15（判据口径修正）：需求3 让「圈外海域」按「到 5 小时范围边界的距离」淡出\n"
        "  // （浅蓝溶进遮罩深蓝），于是圈外**海域**片元不再 alpha=0 —— 这是设计意图，不是遮罩泄漏。\n"
        "  // 与 verify_iso 的「圈外透明」判据同口径：A1 / A3 只约束**陆地**样本；\n"
        "  // 海域样本照常取数并写进 info（可审计、可追溯）。\n"
        "  const atlasImg = await new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = window.__ATLAS; });\n"
        "  const AW = 1024, AH = 1024;\n"
        "  const ac = document.createElement('canvas'); ac.width = AW; ac.height = AH;\n"
        "  const ag = ac.getContext('2d', { willReadFrequently: true });\n"
        "  ag.drawImage(atlasImg, 0, 0, AW, AH);\n"
        "  const ad = ag.getImageData(0, 0, AW, AH).data;\n"
        "  const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));\n"
        "  const U0 = (lon0 + 180) / 360, U1 = (lon1 + 180) / 360;\n"
        "  const V0 = 0.5 - mercY(latT) / (2 * Math.PI), V1 = 0.5 - mercY(latB) / (2 * Math.PI);\n"
        "  const isSea = (lon, lat) => {\n"
        "    const u = ((lon + 180) / 360 - U0) / (U1 - U0);\n"
        "    const v = (0.5 - mercY(lat) / (2 * Math.PI) - V0) / (V1 - V0);\n"
        "    const ix = Math.round(u * AW), iy = Math.round(v * AH);\n"
        "    if (ix < 0 || iy < 0 || ix >= AW || iy >= AH) return false;\n"
        "    const i = (iy * AW + ix) * 4, r = ad[i], g2 = ad[i + 1], b = ad[i + 2];\n"
        "    return b > r + 8 && b > g2 + 2 && b > 90;\n"
        "  };\n",
        1, "atlas-sea-detect")

t = sub(t,
        "    return { lon, lat, mask: +m.toFixed(3), x: Math.round(s.x), y: Math.round(s.y), vis: s.vis,\n"
        "             inView: s.x >= 2 && s.y >= 2 && s.x <= W - 2 && s.y <= H - 2,\n"
        "             uiFree: free(s.x, s.y), gl: px(s.x, s.y) };\n",
        "    return { lon, lat, mask: +m.toFixed(3), x: Math.round(s.x), y: Math.round(s.y), vis: s.vis,\n"
        "             inView: s.x >= 2 && s.y >= 2 && s.x <= W - 2 && s.y <= H - 2,\n"
        "             sea: isSea(lon, lat),\n"
        "             uiFree: free(s.x, s.y), gl: px(s.x, s.y) };\n",
        1, "sample-sea")

t = sub(t,
        "    return { lon: p.lon, lat: p.lat, x: p.x, y: p.y, mask: p.mask, comp: c, bg: b,\n",
        "    return { lon: p.lon, lat: p.lat, x: p.x, y: p.y, mask: p.mask, sea: !!p.sea, comp: c, bg: b,\n",
        1, "comp-sea")

t = sub(t,
        "}, cand.map(p => ({ lon: p.lon, lat: p.lat, x: p.x, y: p.y, mask: p.mask })));\n",
        "}, cand.map(p => ({ lon: p.lon, lat: p.lat, x: p.x, y: p.y, mask: p.mask, sea: p.sea })));\n",
        1, "cand-sea")

t = sub(t,
        "const maskedInView = S.masked.filter(p => p.inView);\n"
        "add('A1 范围外片元 alpha=0（透出画布背景）',\n"
        "  maskedInView.length > 0 && maskedInView.every(p => p.mask > 0.5 && p.gl[3] === 0),\n"
        "  maskedInView.map(p => `${p.lon},${p.lat} mask=${p.mask} rgba=${p.gl.join('/')}`).join(' | '));\n",
        "const maskedInView = S.masked.filter(p => p.inView);\n"
        "const maskedLand = maskedInView.filter(p => !p.sea);\n"
        "const maskedSea = maskedInView.filter(p => p.sea);\n"
        "add('A1 范围外陆地片元 alpha=0（透出画布背景）；海域按需求3 有意淡出，豁免',\n"
        "  maskedLand.length > 0 && maskedLand.every(p => p.mask > 0.5 && p.gl[3] === 0),\n"
        "  maskedLand.map(p => `${p.lon},${p.lat} mask=${p.mask} rgba=${p.gl.join('/')}`).join(' | ') +\n"
        "  ' || 海域(豁免): ' + (maskedSea.map(p => `${p.lon},${p.lat} rgba=${p.gl.join('/')}`).join(' | ') || '无'));\n",
        1, "A1-land-only")

t = sub(t,
        "const maskedComp = compPts.filter(p => p.mask > 0.5);\n"
        "add('A3 遮罩区合成颜色 = 画布背景渐变（逐像素差 ≤ 3，仅取不被 UI 覆盖处）',\n"
        "  maskedComp.length > 0 && maskedComp.every(p => p.diff <= 3),\n"
        "  maskedComp.map(p => `${p.lon},${p.lat}@${p.x},${p.y} comp=${p.comp.join('/')} bg=${p.bg.join('/')} diff=${p.diff}`).join(' | '));\n",
        "const maskedComp = compPts.filter(p => p.mask > 0.5);\n"
        "const maskedCompLand = maskedComp.filter(p => !p.sea);\n"
        "const maskedCompSea = maskedComp.filter(p => p.sea);\n"
        "add('A3 遮罩区陆地合成颜色 = 画布背景渐变（逐像素差 ≤ 3，仅取不被 UI 覆盖处）；海域豁免',\n"
        "  maskedCompLand.length > 0 && maskedCompLand.every(p => p.diff <= 3),\n"
        "  maskedCompLand.map(p => `${p.lon},${p.lat}@${p.x},${p.y} comp=${p.comp.join('/')} bg=${p.bg.join('/')} diff=${p.diff}`).join(' | ') +\n"
        "  ' || 海域(豁免): ' + (maskedCompSea.map(p => `${p.lon},${p.lat}@${p.x},${p.y} diff=${p.diff}`).join(' | ') || '无'));\n",
        1, "A3-land-only")

write_text(P1, t, bom, crlf)
print("patched _probe_mask_south.mjs (A1/A3 改为只约束陆地样本)")

# ---------------- 2) verify_iso.mjs ----------------
P2 = os.path.join(ROOT, "build", "verify_iso.mjs")
t, bom, crlf = read_text(P2)

t = sub(t,
        "  const btn = kind === 'right' ? 'right' : 'left';\n"
        "  if (kind === 'ctrl') await page.keyboard.down('Control');\n"
        "  await page.mouse.move(cx, cy);\n"
        "  await page.mouse.down({ button: btn });\n"
        "  await page.mouse.move(cx + 140, cy + 70, { steps: 8 });\n"
        "  await page.mouse.up({ button: btn });\n"
        "  if (kind === 'ctrl') await page.keyboard.up('Control');\n"
        "  const after = await snap();\n"
        "  return { dLon: after.lon - before.lon, dLat: after.lat - before.lat, dBearing: after.bearing - before.bearing };\n",
        "  const btn = kind === 'right' ? 'right' : 'left';\n"
        "  // 2026-12-15：诊断 —— 记录画布实际收到的 pointerdown 修饰键 / 按键，\n"
        "  // 用来区分「浏览器没把 Ctrl 修饰键送进事件」与「应用分支没走到」。判据阈值不变。\n"
        "  await page.evaluate(() => {\n"
        "    window.__pd = [];\n"
        "    const c = document.getElementById('gl');\n"
        "    if (!window.__pdHooked) {\n"
        "      window.__pdHooked = true;\n"
        "      c.addEventListener('pointerdown', e => window.__pd.push({ ctrl: e.ctrlKey, button: e.button, type: e.pointerType }), true);\n"
        "    }\n"
        "  });\n"
        "  if (kind === 'ctrl') await page.keyboard.down('Control');\n"
        "  await page.mouse.move(cx, cy);\n"
        "  await page.mouse.down({ button: btn });\n"
        "  await page.mouse.move(cx + 140, cy + 70, { steps: 8 });\n"
        "  await page.mouse.up({ button: btn });\n"
        "  if (kind === 'ctrl') await page.keyboard.up('Control');\n"
        "  const after = await snap();\n"
        "  const pd = await page.evaluate(() => window.__pd);\n"
        "  return { dLon: after.lon - before.lon, dLat: after.lat - before.lat, dBearing: after.bearing - before.bearing, pd };\n",
        1, "drag-diagnose")

t = sub(t,
        "add('ctrl+left-drag rotates heading', Math.abs(dCtrl.dBearing) > 0.05 && Math.abs(dCtrl.dLon) < 1e-6,\n"
        "  `dBearing=${dCtrl.dBearing.toFixed(4)} dLon=${dCtrl.dLon.toFixed(4)}`);\n",
        "add('ctrl+left-drag rotates heading', Math.abs(dCtrl.dBearing) > 0.05 && Math.abs(dCtrl.dLon) < 1e-6,\n"
        "  `dBearing=${dCtrl.dBearing.toFixed(4)} dLon=${dCtrl.dLon.toFixed(4)} dLat=${dCtrl.dLat.toFixed(4)} pd=${JSON.stringify(dCtrl.pd)}`);\n",
        1, "ctrl-detail")

write_text(P2, t, bom, crlf)
print("patched verify_iso.mjs (ctrl 拖拽加 pointerdown 诊断)")
