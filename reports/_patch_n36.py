# -*- coding: utf-8 -*-
"""N36 round11 补丁（铁路斑马纹 / 顶栏铁路网按钮 / 5A 标签排版 / 省级不显示路名）。

两阶段：先在内存改完全部、所有匹配都唯一命中才统一写盘；写盘时保留各文件原有的换行风格
（app.js = LF，app.css = CRLF）。
"""
import sys

def rep(pairs, old, new, tag):
    pairs.append((old, new, tag))

# ---------------------------------------------------------------- app.js
JS = []
# N36：手绘视图铁路（SKETCH_ROAD_STYLE 的 rail / hsr 两行）改斑马纹 —— 由 reports/_patch_n36b.py
#      用行级正则处理（整段精确匹配在这份文件上不稳定）。

rep(JS,
"""      uDouble: { value: 0 }, uW: { value: st.w }, uOpacity: { value: 0.96 }, uFade: { value: 1 },
""",
"""      uDouble: { value: 0 }, uW: { value: st.w }, uOpacity: { value: 0.96 }, uFade: { value: 1 },
      // N36：铁路「斑马纹」—— 沿线方向深浅相间（uStripe=0 ⇒ 与旧版像素完全一致；公路恒为 0）
      uStripe: { value: st.stripe ? 1 : 0 }, uStripePx: { value: RAIL_STRIPE_PX },
""", 'uniform-stripe')

rep(JS,
"""      uniform float uHalo; uniform float uHaloPx;
      varying vec2 vUv; varying float vEdge; varying float vInkR;
""",
"""      uniform float uHalo; uniform float uHaloPx;
      attribute float aDist;                              // N36：沿线累计长度（世界单位）—— 斑马纹相位
      varying vec2 vUv; varying float vEdge; varying float vInkR; varying float vDistPx;
""", 'vertex-header')

rep(JS,
"""        float wVar = 1.0;
        if (uSketch > 0.5) {
          float ze0 = max(-(viewMatrix * vec4(p, 1.0)).z, 1.0);
          float px0 = ze0 / (projectionMatrix[1][1] * uViewport.y * 0.5);   // 每个设备像素对应多少世界单位
          float wl = max(uWobbleLenPx * px0, 1e-7);
""",
"""        float wVar = 1.0;
        float ze0 = max(-(viewMatrix * vec4(p, 1.0)).z, 1.0);
        float px0 = ze0 / (projectionMatrix[1][1] * uViewport.y * 0.5);   // 每个设备像素对应多少世界单位
        // N36：斑马纹相位 = 沿线累计长度（换算成设备像素）：平移时条纹跟着地面走，缩放时随比例变
        vDistPx = aDist / max(px0, 1e-7);
        if (uSketch > 0.5) {
          float wl = max(uWobbleLenPx * px0, 1e-7);
""", 'vertex-phase')

rep(JS,
"""          wVar = 0.78 + 0.44 * n2;
        }
""",
"""          wVar = 0.78 + 0.44 * n2;
          // N36：手绘斑马纹 —— 条纹相位叠一层低频起伏，黑白块边界不像机器画得那么直
          vDistPx += (skVNoise(np * 0.53 + 7.7) - 0.5) * 7.0;
        }
""", 'vertex-sketch-jitter')

rep(JS,
"""      uniform float uHalo; uniform vec3 uHaloColor;
      varying vec2 vUv; varying float vEdge; varying float vInkR;
""",
"""      uniform float uHalo; uniform vec3 uHaloColor;
      uniform float uStripe; uniform float uStripePx;     // N36：铁路斑马纹
      varying vec2 vUv; varying float vEdge; varying float vInkR; varying float vDistPx;
""", 'fragment-header')

rep(JS,
"""        float core = 1.0 - smoothstep(mix(0.62, 0.82, uDouble), 1.0, eInk);
        float inner = uDouble * (1.0 - smoothstep(0.26, 0.36, eInk));
""",
"""        // N36：斑马纹 —— 沿线方向深浅相间（uStripe=0 ⇒ stripe 恒为 0，公路像素零改动）
        float stripe = uStripe * step(fract(vDistPx / max(uStripePx, 1.0)), 0.5);
        float core = 1.0 - smoothstep(mix(0.62, 0.82, uDouble), 1.0, eInk);
        float inner = uDouble * (1.0 - smoothstep(0.26, 0.36, eInk));
""", 'fragment-stripe')

rep(JS,
"""        vec3 col = (mix(uColor, uColor2, inner) * inkA + uHaloColor * haloA * (1.0 - inkA)) / max(a, 1e-4);
""",
"""        vec3 inkCol = mix(uColor, uColor2, max(inner, stripe));   // N36：斑马纹 —— 深浅两色沿线交替
        vec3 col = (inkCol * inkA + uHaloColor * haloA * (1.0 - inkA)) / max(a, 1e-4);
""", 'fragment-color')

rep(JS,
"""function roadRibbonGeometry(list, samples) {
  const pos = [], off = [], idx = [];
  let base = 0;
""",
"""function roadRibbonGeometry(list, samples) {
  const pos = [], off = [], idx = [], dst = [];
  let base = 0;
""", 'ribbon-attrs')

rep(JS,
"""    for (let i = 0; i < m; i++) {
      let nx, ny;
      if (i === 0) { nx = -sy[0]; ny = sx[0]; }
""",
"""    // N36：沿线累计长度（世界单位）—— 斑马纹算相位用
    const ds = new Float32Array(m);
    let acc = 0;
    for (let i = 0; i < m; i++) {
      if (i > 0) acc += Math.hypot(wx[i] - wx[i - 1], wy[i] - wy[i - 1]);
      ds[i] = acc;
    }
    for (let i = 0; i < m; i++) {
      let nx, ny;
      if (i === 0) { nx = -sy[0]; ny = sx[0]; }
""", 'ribbon-dist-loop')

rep(JS,
"""      pos.push(wx[i], wy[i], wz[i], wx[i], wy[i], wz[i]);
      off.push(nx, ny, -1, nx, ny, 1);
    }
""",
"""      pos.push(wx[i], wy[i], wz[i], wx[i], wy[i], wz[i]);
      off.push(nx, ny, -1, nx, ny, 1);
      dst.push(ds[i], ds[i]);          // N36：两侧顶点共用同一条累计长度
    }
""", 'ribbon-dist-push')

rep(JS,
"""  g.setAttribute('aOff', new THREE.Float32BufferAttribute(off, 3));
  g.setIndex(idx);
""",
"""  g.setAttribute('aOff', new THREE.Float32BufferAttribute(off, 3));
  g.setAttribute('aDist', new THREE.Float32BufferAttribute(dst, 1));   // N36：沿线累计长度（斑马纹相位）
  g.setIndex(idx);
""", 'ribbon-setattr')

rep(JS,
"""// N31：省级地图不显示高速公路的具体名称（省级尺度上太密、辨识度低），统一显示「高速」；
//      地市视图与全国总览仍显示真实路名。
function roadLabelGenericMode() {
""",
"""// N36：省级地图**完全不显示路名**（N31 时代的「高速」泛称与真实路名一并去掉）——
//      省级尺度上路名太密、辨识度低，反而压住景点与地名；地市视图与全国总览仍显示真实路名。
function roadLabelsHiddenInProvinceView() {
""", 'roadlabel-fn')

rep(JS,
"""  if (!state.roadOn || !state.roadNameOn) return;
  gctx.setTransform(placeDpr, 0, 0, placeDpr, 0, 0);
""",
"""  if (!state.roadOn || !state.roadNameOn) return;
  // N36：省级地图不显示任何路名（「高速」泛称也一并去掉）⇒ 直接不画
  if (roadLabelsHiddenInProvinceView()) return;
  gctx.setTransform(placeDpr, 0, 0, placeDpr, 0, 0);
""", 'roadlabel-early-return')

rep(JS,
"""  roadLabelStats.cand = cand.length;
  const generic = roadLabelGenericMode();
  for (let i = 0; i < cand.length; i++) {
    const r = cand[i], st = ROADLABEL_STYLE[r.cls] || ROADLABEL_STYLE.secondary;
    const txt = (generic && r.cls === 'motorway') ? '高速' : r.text;   // N31：省级高速只写「高速」
""",
"""  roadLabelStats.cand = cand.length;
  for (let i = 0; i < cand.length; i++) {
    const r = cand[i], st = ROADLABEL_STYLE[r.cls] || ROADLABEL_STYLE.secondary;
    const txt = r.text;
""", 'roadlabel-text')

rep(JS,
"""function buildRoadLegend() {
""",
"""// N36：图例色条 —— 双线走「边线 + 浅芯」渐变；斑马纹（铁路）走深浅交替的重复渐变
function styleBarCss(st) {
  if (!st) return 'height:4px;background:#fff';
  if (st.stripe) return 'height:7px;background:repeating-linear-gradient(90deg,' + st.color + ' 0 4px,' + st.color2 + ' 4px 8px)';
  return st.double
    ? 'height:7px;background:linear-gradient(to bottom,transparent 0,' + st.color + ' 9%,' + st.color + ' 32%,' +
      st.color2 + ' 32%,' + st.color2 + ' 68%,' + st.color + ' 68%,' + st.color + ' 91%,transparent 100%)'
    : 'height:4px;background:' + st.color;
}
function buildRoadLegend() {
""", 'stylebar-helper')

rep(JS,
"""    const bar = st.double
      ? 'height:7px;background:linear-gradient(to bottom,transparent 0,' + st.color + ' 9%,' + st.color + ' 32%,' +
        st.color2 + ' 32%,' + st.color2 + ' 68%,' + st.color + ' 68%,' + st.color + ' 91%,transparent 100%)'
      : 'height:4px;background:' + st.color;
""",
"""    const bar = styleBarCss(st);
""", 'roadlegend-bar')

rep(JS,
"""    const st = (state.mapMode === 'sketch' && SKETCH_ROAD_STYLE[cls]) ? Object.assign({}, baseSt, SKETCH_ROAD_STYLE[cls]) : baseSt;
    return st.double
      ? 'height:7px;background:linear-gradient(to bottom,transparent 0,' + st.color + ' 9%,' + st.color + ' 32%,' +
        st.color2 + ' 32%,' + st.color2 + ' 68%,' + st.color + ' 68%,' + st.color + ' 91%,transparent 100%)'
      : 'height:4px;background:' + st.color;
""",
"""    const st = (state.mapMode === 'sketch' && SKETCH_ROAD_STYLE[cls]) ? Object.assign({}, baseSt, SKETCH_ROAD_STYLE[cls]) : baseSt;
    return styleBarCss(st);
""", 'raillegend-bar')

rep(JS,
"""      ? '全国铁路网（品红高铁 / 蓝色普速，OpenStreetMap 矢量瓦片 + 中国高铁网络，区域视图默认显示）'
      : '全国铁路网（OpenStreetMap 矢量瓦片，区域视图默认显示）') + '</div>';
""",
"""      ? '全国铁路网（斑马纹符号：品红高铁 / 蓝色普速，OpenStreetMap 矢量瓦片 + 中国高铁网络，区域视图默认显示）'
      : '全国铁路网（斑马纹符号，OpenStreetMap 矢量瓦片，区域视图默认显示）') + '</div>';
""", 'raillegend-text')

rep(JS,
"""  railMeshes.forEach(r => {
    const u = r.mesh.material.uniforms, st = ROAD_STYLE[r.cls] || { w: 1 };
""",
"""  railMeshes.forEach(r => {
    const u = r.mesh.material.uniforms, st = roadStyleOf(r.cls) || { w: 1 };
""", 'rail-tick-style')

rep(JS,
"""        style: () => Object.assign({}, ROAD_STYLE.rail)
""",
"""        style: () => Object.assign({}, ROAD_STYLE.rail),
        // N36：当前底图模式下的铁路配色（手绘视图为暖褐墨系）+ 斑马纹开关
        styles: () => ({ rail: Object.assign({}, roadStyleOf('rail')), hsr: Object.assign({}, roadStyleOf('hsr')) })
""", 'rail-api-styles')

# ---------------------------------------------------------------- app.css
CSS = []
rep(CSS,
""".lbl img.spoticon{display:block;width:36px;height:36px;flex:0 0 auto;border-radius:6px;margin:0}
.lbl.hascr{display:flex;align-items:center;gap:5px;padding:2px 8px}
.lbl.hascr .lv{display:none}                    /* 已有手绘图标 ⇒ 不再重复等级徽标 */
""",
""".lbl img.spoticon{display:block;width:36px;height:36px;flex:0 0 auto;border-radius:6px;margin:0}
/* N36：5A 景点标签排版 —— 图标 + 等级徽标 + 景点名称：
   ① 徽标不再被隐藏（原来 .hascr .lv{display:none}），并且**永远排在景点名称前面**；
   ② 「文字在左」变体（.flip）里徽标仍在名称之前（用 CSS order 实现；DOM 首子元素仍是图标，不破 n34 I3）；
   ③ 对齐：图标 36px 垂直居中，徽标与名称同一行高（18px）居中对齐。 */
.lbl.hascr{display:flex;align-items:center;gap:5px;padding:2px 8px}
.lbl.hascr .lv{order:1;flex:0 0 auto;margin:0;line-height:18px;align-self:center}
.lbl.hascr .nm{order:2;line-height:18px;align-self:center}
.lbl.hascr img.spoticon{order:0}
.lbl.hascr.flip .lv{order:2}
.lbl.hascr.flip .nm{order:1}
.lbl.hascr.flip img.spoticon{order:0}
""", 'hascr-layout')


def apply(path, pairs):
    raw = open(path, 'rb').read().decode('utf-8')
    crlf = '\r\n' in raw
    text = raw.replace('\r\n', '\n')
    miss = []
    for old, new, tag in pairs:
        n = text.count(old)
        if n != 1:
            miss.append((tag, n))
            continue
        text = text.replace(old, new, 1)
    if miss:
        print('MISS', path, miss)
        return False
    out = text.replace('\n', '\r\n') if crlf else text
    open(path, 'wb').write(out.encode('utf-8'))
    print('OK', path, len(pairs), 'edits')
    return True


if not apply('shared/app.js', JS):
    sys.exit(1)
if not apply('shared/app.css', CSS):
    sys.exit(1)
print('ALL DONE')
