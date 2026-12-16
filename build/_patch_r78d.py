# -*- coding: utf-8 -*-
"""2026-12-16 补丁 d：修 _probe_r78.mjs 的语法错误。
问题：CLASSIFY 是模板字符串，被插值进 page.evaluate(async (...) => {...}) 的**函数体**里，
      函数体不是模板字面量 ⇒ `${CLASSIFY}` 变成裸文本，Node 报 SyntaxError。
做法：把 CLASSIFY 的内容直接内联到函数体（缩进对齐），并删掉不再使用的 CLASSIFY 常量。"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "build", "_probe_r78.mjs")
src = io.open(P, encoding="utf-8").read()

INLINE = """      const m = window.__app.maskAtGeo, s = window.__app.seaAtGeo;
      const nb = (f, a, b) => [f(a + 0.05, b), f(a - 0.05, b), f(a, b + 0.05), f(a, b - 0.05)];
      const mask = m(lon, lat), sea = s(lon, lat);
      const maskNb = nb(m, lon, lat), seaNb = nb(s, lon, lat);
      const maskMin = Math.min(mask, ...maskNb), maskMax = Math.max(mask, ...maskNb);
      const seaMin = Math.min(sea, ...seaNb), seaMax = Math.max(sea, ...seaNb);
      const deepSea = sea >= 0.95 && seaMin >= 0.95;
      const deepOut = mask >= 0.95 && maskMin >= 0.95;
      const deepIn  = mask <= 0.05 && maskMax <= 0.05 && sea <= 0.05 && seaMax <= 0.05;"""

# 1) 内联替换
old = "      ${CLASSIFY}"
if src.count(old) != 1:
    print("!! ${CLASSIFY} 命中 %d 次（应为 1），未写盘" % src.count(old))
    sys.exit(1)
src = src.replace(old, INLINE)

# 2) 删掉 CLASSIFY 常量（含其前面的空行）
pat = re.compile(r"\nconst CLASSIFY = `.*?`;\n", re.S)
new, cnt = pat.subn("\n", src)
if cnt != 1:
    print("!! CLASSIFY 常量命中 %d 次（应为 1），未写盘" % cnt)
    sys.exit(1)

io.open(P, "w", encoding="utf-8", newline="").write(new)
print("ok  _probe_r78.mjs 已内联分类逻辑；%d B" % os.path.getsize(P))
