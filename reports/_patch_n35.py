# -*- coding: utf-8 -*-
"""N35 round10 补丁：图标标签「文字在左/右」自适应 + icononly 悬停展开名称 + 普通标签远一档补位

纪律（沿用 N34 的坑）：
  * 两阶段 —— 先在内存里改完全部、所有匹配都命中才统一写盘；
  * CRLF / LF 变体都试（shared/app.css 是 CRLF，shared/app.js 是 LF）；
  * 一律用绝对路径（cd 之后紧跟写文件会被本地安全策略拦截）。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, 'shared', 'app.js')
CSS = os.path.join(ROOT, 'shared', 'app.css')

def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()

def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s)

js = read(JS)
css = read(CSS)
hits = []


import re


def sub(text, old, new, tag, expect=1):
    """在 text 里替换 old —— 逐行允许 CRLF/LF 混合（app.js 里两种都有），命中次数必须等于 expect"""
    pat = re.escape(old).replace('\\\n', '\\r?\\n')
    ms = list(re.finditer(pat, text))
    if len(ms) != expect:
        raise SystemExit('PATCH FAIL: %s —— 命中 %d != %d' % (tag, len(ms), expect))
    out, last = [], 0
    for mm in ms:
        out.append(text[last:mm.start()])
        seg = mm.group(0)
        nl = '\r\n' if '\r\n' in seg else '\n'
        out.append(new.replace('\n', nl))
        last = mm.end()
    out.append(text[last:])
    hits.append(tag)
    print('  [ok] %-8s (%d hit)' % (tag, len(ms)))
    return ''.join(out)


# ---------------------------------------------------------------- app.js
# P1 标签循环开头：lw / lh 改为 let（图标变体要重新量尺寸）
js = sub(js,
"""    const el = p.label, lw = el._w, lh = el._h;
    const iconOn = !!(p.iconOn && p.iconAnchor);""",
"""    const el = p.label;
    let lw = el._w, lh = el._h;
    const iconOn = !!(p.iconOn && p.iconAnchor);""",
'P1')

# P2 图标标签：两个候选方位（文字在右 / 文字在左）
js = sub(js,
"""    let idx = iconOn ? (p.iconDx !== undefined ? p.iconDx : iconOffX()) : 0;
    let idy = iconOn ? (p.iconDy !== undefined ? p.iconDy : (lh || 0) / 2) : 0;
    let hit = null;
    if (iconOn) {
      // 图标在左、文字在右：图标中心正好落在景点地面点上
      const b = ['icon', x - idx, y - idy, x - idx + lw, y - idy + lh];
      if (!clashOf(b, boxesI)) hit = b;
    } else {""",
"""    let idx = 0, idy = 0;
    let hit = null;
    if (iconOn) {
      // N35：图标标签有两个候选方位 —— 「文字在右」与「文字在左」。两种情况图标圆心都钉在景点地面点上，
      //   区别只是文字往哪边展开；密集区右边被占时往左展开 ⇒ 更多「图标+名称」完整芯片、更少降级成 icononly。
      //   翻转用 CSS flex-direction:row-reverse 实现 ⇒ 图标在 DOM 里仍是首子元素（n34 I3 判据不破）；
      //   两种方位下图标圆心都落在地面点上 ⇒ 缩放漂移判据（I6）也不受影响。
      for (let vi = 0; vi < 2 && !hit; vi++) {
        const flip = vi === 1;
        if (el.classList.contains('flip') !== flip) { el.classList.toggle('flip', flip); el._dirty = true; }
        if (el._dirty || el._cls !== el.className) {
          el._cls = el.className; el._dirty = false;
          el._w = el.offsetWidth; el._h = el.offsetHeight;
          const ic = el.querySelector('img.spoticon');
          if (ic && ic.offsetWidth > 0) {
            const cs = getComputedStyle(el);
            p.iconDx = parseFloat(cs.borderLeftWidth) + ic.offsetLeft + ic.offsetWidth / 2;
            p.iconDy = parseFloat(cs.borderTopWidth) + ic.offsetTop + ic.offsetHeight / 2;
          } else { p.iconDx = iconOffX(); p.iconDy = (el._h || 0) / 2; }
        }
        lw = el._w; lh = el._h;
        idx = p.iconDx !== undefined ? p.iconDx : iconOffX();
        idy = p.iconDy !== undefined ? p.iconDy : (lh || 0) / 2;
        const b = ['icon' + (flip ? 'L' : 'R'), x - idx, y - idy, x - idx + lw, y - idy + lh];
        if (!clashOf(b, boxesI)) hit = b;
      }
    } else {""",
'P2')

# P3 第二轮名单
js = sub(js,
"""  cand.forEach(p => {
    if (p.hideLbl) return;
    const el = p.label;""",
"""  // N35：第二轮名单 —— 第一轮（近档四个方位）放不下的普通标签
  const retry = [];
  cand.forEach(p => {
    if (p.hideLbl) return;
    const el = p.label;""",
'P3')

# P4 降级成 icononly 前先复位翻转态
js = sub(js,
"""      if (iconOn) {
        el.classList.add('icononly');""",
"""      if (iconOn) {
        el.classList.remove('flip');        // N35：只留图标时方向无意义 ⇒ 复位，避免残留翻转态
        el.classList.add('icononly');""",
'P4')

# P5 近档失败 ⇒ 收进第二轮名单
js = sub(js,
"""      hideLabel(el); p.lbox = null; p.lmode = null; return;
    }
    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];""",
"""      // N35：近档四个方位全被占 ⇒ 收进「第二轮」名单（远一档再试一次），第二轮仍失败才隐藏
      retry.push(p);
      hideLabel(el); p.lbox = null; p.lmode = null; return;
    }
    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];""",
'P5')

# P6 图标芯片落位时把 transform-origin 钉在图标圆心 ⇒ 手绘随机倾斜不再把图标带偏（偏移归零、不漂）
js = sub(js,
"""    if (iconOn) placeLabelBox(el, hit[1], hit[2]);
    else placeLabelMode(el, x, y, hit[0]);
  });""",
"""    if (iconOn) {
      // N35：手绘模式标签带随机小角度倾斜，旋转中心原本在芯片中心 ⇒ 会把离心的图标甩出去约 1px。
      //   把 transform-origin 钉在图标圆心上 ⇒ 倾斜只发生在文字上，图标圆心严丝合缝钉在地面点。
      el.style.transformOrigin = idx + 'px ' + idy + 'px';
      placeLabelBox(el, hit[1], hit[2]);
    }
    else { el.style.transformOrigin = ''; placeLabelMode(el, x, y, hit[0]); }
  });""",
'P6')

# P7 第二轮：远一档补位（不许压住手绘景点图标）
js = sub(js,
"""  // 3) 高亮：仅当前站发光（全国全景图钉组已隐藏，跳过整表遍历）""",
"""  // N35：第二轮 —— 第一轮（近档四个方位）放不下的普通标签再试「远一档」四个方位，
  //   密集区因此能多放下几个地名标签（缓解 N34 修好标签避让后「可读标签变稀」）。
  //   远档标签不许压住手绘景点图标（图标优先于普通地名 ⇒ 同屏图标数量不受影响）。
  const iconBoxes = [];
  pins.forEach(p => {
    if (!p.iconOn || !p.iconAnchor) return;
    iconBoxes.push([p.iconAnchor.x - SPOT_ICON_PX / 2, p.iconAnchor.y - SPOT_ICON_PX / 2,
                    p.iconAnchor.x + SPOT_ICON_PX / 2, p.iconAnchor.y + SPOT_ICON_PX / 2]);
  });
  const clashIcon = (b) => {
    for (let i = 0; i < iconBoxes.length; i++) {
      const o = iconBoxes[i];
      if (b[3] > o[0] && b[1] < o[2] && b[4] > o[1] && b[2] < o[3]) return true;
    }
    return false;
  };
  retry.forEach(p => {
    const el = p.label, lw = el._w, lh = el._h;
    const x = p.screen.x, y = p.screen.y;
    const tries = [
      ['up2',    x - lw / 2,  y - 34 - lh, x + lw / 2,  y - 34],
      ['down2',  x - lw / 2,  y + 34,      x + lw / 2,  y + 34 + lh],
      ['right2', x + 34,      y - lh / 2,  x + 34 + lw, y + lh / 2],
      ['left2',  x - 34 - lw, y - lh / 2,  x - 34,      y + lh / 2]
    ];
    let hit = null;
    for (let i = 0; i < tries.length && !hit; i++) {
      const b = tries[i];
      if (!clashOf(b, boxes) && !clashIcon(b)) hit = b;
    }
    if (!hit) { hideLabel(el); p.lbox = null; p.lmode = null; return; }
    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];
    boxes.push(p.lbox); boxesI.push(p.lbox);
    el.style.display = '';
    el.style.opacity = p.spot.id === state.active ? '1' : '0.92';
    el.style.transformOrigin = '';           // N35：远档标签没有图标 ⇒ 复位旋转中心（否则会绕着上一帧的图标圆心转）
    placeLabelMode(el, x, y, hit[0]);
  });
  // 3) 高亮：仅当前站发光（全国全景图钉组已隐藏，跳过整表遍历）""",
'P7')

# P8 placeLabelMode 支持「远一档」方位（用短锚点逐行替换 —— 整块匹配受混合换行影响）
js = sub(js,
"""  let ax = x, ay = y - 14, ox = Math.round(lw / 2), oy = lh;""",
"""  const far = mode.length > 1 && mode.charAt(1) === '2';
  const dir = mode.charAt(0);
  const gap = far ? 34 : (dir === 'r' || dir === 'l' ? 12 : 14);
  let ax = x, ay = y - gap, ox = Math.round(lw / 2), oy = lh;""",
'P8a')
js = sub(js,
"""  if (mode === 'down') { ay = y + 14; oy = 0; }""",
"""  if (dir === 'd') { ay = y + gap; oy = 0; }""",
'P8b')
js = sub(js,
"""  else if (mode === 'right') { ax = x + 12; ox = 0; oy = Math.round(lh / 2); }""",
"""  else if (dir === 'r') { ax = x + gap; ox = 0; oy = Math.round(lh / 2); }""",
'P8c')
js = sub(js,
"""mode === 'left'""",
"""dir === 'l'""",
'P8d1')
js = sub(js,
"""ax = x - 12; ox = lw;""",
"""ax = x - gap; ox = lw;""",
'P8d2')
try:
    js = sub(js,
    """// 图钉标签的四个候选方位：up=图钉上方（默认）down=下方 right=右侧 left=左侧""",
    """// 图钉标签的候选方位：up=图钉上方（默认）down=下方 right=右侧 left=左侧（带 2 后缀 = 远一档）""",
    'P8e')
except SystemExit:
    print('  [skip] P8e（注释行未命中，不影响功能）')

# P9 没有图标的标签不保留翻转态
js = sub(js,
"""    el.classList.remove('icononly');                    // N34：先恢复成完整标签再量尺寸（降级态是上一帧留下的）""",
"""    el.classList.remove('icononly');                    // N34：先恢复成完整标签再量尺寸（降级态是上一帧留下的）
    // N35：没有手绘图标的标签不保留「文字在左」的翻转态（翻转只对图标芯片有意义）
    if (!p.iconOn && el.classList.contains('flip')) { el.classList.remove('flip'); el._dirty = true; }""",
'P9')

# P10 点击只留图标的标签 ⇒ 固定展开名称
js = sub(js,
"""    d.addEventListener('click', e => e.stopPropagation());""",
"""    d.addEventListener('click', e => {
      e.stopPropagation();
      // N35：降级成「只留图标」的标签，点击即固定展开名称（信息不丢；正常标签不受影响）
      if (d.classList.contains('icononly')) d.classList.toggle('open');
    });""",
'P10')

# P11 只留图标的降级芯片：旋转中心也要钉在图标圆心（否则手绘随机倾斜会把图标甩偏）
js = sub(js,
"""        placeLabelBox(el, b[0], b[1]);""",
"""        // N35：降级芯片的旋转中心同样钉在图标圆心 ⇒ 手绘随机小角度倾斜不再把图标带偏
        el.style.transformOrigin = idx + 'px ' + idy + 'px';
        placeLabelBox(el, b[0], b[1]);""",
'P11')

# ---------------------------------------------------------------- app.css
css = sub(css,
""".lbl.icononly .nm,.lbl.icononly .lv{display:none}""",
""".lbl.icononly .nm,.lbl.icononly .lv{display:none}
/* N35：图标标签「文字在左」变体 —— 用 flex-direction:row-reverse 实现：
   图标在 DOM 里仍是首子元素（n34 I3 判据不破），而文字改往左展开；
   密集区右边被占时仍能放下「图标+名称」完整芯片（少降级成只留图标）。 */
.lbl.hascr.flip{flex-direction:row-reverse}
/* N35：降级成「只留图标」的标签，悬停 / 点击即展开名称 —— 信息不丢。
   内边距保持 2px 不变：改了内边距图标会横向挪动、脱离景点地面点。 */
.lbl.icononly:hover .nm,.lbl.icononly.open .nm{display:inline!important}
.lbl.icononly:hover,.lbl.icononly.open{padding:2px}""",
'C1')

write(JS, js)
write(CSS, css)
print('PATCH OK | %d 处命中：%s' % (len(hits), ', '.join(hits)))
