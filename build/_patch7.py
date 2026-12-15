# -*- coding: utf-8 -*-
"""2026-12-15 verify_iso.mjs 补丁（_patch6.py 的续：探针文件已改，这里只改 verify_iso.mjs）。

改动：给「ctrl+左键拖拽转朝向」加诊断 —— 记录画布实际收到的 pointerdown 的
ctrlKey / button，用来区分「浏览器没把 Ctrl 修饰键送进事件」与「应用分支没走到」。
判据阈值不变。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "build", "verify_iso.mjs")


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


t, bom, crlf = read_text(P)

t = sub(t,
        "  const btn = kind === 'right' ? 'right' : 'left';\n"
        "  if (kind === 'ctrl') await page.keyboard.down('Control');\n",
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
        "  if (kind === 'ctrl') await page.keyboard.down('Control');\n",
        1, "drag-diagnose")

t = sub(t,
        "    `dBearing=${dCtrl.dBearing.toFixed(4)} dLon=${dCtrl.dLon.toFixed(4)}`);\n",
        "    `dBearing=${dCtrl.dBearing.toFixed(4)} dLon=${dCtrl.dLon.toFixed(4)} dLat=${dCtrl.dLat.toFixed(4)} pd=${JSON.stringify(dCtrl.pd)}`);\n",
        1, "ctrl-detail")

write_text(P, t, bom, crlf)
print("patched verify_iso.mjs (ctrl 拖拽加 pointerdown 诊断)")
