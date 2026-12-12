/* =========================================================================
   上海周边 3D 旅行地图 · 应用主体
   数据由 build_html.py 注入：window.__SPOTS / __TIERS / __PHOTOS / __ATLAS / __ELEV
   ========================================================================= */
(function () {
'use strict';

const SPOTS = window.__SPOTS, TIERS = window.__TIERS;
const PHOTOS = window.__PHOTOS || {};
const ATLAS_URL = window.__ATLAS, ELEV = window.__ELEV;
const REGION = window.__REGION || null;  // 5 小时范围 = 景点覆盖城市的行政区划边界并集（make_region.py 生成）
const ROADS = window.__ROADS || null;    // 公路网图层（make_layers.py：OpenFreeMap 矢量瓦片）
const PLACES = window.__PLACES || null;  // 地名图层：省/市/县（DataV）+ 镇（矢量瓦片 place=town）
const SAT_URL = window.__ATLAS_SAT || null;        // 卫星影像图集（make_basemaps.py：Esri World Imagery）
const NOROAD_URL = window.__ATLAS_NOROAD || null;  // 去掉四级公路的栅格底图（公路网图层关闭时使用）
const WATER_MAX = 1.5;                   // 高程 ≤ 该值视为水面（仅用于山峰标注时排除水面）

const R_EARTH = 6371.0, EARTH_CIRC = 40030.173;   // km
const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
const latFromMercY = m => (2 * Math.atan(Math.exp(m)) - Math.PI / 2) * 180 / Math.PI;
const lonToU = lon => (lon + 180) / 360;
const latToV = lat => 0.5 - mercY(lat) / (2 * Math.PI);
const clamp = (v, a, b) => v < a ? a : (v > b ? b : v);
const lerp = (a, b, t) => a + (b - a) * t;
const easeOut = t => 1 - Math.pow(1 - t, 3);

/* ---------- 地图地理范围（来自高程网格，即瓦片范围） ---------- */
const LON0 = ELEV.lon_left, LON1 = ELEV.lon_right;
const LAT_TOP = ELEV.lat_top, LAT_BOT = ELEV.lat_bot;
const MW = (LON1 - LON0) / 360 * EARTH_CIRC;
const MH = (mercY(LAT_TOP) - mercY(LAT_BOT)) * R_EARTH;
const U0 = lonToU(LON0), U1 = lonToU(LON1);
const V0 = latToV(LAT_TOP), V1 = latToV(LAT_BOT);

/* ---------- 高程网格 ---------- */
const GW = ELEV.grid_w, GH = ELEV.grid_h, ESC = ELEV.scale;
const ELEV_RAW = (function () {
  const b64 = ELEV.data.replace(/\s+/g, '');
  const bin = atob(b64), out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
})();
function elevAtU(u, v) {                       // u,v ∈ [0,1]，v=0 为北
  const x = clamp(u, 0, 1) * (GW - 1), y = clamp(v, 0, 1) * (GH - 1);
  const x0 = Math.floor(x), y0 = Math.floor(y);
  const x1 = Math.min(x0 + 1, GW - 1), y1 = Math.min(y0 + 1, GH - 1);
  const fx = x - x0, fy = y - y0;
  const a = ELEV_RAW[y0 * GW + x0], b = ELEV_RAW[y0 * GW + x1];
  const c = ELEV_RAW[y1 * GW + x0], d = ELEV_RAW[y1 * GW + x1];
  return lerp(lerp(a, b, fx), lerp(c, d, fx), fy) * ESC;
}
function uvOfSpot(s) {
  return [ (lonToU(s.lon) - U0) / (U1 - U0), (latToV(s.lat) - V0) / (V1 - V0) ];
}
function uvOfLonLat(lon, lat) {
  return [ (lonToU(lon) - U0) / (U1 - U0), (latToV(lat) - V0) / (V1 - V0) ];
}
function worldOfUV(u, v) {
  return { x: (u - 0.5) * MW, y: (0.5 - v) * MH, z: elevAtU(u, v) / 1000 };
}
function worldOfSpot(s) {
  const [u, v] = uvOfSpot(s);
  return { x: (u - 0.5) * MW, y: (0.5 - v) * MH, z: elevAtU(u, v) / 1000 };
}

/* ---------- Three.js 初始化 ---------- */
const canvas = document.getElementById('gl');
const renderer = new THREE.WebGLRenderer({
  canvas, antialias: true, alpha: true, logarithmicDepthBuffer: true, preserveDrawingBuffer: true
});
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setClearColor(0x000000, 0);
// 清晰度：高分屏按原生 dpr；普通屏做 1.5× 超采样（文字与山脊边缘明显更利落）。
// 软件渲染（SwiftShader）下退回原生 dpr，避免帧率被拖垮。可用 ?ss= 手动指定。
const SS_OVERRIDE = parseFloat((new URLSearchParams(location.search).get('ss') || '')) || 0;
const SOFT_GL = (function () {
  try {
    const gl = renderer.getContext(), ext = gl.getExtension('WEBGL_debug_renderer_info');
    return /swiftshader|llvmpipe|software/i.test(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : '');
  } catch (e) { return false; }
})();
renderer.setPixelRatio(SS_OVERRIDE || (SOFT_GL ? 1 : Math.min(Math.max(window.devicePixelRatio || 1, 1.5), 3)));
renderer.outputEncoding = THREE.LinearEncoding;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(45, 1, 1.5, 9000);

const state = {
  vex: 24.0, sunAz: 315, tint: 0.80, shade: 1.0, maskOn: true, bias: -0.85,
  baseOn: true, roadOn: true, placeLv: 2, mapMode: 'map',
  cam: { lon: 120.4, lat: 31.15, dist: 760, bearing: -0.42, pitch: 0.92 },
  cur: null, active: null, hover: null, playing: false, speed: 1,
  order: [], tierFilter: { A: true, B: true, C: true, D: true }, query: '', sortBy: 'drive'
};
state.cur = Object.assign({}, state.cam);
state.cur.dist = state.cam.dist;

/* ---------- 地形 ---------- */
const N = 480;
let terrain, skirt, elevTex;
const uni = {
  uMap: { value: null }, uElev: { value: null }, uMask: { value: null },
  uElevTexel: { value: new THREE.Vector2(1 / GW, 1 / GH) },
  uElevScale: { value: ESC },
  uMetersPerTexel: { value: new THREE.Vector2((LON1 - LON0) / 360 * EARTH_CIRC * 1000 / GW, MH * 1000 / GH) },
  uSun: { value: new THREE.Vector3(-0.45, 0.62, 0.65).normalize() },
  uVex: { value: state.vex }, uTint: { value: state.tint }, uShade: { value: state.shade },
  uFog: { value: new THREE.Color(0x16354b) }, uFogDensity: { value: 0.00009 },
  uMaskOn: { value: 1 }, uContour: { value: 100 }, uBias: { value: state.bias }, uBase: { value: 1 },
  uSat: { value: 0 }                     // 1 = 卫星影像模式（提亮 / 提饱和 / 强晕渲 / 弱化分层设色）
};

function buildTerrain() {
  const nv = (N + 1) * (N + 1);
  const pos = new Float32Array(nv * 3), uvs = new Float32Array(nv * 2);
  for (let j = 0; j <= N; j++) {
    for (let i = 0; i <= N; i++) {
      const k = j * (N + 1) + i;
      const u = i / N, v = j / N;
      const lon = LON0 + (LON1 - LON0) * u;
      const lat = LAT_TOP - (LAT_TOP - LAT_BOT) * v;
      pos[k * 3] = (u - 0.5) * MW;
      pos[k * 3 + 1] = (0.5 - v) * MH;
      pos[k * 3 + 2] = elevAtU(u, v) / 1000;
      uvs[k * 2] = u; uvs[k * 2 + 1] = v;
    }
  }
  const idx = new Uint32Array(N * N * 6);
  let p = 0;
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const a = j * (N + 1) + i, b = a + 1, c = a + N + 1, d = c + 1;
    idx[p++] = a; idx[p++] = c; idx[p++] = b;
    idx[p++] = b; idx[p++] = c; idx[p++] = d;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
  g.setIndex(new THREE.BufferAttribute(idx, 1));
  g.computeVertexNormals();

  const mat = new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    uniforms: uni,
    extensions: { derivatives: true },
    vertexShader: `
      uniform float uVex;
      varying vec2 vUv; varying vec3 vW;
      void main(){
        vUv = uv;
        vec3 p = position; p.z *= uVex;
        vec4 wp = modelMatrix * vec4(p,1.0);
        vW = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }`,
    fragmentShader: `
      uniform sampler2D uMap; uniform sampler2D uElev; uniform sampler2D uMask;
      uniform vec2 uElevTexel; uniform float uElevScale; uniform vec2 uMetersPerTexel;
      uniform vec3 uSun; uniform float uTint; uniform float uShade; uniform float uVex;
      uniform vec3 uFog; uniform float uFogDensity; uniform float uMaskOn; uniform float uContour;
      uniform float uBias; uniform float uBase; uniform float uSat;
      varying vec2 vUv; varying vec3 vW;
      // 注意：RedFormat 纹理采样得到的是归一化值 byte/255，而 JS 侧 elevAtU 用的是 byte*ESC。
      // 必须乘回 255，否则着色器里的高程只有真实值的 1/255（黄山 1326 m 会变成 5 m）。
      float elev(vec2 uv){ return texture2D(uElev, uv).r * 255.0 * uElevScale; }
      // 等高线：按屏幕空间导数控制线宽，远处自动变粗避免摩尔纹
      float contourBand(float h, float interval){
        float f = h / interval;
        float w = max(fwidth(f), 1e-5);
        float d = abs(fract(f - 0.5) - 0.5) / w;
        return 1.0 - smoothstep(0.0, 1.2, d);
      }
      // 分层设色（hypsometric tints）：8 个海拔档，色相由绿→黄→棕→灰白，亮度单调递增。
      // 档间只留很窄的过渡带，让「哪一档」一眼可辨（旅游地图的读法）。
      vec3 band(float h, float lo, float hi, vec3 c, vec3 prev){
        return mix(prev, c, smoothstep(lo - 0.10*(hi-lo), lo + 0.10*(hi-lo), h));
      }
      vec3 hypo(float h){
        vec3 c = vec3(0.310,0.522,0.278);                       //   2– 50 m 平原深绿
        c = band(h,   50.0,  150.0, vec3(0.545,0.725,0.388), c); //  50–150 m 浅绿
        c = band(h,  150.0,  300.0, vec3(0.820,0.808,0.420), c); // 150–300 m 黄绿
        c = band(h,  300.0,  500.0, vec3(0.933,0.741,0.345), c); // 300–500 m 麦黄
        c = band(h,  500.0,  800.0, vec3(0.871,0.569,0.302), c); // 500–800 m 橙棕
        c = band(h,  800.0, 1100.0, vec3(0.729,0.396,0.259), c); // 800–1100 m 棕红
        c = band(h, 1100.0, 1400.0, vec3(0.541,0.290,0.243), c); //1100–1400 m 深棕红
        c = band(h, 1400.0, 1700.0, vec3(0.937,0.925,0.914), c); // >1400 m 灰白（山巅）
        return c;
      }
      void main(){
        vec3 base = texture2D(uMap, vUv, uBias).rgb;            // 负 LOD 偏置：缩小时仍保持锐利
        float h = elev(vUv);
        float lum = dot(base, vec3(0.299, 0.587, 0.114));
        // 卫星影像模式：提亮暗部、提饱和度，让地表纹理（植被 / 裸岩 / 城镇）更鲜明
        float l2 = lum;
        vec3 satc = clamp(pow(clamp(mix(vec3(l2), base, 1.45), 0.0, 1.0), vec3(0.84)) * 1.10, 0.0, 1.0);
        base = mix(base, satc, uSat);
        lum = mix(lum, dot(base, vec3(0.299, 0.587, 0.114)), uSat);
        // 底图亮度调制：把 OSM 的道路/文字/水系明暗保留在色带之上
        float detail = mix(clamp(lum / 0.90, 0.55, 1.05), clamp(lum / 0.62, 0.70, 1.12), uSat);
        // 水面判定改用底图颜色：OSM 水面是浅蓝，陆地不是。
        // 不能再用高程判水——长三角平原大量在 0–3 m，按高程会把整片平原染成水色。
        // 卫星影像里的水体是深蓝/黑，颜色判据不成立 ⇒ 卫星模式下不做水色处理。
        float blue = (base.b - base.r) * 255.0;
        float wat = smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, base.b) * (1.0 - uSat);
        vec3 tinted = hypo(max(h, 2.0)) * mix(1.0, detail, 0.70 * uBase);
        // 不再用高程门槛挡设色：DEM 在长三角平原大量返回 0，门槛会把整片平原排除在设色之外。
        // 水面已由上面的底图蓝色判定，这里只需把水面排除。
        // 底图可关：uBase=0 时完全用分层设色，公路网与地名图层即可单独成图
        // 卫星模式：分层设色只做 32% 的轻微叠色，影像本身才是主角
        float tintAmt = uTint * (1.0 - wat) * mix(1.0, 0.32, uSat);
        vec3 col = mix(base, tinted, max(tintAmt, 1.0 - uBase));
        float hl = elev(vUv - vec2(uElevTexel.x, 0.0));
        float hr = elev(vUv + vec2(uElevTexel.x, 0.0));
        float hd = elev(vUv - vec2(0.0, uElevTexel.y));
        float hu = elev(vUv + vec2(0.0, uElevTexel.y));
        float mx = max(uMetersPerTexel.x, 1.0), my = max(uMetersPerTexel.y, 1.0);
        vec3 n = normalize(vec3((hl-hr)/(2.0*mx)*uVex, (hd-hu)/(2.0*my)*uVex, 1.0));
        float lam = max(dot(n, normalize(uSun)), 0.0);
        float relief = smoothstep(2.0, 45.0, h);              // 低丘也出立体感
        // 卫星模式：晕渲对比更强（暗面更暗、亮面更亮），山体更「立」
        float shLo = mix(0.42, 0.28, uSat), shHi = mix(0.70, 0.98, uSat);
        float shade = mix(1.0, shLo + shHi * lam, uShade * relief);
        // 背光面偏冷、受光面偏暖：强化「山从图上立起来」的错觉
        vec3 lit = mix(vec3(0.86,0.92,1.05), vec3(1.04,1.01,0.96), smoothstep(0.25, 0.75, lam));
        col *= mix(vec3(1.0), shade * lit, relief);
        // 坡度压暗：陡坡略暗，沟谷自然变深（卫星模式下开启，平原几乎不受影响）
        float slope = length(vec2((hl-hr)/(2.0*mx), (hd-hu)/(2.0*my))) * uVex;
        col *= 1.0 - 0.16 * uSat * smoothstep(0.25, 1.60, slope);
        // 等高线：100 m 细线 + 500 m 粗线，直接体现海拔差异（卫星模式下减淡，避免盖住影像纹理）
        float cM = contourBand(h, uContour);
        float cX = contourBand(h, uContour * 5.0);
        float cw = smoothstep(5.0, 45.0, h) * mix(1.0, 0.40, uSat);
        col *= 1.0 - 0.20 * cM * cw;
        col *= 1.0 - 0.38 * cX * cw;
        float wat2 = wat;
        vec3 wcol = vec3(0.16,0.36,0.47);
        col = mix(col, mix(col*0.8 + wcol*0.35, wcol, 0.5), wat2*0.9);
        if (!gl_FrontFacing) col = mix(col, vec3(0.045,0.085,0.135), 0.88);  // 板底压暗，不透光
        // 5 小时范围之外：统一深蓝色（不画边界线，水陆一致）
        float m = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r) * uMaskOn;
        col = mix(col, vec3(0.047,0.153,0.318), m);
        float d = length(vW - cameraPosition);
        float fog = 1.0 - exp(-uFogDensity * d);
        col = mix(col, uFog, clamp(fog, 0.0, 0.55) * (1.0 - 0.78 * m));
        gl_FragColor = vec4(col, 1.0);
      }`
  });
  terrain = new THREE.Mesh(g, mat);
  scene.add(terrain);

  // 侧裙：让地图看起来是一块浮空的地形板
  const sp = [], si = [];
  const edge = [];
  for (let i = 0; i <= N; i++) edge.push([i, 0]);
  for (let j = 1; j <= N; j++) edge.push([N, j]);
  for (let i = N - 1; i >= 0; i--) edge.push([i, N]);
  for (let j = N - 1; j >= 0; j--) edge.push([0, j]);
  edge.push([0, 0]);
  const BOT = -22, FLARE = 1.06;      // 基座深度与外扩系数（加宽底环，避免薄三角掉像素）
  for (let k = 0; k < edge.length - 1; k++) {
    const [i1, j1] = edge[k], [i2, j2] = edge[k + 1];
    const a = j1 * (N + 1) + i1, b = j2 * (N + 1) + i2;
    const pa = [pos[a * 3], pos[a * 3 + 1], pos[a * 3 + 2]];
    const pb = [pos[b * 3], pos[b * 3 + 1], pos[b * 3 + 2]];
    const qa = [pa[0] * FLARE, pa[1] * FLARE, BOT];
    const qb = [pb[0] * FLARE, pb[1] * FLARE, BOT];
    const base = sp.length / 3;
    sp.push(pa[0], pa[1], pa[2], pb[0], pb[1], pb[2], qa[0], qa[1], qa[2]);
    sp.push(pb[0], pb[1], pb[2], qb[0], qb[1], qb[2], qa[0], qa[1], qa[2]);
    si.push(base, base + 1, base + 2, base + 1, base + 3, base + 2);
  }
  const sg = new THREE.BufferGeometry();
  sg.setAttribute('position', new THREE.Float32BufferAttribute(sp, 3));
  sg.setIndex(si);
  sg.computeVertexNormals();
  skirt = new THREE.Mesh(sg, new THREE.MeshBasicMaterial({
    color: 0x0d2333, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2
  }));
  skirt.scale.set(1.0, 1.0, 1);
  scene.add(skirt);
}

/* ---------- 5 小时车程圈：遮罩 + 边界 ---------- */
const isoLabels = [];            // 边界 / 山峰 的 DOM 标签
let maskState = null;

function buildMaskTexture() {
  const W = 2048, H = 2048;
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, W, H);              // 白 = 范围外（渲染为深蓝）
  if (REGION && REGION.units) {
    g.fillStyle = '#000000';                                     // 黑 = 范围内
    REGION.units.forEach(u => (u.polygons || []).forEach(ring => {
      g.beginPath();
      ring.forEach((p, i) => {
        const x = (lonToU(p[0]) - U0) / (U1 - U0) * W;
        const y = (latToV(p[1]) - V0) / (V1 - V0) * H;
        if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
      });
      g.closePath(); g.fill();
    }));
  }
  const d = g.getImageData(0, 0, W, H).data;
  const out = new Uint8Array(W * H);
  let outside = 0;
  for (let i = 0; i < W * H; i++) {
    const b = d[i * 4] >= 128;
    out[i] = b ? 255 : 0;
    if (b) outside++;
  }
  const tex = new THREE.DataTexture(out, W, H, THREE.RedFormat, THREE.UnsignedByteType);
  tex.minFilter = tex.magFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  uni.uMask.value = tex;
  maskState = { data: out, W, H };
  return { ratio: outside / (W * H) };
}
function maskAt(u, v) {
  if (!maskState) return 0;
  const px = clamp(Math.floor(u * maskState.W), 0, maskState.W - 1);
  const py = clamp(Math.floor(v * maskState.H), 0, maskState.H - 1);
  return maskState.data[py * maskState.W + px] / 255;
}


/* ---------- 公路网图层（矢量瓦片 → 贴地 ribbon，屏幕宽度随相机距离自适应） ---------- */
const ROAD_STYLE = {
  motorway:  { color: '#ff4b3e', w: 1.9 },
  trunk:     { color: '#ff9f1c', w: 1.45 },
  primary:   { color: '#ffe066', w: 1.1 },
  secondary: { color: '#f2f6fa', w: 0.8 }
};
const roadGroup = new THREE.Group(); scene.add(roadGroup);
const roadMeshes = [];                    // [{ cls, mesh }]
const roadSamples = {};                   // 验收用：各等级抽样点 [[lon, lat], ...]
const roadUni = { uRoadW: { value: 1 }, uLift: { value: 0.5 }, uSize: { value: new THREE.Vector2(MW, MH) } };

function roadMaterial(cls) {
  const st = ROAD_STYLE[cls] || { color: '#ffffff', w: 1 };
  return new THREE.ShaderMaterial({
    uniforms: {
      uVex: uni.uVex, uMask: uni.uMask, uMaskOn: uni.uMaskOn,
      uRoadW: roadUni.uRoadW, uLift: roadUni.uLift, uSize: roadUni.uSize,
      uColor: { value: new THREE.Color(st.color) }, uW: { value: st.w }, uOpacity: { value: 0.96 }
    },
    vertexShader: `
      attribute vec3 aOff;
      uniform float uVex; uniform float uRoadW; uniform float uLift; uniform float uW; uniform vec2 uSize;
      varying vec2 vUv; varying float vEdge;
      void main(){
        vUv = vec2(position.x / uSize.x + 0.5, 0.5 - position.y / uSize.y);
        vEdge = aOff.z;
        vec3 p = position;
        p.xy += aOff.xy * (aOff.z * uRoadW * uW);
        p.z = p.z * uVex + uLift;
        gl_Position = projectionMatrix * viewMatrix * modelMatrix * vec4(p, 1.0);
      }`,
    fragmentShader: `
      uniform sampler2D uMask; uniform float uMaskOn; uniform vec3 uColor; uniform float uOpacity;
      varying vec2 vUv; varying float vEdge;
      void main(){
        float m = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r) * uMaskOn;
        float core = 1.0 - smoothstep(0.45, 1.0, abs(vEdge));
        float a = uOpacity * core * (1.0 - m);
        if (a < 0.02) discard;
        gl_FragColor = vec4(uColor, a);
      }`,
    transparent: true, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4
  });
}

function buildRoads() {
  if (!ROADS || !ROADS.data) return;
  const q = ROADS.meta.quant || 10000;
  const bin = atob(ROADS.data), n = bin.length;
  const buf = new ArrayBuffer(n), u8 = new Uint8Array(buf);
  for (let i = 0; i < n; i++) u8[i] = bin.charCodeAt(i);
  const dv = new DataView(buf);
  const byClass = {};
  let p = 0;
  while (p + 12 <= n) {
    const ci = dv.getUint16(p, true), cnt = dv.getUint16(p + 2, true);
    let qx = dv.getInt32(p + 4, true), qy = dv.getInt32(p + 8, true);
    p += 12;
    const cls = (ROADS.meta.classes || [])[ci] || 'secondary';
    const pts = [qx / q, qy / q];
    for (let i = 1; i < cnt && p + 4 <= n; i++) {
      qx += dv.getInt16(p, true); qy += dv.getInt16(p + 2, true); p += 4;
      pts.push(qx / q, qy / q);
    }
    (byClass[cls] || (byClass[cls] = [])).push(pts);
  }
  Object.keys(byClass).forEach(cls => {
    const pos = [], off = [], idx = [];
    let base = 0;
    byClass[cls].forEach((pts, li) => {
      const m = pts.length >> 1;
      if (m < 2) return;
      const wx = new Float32Array(m), wy = new Float32Array(m), wz = new Float32Array(m);
      for (let i = 0; i < m; i++) {
        const uv = uvOfLonLat(pts[i * 2], pts[i * 2 + 1]);
        wx[i] = (uv[0] - 0.5) * MW; wy[i] = (0.5 - uv[1]) * MH; wz[i] = elevAtU(uv[0], uv[1]) / 1000;
      }
      if (li % 97 === 0) {               // 抽样：每 97 段取中点，覆盖全图，供验收脚本定位像素
        const k = m >> 1;
        (roadSamples[cls] || (roadSamples[cls] = [])).push([pts[k * 2], pts[k * 2 + 1]]);
      }
      for (let i = 0; i < m; i++) {
        const i0 = i > 0 ? i - 1 : 0, i1 = i < m - 1 ? i + 1 : m - 1;
        let dx = wx[i1] - wx[i0], dy = wy[i1] - wy[i0];
        const L = Math.hypot(dx, dy) || 1;
        dx /= L; dy /= L;
        pos.push(wx[i], wy[i], wz[i], wx[i], wy[i], wz[i]);
        off.push(-dy, dx, -1, -dy, dx, 1);
      }
      for (let i = 0; i < m - 1; i++) {
        const a = base + i * 2;
        idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
      }
      base += m * 2;
    });
    if (!pos.length) return;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('aOff', new THREE.Float32BufferAttribute(off, 3));
    g.setIndex(idx);
    const mesh = new THREE.Mesh(g, roadMaterial(cls));
    mesh.frustumCulled = false;
    mesh.renderOrder = -1;               // 先于图钉的光环/光晕绘制
    roadGroup.add(mesh);
    roadMeshes.push({ cls, mesh });
  });
  roadGroup.visible = state.roadOn;
}

/* ---------- 地名图层（Canvas 2D 叠加：省 / 市 / 县 / 镇，可选显示到哪一级） ---------- */
const geoCanvas = document.getElementById('geo');
const gctx = geoCanvas ? geoCanvas.getContext('2d') : null;
let placeDpr = 1;
const PLACE_STYLE = {
  1: { size: 17, weight: 700, color: '#ffe9a8', halo: 'rgba(6,16,28,.92)', pad: 4 },
  2: { size: 14, weight: 700, color: '#ffffff', halo: 'rgba(6,16,28,.90)', pad: 3 },
  3: { size: 12.5, weight: 600, color: '#e6f1ff', halo: 'rgba(6,16,28,.86)', pad: 2 },
  4: { size: 11, weight: 500, color: '#d3e2f2', halo: 'rgba(6,16,28,.80)', pad: 1 }
};
const PL = (PLACES && PLACES.items ? PLACES.items : []).map(it => {
  const uv = uvOfLonLat(it[1], it[2]);
  const w = worldOfUV(uv[0], uv[1]);
  return { lv: it[0], lon: it[1], lat: it[2], name: it[3], rank: it[4] || 0,
           u: uv[0], v: uv[1], x: w.x, y: w.y, z: w.z, tw: 0, sx: 0, sy: 0 };
});
const placeStats = { cand: 0, drawn: 0, byLv: { 1: 0, 2: 0, 3: 0, 4: 0 } };
const placeFont = st => st.weight + ' ' + st.size + 'px "PingFang SC","Microsoft YaHei","Hiragino Sans GB",system-ui,sans-serif';
// 省 / 市是「必须尽量画出来」的层级：原位被图钉标签挡住时依次让位；县 / 镇只用原位
const PLACE_OFFS0 = [[0, 0]];
const PLACE_OFFS = [[0, 0], [0, -24], [0, 24], [-38, 0], [38, 0]];

function sizeGeoCanvas() {
  if (!geoCanvas) return;
  placeDpr = Math.min(window.devicePixelRatio || 1, 2);
  geoCanvas.width = Math.round(window.innerWidth * placeDpr);
  geoCanvas.height = Math.round(window.innerHeight * placeDpr);
}

function drawPlaces(w, h) {
  if (!gctx) return;
  gctx.setTransform(1, 0, 0, 1, 0, 0);
  gctx.clearRect(0, 0, geoCanvas.width, geoCanvas.height);
  placeStats.cand = 0; placeStats.drawn = 0;
  placeStats.byLv = { 1: 0, 2: 0, 3: 0, 4: 0 };
  placeStats.names = []; placeStats.boxes = [];
  if (!state.placeLv || !PL.length) return;
  gctx.setTransform(placeDpr, 0, 0, placeDpr, 0, 0);
  gctx.textAlign = 'center';
  gctx.textBaseline = 'alphabetic';
  gctx.lineJoin = 'round';
  const moving = isCamMoving();
  const cand = [];
  for (let i = 0; i < PL.length; i++) {
    const p = PL[i];
    if (p.lv > state.placeLv) continue;
    if (state.maskOn && maskAt(p.u, p.v) > 0.5) continue;      // 范围外（深蓝区）不标地名
    const s = screenOf({ x: p.x, y: p.y, z: p.z * state.vex + 0.2 });
    if (!(s.z < 1 && s.x > -60 && s.x < w + 60 && s.y > 70 && s.y < h + 30)) continue;
    p.sx = s.x; p.sy = s.y;
    cand.push(p);
  }
  cand.sort((a, b) => a.lv - b.lv || a.rank - b.rank);         // 省 > 市 > 县 > 镇，高级先占位
  placeStats.cand = cand.length;
  const boxes = [];
  pins.forEach(p => {
    const el = p.label;
    if (!el || el.style.display === 'none' || !el._w || !p.screen.vis) return;
    boxes.push([p.screen.x - el._w / 2, p.screen.y - 14 - el._h, p.screen.x + el._w / 2, p.screen.y - 14]);
  });
  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = l.kind === 'peakname' ? 46 : 34;
    boxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
  });
  for (let i = 0; i < cand.length; i++) {
    const p = cand[i], st = PLACE_STYLE[p.lv];
    if (!p.tw) { gctx.font = placeFont(st); p.tw = gctx.measureText(p.name).width; }
    const bx = moving ? p.sx : Math.round(p.sx), by = moving ? p.sy : Math.round(p.sy);
    const hw = p.tw / 2 + st.pad;
    const tries = p.lv <= 2 ? PLACE_OFFS : PLACE_OFFS0;
    let px = 0, py = 0, ok = false;
    for (let t = 0; t < tries.length && !ok; t++) {
      const tx = bx + tries[t][0], ty = by + tries[t][1];
      const tTop = ty - st.size - 1, tBot = ty + 3;
      let hit = false;
      for (let k = 0; k < boxes.length; k++) {
        const b = boxes[k];
        if (tx + hw > b[0] && tx - hw < b[2] && tBot > b[1] && tTop < b[3]) { hit = true; break; }
      }
      if (!hit) { px = tx; py = ty; ok = true; }
    }
    if (!ok) continue;
    const x = px, y = py, top = y - st.size - 1, bot = y + 3;
    boxes.push([x - hw, top, x + hw, bot]);
    gctx.font = placeFont(st);
    gctx.lineWidth = 3;
    gctx.strokeStyle = st.halo;
    gctx.strokeText(p.name, x, y);
    gctx.fillStyle = st.color;
    gctx.fillText(p.name, x, y);
    placeStats.drawn++;
    placeStats.byLv[p.lv] = (placeStats.byLv[p.lv] || 0) + 1;
    if (placeStats.names.length < 1500) {
      placeStats.names.push([p.lv, p.lon, p.lat, p.name]);
      placeStats.boxes.push([x - hw, top, x + hw, bot]);
    }
  }
}

/* ---------- 底图纹理管理 ----------
   三套底图：map（OSM 栅格，含公路）/ noroads（OSM 栅格，去掉四级公路）/ sat（卫星影像）。
   同一时刻只保留一张纹理（各 5632×5888，三张同时驻留显存太重），切换时释放旧纹理。 */
const baseTex = { kind: null, tex: null, loading: null };
function makeBaseTexture(img) {
  // 底图按 GPU 支持的最大纹理尺寸上传（防止超限导致白屏），不做人为缩小
  const maxTex = renderer.capabilities.maxTextureSize || 4096;
  const k = Math.min(1, maxTex / Math.max(img.width, img.height));
  let src = img;
  if (k < 1) {
    const c = document.createElement('canvas');
    c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    src = c;
  }
  const tex = new THREE.Texture(src);
  tex.flipY = false;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.generateMipmaps = true;
  tex.anisotropy = renderer.capabilities.getMaxAnisotropy();   // 倾斜视角下文字不糊的关键
  tex.needsUpdate = true;
  return tex;
}
// 当前应该用哪张底图：卫星模式 → sat；地图模式下公路网图层开着 → map，关掉 → noroads
function desiredBaseKind() {
  if (state.mapMode === 'sat' && SAT_URL) return 'sat';
  if (!state.roadOn && NOROAD_URL) return 'noroads';
  return 'map';
}
async function applyBaseTexture(force) {
  const kind = desiredBaseKind();
  if (!force && baseTex.kind === kind) return kind;
  if (baseTex.loading === kind) return kind;
  baseTex.loading = kind;
  const url = { map: ATLAS_URL, noroads: NOROAD_URL, sat: SAT_URL }[kind] || ATLAS_URL;
  const img = await loadImage(url);
  const tex = makeBaseTexture(img);
  if (baseTex.tex) baseTex.tex.dispose();          // 同一时刻只驻留一张底图
  baseTex.tex = tex; baseTex.kind = kind; baseTex.loading = null;
  uni.uMap.value = tex;
  return kind;
}

/* ---------- 图层开关 ---------- */
function setBaseMode(mode) {
  mode = mode === 'sat' && SAT_URL ? 'sat' : 'map';
  state.mapMode = mode;
  uni.uSat.value = mode === 'sat' ? 1 : 0;
  document.querySelectorAll('#baseSeg button').forEach(b => b.classList.toggle('on', b.dataset.mode === mode));
  applyBaseTexture(false);
}
function setRoad(on) {
  state.roadOn = !!on;
  roadGroup.visible = state.roadOn;
  const b = document.getElementById('roadBtn');
  if (b) b.classList.toggle('on', state.roadOn);
  applyBaseTexture(false);          // 地图模式：关掉公路网 ⇒ 底图也换成无公路版本
}
function setRoadClass(cls, on) {
  roadMeshes.forEach(r => { if (r.cls === cls) r.mesh.visible = !!on; });
  const cb = document.querySelector('#roadCls input[data-cls="' + cls + '"]');
  if (cb) cb.checked = !!on;
}
function setPlaceLv(lv) {
  state.placeLv = clamp(lv | 0, 0, 4);
  document.querySelectorAll('#placeSeg button').forEach(b => b.classList.toggle('on', +b.dataset.lv === state.placeLv));
}
function setBase(on) {
  state.baseOn = !!on;
  uni.uBase.value = state.baseOn ? 1 : 0;
  const cb = document.getElementById('lyBase');
  if (cb) cb.checked = state.baseOn;
}
function buildRoadLegend() {
  const host = document.getElementById('roadCls');
  if (!host || !ROADS) return;
  const labels = ROADS.meta.labels || {}, counts = ROADS.meta.counts || {};
  host.innerHTML = (ROADS.meta.classes || []).slice().reverse().map(cls => {
    const st = ROAD_STYLE[cls] || { color: '#fff' };
    return '<label class="ly-row"><input type="checkbox" data-cls="' + cls + '" checked>' +
           '<i class="lg-bar" style="background:' + st.color + ';height:4px"></i>' +
           '<span>' + (labels[cls] || cls) + '</span><span class="ly-n">' + (counts[cls] || 0) + ' 段</span></label>';
  }).join('');
}

/* 标签：边界说明 + 主要山峰海拔 */
function addIsoLabel(kind, text, u, v) {
  const el = document.createElement('div');
  el.className = kind === 'peak' ? 'lbl peak' : (kind === 'peakname' ? 'lbl peakname' : 'lbl edge');
  el.textContent = text;
  labelHost.appendChild(el);
  const w = worldOfUV(u, v);
  isoLabels.push({ el, world: w, kind });
}
/* 山区景区：标签显示「景区名」而不是海拔。
   判定：标签含 名山 / 森林公园 / 丹霞 / 山岳，或名字带「山/岭/峰」且所在地海拔 ≥ 150 m。 */
const MOUNTAIN_TAG = /名山|森林公园|丹霞|山岳|地质公园/;
const MOUNTAIN_NAME = /[山岭峰]/;
function elevOfSpot(s) { const [u, v] = uvOfSpot(s); return elevAtU(u, v); }
function isMountainSpot(s) {
  if (MOUNTAIN_TAG.test(s.tag || '')) return true;
  return MOUNTAIN_NAME.test(s.name || '') && elevOfSpot(s) >= 150;
}
const shortName = s => (s.name || '').replace(/[（(].*?[)）]/g, '').replace(/风景区|风景名胜区|景区$/g, '').trim() || s.name;
function buildPeakLabels() {
  // 山峰：局部极大值，范围内且 ≥700 m
  const peaks = [];
  for (let j = 1; j < GH - 1; j++) {
    for (let i = 1; i < GW - 1; i++) {
      const v0 = ELEV_RAW[j * GW + i];
      if (v0 * ESC < 700) continue;
      let isMax = true;
      for (let dj = -1; dj <= 1 && isMax; dj++) {
        for (let di = -1; di <= 1; di++) {
          if (!di && !dj) continue;
          if (ELEV_RAW[(j + dj) * GW + (i + di)] > v0) { isMax = false; break; }
        }
      }
      if (!isMax) continue;
      const u = i / (GW - 1), v = j / (GH - 1);
      if (u < 0.05 || u > 0.95 || v < 0.05 || v > 0.95) continue;
      if (maskAt(u, v) > 0.5) continue;                      // 圈外（压黑区）不标注
      peaks.push({ u, v, h: elevAtU(u, v), named: false });
    }
  }
  peaks.sort((a, b) => b.h - a.h);

  // 1) 山区景区：在景区周边 ~9 km 内找最高点，标「⛰ 景区名」
  const R = 9 / (EARTH_CIRC / 360);                         // 9 km ≈ 0.081° 经度
  const mSpots = SPOTS.filter(isMountainSpot);
  mSpots.forEach(s => {
    let best = null;
    peaks.forEach(p => {
      if (p.named) return;
      const dLon = (p.u - uvOfSpot(s)[0]) * (LON1 - LON0), dLat = (p.v - uvOfSpot(s)[1]) * (LAT_TOP - LAT_BOT);
      if (Math.hypot(dLon, dLat) > R) return;
      if (!best || p.h > best.h) best = p;
    });
    if (best) {
      best.named = true;
      addIsoLabel('peakname', '⛰ ' + shortName(s), best.u, best.v);
    } else {
      // 景区附近没有 ≥700 m 的独立山峰（如金山、茅山）：直接标在景区坐标上
      const [u, v] = uvOfSpot(s);
      if (maskAt(u, v) <= 0.5) addIsoLabel('peakname', '⛰ ' + shortName(s), u, v);
    }
  });

  // 2) 其余无主山峰：仍然标海拔，但避开已命名景区 14 km 范围内（山区景区不再出现海拔数字）
  const R2 = 14 / (EARTH_CIRC / 360);
  let rest = 0;
  peaks.forEach(p => {
    if (p.named || rest >= 8) return;
    const near = mSpots.some(s => {
      const uv = uvOfSpot(s);
      return Math.hypot((p.u - uv[0]) * (LON1 - LON0), (p.v - uv[1]) * (LAT_TOP - LAT_BOT)) <= R2;
    });
    if (near) return;
    rest++;
    addIsoLabel('peak', '▲ ' + Math.round(p.h) + ' m', p.u, p.v);
  });
  peakLabelStats.mountains = mSpots.length;
  peakLabelStats.named = isoLabels.filter(l => l.kind === 'peakname').length;
  peakLabelStats.alt = isoLabels.filter(l => l.kind === 'peak').length;
}
const peakLabelStats = { mountains: 0, named: 0, alt: 0 };

/* ---------- 图钉 ---------- */
const pinGroup = new THREE.Group(); scene.add(pinGroup);
const pins = [];
function haloTexture() {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d');
  const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, 'rgba(255,255,255,1)');
  gr.addColorStop(0.28, 'rgba(255,225,180,.75)');
  gr.addColorStop(1, 'rgba(255,190,120,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c); return t;
}
const HALO_TEX = haloTexture();

/* ---------- 景区等级（A 级旅游景区）：环/光晕颜色 = 等级，头球大小 = 级别，5A 双环 ---------- */
const LEVELS = {
  '5A': { color: '#ffd23f', head: 1.45, glow: 0.34, ring2: true },
  '4A': { color: '#ff6b5e', head: 1.22, glow: 0.20, ring2: false },
  '3A': { color: '#4cc9f0', head: 1.06, glow: 0.10, ring2: false },
  '2A': { color: '#9fb3c8', head: 1.00, glow: 0.00, ring2: false },
  '1A': { color: '#7d8b99', head: 1.00, glow: 0.00, ring2: false }
};
const levelOf = s => (s.level && LEVELS[s.level]) ? LEVELS[s.level] : null;
function lvChip(s) {
  return levelOf(s) ? `<i class="lv lv${s.level.charAt(0)}">${s.level}</i>` : '';
}
function buildLevelLegend() {
  const host = document.getElementById('lvLegend');
  if (!host) return;
  const cnt = {};
  SPOTS.forEach(s => { const k = s.level || '无'; cnt[k] = (cnt[k] || 0) + 1; });
  let html = '';
  ['5A', '4A', '3A', '2A', '1A'].forEach(k => {
    if (!cnt[k]) return;
    html += `<div class="lg-row"><i class="lv lv${k.charAt(0)}">${k}</i>${k} 级景区 · ${cnt[k]} 处${k === '5A' ? ' · 双环' : ''}</div>`;
  });
  html += `<div class="lg-row"><span class="lg-bar" style="background:transparent;border:1px dashed rgba(255,255,255,.35)"></span>未评级 · ${cnt['无'] || 0} 处</div>`;
  host.innerHTML = html;
}

function buildPins() {
  const geo = {
    cone: new THREE.ConeGeometry(0.34, 0.9, 16),
    ball: new THREE.SphereGeometry(0.30, 20, 14),
    ring: new THREE.RingGeometry(0.85, 1.12, 40),
    ring2: new THREE.RingGeometry(1.38, 1.66, 48),
    disc: new THREE.CircleGeometry(0.62, 24),
    beam: new THREE.CylinderGeometry(0.12, 0.30, 1, 12, 1, true)
  };
  SPOTS.forEach(s => {
    const tier = TIERS[s.tier];
    const col = new THREE.Color(tier.color);
    const lv = levelOf(s);
    const lvCol = lv ? new THREE.Color(lv.color) : null;
    const g = new THREE.Group();
    const w = worldOfSpot(s);
    g.position.set(w.x, w.y, w.z);

    const H = Math.max(1.2, tier.height - 0.55);
    const cone = new THREE.Mesh(geo.cone, new THREE.MeshPhongMaterial({
      color: col.clone().multiplyScalar(0.92), emissive: col.clone().multiplyScalar(0.16), shininess: 40
    }));
    cone.rotation.x = Math.PI;
    cone.scale.y = H / 0.9;
    cone.position.y = H / 2;
    const head = new THREE.Mesh(geo.ball, new THREE.MeshPhongMaterial({
      color: col.clone(), emissive: col.clone().multiplyScalar(0.45), shininess: 120, specular: 0xffffff
    }));
    head.position.y = tier.height;
    if (lv) head.scale.setScalar(lv.head);
    const disc = new THREE.Mesh(geo.disc, new THREE.MeshBasicMaterial({
      color: 0x000000, transparent: true, opacity: 0.35, depthWrite: false
    }));
    disc.rotation.x = -Math.PI / 2; disc.position.y = 0.05;
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({
      map: HALO_TEX, color: (lvCol || col).clone(), blending: THREE.AdditiveBlending,
      depthWrite: false, transparent: true, opacity: 0
    }));
    halo.position.y = tier.height; halo.scale.setScalar(lv ? 4.2 * (0.9 + 0.1 * lv.head) : 4.2);
    const ring = new THREE.Mesh(geo.ring, new THREE.MeshBasicMaterial({
      color: (lvCol || col).clone(), transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false
    }));
    ring.rotation.x = -Math.PI / 2; ring.position.y = 0.06;
    let ring2 = null;
    if (lv && lv.ring2) {                      // 5A：外加第二圈环，双环 = 最高级
      ring2 = new THREE.Mesh(geo.ring2, new THREE.MeshBasicMaterial({
        color: lvCol.clone(), transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false
      }));
      ring2.rotation.x = -Math.PI / 2; ring2.position.y = 0.07;
    }
    const beam = new THREE.Mesh(geo.beam, new THREE.MeshBasicMaterial({
      color: col.clone(), transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
      depthWrite: false, side: THREE.DoubleSide
    }));
    beam.position.y = tier.height / 2;

    g.add(disc, cone, head, halo, ring, beam);
    if (ring2) g.add(ring2);
    pinGroup.add(g);
    pins.push({ spot: s, g, head, halo, ring, ring2, beam, cone, disc, tier, lv, world: w, label: null, screen: { x: 0, y: 0, vis: false } });
  });
}

/* ---------- 标签 DOM ---------- */
const labelHost = document.getElementById('labels');
function buildLabels() {
  pins.forEach(p => {
    const d = document.createElement('div');
    d.className = 'lbl';
    if (p.lv) {
      const b = document.createElement('i');
      b.className = 'lv lv' + p.spot.level.charAt(0);
      b.textContent = p.spot.level;
      d.appendChild(b);
    }
    d.appendChild(document.createTextNode(p.spot.name));
    d.addEventListener('click', e => { e.stopPropagation(); selectSpot(p.spot.id, true); });
    labelHost.appendChild(d);
    p.label = d;
  });
}

/* ---------- 灯光（供图钉使用） ---------- */
scene.add(new THREE.AmbientLight(0xbfd4e6, 1.05));
const sun = new THREE.DirectionalLight(0xffffff, 1.15);
sun.position.set(-260, 320, 420);
scene.add(sun);

/* ---------- 相机 ---------- */
function camCenterWorld() {
  const u = lonToU(state.cur.lon), v = latToV(state.cur.lat);
  return { x: ((u - U0) / (U1 - U0) - 0.5) * MW, y: (0.5 - (v - V0) / (V1 - V0)) * MH };
}
function updateCamera() {
  const c = camCenterWorld();
  const d = state.cur.dist, p = state.cur.pitch, b = state.cur.bearing;
  const cp = Math.cos(p), sp = Math.sin(p);
  camera.position.set(
    c.x + d * cp * Math.sin(b),
    c.y - d * cp * Math.cos(b),
    c.y * 0 + d * sp
  );
  camera.lookAt(c.x, c.y, 0);
  const s = state.cur.dist / 150;
  pins.forEach(p => { p.g.scale.setScalar(s); p.g.position.z = p.world.z * state.vex; });
}

/* ---------- 拾取 ---------- */
const v3 = new THREE.Vector3();
function screenOf(world) {
  v3.set(world.x, world.y, world.z).project(camera);
  return { x: (v3.x * 0.5 + 0.5) * canvas.clientWidth, y: (-v3.y * 0.5 + 0.5) * canvas.clientHeight, z: v3.z };
}

function camTargetWorld() {
  const u = (lonToU(state.cam.lon) - U0) / (U1 - U0), v = (latToV(state.cam.lat) - V0) / (V1 - V0);
  return { x: (u - 0.5) * MW, y: (0.5 - v) * MH };
}
function setCamTargetWorld(x, y) {
  const u = clamp(x / MW + 0.5, -0.15, 1.15), v = clamp(0.5 - y / MH, -0.15, 1.15);
  state.cam.lon = (u * (U1 - U0) + U0) * 360 - 180;
  state.cam.lat = latFromMercY((0.5 - (v * (V1 - V0) + V0)) * 2 * Math.PI);
}

/* ---------- 交互控制 ---------- */
let dragging = false, dragMode = 0, lastX = 0, lastY = 0, moved = 0;
canvas.addEventListener('pointerdown', e => {
  dragging = true; moved = 0; lastX = e.clientX; lastY = e.clientY;
  // 左键长按拖动 = 平移；Ctrl+左键 或 右键长按拖动 = 调整水平角度（上下同时调俯仰）
  dragMode = (e.button === 2 || e.ctrlKey) ? 1 : 0;
  canvas.classList.add('dragging');
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', e => {
  if (!dragging) {
    const p = pick(e.clientX, e.clientY);
    canvas.style.cursor = p ? 'pointer' : '';
    return;
  }
  const dx = e.clientX - lastX, dy = e.clientY - lastY;
  lastX = e.clientX; lastY = e.clientY; moved += Math.abs(dx) + Math.abs(dy);
  if (dragMode === 1) {
    state.cam.bearing -= dx * 0.0042;
    state.cam.pitch = clamp(state.cam.pitch + dy * 0.0035, 0.16, 1.45);
  } else {
    // 平移：屏幕位移 → 地面位移。考虑方位角与俯仰造成的纵向压缩，
    // 保证「抓住的那块地面」跟着鼠标走（旧实现忽略方位角，转过视角就平移跑偏）。
    const b = state.cur.bearing, sinP = Math.max(0.28, Math.sin(state.cur.pitch));
    const ppk = canvas.clientHeight / (2 * state.cur.dist * Math.tan(45 * Math.PI / 360));
    const fx = -Math.sin(b), fy = Math.cos(b);      // 屏幕「上」= 地面前方
    const rx = Math.cos(b), ry = Math.sin(b);       // 屏幕「右」= 地面右方
    const wx = (-dx * rx + dy * fx / sinP) / ppk;
    const wy = (-dx * ry + dy * fy / sinP) / ppk;
    const c = camTargetWorld();
    setCamTargetWorld(c.x + wx, c.y + wy);
  }
});
function endDrag(e) {
  if (dragging && moved < 6) {
    const p = pick(e.clientX, e.clientY);
    if (p) selectSpot(p.spot.id, true);
  }
  dragging = false; canvas.classList.remove('dragging');
}
canvas.addEventListener('pointerup', endDrag);
canvas.addEventListener('pointercancel', () => { dragging = false; canvas.classList.remove('dragging'); });
canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  state.cam.dist = clamp(state.cam.dist * Math.exp(clamp(e.deltaY, -220, 220) * 0.0011), 26, 1700);
}, { passive: false });

// 触摸：双指缩放
let pinch = null;
canvas.addEventListener('touchstart', e => {
  if (e.touches.length === 2) {
    pinch = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
  }
}, { passive: true });
canvas.addEventListener('touchmove', e => {
  if (e.touches.length === 2 && pinch) {
    const d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
    state.cam.dist = clamp(state.cam.dist * (pinch / d), 26, 1700);
    pinch = d;
  }
}, { passive: true });
canvas.addEventListener('touchend', () => { pinch = null; }, { passive: true });

function pick(cx, cy) {
  const r = canvas.getBoundingClientRect();
  const x = cx - r.left, y = cy - r.top;
  let best = null, bd = 26;
  pins.forEach(p => {
    if (!p.screen.vis) return;
    const d = Math.hypot(p.screen.x - x, p.screen.y - y);
    if (d < bd) { bd = d; best = p; }
  });
  return best;
}

/* ---------- 侧栏 ---------- */
const listEl = document.getElementById('list');
const sidebar = document.getElementById('sidebar');
const detail = document.getElementById('detail');
const searchEl = document.getElementById('q');
const sortEl = document.getElementById('sort');

function driveText(min) {
  const h = Math.floor(min / 60), m = min % 60;
  return h ? `${h}h${String(m).padStart(2, '0')}m` : `${m}m`;
}
function kmText(min) { return Math.round(min * 1.45); }

function sortedSpots() {
  let arr = SPOTS.slice();
  const q = state.query.trim().toLowerCase();
  if (q) arr = arr.filter(s => (s.name + s.en + s.city + s.tag).toLowerCase().includes(q));
  if (state.sortBy === 'drive') arr.sort((a, b) => a.driveMin - b.driveMin);
  else if (state.sortBy === 'tier') arr.sort((a, b) => a.tier.localeCompare(b.tier) || a.driveMin - b.driveMin);
  else if (state.sortBy === 'city') arr.sort((a, b) => a.city.localeCompare(b.city, 'zh') || a.driveMin - b.driveMin);
  return arr;
}
function renderList() {
  const arr = sortedSpots();
  const frag = document.createDocumentFragment();
  let lastTier = '';
  arr.forEach(s => {
    if (!state.tierFilter[s.tier]) return;
    if (s.tier !== lastTier) {
      lastTier = s.tier;
      const h = document.createElement('div');
      h.className = 'grp';
      h.textContent = TIERS[s.tier].name;
      frag.appendChild(h);
    }
    const d = document.createElement('div');
    d.className = 'item' + (state.active === s.id ? ' on' : '');
    d.dataset.id = s.id;
    d.innerHTML = `<span class="dot" style="background:${TIERS[s.tier].color}"></span>
      <span class="nm"><b>${lvChip(s)}${s.name}</b><span>${s.city} · ${s.tag}</span></span>
      <span class="dr">${driveText(s.driveMin)}<br>${kmText(s.driveMin)}km</span>`;
    d.addEventListener('click', () => selectSpot(s.id, true));
    frag.appendChild(d);
  });
  listEl.innerHTML = '';
  listEl.appendChild(frag);
  document.getElementById('cnt').textContent = `${arr.filter(s => state.tierFilter[s.tier]).length} 站`;
}

/* ---------- 详情面板 ---------- */
function renderDetail(s) {
  const ph = PHOTOS[s.id];
  const tier = TIERS[s.tier];
  const src = ph ? `<a href="${ph.sourceUrl}" target="_blank" rel="noopener">${ph.source}</a>` : '';
  const [su, sv] = uvOfSpot(s);
  const sel = Math.round(elevAtU(su, sv));
  detail.innerHTML = `
    <button class="d-close" id="closeDetail" title="关闭详情">✕</button>
    <div class="d-photo">
      ${ph ? `<img src="${ph.data}" alt="${s.name}">` : ''}
      <div class="d-cap">图片来源：${src}${ph && ph.title ? ' · ' + ph.title : ''}</div>
    </div>
    <div class="d-body">
      <div class="d-hd">
        <div style="flex:1">
          <h2>${s.name}</h2>
          <div class="d-en">${s.en}</div>
        </div>
        <div class="d-badge" style="background:${tier.color}22;color:${tier.color};border:1px solid ${tier.color}66">${tier.name}</div>
      </div>
      <div class="d-meta">
        <span>📍 ${s.city} · ${s.lat.toFixed(4)}, ${s.lon.toFixed(4)}</span>
        <span>🚗 单程约 ${driveText(s.driveMin)} / ${kmText(s.driveMin)} km</span>
        <span>⛰ 海拔 ${sel} m</span>
        <span>🏷 ${s.tag}</span>
        ${s.level ? `<span>🏞 ${s.level} 级景区${s.area ? ' · ' + s.area : ''}</span>` : (s.area ? `<span>🏞 ${s.area}</span>` : '')}${s.lvConf === 'low' ? '<span>⚠ 等级口径存疑（非官方名录来源）</span>' : ''}
      </div>
      <div class="d-sec"><h4>● 主要看点</h4><p>${s.spot}</p></div>
      <div class="d-sec tips"><h4>● 游玩 tips</h4><p>${s.tips}</p></div>
      <div class="d-acts">
        <button class="tbtn" data-act="prev">◀ 上一站</button>
        <button class="tbtn" data-act="focus">◎ 定位</button>
        <button class="tbtn" data-act="next">下一站 ▶</button>
      </div>
      <div class="d-src">底图 © OpenStreetMap contributors（经本地缓存）· 高程 © AWS terrain-tiles / Mapzen（CC-BY）· 照片版权归原作者与来源站点所有，本页仅作个人旅行规划参考。</div>
    </div>`;
  detail.classList.remove('hidden');
  detail.querySelectorAll('.d-acts .tbtn').forEach(b => {
    b.addEventListener('click', () => {
      const a = b.dataset.act;
      if (a === 'prev') step(-1);
      else if (a === 'next') step(1);
      else focusSpot(s.id);
    });
  });
}

/* ---------- 选择 / 导览 ---------- */
function selectSpot(id, fly) {
  const s = SPOTS.find(x => x.id === id);
  if (!s) return;
  state.active = id;
  renderDetail(s);
  renderList();
  pins.forEach(p => p.label.classList.toggle('act', p.spot.id === id));
  if (fly) focusSpot(id);
  updateTourUI();
}
function focusSpot(id) {
  const s = SPOTS.find(x => x.id === id);
  if (!s) return;
  const tier = TIERS[s.tier];
  state.cam.lon = s.lon; state.cam.lat = s.lat;
  state.cam.dist = { A: 62, B: 92, C: 128, D: 168 }[s.tier];
  state.cam.pitch = 0.95;
}
function step(dir) {
  const idx = state.order.indexOf(state.active);
  const n = state.order.length;
  const next = ((idx < 0 ? 0 : idx + dir) + n) % n;
  selectSpot(state.order[next], true);
}

let tourTimer = null;
function playTour() {
  state.playing = true; updateTourUI();
  if (!tourTimer) {
    tourTimer = setInterval(() => {
      if (state.playing) step(1);
    }, 6500);
  }
}
function pauseTour() { state.playing = false; updateTourUI(); }
function toggleTour() { state.playing ? pauseTour() : playTour(); }
function updateTourUI() {
  const btn = document.getElementById('playBtn');
  if (btn) { btn.textContent = state.playing ? '⏸ 暂停导览' : '▶ 自动导览'; btn.classList.toggle('on', state.playing); }
  const idx = state.order.indexOf(state.active);
  const s = SPOTS.find(x => x.id === state.active);
  const now = document.getElementById('tourNow');
  if (now) now.innerHTML = idx >= 0 ? `<b>${s ? s.name : ''}</b> · 第 ${idx + 1}/${state.order.length} 站` : `共 ${state.order.length} 站`;
  const prog = document.getElementById('prog');
  if (prog) prog.firstElementChild.style.width = (idx >= 0 ? (idx + 1) / state.order.length * 100 : 0) + '%';
}

/* ---------- 控件 ---------- */
function bindUI() {
  document.getElementById('playBtn').addEventListener('click', toggleTour);
  document.getElementById('prevBtn').addEventListener('click', () => step(-1));
  document.getElementById('nextBtn').addEventListener('click', () => step(1));
  document.getElementById('speedBtn').addEventListener('click', e => {
    state.speed = state.speed === 1 ? 2 : (state.speed === 2 ? 0.5 : 1);
    e.target.textContent = state.speed + '×';
    if (tourTimer) { clearInterval(tourTimer); tourTimer = null; if (state.playing) playTour(); }
  });
  document.getElementById('sideToggle').addEventListener('click', () => {
    sidebar.classList.toggle('collapsed');
    setTimeout(onResize, 340);
  });
  const isoBtn = document.getElementById('isoBtn');
  if (isoBtn) {
    isoBtn.classList.toggle('on', state.maskOn);
    isoBtn.addEventListener('click', () => {
      state.maskOn = !state.maskOn;
      uni.uMaskOn.value = state.maskOn ? 1 : 0;
      isoBtn.classList.toggle('on', state.maskOn);
    });
  }
  detail.addEventListener('click', e => {
    if (e.target.closest('#closeDetail')) detail.classList.add('hidden');
  });
  document.getElementById('viewAll').addEventListener('click', () => {
    state.cam.lon = (LON0 + LON1) / 2; state.cam.lat = (LAT_TOP + LAT_BOT) / 2;
    state.cam.dist = 1080; state.cam.pitch = 0.74; state.cam.bearing = -0.35;
  });
  document.getElementById('viewSH').addEventListener('click', () => {
    state.cam.lon = 121.47; state.cam.lat = 31.23; state.cam.dist = 78; state.cam.pitch = 1.02;
  });
  const vex = document.getElementById('vex'), sunAz = document.getElementById('sunaz');
  vex.addEventListener('input', e => {
    state.vex = parseFloat(e.target.value);
    uni.uVex.value = state.vex;
    document.getElementById('vexv').textContent = state.vex.toFixed(1) + '×';
  });
  sunAz.addEventListener('input', e => {
    const a = parseFloat(e.target.value) * Math.PI / 180;
    uni.uSun.value.set(Math.sin(a) * 0.72, -Math.cos(a) * 0.72, 0.66).normalize();
  });
  const tintEl = document.getElementById('tint');
  if (tintEl) tintEl.addEventListener('input', e => {
    state.tint = parseFloat(e.target.value);
    uni.uTint.value = state.tint;
    document.getElementById('tintv').textContent = Math.round(state.tint * 100) + '%';
  });
  searchEl.addEventListener('input', e => { state.query = e.target.value; renderList(); });
  sortEl.addEventListener('change', e => { state.sortBy = e.target.value; renderList(); });
  document.querySelectorAll('.chip').forEach(ch => {
    ch.addEventListener('click', () => {
      const t = ch.dataset.tier;
      state.tierFilter[t] = !state.tierFilter[t];
      ch.classList.toggle('off', !state.tierFilter[t]);
      renderList();
      pins.forEach(p => { p.hidden = !state.tierFilter[p.spot.tier]; });
    });
  });
  window.addEventListener('keydown', e => {
    if (e.target.tagName === 'INPUT') return;
    if (e.code === 'Space') { e.preventDefault(); toggleTour(); }
    else if (e.code === 'ArrowRight') step(1);
    else if (e.code === 'ArrowLeft') step(-1);
    else if (e.code === 'Escape') detail.classList.add('hidden');
  });
  const roadBtn = document.getElementById('roadBtn');
  if (roadBtn) {
    roadBtn.classList.toggle('on', state.roadOn);
    roadBtn.addEventListener('click', () => setRoad(!state.roadOn));
  }
  document.querySelectorAll('#roadCls input').forEach(cb => {
    cb.addEventListener('change', () => setRoadClass(cb.dataset.cls, cb.checked));
  });
  document.querySelectorAll('#placeSeg button').forEach(b => {
    b.addEventListener('click', () => setPlaceLv(parseInt(b.dataset.lv, 10)));
  });
  document.querySelectorAll('#baseSeg button').forEach(b => {
    b.addEventListener('click', () => setBaseMode(b.dataset.mode));
  });
  setBaseMode(state.mapMode);
  const baseCb = document.getElementById('lyBase');
  if (baseCb) {
    baseCb.checked = state.baseOn;
    baseCb.addEventListener('change', () => setBase(baseCb.checked));
  }
  setPlaceLv(state.placeLv);
  window.addEventListener('resize', onResize);
}

/* ---------- 渲染循环 ---------- */
let raf = 0;
// 相机是否仍在缓动：静止时标签吸附整数像素（文字最锐利），运动时用小数像素（避免逐帧 ±1px 跳变）
function isCamMoving() {
  const c = state.cur, t = state.cam;
  return Math.abs(c.lon - t.lon) > 0.004 || Math.abs(c.lat - t.lat) > 0.004 ||
         Math.abs(c.dist - t.dist) > 0.4 || Math.abs(c.pitch - t.pitch) > 0.002 ||
         Math.abs(c.bearing - t.bearing) > 0.002;
}
// 用实测像素做居中偏移：translate(-50%,-100%) 在奇数宽高下会落在半像素上，文字发虚
function placeLabel(el, x, y) {
  if (el._dirty || el._cls !== el.className) {
    el._cls = el.className; el._dirty = false;
    el._w = el.offsetWidth; el._h = el.offsetHeight;
  }
  const ox = Math.round(el._w / 2), oy = el._h;
  const moving = isCamMoving();
  const tx = moving ? x : Math.round(x), ty = moving ? y : Math.round(y);
  el.style.transform = `translate3d(${tx - ox}px,${ty - oy}px,0)`;
}
function hideLabel(el) { el.style.display = 'none'; el._dirty = true; }
function tick() {
  raf = requestAnimationFrame(tick);
  const c = state.cur, t = state.cam, k = 0.14;
  c.lon = lerp(c.lon, t.lon, k);
  c.lat = lerp(c.lat, t.lat, k);
  c.bearing = lerp(c.bearing, t.bearing, k);
  c.pitch = lerp(c.pitch, t.pitch, k);
  c.dist = Math.exp(lerp(Math.log(c.dist), Math.log(t.dist), k));
  updateCamera();

  const dist = c.dist;
  const zoomGate = { A: 9999, B: 520, C: 330, D: 235 };
  const w = canvas.clientWidth, h = canvas.clientHeight;
  pins.forEach(p => {
    if (p.hidden) { hideLabel(p.label); p.screen.vis = false; return; }
    const wp = p.g.position;
    const s = screenOf({ x: wp.x, y: wp.y, z: wp.z + p.tier.height * (dist / 150) });
    const vis = s.z < 1 && s.x > -80 && s.x < w + 80 && s.y > -40 && s.y < h + 40;
    p.screen.x = s.x; p.screen.y = s.y; p.screen.vis = vis;
    const show = vis && (p.spot.id === state.active || dist < zoomGate[p.spot.tier]);
    if (show) {
      p.label.style.display = 'block';
      p.label.style.opacity = p.spot.id === state.active ? '1' : (dist < zoomGate[p.spot.tier] * 0.6 ? '0.95' : '0.7');
      p.label.classList.toggle('tiny', p.spot.id !== state.active && dist > 300);
      placeLabel(p.label, s.x, s.y - 14);
    } else {
      hideLabel(p.label);
    }
    // 高亮：仅当前站发光
    const on = p.spot.id === state.active;
    const pulse = 0.5 + 0.5 * Math.sin(performance.now() / 380);
    const lv = p.lv;
    p.halo.material.opacity = on ? 0.55 + 0.45 * pulse : (lv ? lv.glow : 0);
    p.halo.visible = on || !!(lv && lv.glow > 0);
    p.ring.material.opacity = on ? 0.35 + 0.45 * pulse : (lv ? 0.62 : 0);
    p.ring.visible = on || !!lv;
    if (p.ring2) { p.ring2.material.opacity = on ? 0.30 + 0.40 * pulse : 0.50; p.ring2.visible = true; }
    p.beam.material.opacity = on ? 0.16 + 0.14 * pulse : 0;
    p.beam.visible = on;
    p.beam.scale.y = p.tier.height; p.beam.position.y = p.tier.height / 2;
    p.head.material.emissiveIntensity = on ? 0.9 + 0.7 * pulse : 0.45;
  });
  isoLabels.forEach(l => {
    const wp = l.world;
    const s = screenOf({ x: wp.x, y: wp.y, z: wp.z * state.vex + 0.4 });
    const vis = s.z < 1 && s.x > -70 && s.x < w + 70 && s.y > -30 && s.y < h + 30;
    l.sx = s.x; l.sy = s.y; l.vis = vis;
    if (vis) { l.el.style.display = 'block'; placeLabel(l.el, s.x, s.y - 12); }
    else hideLabel(l.el);
  });
  roadUni.uRoadW.value = 0.0012 * dist;
  roadUni.uLift.value = 0.0015 * dist;
  drawPlaces(w, h);
  renderer.render(scene, camera);
}
function onResize() {
  const w = window.innerWidth, h = window.innerHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h; camera.updateProjectionMatrix();
  sizeGeoCanvas();
}

/* ---------- 启动 ---------- */
function loadImage(url) {
  return new Promise((res, rej) => {
    const im = new Image();
    im.onload = () => res(im); im.onerror = rej;
    im.src = url;
  });
}
async function boot() {
  onResize();
  await applyBaseTexture(true);

  const eRaw = ELEV_RAW;
  const dt = new THREE.DataTexture(eRaw, GW, GH, THREE.RedFormat, THREE.UnsignedByteType);
  dt.minFilter = dt.magFilter = THREE.LinearFilter;
  dt.wrapS = dt.wrapT = THREE.ClampToEdgeWrapping;
  dt.needsUpdate = true;
  uni.uElev.value = dt;

  buildTerrain();
  buildPins();
  buildLabels();
  const maskInfo = buildMaskTexture();
  buildPeakLabels();
  buildLevelLegend();
  buildRoads();
  buildRoadLegend();
  sizeGeoCanvas();
  bindUI();

  state.order = SPOTS.slice().sort((a, b) => a.driveMin - b.driveMin).map(s => s.id);
  renderList();
  updateTourUI();
  document.getElementById('stat').textContent = `${SPOTS.length} 景点 · ${new Set(SPOTS.map(s => s.city)).size} 城市 · 5 小时范围`;
  selectSpot(state.order[0], false);
  state.cam.lon = (LON0 + LON1) / 2; state.cam.lat = (LAT_TOP + LAT_BOT) / 2;
  state.cam.dist = 1080; state.cam.pitch = 0.74;
  state.cur.lon = state.cam.lon; state.cur.lat = state.cam.lat; state.cur.dist = 1080; state.cur.pitch = 0.74;

  tick();
  setTimeout(() => document.getElementById('loading').classList.add('hide'), 260);

  window.__app = {
    state, pins, camera, scene, renderer,
    select: selectSpot, focus: focusSpot, step,
    screenOf, worldOfSpot,
    pinScreen: id => { const p = pins.find(x => x.spot.id === id); return p ? { x: p.screen.x, y: p.screen.y, vis: p.screen.vis } : null; },
    glow: id => { const p = pins.find(x => x.spot.id === id); return p ? p.halo.material.opacity : -1; },
    tierColors: Object.keys(TIERS).reduce((m, k) => (m[k] = TIERS[k].color, m), {}),
    region: {
      present: !!REGION,
      units: REGION ? REGION.units.length : 0,
      rings: REGION ? REGION.units.reduce((a, u) => a + (u.polygons || []).length, 0) : 0,
      outsideRatio: maskInfo.ratio,
      labels: isoLabels.length,
      method: REGION && REGION.meta ? REGION.meta.method : '',
      source: REGION && REGION.meta ? REGION.meta.source : '',
      levels: SPOTS.reduce((m, s) => { const k = s.level || '无'; m[k] = (m[k] || 0) + 1; return m; }, {})
    },
    projectGeo: (lon, lat) => {
      const [u, v] = uvOfLonLat(lon, lat), w = worldOfUV(u, v);
      const s = screenOf({ x: w.x, y: w.y, z: w.z * state.vex });
      return { x: s.x, y: s.y, vis: s.z < 1 };
    },
    maskAtGeo: (lon, lat) => { const [u, v] = uvOfLonLat(lon, lat); return maskAt(u, v); },
    layers: {
      roads: {
        present: !!ROADS, on: () => state.roadOn,
        segments: ROADS ? ROADS.meta.segments : 0, points: ROADS ? ROADS.meta.points : 0,
        tol: ROADS ? ROADS.meta.tol : 0,
        meshes: () => roadMeshes.map(r => ({ cls: r.cls, visible: r.mesh.visible, tris: r.mesh.geometry.index.count / 3 })),
        samples: cls => roadSamples[cls] || [],
        set: setRoad, setClass: setRoadClass
      },
      places: {
        present: !!PLACES, total: PL.length, lv: () => state.placeLv,
        counts: () => PL.reduce((m, p) => { m[p.lv] = (m[p.lv] || 0) + 1; return m; }, {}),
        stats: () => ({ cand: placeStats.cand, drawn: placeStats.drawn,
                        byLv: Object.assign({}, placeStats.byLv),
                        names: placeStats.names.slice(), boxes: placeStats.boxes.slice() }),
        maskedOut: () => PL.filter(p => state.maskOn && maskAt(p.u, p.v) > 0.5).length,
        set: setPlaceLv
      },
      base: {
        on: () => state.baseOn, set: setBase,
        mode: () => state.mapMode, setMode: setBaseMode,
        kind: () => baseTex.kind, want: desiredBaseKind,
        sat: () => uni.uSat.value,
        settle: async () => { await applyBaseTexture(false); return baseTex.kind; }
      },
      peaks: { stats: () => Object.assign({}, peakLabelStats),
               labels: () => isoLabels.map(l => ({ kind: l.kind, text: l.el.textContent })) }
    },
    setMask: on => {
      state.maskOn = !!on; uni.uMaskOn.value = on ? 1 : 0;
      const b = document.getElementById('isoBtn');
      if (b) b.classList.toggle('on', state.maskOn);
    }
  };
  window.__tour = {
    play: playTour, pause: pauseTour, goto: i => selectSpot(state.order[i], true),
    step: step, order: state.order, index: () => state.order.indexOf(state.active)
  };
  window.__READY = true;
}

boot().catch(err => {
  console.error(err);
  const l = document.getElementById('loading');
  if (l) l.innerHTML = `<p style="color:#f4a261">加载失败：${err && err.message ? err.message : err}</p>`;
});
})();
