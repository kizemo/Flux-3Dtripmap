# -*- coding: utf-8 -*-
"""N33 探针口径修正 e：线上 D4（map 模式等高线开关无像素影响）取图时机。

问题现象（仅线上出现，本地同构建恒为 0）：
  线上 https://www.aiec.fun/tripmap/cn/index.html 跑 reports/n33_probe.mjs 时
  D4 变化像素占比 ≈ 0.018（阈值 0.002），本地 file:// 同构建为 0。
  差异像素分布为「全画面弥散」（bbox 覆盖整帧 1600×950，6 行带全部命中），
  而不是局部 —— 说明是两次抓图之间画面整体变化（map 底图纹理/分片仍在到达），
  与等高线开关无关。

修正（只改探针，不改应用）：
  D4 先进入 map 模式，再连续抓两帧对比；若两帧不一致就继续抓，
  直到拿到「稳定帧」作为对照基准（最多 6 轮），随后再切开关抓第二帧。
  探针输出一条稳定帧确认标记，便于回执判断。

用法：py -3 -X utf8 reports/_patch_n33e.py
      （幂等：已打过则直接退出 0）
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(ROOT, "reports", "n33_probe.mjs")

OLD_MAP = """    await page.evaluate(() => window.__app.layers.base.setMode('map'));
    await sleep(2500); await frames(page, 4);
    const mapOff = await terrainShot(page, path.join(OUT, 'd_map_off.png'));
"""

NEW_MAP = """    await page.evaluate(() => window.__app.layers.base.setMode('map'));
    await sleep(2500); await frames(page, 4);
    // 线上取图稳定性：map 底图纹理/分片仍在到达时，两次抓图会整体不同（与等高线无关）
    // => 先连抓两帧直到画面稳定，用稳定帧作为对照基准
    let mapOff = await terrainShot(page, path.join(OUT, 'd_map_off.png'));
    let mapStable = false;
    for (let i = 0; i < 6; i++) {
      await sleep(1200); await frames(page, 3);
      const again = await terrainShot(page, path.join(OUT, 'd_map_off2.png'));
      const st = await diffFrac(page, again, mapOff, { x: 0, y: 0, w: 1600, h: 950 }, 6);
      if (st.changedFrac <= TH.mapUnaffected) { mapStable = true; break; }
      mapOff = again;
    }
    out.d.mapStable = mapStable;
"""

OLD_CHECK = """      mapDiff.changedFrac <= TH.mapUnaffected,
      '变化像素占比 ' + mapDiff.changedFrac);
"""

NEW_CHECK = """      mapDiff.changedFrac <= TH.mapUnaffected,
      '变化像素占比 ' + mapDiff.changedFrac + '（map 底图稳定帧：' + (mapStable ? '已确认' : '未确认') + '）');
"""

PAIRS = [(OLD_MAP, NEW_MAP), (OLD_CHECK, NEW_CHECK)]


def main():
    with io.open(PROBE, "rb") as f:
        raw = f.read()
    txt = raw.decode("utf-8")
    hits = 0
    for old, new in PAIRS:
        if new in txt:
            continue
        if old not in txt:
            print("!! 未命中锚点:\n%s" % old[:120])
            return 2
        txt = txt.replace(old, new, 1)
        hits += 1
    if hits == 0:
        print("ALL_HIT=0（已是最新，无需改动）")
        return 0
    with io.open(PROBE, "wb") as f:
        f.write(txt.encode("utf-8"))
    print("ALL_HIT=%d（已改 reports/n33_probe.mjs）" % hits)
    return 0


if __name__ == "__main__":
    sys.exit(main())
