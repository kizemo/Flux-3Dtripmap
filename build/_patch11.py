import io, os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.js")
with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"

def nl(t):
    return t.replace("\n", EOL)

old = "        float seaAmt = seaR * wat * (1.0 - uSat);"
new = ("        // 2026-12-15 第 9 组：海域的水体标记不再依赖 atlas 底图颜色判据（wat）。\n"
       "        // 根因：东侧远海在 atlas 里没有水色数据 ⇒ wat = 0 ⇒ 海面 alpha 一步归零 ⇒\n"
       "        // 浅蓝海面与画布背景之间一刀切（探针 y=460 行 Δ=171）。\n"
       "        // uSea.r 本身就是海陆判定的海标记，直接用它当水体标记即可。\n"
       "        float seaAmt = seaR * (1.0 - uSat);")

o = nl(old)
cnt = src.count(o)
if cnt != 1:
    print("ANCHOR COUNT = %d (expect 1)" % cnt)
    sys.exit(2)
src = src.replace(o, nl(new), 1)

with io.open(P, "w", encoding="utf-8-sig", newline="") as f:
    f.write(src)
print("PATCH11 OK (seaAmt: wat -> seaR)")
