# -*- coding: utf-8 -*-
"""r91c 补丁：修「行政区注记被山名标签 + 新增图钉挤掉」的回归。

背景（2026-12-18 r91 实测）：
  · r91 新增 71 个山名标签（147 → 218）+ 142 个新图钉后，底图行政区注记被成片挤掉：
    verify_layers 实测 lv1(省)=1→0、lv2(市)=5→2、lv3(县)=19→7、lv4(镇)=78→66。
  · 归因诊断 build\_r91_diag_places.mjs 实测：
      山名标签开：lv1=0 lv2=2  lv3=9  lv4=70
      山名标签关：lv1=0 lv2=9  lv3=26 lv4=126
    ⇒ 山名标签是主因（省/市注记被它挤掉）；lv1 在两种状态下都是 0，说明省名还被**图钉标签**挡住
      （新增 142 个图钉里有 20 个在合肥一带，正压在「安徽」锚点附近）。

修法（三处，语义分三层）：
  1. 山名标签（kind=peakname）不再硬占位，改成「软占位」：
     省 / 市注记（底图骨架，必须画出来）落位时可以压住山名标签，山名标签随后隐藏让位；
     县 / 镇注记仍按原逻辑被山名标签挡住（保持既有设计意图，不让县/镇标签漂移）。
  2. 省 / 市的候选位由 5 个扩到 13 个（多 4 个斜向 + 2 个远轴向）：
     图钉变多后也能找到不撞图钉的空位。
  3. 山名标签的隐藏走 DOM display（tick() 每帧先显示、drawPlaces 同帧再隐藏），
     不改 vis 标记 ⇒ 推近镜头后山名标签自动回来，量宽缓存 el._w 也不受影响。

用法：python build\_patch_r91c.py   （已执行过会因锚点不唯一而报错）
"""
import io
import os
import shutil
import sys

APP = r"G:\SH_tripmap\build\app.js"
BAK = r"G:\SH_tripmap\build\_app_r91c_backup.js"

with io.open(APP, "r", encoding="utf-8") as f:
    src = f.read()

if not os.path.exists(BAK):
    shutil.copy2(APP, BAK)


def sub(old, new, tag):
    global src
    n = src.count(old)
    if n != 1:
        print("ABORT %s: 锚点出现 %d 次（要求恰好 1 次）" % (tag, n))
        sys.exit(2)
    src = src.replace(old, new)
    print("OK   %s" % tag)


# ---- 1) 候选位扩容 -------------------------------------------------------
sub(
    """const PLACE_OFFS0 = [[0, 0]];
const PLACE_OFFS = [[0, 0], [0, -24], [0, 24], [-38, 0], [38, 0]];""",
    """const PLACE_OFFS0 = [[0, 0]];
// 2026-12-18 r91c：省 / 市注记是底图骨架，候选位由 5 个扩到 13 个
// （多 4 个斜向 + 2 个远轴向）。r91 新增 142 个图钉后，省名「安徽」「上海」
// 的 5 个候选位全被图钉标签占住 ⇒ 省注记整条消失（实测 lv1 1 → 0）。
const PLACE_OFFS = [[0, 0], [0, -24], [0, 24], [-38, 0], [38, 0],
                    [-28, -20], [28, -20], [-28, 20], [28, 20],
                    [0, -46], [0, 46], [-64, 0], [64, 0]];""",
    "PLACE_OFFS 扩容 5→13",
)

# ---- 2) 山名标签改成软占位 ---------------------------------------------
sub(
    """  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = isoHalfWidth(l);
    boxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
  });
  for (let i = 0; i < cand.length; i++) {
    const p = cand[i], st = PLACE_STYLE[p.lv];""",
    """  // 2026-12-18 r91c：山名标签（peakname）不再硬占位，改成「软占位」。
  // 省 / 市注记是底图骨架，必须画出来；山名标签是可关的装饰层，撞上就让位（隐藏自己）。
  // 县 / 镇注记仍被山名标签挡住（保持 r90 起的既有设计意图：县/镇只用原位，不漂移）。
  const peakBoxes = [];          // 山名标签框：{ b, el }
  const peakB = [];              // 同上，只取框，判定用
  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = isoHalfWidth(l);
    const b = [l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4];
    if (l.kind === 'peakname') { peakBoxes.push({ b: b, el: l.el }); peakB.push(b); }
    else boxes.push(b);
  });
  for (let i = 0; i < cand.length; i++) {
    const p = cand[i], st = PLACE_STYLE[p.lv];""",
    "山名标签改软占位",
)

# ---- 3) 落位判定：省/市两轮（先避开、再让山名让位） --------------------
sub(
    """    const tries = p.lv <= 2 ? PLACE_OFFS : PLACE_OFFS0;
    let px = 0, py = 0, ok = false;
    for (let t = 0; t < tries.length && !ok; t++) {
      const tx = bx + tries[t][0], ty = by + tries[t][1];
      const tTop = ty - st.size - 1, tBot = ty + 3;
      let hit = false;
      for (let k = 0; k < boxes.length; k++) {
        const b = boxes[k];
        if (tx + hw > b[0] && tx - hw < b[2] && tBot > b[1] && tTop < b[3]) { hit = true; break; }
      }
      if (!hit) { px = tx; py = ty; ok = true; }
    }
    if (!ok) continue;
    const x = px, y = py, top = y - st.size - 1, bot = y + 3;
    boxes.push([x - hw, top, x + hw, bot]);""",
    """    const tries = p.lv <= 2 ? PLACE_OFFS : PLACE_OFFS0;
    const hits = (tx, ty, tTop, tBot, list) => {
      for (let k = 0; k < list.length; k++) {
        const b = list[k];
        if (tx + hw > b[0] && tx - hw < b[2] && tBot > b[1] && tTop < b[3]) return true;
      }
      return false;
    };
    let px = 0, py = 0, ok = false, yielded = false;
    // 第 1 轮：谁都别碰（图钉 / 边界 / 海拔 / 山名一律避开）
    for (let t = 0; t < tries.length && !ok; t++) {
      const tx = bx + tries[t][0], ty = by + tries[t][1];
      const tTop = ty - st.size - 1, tBot = ty + 3;
      if (hits(tx, ty, tTop, tBot, boxes)) continue;
      if (hits(tx, ty, tTop, tBot, peakB)) continue;
      px = tx; py = ty; ok = true;
    }
    // 第 2 轮（只对省 / 市）：允许压住山名标签 —— 山名让位，省/市必须画出来
    if (!ok && p.lv <= 2) {
      for (let t = 0; t < tries.length && !ok; t++) {
        const tx = bx + tries[t][0], ty = by + tries[t][1];
        const tTop = ty - st.size - 1, tBot = ty + 3;
        if (hits(tx, ty, tTop, tBot, boxes)) continue;
        px = tx; py = ty; ok = true; yielded = true;
      }
    }
    if (!ok) continue;
    const x = px, y = py, top = y - st.size - 1, bot = y + 3;
    boxes.push([x - hw, top, x + hw, bot]);
    // 山名让位：与本次落位的省/市注记重叠的山名标签隐藏（tick() 每帧先显示，本函数同帧再隐藏）
    if (yielded) {
      for (const pb of peakBoxes) {
        const b = pb.b;
        if (x + hw > b[0] && x - hw < b[2] && bot > b[1] && top < b[3]) pb.el.style.display = 'none';
      }
    }""",
    "省/市两轮落位 + 山名让位",
)

with io.open(APP, "w", encoding="utf-8", newline="") as f:
    f.write(src)

print("PATCHED %s (%d bytes)" % (APP, len(src.encode("utf-8"))))
print("backup: %s" % BAK)
