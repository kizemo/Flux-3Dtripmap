# -*- coding: utf-8 -*-
"""N34 round9 补丁：① 手绘路网样式（暖褐墨系 + 纸色晕圈）
                 ② 全局去掉文字投影 + 提高文字与背景的对比
                 ③ 景点手绘图标并入文字标签 + 修「随缩放漂移」

用法：py -3 -X utf8 reports/_patch_n34.py
每个替换要求「原文恰好命中一次」，命中 0 次或多次即报错退出，避免半改状态。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGED = []


CACHE = {}
ERRORS = []


def _load(path):
    if path in CACHE:
        return CACHE[path]
    p = os.path.join(ROOT, path)
    CACHE[path] = io.open(p, encoding='utf-8', newline='').read()
    return CACHE[path]


def _count(s, old):
    n = s.count(old)
    if n:
        return n, old
    o2 = old.replace('\n', '\r\n')
    if o2 != old:
        n2 = s.count(o2)
        if n2:
            return n2, o2
    return 0, old


def _apply(s, old, new):
    n, o = _count(s, old)
    if n != 1:
        return s, False
    if o != old:
        new = new.replace('\n', '\r\n')
    return s.replace(o, new), True


def patch(path, pairs, tag):
    s = _load(path)
    ok = 0
    for i, (old, new) in enumerate(pairs, 1):
        s2, done = _apply(s, old, new)
        if done:
            s = s2
            ok += 1
            continue
        n, _ = _count(s, old)
        n2, _ = _count(s, new)
        if n == 0 and n2 == 1:
            print('   (已应用，跳过) %s [%s] #%d' % (path, tag, i))
            ok += 1
            continue
        ERRORS.append('!! %s [%s] #%d 命中 %d 次 —— 原文对不上：%r' % (path, tag, i, n, old[:200]))
        continue
    CACHE[path] = s
    CHANGED.append('%s (%d/%d 处)' % (path, ok, len(pairs)))
    print('OK %s [%s] %d/%d 处' % (path, tag, ok, len(pairs)))


def append(path, block, tag):
    s = _load(path)
    if block.strip().replace('\n', '') in s.replace('\r', ''):
        print('SKIP %s [%s] 已存在' % (path, tag))
        return
    nl = '\r\n' if '\r\n' in s else '\n'
    body = block.replace('\n', nl)
    if not s.endswith(nl):
        s += nl
    s += body
    CACHE[path] = s
    CHANGED.append('%s (追加)' % path)
    print('OK %s [%s] 追加' % (path, tag))


def flush():
    if ERRORS:
        print('')
        print('!!! 以下替换原文对不上，未写入任何文件：')
        for e in ERRORS:
            print(e)
        sys.exit(1)
    for path, s in CACHE.items():
        p = os.path.join(ROOT, path)
        io.open(p, 'w', encoding='utf-8', newline='').write(s)
        print('WRITE %s' % path)


# =====================================================================
# ① shared/app.js —— 手绘路网：配色统一 + 纸色晕圈
# =====================================================================
patch('shared/app.js', [
(
"""const SKETCH_ROAD_STYLE = {             // N30：手绘视图路网配色（奶油色描边 + 深棕墨芯；rail/hsr/trail 沿用原色）
  // N30 五轮：线宽整体收细（手绘路网只留骨干，不抢纸面）
  motorway:  { color: '#4a2c10', color2: '#fff3d4', w: 2.3, double: true },
  trunk:     { color: '#6b4420', w: 1.25 },
  primary:   { color: '#2e1d0e', w: 0.95 },
  secondary: { color: '#a07a52', w: 0.8 },
  tertiary:  { color: '#8c6b48', w: 0.62 },
  minor:     { color: '#7a5c3c', w: 0.5 },
  rail:      { color: '#8a5a2b', color2: '#f3e6c8', w: 1.9, double: true },
  hsr:       { color: '#a83a2a', color2: '#f8e7c8', w: 2.3, double: true },
  trail:     { color: '#1f5a34', color2: '#9be8ae', w: 2.0, double: true }
};""",
"""// N34：手绘视图路网配色 —— 统一收进「暖褐墨系」，并给每条路加一圈纸色晕圈（SKETCH_ROAD_HALO_*）。
//   背景：N33 的手绘路网里高铁是亮红、徒步线是荧光绿，与羊皮纸 + 墨线的整体观感不匹配；
//   现在全部换成棕 / 砖红 / 墨绿的墨色，靠「墨线 + 纸色晕圈」的手绘质感区分层级。
const SKETCH_ROAD_STYLE = {
  // N30 五轮：线宽整体收细（手绘路网只留骨干，不抢纸面）
  motorway:  { color: '#3f2611', color2: '#fff3d4', w: 2.3, double: true },   // 门禁 D1 锁定芯色 #fff3d4
  trunk:     { color: '#5c3a1c', w: 1.25 },
  primary:   { color: '#4a3018', w: 0.95 },
  secondary: { color: '#a07a52', w: 0.8 },
  tertiary:  { color: '#8c6b48', w: 0.62 },
  minor:     { color: '#7a5c3c', w: 0.5 },
  rail:      { color: '#5c3c1c', color2: '#f0e2c2', w: 1.9, double: true },
  hsr:       { color: '#8c3327', color2: '#f6e0c6', w: 2.3, double: true },
  trail:     { color: '#2f5232', color2: '#cfe0c2', w: 2.0, double: true }
};
// N34：手绘路网的「纸色晕圈」—— 墨线外再描一圈浅纸色，深色山体 / 赭黄平原上都读得出墨线
const SKETCH_ROAD_HALO_PX = 1.6;          // 晕圈宽度（CSS px，随镜头距离收放）
const SKETCH_ROAD_HALO_COLOR = '#f7eed4'; // 晕圈颜色 = 羊皮纸色"""
),
(
"""      uDouble: { value: 0 }, uW: { value: st.w }, uOpacity: { value: 0.96 }, uFade: { value: 1 },
      // N31：手绘墨线抖动（uSketch>0.5 生效；地图 / 卫星模式 uSketch=0 ⇒ 像素零改动）""",
"""      uDouble: { value: 0 }, uW: { value: st.w }, uOpacity: { value: 0.96 }, uFade: { value: 1 },
      // N34：手绘路网的纸色晕圈（uHalo=0 ⇒ 与旧版像素完全一致；地图 / 卫星模式恒为 0）
      uHalo: { value: state.mapMode === 'sketch' ? 1 : 0 }, uHaloPx: { value: 0 },
      uHaloColor: { value: new THREE.Color(SKETCH_ROAD_HALO_COLOR) },
      // N31：手绘墨线抖动（uSketch>0.5 生效；地图 / 卫星模式 uSketch=0 ⇒ 像素零改动）"""
),
(
"""      uniform float uSketch; uniform float uWobblePx; uniform float uWobbleLenPx;
      varying vec2 vUv; varying float vEdge;""",
"""      uniform float uSketch; uniform float uWobblePx; uniform float uWobbleLenPx;
      uniform float uHalo; uniform float uHaloPx;
      varying vec2 vUv; varying float vEdge; varying float vInkR;"""
),
(
"""        vec2 offPx = nrm * (aOff.z * uW * uRoadPx * miter * wVar);      // 半宽（设备像素；N31 手绘模式线宽起伏）
        c0.xy += offPx / (uViewport * 0.5) * c0.w;""",
"""        // N34：墨芯半宽 + 纸色晕圈（uHalo=0 ⇒ 全宽 = 墨芯宽 ⇒ 像素与旧版完全一致）
        float inkHalf = abs(aOff.z) * uW * uRoadPx * miter * wVar;     // 墨芯半宽（设备像素）
        float haloPx = uHalo * uHaloPx;                                 // 晕圈宽度（设备像素）
        float fullHalf = inkHalf + haloPx;
        vInkR = inkHalf / max(fullHalf, 1e-4);                          // 墨芯边缘在全宽中的归一位置
        vec2 offPx = nrm * (aOff.z * fullHalf);
        c0.xy += offPx / (uViewport * 0.5) * c0.w;"""
),
(
"""        float pullW = pxSize * cotP * (uW * uRoadPx) * 1.3 + 0.0006 * ze;""",
"""        float pullW = pxSize * cotP * (uW * uRoadPx + haloPx) * 1.3 + 0.0006 * ze;"""
),
(
"""      uniform float uOpacity; uniform float uDouble; uniform float uFade;
      varying vec2 vUv; varying float vEdge;
      void main(){""",
"""      uniform float uOpacity; uniform float uDouble; uniform float uFade;
      uniform float uHalo; uniform vec3 uHaloColor;
      varying vec2 vUv; varying float vEdge; varying float vInkR;
      void main(){"""
),
(
"""        float e = abs(vEdge);
        // 单线：外缘 0.62→1.0 羽化；双线（uDouble=1）：外缘更硬，中间 0.36 以内换成浅色芯。
        float core = 1.0 - smoothstep(mix(0.62, 0.82, uDouble), 1.0, e);
        float inner = uDouble * (1.0 - smoothstep(0.26, 0.36, e));
        float a = uOpacity * uFade * core * (1.0 - m);
        if (a < 0.02) discard;
        gl_FragColor = vec4(mix(uColor, uColor2, inner), a);""",
"""        float e = abs(vEdge);
        // N34：eInk = 以「墨芯半宽」为单位的归一距离 —— 加了晕圈之后墨芯本身的观感不变
        float eInk = e / max(vInkR, 1e-4);
        // 单线：外缘 0.62→1.0 羽化；双线（uDouble=1）：外缘更硬，中间 0.36 以内换成浅色芯。
        float core = 1.0 - smoothstep(mix(0.62, 0.82, uDouble), 1.0, eInk);
        float inner = uDouble * (1.0 - smoothstep(0.26, 0.36, eInk));
        float inkA = uOpacity * uFade * core * (1.0 - m);
        // N34：纸色晕圈 —— 墨芯之外的一圈浅纸底（深色山体上把墨线衬出来；uHalo=0 ⇒ 恒为 0）
        float band = step(vInkR, e) * (1.0 - smoothstep(0.88, 1.0, e));
        float haloA = uHalo * uOpacity * uFade * band * 0.62 * (1.0 - m);
        float a = inkA + haloA * (1.0 - inkA);
        if (a < 0.02) discard;
        vec3 col = (mix(uColor, uColor2, inner) * inkA + uHaloColor * haloA * (1.0 - inkA)) / max(a, 1e-4);
        gl_FragColor = vec4(col, a);"""
),
(
"""    if (m.uniforms.uSketch) m.uniforms.uSketch.value = sketchOn ? 1 : 0;   // N31：手绘墨线抖动开关""",
"""    if (m.uniforms.uSketch) m.uniforms.uSketch.value = sketchOn ? 1 : 0;   // N31：手绘墨线抖动开关
    // N34：纸色晕圈开关（地图 / 卫星模式 uHalo=0 ⇒ 像素与旧版完全一致）
    if (m.uniforms.uHalo) m.uniforms.uHalo.value = sketchOn ? 1 : 0;
    if (m.uniforms.uHaloColor) m.uniforms.uHaloColor.value.set(SKETCH_ROAD_HALO_COLOR);"""
),
(
"""  const roadPx = ROAD_MIN_HALF_PX * renderer.getPixelRatio() * roadZoom;
  const hwFloor = ROAD_MIN_HALF_PX_FLOOR * renderer.getPixelRatio();""",
"""  const roadPx = ROAD_MIN_HALF_PX * renderer.getPixelRatio() * roadZoom;
  const hwFloor = ROAD_MIN_HALF_PX_FLOOR * renderer.getPixelRatio();
  // N34：手绘路网的纸色晕圈宽度（设备像素）—— 只在手绘模式开启；其余模式 uHalo=0 ⇒ 像素零改动
  const haloPx = state.mapMode === 'sketch'
    ? Math.max(0.7, SKETCH_ROAD_HALO_PX * roadZoom) * renderer.getPixelRatio() : 0;
  roadMatList.forEach(m => {
    const u = m.uniforms;
    if (u.uHaloPx) { u.uHaloPx.value = haloPx; u.uHalo.value = haloPx > 0 ? 1 : 0; }
  });"""
),
], 'roads')

# =====================================================================
# ③ shared/app.js —— 景点图标并入标签 + 修缩放漂移
# =====================================================================
patch('shared/app.js', [
(
"""const SPOT_ICON_PX = 54;                     // 图标屏幕高度（CSS px）：任何缩放下大小一致（画布 72px 内有效绘制约 60%）
const SPOT_ICON_DY = 12;                    // 图标相对锚点下移（避开上方的文字标签）
// N33：手绘图标的「渐进显示 + 密度控制」参数
const ICON_MIN_GAP = 74;      // 图标之间的最小屏幕间距（px）—— 防止图标互相压叠""",
"""const SPOT_ICON_PX = 36;                     // N34：并入标签后图标尺寸收细（原 54）；任何缩放下大小一致
// N34：图标不再独立定位 —— 放进景点标签 DOM 内，位置由标签统一决定 ⇒ 缩放时不会漂移
//   iconOffX()：标签左边框 → 图标中心的水平距离（边框 1px / 手绘 1.5px + 内边距 8px + 图标半宽 18px）
function iconOffX() { return 8 + SPOT_ICON_PX / 2 + (state.mapMode === 'sketch' ? 1.5 : 1); }
// N33：手绘图标的「渐进显示 + 密度控制」参数
const ICON_MIN_GAP = 78;      // 图标之间的最小屏幕间距（px）—— 防止图标互相压叠（N34：74 → 78，给标签取整留余量）"""
),
(
"""const spotIconSprites = {};                   // spotId -> THREE.Sprite
const spotIconWorld = {};                     // spotId -> {x,y,z} 世界坐标
const fiveAPins = [];                         // 5A 图钉（地市视图内用图标替代原图钉）
const spotIconGroup = new THREE.Group(); scene.add(spotIconGroup);   // 图标独立图层（不随图钉组隐藏）
const spotIconEls = {};                     // spotId -> DOM <img>（与标签同一套定位逻辑，最可靠）""",
"""const spotIconWorld = {};                     // spotId -> {x,y,z} 世界坐标（N34：并入标签后仍用它算屏幕落点）
const fiveAPins = [];                         // 5A 图钉（地市视图内用图标替代原图钉）
const spotIconEls = {};                     // spotId -> DOM <img>（N34：直接放进对应景点的标签 DOM 内）"""
),
(
"""function buildSpotIcons() {
  const icons = SPOTICONS.icons || {};
  if (!fiveAPins.length) pins.forEach(p => { if (p.spot && p.spot.level === '5A') fiveAPins.push(p); });
  pins.forEach(p => {
    if (!p || !p.spot || p.spot.level !== '5A') return;
    if (spotIconSprites[p.spot.id]) return;
    const uri = icons[p.spot.id];
    if (!uri) return;
    const img = new Image();
    img.onload = () => {
      try {
        const tex = new THREE.Texture(img);
        tex.needsUpdate = true;
        const spr = new THREE.Sprite(new THREE.SpriteMaterial({
          map: tex, transparent: true, depthWrite: false, depthTest: false
        }));
        const wp = p.world || { x: 0, y: 0, z: 0 };
        spr.position.set(wp.x, wp.y, wp.z + 0.28);      // 贴地摆放（单位 = km；z = 高程轴）
        // N32：连同 pin 一起记下来 —— 图标层要按 pin 的区域过滤决定显隐
        spotIconWorld[p.spot.id] = { x: wp.x, y: wp.y, z: wp.z, pin: p };
        const el = document.createElement('img');
        el.className = 'spoticon';
        el.width = SPOT_ICON_PX; el.height = SPOT_ICON_PX;
        el.style.width = SPOT_ICON_PX + 'px'; el.style.height = SPOT_ICON_PX + 'px';
        el.alt = '';
        el.src = uri;
        el.style.display = 'none';
        el.style.position = 'absolute';
        el.style.left = '0'; el.style.top = '0';
        el.style.pointerEvents = 'none';
        spotIconHost.appendChild(el);
        spotIconEls[p.spot.id] = el;
        spotIconGroup.add(spr);
        spr.renderOrder = 940;
        spr.visible = false;
        p.iconSpr = spr;
        spotIconSprites[p.spot.id] = spr;
      } catch (_) {}
    };
    img.onerror = () => {};
    img.src = uri;
  });
}""",
"""function buildSpotIcons() {
  const icons = SPOTICONS.icons || {};
  if (!fiveAPins.length) pins.forEach(p => { if (p.spot && p.spot.level === '5A') fiveAPins.push(p); });
  pins.forEach(p => {
    if (!p || !p.spot || p.spot.level !== '5A') return;
    if (spotIconEls[p.spot.id]) return;
    const uri = icons[p.spot.id];
    if (!uri) return;
    const img = new Image();
    img.onload = () => {
      try {
        const wp = p.world || { x: 0, y: 0, z: 0 };
        // N32：连同 pin 一起记下来 —— 图标层要按 pin 的区域过滤决定显隐
        spotIconWorld[p.spot.id] = { x: wp.x, y: wp.y, z: wp.z, pin: p };
        // N34：图标不再做成独立的 3D 精灵（会和 DOM 图标重影），也不再独立定位 ——
        //   直接放进该景点的标签 DOM，由标签统一摆位 ⇒ 图标与文字是同一个整体，缩放时不可能漂移。
        const el = document.createElement('img');
        el.className = 'spoticon';
        el.width = SPOT_ICON_PX; el.height = SPOT_ICON_PX;
        el.style.width = SPOT_ICON_PX + 'px'; el.style.height = SPOT_ICON_PX + 'px';
        el.alt = '';
        el.src = uri;
        el.style.display = 'none';
        el.style.pointerEvents = 'none';
        el.dataset.spot = p.spot.id;
        spotIconEls[p.spot.id] = el;
      } catch (_) {}
    };
    img.onerror = () => {};
    img.src = uri;
  });
}"""
),
(
"""/* N31：图标图层逐帧更新（可见性 / 屏幕恒定尺寸 / 地市视图内隐藏 5A 原图钉） */
function updateSpotIcons() {
  const cityOn = !!state.cityView;
  const vh = VIEW_H || window.innerHeight, vw = VIEW_W || window.innerWidth;
  if (!cityOn) {
    if (spotIconsHidden) return;
    for (const id in spotIconSprites) spotIconSprites[id].visible = false;
    for (const id in spotIconEls) spotIconEls[id].style.display = 'none';
    for (const p of fiveAPins) {
      if (p.head) p.head.visible = true;
      if (p.cone) p.cone.visible = true;
      if (p.headInk) p.headInk.visible = state.mapMode === 'sketch';
      if (p.coneInk) p.coneInk.visible = state.mapMode === 'sketch';
    }
    spotIconsHidden = true;
    return;
  }
  spotIconsHidden = false;
  const k2 = 2 * Math.tan(camera.fov * Math.PI / 360) / Math.max(vh, 1);
  // ---- N33：图标渐进显示 + 密度控制 ----""",
"""/* N31：图标图层逐帧更新（可见性 / 屏幕恒定尺寸 / 地市视图内隐藏 5A 原图钉）
   N34：图标与文字标签合并成一个 DOM 整体 —— 本函数只决定「选哪几个图标」，
        落位交给标签避让算法（tick()）⇒ 图标不再单独定位，缩放时不会漂移。 */
function updateSpotIcons() {
  const cityOn = !!state.cityView;
  const vh = VIEW_H || window.innerHeight, vw = VIEW_W || window.innerWidth;
  // N34：图标归位（隐藏 + 从标签里摘掉）
  const clearIcon = (id) => {
    const el = spotIconEls[id], pin = spotIconWorld[id] && spotIconWorld[id].pin;
    if (el) el.style.display = 'none';
    if (pin) {
      pin.iconOn = false; pin.iconAnchor = null;
      if (pin.label) { pin.label.classList.remove('hascr'); pin.label._dirty = true; }
    }
  };
  if (!cityOn) {
    if (spotIconsHidden) return;
    for (const id in spotIconEls) clearIcon(id);
    for (const p of fiveAPins) {
      if (p.head) p.head.visible = true;
      if (p.cone) p.cone.visible = true;
      if (p.headInk) p.headInk.visible = state.mapMode === 'sketch';
      if (p.coneInk) p.coneInk.visible = state.mapMode === 'sketch';
    }
    spotIconsHidden = true;
    return;
  }
  spotIconsHidden = false;
  // ---- N33：图标渐进显示 + 密度控制 ----"""
),
(
"""    const pin = w.pin;
    const inRegion = pin ? (viewHit(pin.spot) && !pin.hidden) : true;
    const on = inRegion && scr.z < 1 && scr.x > -60 && scr.x < vw + 60 && scr.y > -60 && scr.y < vh + 60;
    cands.push({ id: id, s: s, w: w, scr: scr, pin: pin, on: on, pr: (rankOf[id] !== undefined ? rankOf[id] : 9999) });""",
"""    const pin = w.pin;
    const inRegion = pin ? (viewHit(pin.spot) && !pin.hidden) : true;
    // N34：只在图钉确实可见（过了等级闸门、在屏内）时才配图标 —— 否则景点会「图钉没了图标也没了」
    const on = inRegion && (!pin || pin.screen.vis) && scr.z < 1 &&
      scr.x > -60 && scr.x < vw + 60 && scr.y > -60 && scr.y < vh + 60;
    cands.push({ id: id, w: w, scr: scr, pin: pin, on: on, pr: (rankOf[id] !== undefined ? rankOf[id] : 9999) });"""
),
(
"""  const cands = [];
  for (const id in spotIconSprites) {
    const s = spotIconSprites[id], w = spotIconWorld[id];
    if (!w) continue;""",
"""  const cands = [];
  for (const id in spotIconEls) {
    const w = spotIconWorld[id];
    if (!w) continue;"""
),
(
"""  // N33：摆位判据 —— ① 同屏数量上限（随放大放宽）② 图标之间最小间距 ③ 不压住别的景点标签
  //   dyOf：自己的标签在下方 ⇒ 图标改放到上方；否则压在锚点略下方
  const dyOf = c => (c.pin && c.pin.lmode === 'down') ? -(SPOT_ICON_PX / 2 + 16) : SPOT_ICON_DY;
  // 标签重叠数（用于「放宽时优先挑最不压标签的那个」）
  const labelHits = (c) => {
    if (!c.pin) return 0;
    const dy0 = dyOf(c);
    const bx = c.scr.x - SPOT_ICON_PX / 2, by = c.scr.y - SPOT_ICON_PX / 2 + dy0;""",
"""  // N33：摆位判据 —— ① 同屏数量上限（随放大放宽）② 图标之间最小间距 ③ 不压住别的景点标签
  //   N34：图标已并进标签，判据改为「图标所在位置会不会压到别的景点标签」
  const labelHits = (c) => {
    if (!c.pin) return 0;
    const bx = c.scr.x - SPOT_ICON_PX / 2, by = c.scr.y - SPOT_ICON_PX / 2;"""
),
(
"""  const place = (c) => {
    const dy0 = dyOf(c);
    c.s.visible = true;
    const el = spotIconEls[c.id];
    if (el) {
      el.style.display = 'block';
      el.style.transform = 'translate(' + (c.scr.x - SPOT_ICON_PX / 2) + 'px,' + (c.scr.y - SPOT_ICON_PX / 2 + dy0) + 'px)';
    }
    const dv = camera.position.distanceTo(tmpIconVec.set(c.w.x, c.w.y, c.w.z));
    const si = SPOT_ICON_PX * k2 * dv;
    c.s.scale.set(si, si, 1);
    placed.push({ x: c.scr.x, y: c.scr.y });
    shown++;
    ICON_STATE.shown = shown;
  };
  // 先把所有候选清零，再分两轮摆位
  for (const c of cands) {
    c.s.visible = false;
    const el = spotIconEls[c.id];
    if (el) el.style.display = 'none';
  }""",
"""  // N34：选中图标 ⇒ 把它塞进对应景点的标签 DOM（图标成为标签的一部分，落位由标签算法接管）
  const place = (c) => {
    const el = spotIconEls[c.id], pin = c.pin;
    if (el && pin && pin.label) {
      if (el.parentNode !== pin.label) pin.label.insertBefore(el, pin.label.firstChild);
      el.style.display = 'block';
      pin.iconOn = true;
      pin.iconAnchor = { x: c.scr.x, y: c.scr.y };   // 锚在景点地面点 ⇒ 缩放时不漂
      pin.label.classList.add('hascr');
      pin.label._dirty = true;
    }
    placed.push({ x: c.scr.x, y: c.scr.y });
    shown++;
    ICON_STATE.shown = shown;
  };
  // 先把所有候选清零，再分两轮摆位
  for (const c of cands) clearIcon(c.id);"""
),
(
"""  for (const p of fiveAPins) {
    const el = p.spot ? spotIconEls[p.spot.id] : null;
    const byIcon = !!(el && el.style.display === 'block');""",
"""  for (const p of fiveAPins) {
    const el = p.spot ? spotIconEls[p.spot.id] : null;
    const byIcon = !!(el && el.style.display !== 'none');"""
),
(
"""function placeLabelMode(el, x, y, mode) {
  const moving = isCamMoving();
  const lw = el._w, lh = el._h;
  let ax = x, ay = y - 14, ox = Math.round(lw / 2), oy = lh;
  if (mode === 'down') { ay = y + 14; oy = 0; }
  else if (mode === 'right') { ax = x + 12; ox = 0; oy = Math.round(lh / 2); }
  else if (mode === 'left') { ax = x - 12; ox = lw; oy = Math.round(lh / 2); }
  const tx = moving ? ax : Math.round(ax), ty = moving ? ay : Math.round(ay);
  el.style.transform = `translate3d(${tx - ox}px,${ty - oy}px,0)` + skRot(el);
}""",
"""function placeLabelMode(el, x, y, mode) {
  const moving = isCamMoving();
  const lw = el._w, lh = el._h;
  let ax = x, ay = y - 14, ox = Math.round(lw / 2), oy = lh;
  if (mode === 'down') { ay = y + 14; oy = 0; }
  else if (mode === 'right') { ax = x + 12; ox = 0; oy = Math.round(lh / 2); }
  else if (mode === 'left') { ax = x - 12; ox = lw; oy = Math.round(lh / 2); }
  const tx = moving ? ax : Math.round(ax), ty = moving ? ay : Math.round(ay);
  el.style.transform = `translate3d(${tx - ox}px,${ty - oy}px,0)` + skRot(el);
}
// N34：带图标标签的落位 —— 直接给标签左边框的左上角（图标中心钉在景点地面点上）
function placeLabelBox(el, left, top) {
  const moving = isCamMoving();
  const lx = moving ? left : Math.round(left), ty = moving ? top : Math.round(top);
  el.style.transform = `translate3d(${lx}px,${ty}px,0)` + skRot(el);
}"""
),
(
"""    pinBoxes.push([s.x, s.y, r]);""",
"""    pinBoxes.push([s.x, s.y, r, p]);   // N34：带上 pin 引用 —— 带图标的景点 3D 图钉已隐藏，占位圆作废"""
),
(
"""    el.classList.toggle('lvlonly', !nameOn && !!p.lv);
    el.style.zIndex = act ? 900 : LV_Z[lvRank(p.spot)];   // 需求 5；悬停由 CSS !important 压过本行（需求 6）""",
"""    el.classList.toggle('lvlonly', !nameOn && !!p.lv);
    el.classList.remove('icononly');                    // N34：先恢复成完整标签再量尺寸（降级态是上一帧留下的）
    el.style.zIndex = act ? 900 : LV_Z[lvRank(p.spot)];   // 需求 5；悬停由 CSS !important 压过本行（需求 6）"""
),
(
"""  const boxes = isoBoxes.slice().concat(pinBoxes.map(b => [b[0] - b[2], b[1] - b[2], b[0] + b[2], b[1] + b[2]]));
  const LBL_GAP = 2;
  cand.forEach(p => {
    if (p.hideLbl) return;
    const el = p.label, lw = el._w, lh = el._h, x = p.screen.x, y = p.screen.y;
    const tries = [
      ['up',    x - lw / 2,  y - 14 - lh, x + lw / 2,  y - 14],
      ['down',  x - lw / 2,  y + 14,      x + lw / 2,  y + 14 + lh],
      ['right', x + 12,      y - lh / 2,  x + 12 + lw, y + lh / 2],
      ['left',  x - 12 - lw, y - lh / 2,  x - 12,      y + lh / 2]
    ];
    let hit = null;
    for (let i = 0; i < tries.length && !hit; i++) {
      const b = tries[i];
      let clash = false;
      for (let k = 0; k < boxes.length && !clash; k++) {
        const o = boxes[k];
        if (b[3] + LBL_GAP > o[1] && b[1] - LBL_GAP < o[3] && b[4] + LBL_GAP > o[2] && b[2] - LBL_GAP < o[0]) clash = true;
      }
      if (!clash) hit = b;
    }
    if (!hit) { hideLabel(el); p.lbox = null; p.lmode = null; return; }
    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];
    boxes.push(p.lbox);
    el.style.display = 'block';
    el.style.opacity = p.spot.id === state.active ? '1' : '0.92';
    placeLabelMode(el, x, y, hit[0]);
  });""",
"""  // N34：图标标签（图标 + 文字合成一体）只避让「已放好的标签 + 山名 / 水系注记」，
  //   不避让 3D 图钉的占位圆 —— 否则密集地市视图里图标标签永远放不下、只剩裸图标。
  const boxes = isoBoxes.slice();
  const boxesI = isoBoxes.slice();
  pinBoxes.forEach(b => {
    if (b[3] && b[3].iconOn) return;                    // 带图标的景点：3D 图钉已隐藏，占位圆作废
    boxes.push([b[0] - b[2], b[1] - b[2], b[0] + b[2], b[1] + b[2]]);
  });
  const LBL_GAP = 2;
  const clashOf = (b, list) => {
    for (let k = 0; k < list.length; k++) {
      const o = list[k];
      if (b[3] + LBL_GAP > o[1] && b[1] - LBL_GAP < o[3] && b[4] + LBL_GAP > o[2] && b[2] - LBL_GAP < o[0]) return true;
    }
    return false;
  };
  cand.forEach(p => {
    if (p.hideLbl) return;
    const el = p.label, lw = el._w, lh = el._h;
    const iconOn = !!(p.iconOn && p.iconAnchor);
    // N34：带图标的标签锚在「景点地面点」而不是图钉顶 ⇒ 图标不会随缩放上下漂移
    const x = iconOn ? p.iconAnchor.x : p.screen.x;
    const y = iconOn ? p.iconAnchor.y : p.screen.y;
    let hit = null;
    if (iconOn) {
      // 图标在左、文字在右：图标中心正好落在景点地面点上
      const off = iconOffX();
      const b = ['icon', x - off, y - lh / 2, x - off + lw, y + lh / 2];
      if (!clashOf(b, boxesI)) hit = b;
    } else {
      const tries = [
        ['up',    x - lw / 2,  y - 14 - lh, x + lw / 2,  y - 14],
        ['down',  x - lw / 2,  y + 14,      x + lw / 2,  y + 14 + lh],
        ['right', x + 12,      y - lh / 2,  x + 12 + lw, y + lh / 2],
        ['left',  x - 12 - lw, y - lh / 2,  x - 12,      y + lh / 2]
      ];
      for (let i = 0; i < tries.length && !hit; i++) {
        const b = tries[i];
        if (!clashOf(b, boxes)) hit = b;
      }
    }
    if (!hit) {
      // N34：带图标的标签放不下 ⇒ 降级成「只留图标」（图标仍钉在景点地面点上，信息不丢）
      if (iconOn) {
        el.classList.add('icononly');
        el._cls = el.className; el._dirty = false;
        el._w = el.offsetWidth; el._h = el.offsetHeight;
        const bw = el._w, bh = el._h;
        const b = [x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2];
        p.lbox = [b[0], b[1], b[2], b[3]]; p.lmode = 'icononly';
        boxes.push(p.lbox); boxesI.push(p.lbox);
        el.style.display = 'block';
        el.style.opacity = p.spot.id === state.active ? '1' : '0.92';
        placeLabelBox(el, b[0], b[1]);
        return;
      }
      hideLabel(el); p.lbox = null; p.lmode = null; return;
    }
    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];
    boxes.push(p.lbox); boxesI.push(p.lbox);
    el.style.display = 'block';
    el.style.opacity = p.spot.id === state.active ? '1' : '0.92';
    if (iconOn) placeLabelBox(el, hit[1], hit[2]);
    else placeLabelMode(el, x, y, hit[0]);
  });"""
),
(
"""        sprites: () => Object.keys(spotIconSprites).length,""",
"""        sprites: () => Object.keys(spotIconEls).length,      // N34：图标改为 DOM（并入标签），此处统计已登记的图标数"""
),
(
"""        visible: () => Object.keys(spotIconEls).filter(id => spotIconEls[id].style.display === 'block').length,""",
"""        visible: () => Object.keys(spotIconEls).filter(id => {
          const e = spotIconEls[id];
          return e.style.display !== 'none' && (!e.parentNode || e.parentNode.style.display !== 'none');
        }).length,"""
),
(
"""        spriteVisible: () => pins.filter(p => p.iconSpr && p.iconSpr.visible && p.g.visible && p.screen.vis).length,""",
"""        spriteVisible: () => pins.filter(p => p.iconOn && p.g.visible && p.screen.vis).length,"""
),
(
"""          pins.forEach(p => {
            if (!p.iconSpr) return;
            out.withIcon++;
            if (p.screen.vis) {
              out.screenIcons++;
              if (p.spot.level === '5A') out.fiveAOnScreen++;
              if (out.onScreen.length < 12) out.onScreen.push({
                id: p.spot.id, name: p.spot.name, level: p.spot.level, gvis: p.g.visible,
                svis: p.screen.vis, iconVis: p.iconSpr.visible, scale: p.iconSpr.scale.x,
                sx: p.screen.x, sy: p.screen.y
              });
            }
          });""",
"""          pins.forEach(p => {
            if (!p.spot || p.spot.level !== '5A' || !spotIconEls[p.spot.id]) return;
            out.withIcon++;
            if (p.screen.vis) {
              out.screenIcons++;
              if (p.spot.level === '5A') out.fiveAOnScreen++;
              if (out.onScreen.length < 12) out.onScreen.push({
                id: p.spot.id, name: p.spot.name, level: p.spot.level, gvis: p.g.visible,
                svis: p.screen.vis, iconVis: !!p.iconOn,
                sx: p.screen.x, sy: p.screen.y
              });
            }
          });"""
),
], 'icons')

# =====================================================================
# ② shared/app.css —— 去掉文字投影 + 提高对比
# =====================================================================
patch('shared/app.css', [
(
""".lbl{position:absolute;left:0;top:0;transform:translate3d(-50%,-50%,0);white-space:nowrap;
  font-size:12px;padding:2px 8px;border-radius:20px;background:rgba(9,20,32,.74);border:1px solid rgba(255,255,255,.2);
  color:#e8f1f8;pointer-events:auto;cursor:pointer;transform-origin:center;will-change:transform,opacity;
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility;
  text-shadow:0 1px 3px rgba(0,0,0,.85)}""",
"""/* N34：文字不再用投影（text-shadow）—— 改成「实底 + 强描边」，靠底色/字色的对比度提可读性 */
.lbl{position:absolute;left:0;top:0;transform:translate3d(-50%,-50%,0);white-space:nowrap;
  font-size:12px;padding:2px 8px;border-radius:20px;background:rgba(9,20,32,.88);border:1px solid rgba(255,255,255,.28);
  color:#e8f1f8;pointer-events:auto;cursor:pointer;transform-origin:center;will-change:transform,opacity;
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}"""
),
(
""".lbl.act{font-size:12.5px;font-weight:700;background:rgba(244,162,97,.95);color:#1a1005;
  border-color:#ffd9ae;box-shadow:0 0 16px rgba(244,162,97,.75);z-index:5}""",
""".lbl.act{font-size:12.5px;font-weight:700;background:rgba(244,162,97,.95);color:#1a1005;
  border-color:#ffd9ae;border-width:2px;z-index:5}"""
),
(
""".lbl.peak{font-size:10px;color:#ffd9ae;background:rgba(26,16,6,.74);border-color:rgba(255,200,140,.45);padding:1px 6px}""",
""".lbl.peak{font-size:10px;color:#ffd9ae;background:rgba(26,16,6,.92);border-color:rgba(255,200,140,.6);padding:1px 6px}"""
),
(
""".lbl.peakname{font-size:12px;font-weight:700;color:#eaffd8;background:rgba(6,26,14,.92);border-color:rgba(150,220,140,.62);padding:2px 8px;letter-spacing:.5px;box-shadow:0 0 10px rgba(18,58,28,.45);pointer-events:auto;cursor:default}""",
""".lbl.peakname{font-size:12px;font-weight:700;color:#eaffd8;background:rgba(6,26,14,.95);border-color:rgba(150,220,140,.75);padding:2px 8px;letter-spacing:.5px;pointer-events:auto;cursor:default}"""
),
(
""".lbl.peakname.range{font-size:13px;letter-spacing:2px;padding:3px 10px;background:rgba(10,38,22,.94);border-color:rgba(190,236,150,.8);box-shadow:0 0 12px rgba(18,58,28,.55)}""",
""".lbl.peakname.range{font-size:13px;letter-spacing:2px;padding:3px 10px;background:rgba(10,38,22,.96);border-color:rgba(190,236,150,.9)}"""
),
(
""".lbl.peakname:hover{background:rgba(12,48,24,.96);border-color:rgba(196,255,180,.92);box-shadow:0 0 18px rgba(120,220,130,.6);z-index:999!important}""",
""".lbl.peakname:hover{background:rgba(12,48,24,.96);border-color:rgba(196,255,180,.92);z-index:999!important}"""
),
(
""".lbl.peakname.pkhover{background:rgba(12,48,24,.96);border-color:rgba(196,255,180,.92);box-shadow:0 0 18px rgba(120,220,130,.6);z-index:999!important}""",
""".lbl.peakname.pkhover{background:rgba(12,48,24,.96);border-color:rgba(196,255,180,.92);z-index:999!important}"""
),
(
""".lbl.watername.lake{color:#eaf9ff;background:rgba(16,104,152,.9);border-color:rgba(150,228,255,.8);box-shadow:0 0 12px rgba(56,189,248,.5)}
.lbl.watername.river{color:#d8f2ff;background:rgba(12,74,130,.86);border-color:rgba(118,205,255,.66);box-shadow:0 0 9px rgba(56,189,248,.34)}""",
""".lbl.watername.lake{color:#eaf9ff;background:rgba(8,86,134,.95);border-color:rgba(150,228,255,.85)}
.lbl.watername.river{color:#d8f2ff;background:rgba(8,62,112,.93);border-color:rgba(118,205,255,.75)}"""
),
(
""".lbl.edge{font-size:10.5px;font-weight:700;color:#241505;background:rgba(255,179,71,.95);
  border-color:#ffd9ae;box-shadow:0 0 14px rgba(255,179,71,.65);z-index:4}""",
""".lbl.edge{font-size:10.5px;font-weight:700;color:#241505;background:rgba(255,179,71,.95);
  border-color:#ffd9ae;z-index:4}"""
),
(
"""#mapNote{position:absolute;right:14px;bottom:5px;z-index:9;font-size:10px;line-height:1.25;color:rgba(214,228,242,.58);
  text-decoration:none;cursor:pointer;padding:2px 6px;border-radius:6px;white-space:nowrap;transition:.15s;
  text-shadow:0 1px 2px rgba(0,0,0,.75)}
#mapNote:hover{color:rgba(255,224,178,.92);background:rgba(8,22,36,.72)}""",
"""#mapNote{position:absolute;right:14px;bottom:5px;z-index:9;font-size:10px;line-height:1.25;color:rgba(228,238,250,.95);
  text-decoration:none;cursor:pointer;padding:2px 6px;border-radius:6px;white-space:nowrap;transition:.15s;
  background:rgba(8,22,36,.78);border:1px solid rgba(140,180,220,.28)}
#mapNote:hover{color:rgba(255,224,178,.98);background:rgba(8,22,36,.92)}"""
),
(
""".lv{display:inline-block;font-style:normal;font-weight:700;font-size:10px;line-height:14px;
  padding:0 4px;margin-right:4px;border-radius:3px;letter-spacing:.3px;vertical-align:1px;
  box-shadow:0 1px 2px rgba(0,0,0,.45)}""",
""".lv{display:inline-block;font-style:normal;font-weight:700;font-size:10px;line-height:14px;
  padding:0 4px;margin-right:4px;border-radius:3px;letter-spacing:.3px;vertical-align:1px}"""
),
(
""".lv4{background:#ff6b5e;color:#fff}""",
""".lv4{background:#c0392b;color:#fff}"""
),
(
"""  color:#3a2412;border:1.5px solid #5b3a1e;border-radius:var(--sk-r,4px);
  box-shadow:2px 3px 0 rgba(58,36,18,.6),inset 0 0 0 1px rgba(255,250,232,.45);letter-spacing:.5px;
  text-shadow:0 0 .8px rgba(58,36,18,.32)}""",
"""  color:#3a2412;border:1.5px solid #5b3a1e;border-radius:var(--sk-r,4px);
  box-shadow:inset 0 0 0 1px rgba(255,250,232,.45);letter-spacing:.5px}"""
),
(
"""body.sketch-mode .lbl.act{background:#b5651d;color:#fff7e6;border-color:#2a1606;box-shadow:2px 2px 0 rgba(42,22,6,.7)}""",
"""body.sketch-mode .lbl.act{background:#a2571a;color:#fff7e6;border-color:#2a1606}"""
),
(
"""body.sketch-mode .lbl.peakname{background:rgba(122,84,44,.95);color:#fdf3d8;border-color:#2a1606;box-shadow:1px 1px 0 rgba(42,22,6,.6)}""",
"""body.sketch-mode .lbl.peakname{background:rgba(96,64,32,.96);color:#fdf3d8;border-color:#2a1606}"""
),
(
"""body.sketch-mode .lbl.watername.lake{background:rgba(46,104,146,.9);color:#eef7ff;border-color:#123a5c;box-shadow:1px 1px 0 rgba(18,58,92,.6)}
body.sketch-mode .lbl.watername.river{background:rgba(58,118,158,.88);color:#e8f4ff;border-color:#1b466e;box-shadow:1px 1px 0 rgba(27,70,110,.55)}""",
"""body.sketch-mode .lbl.watername.lake{background:rgba(30,84,124,.95);color:#eef7ff;border-color:#123a5c}
body.sketch-mode .lbl.watername.river{background:rgba(38,96,134,.93);color:#e8f4ff;border-color:#1b466e}"""
),
(
"""body.sketch-mode .lv5{background:#b5651d;color:#fff7e6}
body.sketch-mode .lv4{background:#9c4a2a;color:#fff2e0}
body.sketch-mode .lv3{background:#3f7f82;color:#f2fbfa}""",
"""body.sketch-mode .lv5{background:#a2571a;color:#fff7e6}
body.sketch-mode .lv4{background:#9c4a2a;color:#fff2e0}
body.sketch-mode .lv3{background:#2f6a6d;color:#f2fbfa}"""
),
], 'text')

# =====================================================================
# ③ shared/app.css —— 图标并入标签的样式
# =====================================================================
append('shared/app.css', """
/* ---------- N34：景点手绘图标并入文字标签（图标 + 文字 = 一个整体） ----------
   原来图标是独立定位的 <img>（锚在景点地面点），文字标签锚在图钉顶（随缩放上下移动），
   两套定位逻辑各走各的 ⇒ 缩放时图标与文字分离（用户报的「位置漂移」）。
   现在图标直接放进 .lbl 内部：DOM 上就是同一个元素，位置由标签统一决定，不可能再分离。 */
.lbl img.spoticon{display:block;width:36px;height:36px;flex:0 0 auto;border-radius:6px;margin:0}
.lbl.hascr{display:flex;align-items:center;gap:5px;padding:2px 8px}
.lbl.hascr .lv{display:none}                    /* 已有手绘图标 ⇒ 不再重复等级徽标 */
.lbl.icononly{padding:2px}                     /* 放不下完整标签时的降级：只留图标 */
.lbl.icononly .nm,.lbl.icononly .lv{display:none}
""", 'icon-css')

# =====================================================================
# 探针口径同步（只改 DOM 定位方式，不放宽判据）
# =====================================================================
patch('reports/n33_probe.mjs', [
(
"""    const host = document.getElementById('spotIcons');
    const imgs = host ? Array.from(host.querySelectorAll('img')) : [];
    const vis = imgs.filter(e => e.style.display !== 'none');""",
"""    // N34：图标已并入景点标签 DOM（图标 + 文字 = 一个整体）⇒ 两个容器都要查
    const imgs = Array.from(document.querySelectorAll('#spotIcons img, .lbl img.spoticon'));
    const vis = imgs.filter(e => e.style.display !== 'none' && (!e.parentNode || e.parentNode.style.display !== 'none'));"""
),
], 'n33-probe')

patch('reports/n32_probe.mjs', [
(
"""    const host = document.getElementById('spotIcons');
    const imgs = host ? Array.from(host.querySelectorAll('img')) : [];
    const icons = imgs.filter(e => e.style.display !== 'none').map(e => {
      const m = /translate\\(([-\\d.]+)px,\\s*([-\\d.]+)px\\)/.exec(e.style.transform || '');
      const tx = m ? parseFloat(m[1]) : null, ty = m ? parseFloat(m[2]) : null;
      const sx = tx === null ? null : tx + 27;   // SPOT_ICON_PX/2 = 27
      const sy = ty === null ? null : ty - 15;   // -(SPOT_ICON_PX/2 - SPOT_ICON_DY) = -15""",
"""    // N34：图标已并入景点标签 DOM —— 位置改用 getBoundingClientRect（页面坐标）
    const imgs = Array.from(document.querySelectorAll('#spotIcons img, .lbl img.spoticon'));
    const icons = imgs.filter(e => e.style.display !== 'none' && (!e.parentNode || e.parentNode.style.display !== 'none')).map(e => {
      const r = e.getBoundingClientRect();
      const sx = r.width ? r.left + r.width / 2 : null;   // 图标中心（页面坐标）
      const sy = r.height ? r.top + r.height / 2 : null;"""
),
], 'n32-probe')

flush()
print('')
print('已改动:')
for c in CHANGED:
    print('  - ' + c)
