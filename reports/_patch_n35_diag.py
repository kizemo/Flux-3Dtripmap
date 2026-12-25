# -*- coding: utf-8 -*-
# N35 临时诊断埋点（add / remove 两种模式）
#   目的：钉死「图标标签降级成 icononly」的真实原因 —— 每个候选方位（iconR / iconL）
#         的候选盒到底被哪些盒子挡住（应用口径 clashOf：LBL_GAP=2 膨胀）。
#   用法：py -3 -X utf8 reports/_patch_n35_diag.py add | remove
#   纪律：remove 用「上下文紧跟」识别插入块（不依赖行号、不依赖标记）⇒ 完全还原。
import io, re, sys

P = r'F:\soft\00selfmade\Flux_3Dtripmap\shared\app.js'
MODE = sys.argv[1] if len(sys.argv) > 1 else 'add'

with io.open(P, 'r', encoding='utf-8', newline='') as f:
    src = f.read()

lines = src.split('\n')

if MODE == 'remove':
    out = []
    i = 0
    removed = 0
    while i < len(lines):
        ln = lines[i]
        st = ln.strip()
        # (a) 紧跟 const boxesI = []; 之后的 boxesIMeta 声明 + __N35LOG 初始化
        if (st == 'const boxesI = [];' and i + 2 < len(lines)
                and 'const boxesIMeta = isoBoxes.map' in lines[i + 1]
                and 'window.__N35LOG = [];' in lines[i + 2]):
            out.append(ln)
            i += 3
            removed += 2
            continue
        # (b) 紧跟 boxes.push(p.lbox); boxesI.push(p.lbox); 之后的 boxesIMeta.push
        if (st == 'boxes.push(p.lbox); boxesI.push(p.lbox);' and i + 1 < len(lines)
                and 'boxesIMeta.push(' in lines[i + 1]):
            out.append(ln)
            i += 2
            removed += 1
            continue
        # (c) 紧跟 const b = ['icon' + (flip ? 'L' : 'R'), 之后的诊断块（到 clashOf 判定行为止）
        if st.startswith("const b = ['icon' + (flip ? 'L' : 'R')"):
            out.append(ln)
            j = i + 1
            hop = 0
            while (j < len(lines) and 'if (!clashOf(b, boxesI)) hit = b;' not in lines[j] and hop < 20):
                removed += 1
                j += 1
                hop += 1
            i = j
            continue
        out.append(ln)
        i += 1
    if removed == 0:
        print('N35DIAG_REMOVE_NOOP')
        sys.exit(0)
    with io.open(P, 'w', encoding='utf-8', newline='') as f:
        f.write('\n'.join(out))
    print('N35DIAG_REMOVED lines=%d -> %d' % (len(lines), len(out)))
    sys.exit(0)

MARK = '/*N35DIAG*/'
out = []
n_meta = n_push = n_box = 0
for ln in lines:
    out.append(ln)
    eol = '\r' if ln.endswith('\r') else ''
    st = ln.strip()

    if st == 'const boxesI = isoBoxes.slice();':
        out.append('  const boxesIMeta = isoBoxes.map(() => ({ t: \'iso\' })); ' + MARK + eol)
        out.append('  window.__N35LOG = []; ' + MARK + eol)
        n_meta += 1
        continue

    if st == 'boxes.push(p.lbox); boxesI.push(p.lbox);':
        out.append('    boxesIMeta.push({ t: (p.label.querySelector(\'.nm\') || {}).textContent || (\'p\' + p.spot.id), b: p.lbox }); ' + MARK + eol)
        n_push += 1
        continue

    if st.startswith("const b = ['icon' + (flip ? 'L' : 'R')"):
        out.append('        { ' + MARK + eol)
        out.append('          const bl = [];' + eol)
        out.append('          for (let k = 0; k < boxesI.length; k++) {' + eol)
        out.append('            const o = boxesI[k];' + eol)
        out.append('            if (b[3] + LBL_GAP > o[0] && b[1] - LBL_GAP < o[2] && b[4] + LBL_GAP > o[1] && b[2] - LBL_GAP < o[3]) bl.push(boxesIMeta[k] || { t: \'#\' + k });' + eol)
        out.append('          }' + eol)
        out.append('          (window.__N35LOG = window.__N35LOG || []).push({ vi: vi, flip: flip, spot: (p.spot.name || \'\') + \'#\' + p.spot.id, box: [b[1], b[2], b[3], b[4]], blocked: bl, nBoxes: boxesI.length });' + eol)
        out.append('        }' + eol)
        n_box += 1
        continue

with io.open(P, 'w', encoding='utf-8', newline='') as f:
    f.write('\n'.join(out))

print('N35DIAG_ADDED meta=%d push=%d box=%d' % (n_meta, n_push, n_box))
if n_meta != 1 or n_box != 1 or n_push < 1:
    print('N35DIAG_WARN anchor count unexpected')
    sys.exit(1)
