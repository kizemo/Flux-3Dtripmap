# -*- coding: utf-8 -*-
"""N36 补充补丁：手绘视图铁路（SKETCH_ROAD_STYLE）的配色 + 斑马纹开关。

用行级正则定位 SKETCH_ROAD_STYLE 块内的 rail / hsr 两行（不再依赖整段精确匹配），
保留原换行风格（app.js = LF）。已打过则跳过（幂等）。
"""
import re
import sys

P = 'shared/app.js'
raw = open(P, 'rb').read()
crlf = b'\r\n' in raw
text = raw.decode('utf-8').replace('\r\n', '\n')

m = re.search(r"const SKETCH_ROAD_STYLE = \{", text)
if not m:
    print('FAIL: SKETCH_ROAD_STYLE not found')
    sys.exit(1)
end = text.find('\n};', m.start())
if end < 0:
    print('FAIL: SKETCH_ROAD_STYLE block end not found')
    sys.exit(1)
block = text[m.start():end]

if 'stripe: true' in block:
    print('SKIP: SKETCH rail/hsr already stripe')
    sys.exit(0)

NEW_RAIL = (
    "  // N36：手绘铁路 —— 保留斑马纹，但配色换成羊皮纸 + 墨线的暖褐 / 砖红（不再用品红等与手绘不协调的颜色）；\n"
    "  //   条纹相位再叠一层手绘抖动 ⇒ 黑白块边界微微起伏，像手画的。\n"
    "  rail:      { color: '#5c3c1b', color2: '#f0e2c2', w: 1.9, stripe: true },"
)
NEW_HSR = "  hsr:       { color: '#8c3327', color2: '#f6e0c6', w: 2.3, stripe: true },"


def repl_line(block, key, new_line):
    pat = re.compile(r'(?m)^  ' + key + r':.*$')
    hits = pat.findall(block)
    if len(hits) != 1:
        print('FAIL: %s line hits=%d' % (key, len(hits)))
        sys.exit(1)
    return pat.sub(lambda mo: new_line, block, count=1)


block2 = repl_line(block, 'rail', NEW_RAIL)
block2 = repl_line(block2, 'hsr', NEW_HSR)
text2 = text[:m.start()] + block2 + text[end:]
out = text2.replace('\n', '\r\n') if crlf else text2
open(P, 'wb').write(out.encode('utf-8'))
print('OK shared/app.js sketch rail/hsr stripe')
