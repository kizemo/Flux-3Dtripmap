# -*- coding: utf-8 -*-
"""N33 round8 补丁 —— 手绘地图四件事：
   ① 去除等高线（手绘模式不再画等高线墨线，也不画色带里的等高线压暗）
   ② 区域用「颜色深度 + 山区纹理」区分（重排手绘海拔色带，山区排线略加强）
   ③ 河道改单线（栅格空间量水体横向厚度：湖/海按面填充，河道只画一条屏幕恒宽蓝线）
   ④ 景点图标随放大渐进显示 + 密度控制（同屏上限、最小间距、不压住别的标签）
用法：python reports/_patch_n33.py
"""
import io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AP = os.path.join(ROOT, 'shared', 'app.js')
RJ = os.path.join(ROOT, 'regions', 'cn', 'region.json')

raw = io.open(AP, 'r', encoding='utf-8', newline='').read()
crlf = '\r\n' in raw
js = raw.replace('\r\n', '\n')
changes = []


def rep(old, new, cnt=1):
    global js
    n = js.count(old)
    if n != cnt:
        raise SystemExit('PATCH ABORT: 匹配数 %d != %d\n---\n%s\n---' % (n, cnt, old[:160]))
    js = js.replace(old, new)
    changes.append(old.strip().splitlines()[0][:70])


# ---------------------------------------------------------------- 1) uniforms
rep("""  uProj: { value: new THREE.Matrix4() }, // N32：相机投影矩阵（three.js 片元着色器只注入 viewMatrix，不注入 projectionMatrix；排线方向需要完整投影）
""",
    """  uProj: { value: new THREE.Matrix4() }, // N32：相机投影矩阵（three.js 片元着色器只注入 viewMatrix，不注入 projectionMatrix；排线方向需要完整投影）
  uMapTexel: { value: new THREE.Vector2(1 / 5632, 1 / 5888) },   // N33：当前底图栅格的 UV 纹素尺寸（河道单线化按栅格空间量水体厚度）
  uDetailTexel: { value: new THREE.Vector2(1 / 2048, 1 / 2048) },  // N33：省级 detail 栅格（vdetail PNG）的 UV 纹素尺寸
  uPixRatio: { value: 1 },                // N33：设备像素比（河道线宽按 CSS px 定，高分屏不糊）
  uSketchContour: { value: 0 },           // N33：手绘等高线墨线开关（默认 0 = 去掉等高线；供探针同机位对照取证）
""")

# ------------------------------------------------------- 2) 片元着色器声明
rep("""      uniform float uBias; uniform float uBase; uniform float uSat; uniform float uSketch; uniform float uHachure; uniform float uSeaGate; uniform float uSeaFadeLo;
""",
    """      uniform float uBias; uniform float uBase; uniform float uSat; uniform float uSketch; uniform float uHachure; uniform float uSeaGate; uniform float uSeaFadeLo;
      uniform vec2 uMapTexel; uniform vec2 uDetailTexel; uniform float uPixRatio; uniform float uSketchContour;   // N33：河道单线化 + 手绘等高线开关
""")

# ------------------------------------------------- 3) 水体判据常量化 + 新常量
rep("""      const float SK_SEA_R  = 0.550, SK_SEA_G = 0.750, SK_SEA_B = 0.880;
""",
    """      const float SK_SEA_R  = 0.550, SK_SEA_G = 0.750, SK_SEA_B = 0.880;
      // N33：水体分「面 / 线」—— 横向厚度（栅格纹素）> SK_THICK ⇒ 湖泊/海（面填充）；否则是河道 ⇒ 只画一条单线
      const float SK_THICK   = 7.0;     // 面 / 线 的分界（栅格纹素）
      const float SK_RIVER_W = 1.9;     // 河道中线宽度（CSS px；设备像素再乘 uPixRatio）
      const float SK_WAT_THR = 0.18;    // 「算在水里」的掩膜阈值
""")

# ------------------------------------- 4) 底图取样统一走 rawBase（新增两个 helper）
rep("""      void main(){
        vec3 base = texture2D(uMap, vUv, uBias).rgb;            // 负 LOD 偏置：缩小时仍保持锐利
        // N17：港澳视图推近后，全国底图在该区域仅约 25×20 px。切到对应视图时改采样 z14 局部底图。
        // uDetailRect 用全国 UV 表达 bbox；纹理 flipY=false，图像顶部(北)对应 v=0，与全国 v 同向。
        if (uDetailOn > 0.5) {
          vec2 dv = (vUv - uDetailRect.xy) / max(uDetailRect.zw - uDetailRect.xy, vec2(1e-6));
          if (dv.x >= 0.0 && dv.x <= 1.0 && dv.y >= 0.0 && dv.y <= 1.0) {
            vec3 dc = texture2D(uDetail, dv).rgb;
            // N22：省级视图 detail 边缘按 uDetailFade 与全国底图平滑混合（港澳台 uDetailFade=0 ⇒ 直接替换）
            float ex = min(min(dv.x, 1.0 - dv.x), min(dv.y, 1.0 - dv.y));
            float ef = uDetailFade > 0.0 ? smoothstep(0.0, uDetailFade, ex) : 1.0;
            base = mix(base, dc, ef);
          }
        }
""",
    """      // ---- N33：栅格局部取样（河道单线化要在任意 UV 重算水体掩膜） ----
      vec3 rawBase(vec2 uv){
        vec3 c = texture2D(uMap, uv, uBias).rgb;     // 负 LOD 偏置：缩小时仍保持锐利
        // N17/N22：港澳与省级视图推近后改用局部高清水系底图（uDetailRect 用全国 UV 表达 bbox）
        if (uDetailOn > 0.5) {
          vec2 dv = (uv - uDetailRect.xy) / max(uDetailRect.zw - uDetailRect.xy, vec2(1e-6));
          if (dv.x >= 0.0 && dv.x <= 1.0 && dv.y >= 0.0 && dv.y <= 1.0) {
            vec3 dc = texture2D(uDetail, dv).rgb;
            float ex = min(min(dv.x, 1.0 - dv.x), min(dv.y, 1.0 - dv.y));
            float ef = uDetailFade > 0.0 ? smoothstep(0.0, uDetailFade, ex) : 1.0;
            c = mix(c, dc, ef);
          }
        }
        return c;
      }
      // N33：任意 UV 处的水体掩膜（与主流程 wat 同判据）
      float watAt(vec2 uv){
        vec3 b = rawBase(uv);
        float blue = (b.b - b.r) * 255.0;
        return smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, b.b) * (1.0 - uSat);
      }
      // N33：沿 dir 量水体横向区间（单位 = 栅格纹素）。
      //   返回 vec4(左交点 dL, 右交点 dR, 左侧是否找到, 右侧是否找到)；
      //   交点位置用线性插值做亚纹素精度 ⇒ 河道中线在放大后不会跳动。
      vec4 waterSpan(vec2 uv, vec2 dir, vec2 texel, float w0){
        float dL = 0.0, dR = 0.0;
        bool fL = false, fR = false;
        float prev = w0;
        for (int k = 1; k <= 6; k++) {
          float fk = float(k);
          float a = watAt(uv - dir * texel * fk);
          if (!fL) {
            if (prev >= SK_WAT_THR && a < SK_WAT_THR) { dL = (fk - 1.0) + (prev - SK_WAT_THR) / max(prev - a, 1e-5); fL = true; }
            else if (fk == 1.0 && w0 < SK_WAT_THR && a >= SK_WAT_THR) { dL = -((a - SK_WAT_THR) / max(a - w0, 1e-5)); fL = true; }
          }
          prev = a;
          if (fL) break;
        }
        prev = w0;
        for (int k = 1; k <= 6; k++) {
          float fk = float(k);
          float b = watAt(uv + dir * texel * fk);
          if (!fR) {
            if (prev >= SK_WAT_THR && b < SK_WAT_THR) { dR = (fk - 1.0) + (prev - SK_WAT_THR) / max(prev - b, 1e-5); fR = true; }
            else if (fk == 1.0 && w0 < SK_WAT_THR && b >= SK_WAT_THR) { dR = (b - SK_WAT_THR) / max(b - w0, 1e-5); fR = true; }
          }
          prev = b;
          if (fR) break;
        }
        return vec4(dL, dR, fL ? 1.0 : 0.0, fR ? 1.0 : 0.0);
      }
      void main(){
        // N33：底图取样统一走 rawBase（河道单线化共用同一套栅格与判据）
        vec3 base = rawBase(vUv);
""")

# ------------------------------------------------------- 5) 等高线：手绘模式去掉
rep("""        float cw = smoothstep(5.0, 45.0, h) * mix(1.0, SAT_CONTOUR, uSat);
""",
    """        // N33：手绘模式去掉等高线（用户要求）⇒ 由「海拔色带 + 山区纹理」承担区分地区的职责
        float cw = smoothstep(5.0, 45.0, h) * mix(1.0, SAT_CONTOUR, uSat) * (1.0 - uSketch);
""")

rep("""          // 深墨线等高线：100 m 细线加宽到 2.2 px、500 m 粗线 3.4 px
          float hw = h + (skNoise(gp / 34.0) - 0.5) * uContour * 0.30;   // 手绘抖动
          float cMs = contourBandW(hw, uContour, 3.0);
          float cXs = contourBandW(hw, uContour * 5.0, 4.6);
          float ink = smoothstep(0.20, 0.85, cMs) * 0.70 + smoothstep(0.20, 0.85, cXs) * 1.0;
          col = mix(col, vec3(0.27, 0.16, 0.08), clamp(ink * SK_INK, 0.0, 0.92));
""",
    """          // N33：手绘模式默认不画等高线墨线（用户要求「去除等高线」）——保留开关供探针同机位对照取证
          if (uSketchContour > 0.5) {
            float hw = h + (skNoise(gp / 34.0) - 0.5) * uContour * 0.30;   // 手绘抖动
            float cMs = contourBandW(hw, uContour, 3.0);
            float cXs = contourBandW(hw, uContour * 5.0, 4.6);
            float ink = smoothstep(0.20, 0.85, cMs) * 0.70 + smoothstep(0.20, 0.85, cXs) * 1.0;
            col = mix(col, vec3(0.27, 0.16, 0.08), clamp(ink * SK_INK, 0.0, 0.92));
          }
""")

# ------------------------------------------- 6) 山区排线略加强（等高线去掉后的主纹理）
rep("""                  float amt = clamp(stroke * mtn * (0.36 + dense), 0.0, 0.62) * (1.0 - 0.5 * far);
""",
    """                  float amt = clamp(stroke * mtn * (0.42 + dense), 0.0, 0.70) * (1.0 - 0.5 * far);   // N33：去等高线后山区纹理略加强
""")

# ------------------------------------------------------------ 7) 河道单线化
rep("""        if (uSketch > 0.5) {
          // N32：手绘水系直接用「浅蓝」着色（不再被底图暗色稀释）⇒ 河湖呈浅蓝、与纸面风格一致
          col = mix(col, wcol, wat2 * 0.92);
        } else {
          col = mix(col, mix(col*0.8 + wcol*0.35, wcol, 0.5), wat2*0.9);
        }
""",
    """        // N33：手绘水系 —— 湖泊/海按「面」填充；河道只画一条单线（屏幕恒定宽度）
        float skThick = 0.0;      // 1 = 面状水体（湖/海），0 = 线状水体（河）
        float riverLine = 0.0;    // 河道中线的落笔强度
        if (uSketch > 0.5) {
          // 有效栅格纹素：detail 区（省级高清水系底图）用 detail 栅格，其余用底图栅格
          vec2 skTexel = uMapTexel;
          if (uDetailOn > 0.5) {
            vec2 dv = (vUv - uDetailRect.xy) / max(uDetailRect.zw - uDetailRect.xy, vec2(1e-6));
            if (dv.x >= 0.0 && dv.x <= 1.0 && dv.y >= 0.0 && dv.y <= 1.0) skTexel = uDetailTexel;
          }
          // 每个设备像素等于多少纹素（导数必须在统一控制流里取 ⇒ 放在分支之外）
          float skTexPerPx = max(length(dFdx(vUv) / skTexel), length(dFdy(vUv) / skTexel));
          if (wat2 > SK_WAT_THR) {
            // 方向：优先用水掩膜的栅格梯度（指向水面深处 ⇒ 垂直于河道走向）
            float wl = watAt(vUv - vec2(skTexel.x, 0.0));
            float wr = watAt(vUv + vec2(skTexel.x, 0.0));
            float wd = watAt(vUv - vec2(0.0, skTexel.y));
            float wu = watAt(vUv + vec2(0.0, skTexel.y));
            vec2 gv = vec2(wr - wl, wu - wd);
            float gl = length(gv);
            float dL = 0.0, dR = 0.0;
            bool ok = false;
            if (gl > 0.05) {
              vec4 sp = waterSpan(vUv, gv / gl, skTexel, wat2);
              if (sp.z > 0.5 && sp.w > 0.5) { dL = sp.x; dR = sp.y; ok = true; }
            }
            if (!ok) {
              // 梯度失效：可能是「湖心平台」（四周都是水）也可能是「1 纹素宽的河道」
              float far = 0.0;
              far = max(far, watAt(vUv + vec2(2.0 * skTexel.x, 0.0)));
              far = max(far, watAt(vUv - vec2(2.0 * skTexel.x, 0.0)));
              far = max(far, watAt(vUv + vec2(0.0, 2.0 * skTexel.y)));
              far = max(far, watAt(vUv - vec2(0.0, 2.0 * skTexel.y)));
              if (far >= SK_WAT_THR) {
                skThick = 1.0;                       // 湖心平台 ⇒ 面
              } else {
                dL = 0.5; dR = 0.5; ok = true;       // 细带：当前像素即中线
              }
            }
            if (ok) {
              float thick = dL + dR;                 // 水体横向厚度（栅格纹素）
              if (thick > SK_THICK) {
                skThick = 1.0;                      // 湖泊/海 ⇒ 面填充
              } else {
                float off = (dR - dL) * 0.5;         // 到中线的有向偏移（纹素）
                float offPx = abs(off) / max(skTexPerPx, 1e-6);   // → 设备像素
                float halfW = SK_RIVER_W * 0.5 * uPixRatio;
                riverLine = 1.0 - smoothstep(halfW * 0.5, halfW, offPx);
              }
            } else {
              skThick = 1.0;                        // 量不出区间 ⇒ 按面处理
            }
          }
          // N32：手绘水系用「浅蓝」着色（不再被底图暗色稀释）⇒ 河湖呈浅蓝、与纸面风格一致
          col = mix(col, wcol, wat2 * 0.92 * skThick);
          // N33：河道中线 —— 一条手绘蓝线（比湖面略深，压住纸纹）
          col = mix(col, vec3(0.28, 0.50, 0.70), riverLine * 0.92);
        } else {
          col = mix(col, mix(col*0.8 + wcol*0.35, wcol, 0.5), wat2*0.9);
        }
""")

# ------------------------------------------- 8) 海岸墨线只给「面状水体」（河道不再带黑边）
rep("""        if (uSketch > 0.5) {
          float coastD = fwidth(wat);
          float coast = smoothstep(0.02, 0.16, coastD);
          col = mix(col, vec3(0.16, 0.11, 0.06), coast * 0.62);
        }
""",
    """        if (uSketch > 0.5) {
          // N33：海岸墨线只描「面状水体」（湖/海）；河道是单线，不再套一圈黑边
          float thickW = wat * skThick;
          float coastD = fwidth(thickW);
          float coast = smoothstep(0.02, 0.16, coastD);
          col = mix(col, vec3(0.16, 0.11, 0.06), coast * 0.62);
        }
""")

# --------------------------------------------- 9) JS：底图 / detail 栅格纹素尺寸
rep("""  const tex = new THREE.Texture(src);
  tex.flipY = false;
""",
    """  uni.uMapTexel.value.set(1 / Math.max(src.width, 1), 1 / Math.max(src.height, 1));   // N33：底图栅格纹素尺寸（河道单线化按栅格空间量厚度）
  const tex = new THREE.Texture(src);
  tex.flipY = false;
""")

rep("""    detailTex[code] = tex;
    uni.uDetail.value = tex;
    uni.uDetailOn.value = 1;
""",
    """    detailTex[code] = tex;
    uni.uDetail.value = tex;
    // N33：detail 栅格的 UV 纹素尺寸（省级高清水系底图，河道单线化要用）
    uni.uDetailTexel.value.set(
      Math.max((rc.u1 - rc.u0) / Math.max(img.width, 1), 1e-9),
      Math.max((rc.v1 - rc.v0) / Math.max(img.height, 1), 1e-9));
    uni.uDetailOn.value = 1;
""")

rep("""  roadUni.uPxScale.value = renderer.domElement.height / (2 * Math.tan(camera.fov * Math.PI / 360));
""",
    """  roadUni.uPxScale.value = renderer.domElement.height / (2 * Math.tan(camera.fov * Math.PI / 360));
  uni.uPixRatio.value = renderer.getPixelRatio();   // N33：河道线宽按 CSS px 定，高分屏不糊
""")

# --------------------------------- 10) JS：图标渐进显示 + 密度控制（常量 + 改写）
rep("""const SPOT_ICON_DY = 12;                    // 图标相对锚点下移（避开上方的文字标签）
""",
    """const SPOT_ICON_DY = 12;                    // 图标相对锚点下移（避开上方的文字标签）
// N33：手绘图标的「渐进显示 + 密度控制」参数
const ICON_MIN_GAP = 74;      // 图标之间的最小屏幕间距（px）—— 防止图标互相压叠
const ICON_MAX_ON = 16;       // 推近到最近时同屏最多几个图标
const ICON_MIN_ON = 4;        // 镜头最远时保留几个（只留最重点的）
const ICON_ZOOM_NEAR = 80;    // 镜头距离 ≤ 此值 ⇒ 图标全开
const ICON_ZOOM_FAR = 320;    // 镜头距离 ≥ 此值 ⇒ 图标最少
""")

old_icon = """  spotIconsHidden = false;
  const k2 = 2 * Math.tan(camera.fov * Math.PI / 360) / Math.max(vh, 1);
  for (const id in spotIconSprites) {
    const s = spotIconSprites[id], w = spotIconWorld[id];
    if (!w) continue;
    const scr = screenOf({ x: w.x, y: w.y, z: w.z });
    // N32：手绘图标层同样服从区域过滤 —— 超出当前省 / 地市的 5A 图标不画
    //   （p.hidden 由 applyFilters 统一算，viewHit 判省 / 地市归属）
    const pin = w.pin;
    const inRegion = pin ? (viewHit(pin.spot) && !pin.hidden) : true;
    const on = inRegion && scr.z < 1 && scr.x > -60 && scr.x < vw + 60 && scr.y > -60 && scr.y < vh + 60;
    s.visible = on;
    const el = spotIconEls[id];
    if (el) {
      if (on) {
        el.style.display = 'block';
        el.style.transform = 'translate(' + (scr.x - SPOT_ICON_PX / 2) + 'px,' + (scr.y - SPOT_ICON_PX / 2 + SPOT_ICON_DY) + 'px)';
      } else el.style.display = 'none';
    }
    if (on) {
      const dv = camera.position.distanceTo(tmpIconVec.set(w.x, w.y, w.z));
      const si = SPOT_ICON_PX * k2 * dv;
      s.scale.set(si, si, 1);
    }
  }
  for (const p of fiveAPins) {
    if (p.head) p.head.visible = false;
    if (p.cone) p.cone.visible = false;
    if (p.headInk) p.headInk.visible = false;
    if (p.coneInk) p.coneInk.visible = false;
  }
}"""

new_icon = """  spotIconsHidden = false;
  const k2 = 2 * Math.tan(camera.fov * Math.PI / 360) / Math.max(vh, 1);
  // ---- N33：图标渐进显示 + 密度控制 ----
  //   ① 镜头越近放得越多（远景只留最重点的几个）；② 同屏数量有上限；
  //   ③ 图标之间保持最小间距（不互相压叠）；④ 不压住别的景点标签。
  //   被抑制的 5A 图钉回退成普通图钉 —— 信息不丢，只是换成小图钉。
  const lvRankI = s => (s.level === '5A' ? 0 : s.level === '4A' ? 1 : s.level === '3A' ? 2 : s.level === '2A' ? 3 : s.level === '1A' ? 4 : 5);
  const tierRankI = t => (t === 'A' ? 0 : t === 'B' ? 1 : t === 'C' ? 2 : t === 'D' ? 3 : 9);
  const rankOf = {};
  try {
    orderedPins(lvRankI, tierRankI).forEach((p, i) => { if (p && p.spot) rankOf[p.spot.id] = i; });
  } catch (e) { /* orderedPins 不可用时按原顺序 */ }
  const dNow = state.cur.dist || 0;
  const zoomT = Math.max(0, Math.min(1, (ICON_ZOOM_FAR - dNow) / (ICON_ZOOM_FAR - ICON_ZOOM_NEAR)));
  const cap = Math.max(ICON_MIN_ON, Math.round(ICON_MIN_ON + zoomT * (ICON_MAX_ON - ICON_MIN_ON)));
  const cands = [];
  for (const id in spotIconSprites) {
    const s = spotIconSprites[id], w = spotIconWorld[id];
    if (!w) continue;
    const scr = screenOf({ x: w.x, y: w.y, z: w.z });
    // N32：手绘图标层同样服从区域过滤 —— 超出当前省 / 地市的 5A 图标不画
    //   （p.hidden 由 applyFilters 统一算，viewHit 判省 / 地市归属）
    const pin = w.pin;
    const inRegion = pin ? (viewHit(pin.spot) && !pin.hidden) : true;
    const on = inRegion && scr.z < 1 && scr.x > -60 && scr.x < vw + 60 && scr.y > -60 && scr.y < vh + 60;
    cands.push({ id: id, s: s, w: w, scr: scr, pin: pin, on: on, pr: (rankOf[id] !== undefined ? rankOf[id] : 9999) });
  }
  cands.sort((a, b) => a.pr - b.pr);
  const placed = [];
  let shown = 0;
  for (const c of cands) {
    let show = c.on;
    if (show) {
      if (shown >= cap) show = false;
      else {
        for (let i = 0; i < placed.length; i++) {
          const q = placed[i], dx = c.scr.x - q.x, dy = c.scr.y - q.y;
          if (dx * dx + dy * dy < ICON_MIN_GAP * ICON_MIN_GAP) { show = false; break; }
        }
      }
    }
    let dy0 = SPOT_ICON_DY;
    if (show && c.pin) {
      // 自己的标签在下方 ⇒ 图标改放到上方；并检查不压住其它景点的标签盒
      if (c.pin.lmode === 'down') dy0 = -(SPOT_ICON_PX / 2 + 16);
      const bx = c.scr.x - SPOT_ICON_PX / 2, by = c.scr.y - SPOT_ICON_PX / 2 + dy0;
      for (let i = 0; i < pins.length; i++) {
        const q = pins[i];
        if (q === c.pin || !q.lbox) continue;
        if (q.label && q.label.style.display === 'none') continue;
        const L = q.lbox;
        if (bx < L[2] && bx + SPOT_ICON_PX > L[0] && by < L[3] && by + SPOT_ICON_PX > L[1]) { show = false; break; }
      }
    }
    c.s.visible = show;
    const el = spotIconEls[c.id];
    if (el) {
      if (show) {
        el.style.display = 'block';
        el.style.transform = 'translate(' + (c.scr.x - SPOT_ICON_PX / 2) + 'px,' + (c.scr.y - SPOT_ICON_PX / 2 + dy0) + 'px)';
      } else el.style.display = 'none';
    }
    if (show) {
      const dv = camera.position.distanceTo(tmpIconVec.set(c.w.x, c.w.y, c.w.z));
      const si = SPOT_ICON_PX * k2 * dv;
      c.s.scale.set(si, si, 1);
      placed.push({ x: c.scr.x, y: c.scr.y });
      shown++;
    }
  }
  // N33：没画成图标的 5A 图钉回退成普通图钉（信息不丢）
  for (const p of fiveAPins) {
    const el = p.spot ? spotIconEls[p.spot.id] : null;
    const byIcon = !!(el && el.style.display === 'block');
    if (p.head) p.head.visible = !byIcon;
    if (p.cone) p.cone.visible = !byIcon;
    if (p.headInk) p.headInk.visible = !byIcon && state.mapMode === 'sketch';
    if (p.coneInk) p.coneInk.visible = !byIcon && state.mapMode === 'sketch';
  }
}"""

rep(old_icon, new_icon)

io.open(AP, 'w', encoding='utf-8', newline='').write(js.replace('\n', '\r\n') if crlf else js)

# --------------------------------------------------- 11) 手绘海拔色带（颜色深度）
obj = json.load(io.open(RJ, 'r', encoding='utf-8'))
old_c = obj.get('elevSketchColor')
old_b = obj.get('elevSketchBands')
obj['elevSketchColor'] = [0.74, 0.76, 0.55]           # 平原：淡橄榄绿（低海拔档）
obj['elevSketchBands'] = [
    [200, 500,   [0.85, 0.79, 0.47]],                  # 丘陵：黄绿
    [500, 1000,  [0.84, 0.65, 0.36]],                  # 低山：土黄
    [1000, 2000, [0.72, 0.48, 0.26]],                  # 中山：赭石
    [2000, 3000, [0.57, 0.33, 0.19]],                  # 高山：深褐
    [3000, 4000, [0.44, 0.26, 0.17]],                  # 更高：暗褐
    [4000, 5000, [0.70, 0.61, 0.54]],                  # 雪线以下：灰岩
    [5000, 6500, [0.93, 0.91, 0.87]],                  # 雪峰：白
]
io.open(RJ, 'w', encoding='utf-8').write(json.dumps(obj, ensure_ascii=False, indent=2))
changes.append('region.json elevSketchColor %s -> %s' % (old_c, obj['elevSketchColor']))
changes.append('region.json elevSketchBands %d 段 -> %d 段' % (len(old_b or []), len(obj['elevSketchBands'])))

print('N33 patch OK, %d 处改动：' % len(changes))
for c in changes:
    print('  -', c)
