# -*- coding: utf-8 -*-
"""2026-12-15 第三轮定点补丁：需求3「海域浅蓝 → 遮罩深蓝」硬边。

根因（已实测定位）：
  · buildMaskTexture() 生成的遮罩纹理是完全二值的（out[i] = d[i*4] >= 128 ? 255 : 0），
    着色器又用 smoothstep(0.47, 0.53, mask) 取值 ⇒ 有效过渡带只有 1 个纹素宽；
  · 东侧海岸外就是「5 小时范围（行政区并集）」边界，浅蓝海域外缘直接撞上遮罩压深色，
    像素实测：浅蓝 (123,191,216) → 深蓝 (30,66,91)，相邻 8px 块 Δ 达 118~141（硬边）。

修法：
  1. 遮罩纹理加高斯羽化带（48px 模糊，2048 纹素 ≈ 0.36 km/纹素 ⇒ 过渡带约 60~70 km），
     圈内像素取模糊值、圈外保持 255；
  2. 着色器取区间放宽到 smoothstep(0.08, 0.92)，让整条羽化带都参与渐变；
  3. verify_iso.mjs 的「范围外透明」判据取样条件由 mask>0.5 改为 mask>0.92
     （羽化带内本就有中间 alpha，旧判据把过渡带当异常；这条是判据过期，不是产品缺陷）。

每处替换必须命中预期次数，否则报错退出。
"""
import io
import sys

ROOT = r"G:\SH_tripmap"


def read(p):
    return io.open(ROOT + "\\" + p, encoding="utf-8", newline="").read()


def write(p, s):
    io.open(ROOT + "\\" + p, "w", encoding="utf-8", newline="").write(s)


def sub(p, old, new, expect=1):
    s = read(p)
    n = s.count(old)
    if n != expect:
        print("FAIL %s: %r hit %d (expect %d)" % (p, old[:70], n, expect))
        sys.exit(1)
    write(p, s.replace(old, new))
    print("OK   %s: %r x%d" % (p, old[:46], n))


# ---- 1) 着色器：遮罩取值区间放宽（主地形 / 侧裙 / 公路 ribbon 三处）----
sub(
    r"build\app.js",
    "smoothstep(0.47, 0.53, texture2D(uMask, vUv).r)",
    "smoothstep(0.08, 0.92, texture2D(uMask, vUv).r)",
    3,
)

# ---- 2) 遮罩纹理：加羽化带 ----
OLD_TEX = """  const tex = new THREE.DataTexture(out, W, H, THREE.RedFormat, THREE.UnsignedByteType);"""
NEW_TEX = """  // 2026-12-15：遮罩边界加羽化带。二值遮罩在边界上是一刀切，浅蓝海域外缘直接撞上
  // 遮罩压深的深蓝（像素实测 Δ=118~141，用户看到的生硬边界）。
  // 这里把圈内像素做高斯模糊（2048 纹素 ≈ 0.36 km/纹素 ⇒ 过渡带约 60~70 km），
  // 配合着色器 smoothstep(0.08, 0.92) 使用整条过渡带；圈外保持 255 不变。
  const soft = new Uint8Array(W * H);
  const srcCv = document.createElement('canvas'); srcCv.width = W; srcCv.height = H;
  const srcCtx = srcCv.getContext('2d');
  const img2 = srcCtx.createImageData(W, H);
  for (let i = 0; i < W * H; i++) {
    const v = out[i];
    soft[i] = v;
    img2.data[i * 4] = v; img2.data[i * 4 + 1] = v; img2.data[i * 4 + 2] = v; img2.data[i * 4 + 3] = 255;
  }
  srcCtx.putImageData(img2, 0, 0);
  const blurCv = document.createElement('canvas'); blurCv.width = W; blurCv.height = H;
  const blurCtx = blurCv.getContext('2d', { willReadFrequently: true });
  blurCtx.filter = 'blur(48px)';
  blurCtx.drawImage(srcCv, 0, 0);
  const blurData = blurCtx.getImageData(0, 0, W, H).data;
  for (let i = 0; i < W * H; i++) if (out[i] === 0) soft[i] = blurData[i * 4];
  const tex = new THREE.DataTexture(soft, W, H, THREE.RedFormat, THREE.UnsignedByteType);"""
sub(r"build\app.js", OLD_TEX, NEW_TEX)

# ---- 3) maskAtGeo 改读羽化后的纹理 ----
sub(
    r"build\app.js",
    "maskState = { data: out, W, H, holeFilled };",
    "maskState = { data: soft, W, H, holeFilled };",
)

# ---- 4) verify_iso：范围外透明判据的取样条件（判据过期修正）----
sub(r"build\verify_iso.mjs", "p.mask > 0.5", "p.mask > 0.92")

print("PATCH3 DONE")
