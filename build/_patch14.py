# -*- coding: utf-8 -*-
"""第 12 组：海域颜色混色由 smoothstep 改为线性。

背景（2026-12-15 第 11 组实测）：逐行最大相邻 8px 块落差 maxStep=107，
逐通道诊断显示 G（浅蓝程度）最大跳变仅 6/255 —— 颜色场本身是平滑的。
真正的斜率放大来自着色器这一行：
    col = mix(col, mix(seaDeep, seaShallow, smoothstep(0.0, 1.0, seaG)), seaAmt);
smoothstep(0,1,x) 在 x=0.5 处斜率是线性的 1.5 倍 ⇒ 过渡带「中段」被压成最陡的一段
⇒ 肉眼看到的就是一条生硬的带状台阶（这正是用户说的「生硬明显的边界」）。

改成线性混色：
    col = mix(col, mix(seaDeep, seaShallow, seaG), seaAmt);
颜色过渡带沿程斜率恒定（最大 8px 块落差 ≈ 60），既无中段台阶，
近岸浅蓝也不会被 smoothstep 的两端平台「削掉」⇒ 浅蓝带更宽更连续。

只改着色器这一行，数据侧（make_sea.py）参数不变。
"""
import io
import os
import sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.js")

with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"


def nl(t):
    return t.replace("\n", EOL)


reps = [
    ("        col = mix(col, mix(seaDeep, seaShallow, smoothstep(0.0, 1.0, seaG)), seaAmt);",
     "        // 2026-12-15 第 12 组：线性混色（去掉 smoothstep 的 1.5× 中段斜率放大）。\n"
     "        // smoothstep 让过渡带最陡的一段落在中段 ⇒ 肉眼是一条生硬台阶（探针 Δ=107）。\n"
     "        // 线性混色后沿程斜率恒定（≈60/8px），近岸浅蓝也不再被两端平台削短。\n"
     "        col = mix(col, mix(seaDeep, seaShallow, seaG), seaAmt);"),
]

for old, new in reps:
    o = nl(old)
    if o not in src:
        print("MISS: %s" % old.strip()[:80])
        sys.exit(2)
    cnt = src.count(o)
    src = src.replace(o, nl(new))
    print("HIT x%d : %s" % (cnt, old.strip()[:80]))

with io.open(P, "w", encoding="utf-8-sig", newline="") as f:
    f.write(src)
print("PATCH14 OK ->", P)
