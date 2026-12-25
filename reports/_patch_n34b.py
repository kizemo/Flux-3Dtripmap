# N34 补丁阶段二：图标锚点（应用实测偏移）+ 显示态清内联 display（让 .lbl.hascr 的 flex 生效）
import io, sys

P = r"F:\soft\00selfmade\Flux_3Dtripmap\shared\app.js"
src = io.open(P, "r", encoding="utf-8", newline="").read()

R = []

R.append((
"""    if (p.hideLbl) { hideLabel(el); return; }
    if (el.style.display === 'none') el.style.display = 'block';
""",
"""    if (p.hideLbl) { hideLabel(el); return; }
    // N34：显示态清掉内联 display，交给 CSS 决定布局 —— 内联 block 会压过 .lbl.hascr{display:flex}，
    //   图标与文字就会上下堆叠（芯片变高、图标圆心偏高 ⇒ 放大时看起来在漂）。
    el.style.display = '';
"""))

R.append((
"""    const el = p.label, lw = el._w, lh = el._h;
    const iconOn = !!(p.iconOn && p.iconAnchor);
    // N34：带图标的标签锚在「景点地面点」而不是图钉顶 ⇒ 图标不会随缩放上下漂移
    const x = iconOn ? p.iconAnchor.x : p.screen.x;
    const y = iconOn ? p.iconAnchor.y : p.screen.y;
    let hit = null;
    if (iconOn) {
      // 图标在左、文字在右：图标中心正好落在景点地面点上
      const off = iconOffX();
      const b = ['icon', x - off, y - lh / 2, x - off + lw, y + lh / 2];
      if (!clashOf(b, boxesI)) hit = b;
    } else {
""",
"""    const el = p.label, lw = el._w, lh = el._h;
    const iconOn = !!(p.iconOn && p.iconAnchor);
    // N34：带图标的标签锚在「景点地面点」而不是图钉顶 ⇒ 图标不会随缩放上下漂移
    const x = iconOn ? p.iconAnchor.x : p.screen.x;
    const y = iconOn ? p.iconAnchor.y : p.screen.y;
    // N34：用实测的「图标圆心在芯片内的偏移」把图标圆心钉在地面点上（而不是钉芯片中心）——
    //   芯片形态变化（完整 ↔ 只留图标）时偏移才不会跳。
    let idx = iconOn ? (p.iconDx !== undefined ? p.iconDx : iconOffX()) : 0;
    let idy = iconOn ? (p.iconDy !== undefined ? p.iconDy : (lh || 0) / 2) : 0;
    let hit = null;
    if (iconOn) {
      // 图标在左、文字在右：图标中心正好落在景点地面点上
      const b = ['icon', x - idx, y - idy, x - idx + lw, y - idy + lh];
      if (!clashOf(b, boxesI)) hit = b;
    } else {
"""))

R.append((
"""      if (iconOn) {
        el.classList.add('icononly');
        el._cls = el.className; el._dirty = false;
        el._w = el.offsetWidth; el._h = el.offsetHeight;
        const bw = el._w, bh = el._h;
        const b = [x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2];
        p.lbox = [b[0], b[1], b[2], b[3]]; p.lmode = 'icononly';
        boxes.push(p.lbox); boxesI.push(p.lbox);
        el.style.display = 'block';
""",
"""      if (iconOn) {
        el.classList.add('icononly');
        el._cls = el.className; el._dirty = false;
        el._w = el.offsetWidth; el._h = el.offsetHeight;
        const bw = el._w, bh = el._h;
        // 降级成「只留图标」后内边距变了 ⇒ 图标偏移重新量一次，圆心仍钉在地面点上
        const ic2 = el.querySelector('img.spoticon');
        if (ic2 && ic2.offsetWidth > 0) {
          const cs2 = getComputedStyle(el);
          idx = parseFloat(cs2.borderLeftWidth) + ic2.offsetLeft + ic2.offsetWidth / 2;
          idy = parseFloat(cs2.borderTopWidth) + ic2.offsetTop + ic2.offsetHeight / 2;
        }
        const b = [x - idx, y - idy, x - idx + bw, y - idy + bh];
        p.lbox = [b[0], b[1], b[2], b[3]]; p.lmode = 'icononly';
        boxes.push(p.lbox); boxesI.push(p.lbox);
        el.style.display = '';
"""))

R.append((
"""    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];
    boxes.push(p.lbox); boxesI.push(p.lbox);
    el.style.display = 'block';
""",
"""    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];
    boxes.push(p.lbox); boxesI.push(p.lbox);
    el.style.display = '';
"""))

for i, (old, new) in enumerate(R):
    n = src.count(old)
    if n != 1:
        print("ABORT patch#%d count=%d\n---\n%s\n---" % (i + 1, n, old))
        sys.exit(1)
    src = src.replace(old, new)

io.open(P, "w", encoding="utf-8", newline="").write(src)
print("PATCHED %d/%d" % (len(R), len(R)))
