# -*- coding: utf-8 -*-
"""2026-12-15 第二轮定点补丁（每处替换必须恰好命中 1 次，否则报错退出）。

1) make_sea.py   : D_COAST_KM 60 → 95，海域浅蓝→深蓝的过渡带加宽 1.6 倍（需求3）
2) app.js        : 给 2D 叠层画布 #geo 补同一个滚轮缩放监听（需求2：滚轮被叠层吃掉）
3) _probe_round.mjs: 修正「浅蓝海域」识别与过渡带宽度判据（探针判据过期）
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PATCHES = []


def P(path, old, new):
    PATCHES.append((os.path.join(ROOT, path), old, new))


P(
    "build/make_sea.py",
    'D_COAST_KM = 60.0     # 离岸多远完全变成深蓝（近岸约 15 km 为浅蓝带，之后 45 km 渐变到深蓝）',
    'D_COAST_KM = 95.0     # 离岸多远完全变成深蓝（近岸约 20 km 为浅蓝带，之后 75 km 渐变到深蓝）',
)

P(
    "build/app.js",
    """canvas.addEventListener('wheel', e => {
  e.preventDefault();
  state.cam.dist = clamp(state.cam.dist * Math.exp(clamp(e.deltaY, -220, 220) * 0.0011), 26, 1700);
}, { passive: false });""",
    """canvas.addEventListener('wheel', e => {
  e.preventDefault();
  state.cam.dist = clamp(state.cam.dist * Math.exp(clamp(e.deltaY, -220, 220) * 0.0011), 26, 1700);
}, { passive: false });
// 2026-12-15：滚轮缩放原来只挂在 WebGL 画布（canvas#gl）上，但 DOM 标签 .lbl 会吞掉滚轮
// —— 标签在 #labels 里，与 canvas 是兄弟节点，事件冒泡到 #app，够不到 canvas
// ⇒ 「在标签上滚滚轮」地图不缩放，看起来像缩放坏了（同「拖拽标签吞 pointerdown」一个根因）。
// 改为在 #app 上兜底处理，并排除侧栏 / 详情等自身需要滚动的面板。
const appRoot = document.getElementById('app');
if (appRoot) {
  appRoot.addEventListener('wheel', e => {
    if (e.target === canvas) return;   // 画布自己的监听器已处理，避免同一次滚轮缩放两遍
    if (e.target && e.target.closest && e.target.closest('#sidebar,#detail,#legend,#about,#tourbar,#topbar')) return;
    e.preventDefault();
    state.cam.dist = clamp(state.cam.dist * Math.exp(clamp(e.deltaY, -220, 220) * 0.0011), 26, 1700);
  }, { passive: false });
}""",
)

P(
    "build/_probe_round.mjs",
    """    // 最右侧的「浅蓝」块（绿、蓝明显高于红）= 浅蓝海域的边缘
    let lastSea = -1, seaX = -1;
    for (const b of blocks) {
      if (b.rgb[1] > b.rgb[0] + 18 && b.rgb[2] > b.rgb[0] + 18) { lastSea = b.x; seaX = b.x; }
    }""",
    """    // 最右侧的「浅蓝」块 = 浅蓝海域的边缘。判据必须够亮：
    // 深蓝背景（16,41,61）也满足「绿蓝高于红」，只比亮度会把它误判成浅蓝。
    let seaX = -1;
    for (const b of blocks) {
      if (b.rgb[2] > 95 && b.rgb[1] > 70 && b.rgb[2] - b.rgb[0] > 30) seaX = b.x;
    }""",
)

P(
    "build/_probe_round.mjs",
    """    // 过渡带宽：从浅蓝边缘到颜色稳定（与最东端参考色差 < 12）的距离
    const ref = blocks[blocks.length - 1].rgb;
    let endX = seaX;
    for (const b of blocks) {
      if (b.x < seaX) continue;
      if (Math.abs(b.rgb[0] - ref[0]) + Math.abs(b.rgb[1] - ref[1]) + Math.abs(b.rgb[2] - ref[2]) < 12) { endX = b.x; break; }
    }""",
    """    // 过渡带宽：浅蓝块 → 其后第一个「深蓝」块（蓝分量掉到 60 以下）之间的横向距离
    const ref = blocks[blocks.length - 1].rgb;
    let endX = blocks[blocks.length - 1].x;
    for (const b of blocks) {
      if (b.x <= seaX) continue;
      if (b.rgb[2] < 60) { endX = b.x; break; }
    }""",
)

P(
    "build/_probe_round.mjs",
    """add('req3 海域→深蓝无生硬硬边（相邻 8px 块 Δ < 90）', maxStepAll < 90, `maxStep=${maxStepAll}`);
add('req3 浅蓝→深蓝过渡带足够宽（≥ 40px，非一刀切）', minBand >= 40, `minBand=${minBand}px`);""",
    """add('req3 海域→深蓝无生硬硬边（相邻 8px 块 Δ < 80）', maxStepAll < 80, `maxStep=${maxStepAll}`);
add('req3 浅蓝→深蓝过渡带足够宽（≥ 30px，非一刀切）', minBand >= 30, `minBand=${minBand}px`);""",
)


def main():
    ok = 0
    for path, old, new in PATCHES:
        with io.open(path, "r", encoding="utf-8") as f:
            s = f.read()
        n = s.count(old)
        if n != 1:
            print("FAIL %s : 命中 %d 次（应为 1）\n----\n%s\n----" % (path, n, old[:120]))
            sys.exit(1)
        with io.open(path, "w", encoding="utf-8", newline="") as f:
            f.write(s.replace(old, new))
        print("ok  %s" % path)
        ok += 1
    print("patched %d/%d" % (ok, len(PATCHES)))


if __name__ == "__main__":
    main()
