# -*- coding: utf-8 -*-
"""2026-12-15 本轮需求的定点补丁（需求 1/2/3）。

每个替换都要求「恰好命中 1 次」，否则直接报错退出 —— 避免半改半不改。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PATCHES = []


def P(rel, old, new):
    PATCHES.append((rel, old, new))


# ---------------- build/app.js ----------------
P("build/app.js",
  """    d.appendChild(document.createTextNode(p.spot.name));
""",
  """    const nm = document.createElement('span');
    nm.className = 'nm';
    nm.textContent = p.spot.name;
    d.appendChild(nm);
""")

P("build/app.js",
  """  cand.forEach(p => {                                   // 先量尺寸（必须 display:block 才量得到）
    const el = p.label, act = p.spot.id === state.active;
    el.classList.toggle('act', act);
    el.classList.toggle('tiny', !act && dist > 300);
    if (el.style.display === 'none') el.style.display = 'block';
""",
  """  // 名称闸门：镜头没放大时只显示等级徽标（4A/3A…），推近到一定倍数后才显示景区名称，
  // 免得几百个名称标签把地图糊住；等级越高，名称出现得越早。
  const NAME_GATE = [380, 380, 300, 250, 210, 210];   // 各等级出现名称的最大镜头距离 dist
  cand.forEach(p => {                                   // 先量尺寸（必须 display:block 才量得到）
    const el = p.label, act = p.spot.id === state.active;
    const nameOn = act || dist <= NAME_GATE[lvRank(p.spot)];
    el.classList.toggle('act', act);
    el.classList.toggle('tiny', !act && dist > 300);
    el.classList.toggle('lvlonly', !nameOn && !!p.lv);
    p.hideLbl = !nameOn && !p.lv;      // 无等级徽标 + 名称隐藏 = 空标签，直接不显示
    if (p.hideLbl) { hideLabel(el); return; }
    if (el.style.display === 'none') el.style.display = 'block';
""")

P("build/app.js",
  """  cand.forEach(p => {
    const el = p.label, lw = el._w, lh = el._h, x = p.screen.x, y = p.screen.y;
""",
  """  cand.forEach(p => {
    if (p.hideLbl) return;
    const el = p.label, lw = el._w, lh = el._h, x = p.screen.x, y = p.screen.y;
""")

P("build/app.js",
  """state.cur = Object.assign({}, state.cam);
state.cur.dist = state.cam.dist;
""",
  """state.cur = Object.assign({}, state.cam);
state.cur.dist = state.cam.dist;

/* ---------- 顶栏「缩放」按钮：1× = 默认视角 ---------- */
// 旧实现里顶栏那个「1×」其实是自动导览的播放速度，点它地图毫无反应 ⇒ 用户以为缩放坏了。
// 现在顶栏「缩放」按钮实时显示地图放大倍数（随滚轮/拖动变化），点击逐级放大，
// Ctrl/Shift+点击逐级缩小；导览速度单独保留在「导览 1×」上。
const ZOOM_REF = 760;                                   // 1× = 默认视角（state.cam.dist 初值）
const ZOOM_STEPS = [0.5, 1, 1.5, 2, 3, 5, 8];
const zoomRatio = () => ZOOM_REF / Math.max(1, state.cur.dist);
function fmtZoom(r) {
  const v = r >= 10 ? Math.round(r) : Math.round(r * 10) / 10;
  return (Number.isInteger(v) ? String(v) : v.toFixed(1)) + '×';
}
function syncZoomBtn() {
  const b = document.getElementById('zoomBtn');
  if (!b) return;
  const t = '缩放 ' + fmtZoom(zoomRatio());
  if (b._t !== t) { b._t = t; b.textContent = t; }
}
""")

P("build/app.js",
  """  const w = canvas.clientWidth, h = canvas.clientHeight;
  syncTopBtn();
""",
  """  const w = canvas.clientWidth, h = canvas.clientHeight;
  syncTopBtn();
  syncZoomBtn();
""")

P("build/app.js",
  """  document.getElementById('speedBtn').addEventListener('click', e => {
    state.speed = state.speed === 1 ? 2 : (state.speed === 2 ? 0.5 : 1);
    e.target.textContent = state.speed + '×';
    if (tourTimer) { clearInterval(tourTimer); tourTimer = null; if (state.playing) playTour(); }
  });
""",
  """  document.getElementById('speedBtn').addEventListener('click', e => {
    state.speed = state.speed === 1 ? 2 : (state.speed === 2 ? 0.5 : 1);
    e.currentTarget.textContent = '导览 ' + state.speed + '×';
    if (tourTimer) { clearInterval(tourTimer); tourTimer = null; if (state.playing) playTour(); }
  });
  const zoomBtn = document.getElementById('zoomBtn');
  if (zoomBtn) {
    zoomBtn.addEventListener('click', e => {
      const cur = zoomRatio();
      const down = e.ctrlKey || e.shiftKey;
      let target = down ? ZOOM_STEPS.filter(s => s < cur - 1e-6).pop()
                        : ZOOM_STEPS.find(s => s > cur + 1e-6);
      if (target === undefined) target = down ? 0.5 : 1;   // 已到最小/最大级 → 回到 1× / 0.5×
      state.cam.dist = clamp(ZOOM_REF / target, 26, 1700);
    });
    syncZoomBtn();
  }
""")

P("build/app.js",
  """        // uSea.r = 海域标记（内陆湖库为 0，保持上面的常规水色），uSea.g = 浅蓝程度 0..1。
        vec4 seaF = texture2D(uSea, vUv);
        float seaAmt = clamp(seaF.r, 0.0, 1.0) * wat * (1.0 - uSat);
""",
  """        // uSea.r = 海域标记，uSea.g = 浅蓝程度（只按离岸距离），
        // uSea.b = 开放水域标记（海 / 大湖；窄河道为 0，圈外仍随遮罩隐藏）。
        vec4 seaF = texture2D(uSea, vUv);
        float seaR = clamp(seaF.r, 0.0, 1.0);
        float seaG = clamp(seaF.g, 0.0, 1.0);
        float seaOpen = clamp(seaF.b, 0.0, 1.0);
        float seaAmt = seaR * wat * (1.0 - uSat);
""")

P("build/app.js",
  """        col = mix(col, uFog, clamp(fog, 0.0, 0.55));
        gl_FragColor = vec4(col, 1.0 - m);
""",
  """        col = mix(col, uFog, clamp(fog, 0.0, 0.55));
        // 海域不再被「5 小时范围」遮罩切成硬边：离岸越远 alpha 越低（溶进画布深蓝背景），
        // 窄河道（seaOpen=0）仍随遮罩隐藏，避免圈外冒出蓝色细线。
        float seaAlpha = seaAmt * smoothstep(0.0, 0.60, seaG) * seaOpen;
        gl_FragColor = vec4(col, max(1.0 - m, seaAlpha));
""")

# ---------------- build/app.css ----------------
P("build/app.css",
  """.lbl.tiny{font-size:11px;padding:1px 6px;opacity:.85}
""",
  """.lbl.tiny{font-size:11px;padding:1px 6px;opacity:.85}
/* 镜头没放大时只留等级徽标（4A/3A…），推近后才显示景区名称 */
.lbl.lvlonly .nm{display:none}
.lbl.lvlonly .lv{margin-right:0}
.lbl.lvlonly{padding:1px 5px}
""")

# ---------------- build/index_template.html ----------------
P("build/index_template.html",
  """    <button class="tbtn" id="speedBtn">1×</button>
""",
  """    <button class="tbtn" id="speedBtn" title="自动导览播放速度（1× / 2× / 0.5×）">导览 1×</button>
    <button class="tbtn" id="zoomBtn" title="地图缩放倍数（1× = 默认视角）。点击逐级放大，Ctrl/Shift+点击逐级缩小">缩放 1×</button>
""")

P("build/index_template.html",
  """      <b>操作：</b>左键长按拖动=平移 · Ctrl+左键 / 右键长按拖动=转水平角度（上下调俯仰）· 滚轮=缩放 · 点击图钉=详情<br>
""",
  """      <b>操作：</b>左键长按拖动=平移 · Ctrl+左键 / 右键长按拖动=转水平角度（上下调俯仰）· 滚轮=缩放 · 点击图钉=详情 ·
      顶栏「缩放」=地图放大倍数（1× 为默认视角，点击逐级放大）<br>
      <b>景区标签：</b>镜头没放大时只显示等级徽标（4A/3A…），推近后逐级显示景区名称<br>
""")

# ---------------- build/make_sea.py ----------------
P("build/make_sea.py",
  """  3. 距离变换得到两个距离（单位 km）：
       d_coast —— 到最近陆地的距离（离岸越远越深）
       d_out   —— 到「5 小时范围外」最近像素的距离（越靠近遮罩边界越深，
                  这样海域在遮罩边界处已经变成深蓝，与画布背景自然衔接）
  4. field = min(d_coast / D_COAST_KM, d_out / D_OUT_KM) ∈ [0,1]；
     着色器里 sea 色 = mix(浅蓝, 深蓝, smoothstep(field))。
  5. 输出 1/4 分辨率 RGB PNG：R = 海域标记（0/255，轻微抗锯齿），
     G = field * 255，B = 0。由 build_html.py 以 window.__SEA 注入。
""",
  """  3. 距离变换得到 d_coast（到最近陆地的距离，单位 km）；
  4. field = clip(1 - d_coast / D_COAST_KM) ∈ [0,1]（近岸浅蓝、离岸渐深）；
     另算「开放水域」标记：局部水面宽于 D_OPEN_KM（海 / 大湖），窄河道不算。
  5. 输出 1/4 分辨率 RGB PNG：R = 海域标记（0/255，轻微抗锯齿），
     G = field * 255，B = 开放水域标记。由 build_html.py 以 window.__SEA 注入。
     着色器：颜色 = mix(深蓝, 浅蓝, smoothstep(G))；alpha = smoothstep(0,0.6,G) * B
     ⇒ 海域在圈外按离岸距离淡出，溶进画布深蓝背景，没有硬边。
""")

P("build/make_sea.py",
  """D_COAST_KM = 60.0     # 离岸多远完全变成深蓝（范围内海域离岸最远约 16 km，实际由 d_out 主导）
D_OUT_KM = 14.0       # 距遮罩边界多远完全变成深蓝（保证海域在遮罩边界处已与画布深蓝同色）
""",
  """D_COAST_KM = 60.0     # 离岸多远完全变成深蓝（近岸约 15 km 为浅蓝带，之后 45 km 渐变到深蓝）
D_OPEN_KM = 2.5       # 「到岸距离」超过该值才算开放水域（海 / 大湖）；窄河道不算
""")

P("build/make_sea.py",
  """    # 浅蓝程度 L：近岸高（浅蓝）、离岸远 → 0（深蓝）、靠近遮罩边界 → 0（与画布深蓝衔接）
    light = np.minimum(1.0 - d_coast / D_COAST_KM, d_out / D_OUT_KM)
    field = np.clip(light, 0.0, 1.0)
    # 轻微平滑，避免等值线出现台阶
    field = ndimage.gaussian_filter(field, sigma=1.2)
    flag = ndimage.gaussian_filter(sea_s.astype(np.float32), sigma=0.8)

    out = np.zeros((h, w, 3), dtype=np.uint8)
    out[:, :, 0] = np.clip(flag * 255, 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(field * 255, 0, 255).astype(np.uint8)
""",
  """    # 浅蓝程度 L：只按离岸距离。
    # 2026-12-15：原来 L = min(1 - d_coast/60, d_out/14)，d_out 是「到 5 小时范围边界的距离」，
    # 而范围边界只离岸约 15 km ⇒ 圈外整片海域 L=0，海域只剩岸边一条 15 km 的浅蓝细带，
    # 紧跟着就是遮罩硬切边（这正是用户看到的生硬边界）。现在 L 只看离岸距离，
    # 「出圈」交给着色器按 L 做 alpha 淡出 ⇒ 浅蓝 → 深蓝 → 画布背景，逐级过渡。
    light = np.clip(1.0 - d_coast / D_COAST_KM, 0.0, 1.0)
    field = light
    # 轻微平滑，避免等值线出现台阶
    field = ndimage.gaussian_filter(field, sigma=1.2)
    flag = ndimage.gaussian_filter(sea_s.astype(np.float32), sigma=0.8)
    # 开放水域：局部水面足够宽（海 / 大湖）；窄河道不在其中，圈外仍随遮罩隐藏
    openw = ndimage.gaussian_filter((sea_s & (d_coast > D_OPEN_KM)).astype(np.float32), sigma=0.8)

    out = np.zeros((h, w, 3), dtype=np.uint8)
    out[:, :, 0] = np.clip(flag * 255, 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(field * 255, 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(openw * 255, 0, 255).astype(np.uint8)
""")

P("build/make_sea.py",
  """        "dCoastKm": D_COAST_KM,
        "dOutKm": D_OUT_KM,
""",
  """        "dCoastKm": D_COAST_KM,
        "dOpenKm": D_OPEN_KM,
        "openFrac": round(float((sea_s & (d_coast > D_OPEN_KM)).mean()), 4),
""")


def main():
    ok = True
    for rel, old, new in PATCHES:
        path = os.path.join(ROOT, rel)
        with io.open(path, "r", encoding="utf-8", newline="") as f:
            src = f.read()
        n = src.count(old)
        if n != 1:
            print("FAIL %-28s 命中 %d 次（应为 1）" % (rel, n))
            ok = False
            continue
        src = src.replace(old, new, 1)
        with io.open(path, "w", encoding="utf-8", newline="") as f:
            f.write(src)
        print("ok   %-28s %s" % (rel, old.strip().splitlines()[0][:60]))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
