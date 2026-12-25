# -*- coding: utf-8 -*-
"""N35 补丁 C：把「降级芯片固定展开名称」的触发从 click 改到 pointerdown。

根因（由 n35_probe 最终口径 G5 失败 + 应用事件链代码复核坐实）：
  标签的 pointerdown 处理器里调了 e.preventDefault()，
  浏览器派生的兼容性 click 事件因此被吃掉 ⇒ 挂在 click 上的 toggle('open') 永远不会执行。
  应用自己的「点中标签选中景点」也是走 pointerdown/pointerup（endDrag）这一对，与 click 无关。

修法：
  ① 在 pointerdown 里（左键）toggle('open')；
  ② click 处理器里去掉 toggle，只保留原有的 e.stopPropagation() —— 留着会在
     「click 仍会派发」的浏览器上与 pointerdown 互相抵消（开→关）。

两阶段：先在内存改完、确认每处命中数都符合预期，再统一写盘。
"""
import io
import re
import sys

APP = r"F:\soft\00selfmade\Flux_3Dtripmap\shared\app.js"

src = io.open(APP, encoding="utf-8", newline="").read()
orig_len = len(src)

# ---- ① pointerdown 里加 toggle --------------------------------------------
anchor1 = "      dragStartLabel = e.button === 0 ? p.spot.id : null;\n"
if src.count(anchor1) != 1:
    # 容忍 \r\n
    anchor1 = "      dragStartLabel = e.button === 0 ? p.spot.id : null;\r\n"
if src.count(anchor1) != 1:
    print("ANCHOR1_HIT=%d ABORT" % src.count(anchor1))
    sys.exit(1)

nl = "\r\n" if anchor1.endswith("\r\n") else "\n"
ins1 = (
    "      // N35：降级成「只留图标」的标签，左键按下即固定展开名称（悬停只是临时展开）。" + nl +
    "      //   为什么放在 pointerdown 而不是 click：本标签的 pointerdown 里调了 e.preventDefault()，" + nl +
    "      //   浏览器派生的 click 会被吃掉 ⇒ 挂在 click 上的展开逻辑永远不触发；" + nl +
    "      //   应用自己的「点中标签选中景点」也是 pointerdown/pointerup（endDrag）这一对，与 click 无关。" + nl +
    "      if (e.button === 0 && d.classList.contains('icononly')) d.classList.toggle('open');" + nl
)
if "N35：降级成「只留图标」的标签，左键按下即固定展开名称" in src:
    print("P1_ALREADY_APPLIED")
else:
    src = src.replace(anchor1, anchor1 + ins1, 1)

# ---- ② click 里去掉 toggle，避免与 pointerdown 互相抵消 --------------------
old2 = (
    "    d.addEventListener('click', e => {" + nl +
    "      e.stopPropagation();" + nl +
    "      // N35：降级成「只留图标」的标签，点击即固定展开名称（信息不丢；正常标签不受影响）" + nl +
    "      if (d.classList.contains('icononly')) d.classList.toggle('open');" + nl +
    "    });"
)
new2 = (
    "    d.addEventListener('click', e => {" + nl +
    "      // N35：展开动作已移到 pointerdown（见上）。这里只保留原有的「点击不冒泡到地图」；" + nl +
    "      //   不要在这里再 toggle —— 某些浏览器仍会派发 click，会与 pointerdown 互相抵消（开→关）。" + nl +
    "      e.stopPropagation();" + nl +
    "    });"
)
if "这里只保留原有的「点击不冒泡到地图」" in src:
    print("P2_ALREADY_APPLIED")
elif src.count(old2) != 1:
    # 回退：用正则容忍换行差异
    pat = re.compile(
        r"    d\.addEventListener\('click', e => \{.*?e\.stopPropagation\(\);.*?icononly.*?\n.*?\}\);",
        re.S)
    hits = pat.findall(src)
    print("P2_REGEX_HITS=%d" % len(hits))
    if len(hits) != 1:
        print("ANCHOR2_MISS ABORT")
        sys.exit(1)
    src = pat.sub(new2.replace("\\", "\\\\"), src, count=1)
else:
    src = src.replace(old2, new2, 1)

if src == open(APP, encoding="utf-8", newline="").read():
    print("NO_CHANGE")
    sys.exit(0)

io.open(APP, "w", encoding="utf-8", newline="").write(src)
print("PATCHED lines_ok bytes %d -> %d" % (orig_len, len(src)))
