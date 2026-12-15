# -*- coding: utf-8 -*-
"""2026-12-15 需求3（东侧海域过渡）收口补丁。

1) 回退同日早先的「遮罩羽化」补丁：
   - 二值遮罩恢复（着色器 smoothstep 回到 0.47/0.53），maskState.data 恢复二值 out；
   - 理由：羽化只作用于圈内像素，对「圈内海面 ↔ 圈外海面」那道硬边零改善
     （像素实测 Δ 与带宽与修复前完全相同），却破坏了 3 条既有门禁
     （all 76 spots inside boundary / mask 无泄漏 / outside transparent）。

2) 改为「海域可见度场」方案（真正解决硬边）：
   - make_sea.py 新算 vis = clip(1 - d_outside / D_FADE_KM) * 开放水域权重，
     d_outside = 范围外像素到「5 小时范围」边界的距离；
     写进 sea.png 的 B 通道（原 B = 开放水域标记，已并入 vis）。
   - app.js 着色器 alpha = seaAmt * vis：
     范围边界处 vis = 1（与范围内的海面完全连续），边界外 D_FADE_KM 内线性降到 0，
     于是浅蓝 → 深蓝 → 画布背景逐级过渡，没有一刀切。
   - 开放水域权重改成「离外海核心的距离」：近岸浅滩仍算海（不再在离岸 2.5 km 处
     出现一刀切），窄河道（长江上游等）平滑降到 0，圈外不再冒蓝线。

3) verify_iso 的「范围外片元透明」判据改为只取陆地样本：
   圈外海域按需求3 有意保留 alpha 淡出，不再用陆地判据去卡它。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_text(p):
    with open(p, "rb") as f:
        b = f.read()
    bom = b.startswith(b"\xef\xbb\xbf")
    if bom:
        b = b[3:]
    crlf = b"\r\n" in b
    return b.decode("utf-8").replace("\r\n", "\n"), bom, crlf


def write_text(p, t, bom, crlf):
    if crlf:
        t = t.replace("\n", "\r\n")
    b = t.encode("utf-8")
    if bom:
        b = b"\xef\xbb\xbf" + b
    with open(p, "wb") as f:
        f.write(b)


def sub(t, old, new, n, tag):
    c = t.count(old)
    if c != n:
        sys.exit("MISS %s: expect %d got %d" % (tag, n, c))
    return t.replace(old, new)


def cut(t, start, end, tag):
    i = t.find(start)
    if i < 0:
        sys.exit("MISS-CUT-START %s" % tag)
    j = t.find(end, i)
    if j < 0:
        sys.exit("MISS-CUT-END %s" % tag)
    j += len(end)
    return t[:i] + t[j:]


# ---------------------------------------------------------------- app.js
p = os.path.join(ROOT, "build", "app.js")
t, bom, crlf = read_text(p)

t = sub(t,
        "float m = smoothstep(0.08, 0.92, texture2D(uMask, vUv).r) * uMaskOn;",
        "float m = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r) * uMaskOn;",
        3, "mask-smoothstep")

t = sub(t,
        "        // uSea.r = 海域标记，uSea.g = 浅蓝程度（只按离岸距离），\n"
        "        // uSea.b = 开放水域标记（海 / 大湖；窄河道为 0，圈外仍随遮罩隐藏）。\n",
        "        // uSea.r = 海域标记，uSea.g = 浅蓝程度（只按离岸距离），\n"
        "        // uSea.b = 海域可见度（make_sea.py 算好：到「5 小时范围」边界的距离淡出 × 开放水域权重）。\n",
        1, "sea-comment")

t = sub(t,
        "        float seaOpen = clamp(seaF.b, 0.0, 1.0);\n",
        "        float seaVis  = clamp(seaF.b, 0.0, 1.0);\n",
        1, "sea-open->vis")

t = sub(t,
        "        col = mix(col, mix(seaDeep, seaShallow, smoothstep(0.0, 1.0, seaF.g)), seaAmt);\n",
        "        col = mix(col, mix(seaDeep, seaShallow, smoothstep(0.0, 1.0, seaG)), seaAmt);\n",
        1, "sea-color-use-seaG")

t = sub(t,
        "        // 海域不再被「5 小时范围」遮罩切成硬边：离岸越远 alpha 越低（溶进画布深蓝背景），\n"
        "        // 窄河道（seaOpen=0）仍随遮罩隐藏，避免圈外冒出蓝色细线。\n"
        "        float seaAlpha = seaAmt * smoothstep(0.0, 0.60, seaG) * seaOpen;\n",
        "        // 海域不再被「5 小时范围」遮罩切成硬边：uSea.b 已经是连续淡出场\n"
        "        // （范围边界处 = 1，边界外 D_FADE_KM 内线性降到 0），并把窄河道压成 0，\n"
        "        // 因此浅蓝 → 深蓝 → 画布背景逐级过渡，没有一刀切。\n"
        "        float seaAlpha = seaAmt * seaVis;\n",
        1, "sea-alpha")

t = cut(t,
        "  // 2026-12-15：遮罩边界加羽化带。二值遮罩在边界上是一刀切，浅蓝海域外缘直接撞上\n",
        "  for (let i = 0; i < W * H; i++) if (out[i] === 0) soft[i] = blurData[i * 4];\n",
        "mask-feather-block")

t = sub(t,
        "  const tex = new THREE.DataTexture(soft, W, H, THREE.RedFormat, THREE.UnsignedByteType);\n",
        "  const tex = new THREE.DataTexture(out, W, H, THREE.RedFormat, THREE.UnsignedByteType);\n",
        1, "mask-tex-binary")

t = sub(t,
        "  maskState = { data: soft, W, H, holeFilled };\n",
        "  maskState = { data: out, W, H, holeFilled };\n",
        1, "maskstate-binary")

write_text(p, t, bom, crlf)
print("patched app.js")

# ---------------------------------------------------------------- make_sea.py
p = os.path.join(ROOT, "build", "make_sea.py")
t, bom, crlf = read_text(p)

t = sub(t,
        "  4. field = clip(1 - d_coast / D_COAST_KM) ∈ [0,1]（近岸浅蓝、离岸渐深）；\n"
        "     另算「开放水域」标记：局部水面宽于 D_OPEN_KM（海 / 大湖），窄河道不算。\n"
        "  5. 输出 1/4 分辨率 RGB PNG：R = 海域标记（0/255，轻微抗锯齿），\n"
        "     G = field * 255，B = 开放水域标记。由 build_html.py 以 window.__SEA 注入。\n"
        "     着色器：颜色 = mix(深蓝, 浅蓝, smoothstep(G))；alpha = smoothstep(0,0.6,G) * B\n"
        "     ⇒ 海域在圈外按离岸距离淡出，溶进画布深蓝背景，没有硬边。\n",
        "  4. field = clip(1 - d_coast / D_COAST_KM) ∈ [0,1]（近岸浅蓝、离岸渐深）；\n"
        "     另算「开放水域」权重：外海核心（局部水面宽于 D_OPEN_KM）+ 近岸浅滩 = 1，\n"
        "     窄河道（长江上游等）平滑降到 0。\n"
        "  5. 海域可见度 vis：范围内 = 1；范围外按「到 5 小时范围边界的距离」线性淡出\n"
        "     （D_FADE_KM 内降到 0）⇒ 浅蓝海域溶进遮罩深蓝，边界处连续、没有硬边。\n"
        "  6. 输出 1/4 分辨率 RGB PNG：R = 海域标记（0/255，轻微抗锯齿），\n"
        "     G = field * 255，B = vis * 255。由 build_html.py 以 window.__SEA 注入。\n"
        "     着色器：颜色 = mix(深蓝, 浅蓝, smoothstep(G))；alpha = B\n"
        "     ⇒ 海域在圈外按离边界距离淡出，溶进画布深蓝背景，没有硬边。\n",
        1, "sea-doc")

t = sub(t,
        "D_OPEN_KM = 2.5       # 「到岸距离」超过该值才算开放水域（海 / 大湖）；窄河道不算\n",
        "D_OPEN_KM = 2.5       # 「到岸距离」超过该值才算开放水域核心（外海核心）；窄河道没有核心\n"
        "D_OPEN_NEAR_KM = 4.0  # 离开放水域核心多近仍算「海」（近岸浅滩属于海）\n"
        "D_OPEN_FAR_KM = 12.0  # 离核心更远就逐渐判定为窄河道，圈外不再显示蓝线\n"
        "D_FADE_KM = 55.0      # 越过「5 小时范围」边界后，海面可见度线性降到 0 的距离\n",
        1, "sea-consts")

t = sub(t,
        "    # 开放水域：局部水面足够宽（海 / 大湖）；窄河道不在其中，圈外仍随遮罩隐藏\n"
        "    openw = ndimage.gaussian_filter((sea_s & (d_coast > D_OPEN_KM)).astype(np.float32), sigma=0.8)\n",
        "    # 开放水域权重：外海核心（局部水面宽于 D_OPEN_KM）为 1；近岸浅滩离核心只有几公里，\n"
        "    # 也算开放海域（不再在离岸 2.5 km 处出现一刀切）；离核心越远越可能是窄河道，\n"
        "    # 权重平滑降到 0，圈外不再冒出蓝色细线。\n"
        "    core = sea_s & (d_coast > D_OPEN_KM)\n"
        "    d_core = ndimage.distance_transform_edt(~core, sampling=(px_lat_km, px_lon_km))\n"
        "    openw = np.clip((D_OPEN_FAR_KM - d_core) / (D_OPEN_FAR_KM - D_OPEN_NEAR_KM), 0.0, 1.0)\n"
        "    # 海域可见度：范围内 = 1；范围外按「到 5 小时范围边界的距离」线性淡出。\n"
        "    # 这一步才是「浅蓝海域 ↔ 遮罩深蓝」不出现一刀切硬边的原因：边界处连续、无跳变。\n"
        "    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km, px_lon_km))\n"
        "    vis = np.where(sea_s, np.clip(1.0 - d_outside / D_FADE_KM, 0.0, 1.0) * openw, 0.0)\n"
        "    vis = ndimage.gaussian_filter(vis, sigma=1.2)\n",
        1, "sea-vis-field")

t = sub(t,
        "    out[:, :, 2] = np.clip(openw * 255, 0, 255).astype(np.uint8)\n",
        "    out[:, :, 2] = np.clip(vis * 255, 0, 255).astype(np.uint8)\n",
        1, "sea-blue-channel")

t = sub(t,
        "        print(\"d_coast km in sea∩region: p50 %.1f p90 %.1f max %.1f | d_out km: p50 %.1f p90 %.1f max %.1f\"\n"
        "              % (np.percentile(dc, 50), np.percentile(dc, 90), dc.max(),\n"
        "                 np.percentile(do, 50), np.percentile(do, 90), do.max()))\n",
        "        print(\"d_coast km in sea∩region: p50 %.1f p90 %.1f max %.1f | d_out km: p50 %.1f p90 %.1f max %.1f\"\n"
        "              % (np.percentile(dc, 50), np.percentile(dc, 90), dc.max(),\n"
        "                 np.percentile(do, 50), np.percentile(do, 90), do.max()))\n"
        "    sea_out = sea_s & (~inside)\n"
        "    if sea_out.any():\n"
        "        print(\"sea outside region: frac %.4f | d_outside km p50 %.1f p90 %.1f max %.1f | vis p50 %.3f p90 %.3f\"\n"
        "              % (float(sea_out.mean()), np.percentile(d_outside[sea_out], 50),\n"
        "                 np.percentile(d_outside[sea_out], 90), d_outside[sea_out].max(),\n"
        "                 np.percentile(vis[sea_out], 50), np.percentile(vis[sea_out], 90)))\n"
        "        print(\"vis in sea∩region: p10 %.3f p50 %.3f | openw in sea∩region p10 %.3f p50 %.3f\"\n"
        "              % (np.percentile(vis[sea_in], 10), np.percentile(vis[sea_in], 50),\n"
        "                 np.percentile(openw[sea_in], 10), np.percentile(openw[sea_in], 50)))\n",
        1, "sea-prints")

t = sub(t,
        "        \"dOpenKm\": D_OPEN_KM,\n",
        "        \"dOpenKm\": D_OPEN_KM,\n"
        "        \"dFadeKm\": D_FADE_KM,\n"
        "        \"dOpenNearKm\": D_OPEN_NEAR_KM,\n"
        "        \"dOpenFarKm\": D_OPEN_FAR_KM,\n",
        1, "sea-meta")

write_text(p, t, bom, crlf)
print("patched make_sea.py")

# ---------------------------------------------------------------- verify_iso.mjs
p = os.path.join(ROOT, "build", "verify_iso.mjs")
t, bom, crlf = read_text(p)

t = sub(t,
        "const landOut = samples.filter(p => !inRegion(p.lon, p.lat));\n",
        "// 2026-12-15：圈外**海域**按需求3 有意保留 alpha 淡出（浅蓝溶进深蓝），\n"
        "// 所以「圈外透明」判据只取陆地样本（grid[i].blue = 水域像素）。\n"
        "const landOut = samples.filter((p, i) => !inRegion(p.lon, p.lat) && !grid[i].blue);\n",
        1, "iso-landout")

t = sub(t,
        "// 旧判据「范围外是深蓝」随之作废，换成「范围外片元完全透明」。\n",
        "// 旧判据「范围外是深蓝」随之作废，换成「范围外片元完全透明」。\n"
        "// 2026-12-15：范围外的海域按需求3 保留 alpha 淡出，故本判据只取陆地样本。\n",
        1, "iso-outside-comment")

write_text(p, t, bom, crlf)
print("patched verify_iso.mjs")
print("ALL PATCHES APPLIED")
