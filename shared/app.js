/* =========================================================================
   3D 旅行地图 · 应用主体（多区域共享：shared/app.js）
   数据由 shared/build.py 从 regions/<code>/ 注入：window.__CFG / __SPOTS / __TIERS / __PHOTOS / __ATLAS / __ELEV …
   区域差异一律走 window.__CFG（= regions/<code>/region.json），本文件不得写死任何单一区域常量
   ========================================================================= */
(function () {
'use strict';

/* ---------- 区域配置（window.__CFG = regions/<code>/region.json，shared/build.py 注入）---------- */
const CFG = Object.assign({
  vex: 20, panoPitch: 0.74, panoDist: 900, panoDlat: 0,
  roadZoomFar: 900, roadZoomNear: 220,
  elevBaseColor: [0.310, 0.522, 0.278], elevBands: [],
  nameFix: {}, noPhotoNote: '暂无配图 · 文字介绍来自公开名录',
  ctripFallback: 'https://you.ctrip.com/',
  viewCity: { label: '', lon: 0, lat: 0, dist: 150, pitch: 1.02 },
  lvGate: [1e9, 1e9, 650, 500, 380, 380], nameGate: [380, 380, 300, 250, 210, 210],
  // N2 山系层：rangeGate[rank] = 该等级山系可见的最大镜头距离（1 全国级常显 / 2 省级 / 3 地方级）；
  // peakLabelGate = 山区景区山名可见的最大距离（全国总览不显山名，推近到省视图才显）。
  rangeGate: [0, 1e9, 3200, 1500], peakLabelGate: 3000,
  // N3 水系层：waterGate[rank] = 该等级水系名称可见的最大镜头距离（0 地标级常显 / 1 省级 / 2 地方级）
  waterGate: [1e9, 3600, 1500],
  statSuffix: '',
  // N47：设备定位（当前位置）—— 仅本机计算显示，不上传、不留存；geoEnabled:false 一键回滚
  geoEnabled: true, geoAccLimit: 300, geoFlyDist: 2.5, geoTimeout: 10000, geoMaxAge: 30000,
  // N47 round26：打开浏览器即自动请求定位权限；高精度（GPS/Wi-Fi）失败后回退网络定位（低精度、长缓存）
  geoAuto: true, geoAutoDelay: 400, geoNetTimeout: 15000, geoNetMaxAge: 300000
}, window.__CFG || {});
/* 海拔分档设色（GLSL 片段：8 档色带由 CFG.elevBaseColor + CFG.elevBands 生成，阈值与色值按区域配置） */
const HYPO_GLSL = (function () {
  const f = v => (Math.round(v * 1000) / 1000).toFixed(3);
  const vec = c => 'vec3(' + c.map(f).join(',') + ')';
  let s = '      vec3 hypo(float h){' + '\n' + '        vec3 c = ' + vec(CFG.elevBaseColor) + ';' + '\n';
  CFG.elevBands.forEach(b => {
    s += '        c = band(h, ' + Number(b[0]).toFixed(1) + ', ' + Number(b[1]).toFixed(1) + ', ' + vec(b[2]) + ', c);' + '\n';
  });
  s += '        return c;' + '\n' + '      }';
  return s;
})();
/* N30 手绘视图海拔设色：复用同一批 elevBands 阈值，换成羊皮纸 / 赭石 / 青绿的手绘色带 */
const HYPO_SKETCH_GLSL = (function () {
  const f = v => (Math.round(v * 1000) / 1000).toFixed(3);
  const vec = c => 'vec3(' + c.map(f).join(',') + ')';
  let s = '      vec3 hypoS(float h){' + '\n' + '        vec3 c = ' + vec(CFG.elevSketchColor || [0.50, 0.66, 0.44]) + ';' + '\n';
  (CFG.elevSketchBands || []).forEach((b) => {
    s += '        c = mix(c, ' + vec(b[2]) + ', smoothstep(' + f(b[0]) + ', ' + f(b[1]) + ', h));' + '\n';
  });
  s += '        return c;' + '\n' + '      }';
  return s;
})();
/* ---------- N30 手绘模式：canvas 注记与图钉手绘化（仅 sketch 生效；map / sat 像素与配色零改动） ---------- */
const SK_SANS = '"STKaiti","KaiTi","楷体","FangSong","仿宋","Songti SC",serif';
const SK_INK_FILL = '#3a2412', SK_INK_HALO = 'rgba(250,240,214,.92)';
function skFont(f) {
  if (state.mapMode !== 'sketch' || typeof f !== 'string') return f;
  const i = f.indexOf('px ');
  return i < 0 ? f : f.slice(0, i + 3) + SK_SANS;
}
function skPatchTextCtx(c) {
  if (!c || c.__skPatched || typeof c.fillText !== 'function') return;
  c.__skPatched = true;
  const ft = c.fillText.bind(c), st = c.strokeText.bind(c);
  c.fillText = function (t, x, y) {
    if (state.mapMode !== 'sketch') return ft(t, x, y);
    const keep = c.fillStyle; c.fillStyle = SK_INK_FILL;
    try { return ft(t, x, y); } finally { c.fillStyle = keep; }
  };
  c.strokeText = function (t, x, y) {
    if (state.mapMode !== 'sketch') return st(t, x, y);
    const keep = c.strokeStyle; c.strokeStyle = SK_INK_HALO;
    try { return st(t, x, y); } finally { c.strokeStyle = keep; }
  };
}
const SK_PIN = { head: 0x8a3f1c, cone: 0x5b3a1e, halo: 0x2a1606, ring: 0x5b3a1e, beam: 0xb9772f };
function applyPinSketchStyle(on) {
  if (!Array.isArray(pins)) return;
  pins.forEach(p => {
    const set = (m, hex, blend) => {
      if (!m || !m.material || !m.material.color) return;
      if (m.userData.skBase === undefined) {
        m.userData.skBase = m.material.color.clone();
        m.userData.skBlend = m.material.blending;
      }
      if (on) {
        m.material.color.setHex(hex);
        if (blend !== undefined) m.material.blending = blend;
      } else {
        m.material.color.copy(m.userData.skBase);
        m.material.blending = m.userData.skBlend;
      }
      if (m.material.blending !== undefined) m.material.needsUpdate = true;
    };
    set(p.head, SK_PIN.head); set(p.cone, SK_PIN.cone);
    set(p.halo, SK_PIN.halo, THREE.NormalBlending);
    set(p.ring, SK_PIN.ring); if (p.ring2) set(p.ring2, SK_PIN.ring);
    set(p.beam, SK_PIN.beam);
    // N30 五轮：墨线轮廓只在手绘模式显示；手绘下图钉压掉高光（像墨笔点上去的，不反光）
    if (p.headInk) p.headInk.visible = !!on;
    if (p.coneInk) p.coneInk.visible = !!on;
    [p.head, p.cone].forEach(m => {
      if (!m || !m.material) return;
      if (m.userData.skSpec === undefined) {
        m.userData.skSpec = m.material.specular ? m.material.specular.clone() : null;
        m.userData.skShin = m.material.shininess;
      }
      if (on) { if (m.material.specular) m.material.specular.setHex(0x000000); m.material.shininess = 1; }
      else {
        if (m.material.specular && m.userData.skSpec) m.material.specular.copy(m.userData.skSpec);
        m.material.shininess = m.userData.skShin;
      }
      m.material.needsUpdate = true;
    });
  });
}
const SPOTS = window.__SPOTS || [], TIERS = window.__TIERS || {};
const PHOTOS = window.__PHOTOS || {};
const ATLAS_URL = window.__ATLAS, ELEV = window.__ELEV;
const CLEAN_URL = window.__ATLAS_CLEAN || null;  // 无路无字的矢量渲染底图（make_cleanbase.py）
const SKETCH_URL = window.__ATLAS_SKETCH || null; // N30：手绘底图（运行时由 clean 底图改造：暖调纸感 + 轻微笔触抖动；缺省退回 clean）
const REGION = window.__REGION || null;  // 行政区划边界并集（regions/<code>/assets/admin_region.json，make_region*.py 生成）
let ROADS = window.__ROADS || null;      // 公路网图层（make_layers.py：OpenFreeMap 矢量瓦片）；全国图为分片懒加载，故用 let
let ROADS_LOW = window.__ROADS_LOW || null;   // N10：县道分片（roads_low.js，仅 secondary），推到县道 LOD 距离内才按需加载
const ROADS_META = window.__ROADS_META || null;  // N10：全国图合并后的完整路网元数据（拆片前），供图例与统计使用
let roadsLowLoading = null;              // N10：县道分片加载 Promise
let ROADS_HKMO = window.__ROADS_HKMO || null;   // N19：港澳局部详细路网分片（roads_hkmo.js，z14 街道级），仅港澳视图按需加载
const ROADS_HKMO_META = window.__ROADS_HKMO_META || null;  // N19：港澳详细路网元数据（壳内注入，分片未加载时图例也可读）
let roadsHkmoLoading = null;             // N19：港澳详细路网分片加载 Promise
let RAIL = window.__RAIL || null;        // N11：铁路网图层（railways.json；全国图为独立懒加载分片 rail.js，故用 let）
const RAIL_META = window.__RAIL_META || null;  // N11：铁路元数据（壳内注入，rail.js 未加载时图例/统计也完整）
const PLACES = window.__PLACES || null;  // 地名图层：省/市/县（DataV）+ 镇（矢量瓦片 place=town）
const SAT_URL = window.__ATLAS_SAT || null;        // 卫星影像图集（make_basemaps.py：Esri World Imagery）
const ROADLABELS = window.__ROADLABELS || null;    // 公路名称标注（make_road_labels.py：transportation_name 层的 ref / name）
const RAILABELS = window.__RAILABELS || null;      // N14 铁路名称标注（make_cn_rail_labels.py：线路名 + 高铁站名）
const DETAILS = window.__DETAILS || null;          // N17/N18 港澳台局部高细节底图（make_cn_hk_detail.py：港澳 z14 / 台湾 z11 无路无字底图）
// N22：省级视图高清水系底图（z9，按视图懒加载分片 data/vdetail_<code>.js，清单由 build.py 注入壳）
const VDETAIL_META = window.__VDETAIL_META || null;
const VDETAIL_URLS = window.__VDETAIL_URLS || null;
// N27：地市边界 / 地市视图（按省级视图懒加载分片 data/city_<code>.js，清单由 build.py 注入壳）
const CITY_META = window.__CITY_META || null;
const CITY_URLS = window.__CITY_URLS || null;
function detailMeta(code) {
  if (!code) return null;
  if (DETAILS && DETAILS[code]) return DETAILS[code];
  if (VDETAIL_META && VDETAIL_META[code]) return VDETAIL_META[code];
  return null;
}
// N20：港澳全景榜单（{meta:{zoomAllFactor,defaults}, rankings:[{id,prov,name,spots:[id…]}]}；只含榜单元数据，景点本身已在 spots 内）
const HKMO_RANK = window.__HKMO_RANKINGS || null;
const RANKINGS = HKMO_RANK && Array.isArray(HKMO_RANK.rankings) ? HKMO_RANK.rankings : [];
const TRAILS_META = window.__TRAILS_META || null;  // N20：徒步路线元数据（麦理浩径 10 段，壳内注入，分片未加载时详情也能列分段）
let TRAILS = window.__TRAILS || null;              // N20：徒步路线几何分片（trails.js，仅香港视图按需加载）
let trailsLoading = null;                          // N20：徒步路线分片加载 Promise
const WATERLABELS = window.__WATERLABELS || null;  // 水系标注（make_water_labels.py：OSM natural=water / waterway=river|canal 的名称）
const RANGES = window.__RANGES || [];             // 山系图层（regions/<code>/assets/ranges.json，可选）
const NATIONAL = CFG.mode === 'national';         // 全国统一图（regions/cn：视图预设 + 动态遮罩）
const VIEWS = NATIONAL && Array.isArray(window.__VIEWS) ? window.__VIEWS : [];
let currentView = null;                           // 当前区域视图（{code,name,title,view,maskUnits,filter}）
let camTween = null, maskTween = null;            // R3 平滑切换：相机补间 / 遮罩交叉淡入
/* N37：结构图标统一为内联 SVG（线稿风，跟随 currentColor）—— 不再用 emoji 当图标。
   线宽 / 尺寸在 app.css 的 .ico 里统一控制。 */
const SVG_ICO = {
  play:  '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 5.2 18 12 8.5 18.8z"/></svg>',
  pause: '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M9.2 5v14"/><path d="M14.8 5v14"/></svg>',
  prev:  '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M15.5 5.2 6.5 12l9 6.8z"/></svg>',
  next:  '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 5.2 17.5 12l-9 6.8z"/><path d="M18.4 5.2v13.6"/></svg>',
  top:   '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5v8.5"/><path d="M8.6 8.6 12 12l3.4-3.4"/><path d="M4 17h16"/></svg>',
  restore:'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 12.5V4"/><path d="M8.6 7.4 12 4l3.4 3.4"/><path d="M4 19h16"/></svg>',
  focus: '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3.2"/><path d="M12 2.6v3M12 18.4v3M2.6 12h3M18.4 12h3"/></svg>',
  compass:'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.4"/><path d="M15.2 8.8 13.4 13.4 8.8 15.2 10.6 10.6z"/></svg>'
};
/* N37：系统「减弱动效」偏好（prefers-reduced-motion）—— 相机飞行改为瞬时（1ms），CSS 侧另有一份媒体查询 */
function prefersReducedMotion() {
  try { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }
  catch (e) { return false; }
}
const WATER_MAX = 1.5;                   // 高程 ≤ 该值视为水面（仅用于山峰标注时排除水面）
// N23：省级视图等级渐进显示。全景（dist≈viewDist）只显示 5A；推近到各档比例后依次显示
// 4A → 3A → 2A → 1A → 未评级，直到全部出现。港澳台景点无 A 级评定，不受该规则约束。
const LV_FRAC = [Infinity, 0.78, 0.58, 0.42, 0.30, 0.20];
const LV_UNRATED_VIEWS = ['xianggang', 'aomen', 'taiwan'];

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

/* ---------- 视角常量与默认视角（2026-12-18 r93 需求 3：新开页面默认「俯视 + 全景」）---------- */
const TOP_PITCH = Math.PI / 2;                 // 1.5708 rad = 90°，相机位于目标点正上方
const TOP_EPS = 0.02;
const PANO_DLAT = CFG.panoDlat, PANO_DIST = CFG.panoDist, PANO_PITCH = CFG.panoPitch;   // 区域配置（fit_view.mjs 实测回填，见 regions/<code>/region.json）
/* 全景取景：图幅中心 + PANO_DLAT 偏移，距离 PANO_DIST（fit_view.mjs 实测，向上取整到 50 km 倍数），俯角 PANO_PITCH。 */
function panoramaView() {
  return { lon: (LON0 + LON1) / 2, lat: (LAT_TOP + LAT_BOT) / 2 + PANO_DLAT,
           dist: PANO_DIST, pitch: PANO_PITCH };
}
/* 默认视角 = 全景取景 + 正俯视。
   俯视时可视范围：垂直 2×dist×tan(22.5°) ≈ 0.828×dist。
   经度用图幅中点；纬度改用「实际有内容的景点纬度范围中点」，
   使全部景点入画、四边留白 ≥24px（fit_view.mjs 实测校验）。 */
const SPOT_LAT = SPOTS.length
  ? SPOTS.reduce((r, s) => [Math.min(r[0], s.lat), Math.max(r[1], s.lat)], [Infinity, -Infinity])
  : null;
function defaultView() {
  const p = panoramaView();
  return { lon: p.lon, lat: SPOT_LAT ? (SPOT_LAT[0] + SPOT_LAT[1]) / 2 : p.lat,
           dist: p.dist, bearing: -0.35, pitch: TOP_PITCH };
}
const state = {
  vex: CFG.vex, sunAz: 315, tint: 0.80, shade: 1.0, maskOn: true, bias: -0.85,
  baseOn: true, roadOn: true, roadNameOn: true, waterNameOn: true, peakNameOn: true, placeLv: 2, mapMode: (CFG.baseMode === 'sketch' ? 'sketch' : 'map'),   // N31：手绘版默认视图（cfg.baseMode='sketch'）
  placeLvProv: 2,        // N28：省级 / 地市视图记忆的地名级别（全国总览固定只显示到省级，返回省级视图时恢复）
  railOn: true,          // N11：铁路网图层开关（全国概览视图默认关，切到区域视图打开）
  railNameOn: true,      // N14：铁路名称标注开关（跟随铁路图层）
  detailCode: '',        // N17/N18：当前启用的局部高细节底图（xianggang / aomen / taiwan / ''）
  hkmoDetail: false,     // N19：当前视图是否启用港澳局部详细路网（仅 xianggang / aomen）
  // N20：港澳全景榜单筛选（rankProv = 港澳视图代码；rankFilter = 榜单 id / 'all'；rankZoomAll = 已放大到显示全部）
  rankProv: '', rankFilter: null, rankZoomAll: false,
  trailOn: true,         // N20：徒步路线图层开关（麦理浩径）
  // N23：当前视图的等级闸门（按视图默认距离动态缩放）；港澳台无评级，全部常显
  gateNow: (CFG.lvGate || []).slice(), nameGateNow: (CFG.nameGate || []).slice(), viewDist: 0,
  overview: false, hoverUnit: null,   // R1：全国概览态（隐藏景区/水系/山系标签与公路）+ 当前悬停省份 adcode
  cityView: null, hoverCity: null,    // N27：当前进入的地市（省级视图点击地市空白进入）+ 悬停地市 adcode
  topLock: true,         // 2026-12-18 r93 需求 3：默认「俯视 + 全景」⇒ 俯视锁定默认开
  cam: defaultView(),    // 2026-12-18 r93 需求 3：默认视角 = 全景取景 + 正俯视
  cur: null, active: null, hover: null, playing: false, speed: 1,
  order: [], tierFilter: { A: true, B: true, C: true, D: true }, query: '', sortBy: 'drive',
  // 2026-12-17：等级筛选（只看 5A / 只看 4A…）与列表分片加载
  lvFilter: { '5A': true, '4A': true, '3A': true, '2A': true, '1A': true, '无': true },
  viewFilter: null,      // 全国模式：当前区域视图的景点过滤条件（N1 起生效）
  listLimit: 150,
  // N47：设备定位（当前位置）—— 状态机 / 图层开关 / 手动选点
  geoEnabled: CFG.geoEnabled !== false,
  geoOn: true,
  geoPicking: false,
  geo: { status: 'idle', lon: null, lat: null, acc: null, ts: 0, manual: false, src: '', err: 0 }
};
state.cur = Object.assign({}, state.cam);
state.cur.dist = state.cam.dist;

/* ---------- 顶栏「缩放」按钮：1× = 默认视角 ---------- */
// 旧实现里顶栏那个「1×」其实是自动导览的播放速度，点它地图毫无反应 ⇒ 用户以为缩放坏了。
// 现在顶栏「缩放」按钮实时显示地图放大倍数（随滚轮/拖动变化），点击逐级放大，
// Ctrl/Shift+点击逐级缩小；导览速度单独保留在「导览 1×」上。
const ZOOM_REF = PANO_DIST;                             // 1× = 默认视角（= 全景取景距离 PANO_DIST）
const ZOOM_STEPS = [0.5, 1, 1.5, 2, 3, 5, 8];
const DIST_MIN = 14, DIST_MAX = NATIONAL ? Math.max(1700, PANO_DIST * 1.25) : 1700;   // N24：放宽下限，支持港澳小区域放大到榜单 zoomAll 阈值以内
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
  uSea: { value: null },               // 海域渐变场（make_sea.py）：R = 海域标记，G = 浅蓝程度
  uSeaGate: { value: NATIONAL ? 1 : 0 }, // N22：全国图按闸门裁剪（z9 高清水系里粗网格未解析的小河道 gate=0，不能被误判为海）
  uSeaFadeLo: { value: NATIONAL ? 0.2 : 0.3462 }, // N22：渐变带起点 = D_GRAD_LO / D_GRAD_HI（全国 8/40 km，单省 45/130 km）
  uSat: { value: 0 },                    // 1 = 卫星影像模式（提亮 / 提饱和 / 强晕渲 / 弱化分层设色）
  uSketch: { value: 0 },                 // N30：1 = 手绘视图（暖色晕渲 + 墨线等高线 + 浅色海域 + 深色海岸线；0 = 原观感，保证 map/sat 像素不变）
  uHachure: { value: 1 },                // N32：山区手绘排线开关（1 = 画山形纹理；0 = 关闭，供探针做同机位差分取证；map/sat 模式本就不画排线）
  uProj: { value: new THREE.Matrix4() }, // N32：相机投影矩阵（three.js 片元着色器只注入 viewMatrix，不注入 projectionMatrix；排线方向需要完整投影）
  uMapTexel: { value: new THREE.Vector2(1 / 5632, 1 / 5888) },   // N33：当前底图栅格的 UV 纹素尺寸（河道单线化按栅格空间量水体厚度）
  uDetailTexel: { value: new THREE.Vector2(1 / 2048, 1 / 2048) },  // N33：省级 detail 栅格（vdetail PNG）的 UV 纹素尺寸
  uPixRatio: { value: 1 },                // N33：设备像素比（河道线宽按 CSS px 定，高分屏不糊）
  uSketchContour: { value: 0 },           // N33：手绘等高线墨线开关（默认 0 = 去掉等高线；供探针同机位对照取证）
  uMaskPrev: { value: null }, uMaskMix: { value: 1 },  // R3：区域切换遮罩交叉淡入（prev → cur）
  // N17：港澳局部高细节底图。uDetailRect = (u0,v0,u1,v1) 全国 UV 范围，uDetailOn=1 时在该范围内替换 uMap 采样。
  uDetail: { value: null }, uDetailRect: { value: new THREE.Vector4(0, 0, 0, 0) }, uDetailOn: { value: 0 },
  uDetailFade: { value: 0 },            // N22：detail 矩形边缘淡出宽度（UV 比例；省级视图 0.05，港澳台 0 = 硬边）
  // N22：港澳台局部高精度遮罩（与 uDetailRect 同范围），uMaskDOn=1 时范围内用 uMaskD 替代全国 2048 遮罩
  uMaskD: { value: null }, uMaskDOn: { value: 0 }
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
    transparent: true,                 // 范围外输出 alpha=0，透出画布背景（见片元着色器）
    depthWrite: true,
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
      uniform sampler2D uMap; uniform sampler2D uElev; uniform sampler2D uMask; uniform sampler2D uMaskPrev; uniform sampler2D uSea;
      uniform sampler2D uDetail; uniform vec4 uDetailRect; uniform float uDetailOn; uniform float uDetailFade;   // N17 港澳局部高细节底图 / N22 省级视图高清水系
      uniform sampler2D uMaskD; uniform float uMaskDOn;                                 // N22 港澳台局部高精度遮罩
      uniform float uMaskMix;
      uniform vec2 uElevTexel; uniform float uElevScale; uniform vec2 uMetersPerTexel;
      uniform vec3 uSun; uniform float uTint; uniform float uShade; uniform float uVex;
      uniform vec3 uFog; uniform float uFogDensity; uniform float uMaskOn; uniform float uContour;
      uniform float uBias; uniform float uBase; uniform float uSat; uniform float uSketch; uniform float uHachure; uniform float uSeaGate; uniform float uSeaFadeLo;
      uniform vec2 uMapTexel; uniform vec2 uDetailTexel; uniform float uPixRatio; uniform float uSketchContour;   // N33：河道单线化 + 手绘等高线开关
      uniform mat4 uProj;                  // N32：相机投影矩阵（片元着色器没有内建 projectionMatrix，由 onBeforeRender 每帧灌入）
      varying vec2 vUv; varying vec3 vW;
      // ---- N30 手绘视图观感参数（uSketch=1 时生效；全部按 uSketch 加权混合，uSketch=0 时像素与原版一致）----
      const vec3 SK_PAPER   = vec3(0.760, 0.690, 0.545);   // 底图整体染成暖黄羊皮纸
      const float SK_SAT    = 0.70;                        // 底图饱和度（越接近 0 越像纯纸张）
      const float SK_SHADE_LO = 0.30;                      // 晕渲暗面保留亮度（比卫星模式更「立」）
      const float SK_SHADE_HI = 1.06;                      // 晕渲亮面上限
      const float SK_INK    = 0.78;                        // 等高线墨线强度
      // N32：手绘水系改浅蓝 —— 内陆河湖用浅青蓝（与手绘纸面一致），海域用稍深的蓝作区分
      const float SK_SEA_R  = 0.550, SK_SEA_G = 0.750, SK_SEA_B = 0.880;
      // N33：水体分「面 / 线」—— 横向厚度（栅格纹素）> SK_THICK ⇒ 湖泊/海（面填充）；否则是河道 ⇒ 只画一条单线
      const float SK_THICK   = 7.0;     // 面 / 线 的分界（栅格纹素）
      const float SK_RIVER_W = 1.9;     // 河道中线宽度（CSS px；设备像素再乘 uPixRatio）
      const float SK_WAT_THR = 0.18;    // 「算在水里」的掩膜阈值
      const float SK_LAND_R = 1.04, SK_LAND_G = 1.00, SK_LAND_B = 0.93;   // 受光面暖色偏移
      // 屏幕空间导数：让手绘墨线 / 海岸线按像素而非按 UV 取宽（近看不出糊、远看不断）
      float skLine(float v, float w){ return 1.0 - smoothstep(0.0, w, abs(v)); }
      // N30 二轮：纸纹（细颗粒 + 低频色晕）与加宽墨线等高线；仅手绘分支调用
      float skHash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
      float skNoise(vec2 p){
        vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(skHash(i), skHash(i + vec2(1.0, 0.0)), f.x),
                   mix(skHash(i + vec2(0.0, 1.0)), skHash(i + vec2(1.0, 1.0)), f.x), f.y);
      }
      float contourBandW(float h, float interval, float wmul){
        float f = h / interval;
        float w = max(fwidth(f), 1e-5) * wmul;
        float d = abs(fract(f - 0.5) - 0.5) / w;
        return 1.0 - smoothstep(0.0, 1.2, d);
      }
      // ---- 卫星模式观感参数（uSat=1 时生效）----
      // 卫星底图只有一张（不再有「抹掉公路」的 satnoroads），色调 / 清晰度一律在这里调，
      // 构建期不对影像做任何像素级修补。
      const float SAT_SATURATE   = 1.38;   // 饱和度倍率（1.0 = 影像原样）
      const float SAT_GAMMA      = 0.88;   // <1 提亮暗部；越小越通透，但过小会整体发灰
      const float SAT_GAIN       = 1.06;   // 整体增益；过高会把城区高光顶死
      const float SAT_DETAIL_REF = 0.62;   // 底图亮度调制参考值（卫星影像整体偏暗，取值比地图模式低）
      const float SAT_DETAIL_LO  = 0.72;   // 调制下限：最暗处保留的底图比例
      const float SAT_DETAIL_HI  = 1.12;   // 调制上限：最亮处略微提亮
      const float SAT_TINT       = 0.28;   // 分层设色叠在影像上的比例（越小影像越干净）
      const float SAT_SHADE_LO   = 0.34;   // 晕渲：背光面保留的亮度（越小越「立」，过小会压死暗部）
      const float SAT_SHADE_HI   = 0.94;   // 晕渲：受光面亮度上限
      const float SAT_SLOPE_DARK = 0.14;   // 坡度压暗的最大幅度
      const float SAT_CONTOUR    = 0.35;   // 等高线在卫星模式下的不透明度系数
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
${HYPO_GLSL}
${HYPO_SKETCH_GLSL}
      // ---- N33：栅格局部取样（河道单线化要在任意 UV 重算水体掩膜） ----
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
        float h = elev(vUv);
        float lum = dot(base, vec3(0.299, 0.587, 0.114));
        // 卫星影像模式：提亮暗部、提饱和度，让地表纹理（植被 / 裸岩 / 城镇）更鲜明
        float l2 = lum;
        vec3 satc = clamp(pow(clamp(mix(vec3(l2), base, SAT_SATURATE), 0.0, 1.0), vec3(SAT_GAMMA)) * SAT_GAIN, 0.0, 1.0);
        base = mix(base, satc, uSat);
        lum = mix(lum, dot(base, vec3(0.299, 0.587, 0.114)), uSat);
        // 底图亮度调制：把 OSM 的道路/文字/水系明暗保留在色带之上
        float detail = mix(clamp(lum / 0.90, 0.55, 1.05), clamp(lum / SAT_DETAIL_REF, SAT_DETAIL_LO, SAT_DETAIL_HI), uSat);
        // 水面判定改用底图颜色：OSM 水面是浅蓝，陆地不是。
        // 不能再用高程判水——长三角平原大量在 0–3 m，按高程会把整片平原染成水色。
        // 卫星影像里的水体是深蓝/黑，颜色判据不成立 ⇒ 卫星模式下不做水色处理。
        float blue = (base.b - base.r) * 255.0;
        float wat = smoothstep(6.0, 26.0, blue) * smoothstep(0.50, 0.66, base.b) * (1.0 - uSat);
        // N30：手绘模式把底图（含高清水系 detail）先做成「暖调羊皮纸」：降饱和 + 染暖。
        // 再做一层反相边缘增强，让水系 / 山谷保留手绘的粗墨线感。
        if (uSketch > 0.5) {
          vec3 skc = mix(vec3(lum), base, SK_SAT) * SK_PAPER * 1.28;
          // 用简单拉普拉斯差分提取局部对比：把 OSM 水系/道路暗线转成深棕墨线，保留面积不过曝
          vec3 nb = texture2D(uMap, vUv + vec2(uElevTexel.x * 2.0, 0.0), uBias).rgb;
          vec3 sb = texture2D(uMap, vUv - vec2(uElevTexel.x * 2.0, 0.0), uBias).rgb;
          vec3 eb = texture2D(uMap, vUv + vec2(0.0, uElevTexel.y * 2.0), uBias).rgb;
          vec3 wb = texture2D(uMap, vUv - vec2(0.0, uElevTexel.y * 2.0), uBias).rgb;
          float nbl = dot(nb, vec3(0.299, 0.587, 0.114));
          float sbl = dot(sb, vec3(0.299, 0.587, 0.114));
          float ebl = dot(eb, vec3(0.299, 0.587, 0.114));
          float wbl = dot(wb, vec3(0.299, 0.587, 0.114));
          float lap = clamp(abs(lum - (nbl + sbl + ebl + wbl) * 0.25) * 4.0, 0.0, 1.0);
          float inkEdge = smoothstep(0.18, 0.55, lap);
          skc = mix(skc, vec3(0.28, 0.16, 0.09), inkEdge * 0.55);
          base = skc;
          lum = dot(base, vec3(0.299, 0.587, 0.114));
        }
        vec3 tinted = hypo(max(h, 2.0)) * mix(1.0, detail, 0.70 * uBase);
        // 不再用高程门槛挡设色：DEM 在长三角平原大量返回 0，门槛会把整片平原排除在设色之外。
        // 水面已由上面的底图蓝色判定，这里只需把水面排除。
        // 底图可关：uBase=0 时完全用分层设色，公路网与地名图层即可单独成图
        // 卫星模式：分层设色只做 32% 的轻微叠色，影像本身才是主角
        float tintAmt = uTint * (1.0 - wat) * mix(1.0, SAT_TINT, uSat);
        vec3 col = mix(base, tinted, max(tintAmt, 1.0 - uBase));
        // N30：手绘模式下改用暖色手绘色带（赭石 / 青绿），几乎不用底图混色（羊皮纸底图只留纸纹）。
        // 同时强制压低 uBase 影响，让色带成为主色；并在陆地上加强墨线等高线（inkLine）。
        if (uSketch > 0.5) {
          vec3 skt = hypoS(max(h, 2.0)) * mix(1.0, detail, 0.26);
          col = mix(base, skt, max(0.92 * uTint * (1.0 - wat), 0.78));
        }
        float hl = elev(vUv - vec2(uElevTexel.x, 0.0));
        float hr = elev(vUv + vec2(uElevTexel.x, 0.0));
        float hd = elev(vUv - vec2(0.0, uElevTexel.y));
        float hu = elev(vUv + vec2(0.0, uElevTexel.y));
        float mx = max(uMetersPerTexel.x, 1.0), my = max(uMetersPerTexel.y, 1.0);
        vec3 n = normalize(vec3((hl-hr)/(2.0*mx)*uVex, (hd-hu)/(2.0*my)*uVex, 1.0));
        float lam = max(dot(n, normalize(uSun)), 0.0);
        float relief = smoothstep(2.0, 45.0, h);              // 低丘也出立体感
        // 卫星模式：晕渲对比更强（暗面更暗、亮面更亮），山体更「立」
        float shLo = mix(0.42, SAT_SHADE_LO, uSat), shHi = mix(0.70, SAT_SHADE_HI, uSat);
        if (uSketch > 0.5) { shLo = SK_SHADE_LO; shHi = SK_SHADE_HI; }
        float shade = mix(1.0, shLo + shHi * lam, uShade * relief);
        // 背光面偏冷、受光面偏暖：强化「山从图上立起来」的错觉
        vec3 lit = mix(vec3(0.86,0.92,1.05), vec3(1.04,1.01,0.96), smoothstep(0.25, 0.75, lam));
        if (uSketch > 0.5) lit = mix(vec3(0.74, 0.78, 0.86), vec3(SK_LAND_R, SK_LAND_G, SK_LAND_B), smoothstep(0.25, 0.75, lam));
        col *= mix(vec3(1.0), shade * lit, relief);
        // 坡度压暗：陡坡略暗，沟谷自然变深（卫星模式下开启，平原几乎不受影响）
        float slope = length(vec2((hl-hr)/(2.0*mx), (hd-hu)/(2.0*my))) * uVex;
        col *= 1.0 - SAT_SLOPE_DARK * uSat * smoothstep(0.25, 1.60, slope);
        // 等高线：100 m 细线 + 500 m 粗线，直接体现海拔差异（卫星模式下减淡，避免盖住影像纹理）
        float cM = contourBand(h, uContour);
        float cX = contourBand(h, uContour * 5.0);
        // N33：手绘模式去掉等高线（用户要求）⇒ 由「海拔色带 + 山区纹理」承担区分地区的职责
        float cw = smoothstep(5.0, 45.0, h) * mix(1.0, SAT_CONTOUR, uSat) * (1.0 - uSketch);
        col *= 1.0 - 0.20 * cM * cw;
        col *= 1.0 - 0.38 * cX * cw;
        // N30：手绘模式把等高线画成深棕墨线（细线 100 m / 粗线 500 m），并叠加一层细碎纸纹
        if (uSketch > 0.5) {
          // N30 五轮：纸张肌理加强 —— 屏幕 + 世界双锚定：细颗粒 + 双向纤维 + 多级色晕 + 斑点 + 渍痕
          vec2 gp = vUv / max(uElevTexel, vec2(1e-6));
          vec2 sc = gl_FragCoord.xy;
          float g1 = skHash(floor(sc * 0.5));                    // 屏幕细颗粒（2 px）
          float g0 = skHash(floor(sc));                          // 屏幕极细颗粒（1 px）
          float g4 = skNoise(vec2(sc.x * 0.16, sc.y * 0.75));     // 横向纤维
          float g5 = skNoise(vec2(sc.x * 0.72, sc.y * 0.17));     // 纵向纤维
          float g2 = skNoise(gp / 22.0);                          // 世界锚定：随镜头缩放，不闪
          float g3 = skNoise(gp / 90.0);
          float g6 = skNoise(gp / 300.0);
          float s1 = skNoise(sc / 48.0);                          // 屏幕锚定：任何缩放都看得见纸面不匀
          float s2 = skNoise(sc / 190.0);
          float grain = (g1 - 0.5) * 0.110 + (g0 - 0.5) * 0.050 + (g4 - 0.5) * 0.090 + (g5 - 0.5) * 0.065;
          float mott  = (g2 - 0.5) * 0.115 + (g3 - 0.5) * 0.140 + (g6 - 0.5) * 0.125
                      + (s1 - 0.5) * 0.095 + (s2 - 0.5) * 0.125;
          col *= 1.0 + grain + mott;
          // 色晕偏暖：亮处偏黄、暗处偏棕（只拉开冷暖，不改整体均值方向）
          col = mix(col, col * vec3(1.07, 0.99, 0.86), clamp((g3 - 0.5) * 1.5 + (s2 - 0.5) * 1.2 + 0.35, 0.0, 1.0));
          // 纸面斑点（夹杂物）：稀疏深点 + 稀疏亮点
          col *= 1.0 - 0.15 * smoothstep(0.80, 0.94, skNoise(sc / 2.7));
          col *= 1.0 + 0.06 * smoothstep(0.84, 0.96, skNoise(sc / 3.9 + 31.0));
          // 渍痕：低频场的等值线画成极淡的深边，像旧纸的水渍边
          float stn = s2 * 0.62 + s1 * 0.38;
          col *= 1.0 - 0.045 * (1.0 - smoothstep(0.0, 0.030, abs(stn - 0.50)));
          // N33：手绘模式默认不画等高线墨线（用户要求「去除等高线」）——保留开关供探针同机位对照取证
          if (uSketchContour > 0.5) {
            float hw = h + (skNoise(gp / 34.0) - 0.5) * uContour * 0.30;   // 手绘抖动
            float cMs = contourBandW(hw, uContour, 3.0);
            float cXs = contourBandW(hw, uContour * 5.0, 4.6);
            float ink = smoothstep(0.20, 0.85, cMs) * 0.70 + smoothstep(0.20, 0.85, cXs) * 1.0;
            col = mix(col, vec3(0.27, 0.16, 0.08), clamp(ink * SK_INK, 0.0, 0.92));
          }
          // N32：山区手绘排线（山形纹理）—— 沿屏幕上的坡向画短墨线，
          //   只出现在「有海拔 + 有坡度」的山区；排线间距与线宽按屏幕像素给 ⇒ 任何缩放下观感一致。
          //   相位与抖动都用屏幕锚定（与纸纹同一套手法），推近后不会退化成平涂。
          {
            // N32 修正：山区手绘排线（山形纹理）。
            //   方向：DEM 四点梯度的「世界坡向」（自高向低），经 viewMatrix 投影到屏幕方向。
            //     旧写法用 dFdx(h) 取屏幕坡向 —— 远景（全国总览）下每像素高差趋零，
            //     gm 落到 1e-7 阈值以下 ⇒ 整块被跳过；且世界坡向与屏幕方向会随镜头歪斜。
            //   相位与线宽：屏幕锚定（gl_FragCoord）⇒ 任何缩放下观感一致。
            {
              float hl2 = elev(vUv - vec2(uElevTexel.x * 2.0, 0.0));
              float hr2 = elev(vUv + vec2(uElevTexel.x * 2.0, 0.0));
              float hd2 = elev(vUv - vec2(0.0, uElevTexel.y * 2.0));
              float hu2 = elev(vUv + vec2(0.0, uElevTexel.y * 2.0));
              // 世界坡向：x 向东、y 向北；下坡方向 = -梯度
              vec2 gW = vec2((hr2 - hl2) / (4.0 * mx), (hd2 - hu2) / (4.0 * my));
              float gw = length(gW);
              if (gw > 1e-8) {
                vec2 downW = -gW / gw;
                // 屏幕方向：把「东 / 北」两个世界基向量分别投影到屏幕（NDC 差分，步长 0.5 km），
                //   再按坡向系数线性组合。
                //   注意：片元着色器里 three.js 只注入 viewMatrix，没有 projectionMatrix ⇒ 用 uProj。
                //   （早期版本直接写 projectionMatrix ⇒ 整个地形材质编译失败、整屏不渲染。）
                vec4 c0 = uProj * viewMatrix * vec4(vW, 1.0);
                vec4 cE = uProj * viewMatrix * vec4(vW + vec3(0.5, 0.0, 0.0), 1.0);
                vec4 cN = uProj * viewMatrix * vec4(vW + vec3(0.0, 0.5, 0.0), 1.0);
                vec2 n0 = c0.xy / max(c0.w, 1e-6);
                vec2 sE = cE.xy / max(cE.w, 1e-6) - n0;
                vec2 sN = cN.xy / max(cN.w, 1e-6) - n0;
                float lE = length(sE), lN = length(sN);
                vec2 dirRaw = sE * downW.x + sN * downW.y;
                float dl = length(dirRaw);
                vec2 dirS = (dl > 1e-9) ? dirRaw / dl
                          : ((lE > 1e-9) ? sE / lE : ((lN > 1e-9) ? sN / lN : vec2(0.0, 1.0)));
                float vd = length(dirS);                   // 恒 > 0（已带兜底方向）
                if (vd > 1e-8) {
                  vec2 dirS2 = dirS;                       // 屏幕上的下坡方向
                  vec2 perpS = vec2(-dirS2.y, dirS2.x);     // 垂直于坡向 ⇒ 排线间距方向
                  float jit = (skNoise(sc / 34.0) - 0.5) * 0.30;   // 手绘抖动（相位单位）
                  float ph = dot(sc, perpS) * 0.16 + jit;          // 排线间距 ≈ 6.2 px
                  float tri = abs(fract(ph - 0.5) - 0.5);         // 到排线中心的相位距离
                  // 线宽：旧写法只有 ≈0.35 px（相位阈值 0.03/0.085），亚像素 ⇒ 几乎看不见
                  float stroke = 1.0 - smoothstep(0.08, 0.19, tri);   // 线宽 ≈ 1.2 px
                  // 门控：海拔 + 坡度（slope 已含垂直夸张 uVex=20）
                  //   N32 放宽：旧阈值 smoothstep(150,700,h) 让 h=175 m 的中低海拔山脊几乎不画
                  //   （≈0.002），山纹等于没有；新阈值 380 m 以上满强度，80 m 起渐入。
                  float mtn = smoothstep(80.0, 380.0, h) * smoothstep(0.03, 0.15, slope);
                  float dense = smoothstep(700.0, 1600.0, h) * 0.30;   // 更高处排线加密
                  // 远景淡出：全国总览保留一点纹理，但不喧宾夺主
                  float far = smoothstep(1200.0, 5000.0, length(vW - cameraPosition));
                  float amt = clamp(stroke * mtn * (0.42 + dense), 0.0, 0.70) * (1.0 - 0.5 * far);   // N33：去等高线后山区纹理略加强
                  col = mix(col, vec3(0.30, 0.18, 0.09), amt * uHachure);
                }
              }
            }
          }
        }
        // 2026-12-16 需求 5（海 → 内陆河流的过渡色带）：
        //   uSea.r = 海域闸门（开放水域核心 ∪ 核心周围 D_SEA_KM 内的水面；
        //            太湖 / 巢湖 / 鄱阳湖 / 洪泽湖 / 长江上游拿不到闸门 ⇒ 保持底图水色）。
        //   uSea.g = **海 → 内陆渐变档**（make_sea.py：沿水面测地距离归一化；
        //            0 = 开放海域核心，1 = 内陆河湖 / 与海不连通的水面）。
        //   过渡带 = D_GRAD_LO(45 km) → D_GRAD_HI(130 km)：海湾（测地 51 km）几乎不变，
        //   内陆河湖在 130 km 处完全不透明 ⇒ 比上一版（60 km 硬切）长一倍且平滑。
        vec4 seaF = texture2D(uSea, vUv);
        float seaGate = clamp(seaF.r, 0.0, 1.0);
        float grad = clamp(seaF.g, 0.0, 1.0);
        // N22：全国图（uSeaGate=1）按闸门区分「海域」与「粗网格没解析到的 z9 小河道」：
        //   gate=0 的水面一律按内陆水处理（fade=1：内陆河湖蓝、完全不透明），
        //   否则这些小河道会拿到 grad=0 ⇒ 被涂成深海蓝 / 透明。单省图 uSeaGate=0 保持原口径。
        float gateMix = mix(1.0, seaGate, uSeaGate);
        float fade = smoothstep(uSeaFadeLo, 1.0, max(grad, 1.0 - gateMix));   // 单省 0.3462 = 45/130；全国 0.2 = 8/40
        float wat2 = wat;
        // 水色随渐变档从「页面背景深蓝」过渡到「河湖蓝」，与 alpha 渐变一起构成自然的海岸→内陆过渡
        // N22：全国图（uSeaGate=1）内陆河湖用底图水色（与 atlas_clean / z9 底图一致，高清水系更清晰）；
        // 单省图保持原内陆蓝（0.160,0.360,0.470）。
        vec3 wcol = mix(vec3(0.070,0.190,0.278), mix(vec3(0.160,0.360,0.470), vec3(0.667,0.827,0.875), uSeaGate), fade);
        // N30：手绘模式的海域改成青绿手绘色，内陆河湖也从蓝改成青绿（与参考图一致）
        // N32：按用户要求改为「浅蓝」—— 内陆河湖 = SK_SEA（浅青蓝），海域 = 稍深的蓝作区分
        if (uSketch > 0.5) wcol = mix(vec3(0.180, 0.370, 0.470), vec3(SK_SEA_R, SK_SEA_G, SK_SEA_B), fade);
        // N33：手绘水系 —— 湖泊/海按「面」填充；河道只画一条单线（屏幕恒定宽度）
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
        // 岸线仍由**全分辨率**底图水色判据 wat 决定（1 texel ≈ 0.12 km），
        // 1/4 降采样的闸门只负责「是不是海」，不再负责岸线 ⇒ 海岸线是底图原始精度，不渗色。
        float seaAmt = wat * gateMix * (1.0 - fade);   // wat 已含 (1.0 - uSat)：卫星模式不做水色处理
        // N30：手绘海岸线描边 —— 用全分辨率底图水色判据的屏幕空间导数，在海岸线处画 1–2 px 深棕墨线。
        // 只在遮罩内、非海域处生效；不改变 alpha（岸线透明度仍由 wat 决定），所以不会在边界外留痕。
        if (uSketch > 0.5) {
          // N33：海岸墨线只描「面状水体」（湖/海）；河道是单线，不再套一圈黑边
          float thickW = wat * skThick;
          float coastD = fwidth(thickW);
          float coast = smoothstep(0.02, 0.16, coastD);
          col = mix(col, vec3(0.16, 0.11, 0.06), coast * 0.62);
        }
        if (!gl_FrontFacing) col = mix(col, vec3(0.045,0.085,0.135), 0.88);  // 板底压暗，不透光
        float mPrev = smoothstep(0.47, 0.53, texture2D(uMaskPrev, vUv).r);
        float mCur = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r);
        // N22：港澳台视图在 detail 范围内改用局部高精度遮罩（2048px 覆盖 0.4–3.5°，边界不再受全国 2048 分辨率限制）
        if (uMaskDOn > 0.5) {
          vec2 mv = (vUv - uDetailRect.xy) / max(uDetailRect.zw - uDetailRect.xy, vec2(1e-6));
          if (mv.x >= 0.0 && mv.x <= 1.0 && mv.y >= 0.0 && mv.y <= 1.0) {
            mCur = smoothstep(0.47, 0.53, texture2D(uMaskD, mv).r);
            mPrev = mCur;
          }
        }
        float m = mix(mPrev, mCur, uMaskMix) * uMaskOn;
        float d = length(vW - cameraPosition);
        float fog = 1.0 - exp(-uFogDensity * d);
        if (uSketch > 0.5) {
          // N30 四轮：手绘是「纸面」，不做深蓝空气透视 —— 全国总览雾量约 0.5，
          // 深蓝雾会把羊皮纸陆地压成灰青（round3 实测陆地亮部仅 60/69/69）。
          // 远景只做极轻的暖纸色统一，保留一点纵深；地图 / 卫星模式口径不变。
          col = mix(col, vec3(0.86, 0.78, 0.62), clamp(fog * 0.22, 0.0, 0.22));
        } else {
          col = mix(col, uFog, clamp(fog, 0.0, 0.55));
        }
        // 2026-12-16：alpha = 圈外遮罩 × 非海域。
        //   · 圈外（m=1）⇒ 0：范围外一律不显示，边界外的湖 / 河流自然消失（需求 3）；
        //   · 海域（seaAmt=1）⇒ 0：与遮罩区同色（需求 1）；
        //   · 圈内陆地 / 圈内湖河 ⇒ 1：正常显示。
        // 陆地像素 wat=0 ⇒ seaAmt=0 ⇒ alpha=1-m，海闸门不会把陆地染透（海岸线无残留蓝边）。
        gl_FragColor = vec4(col, (1.0 - m) * (1.0 - seaAmt));
      }`
  });
  // N32：片元着色器没有内建 projectionMatrix（three.js 只注入 viewMatrix），
  //   排线方向要用完整投影 ⇒ 每次绘制前把相机投影矩阵灌进 uProj。
  mat.onBeforeRender = (renderer, scene, camera) => { uni.uProj.value.copy(camera.projectionMatrix); };
  terrain = new THREE.Mesh(g, mat);
  terrain.renderOrder = -2;            // 透明队列里最先画：公路（-1）与图钉光晕（0）都在它之后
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
  // 侧裙顶点 uv = 所在边缘的 (u,v)，用于按同一张 5 小时遮罩决定透明度：
  // 边缘被遮罩覆盖的地方侧裙同样透明，否则板边会露出一条与画布背景不同的深色带。
  const suv = [];
  for (let k = 0; k < edge.length - 1; k++) {
    const [i1, j1] = edge[k], [i2, j2] = edge[k + 1];
    suv.push(i1 / N, j1 / N, i2 / N, j2 / N, i1 / N, j1 / N,
            i2 / N, j2 / N, i2 / N, j2 / N, i1 / N, j1 / N);
  }
  sg.setAttribute('uv', new THREE.Float32BufferAttribute(suv, 2));
  sg.setIndex(si);
  skirt = new THREE.Mesh(sg, new THREE.ShaderMaterial({
    uniforms: { uMask: uni.uMask, uMaskPrev: uni.uMaskPrev, uMaskMix: uni.uMaskMix, uMaskOn: uni.uMaskOn, uSketch: uni.uSketch,
                uColor: { value: new THREE.Color(0x0d2333) }, uColorSk: { value: new THREE.Color(0x4a3520) } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `uniform sampler2D uMask; uniform sampler2D uMaskPrev; uniform float uMaskMix; uniform float uMaskOn; uniform float uSketch; uniform vec3 uColor; uniform vec3 uColorSk; varying vec2 vUv;
      void main(){
        float mPrev = smoothstep(0.47, 0.53, texture2D(uMaskPrev, vUv).r);
        float mCur = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r);
        float m = mix(mPrev, mCur, uMaskMix) * uMaskOn;
        if (m > 0.999) discard;                       // 完全在范围外：不写深度、不留任何墨迹
        gl_FragColor = vec4(mix(uColor, uColorSk, uSketch), 1.0 - m);
      }`,
    transparent: true, depthWrite: true, side: THREE.DoubleSide,
    polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2
  }));
  skirt.renderOrder = -1.5;            // 地形（-2）之后、公路（-1）之前
  skirt.scale.set(1.0, 1.0, 1);
  scene.add(skirt);
}

/* ---------- 5 小时车程圈：遮罩 + 边界 ---------- */
const isoLabels = [];            // 边界 / 山峰 的 DOM 标签
/* 2026-12-18 r91b：iso 标签（山名 / 海拔 / 边缘）的遮挡框半宽改用**实测文字宽度**。
   旧代码固定用 46px（山名）/ 34px（海拔），对「佘山」「黄山」这类 2 字短名多算了一倍面积；
   本轮山名标签从 147 条涨到 218 条后，底图行政区注记被成片挤掉
   （verify_layers 实测：县注记 14 → 4，省注记 1 → 0）。
   el._w 由 placeLabel() 测量并缓存；取不到时回落到旧固定值。 */
function isoHalfWidth(l) {
  const w = (l && l.el && l.el._w) || 0;
  if (w > 0) return Math.max(12, w / 2 + 2);
  return (l && l.kind === 'peakname') ? 46 : 34;
}
let maskState = null;
let maskStateD = null; // N22：港澳台局部高精度遮罩（与 maskState 同约定：255 = 范围外）
let seaState = null;   // 海域闸门场（sea.png R 通道），仅供探针按像素判定

// 把「被范围完全包围的范围外连通块」（飞地 / 空洞）填回范围内。
// 行政区划并集里没有景点、因而没被纳入的城市（如马鞍山市）会被周围城市完全围住，
// 逐环 fill 不会补上它们，于是边界内出现深蓝空洞；这里凡是边界围住的区域一律算范围内。
// 做法：从图幅四边向内泛洪，标出真正与外界连通的外部；剩下的白像素就是被围住的空洞。
function fillEnclosedHoles(out, W, H) {
  const ext = new Uint8Array(W * H);
  const stack = new Int32Array(W * H);
  let sp = 0;
  const push = i => { if (!ext[i] && out[i] === 255) { ext[i] = 1; stack[sp++] = i; } };
  for (let x = 0; x < W; x++) { push(x); push((H - 1) * W + x); }
  for (let y = 0; y < H; y++) { push(y * W); push(y * W + W - 1); }
  while (sp > 0) {
    const i = stack[--sp];
    const x = i % W;
    if (x > 0) push(i - 1);
    if (x < W - 1) push(i + 1);
    if (i >= W) push(i - W);
    if (i < W * (H - 1)) push(i + W);
  }
  let filled = 0;
  for (let i = 0; i < W * H; i++) if (out[i] === 255 && !ext[i]) { out[i] = 0; filled++; }
  return filled;
}

function buildMaskTexture(units, opts) {
  opts = opts || {};
  const W = 2048, H = 2048;
  const list = units || (REGION && REGION.units) || [];
  // N22：opts.rect = {u0,v0,u1,v1} 全国 UV 范围 ⇒ 画局部高精度遮罩（港澳台视图），坐标按该范围归一化
  const rc = opts.rect || null;
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, W, H);              // 白 = 范围外（渲染为深蓝）
  if (list.length) {
    g.fillStyle = '#000000';                                     // 黑 = 范围内
    list.forEach(u => (u.polygons || []).forEach(ring => {
      g.beginPath();
      ring.forEach((p, i) => {
        let gu = (lonToU(p[0]) - U0) / (U1 - U0), gv = (latToV(p[1]) - V0) / (V1 - V0);
        if (rc) { gu = (gu - rc.u0) / (rc.u1 - rc.u0); gv = (gv - rc.v0) / (rc.v1 - rc.v0); }
        const x = gu * W, y = gv * H;
        if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
      });
      g.closePath(); g.fill();
    }));
  }
  const d = g.getImageData(0, 0, W, H).data;
  const out = new Uint8Array(W * H);
  for (let i = 0; i < W * H; i++) out[i] = d[i * 4] >= 128 ? 255 : 0;
  // 边界内空洞回填（见 fillEnclosedHoles）：被范围完全包围的飞地一律算作范围内
  const holeFilled = fillEnclosedHoles(out, W, H);
  let outside = 0;
  for (let i = 0; i < W * H; i++) if (out[i]) outside++;
  const tex = new THREE.DataTexture(out, W, H, THREE.RedFormat, THREE.UnsignedByteType);
  tex.minFilter = tex.magFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  if (rc) {
    uni.uMaskD.value = tex;
    uni.uMaskDOn.value = 1;
    maskStateD = { data: out, W, H, holeFilled, rect: rc };
  } else {
    uni.uMask.value = tex;
    if (!uni.uMaskPrev.value) uni.uMaskPrev.value = tex;
    maskState = { data: out, W, H, holeFilled };
  }
  return { ratio: outside / (W * H), holeFilled };
}
/* 遮罩（make_sea.py → mask.png，2026-12-16）：255 = 范围外。
   与旧 buildMaskTexture 同 UV 口径、同数据约定，区别是分辨率 4096（旧的 2048），
   并且多了「海岸带陆地救援」：圈外**陆地**且离海 ≤ RESCUE_SEA_KM 一律显示
   ⇒ 靠近海岸的海岛 / 公路不被遮罩盖掉；圈外**水面**不救援 ⇒ 边界外的湖 / 河流不显示。
   没注入 window.__MASK 时返回 null，boot() 退回旧的按多边形现场生成。 */
/* 道路专用遮罩（make_sea.py → roadmask.png，2026-12-16 需求 3）：255 = 道路不可见。
   与 mask.png 同 UV 口径，区别是把「与范围内陆地相连、压在海面上的跨海公路」置为可见，
   这样连接大陆与海岛 / 海岛之间的公路不会被范围遮罩裁断。
   没注入 window.__ROADMASK 时 uRoadMaskOn 保持 0，道路退回按 uMask 裁剪。 */
async function loadRoadMask() {
  const url = window.__ROADMASK;
  if (!url) return null;
  try {
    const im = await loadImage(url);
    const c = document.createElement('canvas');
    c.width = im.naturalWidth; c.height = im.naturalHeight;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(im, 0, 0);
    const id = g.getImageData(0, 0, c.width, c.height);
    const W = c.width, H = c.height;
    const out = new Uint8Array(W * H);
    for (let i = 0; i < W * H; i++) out[i] = id.data[i * 4] >= 128 ? 255 : 0;
    const tex = new THREE.DataTexture(out, W, H, THREE.RedFormat, THREE.UnsignedByteType);
    tex.minFilter = tex.magFilter = THREE.LinearFilter;
    tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
    tex.needsUpdate = true;
    roadUni.uRoadMask.value = tex;
    roadUni.uRoadMaskOn.value = 1;
    return { W, H };
  } catch (e) {
    console.warn('roadmask load failed:', e);
    return null;
  }
}
async function loadMask() {
  if (window.__ROADMASK) loadRoadMask();
  const url = window.__MASK;
  if (!url) return null;
  try {
    const im = await loadImage(url);
    const c = document.createElement('canvas');
    c.width = im.naturalWidth; c.height = im.naturalHeight;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(im, 0, 0);
    const id = g.getImageData(0, 0, c.width, c.height);
    const W = c.width, H = c.height;
    const out = new Uint8Array(W * H);
    let outside = 0;
    for (let i = 0; i < W * H; i++) {
      const v = id.data[i * 4] >= 128 ? 255 : 0;
      out[i] = v; if (v) outside++;
    }
    const tex = new THREE.DataTexture(out, W, H, THREE.RedFormat, THREE.UnsignedByteType);
    tex.minFilter = tex.magFilter = THREE.LinearFilter;
    tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
    tex.needsUpdate = true;
    uni.uMask.value = tex;
    const meta = window.__MASKMETA || {};
    maskState = { data: out, W, H, holeFilled: meta.holeFilled || 0 };
    return { ratio: outside / (W * H), holeFilled: meta.holeFilled || 0 };
  } catch (e) {
    console.warn('mask load failed:', e);
    return null;
  }
}
function maskAt(u, v) {
  // N22：局部高精度遮罩生效且采样点落在 detail 范围内 ⇒ 读局部遮罩（与着色器同口径）
  if (uni.uMaskDOn.value > 0.5 && maskStateD) {
    const r = maskStateD.rect;
    if (u >= r.u0 && u <= r.u1 && v >= r.v0 && v <= r.v1) {
      const x = clamp(Math.floor((u - r.u0) / (r.u1 - r.u0) * maskStateD.W), 0, maskStateD.W - 1);
      const y = clamp(Math.floor((v - r.v0) / (r.v1 - r.v0) * maskStateD.H), 0, maskStateD.H - 1);
      return maskStateD.data[y * maskStateD.W + x] / 255;
    }
  }
  if (!maskState) return 0;
  const px = clamp(Math.floor(u * maskState.W), 0, maskState.W - 1);
  const py = clamp(Math.floor(v * maskState.H), 0, maskState.H - 1);
  return maskState.data[py * maskState.W + px] / 255;
}

/* ---------- 全国统一图：区域视图（相机定位 + 区域遮罩 + 景点过滤）---------- */
/* hash 格式：#/region=<code>[/city=<adcode>][/spot=<id>]；也兼容裸 #<code>（code 须是视图代码） */
function parseViewHash() {
  const raw = (location.hash || '').replace(/^#\/?/, '');
  if (!raw) return null;
  const rm = raw.match(/(?:^|\/)region=([a-z0-9_-]+)/i);
  const sm = raw.match(/(?:^|\/)spot=([^/&]+)/);
  const cm = raw.match(/(?:^|\/)city=([a-z0-9_-]+)/i);
  if (rm) return { code: rm[1].toLowerCase(), spot: sm ? decodeURIComponent(sm[1]) : null,
                   city: cm ? cm[1].toLowerCase() : null };
  if (raw.indexOf('=') < 0) {
    const bare = decodeURIComponent(raw.split('/')[0]).toLowerCase();
    if (VIEWS.some(v => v.code === bare)) return { code: bare, spot: null, city: null };
  }
  return null;
}
/* 顶栏统计：全国模式显示「当前视图可见 / 全国总数」 */
function updateStat() {
  const el = document.getElementById('stat');
  if (!el) return;
  if (NATIONAL && !SPOTS.length) {
    el.textContent = `${VIEWS.length} 个区域视图 · ${CFG.statSuffix || '全国'}`;
    return;
  }
  if (!NATIONAL) {
    el.textContent = `${SPOTS.length} 景点 · ${new Set(SPOTS.map(s => s.city).filter(Boolean)).size} 城市${CFG.statSuffix ? ' · ' + CFG.statSuffix : ''}`;
    return;
  }
  const vis = SPOTS.filter(viewHit);
  const cities = new Set(vis.map(s => s.city).filter(Boolean)).size;
  let label = currentView ? (currentView.title || currentView.name || '') : '';
  // N27：地市视图下统计口径 = 该地市景点，标题追加地市名（如「河南省 · 洛阳」）
  if (state.cityView) label = (label ? label + ' · ' : '') + (state.cityView.disp || state.cityView.name || '');
  // N20：港澳全景榜单生效时，统计口径改为「榜单内站点 / 放大后全部站点」
  const rk = rankActive();
  if (rk) {
    const inRank = vis.filter(s => rk.spots.indexOf(s.id) >= 0).length;
    el.textContent = `${inRank} 站 · ${cities} 城市${label ? ' · ' + label : ''}`
      + `（榜单「${rk.name}」· 放大看全部 ${vis.length} 站）`;
    return;
  }
  el.textContent = `${vis.length} 站 · ${cities} 城市${label ? ' · ' + label : ''}`
    + (vis.length !== SPOTS.length ? `（全国共 ${SPOTS.length} 站）` : '');
}
function applyView(code, opts) {
  opts = opts || {};
  const v = VIEWS.find(x => x.code === code) || VIEWS.find(x => x.code === 'all') || VIEWS[0];
  if (!v) return null;
  currentView = v;
  const prevMaskTex = uni.uMask.value;
  const allUnits = (REGION && REGION.units) || [];
  let units;
  if (v.maskUnits === 'all') units = allUnits;
  else {
    const want = new Set((v.maskUnits || []).map(String));
    units = allUnits.filter(u => want.has(String(u.adcode)));
  }
  // N22：有局部高精度底图的视图（港澳台 + 全部省级视图）在 detail bbox 内额外生成 2048 局部遮罩，
  // 省界 / 海岸线不再受全国 2048 遮罩分辨率限制；bbox 外仍用本视图全国遮罩（如台湾视图的钓鱼岛等外岛）。
  const mi = buildMaskTexture(units);
  const dm = detailMeta(v.code);
  if (dm) {
    buildMaskTexture(units, { rect: detailRectOf(dm) });
  } else {
    uni.uMaskDOn.value = 0;
    maskStateD = null;
  }
  // 全国视图以全国省级行政区划并集为遮罩：超出中国范围的区域渲染为画布背景色（与省 / 区域视图同口径）
  // 2026-12-21：遮罩按钮已移除；任何视图都自动遮罩当前区域之外的区域（maskOn 恒为 true）。
  const maskOn = true;
  state.maskOn = maskOn;
  uni.uMaskOn.value = maskOn ? 1 : 0;
  // R3 遮罩交叉淡入：instant 直接切换；否则旧遮罩 → 新遮罩 0.9s 过渡
  if (prevMaskTex && prevMaskTex !== uni.uMask.value && !opts.instant) {
    uni.uMaskPrev.value = prevMaskTex;
    uni.uMaskMix.value = 0;
    maskTween = { t0: performance.now(), dur: 900 };
  } else {
    setMaskInstant();
  }
  // R1 全国概览：只显示全国省界 / 省名，默认不显示景区 / 水系 / 山系标签与公路（可手动再打开）
  const ov = v.code === 'all';
  const wasOv = !!state.overview;
  state.overview = ov;
  state.hoverUnit = null;
  // N27：切换区域视图时退出地市视图（回到省级全景）
  state.cityView = null;
  state.hoverCity = null;
  cityMaskAd = null;            // N28：省级 / 全国遮罩已重建，地市遮罩缓存失效
  // N28：全国地图地名只显示到省级（区域名 = 省名，由 drawProvinces 绘制）；离开全国总览时恢复省级视图地名级别
  if (ov && !wasOv) {
    if (state.placeLv > 0) state.placeLvProv = state.placeLv;
    setPlaceLv(1);
  } else if (!ov && wasOv) {
    setPlaceLv(state.placeLvProv || 2);
  }
  const cbk = document.getElementById('cityBack');
  if (cbk) cbk.style.display = 'none';
  if (ov) { setRoad(false); setRoadName(false); setWaterName(false); setPeakName(false); setRail(false); setRailName(false); }
  else { setRoad(true); setRoadName(true); setWaterName(true); setPeakName(true); setRail(true); setRailName(true); }
  // N17/N18/N22：有局部高精度底图的视图启用 detail（港澳台内联纹理 / 省级视图懒加载分片），其余关闭
  applyDetail(v.code);
  // N27：省级视图按需懒加载地市边界分片（台湾等无地市数据的视图自动跳过；加载完成后下一帧自动绘制）
  if (NATIONAL && !ov) ensureCity(v.code);
  // N19：港澳视图启用 z14 局部详细路网（独立懒加载分片）；切到其他视图立即关闭并回退全国概览路网
  const hkmoView = !!(NATIONAL && (v.code === 'xianggang' || v.code === 'aomen'));
  if (state.hkmoDetail !== hkmoView) {
    state.hkmoDetail = hkmoView;
    if (ROADS || ROADS_HKMO) { buildRoadLegend(); bindRoadClassUI(); }
  }
  if (hkmoView) ensureHkmoRoads();
  // N20：港澳视图启用全景榜单（默认榜单见 __HKMO_RANKINGS.meta.defaults）；其他视图关闭
  const rankProv = hkmoView && RANKINGS.some(r => r.prov === v.code) ? v.code : '';
  state.rankProv = rankProv;
  state.rankFilter = rankProv ? defaultRankId(rankProv) : null;
  state.rankZoomAll = false;
  // N20：徒步路线图层（仅拥有路线数据的省份视图启用并懒加载；图例勾选行同步显隐）
  const hasTrail = !!(NATIONAL && TRAILS_META && trailProvs.has(v.code));
  const tRow = document.getElementById('lyTrailRow');
  if (tRow) tRow.style.display = hasTrail ? '' : 'none';
  if (hasTrail) ensureTrails();
  const vw = v.view || {};
  // N8：记录当前视图的默认相机距离，全国模式下公路分级阈值按它等比缩放
  state.viewDist = NATIONAL ? (vw.dist || 0) : 0;
  // N23：等级闸门按当前视图默认距离等比缩放 —— 全景只显 5A，推近逐级放出 4A/3A/2A/1A/未评级。
  // 港澳台没有 A 级评定，全部常显；全国总览态本来就不画图钉，闸门退化为配置值。
  if (NATIONAL && !ov && state.viewDist > 0) {
    const exempt = LV_UNRATED_VIEWS.indexOf(v.code) >= 0;
    state.gateNow = exempt ? LV_FRAC.map(() => Infinity)
      : LV_FRAC.map(f => (f === Infinity ? Infinity : Math.max(40, state.viewDist * f)));
    state.nameGateNow = state.gateNow.slice();
  } else {
    state.gateNow = (CFG.lvGate || []).slice();
    state.nameGateNow = (CFG.nameGate || []).slice();
  }
  const cam = state.cam;
  if (vw.lon != null) cam.lon = vw.lon;
  if (vw.lat != null) cam.lat = vw.lat;
  if (vw.dist != null) cam.dist = vw.dist;
  cam.pitch = vw.pitch != null ? vw.pitch : TOP_PITCH;
  cam.bearing = -0.35;
  state.topLock = true;
  pitchBeforeTop = null;
  if (opts.instant) {
    state.cur.lon = cam.lon; state.cur.lat = cam.lat; state.cur.dist = cam.dist;
    state.cur.pitch = cam.pitch; state.cur.bearing = cam.bearing;
    camTween = null;
  } else {
    // R3 平滑切换：从当前画面位置起 1.1s easeInOutCubic 飞向目标视图
    camTween = { t0: performance.now(), dur: prefersReducedMotion() ? 1 : 1100,
      from: { lon: state.cur.lon, lat: state.cur.lat, dist: state.cur.dist,
              pitch: state.cur.pitch, bearing: state.cur.bearing } };
  }
  state.viewFilter = v.filter || null;
  updateRankUI();                 // N20：榜单选择器 / 提示文案（需在 viewFilter 更新后算站点总数）
  const sel = document.getElementById('regionSel');
  if (sel && sel.value !== v.code) sel.value = v.code;
  const bt = document.getElementById('brandTitle');
  if (bt) bt.textContent = v.title || CFG.brand || '';
  if (v.title) document.title = v.title;
  if (!opts.noHash) {
    try {
      // keepSpot：切换区域时保留当前选中景点的深链段（该景点仍在新视图内时才保留）
      let keepSpot = '';
      if (opts.keepSpot && state.active) {
        const cur = SPOTS.find(x => x.id === state.active);
        if (cur && viewHit(cur)) keepSpot = '/spot=' + encodeURIComponent(state.active);
      }
      history.replaceState(null, '', '#/region=' + v.code + keepSpot);
    } catch (e) { /* file:// 个别内核会拒绝，忽略 */ }
  }
  // N32：区域过滤（p.hidden / state.order）每次切视图都要重算 ——
  //   之前只有「非首次」切视图才调 applyFilters ⇒ 深链直接进入省 / 地市时，
  //   外省外市的图钉与标签照样画在地图上（侧栏列表却是过滤过的，两边对不上）。
  //   buildPins 在 applyView 之前已完成，这里可以安全调用。
  applyFilters(true);
  if (!opts.initial) {
    // 切换区域后，原选中景点若不在新视图范围内 ⇒ 清掉选中与详情面板（别留着外省景点）
    if (state.active) {
      const cur = SPOTS.find(x => x.id === state.active);
      if (!cur || !viewHit(cur)) {
        state.active = null;
        const d = document.getElementById('detail');
        if (d) d.classList.add('hidden');
      }
    }
  }
  updateStat();
  syncTopBtn();
  syncZoomBtn();
  const reg = window.__app && window.__app.region;
  if (reg) {
    reg.outsideRatio = mi.ratio; reg.holeFilled = mi.holeFilled || 0;
    reg.view = v.code; reg.title = v.title || v.name || '';
    reg.maskUnits = v.maskUnits; reg.maskOn = maskOn; reg.activeUnits = units.length;
    reg.overview = ov; reg.city = null; reg.cityMask = false;
  }
  return { view: v.code, ratio: mi.ratio, holeFilled: mi.holeFilled || 0, units: units.length, maskOn, overview: ov };
}
function onRegionHashChange() {
  if (!NATIONAL) return;
  const h = parseViewHash();
  if (!h) return;
  if (!currentView || h.code !== currentView.code) applyView(h.code, { keepSpot: true });
  // N27：深链 #/region=<省>/city=<adcode> ⇒ 等该省地市分片加载后进入地市视图
  if (h.city) {
    ensureCity(h.code).then(list => {
      if (!list || !currentView || currentView.code !== h.code) return;
      const c = list.find(x => x.adcode === String(h.city)) || list.find(x => x.code === h.city);
      if (c) applyCityView(c, { keepSpot: true });
    });
  }
  if (h.spot && SPOTS.some(s => s.id === h.spot)) selectSpot(h.spot, true);
}
function initNationalUI() {
  const sel = document.getElementById('regionSel'), bt = document.getElementById('brandTitle');
  if (bt) bt.style.display = 'none';                 // 标题文字并入下拉，避免重复
  if (!sel) return;
  sel.innerHTML = '';
  // N24：按视图名称拼音首字母排序（全国置顶，其余按 py 升序）；只排下拉展示顺序，VIEWS 数组不动。
  const pyKey = v => (v.py || v.name || v.code || '').toLowerCase();
  const ordered = VIEWS.slice().sort((a, b) => {
    if (a.code === 'all') return -1;
    if (b.code === 'all') return 1;
    const ka = pyKey(a), kb = pyKey(b);
    return ka < kb ? -1 : ka > kb ? 1 : 0;
  });
  ordered.forEach(v => {
    const o = document.createElement('option');
    o.value = v.code; o.textContent = v.title || v.name || v.code;
    sel.appendChild(o);
  });
  sel.style.display = 'inline-block';
  sel.addEventListener('change', () => { if (sel.value) applyView(sel.value, {}); });
  window.addEventListener('hashchange', onRegionHashChange);
}

/* ---------- R3 平滑切换：相机补间 / 遮罩交叉淡入 ---------- */
const easeInOutCubic = p => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
function cancelCamTween(snap) {
  if (!camTween) return;
  camTween = null;
  if (snap) {
    // 用户主动操作：让指数缓动从「当前画面位置」继续，避免画面跳变
    const c = state.cur, t = state.cam;
    t.lon = c.lon; t.lat = c.lat; t.dist = c.dist; t.pitch = c.pitch; t.bearing = c.bearing;
  }
}
function setMaskInstant() {
  const old = uni.uMaskPrev.value;
  uni.uMaskPrev.value = uni.uMask.value;
  uni.uMaskMix.value = 1;
  maskTween = null;
  if (old && old !== uni.uMask.value && old.dispose) { try { old.dispose(); } catch (_) {} }
}

/* ---------- R1 全国概览：省级行政区边界 / 名称（Canvas 2D）+ 悬停 / 点击跳转 ---------- */
const PROV_SUFFIX = /(维吾尔自治区|壮族自治区|回族自治区|特别行政区|自治区|省|市)$/;
const provStats = { drawn: 0, names: 0, hover: null, boxes: [] };
let provIndex = null;
function buildProvIndex() {
  if (provIndex) return provIndex;
  const units = (REGION && REGION.units) || [];
  const singleMap = {}, anyMap = {};
  VIEWS.forEach(v => {
    if (v.code === 'all' || !Array.isArray(v.maskUnits)) return;
    if (v.maskUnits.length === 1) singleMap[String(v.maskUnits[0])] = v.code;
    v.maskUnits.forEach(a => { const k = String(a); if (!anyMap[k]) anyMap[k] = v.code; });
  });
  provIndex = [];
  units.forEach(u => {
    const rings = [];
    let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
    (u.polygons || []).forEach(ring => {
      const pts = ring.map(p => {
        minLon = Math.min(minLon, p[0]); maxLon = Math.max(maxLon, p[0]);
        minLat = Math.min(minLat, p[1]); maxLat = Math.max(maxLat, p[1]);
        const uv = uvOfLonLat(p[0], p[1]);
        const w = worldOfUV(uv[0], uv[1]);
        return { lon: p[0], lat: p[1], x: w.x, y: w.y, z: w.z };
      });
      if (pts.length >= 3) rings.push(pts);
    });
    const c = (Array.isArray(u.center) && u.center.length >= 2) ? u.center : [(minLon + maxLon) / 2, (minLat + maxLat) / 2];
    const cuv = uvOfLonLat(c[0], c[1]), cw = worldOfUV(cuv[0], cuv[1]);
    const code = String(u.adcode);
    const single = !!singleMap[code];
    provIndex.push({
      adcode: code, name: u.name || '',
      short: (u.name || '').replace(PROV_SUFFIX, '') || u.name || '',
      rings, bbox: [minLon, minLat, maxLon, maxLat], single,
      center: { lon: c[0], lat: c[1], x: cw.x, y: cw.y, z: cw.z },
      view: singleMap[code] || anyMap[code] || null
    });
  });
  return provIndex;
}
function pointInRing(lon, lat, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i].lon, yi = ring[i].lat, xj = ring[j].lon, yj = ring[j].lat;
    if (((yi > lat) !== (yj > lat)) && (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi)) inside = !inside;
  }
  return inside;
}
function unitAtLonLat(lon, lat) {
  const list = buildProvIndex();
  let fallback = null;
  for (let i = 0; i < list.length; i++) {
    const u = list[i];
    if (lon < u.bbox[0] || lon > u.bbox[2] || lat < u.bbox[1] || lat > u.bbox[3]) continue;
    let hit = false;
    for (let k = 0; k < u.rings.length && !hit; k++) hit = pointInRing(lon, lat, u.rings[k]);
    if (!hit) continue;
    if (u.single) return u;      // 有单省视图的单元优先（上饶 361100 无单省视图，落在江西境内时命中 360000）
    if (!fallback) fallback = u;
  }
  return fallback;
}
const _ray = new THREE.Raycaster();
const _plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
const _ndc = new THREE.Vector2();
const _hitPt = new THREE.Vector3();
function geoAtScreen(cx, cy) {
  const r = canvas.getBoundingClientRect();
  if (!VIEW_W || !VIEW_H) syncViewSize();
  _ndc.set(((cx - r.left) / r.width) * 2 - 1, -(((cy - r.top) / r.height) * 2 - 1));
  _ray.setFromCamera(_ndc, camera);
  let p = null, u = 0, v = 0, h = 0;
  for (let i = 0; i < 3; i++) {
    _plane.constant = -h;
    p = _ray.ray.intersectPlane(_plane, _hitPt);
    if (!p) return null;
    u = p.x / MW + 0.5; v = 0.5 - p.y / MH;
    h = elevAtU(clamp(u, 0, 1), clamp(v, 0, 1)) / 1000 * state.vex;
  }
  const lon = (clamp(u, -0.25, 1.25) * (U1 - U0) + U0) * 360 - 180;
  const vv = clamp(v, -0.25, 1.25);
  const lat = latFromMercY((0.5 - (vv * (V1 - V0) + V0)) * 2 * Math.PI);
  return { lon, lat };
}
function provinceAtScreen(cx, cy) {
  if (!NATIONAL || !state.overview) return null;
  const g = geoAtScreen(cx, cy);
  return g ? unitAtLonLat(g.lon, g.lat) : null;
}
function drawProvinces(w, h) {
  if (!gctx) return;
  provStats.drawn = 0; provStats.names = 0; provStats.boxes = [];
  if (!(NATIONAL && state.overview)) { provStats.hover = null; return; }
  const list = buildProvIndex();
  if (!list.length) return;
  gctx.setTransform(placeDpr, 0, 0, placeDpr, 0, 0);
  gctx.lineJoin = 'round'; gctx.lineCap = 'round';
  const vx = state.vex;
  const drawnUnits = [];
  list.forEach(u => {
    const path = new Path2D();
    let any = false;
    for (let k = 0; k < u.rings.length; k++) {
      const ring = u.rings[k];
      for (let i = 0; i < ring.length; i++) {
        const q = ring[i];
        v3.set(q.x, q.y, q.z * vx + 0.25).project(camera);
        const sx = (v3.x * 0.5 + 0.5) * w, sy = (-v3.y * 0.5 + 0.5) * h;
        if (i === 0) path.moveTo(sx, sy); else path.lineTo(sx, sy);
        any = true;
      }
      path.closePath();
    }
    if (any) drawnUnits.push({ u, path });
  });
  const hovAd = state.hoverUnit != null ? String(state.hoverUnit) : null;
  const hov = hovAd ? drawnUnits.find(x => x.u.adcode === hovAd) : null;
  if (hov) {
    gctx.fillStyle = 'rgba(255,224,102,0.16)';
    gctx.fill(hov.path);
  }
  gctx.save();
  // N45 sketch: parchment halo + sepia ink border; map/sat keep dark base + white line
  const skProv = state.mapMode === 'sketch';
  if (skProv) {
    gctx.strokeStyle = 'rgba(247,238,212,0.55)'; gctx.lineWidth = 3.0;
    drawnUnits.forEach(x => gctx.stroke(x.path));
    gctx.strokeStyle = 'rgba(96,68,40,0.88)'; gctx.lineWidth = 1.15;
    drawnUnits.forEach(x => gctx.stroke(x.path));
  } else {
    gctx.strokeStyle = 'rgba(6,16,26,0.55)';
    gctx.lineWidth = 3.6;
    drawnUnits.forEach(x => gctx.stroke(x.path));
    gctx.strokeStyle = 'rgba(255,255,255,0.66)';
    gctx.lineWidth = 1.25;
    drawnUnits.forEach(x => gctx.stroke(x.path));
  }
  if (hov) {
    gctx.strokeStyle = skProv ? 'rgba(168,84,30,0.95)' : 'rgba(255,214,74,0.95)';
    gctx.lineWidth = 2.6;
    gctx.stroke(hov.path);
    gctx.strokeStyle = skProv ? '#f6e3ba' : '#fff7d6';
    gctx.lineWidth = 1.1;
    gctx.stroke(hov.path);
  }
  gctx.restore();
  provStats.drawn = drawnUnits.length;
  provStats.hover = hovAd;
  // 省名：中心投影 + 简单避让（悬停省优先）
  const order = drawnUnits.slice().sort((a, b) => (a === hov ? -1 : b === hov ? 1 : 0));
  const boxes = [];
  const moving = isCamMoving();
  gctx.textAlign = 'center'; gctx.textBaseline = 'middle';
  order.forEach(x => {
    const u = x.u, c = u.center, txt = u.short;
    if (!txt) return;
    v3.set(c.x, c.y, c.z * vx + 0.4).project(camera);
    if (!(v3.z < 1)) return;
    const sx = (v3.x * 0.5 + 0.5) * w, sy = (-v3.y * 0.5 + 0.5) * h;
    if (sx < -40 || sx > w + 40 || sy < 40 || sy > h - 40) return;
    const isH = x === hov;
    const fs = isH ? 15.5 : 13.5;
    gctx.font = skFont((isH ? '700 ' : '600 ') + fs + 'px "PingFang SC","Microsoft YaHei",sans-serif');
    const tw = gctx.measureText(txt).width;
    const bx = moving ? sx : Math.round(sx), by = moving ? sy : Math.round(sy);
    const hw = tw / 2 + 3, hh = fs / 2 + 2;
    let clash = false;
    for (let k = 0; k < boxes.length; k++) {
      const b = boxes[k];
      if (bx + hw > b[0] && bx - hw < b[2] && by + hh > b[1] && by - hh < b[3]) { clash = true; break; }
    }
    if (clash && !isH) return;
    boxes.push([bx - hw, by - hh, bx + hw, by + hh]);
    gctx.lineWidth = 3.2;
    // N45 sketch: sepia ink text + parchment halo (same language as DOM labels)
    gctx.strokeStyle = skProv ? 'rgba(247,238,212,0.92)' : 'rgba(6,16,26,0.78)';
    gctx.strokeText(txt, bx, by);
    gctx.fillStyle = skProv ? (isH ? '#a2571a' : '#5a4128') : (isH ? '#ffe066' : '#fff4d6');
    gctx.fillText(txt, bx, by);
    provStats.names++;
    if (provStats.boxes.length < 80) provStats.boxes.push([bx - hw, by - hh, bx + hw, by + hh, u.adcode, txt]);
  });
}


/* ---------- N27：地市边界 / 悬停 / 点击进入地市视图 ----------
   数据：regions/cn/assets/city_region.json（make_cn_cities.py），构建期按省级视图拆成懒加载分片
         data/city_<code>.js（window.__CITY[code] = {cities:[…], spotCity:{spotId: adcode}}）；
         壳内只注入 __CITY_META（每省地市数 / 点数 / bbox）与 __CITY_URLS（分片 URL）。
   交互：省级视图绘制地市边界（暗底 + 浅线，比省界细）；悬停高亮 + 金色描边（同全国总览省界悬停）；
         点击空白（非景点 / 山 / 水标签）进入该地市视图：相机按 city.view（已按 UI 可见区完整拟合）
         飞到地市全景，遮罩仍为省级（周边地市可见、可继续点击切换），统计 / 列表 / 图钉按该地市收窄。 */
const cityIndex = {};          // 省级视图代码 → [{adcode,code,name,disp,level,parent,center,bbox,view,rings}]
const citySpotMaps = {};       // 省级视图代码 → {spotId: adcode}
const cityHasSpots = {};       // 省级视图代码 → 是否有 spotCity 归属表（决定地市视图是否按地市过滤景点）
const cityLoading = {};        // 省级视图代码 → 分片加载 Promise
const cityStats = { drawn: 0, names: 0, hover: null, active: null, prov: '', loaded: false, total: 0, boxes: [] };
let cityMaskAd = null;         // N28：当前地市遮罩对应的 adcode（同一地市重复 applyCityView 时避免重复建 2048 遮罩）
function cityShard(code) {
  return (window.__CITY && window.__CITY[code]) ? window.__CITY[code] : null;
}
function buildCityIndex(code, shard) {
  if (cityIndex[code]) return cityIndex[code];
  const list = (shard.cities || []).map(c => {
    const rings = [];
    (c.polygons || []).forEach(ring => {
      const pts = [];
      for (let i = 0; i < ring.length; i++) {
        const p = ring[i];
        const uv = uvOfLonLat(p[0], p[1]);
        const w = worldOfUV(uv[0], uv[1]);
        pts.push({ lon: p[0], lat: p[1], x: w.x, y: w.y, z: w.z });
      }
      if (pts.length >= 3) rings.push(pts);
    });
    const ctr = c.center || [(c.bbox[0] + c.bbox[2]) / 2, (c.bbox[1] + c.bbox[3]) / 2];
    const cu = uvOfLonLat(ctr[0], ctr[1]), cw = worldOfUV(cu[0], cu[1]);
    return {
      adcode: String(c.adcode), code: c.code || '', name: c.name || '',
      short: c.short || '', disp: c.disp || c.short || c.name || '',
      level: c.level || 'city', parent: c.parent || code, prov: c.prov || '',
      center: { lon: ctr[0], lat: ctr[1], x: cw.x, y: cw.y, z: cw.z },
      bbox: c.bbox, view: c.view || null, rings
    };
  });
  cityIndex[code] = list;
  const m = shard.spotCity || {};
  citySpotMaps[code] = m;
  cityHasSpots[code] = Object.keys(m).length > 0;
  return list;
}
function ensureCity(code) {
  if (!NATIONAL || !code) return Promise.resolve(null);
  if (cityIndex[code]) return Promise.resolve(cityIndex[code]);
  const sh = cityShard(code);
  if (sh) return Promise.resolve(buildCityIndex(code, sh));
  const url = CITY_URLS && CITY_URLS[code];
  if (!url) return Promise.resolve(null);
  if (cityLoading[code]) return cityLoading[code];
  cityLoading[code] = new Promise(res => {
    const sc = document.createElement('script');
    sc.src = url;
    sc.onload = () => {
      cityLoading[code] = null;
      const s = cityShard(code);
      res(s ? buildCityIndex(code, s) : null);
    };
    sc.onerror = () => { cityLoading[code] = null; console.warn('city shard load failed:', code); res(null); };
    document.head.appendChild(sc);
  });
  return cityLoading[code];
}
function cityAtLonLat(lon, lat, prov) {
  const list = cityIndex[prov];
  if (!list) return null;
  for (let i = 0; i < list.length; i++) {
    const c = list[i], b = c.bbox;
    if (lon < b[0] || lon > b[2] || lat < b[1] || lat > b[3]) continue;
    for (let k = 0; k < c.rings.length; k++) if (pointInRing(lon, lat, c.rings[k])) return c;
  }
  return null;
}
function cityAtScreen(cx, cy) {
  if (!NATIONAL || state.overview || !currentView) return null;
  if (!cityIndex[currentView.code]) return null;
  const g = geoAtScreen(cx, cy);
  if (!g) return null;
  const c = cityAtLonLat(g.lon, g.lat, currentView.code);
  // N28：地市视图只命中当前地市（其余区域已被遮罩），点击遮罩空白返回全省
  if (state.cityView) return (c && String(c.adcode) === String(state.cityView.adcode)) ? c : null;
  return c;
}
function cityModeActive() {
  return !!(NATIONAL && currentView && !state.overview && cityIndex[currentView.code]);
}
/* 点击位置是否压在任一可见 DOM 标签上（景点标签 / 山名 / 水系名 / 海拔 / 边缘名）——
   这些标签本身有 pointer-events，但水系名 / 海拔 / 边缘名为 pointer-events:none（点击会穿透到画布），
   故点击时统一按元素矩形判定，避免「点标签却跳进地市」。 */
function labelAtScreen(cx, cy) {
  const els = document.querySelectorAll('#labels .lbl');
  for (let i = 0; i < els.length; i++) {
    const el = els[i];
    if (el.style.display === 'none') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if (cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom) return el;
  }
  return null;
}
/* 进入地市视图：相机飞到地市全景（city.view 已按 UI 可见区完整拟合，四边留白 ≥ 20px），
   地市统计 / 列表 / 图钉按 spotCity 收窄；省级遮罩 / 局部高精度底图保持不变（周边地市可见、可点击切换）。 */
function applyCityView(city, opts) {
  opts = opts || {};
  if (!NATIONAL || !city || !currentView || city.parent !== currentView.code) return null;
  state.cityView = city;
  state.hoverCity = null;
  const prov = currentView.code;
  // N28：地市视图遮罩其他区域 —— 主遮罩与局部高精度遮罩都只按该地市多边形重建（区外深蓝，仅该地市可见）。
  // 同一地市重复调用（如地市视图点「全景」）且遮罩已建时跳过，避免重复建 2048 遮罩卡顿。
  let mi = null;
  if (cityMaskAd !== String(city.adcode)) {
    const prevMaskTex = uni.uMask.value;
    const cityUnit = { adcode: city.adcode,
      polygons: city.rings.map(r => r.map(p => [p.lon, p.lat])) };
    mi = buildMaskTexture([cityUnit]);
    const dm = detailMeta(prov);
    if (dm) buildMaskTexture([cityUnit], { rect: detailRectOf(dm) });
    else { uni.uMaskDOn.value = 0; maskStateD = null; }
    state.maskOn = true;
    uni.uMaskOn.value = 1;
    if (prevMaskTex && prevMaskTex !== uni.uMask.value && !opts.instant) {
      uni.uMaskPrev.value = prevMaskTex;
      uni.uMaskMix.value = 0;
      maskTween = { t0: performance.now(), dur: 900 };
    } else {
      setMaskInstant();
      if (prevMaskTex && prevMaskTex !== uni.uMask.value && prevMaskTex !== uni.uMaskPrev.value && prevMaskTex.dispose) {
        try { prevMaskTex.dispose(); } catch (_) {}
      }
    }
    cityMaskAd = String(city.adcode);
  }
  const cvw = city.view || {};
  const cam = state.cam;
  if (cvw.lon != null) cam.lon = cvw.lon;
  if (cvw.lat != null) cam.lat = cvw.lat;
  if (cvw.dist != null) cam.dist = cvw.dist;
  cam.pitch = cvw.pitch != null ? cvw.pitch : TOP_PITCH;
  cam.bearing = -0.35;
  state.topLock = true;
  pitchBeforeTop = null;
  if (opts.instant) {
    state.cur.lon = cam.lon; state.cur.lat = cam.lat; state.cur.dist = cam.dist;
    state.cur.pitch = cam.pitch; state.cur.bearing = cam.bearing;
    camTween = null;
  } else {
    camTween = { t0: performance.now(), dur: prefersReducedMotion() ? 1 : 1100,
      from: { lon: state.cur.lon, lat: state.cur.lat, dist: state.cur.dist,
              pitch: state.cur.pitch, bearing: state.cur.bearing } };
  }
  // N23：等级闸门 / 路网 LOD 按地市取景距离重新缩放；
  // N28：地市视图默认显示本市全部景点 —— 等级闸门 / 名称闸门全部放开（5A…未评级均显示图钉与名称）。
  ensureSpotIcons();                                       // N31：地市视图按需拉取 5A 手绘图标分片
  state.viewDist = cvw.dist || state.viewDist;
  state.gateNow = LV_FRAC.map(() => Infinity);
  state.nameGateNow = state.gateNow.slice();
  applyFilters(true);
  if (state.active) {
    const cur = SPOTS.find(x => x.id === state.active);
    if (!cur || !viewHit(cur)) {
      state.active = null;
      const d = document.getElementById('detail');
      if (d) d.classList.add('hidden');
    }
  }
  updateRankUI();
  updateStat();
  syncZoomBtn();
  const cbk = document.getElementById('cityBack');
  if (cbk) cbk.style.display = '';
  if (!opts.noHash) {
    try {
      let ks = '';
      if (opts.keepSpot && state.active) {
        const cur = SPOTS.find(x => x.id === state.active);
        if (cur && viewHit(cur)) ks = '/spot=' + encodeURIComponent(state.active);
      }
      history.replaceState(null, '', '#/region=' + prov + '/city=' + encodeURIComponent(city.adcode) + ks);
    } catch (e) { /* file:// 个别内核会拒绝，忽略 */ }
  }
  const reg = window.__app && window.__app.region;
  if (reg) {
    if (mi) { reg.outsideRatio = mi.ratio; reg.holeFilled = mi.holeFilled || 0; }
    reg.city = city.adcode; reg.cityMask = true;
  }
  return { city: city.code, adcode: city.adcode, name: city.name, view: city.view };
}
function drawCities(w, h) {
  cityStats.drawn = 0; cityStats.names = 0; cityStats.hover = null; cityStats.active = null;
  cityStats.prov = ''; cityStats.loaded = false; cityStats.total = 0; cityStats.boxes = [];
  if (!gctx) return;
  if (!(NATIONAL && !state.overview && currentView)) return;
  const prov = currentView.code;
  const list = cityIndex[prov];
  cityStats.prov = prov;
  cityStats.loaded = !!list;
  cityStats.total = list ? list.length : 0;
  if (!list || !list.length) return;
  gctx.setTransform(placeDpr, 0, 0, placeDpr, 0, 0);
  gctx.lineJoin = 'round'; gctx.lineCap = 'round';
  const vx = state.vex;
  const active = state.cityView;
  const hovAd = state.hoverCity != null ? String(state.hoverCity) : null;
  const drawnList = [];
  list.forEach(c => {
    // N28：地市视图只绘制当前地市（其余地市被遮罩，不再画边界 / 注记）
    if (active && String(c.adcode) !== String(active.adcode)) return;
    const path = new Path2D();
    let any = false;
    for (let k = 0; k < c.rings.length; k++) {
      const ring = c.rings[k];
      for (let i = 0; i < ring.length; i++) {
        const q = ring[i];
        v3.set(q.x, q.y, q.z * vx + 0.25).project(camera);
        const sx = (v3.x * 0.5 + 0.5) * w, sy = (-v3.y * 0.5 + 0.5) * h;
        if (i === 0) path.moveTo(sx, sy); else path.lineTo(sx, sy);
        any = true;
      }
      path.closePath();
    }
    if (any) drawnList.push({ c, path });
  });
  const act = active ? drawnList.find(x => x.c.adcode === String(active.adcode)) : null;
  const hov = hovAd ? drawnList.find(x => x.c.adcode === hovAd) : null;
  // N45 sketch: city border = dark base + pale parchment line; map/sat keep bright white line
  const skCity = state.mapMode === 'sketch';
  if (act) { gctx.fillStyle = 'rgba(255,224,102,0.12)'; gctx.fill(act.path); }
  if (hov && hov !== act) { gctx.fillStyle = 'rgba(255,224,102,0.20)'; gctx.fill(hov.path); }
  gctx.save();
  gctx.strokeStyle = skCity ? 'rgba(74,48,26,0.42)' : 'rgba(6,16,26,0.62)';
  gctx.lineWidth = skCity ? 3.8 : 4.4;
  drawnList.forEach(x => gctx.stroke(x.path));
  gctx.strokeStyle = skCity
    ? (active ? 'rgba(214,196,160,0.55)' : 'rgba(214,196,160,0.90)')
    : (active ? 'rgba(240,247,255,0.55)' : 'rgba(240,247,255,0.92)');
  gctx.lineWidth = skCity ? 1.45 : 1.55;
  drawnList.forEach(x => gctx.stroke(x.path));
  if (act) {
    gctx.strokeStyle = skCity ? 'rgba(74,48,26,0.72)' : 'rgba(6,16,26,0.72)'; gctx.lineWidth = 5.2; gctx.stroke(act.path);
    gctx.strokeStyle = skCity ? 'rgba(176,104,36,0.98)' : 'rgba(255,206,64,0.98)'; gctx.lineWidth = 3.0; gctx.stroke(act.path);
    gctx.strokeStyle = skCity ? '#f6e3ba' : '#fff7d6'; gctx.lineWidth = 1.15; gctx.stroke(act.path);
  }
  if (hov && hov !== act) {
    gctx.strokeStyle = skCity ? 'rgba(74,48,26,0.72)' : 'rgba(6,16,26,0.72)'; gctx.lineWidth = 5.2; gctx.stroke(hov.path);
    gctx.strokeStyle = skCity ? 'rgba(180,108,38,0.98)' : 'rgba(255,210,72,0.98)'; gctx.lineWidth = 3.2; gctx.stroke(hov.path);
    gctx.strokeStyle = skCity ? '#f6e3ba' : '#fff7d6'; gctx.lineWidth = 1.2; gctx.stroke(hov.path);
  }
  gctx.restore();
  cityStats.drawn = drawnList.length;
  cityStats.hover = hovAd;
  cityStats.active = active ? String(active.adcode) : null;
  // 地市注记：悬停 / 选中优先且必定显示；其余城市仅在未被地名层注记覆盖时补标（直辖市辖区等）
  const moving = isCamMoving();
  const boxes = [];
  const placeBoxes = placeStats.boxes || [];
  const placeNames = (placeStats.names || []).map(a => a[3] || '');
  const order = drawnList.slice().sort((a, b) => {
    const sc = x => (x === hov ? 0 : x === act ? 1 : 2);
    return sc(a) - sc(b);
  });
  gctx.textAlign = 'center'; gctx.textBaseline = 'middle';
  order.forEach(x => {
    const c = x.c;
    const isH = x === hov, isA = x === act;
    const txt = c.disp || c.short || c.name;
    if (!txt) return;
    const ctr = c.center;
    v3.set(ctr.x, ctr.y, ctr.z * vx + 0.4).project(camera);
    if (!(v3.z < 1)) return;
    const sx = (v3.x * 0.5 + 0.5) * w, sy = (-v3.y * 0.5 + 0.5) * h;
    if (sx < -40 || sx > w + 40 || sy < 60 || sy > h - 30) return;
    if (!isH && !isA) {
      const core = txt.replace(/(自治州|地区|林区|盟|市|区|县|州)$/, '');
      let dup = false;
      if (core) { for (let k = 0; k < placeNames.length; k++) if (placeNames[k] && placeNames[k].indexOf(core) >= 0) { dup = true; break; } }
      if (!dup) {
        for (let k = 0; k < placeBoxes.length; k++) {
          const b = placeBoxes[k];
          if (sx + 12 > b[0] && sx - 12 < b[2] && sy + 8 > b[1] && sy - 8 < b[3]) { dup = true; break; }
        }
      }
      if (dup) return;
    }
    const fs = isH ? 15 : (isA ? 15.5 : 12.5);
    gctx.font = skFont((isH || isA ? '700 ' : '600 ') + fs + 'px "PingFang SC","Microsoft YaHei",sans-serif');
    const tw = gctx.measureText(txt).width;
    const bx = moving ? sx : Math.round(sx), by = moving ? sy : Math.round(sy);
    const hw = tw / 2 + 3, hh = fs / 2 + 2;
    let clash = false;
    for (let k = 0; k < boxes.length; k++) {
      const b = boxes[k];
      if (bx + hw > b[0] && bx - hw < b[2] && by + hh > b[1] && by - hh < b[3]) { clash = true; break; }
    }
    if (clash && !isH && !isA) return;
    boxes.push([bx - hw, by - hh, bx + hw, by + hh]);
    gctx.lineWidth = 3.2;
    // N45 sketch: sepia ink text + parchment halo
    const skCName = state.mapMode === 'sketch';
    gctx.strokeStyle = skCName ? 'rgba(247,238,212,0.90)' : 'rgba(6,16,26,0.82)';
    gctx.strokeText(txt, bx, by);
    gctx.fillStyle = skCName
      ? ((isH || isA) ? '#a2571a' : '#5a4128')
      : ((isH || isA) ? '#ffe066' : '#eaf2ff');
    gctx.fillText(txt, bx, by);
    cityStats.names++;
    if (cityStats.boxes.length < 80) cityStats.boxes.push([bx - hw, by - hh, bx + hw, by + hh, c.adcode, txt]);
  });
}

/* ---------- N22：南海诸岛 / 九段线 / 南海插图 ----------
   数据：window.__SOUTHSEA = regions/cn/assets/south_sea.json（make_cn_southsea.py）
     dashes[10]  = 九段线各段折线 [[lon,lat]...]（DataV 100000_JD）
     islands[138] = 岛礁多边形 { r:[[lon,lat]...], c:[lon,lat], a:面积, g:'hn'|'gd'|'tw' }
     points[5]   = 要点圆点（曾母暗沙 / 黄岩岛 / 永兴岛 / 钓鱼岛 / 赤尾屿）
     labels[10]  = 注记（南海 / 东沙·西沙·中沙·南沙群岛 / 各要点）
   绘制：2D 叠加画布 #geo 屏幕空间（不读遮罩 —— 南海诸岛在「全国」视图的海南遮罩之外也须可见），
         线宽按 CSS 像素恒定；全国总览（state.overview）显示注记，省级视图只画线 + 岛礁。
   插图：全国总览时右下角 #southSeaInset 显示简化南海缩略图，点击进入 hainan 视图。 */
const SOUTHSEA = NATIONAL ? (window.__SOUTHSEA || null) : null;
const SS_VIEWS = ['all', 'hainan'];          // 显示南海诸岛 / 九段线的主图视图
const SS_LABEL_OUT = 0.75;                    // 注记点投影到屏幕外该边距之外则不画（超宽视图裁切）
const southSeaStats = { visible: false, dashes: 0, islands: 0, points: 0, labels: 0, names: [], inset: false };
const ssData = (function () {
  if (!SOUTHSEA) return null;
  const mk = (lon, lat) => { const uv = uvOfLonLat(lon, lat), w = worldOfUV(uv[0], uv[1]); return { lon, lat, x: w.x, y: w.y, z: w.z }; };
  const mkLL = a => mk(a[0], a[1]);
  const loc = r => r.map(mkLL);          // 线 / 点：只取地形高程（低俯角时贴地）
  const poly = r => r.map(p => {         // 岛礁：抬高 0.25 km，避免低俯角时被高程起伏遮住
    const q = mk(p[0], p[1]); q.z += 0.25; return q;
  });
  return {
    dashes: (SOUTHSEA.dashes || []).map(r => ({ pts: loc(r), c: mk(...(r[0] && r[1] ? [(r[0][0] + r[r.length - 1][0]) / 2, (r[0][1] + r[r.length - 1][1]) / 2] : r[0])) })),
    islands: (SOUTHSEA.islands || []).map(it => ({ g: it.g, c: mkLL(it.c), a: it.a || 0, ring: poly(it.r || []) })),
    points: (SOUTHSEA.points || []).map(p => Object.assign(mk(p.lon, p.lat), { name: p.name })),
    labels: (SOUTHSEA.labels || []).map(p => Object.assign(mk(p.lon, p.lat), { name: p.name, kind: p.kind || 'place' }))
  };
})();
function southSeaVisible() {
  return !!(NATIONAL && ssData && currentView && SS_VIEWS.indexOf(currentView.code) >= 0);
}
function southSeaAtScreen(lon, lat) {
  const [u, v] = uvOfLonLat(lon, lat), w = worldOfUV(u, v);
  const s = screenOf({ x: w.x, y: w.y, z: w.z * state.vex + 0.25 });
  return { x: s.x, y: s.y, vis: s.z < 1 };
}
// 屏幕空间描线：折线相邻顶点过近（<1.2 px）时合并，避免细小折返在端头堆成墨点
function strokeScreenPoly(g, pts, dpr) {
  g.beginPath();
  let lx = 1e9, ly = 1e9, n = 0;
  for (let i = 0; i < pts.length; i++) {
    const p = pts[i];
    if (!(p.z < 1)) continue;
    const x = p.x * dpr, y = p.y * dpr;
    if (n && Math.abs(x - lx) < 1.2 * dpr && Math.abs(y - ly) < 1.2 * dpr) continue;
    if (!n) g.moveTo(x, y); else g.lineTo(x, y);
    lx = x; ly = y; n++;
  }
  if (n >= 2) g.stroke();
}
function drawSouthSea(w, h) {
  southSeaStats.visible = false; southSeaStats.dashes = 0; southSeaStats.islands = 0;
  southSeaStats.points = 0; southSeaStats.labels = 0; southSeaStats.names = [];
  if (!gctx || !southSeaVisible()) return;
  southSeaStats.visible = true;
  const dpr = placeDpr, D = ssData, vx = state.vex, ov = !!state.overview;
  const moving = isCamMoving();
  const P = (q, lift) => { const s = screenOf({ x: q.x, y: q.y, z: q.z * vx + (lift || 0) }); s.vis = s.z < 1; return s; };
  const inView = s => s.vis && s.x > -SS_LABEL_OUT * w && s.x < (1 + SS_LABEL_OUT) * w && s.y > -SS_LABEL_OUT * h && s.y < (1 + SS_LABEL_OUT) * h;
  // 随镜头推近略加粗（全国 dist≈5304 为 3.4 px；海南视图 dist≈1100 约 4.6 px；封顶 5.5 px）
  const kz = clamp(1 + 0.32 * Math.log(Math.max(1, (state.viewDist || 5304) / 2400)), 1, 1.75);
  gctx.save();
  gctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  gctx.lineJoin = 'round'; gctx.lineCap = 'round';
  // 1) 九段线：暗底描边 + 暖红主线（与省界白线、公路 / 铁路色都区分开）
  const dashPx = D.dashes.map(d => d.pts.map(q => P(q, 0.15)));
  gctx.strokeStyle = 'rgba(16,6,8,0.62)'; gctx.lineWidth = 3.4 * kz + 2.6;
  let nd = 0; dashPx.forEach(ps => { if (ps.some(inView)) { strokeScreenPoly(gctx, ps, dpr); nd++; } });
  gctx.strokeStyle = 'rgba(255,74,52,0.96)'; gctx.lineWidth = 3.4 * kz;
  dashPx.forEach(ps => { if (ps.some(inView)) strokeScreenPoly(gctx, ps, dpr); });
  southSeaStats.dashes = nd;
  // 2) 岛礁：多边形填充 + 细描边；屏幕上过小（长边 < 2.2 px）时改画 1.6–2.6 px 圆点
  let ni = 0;
  const dotIslands = [];
  gctx.fillStyle = 'rgba(255,236,196,0.96)';
  gctx.strokeStyle = 'rgba(24,10,8,0.80)';
  gctx.lineWidth = 0.7;
  D.islands.forEach(it => {
    const ps = it.ring.map(q => P(q, 0));
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9, any = false;
    for (let i = 0; i < ps.length; i++) {
      const p = ps[i]; if (!p.vis) continue; any = true;
      if (p.x < x0) x0 = p.x; if (p.x > x1) x1 = p.x; if (p.y < y0) y0 = p.y; if (p.y > y1) y1 = p.y;
    }
    if (!any || x1 < -20 || x0 > w + 20 || y1 < -20 || y0 > h + 20) return;
    ni++;
    const ext = Math.max(x1 - x0, y1 - y0);
    const c = P(it.c, 0.2);
    if (!c.vis) return;
    if (ext < 2.2) { dotIslands.push(c, it); return; }
    gctx.beginPath();
    let first = true;
    for (let i = 0; i < ps.length; i++) { const p = ps[i]; if (!p.vis) continue; if (first) { gctx.moveTo(p.x, p.y); first = false; } else gctx.lineTo(p.x, p.y); }
    gctx.closePath(); gctx.fill(); gctx.stroke();
  });
  for (let i = 0; i < dotIslands.length; i += 2) {
    const c = dotIslands[i], it = dotIslands[i + 1];
    const r = clamp(0.9 + Math.sqrt(Math.max(0, it.a || 0)) * 1.1, 1.5, 3.0);
    gctx.beginPath(); gctx.arc(c.x, c.y, r, 0, Math.PI * 2);
    gctx.fillStyle = 'rgba(255,226,170,0.95)'; gctx.fill();
    gctx.strokeStyle = 'rgba(24,10,8,0.75)'; gctx.lineWidth = 0.8; gctx.stroke();
  }
  southSeaStats.islands = ni;
  // 3) 要点圆点（全国总览不画 —— 由注记带小点代替，避免与注记叠成两层）
  if (!ov) {
    let np = 0;
    D.points.forEach(pt => {
      const s = P(pt, 0.3); if (!inView(s)) return; np++;
      gctx.beginPath(); gctx.arc(s.x, s.y, 3.4, 0, Math.PI * 2);
      gctx.fillStyle = '#ffd86b'; gctx.fill();
      gctx.lineWidth = 1.4; gctx.strokeStyle = 'rgba(20,10,6,0.9)'; gctx.stroke();
    });
    southSeaStats.points = np;
  }
  // 4) 注记（全国总览 + 海南视图）：海域 / 群岛 / 要点，按屏幕位置做简单避让。
  //    海南视图镜头更近，字号略小、避让框更宽，避免盖住岛礁 / 九段线。
  {
    const boxes = [];
    const put = (txt, x, y, fs, wt, color, halo, dot) => {
      if (x < 6 || x > w - 6 || y < 64 || y > h - 40) return false;
      gctx.font = skFont(wt + ' ' + fs + 'px "PingFang SC","Microsoft YaHei",sans-serif');
      gctx.textAlign = 'center'; gctx.textBaseline = 'middle';
      const tw = gctx.measureText(txt).width, hw = tw / 2 + (dot ? 9 : 3), hh = fs / 2 + 2.5;
      const X = moving ? x : Math.round(x), Y = moving ? y : Math.round(y);
      for (let k = 0; k < boxes.length; k++) {
        const b = boxes[k];
        if (X + hw > b[0] && X - hw < b[2] && Y + hh > b[1] && Y - hh < b[3]) return false;
      }
      boxes.push([X - hw, Y - hh, X + hw, Y + hh]);
      if (dot) {
        gctx.beginPath(); gctx.arc(X, Y, 2.6, 0, Math.PI * 2);
        gctx.fillStyle = '#ffd86b'; gctx.fill();
        gctx.lineWidth = 1.1; gctx.strokeStyle = 'rgba(20,10,6,0.9)'; gctx.stroke();
      }
      gctx.lineWidth = 3.4; gctx.strokeStyle = halo; gctx.strokeText(txt, X, Y + (dot ? fs * 0.78 : 0));
      gctx.fillStyle = color; gctx.fillText(txt, X, Y + (dot ? fs * 0.78 : 0));
      southSeaStats.labels++; southSeaStats.names.push(txt);
      return true;
    };
    const LS = ov ? 1 : 0.88;
    const STY = {
      sea:   { fs: 15 * LS, wt: '700', color: '#bfe6ff', halo: 'rgba(6,22,38,0.90)', off: [0, 0] },
      group: { fs: 12.5 * LS, wt: '600', color: '#e6f4ff', halo: 'rgba(6,22,38,0.88)', off: [0, 0] },
      place: { fs: 11.5 * LS, wt: '500', color: '#fff0cf', halo: 'rgba(10,16,24,0.88)', off: [0, 7] }
    };
    D.labels.forEach((L, li) => {
      const st = STY[L.kind] || STY.place, s = P(L, 0.3); if (!inView(s)) return;
      // 海南视图「南海」大字挪到左下空白处，避免压住南沙 / 中沙群岛注记
      const off = (!ov && li === 0) ? [0, 46] : [st.off[0], st.off[1]];
      put(L.name, s.x + off[0], s.y + off[1], st.fs, st.wt, st.color, st.halo, L.kind === 'place');
    });
  }
  gctx.restore();
}
/* 全国总览右下角南海插图：简化投影（经度线性、纬度墨卡托），只画本插图框内的南海范围 */
const insetCv = document.getElementById('southSeaInset');
let insetCtx = null, insetShown = false;
const INSET_BB = [105.0, 1.8, 124.3, 24.2];   // [lon_min, lat_min, lon_max, lat_max]（含东沙 / 钓鱼岛 / 曾母暗沙）
function drawSouthSeaInset() {
  if (!insetCv) return;
  const show = !!(NATIONAL && ssData && state.overview);
  if (insetShown !== show) { insetCv.style.display = show ? 'block' : 'none'; insetShown = show; }
  southSeaStats.inset = show;
  if (!show) return;
  if (!insetCtx) { insetCtx = insetCv.getContext('2d'); skPatchTextCtx(insetCtx); }
  const g = insetCtx, W = 178, H = 226, dpr = Math.min(window.devicePixelRatio || 1, 2);
  if (insetCv.width !== Math.round(W * dpr) || insetCv.height !== Math.round(H * dpr)) {
    insetCv.width = Math.round(W * dpr); insetCv.height = Math.round(H * dpr);
  }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  const padL = 8, padR = 8, padT = 22, padB = 8;
  const m0 = mercY(INSET_BB[1]), m1 = mercY(INSET_BB[3]);
  // 插图是示意性缩略图，允许 X/Y 独立缩放以填满方框（否则南海纵向跨度大、横向窄，会压成一条线）
  const sx = (W - padL - padR) / (INSET_BB[2] - INSET_BB[0]);
  const sy = (H - padT - padB) / (m1 - m0);
  const ox = padL, oy = padT;
  const px = lon => ox + (lon - INSET_BB[0]) * sx, py = lat => oy + (m1 - mercY(lat)) * sy;
  // 标题 + 底部提示
  g.font = skFont('600 11px "PingFang SC","Microsoft YaHei",sans-serif');
  g.textAlign = 'left'; g.textBaseline = 'middle';
  g.fillStyle = 'rgba(191,230,255,0.92)'; g.fillText('南海诸岛', 8, 11);
  g.font = '500 9px "PingFang SC","Microsoft YaHei",sans-serif'; g.textAlign = 'right';
  g.fillStyle = 'rgba(214,228,244,0.62)'; g.fillText('点击放大 ›', W - 8, 11);
  // 海南岛 / 台湾岛等陆地（当前视图遮罩单位；只画插图框内的环）
  const units = (REGION && REGION.units) || [];
  g.fillStyle = 'rgba(176,204,170,0.62)'; g.strokeStyle = 'rgba(236,244,226,0.55)'; g.lineWidth = 0.6;
  for (let k = 0; k < units.length; k++) {
    const u = units[k];
    if (currentView && Array.isArray(currentView.maskUnits) && currentView.maskUnits !== 'all' && String(u.adcode) !== '460000') continue;
    (u.polygons || []).forEach(ring => {
      if (ring.length < 3) return;
      let minLon = 1e9, maxLon = -1e9, minLat = 1e9, maxLat = -1e9;
      for (let i = 0; i < ring.length; i++) { const p = ring[i]; if (p[0] < minLon) minLon = p[0]; if (p[0] > maxLon) maxLon = p[0]; if (p[1] < minLat) minLat = p[1]; if (p[1] > maxLat) maxLat = p[1]; }
      if (maxLon < INSET_BB[0] || minLon > INSET_BB[2] || maxLat < INSET_BB[1] || minLat > INSET_BB[3]) return;
      g.beginPath();
      for (let i = 0; i < ring.length; i++) { const p = ring[i]; if (i) g.lineTo(px(p[0]), py(p[1])); else g.moveTo(px(p[0]), py(p[1])); }
      g.closePath(); g.fill(); g.stroke();
    });
  }
  // 九段线
  const dg = (SOUTHSEA.dashes || []);
  g.lineJoin = 'round'; g.lineCap = 'round';
  g.strokeStyle = 'rgba(20,8,10,0.6)'; g.lineWidth = 3.2;
  dg.forEach(r => { g.beginPath(); r.forEach((p, i) => i ? g.lineTo(px(p[0]), py(p[1])) : g.moveTo(px(p[0]), py(p[1]))); g.stroke(); });
  g.strokeStyle = 'rgba(255,84,62,0.98)'; g.lineWidth = 2.1;
  dg.forEach(r => { g.beginPath(); r.forEach((p, i) => i ? g.lineTo(px(p[0]), py(p[1])) : g.moveTo(px(p[0]), py(p[1]))); g.stroke(); });
  // 岛礁（南海诸岛岛礁点在插图内画点；其它陆地已由上面的遮罩环画出）
  g.fillStyle = 'rgba(255,232,186,0.95)';
  (SOUTHSEA.islands || []).forEach(it => {
    const c = it.c; if (!c) return;
    if (c[0] < INSET_BB[0] || c[0] > INSET_BB[2] || c[1] < INSET_BB[1] || c[1] > INSET_BB[3]) return;
    if (String(it.g) !== 'hn') return;
    const r = clamp(0.7 + Math.sqrt(Math.max(0, it.a || 0)) * 0.9, 1.1, 2.2);
    g.beginPath(); g.arc(px(c[0]), py(c[1]), r, 0, Math.PI * 2); g.fill();
  });
  // 注记：南海 / 群岛 / 要点小点
  const lbl = (t, lon, lat, fs, col, wt) => {
    g.font = skFont((wt || 600) + ' ' + fs + 'px "PingFang SC","Microsoft YaHei",sans-serif');
    g.textAlign = 'center'; g.textBaseline = 'middle';
    g.lineWidth = 2.6; g.strokeStyle = 'rgba(6,20,34,0.9)'; g.strokeText(t, px(lon), py(lat));
    g.fillStyle = col; g.fillText(t, px(lon), py(lat));
  };
  lbl('南海', 115.2, 13.9, 11.5, '#bfe6ff', 700);
  lbl('东沙群岛', 117.2, 21.3, 8.5, '#e6f4ff');
  lbl('西沙群岛', 111.0, 17.4, 8.5, '#e6f4ff');
  lbl('中沙群岛', 114.9, 15.4, 8.5, '#e6f4ff');
  lbl('南沙群岛', 114.2, 10.0, 8.5, '#e6f4ff');
  lbl('曾母暗沙', 112.3, 3.2, 8, '#ffe9c2', 500);
  lbl('黄岩岛', 118.6, 15.6, 8, '#ffe9c2', 500);
}

/* ---------- 公路网图层（矢量瓦片 → 贴地 ribbon，屏幕宽度随相机距离自适应） ---------- */
// 高速画双线（红色边线 + 浅色芯），国道 / 省道 / 县道用粗细不同的单线。
// w = 半宽系数：半宽 = w * uRoadPx 个设备像素。
const ROAD_STYLE = {
  motorway:  { color: '#ff4b3e', color2: '#fff0ea', w: 2.6, double: true },   // 高速：双线
  trunk:     { color: '#ff9f1c', w: 1.45 },                                    // 国道/快速路：粗单线
  primary:   { color: '#ffe066', w: 1.1 },                                     // 省道/主干道：中单线
  secondary: { color: '#f2f6fa', w: 0.8 },                                     // 县道：细单线
  tertiary:  { color: '#c9d6e6', w: 0.62 },                                    // N19 港澳支路：更细单线（仅港澳详细路网）
  minor:     { color: '#a9bacd', w: 0.5 },                                     // N19 港澳街巷：最细单线（仅港澳详细路网）
  // N36：铁路改成「斑马纹」—— 沿线方向深浅相间的短块（经典铁路符号），高铁 / 普速各一套配色：
  //   普速 = 深蓝 ↔ 浅蓝，高铁 = 品红 ↔ 浅粉（两者一眼可分）；原来的「边线 + 浅色芯」双线改单带斑马纹。
  rail:      { color: '#2f5fd0', color2: '#eaf2ff', w: 1.9, stripe: true },    // N36 普速铁路：深蓝/浅蓝斑马纹（独立图层，不进公路图例）
  hsr:       { color: '#c0248f', color2: '#fdeef8', w: 2.3, stripe: true },    // N36 高速铁路：品红/浅粉斑马纹（与普速蓝区分，图例分行）
  trail:     { color: '#0b6b3a', color2: '#8dffb4', w: 2.0, double: true }     // N20 徒步路线：深绿边线 + 亮绿芯（麦理浩径；独立图层，不进公路图例）
};
// N34：手绘视图路网配色 —— 统一收进「暖褐墨系」，并给每条路加一圈纸色晕圈（SKETCH_ROAD_HALO_*）。
//   背景：N33 的手绘路网里高铁是亮红、徒步线是荧光绿，与羊皮纸 + 墨线的整体观感不匹配；
//   现在全部换成棕 / 砖红 / 墨绿的墨色，靠「墨线 + 纸色晕圈」的手绘质感区分层级。
const SKETCH_ROAD_STYLE = {
  // N30 五轮：线宽整体收细（手绘路网只留骨干，不抢纸面）
  // N37：手绘路网整体降饱和（HSL S 由 29~58% 降到 14~43%），颜色更接近「淡墨 + 羊皮纸」，
  //   不再是「彩色塑料线」；暖褐墨线的特征保留（r-b ≥ 30、r-g ≥ 15，n34 R4 的暖褐像素判据仍成立）。
  //   门禁 D1 / n34 R2 锁定 motorway 芯色 #fff3d4 —— 不动。
  motorway:  { color: '#5c4838', color2: '#5c4838', w: 2.3, double: false },   // 门禁 D1 锁定芯色 #fff3d4
  trunk:     { color: '#78604a', w: 1.25 },
  primary:   { color: '#86705c', w: 0.95 },
  secondary: { color: '#9c8768', w: 0.8 },
  tertiary:  { color: '#8a7659', w: 0.62 },
  minor:     { color: '#756045', w: 0.5 },
  // N36：手绘铁路 —— 保留斑马纹，但配色换成羊皮纸 + 墨线的暖褐 / 砖红（不再用品红等与手绘不协调的颜色）；
  //   条纹相位再叠一层手绘抖动 ⇒ 黑白块边界微微起伏，像手画的。
  //   N37：这两条也一起降饱和（墨褐 → 淡墨褐，砖红 → 灰砖红）。
  rail:      { color: '#6a5440', color2: '#cdbb9c', w: 1.9, stripe: true },
  hsr:       { color: '#6e5346', color2: '#d6c4a6', w: 2.3, stripe: true },
  trail:     { color: '#4a6350', color2: '#4a6350', w: 2.0, double: false }
};
// N34：手绘路网的「纸色晕圈」—— 墨线外再描一圈浅纸色，深色山体 / 赭黄平原上都读得出墨线
const SKETCH_ROAD_HALO_PX = 1.6;          // 晕圈宽度（CSS px，随镜头距离收放）
const SKETCH_ROAD_HALO_COLOR = '#f7eed4'; // 晕圈颜色 = 羊皮纸色
// N36：铁路斑马纹的条纹周期（设备像素）—— 经典铁路符号：沿线方向深浅相间的短块
const RAIL_STRIPE_PX = 9;
const roadMatList = [];                  // N30：所有 roadMaterial 实例（切底图模式时统一改色）
const roadGroup = new THREE.Group(); scene.add(roadGroup);
const roadMeshes = [];
// N19：港澳局部详细路网（z14）独立分组：仅在 xianggang/aomen 视图显示，替代全国概览路网（无缩放分级）
const hkmoRoadGroup = new THREE.Group(); scene.add(hkmoRoadGroup);
const hkmoRoadMeshes = [];
const hkmoRoadSamples = {};
let roadsLoading = null;                  // N7：全国公路分片懒加载 Promise
const roadClassOn = {};                   // 图例勾选状态（每帧与缩放分级合成后决定 mesh.visible）
const roadFadeNow = {};                   // 本帧各等级不透明度系数（0..1），路名标注同步用
let roadLodOn = true;                     // 验收/探针可关：关掉后四个等级在任何缩放都画
// N11：铁路独立图层（railGroup / railMeshes），与公路分片、公路开关互不影响；无 LOD 分级（线网稀疏，开着即画）
const railGroup = new THREE.Group(); scene.add(railGroup);
const railMeshes = [];
let railLoading = null;                   // 全国铁路分片懒加载 Promise
const railSamples = {};                   // 验收用：铁路抽样点 [[lon, lat], ...]
let railFadeNow = 0;
// N20：徒步路线图层（麦理浩径等；独立分组，仅拥有路线数据的省份视图显示；无 LOD 分级）
const trailGroup = new THREE.Group(); scene.add(trailGroup);
const trailMeshes = [];                   // [{ id, name, spotId, prov, mesh }]
const trailSamples = {};                  // 验收用：路线抽样点 { trailId: [[lon, lat], ...] }
const trailProvs = new Set(((TRAILS_META && TRAILS_META.trails) || []).map(t => t.prov).filter(Boolean));
// 缩放分级：默认全景（dist≈760）只画高速；推近后依次淡入 国道 → 省道 → 县道，
// 避免全景下 11 万段公路糊成一张网。far = 完全隐藏的镜头距离，near = 完全显示的镜头距离。
const ROAD_LOD = {
  motorway:  null,                        // 高速始终显示
  trunk:     { far: 660, near: 580 },
  primary:   { far: 470, near: 400 },
  secondary: { far: 330, near: 265 }
};
// N30 五轮：手绘视图路网降密 —— 县道 / 支路 / 街巷一律不画，国道 / 省道要推得更近才淡入。
// 只在 state.mapMode === 'sketch' 生效；地图 / 卫星模式的分级与像素完全不变。
const SKETCH_ROAD_HIDE = { secondary: 1, tertiary: 1, minor: 1 };
const SKETCH_ROAD_LOD = {
  trunk:   { far: 520, near: 440 },
  primary: { far: 330, near: 260 }
};
function roadStyleOf(cls) {                // 当前模式下的线型（手绘模式用 SKETCH_ROAD_STYLE 的线宽）
  return (state.mapMode === 'sketch' && SKETCH_ROAD_STYLE[cls]) || ROAD_STYLE[cls] || { w: 1 };
}
function roadLodFade(cls, dist) {
  if (!roadLodOn) return 1;                // 验收 / 探针可关：关掉后各等级在任何缩放都画
  const sk = state.mapMode === 'sketch';
  if (sk && SKETCH_ROAD_HIDE[cls]) return 0;
  const L = (sk && SKETCH_ROAD_LOD[cls]) || ROAD_LOD[cls];
  if (!L) return 1;
  // N8：全国模式各视图默认距离差异大（120-5304），按视图默认距离 / 760 等比缩放 far/near，
  // 保持「默认视角只画高速、推近约 15% 开始淡入该等级」的口径；单省模式 k=1 沿用原阈值。
  const k = (NATIONAL && state.viewDist > 0) ? state.viewDist / 760 : 1;
  return clamp((L.far * k - dist) / ((L.far - L.near) * k), 0, 1);
}
const ROAD_MIN_HALF_PX_FLOOR = 0.9;       // 可见等级半宽下限（设备像素）：低于 ~1 px 的线会被光栅化成一串断点                    // [{ cls, mesh }]
const roadSamples = {};                   // 验收用：各等级抽样点 [[lon, lat], ...]
// uRoadPx：屏幕空间半宽基数（设备像素）；uViewport：绘图缓冲尺寸（设备像素），屏幕空间挤出用。
// 旧做法在地图平面内按世界长度偏移（uRoadW ∝ 相机距离），屏幕线宽会随镜头推近而变细
// （实测 5.2 → 3.2 → 2.9 px）。现改为屏幕空间挤出：线宽 = uW * uRoadPx，与俯仰 / 透视无关，
// 推近只会变宽不会变细；uRoadW / uPxScale 仅保留给探针做新旧对照。
// 2026-12-13f 根因：旧着色器把「投影后的世界法向」又旋转 90°，得到的其实是屏幕切向，
// ribbon 被沿自身方向挤出 ⇒ 四边形零面积，只在弯道留下碎片（用户看到的「分散的点」）。
const ROAD_MIN_HALF_PX = 1.3;        // 半宽基数：motorway(uW=2.6) → 3.38 px 半宽 ≈ 6.8 px 双线（近景）
const ROAD_ZOOM_FAR = CFG.roadZoomFar, ROAD_ZOOM_NEAR = CFG.roadZoomNear;   // 线宽随镜头距离线性收放：全景 0.45 → 近景 1.0（区域配置）
const ROAD_ZOOM_MIN = 0.45;          // 全景再细就会断线；区域里公路平均间距只有约 1.6 px
const roadUni = {
  uRoadW: { value: 1 }, uLift: { value: 0.5 }, uSize: { value: new THREE.Vector2(MW, MH) },
  uRoadPx: { value: ROAD_MIN_HALF_PX }, uPxScale: { value: 1000 },
  uViewport: { value: new THREE.Vector2(1600, 950) },
  // 2026-12-16 需求 3：道路专用遮罩（roadmask.png）。uRoadMaskOn=0 时退回按 uMask 裁剪。
  uRoadMask: { value: null }, uRoadMaskOn: { value: 0 }
};

function roadMaterial(cls) {
  // N46：材质创建时的配色必须跟当前底图模式一致。
  //   旧写法固定取 ROAD_STYLE（地图模式：高速鲜红 #ff4b3e / 国道橙 / 省道黄 / 铁路蓝 / 高铁品红），
  //   手绘配色只在 setBaseMode() 里经 applyRoadPalette() 刷一遍 —— 而公路网是懒加载的
  //   （roads.js 独立分片），首屏那次 setBaseMode() 发生在材质创建之前（roadMatList 还是空的），
  //   于是材质永远保持地图模式配色 ⇒ 手绘首屏高速一直是鲜红色（用户「改了没生效」）。
  //   现在按当前模式取线型：手绘模式取 SKETCH_ROAD_STYLE，其余取 ROAD_STYLE。
  const st = (state.mapMode === 'sketch' && SKETCH_ROAD_STYLE[cls]) || ROAD_STYLE[cls] || { color: '#ffffff', w: 1 };
  const mat = new THREE.ShaderMaterial({
    uniforms: {
      uVex: uni.uVex, uMask: uni.uMask, uMaskPrev: uni.uMaskPrev, uMaskMix: uni.uMaskMix, uMaskOn: uni.uMaskOn,
      uRoadMask: roadUni.uRoadMask, uRoadMaskOn: roadUni.uRoadMaskOn,
      uRoadW: roadUni.uRoadW, uLift: roadUni.uLift, uSize: roadUni.uSize,
      uRoadPx: { value: ROAD_MIN_HALF_PX }, uPxScale: roadUni.uPxScale, uViewport: roadUni.uViewport,
      uColor: { value: new THREE.Color(st.color) }, uColor2: { value: new THREE.Color(st.color2 || st.color) },
      uDouble: { value: 0 }, uW: { value: st.w }, uOpacity: { value: 0.96 }, uFade: { value: 1 },
      // N36：铁路「斑马纹」—— 沿线方向深浅相间（uStripe=0 ⇒ 与旧版像素完全一致；公路恒为 0）
      uStripe: { value: st.stripe ? 1 : 0 }, uStripePx: { value: RAIL_STRIPE_PX },
      // N34：手绘路网的纸色晕圈（uHalo=0 ⇒ 与旧版像素完全一致；地图 / 卫星模式恒为 0）
      uHalo: { value: state.mapMode === 'sketch' ? 1 : 0 }, uHaloPx: { value: 0 },
      uHaloColor: { value: new THREE.Color(SKETCH_ROAD_HALO_COLOR) },
      // N31：手绘墨线抖动（uSketch>0.5 生效；地图 / 卫星模式 uSketch=0 ⇒ 像素零改动）
      uSketch: { value: state.mapMode === 'sketch' ? 1 : 0 }, uWobblePx: { value: 1.15 }, uWobbleLenPx: { value: 78 }
    },
    vertexShader: `
      attribute vec3 aOff;
      uniform float uVex; uniform float uRoadW; uniform float uLift; uniform float uW; uniform vec2 uSize;
      uniform float uRoadPx; uniform float uPxScale; uniform vec2 uViewport;
      uniform float uSketch; uniform float uWobblePx; uniform float uWobbleLenPx;
      uniform float uHalo; uniform float uHaloPx;
      attribute float aDist;                              // N36：沿线累计长度（世界单位）—— 斑马纹相位
      varying vec2 vUv; varying float vEdge; varying float vInkR; varying float vDistPx;
      // N31：手绘墨线值噪声（波长按屏幕像素折算 ⇒ 任何缩放下抖动观感一致）
      float skHash21(vec2 p){ p = fract(p * vec2(127.1, 311.7)); p += dot(p, p + 34.23); return fract(p.x * p.y); }
      float skVNoise(vec2 p){
        vec2 i = floor(p), f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        float a = skHash21(i), b = skHash21(i + vec2(1.0, 0.0));
        float c = skHash21(i + vec2(0.0, 1.0)), d = skHash21(i + vec2(1.0, 1.0));
        return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
      }
      void main(){
        vUv = vec2(position.x / uSize.x + 0.5, 0.5 - position.y / uSize.y);
        vEdge = aOff.z;
        vec3 p = position;
        p.z = p.z * uVex + uLift;
        // 屏幕空间挤出：线宽 = uW * uRoadPx 个设备像素，与俯仰 / 透视无关。
        // aOff.xy 是世界法向（长度 = 斜接系数 1/cos(半转角)）；世界切向 = 法向顺时针转 90°。
        // 先把切向投影到屏幕，再取它的垂线作为屏幕法向 —— 这样挤出方向才垂直于公路。
        float miter = max(length(aOff.xy), 1e-4);
        vec2 nUnit = aOff.xy / miter;
        // N31：手绘墨线抖动 —— 沿路法向低频起伏 + 线宽起伏（幅度按屏幕像素折算）
        float wVar = 1.0;
        float ze0 = max(-(viewMatrix * vec4(p, 1.0)).z, 1.0);
        float px0 = ze0 / (projectionMatrix[1][1] * uViewport.y * 0.5);   // 每个设备像素对应多少世界单位
        // N36：斑马纹相位 = 沿线累计长度（换算成设备像素）：平移时条纹跟着地面走，缩放时随比例变
        vDistPx = aDist / max(px0, 1e-7);
        if (uSketch > 0.5) {
          float wl = max(uWobbleLenPx * px0, 1e-7);
          float amp = uWobblePx * px0;
          vec2 np = p.xy / wl;
          float n1 = skVNoise(np), n2 = skVNoise(np * 2.37 + 19.3);
          p.xy += nUnit * ((n1 - 0.5) * amp);
          wVar = 0.78 + 0.44 * n2;
          // N36：手绘斑马纹 —— 条纹相位叠一层低频起伏，黑白块边界不像机器画得那么直
          vDistPx += (skVNoise(np * 0.53 + 7.7) - 0.5) * 7.0;
        }
        vec3 tW = vec3(nUnit.y, -nUnit.x, 0.0);
        mat4 mvp = projectionMatrix * viewMatrix * modelMatrix;
        vec4 c0 = mvp * vec4(p, 1.0);
        vec4 c1 = mvp * vec4(p + tW, 1.0);                            // 沿切向走 1 个世界单位
        vec2 s0 = c0.xy / max(c0.w, 1e-4) * uViewport * 0.5;           // 像素坐标
        vec2 s1 = c1.xy / max(c1.w, 1e-4) * uViewport * 0.5;
        vec2 d = s1 - s0;
        float len = length(d);
        vec2 dir = len > 1e-3 ? d / len : vec2(1.0, 0.0);             // 屏幕切向
        vec2 nrm = vec2(-dir.y, dir.x);                               // 屏幕法向
        // N34：墨芯半宽 + 纸色晕圈（uHalo=0 ⇒ 全宽 = 墨芯宽 ⇒ 像素与旧版完全一致）
        float inkHalf = abs(aOff.z) * uW * uRoadPx * miter * wVar;     // 墨芯半宽（设备像素）
        float haloPx = uHalo * uHaloPx;                                 // 晕圈宽度（设备像素）
        float fullHalf = inkHalf + haloPx;
        vInkR = inkHalf / max(fullHalf, 1e-4);                          // 墨芯边缘在全宽中的归一位置
        vec2 offPx = nrm * (aOff.z * fullHalf);
        c0.xy += offPx / (uViewport * 0.5) * c0.w;
        // 深度预偏置：ribbon 两个边缘共用中心线深度，俯视时近侧半边会落到地形后面。
        // 按「屏幕半宽对应的地面深度差」把片元往相机方向拉（只动深度，不动屏幕位置）。
        vec3 fwd = -vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]);
        float sinP = clamp(abs(fwd.z), 0.08, 1.0);
        float cotP = sqrt(1.0 - sinP * sinP) / sinP;
        float ze = max(-(viewMatrix * vec4(p, 1.0)).z, 1.0);
        float pxSize = ze / (projectionMatrix[1][1] * uViewport.y * 0.5);
        float pullW = pxSize * cotP * (uW * uRoadPx + haloPx) * 1.3 + 0.0006 * ze;
        c0.z -= pullW * (-projectionMatrix[3][2]) / (ze * ze) * c0.w;
        gl_Position = c0;
      }`,
    fragmentShader: `
      uniform sampler2D uMask; uniform sampler2D uMaskPrev; uniform float uMaskMix; uniform float uMaskOn; uniform vec3 uColor; uniform vec3 uColor2;
      uniform sampler2D uRoadMask; uniform float uRoadMaskOn;
      uniform float uOpacity; uniform float uDouble; uniform float uFade;
      uniform float uHalo; uniform vec3 uHaloColor;
      uniform float uStripe; uniform float uStripePx;     // N36：铁路斑马纹
      varying vec2 vUv; varying float vEdge; varying float vInkR; varying float vDistPx;
      void main(){
        float mMaskP = smoothstep(0.47, 0.53, texture2D(uMaskPrev, vUv).r);
        float mMaskC = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r);
        float mMask = mix(mMaskP, mMaskC, uMaskMix);
        float mRoad = smoothstep(0.47, 0.53, texture2D(uRoadMask, vUv).r);
        float m = mix(mMask, mRoad, uRoadMaskOn) * uMaskOn;
        float e = abs(vEdge);
        // N34：eInk = 以「墨芯半宽」为单位的归一距离 —— 加了晕圈之后墨芯本身的观感不变
        float eInk = e / max(vInkR, 1e-4);
        // 单线：外缘 0.62→1.0 羽化；双线（uDouble=1）：外缘更硬，中间 0.36 以内换成浅色芯。
        // N36：斑马纹 —— 沿线方向深浅相间（uStripe=0 ⇒ stripe 恒为 0，公路像素零改动）
        float stripe = uStripe * step(fract(vDistPx / max(uStripePx, 1.0)), 0.5);
        float core = 1.0 - smoothstep(mix(0.62, 0.82, uDouble), 1.0, eInk);
        float inner = uDouble * (1.0 - smoothstep(0.26, 0.36, eInk));
        float inkA = uOpacity * uFade * core * (1.0 - m);
        // N34：纸色晕圈 —— 墨芯之外的一圈浅纸底（深色山体上把墨线衬出来；uHalo=0 ⇒ 恒为 0）
        float band = step(vInkR, e) * (1.0 - smoothstep(0.88, 1.0, e));
        float haloA = uHalo * uOpacity * uFade * band * 0.62 * (1.0 - m);
        float a = inkA + haloA * (1.0 - inkA);
        if (a < 0.02) discard;
        vec3 inkCol = mix(uColor, uColor2, max(inner, stripe));   // N36：斑马纹 —— 深浅两色沿线交替
        vec3 col = (inkCol * inkA + uHaloColor * haloA * (1.0 - inkA)) / max(a, 1e-4);
        gl_FragColor = vec4(col, a);
      }`,
    transparent: true, depthWrite: false, side: THREE.DoubleSide,   // 屏幕空间挤出后绕序不定，不做背面剔除
    polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4
  });
  mat.userData.cls = cls;
  roadMatList.push(mat);
  return mat;
}
function applyRoadPalette(sketchOn) {
  roadMatList.forEach(m => {
    const cls = m.userData.cls;
    const st = sketchOn ? (SKETCH_ROAD_STYLE[cls] || ROAD_STYLE[cls]) : ROAD_STYLE[cls];
    if (!st) return;
    m.uniforms.uColor.value.set(st.color);
    m.uniforms.uColor2.value.set(st.color2 || st.color);
    if (m.uniforms.uSketch) m.uniforms.uSketch.value = sketchOn ? 1 : 0;   // N31：手绘墨线抖动开关
    // N34：纸色晕圈开关（地图 / 卫星模式 uHalo=0 ⇒ 像素与旧版完全一致）
    if (m.uniforms.uHalo) m.uniforms.uHalo.value = sketchOn ? 1 : 0;
    if (m.uniforms.uHaloColor) m.uniforms.uHaloColor.value.set(SKETCH_ROAD_HALO_COLOR);
  });
}

// N11：把 roads 格式 blob 解码为 { cls: [ [lon,lat,...], ... ] }（公路 / 铁路共用同一编码格式）
function decodeRoadBlob(SRC) {
  const q = SRC.meta.quant || 10000;
  const bin = atob(SRC.data), n = bin.length;
  const buf = new ArrayBuffer(n), u8 = new Uint8Array(buf);
  for (let i = 0; i < n; i++) u8[i] = bin.charCodeAt(i);
  const dv = new DataView(buf);
  const byClass = {};
  let p = 0;
  while (p + 12 <= n) {
    const ci = dv.getUint16(p, true), cnt = dv.getUint16(p + 2, true);
    let qx = dv.getInt32(p + 4, true), qy = dv.getInt32(p + 8, true);
    p += 12;
    const cls = (SRC.meta.classes || [])[ci] || 'secondary';
    const pts = [qx / q, qy / q];
    for (let i = 1; i < cnt && p + 4 <= n; i++) {
      qx += dv.getInt16(p, true); qy += dv.getInt16(p + 2, true); p += 4;
      pts.push(qx / q, qy / q);
    }
    (byClass[cls] || (byClass[cls] = [])).push(pts);
  }
  return byClass;
}

// N11：把同一等级的全部折线建成屏幕空间挤出 ribbon（公路 / 铁路共用；几何数学与 N7–N10 完全一致）
function roadRibbonGeometry(list, samples) {
  const pos = [], off = [], idx = [], dst = [];
  let base = 0;
  list.forEach((pts, li) => {
    const m = pts.length >> 1;
    if (m < 2) return;
    const wx = new Float32Array(m), wy = new Float32Array(m), wz = new Float32Array(m);
    for (let i = 0; i < m; i++) {
      const uv = uvOfLonLat(pts[i * 2], pts[i * 2 + 1]);
      wx[i] = (uv[0] - 0.5) * MW; wy[i] = (0.5 - uv[1]) * MH; wz[i] = elevAtU(uv[0], uv[1]) / 1000;
    }
    if (li % 97 === 0) {               // 抽样：每 97 段取中点，覆盖全图，供验收脚本定位像素
      const k = m >> 1;
      samples.push([pts[k * 2], pts[k * 2 + 1]]);
    }
    // 各段单位方向（退化段沿用前一段），再求每个顶点的斜接法向：
    // 长度 = 1/cos(半转角)，拐角处线宽不被夹细；折返 / 尖角钳到 2.5 以免出刺。
    const sx = new Float32Array(Math.max(m - 1, 1)), sy = new Float32Array(Math.max(m - 1, 1));
    let pdx = 1, pdy = 0;
    for (let i = 0; i < m - 1; i++) {
      const dx = wx[i + 1] - wx[i], dy = wy[i + 1] - wy[i], L = Math.hypot(dx, dy);
      if (L > 1e-9) { pdx = dx / L; pdy = dy / L; }
      sx[i] = pdx; sy[i] = pdy;
    }
    // N36：沿线累计长度（世界单位）—— 斑马纹算相位用
    const ds = new Float32Array(m);
    let acc = 0;
    for (let i = 0; i < m; i++) {
      if (i > 0) acc += Math.hypot(wx[i] - wx[i - 1], wy[i] - wy[i - 1]);
      ds[i] = acc;
    }
    for (let i = 0; i < m; i++) {
      let nx, ny;
      if (i === 0) { nx = -sy[0]; ny = sx[0]; }
      else if (i === m - 1) { nx = -sy[m - 2]; ny = sx[m - 2]; }
      else {
        const n1x = -sy[i - 1], n1y = sx[i - 1], n2x = -sy[i], n2y = sx[i];
        const dot = n1x * n2x + n1y * n2y;
        if (dot < -0.95) { nx = n1x; ny = n1y; }
        else { const k = 1 / (1 + dot); nx = (n1x + n2x) * k; ny = (n1y + n2y) * k; }
        const ml = Math.hypot(nx, ny);
        if (ml > 2.5) { nx *= 2.5 / ml; ny *= 2.5 / ml; }
      }
      pos.push(wx[i], wy[i], wz[i], wx[i], wy[i], wz[i]);
      off.push(nx, ny, -1, nx, ny, 1);
      dst.push(ds[i], ds[i]);          // N36：两侧顶点共用同一条累计长度
    }
    for (let i = 0; i < m - 1; i++) {
      const a = base + i * 2;
      idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
    }
    base += m * 2;
  });
  if (!pos.length) return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('aOff', new THREE.Float32BufferAttribute(off, 3));
  g.setAttribute('aDist', new THREE.Float32BufferAttribute(dst, 1));   // N36：沿线累计长度（斑马纹相位）
  g.setIndex(idx);
  return g;
}

function buildRoads(src) {
  // N10：改为可传入分片源（缺省为 ROADS 高速/国道/省道分片；ROADS_LOW 为县道分片）。
  // 同一等级只建一次网格；已勾选关闭的等级（roadClassOn[cls]===false）保持关闭。
  const SRC = src || ROADS;
  if (!SRC || !SRC.data) return;
  if (!src && roadMeshes.length) return;
  const byClass = decodeRoadBlob(SRC);
  Object.keys(byClass).forEach(cls => {
    if (roadMeshes.some(r => r.cls === cls)) return;    // 该等级已建过：跳过（防重复建网格）
    const g = roadRibbonGeometry(byClass[cls], roadSamples[cls] || (roadSamples[cls] = []));
    if (!g) return;
    const mesh = new THREE.Mesh(g, roadMaterial(cls));
    mesh.frustumCulled = false;
    mesh.renderOrder = -1;               // 先于图钉的光环/光晕绘制
    roadGroup.add(mesh);
    roadMeshes.push({ cls, mesh });
    if (roadClassOn[cls] === undefined) roadClassOn[cls] = true;
  });
  roadGroup.visible = state.roadOn;
}

function buildHkmoRoads(src) {
  // N19：港澳局部详细路网（roads_hkmo.js，window.__ROADS_HKMO）→ 独立 hkmoRoadGroup（不参与全国公路分级/LOD）
  const SRC = src || ROADS_HKMO;
  if (!SRC || !SRC.data) return;
  if (!src && hkmoRoadMeshes.length) return;
  const byClass = decodeRoadBlob(SRC);
  Object.keys(byClass).forEach(cls => {
    if (hkmoRoadMeshes.some(r => r.cls === cls)) return;
    const g = roadRibbonGeometry(byClass[cls], hkmoRoadSamples[cls] || (hkmoRoadSamples[cls] = []));
    if (!g) return;
    const mesh = new THREE.Mesh(g, roadMaterial(cls));
    mesh.frustumCulled = false;
    mesh.renderOrder = -1;
    hkmoRoadGroup.add(mesh);
    hkmoRoadMeshes.push({ cls, mesh });
    if (roadClassOn[cls] === undefined) roadClassOn[cls] = true;
  });
  hkmoRoadGroup.visible = state.roadOn && state.hkmoDetail;
  if (state.hkmoDetail) { buildRoadLegend(); bindRoadClassUI(); }
}

function buildRails(src) {
  // N11：铁路分片（rail.js，window.__RAIL）→ 独立 railGroup / railMeshes（不参与公路分级与公路图例）
  const SRC = src || RAIL;
  if (!SRC || !SRC.data) return;
  if (railMeshes.length) return;
  const byClass = decodeRoadBlob(SRC);
  Object.keys(byClass).forEach(cls => {
    if (railMeshes.some(r => r.cls === cls)) return;
    const g = roadRibbonGeometry(byClass[cls], railSamples[cls] || (railSamples[cls] = []));
    if (!g) return;
    const mesh = new THREE.Mesh(g, roadMaterial(cls));
    mesh.frustumCulled = false;
    mesh.renderOrder = -1;
    railGroup.add(mesh);
    railMeshes.push({ cls, mesh });
  });
  railGroup.visible = state.railOn;
  buildRailLegend();
}

function buildTrails(src) {
  // N20：徒步路线（trails.js，window.__TRAILS）→ 独立 trailGroup（复用公路的屏幕空间 ribbon；不参与公路分级 / 图例）
  const SRC = src || TRAILS;
  if (!SRC || !Array.isArray(SRC.trails)) return;
  if (!src && trailMeshes.length) return;
  SRC.trails.forEach(tr => {
    if (trailMeshes.some(r => r.id === tr.id)) return;
    const list = [], samples = trailSamples[tr.id] || (trailSamples[tr.id] = []);
    (tr.sections || []).forEach(sec => {
      (sec.chains || []).forEach(ch => { if (ch && ch.length >= 4) list.push(ch); });
      // 验收抽样：每段取首条链中点（10 段自东向西分布，供探针核对路线覆盖范围）
      const ch0 = (sec.chains || []).find(c => c && c.length >= 4);
      if (ch0) { const k = (ch0.length >> 2) << 1; samples.push([ch0[k], ch0[k + 1]]); }
    });
    const g = roadRibbonGeometry(list, samples);
    if (!g) return;
    const mesh = new THREE.Mesh(g, roadMaterial('trail'));
    mesh.frustumCulled = false;
    mesh.renderOrder = 0;                // 路线压在公路之上，避免被街道网盖住
    trailGroup.add(mesh);
    trailMeshes.push({ id: tr.id, name: tr.name, spotId: tr.spotId || '', prov: tr.prov || '', mesh });
  });
  trailGroup.visible = state.trailOn;
}
function ensureTrails(cb) {
  // N20：徒步路线分片懒加载：进入拥有路线数据的省份视图（香港）时拉取并建网格
  const finish = () => {
    if (!TRAILS || !Array.isArray(TRAILS.trails)) return;
    if (!trailMeshes.length) buildTrails();
    if (cb) cb();
  };
  if (TRAILS && TRAILS.trails) return finish();
  const url = window.__TRAILS_URL;
  if (!url) return;
  if (trailsLoading) { trailsLoading.then(finish, () => {}); return; }
  trailsLoading = new Promise((res, rej) => {
    const sc = document.createElement('script');
    sc.src = url;
    sc.onload = () => { TRAILS = window.__TRAILS || null; trailsLoading = null; res(TRAILS); };
    sc.onerror = () => { trailsLoading = null; rej(new Error('trails load failed')); };
    document.head.appendChild(sc);
  });
  trailsLoading.then(finish, () => {});
}
function setTrail(on) {
  // N20：徒步路线图层开关（独立于公路网；打开时才懒加载 trails.js）
  state.trailOn = !!on;
  trailGroup.visible = state.trailOn && trailMeshes.length > 0;
  const cb = document.getElementById('lyTrail');
  if (cb) cb.checked = state.trailOn;
  if (state.trailOn) ensureTrails();
}

/* ---------- 地名图层（Canvas 2D 叠加：省 / 市 / 县 / 镇，可选显示到哪一级） ---------- */
const geoCanvas = document.getElementById('geo');
const gctx = geoCanvas ? geoCanvas.getContext('2d') : null;
skPatchTextCtx(gctx);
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
// 2026-12-18 r91c：省 / 市注记是底图骨架，候选位由 5 个扩到 13 个
// （多 4 个斜向 + 2 个远轴向）。r91 新增 142 个图钉后，省名「安徽」「上海」
// 的 5 个候选位全被图钉标签占住 ⇒ 省注记整条消失（实测 lv1 1 → 0）。
const PLACE_OFFS = [[0, 0], [0, -24], [0, 24], [-38, 0], [38, 0],
                    [-28, -20], [28, -20], [-28, 20], [28, 20],
                    [0, -46], [0, 46], [-64, 0], [64, 0]];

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
  // N28：全国总览地名只显示到省级 —— 省名由 drawProvinces() 统一绘制（短名），
  // 这里不再画 places 里的省 / 市全名，避免「黑龙江省 + 黑龙江」叠字和地市名满屏。
  if (NATIONAL && state.overview) return;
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
    if (!el || el.style.display === 'none' || !el._w || !p.screen.vis || !p.lbox) return;
    boxes.push(p.lbox);                                   // 标签实际落位的框（上/下/右/左之一）
  });
  // 2026-12-18 r91c：山名标签（peakname）不再硬占位，改成「软占位」。
  // 省 / 市注记是底图骨架，必须画出来；山名标签是可关的装饰层，撞上就让位（隐藏自己）。
  // 县 / 镇注记仍被山名标签挡住（保持 r90 起的既有设计意图：县/镇只用原位，不漂移）。
  const peakBoxes = [];          // 山名标签框：{ b, el }
  const peakB = [];              // 同上，只取框，判定用
  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = isoHalfWidth(l);
    const b = [l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4];
    if (l.kind === 'peakname') { peakBoxes.push({ b: b, el: l.el }); peakB.push(b); }
    else boxes.push(b);
  });
  for (let i = 0; i < cand.length; i++) {
    const p = cand[i], st = PLACE_STYLE[p.lv];
    if (!p.tw) { gctx.font = skFont(placeFont(st)); p.tw = gctx.measureText(p.name).width; }
    const bx = moving ? p.sx : Math.round(p.sx), by = moving ? p.sy : Math.round(p.sy);
    const hw = p.tw / 2 + st.pad;
    const tries = p.lv <= 2 ? PLACE_OFFS : PLACE_OFFS0;
    const hits = (tx, ty, tTop, tBot, list) => {
      for (let k = 0; k < list.length; k++) {
        const b = list[k];
        if (tx + hw > b[0] && tx - hw < b[2] && tBot > b[1] && tTop < b[3]) return true;
      }
      return false;
    };
    let px = 0, py = 0, ok = false, yielded = false;
    // 第 1 轮：谁都别碰（图钉 / 边界 / 海拔 / 山名一律避开）
    for (let t = 0; t < tries.length && !ok; t++) {
      const tx = bx + tries[t][0], ty = by + tries[t][1];
      const tTop = ty - st.size - 1, tBot = ty + 3;
      if (hits(tx, ty, tTop, tBot, boxes)) continue;
      if (hits(tx, ty, tTop, tBot, peakB)) continue;
      px = tx; py = ty; ok = true;
    }
    // 第 2 轮（只对省 / 市）：允许压住山名标签 —— 山名让位，省/市必须画出来
    if (!ok && p.lv <= 2) {
      for (let t = 0; t < tries.length && !ok; t++) {
        const tx = bx + tries[t][0], ty = by + tries[t][1];
        const tTop = ty - st.size - 1, tBot = ty + 3;
        if (hits(tx, ty, tTop, tBot, boxes)) continue;
        px = tx; py = ty; ok = true; yielded = true;
      }
    }
    if (!ok) continue;
    const x = px, y = py, top = y - st.size - 1, bot = y + 3;
    boxes.push([x - hw, top, x + hw, bot]);
    // 山名让位：与本次落位的省/市注记重叠的山名标签隐藏（tick() 每帧先显示，本函数同帧再隐藏）
    if (yielded) {
      for (const pb of peakBoxes) {
        const b = pb.b;
        if (x + hw > b[0] && x - hw < b[2] && bot > b[1] && top < b[3]) pb.el.style.display = 'none';
      }
    }
    gctx.font = skFont(placeFont(st));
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

/* ---------- 公路名称标注（卫星模式专用：影像上没有路名，导航时看不出这是哪条高速 / 国道） ---------- */
const RL = (ROADLABELS && ROADLABELS.items ? ROADLABELS.items : []).map(it => {
  const uv = uvOfLonLat(it[1], it[2]);
  const w = worldOfUV(uv[0], uv[1]);
  return { cls: (ROADLABELS.meta.classes || [])[it[0]] || 'secondary', lon: it[1], lat: it[2], text: it[3],
           u: uv[0], v: uv[1], x: w.x, y: w.y, z: w.z, tw: 0 };
});
const roadLabelStats = { total: RL.length, cand: 0, drawn: 0, names: [], boxes: [] };
// 路名标注样式：画在底图之上（卫星影像纹理杂、亮度起伏大），所以用「暖白字 + 深色描边」保证可读。
// size 字号（px）；halo 描边色（不透明度越高越能压住亮底图）；ROADLABEL_HALO_W 描边线宽（px）。
// 卫星影像上的可读性只能由像素/计数判据约束，观感需真机确认。
const ROADLABEL_STYLE = {
  motorway: { size: 13.5, weight: 700, color: '#fff6dc', halo: 'rgba(40,8,4,.94)' },
  trunk:    { size: 12.5, weight: 700, color: '#ffeec8', halo: 'rgba(38,18,4,.94)' },
  primary:  { size: 12, weight: 600, color: '#f6f8fc', halo: 'rgba(14,18,26,.92)' },
  secondary:{ size: 11.5, weight: 600, color: '#eaf0f8', halo: 'rgba(14,18,26,.90)' }
};
const ROADLABEL_HALO_W = 3.8;   // 描边线宽：3.2 -> 3.8，亮底图（城区/水面反光）上字形不再被纹理吃掉
const roadLabelFont = st => st.weight + ' ' + st.size + 'px "PingFang SC","Microsoft YaHei","Hiragino Sans GB",system-ui,sans-serif';

// N36：省级地图**完全不显示路名**（N31 时代的「高速」泛称与真实路名一并去掉）——
//      省级尺度上路名太密、辨识度低，反而压住景点与地名；地市视图与全国总览仍显示真实路名。
function roadLabelsHiddenInProvinceView() {
  if (!NATIONAL || !currentView) return false;
  if (state.cityView) return false;
  return currentView.code !== 'all';
}
function drawRoadLabels(w, h) {
  roadLabelStats.cand = 0; roadLabelStats.drawn = 0; roadLabelStats.names = []; roadLabelStats.boxes = [];
  if (!gctx || !RL.length) return;
  // 底图里不再烘焙任何路名（无路无字），两种模式都靠这个文本图层标路名；
  // 公路网图层关掉时一并隐藏
  if (!state.roadOn || !state.roadNameOn) return;
  // N36：省级地图不显示任何路名（「高速」泛称也一并去掉）⇒ 直接不画
  if (roadLabelsHiddenInProvinceView()) return;
  gctx.setTransform(placeDpr, 0, 0, placeDpr, 0, 0);
  gctx.textAlign = 'center';
  gctx.textBaseline = 'alphabetic';
  gctx.lineJoin = 'round';
  const boxes = (placeStats.boxes || []).slice();
  pins.forEach(p => {
    const el = p.label;
    if (!el || el.style.display === 'none' || !el._w || !p.screen.vis || !p.lbox) return;
    boxes.push(p.lbox);                                   // 标签实际落位的框（上/下/右/左之一）
  });
  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = isoHalfWidth(l);
    boxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
  });
  const moving = isCamMoving();
  const cand = [];
  for (let i = 0; i < RL.length; i++) {
    const r = RL[i];
    if ((roadFadeNow[r.cls] === undefined ? 1 : roadFadeNow[r.cls]) < 0.5) continue;   // 该等级此刻不画，路名也不标
    if (state.maskOn && maskAt(r.u, r.v) > 0.5) continue;         // 5 小时范围外不标
    const s = screenOf({ x: r.x, y: r.y, z: r.z * state.vex + 0.2 });
    if (!(s.z < 1 && s.x > -40 && s.x < w + 40 && s.y > 70 && s.y < h + 20)) continue;
    r.sx = s.x; r.sy = s.y;
    cand.push(r);
  }
  roadLabelStats.cand = cand.length;
  for (let i = 0; i < cand.length; i++) {
    const r = cand[i], st = ROADLABEL_STYLE[r.cls] || ROADLABEL_STYLE.secondary;
    const txt = r.text;
    gctx.font = skFont(roadLabelFont(st));
    if (!r.tw || r._twTxt !== txt) { r.tw = gctx.measureText(txt).width; r._twTxt = txt; }
    const hw = r.tw / 2 + 4;
    const x = moving ? r.sx : Math.round(r.sx), y = moving ? r.sy : Math.round(r.sy);
    const top = y - st.size - 1, bot = y + 3;
    let hit = false;
    for (let k = 0; k < boxes.length; k++) {
      const b = boxes[k];
      if (x + hw > b[0] && x - hw < b[2] && bot > b[1] && top < b[3]) { hit = true; break; }
    }
    if (hit) continue;
    boxes.push([x - hw, top, x + hw, bot]);
    if (roadLabelStats.boxes.length < 800) roadLabelStats.boxes.push([x - hw, top, x + hw, bot]);
    gctx.lineWidth = ROADLABEL_HALO_W;
    gctx.strokeStyle = st.halo;
    gctx.strokeText(txt, x, y);
    gctx.fillStyle = st.color;
    gctx.fillText(txt, x, y);
    roadLabelStats.drawn++;
    if (roadLabelStats.names.length < 800) roadLabelStats.names.push([r.cls, r.lon, r.lat, txt, x, y]);
  }
}

/* ---------- N14 铁路名称标注（线路名 + 高铁站名） ----------
   与公路路名并行的一套文本图层：数据来自 railabels.js（首屏分片），
   门控 railOn && railNameOn（跟随铁路图层，全国概览态自动隐藏），
   门控 railFadeNow（铁路未加载/未显示时不标），样式用铁路配色（品红高铁 / 蓝普速）。 */
const RLA = (RAILABELS && RAILABELS.items ? RAILABELS.items : []).map(it => {
  const uv = uvOfLonLat(it[1], it[2]);
  const w = worldOfUV(uv[0], uv[1]);
  return { cls: (RAILABELS.meta.classes || [])[it[0]] || 'hsr_station', lon: it[1], lat: it[2], text: it[3],
           u: uv[0], v: uv[1], x: w.x, y: w.y, z: w.z, tw: 0 };
});
const railLabelStats = { total: RLA.length, cand: 0, drawn: 0, names: [], boxes: [] };
const RAILLABEL_STYLE = {
  hsr_line:    { size: 12.5, weight: 700, color: '#ffe9f7', halo: 'rgba(70,4,48,.96)' },   // 线路名：品红系深描边
  hsr_station: { size: 11.5, weight: 600, color: '#e8f1ff', halo: 'rgba(10,30,70,.94)' }    // 站名：蓝色系描边
};
const railLabelFont = st => st.weight + ' ' + st.size + 'px "PingFang SC","Microsoft YaHei","Hiragino Sans GB",system-ui,sans-serif';

function drawRailLabels(w, h) {
  railLabelStats.cand = 0; railLabelStats.drawn = 0; railLabelStats.names = []; railLabelStats.boxes = [];
  if (!gctx || !RLA.length) return;
  if (!state.railOn || !state.railNameOn || railFadeNow < 0.5) return;
  gctx.setTransform(placeDpr, 0, 0, placeDpr, 0, 0);
  gctx.textAlign = 'center';
  gctx.textBaseline = 'alphabetic';
  gctx.lineJoin = 'round';
  const boxes = (placeStats.boxes || []).slice();
  pins.forEach(p => {
    const el = p.label;
    if (!el || el.style.display === 'none' || !el._w || !p.screen.vis || !p.lbox) return;
    boxes.push(p.lbox);
  });
  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = isoHalfWidth(l);
    boxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
  });
  const moving = isCamMoving();
  const cand = [];
  for (let i = 0; i < RLA.length; i++) {
    const r = RLA[i];
    if (state.maskOn && maskAt(r.u, r.v) > 0.5) continue;
    const s = screenOf({ x: r.x, y: r.y, z: r.z * state.vex + 0.2 });
    if (!(s.z < 1 && s.x > -40 && s.x < w + 40 && s.y > 70 && s.y < h + 20)) continue;
    r.sx = s.x; r.sy = s.y;
    cand.push(r);
  }
  railLabelStats.cand = cand.length;
  for (let i = 0; i < cand.length; i++) {
    const r = cand[i], st = RAILLABEL_STYLE[r.cls] || RAILLABEL_STYLE.hsr_station;
    gctx.font = skFont(railLabelFont(st));
    if (!r.tw) r.tw = gctx.measureText(r.text).width;
    const hw = r.tw / 2 + 4;
    const x = moving ? r.sx : Math.round(r.sx), y = moving ? r.sy : Math.round(r.sy);
    const top = y - st.size - 1, bot = y + 3;
    let hit = false;
    for (let k = 0; k < boxes.length; k++) {
      const b = boxes[k];
      if (x + hw > b[0] && x - hw < b[2] && bot > b[1] && top < b[3]) { hit = true; break; }
    }
    if (hit) continue;
    boxes.push([x - hw, top, x + hw, bot]);
    if (railLabelStats.boxes.length < 800) railLabelStats.boxes.push([x - hw, top, x + hw, bot]);
    gctx.lineWidth = ROADLABEL_HALO_W;
    gctx.strokeStyle = st.halo;
    gctx.strokeText(r.text, x, y);
    gctx.fillStyle = st.color;
    gctx.fillText(r.text, x, y);
    railLabelStats.drawn++;
    if (railLabelStats.names.length < 800) railLabelStats.names.push([r.cls, r.lon, r.lat, r.text, x, y]);
  }
}

/* ---------- 水系标注（湖泊 / 河流名称） ----------
   2026-12-18 需求 2 + 3：
   · 需求 3（标签级别）：湖 / 河名称改成与「河山（山峰）名称」**同一级别**的标签 ——
     即 DOM 标签 .lbl.watername，与 .lbl.peakname 同属标签层、进同一套避让体系；
     不再画在地名共用的文本画布 #geo 上（否则两种标签形制不同、层级也没法统一）。
   · 需求 2（遮罩联动）：5h 遮罩对**全部等级**生效。此前 rank0（长江 / 太湖这类地标）
     被硬编码豁免，圈外的湖河名照样显示；现在锚点在圈外时改用「该水体在圈内的代表点」
     重投影（make_water_region.py 产出，注入 window.__WATERREGION），落在圈内才显示；
     没有代表点的整条隐藏。 */
const WL = (WATERLABELS && WATERLABELS.items ? WATERLABELS.items : []).map(it => {
  // N3：兼容两种条目格式 —— 旧分省 5 元组 [kind, lon, lat, name, rank]（henan / sh），
  // 新全国对象 { kind, lon, lat, name, rank, provs, reps }。
  const a = Array.isArray(it) ? it : [it.kind, it.lon, it.lat, it.name, it.rank];
  const uv = uvOfLonLat(a[1], a[2]);
  const w = worldOfUV(uv[0], uv[1]);
  // 注意：rank=0 是「地标级」（长江 / 太湖），不能用 `a[4] || 2` —— 0 会被当成假值降级成 rank2，
  // 远景（只放 rank0）就一条水系名都画不出来。
  const rk = (a[4] === undefined || a[4] === null) ? 2 : a[4];
  const provs = (!Array.isArray(it) && Array.isArray(it.provs)) ? it.provs.slice() : null;
  const reps = (!Array.isArray(it) && Array.isArray(it.reps)) ? it.reps.slice() : null;
  return { kind: a[0], lon: a[1], lat: a[2], name: a[3], rank: rk,
           provs, reps,
           u: uv[0], v: uv[1], x: w.x, y: w.y, z: w.z,
           el: null, sx: 0, sy: 0, usedRep: false, drawn: false };
});
// 圈内代表点：{items:[[kind, name, lon, lat], …]}（build/make_water_region.py 产出）
const WATER_REP = (function () {
  const m = new Map();
  const items = (window.__WATERREGION && window.__WATERREGION.items) || [];
  items.forEach(it => {
    if (!it) return;
    const a = Array.isArray(it) ? it : [it.kind, it.name, it.lon, it.lat];
    if (a.length < 4) return;
    m.set(a[0] + '|' + a[1], [a[2], a[3]]);
  });
  return m;
})();
const waterLabelStats = { total: WL.length, cand: 0, drawn: 0, names: [], boxes: [], dom: 0, rep: 0 };
// 缩放分级：远景只画 rank0（长江 / 太湖这一级别的），推近后逐级放出 rank1 / rank2
function waterRankLimit(dist) {
  if (dist > 620) return 0;
  if (dist > 260) return 1;
  return 2;
}
// 代表点查询：先按「类型|名称」精确匹配，再退回「名称」匹配
function waterRepOf(x) {
  return WATER_REP.get(x.kind + '|' + x.name) || WATER_REP.get(x.name) || null;
}
// 2026-12-18 需求 1：水系标签（湖 / 河）前加一个**代表水系的水滴图标**。
// 用内联 SVG（不用字体字符）⇒ 各平台字形一致，也不再依赖系统里有没有对应符号字。
const WATER_ICON_SVG = '<svg class="wicon" viewBox="0 0 24 24" width="11" height="11" aria-hidden="true">' +
  '<path d="M12 2.5c4.4 5 7 8.4 7 11.4a7 7 0 0 1-14 0C5 10.9 7.6 7.5 12 2.5z" fill="currentColor"/></svg>';

// 需求 3：建 DOM 标签（与山峰名同一套标签体系）
function buildWaterLabels() {
  WL.forEach(x => {
    const el = document.createElement('div');
    el.className = 'lbl watername ' + (x.kind === 0 ? 'lake' : 'river');
    el.textContent = '';
    el.insertAdjacentHTML('afterbegin', WATER_ICON_SVG);      // 需求 1：水滴图标在名称之前
    el.appendChild(document.createTextNode(x.name));
    el.style.display = 'none';
    el.style.zIndex = '1';                    // 低于图钉标签（LV_Z 100+），高于山峰名
    labelHost.appendChild(el);
    x.el = el;
  });
  waterLabelStats.dom = WL.length;
}
/* 需求 3：水系名改成 DOM 标签后，每帧重新排版：
   ① 候选筛选（缩放限级 + 遮罩全等级生效 + 在屏幕内）
   ② 避让（地名 / 图钉 / 边界·山峰标签）
   ③ placeLabel 定位 DOM 标签 */
function layoutWaterLabels(w, h) {
  waterLabelStats.cand = 0; waterLabelStats.drawn = 0; waterLabelStats.names = []; waterLabelStats.boxes = [];
  waterLabelStats.rep = 0;
  // 先把上一帧上场的标签撤下来（只撤真正显示过的，避免每帧写 465 次 style）
  for (let i = 0; i < WL.length; i++) {
    const x = WL[i];
    if (x.drawn && x.el) hideLabel(x.el);
    x.drawn = false; x.usedRep = false;
  }
  if (!WL.length || !state.waterNameOn) return;
  const boxes = (placeStats.boxes || []).slice();               // 地名优先占位
  const softPins = [];   // 纯等级小徽标（lvlonly，未选中）：地标级水系无空位时可让其让位
  pins.forEach(p => {
    const el = p.label;
    if (!el || el.style.display === 'none' || !el._w || !p.screen.vis || !p.lbox) return;
    boxes.push(p.lbox);
    if (el.classList.contains('lvlonly') && !el.classList.contains('act')) softPins.push({ box: p.lbox, el });
  });
  isoLabels.forEach(l => {
    if (!l.vis) return;
    const hw = isoHalfWidth(l);
    boxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
  });
  // N3 全国水系层：当前视图省份集合（全国视图 / 无 filter.provinces 时为 null = 不过滤省份）
  const vf = NATIONAL && state.viewFilter && Array.isArray(state.viewFilter.provinces) && state.viewFilter.provinces.length
    ? state.viewFilter.provinces : null;
  const WaterGate = CFG.waterGate || [1e9, 3600, 1500];
  const lim = waterRankLimit(state.cur.dist);
  const cand = [];
  for (let i = 0; i < WL.length; i++) {
    const x = WL[i];
    // 缩放限级：全国模式按 CFG.waterGate[rank] 距离门控（0 地标级常显 / 1 省级 / 2 地方级）；
    // 分省模式沿用旧 waterRankLimit 口径（620 / 260）。
    if (NATIONAL) {
      if (state.cur.dist > (WaterGate[x.rank] != null ? WaterGate[x.rank] : 1500)) continue;
      // N3 视图省份过滤：当前视图省份 ∩ 水系 provs 为空 ⇒ 不显示（全国视图 vf=null 不过滤）
      if (vf && x.provs && x.provs.length && !x.provs.some(p => vf.indexOf(p) >= 0)) continue;
    } else if (x.rank > lim) continue;                         // 远景不放次要水系
    let lon = x.lon, lat = x.lat, u = x.u, v = x.v;
    // 需求 2：5 小时遮罩对**全等级**生效（此前 rank0 被硬编码豁免，圈外的湖河名照样显示）。
    // 锚点在圈外 ⇒ 改用「该水体在圈内的代表点」重投影（make_water_region.py 产出）；
    // N3 全国模式：条目自带 reps（跨省大河每省一个代表点），优先挑落在遮罩内的点；
    // 找不到再退回旧 waterRepOf；没有代表点 ⇒ 整条隐藏，不再给地标级开口子。
    if (state.maskOn && maskAt(u, v) > 0.5) {
      let rep = null;
      if (NATIONAL && x.reps && x.reps.length) {
        for (let k = 0; k < x.reps.length; k++) {
          const rk = x.reps[k];
          const rlon = Array.isArray(rk) ? rk[1] : rk.lon;
          const rlat = Array.isArray(rk) ? rk[2] : rk.lat;
          const ruv = uvOfLonLat(rlon, rlat);
          if (maskAt(ruv[0], ruv[1]) <= 0.5) { rep = [rlon, rlat]; break; }
        }
      } else {
        rep = waterRepOf(x);
      }
      if (!rep) continue;
      const ruv = uvOfLonLat(rep[0], rep[1]);
      if (maskAt(ruv[0], ruv[1]) > 0.5) continue;
      lon = rep[0]; lat = rep[1]; u = ruv[0]; v = ruv[1];
      x.usedRep = true; waterLabelStats.rep++;
    }
    const wp = worldOfUV(u, v);
    const s = screenOf({ x: wp.x, y: wp.y, z: wp.z * state.vex + 0.2 });
    if (!(s.z < 1 && s.x > -40 && s.x < w + 40 && s.y > 70 && s.y < h + 20)) continue;
    x.sx = s.x; x.sy = s.y; x._lon = lon; x._lat = lat;
    cand.push(x);
  }
  waterLabelStats.cand = cand.length;
  cand.sort((a, b) => a.rank - b.rank);                         // rank0 先占位
  for (let i = 0; i < cand.length; i++) {
    const x = cand[i], el = x.el;
    if (!el) continue;
    if (el.style.display === 'none') el.style.display = 'block';
    if (el._dirty || el._cls !== el.className) {
      el._cls = el.className; el._dirty = false;
      el._w = el.offsetWidth; el._h = el.offsetHeight;
    }
    const hw = (el._w || 48) / 2 + 3;
    const hh = el._h || 18;
    const px = x.sx, py = x.sy;
    // 2026-12-20 N4 修复：水系标签仍走同一避让体系（与其他标签一律不重叠），但锚点上方
    // 单个位置被挡时，沿相邻方位（更高一行 / 下方 / 左右 / 四角）有限回退。5A 名录补全后
    // 全国图钉变密，单点贪心会把地标水系整片挤掉（曾导致全国总览 10 条 rank0 候选全被挡）。
    const OFFS = [];
    const orows = [0, -(hh + 6), hh + 10, -(2 * hh + 12), 2 * hh + 16,
                   -(3 * hh + 18), 3 * hh + 22];
    const ocols = [0, -(hw + 10), hw + 10, -(2 * hw + 20), 2 * hw + 20,
                   -(3 * hw + 30), 3 * hw + 30];
    for (let oi = 0; oi < orows.length; oi++) {
      for (let oj = 0; oj < ocols.length; oj++) OFFS.push([ocols[oj], orows[oi]]);
    }
    let hit = true, qx = px, qy = py;
    for (let o = 0; o < OFFS.length; o++) {
      const cx = px + OFFS[o][0], cy = py + OFFS[o][1];
      const l = cx - hw, r = cx + hw, top = cy - hh - 2, bot = cy + 4;
      if (o > 0 && (l < -40 || r > w + 40 || top < 60 || bot > h + 20)) continue;
      let h2 = false;
      for (let k = 0; k < boxes.length; k++) {
        const b = boxes[k];
        if (r > b[0] && l < b[2] && bot > b[1] && top < b[3]) { h2 = true; break; }
      }
      if (!h2) { hit = false; qx = cx; qy = cy; break; }
    }
    // 最后一级回退（仅 rank0 地标水系）：邻近网格仍无空位时，允许压掉冲突的纯等级小徽标
    if (hit && x.rank === 0 && softPins.length) {
      const softSet = new Set(softPins.map(s => s.box));
      for (let o = 0; o < OFFS.length && hit; o++) {
        const cx = px + OFFS[o][0], cy = py + OFFS[o][1];
        const l = cx - hw, r = cx + hw, top = cy - hh - 2, bot = cy + 4;
        if (o > 0 && (l < -40 || r > w + 40 || top < 60 || bot > h + 20)) continue;
        let h2 = false;
        for (let k = 0; k < boxes.length; k++) {
          const b = boxes[k];
          if (softSet.has(b)) continue;
          if (r > b[0] && l < b[2] && bot > b[1] && top < b[3]) { h2 = true; break; }
        }
        if (!h2) {
          hit = false; qx = cx; qy = cy;
          for (let k = 0; k < softPins.length; k++) {
            const b = softPins[k].box;
            if (r > b[0] && l < b[2] && bot > b[1] && top < b[3]) hideLabel(softPins[k].el);
          }
        }
      }
    }
    if (hit) { hideLabel(el); continue; }
    const box = [qx - hw, qy - hh - 2, qx + hw, qy + 4];
    boxes.push(box);
    if (waterLabelStats.boxes.length < 800) waterLabelStats.boxes.push(box);
    placeLabel(el, qx, qy);
    x.drawn = true;
    waterLabelStats.drawn++;
    if (waterLabelStats.names.length < 800) waterLabelStats.names.push([x.kind, x._lon, x._lat, x.name, x.rank, Math.round(px), Math.round(py)]);
  }
}

function setWaterName(on) {
  state.waterNameOn = !!on;
  const cb = document.getElementById('lyWaterName');
  if (cb) cb.checked = state.waterNameOn;
}
/* 2026-12-18 需求 2（r91）：山名标签开关（只管山峰名称层，不动海拔标签与景区图钉） */
function setPeakName(on) {
  state.peakNameOn = !!on;
  const cb = document.getElementById('lyPeakName');
  if (cb) cb.checked = state.peakNameOn;
}

function setRoadName(on) {
  state.roadNameOn = !!on;
  const cb = document.getElementById('lyRoadName');
  if (cb) cb.checked = state.roadNameOn;
}

function setRailName(on) {
  state.railNameOn = !!on;
  const cb = document.getElementById('lyRailName');
  if (cb) cb.checked = state.railNameOn;
}

/* ---------- 底图纹理管理 ----------
   两套底图：clean（矢量渲染的无路无字底图，地图模式）/ sat（卫星影像）。
   底图里不含道路与文字，所以开关公路网不再切换底图（旧的 noroads / satnoroads
   是「在栅格上抹掉公路」，会留下模糊抹痕与被抹残的地名，已废弃）。
   同一时刻只保留一张纹理（各 5632×5888，同时驻留显存太重），切换时释放旧纹理。 */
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
  uni.uMapTexel.value.set(1 / Math.max(src.width, 1), 1 / Math.max(src.height, 1));   // N33：底图栅格纹素尺寸（河道单线化按栅格空间量厚度）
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
/* N30：手绘底图合成 —— 以 clean 底图为底（若提供 __ATLAS_SKETCH 则直接用），
   在运行时用 Canvas 染成暖调羊皮纸：降饱和 + 暖色乘色 + 轻微纸纹 + 低频色晕（hand-painted 感）。
   一次生成缓存，切回 sketch 不再重复合成。 */
let sketchTex = null;
function makeSketchTexture(img) {
  const c = document.createElement('canvas');
  c.width = img.width; c.height = img.height;
  const g = c.getContext('2d');
  g.drawImage(img, 0, 0);
  try {
    const id = g.getImageData(0, 0, c.width, c.height);
    const d = id.data, n = d.length / 4;
    const W = c.width;
    // 预热低频噪声表（256 格，双线性插值），避免每个像素重复算三角函数
    const NT = 64, tbl = new Float32Array(NT * NT);
    let seed = 1234567;
    const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
    for (let i = 0; i < tbl.length; i++) tbl[i] = rnd() - 0.5;
    for (let p = 0, i = 0; p < n; p++, i += 4) {
      const x = p % W, y = (p / W) | 0;
      const r = d[i], gr = d[i + 1], b = d[i + 2];
      const lum = 0.299 * r + 0.587 * gr + 0.114 * b;
      // 纸纹：极低频的色晕（双线性查表）+ 轻微纤维颗粒
      const u = (x / W) * NT, v = (y / W) * NT;
      const ix = u | 0, iy = v | 0, fu = u - ix, fv = v - iy;
      const n00 = tbl[(iy & (NT - 1)) * NT + (ix & (NT - 1))];
      const n10 = tbl[(iy & (NT - 1)) * NT + ((ix + 1) & (NT - 1))];
      const n01 = tbl[((iy + 1) & (NT - 1)) * NT + (ix & (NT - 1))];
      const n11 = tbl[((iy + 1) & (NT - 1)) * NT + ((ix + 1) & (NT - 1))];
      const wash = ((n00 + (n10 - n00) * fu) + ((n01 + (n11 - n01) * fu) - (n00 + (n10 - n00) * fu)) * fv) * 0.12;
      const grain = (((x * 7 + y * 13) % 11) - 5) * 0.0035;
      // 降饱和 30% + 暖色乘色（羊皮纸：R 1.22 / G 1.10 / B 0.86）
      const sr = lum + (r - lum) * 0.70, sg = lum + (gr - lum) * 0.70, sb = lum + (b - lum) * 0.70;
      const k = 1.16 + wash + grain;
      d[i]     = Math.max(0, Math.min(255, sr * 1.06 * k));
      d[i + 1] = Math.max(0, Math.min(255, sg * 0.97 * k));
      d[i + 2] = Math.max(0, Math.min(255, sb * 0.78 * k));
    }
    g.putImageData(id, 0, 0);
  } catch (e) { /* 合成失败时退回原图，后面着色器仍会做暖调 */ }
  return c;
}

// 当前应该用哪张底图：底图本身不含任何道路 / 文字，所以与公路网开关无关 —— 开关公路网只控制矢量公路图层：
//   地图 → clean（矢量渲染的无路无字底图）   卫星 → sat（卫星影像）   手绘 → 运行时合成暖调纸感底图
function desiredBaseKind() {
  if (state.mapMode === 'sat' && SAT_URL) return 'sat';
  if (state.mapMode === 'sketch') return 'sketch';
  return CLEAN_URL ? 'clean' : 'map';
}
async function applyBaseTexture(force) {
  const kind = desiredBaseKind();
  if (!force && baseTex.kind === kind) return kind;
  if (baseTex.loading === kind) return kind;
  baseTex.loading = kind;
  const url = { clean: CLEAN_URL, map: ATLAS_URL, sat: SAT_URL, sketch: SKETCH_URL || CLEAN_URL || ATLAS_URL }[kind] || ATLAS_URL;
  const img = await loadImage(url);
  let tex;
  if (kind === 'sketch') {
    if (!sketchTex) sketchTex = makeSketchTexture(img);
    tex = makeBaseTexture(sketchTex);
  } else {
    tex = makeBaseTexture(img);
  }
  if (baseTex.tex) baseTex.tex.dispose();          // 同一时刻只驻留一张底图
  baseTex.tex = tex; baseTex.kind = kind; baseTex.loading = null;
  uni.uMap.value = tex;
  return kind;
}

/* ---------- N17 港澳局部高细节底图 ----------
   全国底图在香港/澳门仅约 25×20 px，推近后发糊。切到对应视图时，在 bbox 范围内
   改用 z14 局部底图（与 atlas_clean 同配色，无路无字），其余视图保持全国底图。 */
const detailTex = {};
// N22：bbox → 全国 UV 矩形 {u0,v0,u1,v1}（墨卡托口径，与 uvOfLonLat 完全一致）
function detailRectOf(d) {
  const bb = d.bbox;
  const u0 = (lonToU(bb[0]) - U0) / (U1 - U0), u1 = (lonToU(bb[2]) - U0) / (U1 - U0);
  const v0 = (latToV(bb[3]) - V0) / (V1 - V0), v1 = (latToV(bb[1]) - V0) / (V1 - V0);
  return { u0, v0, u1, v1 };
}
function applyDetail(code) {
  const d = detailMeta(code);
  if (!d || !Array.isArray(d.bbox) || d.bbox.length !== 4) {
    state.detailCode = '';
    uni.uDetailOn.value = 0;
    uni.uDetailFade.value = 0;
    return;
  }
  // 与 uvOfLonLat 同口径（墨卡托）：u=(lonToU(lon)-U0)/(U1-U0)，v=(latToV(lat)-V0)/(V1-V0)。
  // 注意不要用线性纬度——地形网格 UV 是墨卡托参数，线性算出的 v 会整体偏移到地图北边。
  const rc = detailRectOf(d);
  uni.uDetailRect.value.set(rc.u0, rc.v0, rc.u1, rc.v1);
  uni.uDetailFade.value = d.fade || 0;
  state.detailCode = code;
  if (detailTex[code]) {
    uni.uDetail.value = detailTex[code];
    uni.uDetailOn.value = 1;
    return;
  }
  // PNG 来源：港澳台 = __DETAILS[code].png（首屏内联）；省级视图 = 懒加载分片 __VDETAIL[code].png
  let png = d.png || '';
  if (!png && window.__VDETAIL && window.__VDETAIL[code]) png = window.__VDETAIL[code].png || '';
  if (!png) {
    const url = VDETAIL_URLS && VDETAIL_URLS[code];
    if (!url) { uni.uDetailOn.value = 0; return; }
    state.vdetailLoading = state.vdetailLoading || {};
    if (!state.vdetailLoading[code]) {
      state.vdetailLoading[code] = true;
      const sc = document.createElement('script');
      sc.src = url;
      sc.onload = () => { if (state.detailCode === code) applyDetail(code); };
      sc.onerror = () => { state.vdetailLoading[code] = false; if (state.detailCode === code) uni.uDetailOn.value = 0; };
      document.head.appendChild(sc);
    }
    uni.uDetailOn.value = 0;       // 分片加载中：先关闭 detail，加载完成后自动启用
    return;
  }
  const img = new Image();
  img.onload = () => {
    if (state.detailCode !== code) return;      // 视图已切走，丢弃过期加载
    const tex = new THREE.Texture(img);
    tex.flipY = false;                            // 与 makeBaseTexture 一致：图像顶部(北) → v=0
    tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.magFilter = THREE.LinearFilter;
    tex.generateMipmaps = true;
    tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
    tex.needsUpdate = true;
    detailTex[code] = tex;
    uni.uDetail.value = tex;
    // N33：detail 栅格的 UV 纹素尺寸（省级高清水系底图，河道单线化要用）
    uni.uDetailTexel.value.set(
      Math.max((rc.u1 - rc.u0) / Math.max(img.width, 1), 1e-9),
      Math.max((rc.v1 - rc.v0) / Math.max(img.height, 1), 1e-9));
    uni.uDetailOn.value = 1;
  };
  img.onerror = () => { if (state.detailCode === code) uni.uDetailOn.value = 0; };
  img.src = png.indexOf('data:') === 0 ? png : 'data:image/png;base64,' + png;
}

/* ---------- 图层开关 ---------- */
function setBaseMode(mode) {
  // N30：三种底图模式 —— map（矢量地图）/ sat（卫星，需 SAT_URL）/ sketch（手绘，运行时合成）
  if (mode === 'sat' && !SAT_URL) mode = 'map';
  if (mode === 'sketch' && !(CLEAN_URL || ATLAS_URL)) mode = 'map';
  if (mode !== 'map' && mode !== 'sat' && mode !== 'sketch') mode = 'map';
  state.mapMode = mode;
  uni.uSat.value = mode === 'sat' ? 1 : 0;
  uni.uSketch.value = mode === 'sketch' ? 1 : 0;
  applyRoadPalette(mode === 'sketch');
  applyPinSketchStyle(mode === 'sketch');
  // 图例会按当前模式重画（手绘视图的色标条同步换成奶油墨芯）
  try { if (typeof buildRoadLegend === 'function' && document.getElementById('roadCls')) { buildRoadLegend(); bindRoadClassUI(); } } catch (_) {}
  // 页面整体观感：手绘模式把夜空换成更深的墨青（海面 + 夜空），顶栏与面板自动适配
  document.body.classList.toggle('sketch-mode', mode === 'sketch');
  document.body.classList.toggle('sat-mode', mode === 'sat');
  document.querySelectorAll('#baseSeg button').forEach(b => b.classList.toggle('on', b.dataset.mode === mode));
  applyBaseTexture(false);
}
function setRoad(on) {
  state.roadOn = !!on;
  roadGroup.visible = state.roadOn;
  hkmoRoadGroup.visible = state.roadOn && state.hkmoDetail && hkmoRoadMeshes.length > 0;   // N19：港澳详细路网随公路开关
  const b = document.getElementById('roadBtn');
  if (b) b.classList.toggle('on', state.roadOn);
  // 底图本身不含公路：开关公路网只切矢量图层，不换底图
  // N7 懒加载：全国图的 roads.js 是独立分片，首次需要时再加载并建 ribbon
  if (state.roadOn) ensureRoads();
}
function ensureRoads(cb) {
  const finish = () => {
    if (!ROADS || !ROADS.data) return;
    if (!roadMeshes.length) { buildRoads(); buildRoadLegend(); bindRoadClassUI(); }
    if (cb) cb();
  };
  if (ROADS && ROADS.data) return finish();
  const url = window.__ROADS_URL;
  if (!url) return;
  if (roadsLoading) { roadsLoading.then(finish, () => {}); return; }
  roadsLoading = new Promise((res, rej) => {
    const sc = document.createElement('script');
    sc.src = url;
    sc.onload = () => { ROADS = window.__ROADS || null; roadsLoading = null; res(ROADS); };
    sc.onerror = () => { roadsLoading = null; rej(new Error('roads load failed')); };
    document.head.appendChild(sc);
  });
  roadsLoading.then(finish, () => {});
}
function ensureRoadsLow(cb) {
  // N10：县道分片（roads_low.js）独立懒加载：推到县道 LOD 淡入距离内（或显式调用）才拉取并建网格
  const finish = () => {
    if (!ROADS_LOW || !ROADS_LOW.data) return;
    buildRoads(ROADS_LOW);
    if (cb) cb();
  };
  if (ROADS_LOW && ROADS_LOW.data) return finish();
  const url = window.__ROADS_LOW_URL;
  if (!url) return;
  if (roadsLowLoading) { roadsLowLoading.then(finish, () => {}); return; }
  roadsLowLoading = new Promise((res, rej) => {
    const sc = document.createElement('script');
    sc.src = url;
    sc.onload = () => { ROADS_LOW = window.__ROADS_LOW || null; roadsLowLoading = null; res(ROADS_LOW); };
    sc.onerror = () => { roadsLowLoading = null; rej(new Error('roads_low load failed')); };
    document.head.appendChild(sc);
  });
  roadsLowLoading.then(finish, () => {});
}
function ensureHkmoRoads(cb) {
  // N19：港澳详细路网分片懒加载：进入 xianggang/aomen 视图时拉取并建网格（加载完成前保留全国概览路网作回退）
  const finish = () => {
    if (!ROADS_HKMO || !ROADS_HKMO.data) return;
    if (!hkmoRoadMeshes.length) buildHkmoRoads();
    if (cb) cb();
  };
  if (ROADS_HKMO && ROADS_HKMO.data) return finish();
  const url = window.__ROADS_HKMO_URL;
  if (!url) return;
  if (roadsHkmoLoading) { roadsHkmoLoading.then(finish, () => {}); return; }
  roadsHkmoLoading = new Promise((res, rej) => {
    const sc = document.createElement('script');
    sc.src = url;
    sc.onload = () => { ROADS_HKMO = window.__ROADS_HKMO || null; roadsHkmoLoading = null; res(ROADS_HKMO); };
    sc.onerror = () => { roadsHkmoLoading = null; rej(new Error('roads_hkmo load failed')); };
    document.head.appendChild(sc);
  });
  roadsHkmoLoading.then(finish, () => {});
}
function setRail(on) {
  // N11：铁路图层开关（独立于公路网；打开时才懒加载 rail.js）
  state.railOn = !!on;
  railGroup.visible = state.railOn;
  const cb = document.getElementById('lyRail');
  if (cb) cb.checked = state.railOn;
  // N36：顶栏「铁路网」按钮同步亮灭（与图例里的总开关是同一条路径）
  const rb = document.getElementById('railBtn');
  if (rb) rb.classList.toggle('on', state.railOn);
  if (state.railOn) ensureRail();
}
function ensureRail(cb) {
  // N11：全国铁路分片（rail.js，window.__RAIL）懒加载：进入区域视图（铁路默认打开）或显式调用时拉取
  const finish = () => {
    if (!RAIL || !RAIL.data) return;
    buildRails();
    if (cb) cb();
  };
  if (RAIL && RAIL.data) return finish();
  const url = window.__RAIL_URL;
  if (!url) return;
  if (railLoading) { railLoading.then(finish, () => {}); return; }
  railLoading = new Promise((res, rej) => {
    const sc = document.createElement('script');
    sc.src = url;
    sc.onload = () => { RAIL = window.__RAIL || null; railLoading = null; res(RAIL); };
    sc.onerror = () => { railLoading = null; rej(new Error('rail load failed')); };
    document.head.appendChild(sc);
  });
  railLoading.then(finish, () => {});
}
function bindRoadClassUI() {
  document.querySelectorAll('#roadCls input').forEach(cb => {
    if (cb._bound) return;
    cb._bound = true;
    cb.addEventListener('change', () => setRoadClass(cb.dataset.cls, cb.checked));
  });
}
function setRoadClass(cls, on) {
  roadClassOn[cls] = !!on;                // 实际可见性由 tick 按「勾选 × 缩放分级」每帧合成
  roadMeshes.forEach(r => { if (r.cls === cls) r.mesh.visible = !!on; });
  hkmoRoadMeshes.forEach(r => { if (r.cls === cls) r.mesh.visible = !!on; });
  const cb = document.querySelector('#roadCls input[data-cls="' + cls + '"]');
  if (cb) cb.checked = !!on;
}
function setPlaceLv(lv) {
  lv = clamp(lv | 0, 0, 4);
  // N28：全国地图不显示地、市名称，区域名称最高到省级（总览时 市/县/镇 点击收回到 省）
  if (NATIONAL && state.overview) lv = Math.min(lv, 1);
  state.placeLv = lv;
  document.querySelectorAll('#placeSeg button').forEach(b => b.classList.toggle('on', +b.dataset.lv === state.placeLv));
}
function setBase(on) {
  state.baseOn = !!on;
  uni.uBase.value = state.baseOn ? 1 : 0;
  const cb = document.getElementById('lyBase');
  if (cb) cb.checked = state.baseOn;
}
// N36：图例色条 —— 双线走「边线 + 浅芯」渐变；斑马纹（铁路）走深浅交替的重复渐变
function styleBarCss(st) {
  if (!st) return 'height:4px;background:#fff';
  if (st.stripe) return 'height:7px;background:repeating-linear-gradient(90deg,' + st.color + ' 0 4px,' + st.color2 + ' 4px 8px)';
  return st.double
    ? 'height:7px;background:linear-gradient(to bottom,transparent 0,' + st.color + ' 9%,' + st.color + ' 32%,' +
      st.color2 + ' 32%,' + st.color2 + ' 68%,' + st.color + ' 68%,' + st.color + ' 91%,transparent 100%)'
    : 'height:4px;background:' + st.color;
}
function buildRoadLegend() {
  const host = document.getElementById('roadCls');
  if (!host) return;
  // N19：港澳视图用详细路网元数据（__ROADS_HKMO_META）出图例，其他视图沿用全国合并元数据
  const hkmo = !!(state.hkmoDetail && ROADS_HKMO_META);
  const rm = hkmo ? ROADS_HKMO_META : (ROADS_META || (ROADS && ROADS.meta));   // N10：全国图用拆片前的合并元数据（含县道计数）
  if (!rm) return;
  const labels = rm.labels || {}, counts = rm.counts || {};
  // N30 五轮：手绘模式不画县道 / 支路 / 街巷，图例同步隐藏这些行
  const skHide = state.mapMode === 'sketch' ? SKETCH_ROAD_HIDE : null;
  host.innerHTML = (rm.classes || []).slice().reverse().filter(cls => !(skHide && skHide[cls])).map(cls => {
    const baseSt = ROAD_STYLE[cls] || { color: '#fff' };
    const st = (state.mapMode === 'sketch' && SKETCH_ROAD_STYLE[cls]) ? Object.assign({}, baseSt, SKETCH_ROAD_STYLE[cls]) : baseSt;
    const bar = styleBarCss(st);
    return '<label class="ly-row"><input type="checkbox" data-cls="' + cls + '"' +
           (roadClassOn[cls] === false ? '' : ' checked') + '>' +
           '<i class="lg-bar" style="' + bar + '"></i>' +
           '<span>' + (labels[cls] || cls) + '</span><span class="ly-n">' + (counts[cls] || 0) + ' 段</span></label>';
  }).join('');
  host.insertAdjacentHTML('beforeend',
    '<div style="font-size:11px;opacity:.72;margin-top:5px;line-height:1.35">' +
    (state.mapMode === 'sketch'
      ? '手绘视图只画高速 / 国道 / 省道（县道与支路不画），推近后依次淡入'
      : (hkmo ? '港澳局部路网（z14 详细街道；本视图隐藏全国概览路网，放大可看支路 / 街巷）'
              : '默认只画高速；放大后依次显示国道 / 省道 / 县道')) + '</div>');
}
function buildRailLegend() {
  // N11/N13：铁路图例（独立于公路图例；元数据来自壳内 __RAIL_META，rail.js 未加载时也能显示段数）
  // N13：数据层拆成 rail(普速)/hsr(高铁) 两类；保留单一 lyRail 总开关（兼容 N11 探针），
  //      下方用无色标 checkbox 的色标行分别展示高铁/普速段数。
  const host = document.getElementById('railCls');
  if (!host) return;
  const rm = RAIL_META || (RAIL && RAIL.meta);
  if (!rm) { host.innerHTML = ''; return; }
  const classes = rm.classes || ['rail'];
  const hasHsr = classes.indexOf('hsr') >= 0;
  const total = rm.segments || Object.values(rm.counts || {}).reduce((a, b) => a + b, 0);
  const barOf = (cls) => {
    const baseSt = ROAD_STYLE[cls] || ROAD_STYLE.rail;
    const st = (state.mapMode === 'sketch' && SKETCH_ROAD_STYLE[cls]) ? Object.assign({}, baseSt, SKETCH_ROAD_STYLE[cls]) : baseSt;
    return styleBarCss(st);
  };
  let html = '<label class="ly-row"><input type="checkbox" id="lyRail"' + (state.railOn ? ' checked' : '') + '>' +
    '<i class="lg-bar" style="' + barOf('rail') + '"></i>' +
    '<span>铁路</span><span class="ly-n">' + total + ' 段</span></label>';
  if (hasHsr) {
    html += '<div class="ly-row" style="padding-left:20px"><i class="lg-bar" style="' + barOf('hsr') + '"></i>' +
      '<span>' + ((rm.labels && rm.labels.hsr) || '高速铁路') + '</span><span class="ly-n">' +
      ((rm.counts && rm.counts.hsr) || 0) + ' 段</span></div>' +
      '<div class="ly-row" style="padding-left:20px"><i class="lg-bar" style="' + barOf('rail') + '"></i>' +
      '<span>' + ((rm.labels && rm.labels.rail) || '普速铁路') + '</span><span class="ly-n">' +
      ((rm.counts && rm.counts.rail) || 0) + ' 段</span></div>';
  }
  html += '<div style="font-size:11px;opacity:.72;margin-top:5px;line-height:1.35">' +
    (hasHsr
      ? '全国铁路网（斑马纹符号：品红高铁 / 蓝色普速，OpenStreetMap 矢量瓦片 + 中国高铁网络，区域视图默认显示）'
      : '全国铁路网（斑马纹符号，OpenStreetMap 矢量瓦片，区域视图默认显示）') + '</div>';
  host.innerHTML = html;
  const cb = document.getElementById('lyRail');
  if (cb) cb.addEventListener('change', () => setRail(cb.checked));
}

/* ---------- 标签图标（2026-12-18 需求 2） ----------
   山标签图标由原来的 ⛰ 字符改成**圆角三角形**的山形：三角用「同色描边 + round linejoin」
   把三个角磨圆，再叠一条白色雪线 ⇒ 一眼看出是山，也不依赖各平台的 ⛰ 字形。 */
const MOUNTAIN_ICON_SVG = '<svg class="micon" viewBox="0 0 24 24" width="13" height="13" aria-hidden="true">' +
  '<path d="M12 3.6 20.8 19.6H3.2Z" fill="#7cc35a" stroke="#7cc35a" stroke-width="3.4" stroke-linejoin="round"/>' +
  '<path d="M12 5.1 15.2 10l-1.6 2.1-1.6-1.9-1.6 1.9L8.8 10Z" fill="#fff" opacity=".92"/></svg>';
// 海拔标签：同款圆角三角形（纯色，不带雪线），与山名图标同一套视觉语言
const ELEV_ICON_SVG = '<svg class="micon" viewBox="0 0 24 24" width="9" height="9" aria-hidden="true">' +
  '<path d="M12 4.4 20 19.6H4Z" fill="currentColor" stroke="currentColor" stroke-width="3.2" stroke-linejoin="round"/></svg>';

/* 标签：边界说明 + 主要山峰海拔 */
function addIsoLabel(kind, text, u, v, icon, opts) {
  const o = opts || {};
  const el = document.createElement('div');
  el.className = kind === 'peak' ? 'lbl peak' : (kind === 'peakname' ? 'lbl peakname' : 'lbl edge');
  if (o.cls) el.classList.add(o.cls);
  if (o.title) el.title = o.title;
  if (icon) {
    el.insertAdjacentHTML('afterbegin', icon);
    el.appendChild(document.createTextNode(text));
  } else {
    el.textContent = text;
  }
  labelHost.appendChild(el);
  const w = worldOfUV(u, v);
  isoLabels.push({ el, world: w, kind,
    range: o.range || null, uv: o.uv || [u, v], prov: o.prov || '', peakname: !!o.peakname });
  if (kind === 'peakname') {
    // 2026-12-18 r92 需求 2：山系标签可悬停（CSS .lbl:hover{z-index:999!important} 把它提到标签层最前）。
    // 但装饰标签在画布之上，会把 pointerdown 吞掉 ⇒ 这里手动转发给画布，
    // 保留「左键平移 / 右键拖动转水平角 / 滚轮缩放」，且不置 dragStartLabel（不误判成点中景点）。
    el.style.zIndex = o.cls === 'range' ? 7 : 6;  // 基础层级：山系(7) / 山名(6) 高于水系名(1) / 边缘名(4)，低于图钉标签(100+)
    el.addEventListener('pointerdown', e => {
      if (e.button === 1) return;         // 中键不参与地图交互
      e.preventDefault();
      dragStartOnLabel = true;            // N27：点中山名 / 山系标签 ⇒ 不触发地市跳转
      onCanvasPointerDown(e);             // 转发给画布（函数声明，已提升）
    });
    el.addEventListener('contextmenu', e => e.preventDefault());
  }
}
/* 山区景区：标签显示「景区名」而不是海拔。
   2026-12-18 需求 3（r91）：判据从「名字**含**山/岭/峰 且当地海拔 ≥150 m，或 tag 命中
   名山 / 森林公园 / 丹霞 / 山岳 / 地质公园」改成「**最终显示名以山/峰/岭/岗/崖/尖/嶂/崮/岫结尾**」。
   旧判据把「径山寺」「莫干山北野萤火虫」「寒山湖」这类只是名字里带「山」的非山景点
   也当成山区景区，挂上山形图标 + 山名标签。
   现在只认**真正显示出去的那个名字**的结尾
   （shortName = cleanName，已剥掉「风景区 / 景区 / 国家森林公园」等通用后缀）。 */
const MOUNTAIN_SUFFIX = /[山峰岭岗崖尖嶂崮岫]$/;
function elevOfSpot(s) { const [u, v] = uvOfSpot(s); return elevAtU(u, v); }
function isMountainSpot(s) { return MOUNTAIN_SUFFIX.test(shortName(s)); }
/* 景区名精简（2026-12-16 需求 4，补丁 c 修订）：去掉行政区前缀与通用后缀，**只用于显示**；
   搜索与携程 query 仍用原始 s.name。
   · 带行政后缀的完整行政名（*省 / *市 / *区 / *县）无条件剥离；
   · 裸城市名 / 省份简称（上海 / 苏州 / 浙江 …）只有在剥离后**还剩实义内容**时才剥，
     判据：剥完再去掉通用后缀仍 ≥2 字，且剩余部分不是「乐园 / 公园 / 博物馆」这类纯通用设施词
     ⇒ 「上海迪士尼乐园」→「迪士尼乐园」，但「上海博物馆」「黄山风景区」保留城市名；
   · 通用后缀锚定结尾，可叠加剥多轮，剥完不足 2 个字就回退原名。 */
const PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
                   '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省'];
/* 2026-12-18 r93 需求 1：末尾「保护区」**不剥**。
   旧规则把「保护区」也算通用后缀，于是「XX国家级自然保护区」被剥成「XX国家级自然」（截坏名），
   「保护区」是法定地名用词，剥掉就认不出是哪座保护区 ⇒ 保留。
   其余后缀（景区 / 风景区 / 风景名胜区 / 森林公园 / 地质公园 …）照旧剥，不受本条影响。 */
const NAME_SUFFIX = /(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|自然风景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村)$/;
const GENERIC_ONLY = /^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|旅游景区|风景旅游区|风景名胜区|旅游度假区|生态旅游区|文化产业园|海洋公园|动物园|植物园|游乐园|影视城|步行街|历史文化街区|遗址公园|森林公园|湿地公园|地质公园|矿山公园|水利风景区|考古遗址公园|国家森林公园|国家湿地公园|国家地质公园|国家矿山公园|国家水利风景区|国家考古遗址公园|国家生态旅游示范区|观光厅|展示馆|陈列馆|规划馆|科技馆|美术馆|纪念馆|博物馆|图书馆|体育馆|体育场|滑雪场|高尔夫球场|度假酒店|温泉|水世界|古城|古镇|古城墙|城墙|老街|街区|新区|开发区|高新区|保税区|自贸区|大学|学院|医院|车站|码头|机场|港口)$/;
const NAME_FIX = Object.assign({}, CFG.nameFix);   // 区域兜底名（regions/<code>/region.json → nameFix）
function cleanName(s) {
  const raw = (s && s.name) || '';
  let n = raw.replace(/[（(].*?[)）]/g, '').trim();
  if (!n) return raw;
  const fullAdmin = [];
  if (s && s.area && /[省市区县]$/.test(s.area)) fullAdmin.push(s.area);
  PROVINCES.forEach(p => fullAdmin.push(p));
  fullAdmin.sort((a, b) => b.length - a.length);
  const bare = [];
  if (s && s.city) bare.push(s.city);
  if (s && s.area) bare.push(s.area.replace(/[省市区县]$/, ''));
  PROVINCES.forEach(p => bare.push(p.replace(/[省市区县]$/, '')));
  const bareCity = bare.filter(a => a && a.length >= 2).sort((a, b) => b.length - a.length);
  const canStrip = rem => {
    const r = rem.trim();
    if (!r || GENERIC_ONLY.test(r)) return false;
    return r.replace(NAME_SUFFIX, '').trim().length >= 2;
  };
  let g = 0;
  while (g++ < 6) {
    let hit = false;
    // 2026-12-19 河南版：精确行政前缀剥离也要过 canStrip 护栏，避免「滑县森林公园」被剥成纯通用名「森林公园」
    for (const a of fullAdmin) if (n.length > a.length && n.startsWith(a) && canStrip(n.slice(a.length))) { n = n.slice(a.length); hit = true; break; }
    if (!hit) break;
  }
  /* 2026-12-16 需求 1：通用行政区前缀剥离。
     旧规则只认「精确行政名 + 裸城市名」，于是「嘉兴市乌镇古镇」剥掉城市名后剩下「市乌镇古镇」，
     「宁海县宁海湾横山岛」这种没进名单的 *县 / *区 原样留着。
     这里补：① /^[\u4e00-\u9fa5]{2,4}(省|市|区|县)/ 循环剥离；② 剥完再清掉残留的单个行政字。
     护栏沿用 canStrip：剥完为空 / 只剩通用设施词 / 去掉通用后缀不足 2 字 ⇒ 不剥。 */
  const ADMIN_RE = /^[\u4e00-\u9fa5]{2,4}(省|市|区|县)/;
  const stripAdmin = () => {
    let hitAny = false, k = 0;
    while (k++ < 6) {
      const mm = n.match(ADMIN_RE);
      if (!mm || !canStrip(n.slice(mm[0].length))) break;
      n = n.slice(mm[0].length); hitAny = true;
    }
    k = 0;
    while (k++ < 4) {
      const mm = n.match(/^[省市区县]/);
      if (!mm || !canStrip(n.slice(1))) break;
      n = n.slice(1); hitAny = true;
    }
    return hitAny;
  };
  stripAdmin();
  g = 0;
  while (g++ < 6) {
    let hit = false;
    for (const a of bareCity) {
      if (n.length > a.length && n.startsWith(a) && canStrip(n.slice(a.length))) { n = n.slice(a.length); hit = true; break; }
    }
    if (!hit) break;
  }
  stripAdmin();                               // 裸城市名剥完可能又露出「市…」，再走一遍
  g = 0;
  while (g++ < 4) {
    const t = n.replace(NAME_SUFFIX, '').trim();
    if (t === n || t.length < 2) break;
    n = t;
  }
  n = n.trim();
  // 2026-12-16 需求 1：个别地名的行政前缀与专名连写（「宁海湾」= 宁海 + 湾），
  // 通用剥离规则停在「宁海湾横山岛」；这里按用户口径做**单条**特例，不改通用规则
  // （通用规则若再剥一层行政区名，会把「宁海胡陈东山桃园」误伤成「海胡陈东山桃园」）。
  if (NAME_FIX[n]) n = NAME_FIX[n];
  return n.length >= 2 ? n : raw;
}
const shortName = s => cleanName(s);
function buildPeakLabels() {
  // 0) 山系标签（regions/<code>/assets/ranges.json，可选）：独立山系
  //    复用 peakname 渲染链路（#lyPeakName 开关 / 悬停置顶 / dedupeLabels / 缩放门控），加 .range 样式
  let rangeCount = 0;
  RANGES.forEach(r => {
    if (typeof r.lon !== 'number' || typeof r.lat !== 'number') return;
    const [ru, rv] = uvOfLonLat(r.lon, r.lat);
    // N2 全国模式：构建期全量建立，可见性（遮罩 / 视图省份 / 缩放门控 / 碰撞避让）由 tick() 每帧动态判定；
    // 分省模式沿用旧口径：圈外直接不建。
    if (!NATIONAL && maskAt(ru, rv) > 0.5) return;
    const tip = [r.alias, r.peak ? ('主峰 ' + r.peak + (r.elev ? ' · ' + r.elev + ' m' : '')) : '', r.desc]
      .filter(Boolean).join(' · ');
    addIsoLabel('peakname', r.name, ru, rv, MOUNTAIN_ICON_SVG, { cls: 'range', title: tip,
      uv: [ru, rv], range: { provs: Array.isArray(r.provs) ? r.provs : [], rank: r.rank || 2 } });
    rangeCount++;
  });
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
      addIsoLabel('peakname', shortName(s), best.u, best.v, MOUNTAIN_ICON_SVG,
        { uv: [best.u, best.v], prov: s.prov || '', peakname: true });
    } else {
      // 景区附近没有 ≥700 m 的独立山峰（如金山、茅山）：直接标在景区坐标上
      const [u, v] = uvOfSpot(s);
      if (NATIONAL || maskAt(u, v) <= 0.5) addIsoLabel('peakname', shortName(s), u, v, MOUNTAIN_ICON_SVG,
        { uv: [u, v], prov: s.prov || '', peakname: true });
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
    addIsoLabel('peak', Math.round(p.h) + ' m', p.u, p.v, ELEV_ICON_SVG);
  });
  peakLabelStats.mountains = mSpots.length;
  peakLabelStats.named = isoLabels.filter(l => l.kind === 'peakname').length;
  peakLabelStats.alt = isoLabels.filter(l => l.kind === 'peak').length;
  peakLabelStats.ranges = rangeCount;
}
const peakLabelStats = { mountains: 0, named: 0, alt: 0, ranges: 0 };

/* ---------- r92 需求2 补丁：山名标签「几何悬停」兜底 ----------
   山名标签已 pointer-events:auto，但被别的标签（图钉标签 / 图钉精灵）压住时，
   鼠标命中的是压在上面的那个元素 ⇒ CSS :hover 不触发 ⇒ 「悬停置顶」根本用不上。
   document.elementsFromPoint 会返回该点下的**全部**元素（含被压住的），
   所以按几何判定「指针停在哪个山名标签上」，给它加 .pkhover（CSS 提到 999）。
   只做视觉提层，不抢点击 —— 点图钉仍然是点图钉。 */
function initPeakHoverFallback() {
  let raf = 0, px = 0, py = 0;
  const apply = () => {
    raf = 0;
    // 指针落在界面面板（侧栏 / 图例 / 详情 / 导览条 / 顶栏）上时不提层 ——
    // 那里本来就被面板盖住看不到地图标签，提了也没意义。
    const top = document.elementFromPoint(px, py);
    if (top && top.closest && top.closest('#sidebar,#legend,#detail,#tourbar,#topbar')) {
      document.querySelectorAll('#labels .lbl.peakname.pkhover').forEach(el => el.classList.remove('pkhover'));
      return;
    }
    let hit = null;
    const stack = document.elementsFromPoint(px, py) || [];
    for (const e of stack) {
      if (e && e.classList && e.classList.contains('peakname') &&
          e.style.display !== 'none' && e.offsetWidth > 0) { hit = e; break; }
    }
    document.querySelectorAll('#labels .lbl.peakname.pkhover').forEach(el => {
      if (el !== hit) el.classList.remove('pkhover');
    });
    if (hit) hit.classList.add('pkhover');
  };
  document.addEventListener('mousemove', e => {
    px = e.clientX; py = e.clientY;
    if (!raf) raf = requestAnimationFrame(apply);
  }, { passive: true });
  document.addEventListener('mouseleave', () => {
    document.querySelectorAll('#labels .lbl.peakname.pkhover').forEach(el => el.classList.remove('pkhover'));
  }, { passive: true });
}
initPeakHoverFallback();

/* ---------- 图钉 ---------- */
const pinGroup = new THREE.Group(); scene.add(pinGroup);
const pins = [];
// 2026-12-21 性能：全国全景隐藏图钉组（一次性，移出 scene 以跳过 ~5 万子对象矩阵更新）；
// 其它视图按 active 缓存排序结果（等级/层级/车程为静态字段，active 变化只需把当前站挪到最前）。
let overviewPinsHidden = false;
let pinsBaseOrder = null, pinsOrderCache = { active: undefined, list: null };
function orderedPins(lvRank, tierRank) {
  if (!pinsBaseOrder) {
    pinsBaseOrder = pins.slice().sort((a, b) =>
      lvRank(a.spot) - lvRank(b.spot) ||
      tierRank(a.spot.tier) - tierRank(b.spot.tier) ||
      a.spot.driveMin - b.spot.driveMin);
  }
  if (!pinsOrderCache.list || pinsOrderCache.active !== state.active) {
    let act = null;
    if (state.active) {
      for (let i = 0; i < pinsBaseOrder.length; i++) {
        if (pinsBaseOrder[i].spot.id === state.active) { act = pinsBaseOrder[i]; break; }
      }
    }
    if (act) {
      const list = pinsBaseOrder.slice();
      const idx = list.indexOf(act);
      if (idx > 0) { list.splice(idx, 1); list.unshift(act); }
      pinsOrderCache = { active: state.active, list };
    } else pinsOrderCache = { active: state.active, list: pinsBaseOrder };
  }
  return pinsOrderCache.list;
}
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
  SPOTS.forEach(s => { const k = lvKey(s); cnt[k] = (cnt[k] || 0) + 1; });
  let html = '';
  ['5A', '4A', '3A', '2A', '1A'].forEach(k => {
    if (!cnt[k]) return;
    html += `<div class="lg-row lvrow" data-lv="${k}" title="勾选框：该等级显示 / 隐藏；点文字：只看 / 取消 ${k} 级景区"><input type="checkbox" class="lvchk" data-lv="${k}" checked><i class="lv lv${k.charAt(0)}">${k}</i>${k} 级景区 · ${cnt[k]} 处${k === '5A' ? ' · 双环' : ''}</div>`;
  });
  html += `<div class="lg-row lvrow" data-lv="无" title="勾选框：未评级景点显示 / 隐藏；点文字：只看 / 取消未评级景点"><input type="checkbox" class="lvchk" data-lv="无" checked><span class="lg-bar" style="background:transparent;border:1px solid rgba(255,255,255,.35)"></span>未评级 · ${cnt['无'] || 0} 处</div>`;
  host.innerHTML = html;
  host.querySelectorAll('.lvrow').forEach(r => {
    r.addEventListener('click', e => {
      if (e.target.closest('input,label')) return;      // 勾选框自己处理，不触发「只看这一档」
      toggleLv(r.dataset.lv);
    });
  });
  // 2026-12-18 需求 1（r91）：景区等级勾选框 —— 只有勾选的等级才显示（地图图钉 + 侧栏列表）
  host.querySelectorAll('.lvchk').forEach(cb => {
    cb.addEventListener('click', e => e.stopPropagation());
    cb.addEventListener('change', () => setLvChecked(cb.dataset.lv, cb.checked));
  });
  syncLvChips();
}
/* 只勾选的等级才显示：改 lvFilter ⇒ 图钉 / 侧栏列表 / 导览顺序一起跟上
   （缩放闸门 LV_GATE / NAME_GATE 不动 —— 勾选与「推近才显名」是两件事） */
function setLvChecked(k, on) {
  if (!(k in state.lvFilter)) return;
  state.lvFilter[k] = !!on;
  syncLvChips();
  state.listLimit = 150;
  applyFilters();
}
/* 侧栏等级 chip、图例等级行与等级勾选框保持同一份状态 */
function syncLvChips() {
  document.querySelectorAll('.lvchip').forEach(ch => ch.classList.toggle('off', !state.lvFilter[ch.dataset.lv]));
  document.querySelectorAll('.lvrow').forEach(r => r.classList.toggle('off', !state.lvFilter[r.dataset.lv]));
  document.querySelectorAll('.lvchk').forEach(cb => { cb.checked = !!state.lvFilter[cb.dataset.lv]; });
}
/* 点等级 = 「只看这一档」：全开时点谁就只留谁；已经是独留时再点一次恢复全部；其余情况按开关叠加 */
function toggleLv(k) {
  const keys = Object.keys(state.lvFilter);
  const on = keys.filter(x => state.lvFilter[x]);
  if (on.length === keys.length) keys.forEach(x => { state.lvFilter[x] = (x === k); });
  else if (on.length === 1 && on[0] === k) keys.forEach(x => { state.lvFilter[x] = true; });
  else state.lvFilter[k] = !state.lvFilter[k];
  syncLvChips();
  state.listLimit = 150;
  applyFilters();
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
  // N30 五轮：手绘墨线轮廓（反向外壳：放大一圈、只画背面、深棕墨色；仅 sketch 模式显示）
  const inkMat = new THREE.MeshBasicMaterial({ color: 0x2a1606, side: THREE.BackSide });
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
    // N30 五轮：墨线外壳（背面 + 放大），默认隐藏，手绘模式由 applyPinSketchStyle 打开
    const headInk = new THREE.Mesh(geo.ball, inkMat);
    headInk.position.y = tier.height;
    headInk.scale.setScalar((lv ? lv.head : 1) * 1.20);
    headInk.visible = false;
    const coneInk = new THREE.Mesh(geo.cone, inkMat);
    coneInk.rotation.x = Math.PI;
    coneInk.scale.set(1.16, H / 0.9 * 1.02, 1.16);
    coneInk.position.y = H / 2;
    coneInk.visible = false;

    g.add(disc, cone, head, halo, ring, beam, headInk, coneInk);
    if (ring2) g.add(ring2);
    pinGroup.add(g);
    pins.push({ spot: s, g, head, halo, ring, ring2, beam, cone, disc, headInk, coneInk, tier, lv, world: w, label: null, screen: { x: 0, y: 0, vis: false } });
  });
}

/* ---------- N31：地市视图 5A 手绘景点图标（data/spoticons.js 懒加载分片） ---------- */
const SPOT_ICON_PX = 36;                     // N34：并入标签后图标尺寸收细（原 54）；任何缩放下大小一致
// N34：图标不再独立定位 —— 放进景点标签 DOM 内，位置由标签统一决定 ⇒ 缩放时不会漂移
//   iconOffX()：标签左边框 → 图标中心的水平距离（边框 1px / 手绘 1.5px + 内边距 8px + 图标半宽 18px）
function iconOffX() { return 8 + SPOT_ICON_PX / 2 + (state.mapMode === 'sketch' ? 1.5 : 1); }
// N33：手绘图标的「渐进显示 + 密度控制」参数
const ICON_MIN_GAP = 78;      // 图标之间的最小屏幕间距（px）—— 防止图标互相压叠（N34：74 → 78，给标签取整留余量）
const ICON_MAX_ON = 16;       // 推近到最近时同屏最多几个图标
const ICON_MIN_ON = 4;        // 镜头最远时保留几个（只留最重点的）
const ICON_LABEL_BUDGET = 4;  // 允许压住别的景点标签的图标数上限（随推近放开，但不超过 4）
const ICON_ZOOM_NEAR = 80;    // 镜头距离 ≤ 此值 ⇒ 图标全开
const ICON_ZOOM_FAR = 320;    // 镜头距离 ≥ 此值 ⇒ 图标最少（没有视图适配距离时的兜底口径）
// N33：图标渐进状态（供探针观测）
const ICON_STATE = { cap: 0, zoomT: 0, fit: 0, shown: 0 };
const tmpIconVec = new THREE.Vector3();      // 图标尺寸换算用的临时向量
const SPOTICONS = { icons: {}, meta: null };  // 运行时已加载的图标表 { spotId: dataURI }
let spotIconsLoading = null;
const spotIconWorld = {};                     // spotId -> {x,y,z} 世界坐标（N34：并入标签后仍用它算屏幕落点）
const fiveAPins = [];                         // 5A 图钉（地市视图内用图标替代原图钉）
const spotIconEls = {};                     // spotId -> DOM <img>（N34：直接放进对应景点的标签 DOM 内）
const spotIconHost = (function () {
  const h = document.createElement('div');
  h.id = 'spotIcons';
  h.style.cssText = 'position:absolute;inset:0;pointer-events:none;z-index:520;overflow:hidden';
  const lb = document.getElementById('labels');
  if (lb && lb.parentNode) lb.parentNode.insertBefore(h, lb); else document.body.appendChild(h);
  return h;
})();
let spotIconsHidden = false;
function ensureSpotIcons(cb) {
  const finish = () => {
    if (SPOTICONS.icons && Object.keys(SPOTICONS.icons).length) buildSpotIcons();
    if (cb) cb();
  };
  if (window.__SPOTICONS && window.__SPOTICONS.icons) {
    SPOTICONS.icons = window.__SPOTICONS.icons;
    if (window.__SPOTICONS.meta) SPOTICONS.meta = window.__SPOTICONS.meta;
    return finish();
  }
  const url = window.__SPOTICONS_URL;
  if (!url) return;
  if (spotIconsLoading) { spotIconsLoading.then(finish, () => {}); return; }
  spotIconsLoading = new Promise((res, rej) => {
    const sc = document.createElement('script');
    sc.src = url;
    sc.onload = () => {
      const d = window.__SPOTICONS;
      if (d && d.icons) { SPOTICONS.icons = d.icons; if (d.meta) SPOTICONS.meta = d.meta; }
      spotIconsLoading = null; res(d);
    };
    sc.onerror = () => { spotIconsLoading = null; rej(new Error('spoticons load failed')); };
    document.head.appendChild(sc);
  });
  spotIconsLoading.then(finish, () => {});
}
function buildSpotIcons() {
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
}

/* N31：图标图层逐帧更新（可见性 / 屏幕恒定尺寸 / 地市视图内隐藏 5A 原图钉）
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
  // N33：渐进阈值按「当前视图的适配距离」归一 —— 视图刚铺满时只放 ICON_MIN_ON 个图标，
  //   越推近放得越多（最多 ICON_MAX_ON）；全国 / 省 / 地市任何尺度手感一致。
  const dNow = state.cur.dist || 0;
  const fitD = state.viewDist || 0;
  const zoomT = fitD > 0
    ? Math.max(0, Math.min(1, (fitD - dNow) / (fitD * 0.72)))
    : Math.max(0, Math.min(1, (ICON_ZOOM_FAR - dNow) / (ICON_ZOOM_FAR - ICON_ZOOM_NEAR)));
  const cap = Math.max(ICON_MIN_ON, Math.round(ICON_MIN_ON + zoomT * (ICON_MAX_ON - ICON_MIN_ON)));
  ICON_STATE.cap = cap; ICON_STATE.zoomT = zoomT; ICON_STATE.fit = fitD; ICON_STATE.shown = 0;
  const cands = [];
  for (const id in spotIconEls) {
    const w = spotIconWorld[id];
    if (!w) continue;
    const scr = screenOf({ x: w.x, y: w.y, z: w.z });
    // N32：手绘图标层同样服从区域过滤 —— 超出当前省 / 地市的 5A 图标不画
    //   （p.hidden 由 applyFilters 统一算，viewHit 判省 / 地市归属）
    const pin = w.pin;
    const inRegion = pin ? (viewHit(pin.spot) && !pin.hidden) : true;
    // N34：只在图钉确实可见（过了等级闸门、在屏内）时才配图标 —— 否则景点会「图钉没了图标也没了」
    const on = inRegion && (!pin || pin.screen.vis) && scr.z < 1 &&
      scr.x > -60 && scr.x < vw + 60 && scr.y > -60 && scr.y < vh + 60;
    cands.push({ id: id, w: w, scr: scr, pin: pin, on: on, pr: (rankOf[id] !== undefined ? rankOf[id] : 9999) });
  }
  cands.sort((a, b) => a.pr - b.pr);
  const placed = [];
  let shown = 0;
  // N33：摆位判据 —— ① 同屏数量上限（随放大放宽）② 图标之间最小间距 ③ 不压住别的景点标签
  //   N34：图标已并进标签，判据改为「图标所在位置会不会压到别的景点标签」
  const labelHits = (c) => {
    if (!c.pin) return 0;
    const bx = c.scr.x - SPOT_ICON_PX / 2, by = c.scr.y - SPOT_ICON_PX / 2;
    let n = 0;
    for (let i = 0; i < pins.length; i++) {
      const q = pins[i];
      if (q === c.pin || !q.lbox) continue;
      if (q.label && q.label.style.display === 'none') continue;
      const L = q.lbox;
      if (bx < L[2] && bx + SPOT_ICON_PX > L[0] && by < L[3] && by + SPOT_ICON_PX > L[1]) n++;
    }
    return n;
  };
  const fits = (c, relaxLabel) => {
    if (shown >= cap) return false;
    for (let i = 0; i < placed.length; i++) {
      const q = placed[i], dx = c.scr.x - q.x, dy = c.scr.y - q.y;
      if (dx * dx + dy * dy < ICON_MIN_GAP * ICON_MIN_GAP) return false;
    }
    if (!relaxLabel && c.pin && labelHits(c) > 0) return false;
    return true;
  };
  // N34：选中图标 ⇒ 把它塞进对应景点的标签 DOM（图标成为标签的一部分，落位由标签算法接管）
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
  for (const c of cands) clearIcon(c.id);
  const pending = [];
  for (const c of cands) {
    if (!c.on) continue;
    if (fits(c, false)) place(c);
    else pending.push(c);
  }
  // N33d：渐进补位 —— 严格档（一个都不压标签）放不满时，按同屏上限 cap 逐步放宽「不压标签」：
  //   ① 补位档：允许少量图标压住别的景点标签（数量上限 ICON_LABEL_BUDGET=4，且不超过 cap - shown）
  //      ⇒ 镜头推近后 cap 放开时能真的多出图标（用户诉求：图标随放大逐渐显示）；
  //   ② 兜底档：无论如何保证至少 ICON_MIN_ON 个图标可见（否则地市视图可能一个图标都没有）。
  //   两档都仍受同屏上限 cap 与图标最小间距约束 ⇒ 密度不会被放大；压标签的图标数始终 ≤ 4。
  if (shown < cap && pending.length) {
    const budget = Math.min(ICON_LABEL_BUDGET, Math.max(0, cap - shown));
    let labelUsed = 0;
    pending.sort((a, b) => (labelHits(a) - labelHits(b)) || (a.pr - b.pr));
    for (const c of pending) {
      if (shown >= cap) break;
      const lh = labelHits(c);
      if (lh === 0) { if (fits(c, true)) place(c); continue; }
      if (labelUsed < budget && fits(c, true)) { place(c); labelUsed++; }
    }
  }
  if (shown < ICON_MIN_ON && pending.length) {
    for (const c of pending) {
      if (shown >= ICON_MIN_ON) break;
      if (fits(c, true)) place(c);
    }
  }
  // N33：没画成图标的 5A 图钉回退成普通图钉（信息不丢）
  for (const p of fiveAPins) {
    const el = p.spot ? spotIconEls[p.spot.id] : null;
    const byIcon = !!(el && el.style.display !== 'none');
    if (p.head) p.head.visible = !byIcon;
    if (p.cone) p.cone.visible = !byIcon;
    if (p.headInk) p.headInk.visible = !byIcon && state.mapMode === 'sketch';
    if (p.coneInk) p.coneInk.visible = !byIcon && state.mapMode === 'sketch';
  }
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
    const nm = document.createElement('span');
    nm.className = 'nm';
    nm.textContent = cleanName(p.spot);
    d.appendChild(nm);
    // 2026-12-16 需求 3（用户复提）：左键拖动**不得**选中标签上的文字，且从标签起拖也要能平移地图。
    //   ① preventDefault 阻止浏览器原生文字选区（配合 app.css 的 user-select:none 双保险）；
    //   ② 不再 stopPropagation / 不再自己 capture —— 标签在 #labels 里，事件冒泡不到画布，
    //      因此显式调用画布的 onCanvasPointerDown，把拖动交给画布（位移 > 6 px 即平移）；
    //   ③ 抬手统一由 endDrag 处理：位移 < 6 px 且起点在标签上 ⇒ 选中该景点；
    //      否则按「空白处拖动」处理（取消选中 + 清掉原生文字选区）。
    d.addEventListener('pointerdown', e => {
      // 2026-12-18 r91d：原先只转发左键（if (e.button !== 0) return），于是「右键拖动压在
      //   图钉标签上」时画布收不到按下 ⇒ 水平角不转（r91 门禁 verify_iso 判据红）。
      //   现在左键 / 右键都转发给画布；中键（button 1）不参与地图交互。
      if (e.button === 1) return;
      e.preventDefault();
      // 只有「左键抬手」才算点中标签⇒选中该景点；右键拖动是转水平角，不能被误判成点击。
      dragStartLabel = e.button === 0 ? p.spot.id : null;
      // N35：降级成「只留图标」的标签，左键按下即固定展开名称（悬停只是临时展开）。
      //   为什么放在 pointerdown 而不是 click：本标签的 pointerdown 里调了 e.preventDefault()，
      //   浏览器派生的 click 会被吃掉 ⇒ 挂在 click 上的展开逻辑永远不触发；
      //   应用自己的「点中标签选中景点」也是 pointerdown/pointerup（endDrag）这一对，与 click 无关。
      if (e.button === 0 && d.classList.contains('icononly')) d.classList.toggle('open');
      dragStartOnLabel = true;                 // N27：点中景点标签 ⇒ 不触发地市跳转
      onCanvasPointerDown(e);
    });
    // 2026-12-18 r91d：画布上早已 preventDefault 掉 contextmenu，标签上原先没有 ⇒
    //   在图钉标签上右键会弹浏览器原生菜单，与「右键拖动转角」互相打架。
    d.addEventListener('contextmenu', e => e.preventDefault());
    d.addEventListener('click', e => {
      // N35：展开动作已移到 pointerdown（见上）。这里只保留原有的「点击不冒泡到地图」；
      //   不要在这里再 toggle —— 某些浏览器仍会派发 click，会与 pointerdown 互相抵消（开→关）。
      e.stopPropagation();
    });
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

/* ---------- 俯视：相机俯仰切到正上方（垂直向下看），再点一次恢复原角度 ---------- */
/* TOP_PITCH / TOP_EPS 已上移到「视角常量」块（defaultView() 要用）。 */
let pitchBeforeTop = null;
const isTopDown = () => state.cam.pitch >= TOP_PITCH - TOP_EPS;
/* 2026-12-18 需求 2：按下「俯视」后要**保持**正上方。
   旧行为：点图钉（focusSpot 把 pitch 写成 0.95）或右键拖动（pointermove 改 pitch）
   都会把俯视「带跑」—— 用户明明选了俯视，却看到有角度的斜视图。
   现在用 state.topLock 锁住：① focusSpot 不动 pitch；② 右键拖动只改水平角、不改俯仰。
   其它显式改视角的入口（viewAll / viewSH / 全景照片）主动清锁（clearTopLock）。 */
const topLocked = () => state.topLock === true;
function clearTopLock() {
  if (!state.topLock) return;
  state.topLock = false;
  pitchBeforeTop = null;
}
function syncTopBtn() {
  const b = document.getElementById('topBtn');
  if (!b) return;
  const on = topLocked();
  if (b._on === on) return;
  b._on = on;
  b.classList.toggle('on', on);
  b.innerHTML = on ? SVG_ICO.restore + ' 恢复视角' : SVG_ICO.top + ' 俯视';
}
function setTopDown(on) {
  if (on) {
    if (!isTopDown()) pitchBeforeTop = state.cam.pitch;      // 记住原角度，恢复时用
    state.cam.pitch = TOP_PITCH;
    state.topLock = true;
  } else {
    state.cam.pitch = pitchBeforeTop != null ? pitchBeforeTop : PANO_PITCH;   // 没记原角度 ⇒ 回到全景俯角
    pitchBeforeTop = null;
    state.topLock = false;
  }
  syncTopBtn();
  return topLocked();
}

/* ---------- 拾取 ---------- */
const v3 = new THREE.Vector3();
// 每帧缓存画布 CSS 尺寸：screenOf 被数千次调用，若直接读 canvas.clientWidth/clientHeight，
// 会与同帧内的标签 display 写入交替触发强制重排（N5 实测 6,761 站时 pinVis 循环 41.6s）。
let VIEW_W = 0, VIEW_H = 0;
function syncViewSize() {
  VIEW_W = canvas.clientWidth; VIEW_H = canvas.clientHeight;
  return [VIEW_W, VIEW_H];
}
function screenOf(world) {
  if (!VIEW_W || !VIEW_H) syncViewSize();
  v3.set(world.x, world.y, world.z).project(camera);
  return { x: (v3.x * 0.5 + 0.5) * VIEW_W, y: (-v3.y * 0.5 + 0.5) * VIEW_H, z: v3.z };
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
let dragging = false, dragMode = 0, lastX = 0, lastY = 0, moved = 0, dragStartPin = false;
let dragStartLabel = null;      // 需求 3：拖动起点若压在标签上，记下该景点 id（单击 = 选中它）
let dragStartOnLabel = false;   // N27：拖动起点压在任一 DOM 标签上（景点 / 山名 / 水系名…）⇒ 单击不触发地市跳转
function onCanvasPointerDown(e) {
  e.preventDefault();            // 需求 3：阻止浏览器原生文字选区 / 拖拽默认行为
  cancelCamTween(true);
  dragging = true; moved = 0; lastX = e.clientX; lastY = e.clientY;
  dragStartPin = !!pick(e.clientX, e.clientY);      // 需求 6：起点是否压在图钉上
  // 左键长按拖动 = 平移；Ctrl+左键 或 右键长按拖动 = 调整水平角度（上下同时调俯仰）
  dragMode = (e.button === 2 || e.ctrlKey) ? 1 : 0;
  canvas.classList.add('dragging');
  try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
}
canvas.addEventListener('pointerdown', e => { dragStartOnLabel = false; onCanvasPointerDown(e); });
canvas.addEventListener('pointermove', e => {
  if (!dragging) {
    if (state.geoPicking) { state.hoverUnit = null; state.hoverCity = null; canvas.style.cursor = 'crosshair'; return; }
    const p = pick(e.clientX, e.clientY);
    let pu = null, hc = null;
    if (!p && NATIONAL) {
      if (state.overview) pu = provinceAtScreen(e.clientX, e.clientY);
      else hc = state.cityView ? null : cityAtScreen(e.clientX, e.clientY);      // N27：省级视图悬停地市高亮（N28：地市视图不再悬停高亮）
    }
    state.hoverUnit = pu ? pu.adcode : null;
    state.hoverCity = hc ? hc.adcode : null;
    canvas.style.cursor = (p || pu || hc) ? 'pointer' : '';
    return;
  }
  const dx = e.clientX - lastX, dy = e.clientY - lastY;
  lastX = e.clientX; lastY = e.clientY; moved += Math.abs(dx) + Math.abs(dy);
  if (dragMode === 1) {
    state.cam.bearing -= dx * 0.0042;
    // 俯视锁定时只转水平角、不动俯仰（否则右键拖一下就变回有角度的斜视图）
    if (!topLocked()) state.cam.pitch = clamp(state.cam.pitch + dy * 0.0035, 0.16, TOP_PITCH);
  } else {
    // 平移：屏幕位移 → 地面位移。考虑方位角与俯仰造成的纵向压缩，
    // 保证「抓住的那块地面」跟着鼠标走（旧实现忽略方位角，转过视角就平移跑偏）。
    const b = state.cur.bearing, sinP = Math.max(0.28, Math.sin(state.cur.pitch));
    const ppk = canvas.clientHeight / (2 * state.cur.dist * Math.tan(45 * Math.PI / 360));
    const fx = -Math.sin(b), fy = Math.cos(b);      // 屏幕「上」= 地面前方
    const rx = Math.cos(b), ry = Math.sin(b);       // 屏幕「右」= 地面右方
    // 单位说明（2026-12-16 核实）：state.cur.dist 与世界坐标同为 **km**
    // （app.js:19 R_EARTH=6371.0 / EARTH_CIRC=40030.173 km；相机高度 camera.position.set(..., d*sp) 亦为 km），
    // 故 ppk = px/km，wx/wy 直接是 km，可与 camTargetWorld()/setCamTargetWorld() 的 km 坐标直接相加。
    // 曾误按「世界坐标是米」加过 ×1000，会把平移放大 1000 倍（一次拖动直接冲到图幅边界），已回退。
    const wx = (-dx * rx + dy * fx / sinP) / ppk;
    const wy = (-dx * ry + dy * fy / sinP) / ppk;
    const c = camTargetWorld();
    setCamTargetWorld(c.x + wx, c.y + wy);
  }
});
// 2026-12-16 需求 6：空白处点击 / 拖动 ⇒ 取消选中
// （用户口径：「可以通过在空白区域拖动鼠标，去除选中文字」）。
function clearSelection() {
  state.active = null;
  detail.classList.add('hidden');
  renderList();
  pins.forEach(p => p.label.classList.remove('act'));
  updateTourUI();
  // 需求 3：「在空白区域拖动鼠标即去除选中文字」—— 顺带清掉浏览器原生文字选区
  try { const s = window.getSelection(); if (s && s.rangeCount) s.removeAllRanges(); } catch (_) {}
}
function endDrag(e) {
  if (dragging) {
    const p = pick(e.clientX, e.clientY);
    if (moved < 6) {
      if (state.geoPicking && e) { pickGeoAtScreen(e.clientX, e.clientY); stopGeoPick(); }   // N47：手动选点
      else if (dragStartLabel != null) selectSpot(dragStartLabel, true);   // 在标签上单击 ⇒ 选中该景点
      else if (p) selectSpot(p.spot.id, true);
      else if (NATIONAL && state.overview && e) {
        // R1：全国概览点击省份 / 区域 ⇒ 进入该区域地图（相机 + 遮罩 + 标题一起切）
        const pu = provinceAtScreen(e.clientX, e.clientY);
        if (pu && pu.view) applyView(pu.view, {});
        else clearSelection();
      }
      else if (NATIONAL && e && cityModeActive()) {
        // N27：省级视图点击地市空白 ⇒ 进入该地市视图（点在景点 / 山名 / 水系名等标签上不跳转）
        if (dragStartOnLabel || labelAtScreen(e.clientX, e.clientY)) clearSelection();
        else {
          const c = cityAtScreen(e.clientX, e.clientY);
          if (c) {
            if (state.cityView && state.cityView.adcode === c.adcode) clearSelection();
            else applyCityView(c, {});
          } else if (state.cityView) {
            // 地市视图下点击省级范围之外（遮罩区）⇒ 返回全省视图
            applyView(currentView.code, {});
          } else clearSelection();
        }
      }
      else clearSelection();                         // 点空白 ⇒ 取消选中
    } else if (!dragStartPin) {
      clearSelection();                             // 从空白处 / 标签处拖动 ⇒ 取消选中
    }
  }
  dragging = false; dragStartLabel = null; dragStartOnLabel = false; canvas.classList.remove('dragging');
}
canvas.addEventListener('pointerup', endDrag);
canvas.addEventListener('pointercancel', () => { dragging = false; dragStartOnLabel = false; canvas.classList.remove('dragging'); });
canvas.addEventListener('pointerleave', () => {
  if (dragging) return;
  state.hoverUnit = null; state.hoverCity = null;
});
canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  cancelCamTween(true);
  state.cam.dist = clamp(state.cam.dist * Math.exp(clamp(e.deltaY, -220, 220) * 0.0011), DIST_MIN, DIST_MAX);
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
    cancelCamTween(true);
    state.cam.dist = clamp(state.cam.dist * Math.exp(clamp(e.deltaY, -220, 220) * 0.0011), DIST_MIN, DIST_MAX);
  }, { passive: false });
}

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
    cancelCamTween(true);
    state.cam.dist = clamp(state.cam.dist * (pinch / d), DIST_MIN, DIST_MAX);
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

const lvKey = s => (s.level && LEVELS[s.level]) ? s.level : '无';
/* 全国模式：按当前区域视图的 filter.provinces 收窄（省份代码与 spots.prov 对齐）；
   N20：filter.provCities 可对个别省份再按城市收窄（上海周边：江西只保留上饶，遮罩外的江西站点不再显示） */
const viewHit = s => {
  if (!NATIONAL) return true;
  const f = state.viewFilter;
  if (f) {
    if (f.provinces && f.provinces.length && f.provinces.indexOf(s.prov) < 0) return false;
    if (f.provCities) {
      const cs = f.provCities[s.prov];
      if (cs && cs.length && cs.indexOf(s.city) < 0) return false;
    }
  }
  // N27：地市视图按 spotCity 归属收窄（该省分片带 spotCity 表时生效）
  const cv = state.cityView;
  if (cv) {
    const m = citySpotMaps[cv.parent];
    if (m && cityHasSpots[cv.parent]) return String(m[s.id] || '') === String(cv.adcode);
  }
  return true;
};
/* ---------- N20：港澳全景榜单（全景只显示所选榜单内景点；镜头放大到视图默认距离 × zoomAllFactor 以内后显示全部） ---------- */
const RANK_ALL_FACTOR = (HKMO_RANK && HKMO_RANK.meta && HKMO_RANK.meta.zoomAllFactor) || 0.62;
function rankListFor(prov) { return RANKINGS.filter(r => r.prov === prov); }
function defaultRankId(prov) {
  const d = (HKMO_RANK && HKMO_RANK.meta && HKMO_RANK.meta.defaults) || {};
  const list = rankListFor(prov);
  if (d[prov] && list.some(r => r.id === d[prov])) return d[prov];
  return list.length ? list[0].id : 'all';
}
/* 当前生效的榜单：仅港澳视图 + 仍处全景距离内时生效；放大后返回 null ⇒ 显示全部景点 */
function rankActive() {
  if (!NATIONAL || !state.rankProv || state.rankZoomAll) return null;
  if (state.cityView) return null;   // N27：地市视图显示本市全部景点，不受港澳全景榜单收窄
  const r = state.rankFilter;
  if (!r || r === 'all') return null;
  return RANKINGS.find(x => x.id === r && x.prov === state.rankProv) || null;
}
function rankHit(s) {
  const rk = rankActive();
  if (!rk) return true;
  if (s.id === state.active) return true;      // 当前选中景点始终可见（深链 / 搜索定位不被榜单藏掉）
  return rk.spots.indexOf(s.id) >= 0;
}
function updateRankUI() {
  const row = document.getElementById('rankRow'), sel = document.getElementById('rankSel');
  const hint = document.getElementById('rankHint');
  const prov = state.rankProv;
  const list = prov ? rankListFor(prov) : [];
  if (row) row.style.display = list.length ? '' : 'none';
  if (sel) {
    if (!list.length) { sel.innerHTML = ''; sel._html = ''; }
    else {
      const html = list.map(r => '<option value="' + r.id + '">' + r.name + '（' + r.spots.length + ' 站）</option>').join('')
        + '<option value="all">全部景点（不筛选）</option>';
      if (sel._html !== html) { sel.innerHTML = html; sel._html = html; }
      sel.value = list.some(r => r.id === state.rankFilter) ? state.rankFilter : 'all';
    }
  }
  if (hint) {
    if (!list.length) hint.textContent = '';
    else {
      const total = SPOTS.filter(viewHit).length;
      const rk = list.find(r => r.id === state.rankFilter);
      hint.textContent = state.rankZoomAll
        ? `已放大：显示全部 ${total} 站景点（缩回全景自动收窄为榜单）`
        : (rk ? `全景只显示「${rk.name}」${rk.spots.length} 站；放大后显示全部 ${total} 站` : `全景显示全部 ${total} 站；可切换榜单收窄`);
    }
  }
}
function setRankFilter(id) {
  if (!state.rankProv) return;
  state.rankFilter = id || 'all';
  updateRankUI();
  applyFilters(true);
  updateStat();
}
const spotVisible = s => !!state.tierFilter[s.tier] && !!state.lvFilter[lvKey(s)] && viewHit(s) && rankHit(s);

function sortedSpots() {
  let arr = SPOTS.filter(s => spotVisible(s) && queryHit(s));
  if (state.sortBy === 'drive') arr.sort((a, b) => a.driveMin - b.driveMin);
  else if (state.sortBy === 'tier') arr.sort((a, b) => a.tier.localeCompare(b.tier) || a.driveMin - b.driveMin);
  else if (state.sortBy === 'city') arr.sort((a, b) => a.city.localeCompare(b.city, 'zh') || a.driveMin - b.driveMin);
  return arr;
}
function renderList() {
  const arr = sortedSpots();
  const shown = arr.slice(0, state.listLimit);
  const frag = document.createDocumentFragment();
  let lastTier = '';
  shown.forEach(s => {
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
      <span class="nm"><b>${lvChip(s)}${cleanName(s)}</b><span>${s.city} · ${s.tag}</span></span>
      <span class="dr">${driveText(s.driveMin)}<br>${kmText(s.driveMin)}km</span>`;
    d.addEventListener('click', () => selectSpot(s.id, true));
    frag.appendChild(d);
  });
  if (arr.length > shown.length) {
    const more = document.createElement('div');
    more.className = 'grp';
    more.style.textAlign = 'center';
    more.textContent = `继续下滑看更多（已显示 ${shown.length} / ${arr.length}）`;
    frag.appendChild(more);
  }
  const keep = listEl.scrollTop;
  listEl.innerHTML = '';
  listEl.appendChild(frag);
  listEl.scrollTop = keep;
  document.getElementById('cnt').textContent = `${arr.length} 站`;
}

/* 筛选变更（车程层级 / 景区等级 / 搜索）后统一重算：地图图钉、导览顺序、侧栏列表一起跟上。
   keepActive：正在看的景点被筛掉时，不强行跳到别的景点（详情面板保持原样）。 */
function applyFilters(keepActive = true) {
  pins.forEach(p => { p.hidden = !spotVisible(p.spot) || !queryHit(p.spot); });
  state.order = SPOTS.filter(s => spotVisible(s) && queryHit(s)).sort((a, b) => a.driveMin - b.driveMin).map(s => s.id);
  if (!keepActive && state.order.indexOf(state.active) < 0 && state.order.length) selectSpot(state.order[0], false);
  renderList();
  updateTourUI();
}
function queryHit(s) {
  const q = state.query.trim().toLowerCase();
  if (!q) return true;
  return (s.name + ' ' + s.en + ' ' + s.city + ' ' + s.tag + ' ' + (s.area || '') + ' ' + (s.spot || '')).toLowerCase().includes(q);
}

/* 附近景点：直线距离最近的 5 个（球面距离），用于「去完这里还能顺路去哪」 */
function haversineKm(a, b) {
  const R = 6371, r = Math.PI / 180;
  const dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
const nearbyCache = new Map();
function nearbySpots(s) {
  if (nearbyCache.has(s.id)) return nearbyCache.get(s.id);
  const cand = SPOTS.filter(o => o.id !== s.id)
    .map(o => ({ o, km: haversineKm(s, o) }))
    .sort((a, b) => a.km - b.km);
  // 同名近邻（「金茂大厦」与「金茂大厦88层观光厅」）只留最近的一个，免得推荐位被同一处占掉两格
  const near = [];
  for (const c of cand) {
    if (near.length >= 5) break;
    const n = cleanName(c.o);
    if (near.some(x => { const m = cleanName(x.o); return m.includes(n) || n.includes(m); })) continue;
    near.push(c);
  }
  nearbyCache.set(s.id, near);
  return near;
}

/* ---------- 详情面板 ---------- */
// 携程外链（2026-12-18 需求 5）：必须指向**景点详情页**，不是搜索页。
//   正确形态：https://you.ctrip.com/sight/{分区拼音}{分区id}/{businessId}.html
//   例：安吉龙王山 → https://you.ctrip.com/sight/anji686/55798.html
//   URL 里的数字 = 携程 businessId；前缀 = {分区拼音}{分区 id}。
// 数据源：window.__CTRIPPOI[spotId].url（build/make_ctrip_links.py 用
//   build/reports/ctrip_harvest.json 的 3840 条区域卡片离线匹配生成）。
// 未匹配到详情页 ⇒ 退回该城市的「景点列表页」（不带 keyword）；
//   旧口径「城市页 + ?keyword=xxx」实际落到携程**搜索页**（用户实测），已废弃。
function ctripUrl(s) {
  const db = window.__CTRIPPOI || {};
  const hit = db[s.id];
  if (hit && hit.url) return hit.url;
  return (window.__CTRIP || {})[s.city] || CFG.ctripFallback;
}
/* N20：按景点 id 找徒步路线元数据（__TRAILS_META，含分段里程；不依赖 trails.js 是否已加载） */
function trailForSpot(id) {
  const list = (TRAILS_META && TRAILS_META.trails) || [];
  return list.find(t => t.spotId === id) || null;
}
function renderDetail(s) {
  const ph = PHOTOS[s.id];
  const tier = TIERS[s.tier];
  const src = ph ? `<a href="${ph.sourceUrl}" target="_blank" rel="noopener">${ph.source}</a>` : '';
  const [su, sv] = uvOfSpot(s);
  const sel = Math.round(elevAtU(su, sv));
  // 没有实拍照片的景点（约九成）：不再留一块空白，给一张由城市 / 等级 / 车程拼成的占位卡
  const phBody = ph
    ? `<img src="${ph.data}" alt="${s.name}">
       <div class="d-cap">图片来源：${src}${ph && ph.title ? ' · ' + ph.title : ''}</div>`
    : `<div class="d-nophoto" style="--tc:${tier.color}">
         <div class="d-np-lv">${s.level ? `<i class="lv lv${s.level.charAt(0)}">${s.level}</i>` : ''}${s.city}</div>
         <div class="d-np-name">${cleanName(s)}</div>
         <div class="d-np-meta">${tier.name} · 单程约 ${driveText(s.driveMin)} · ${kmText(s.driveMin)} km</div>
         <div class="d-np-note">${CFG.noPhotoNote}</div>
       </div>`;
  const near = nearbySpots(s).map(({ o, km }) => `
      <button class="d-near" data-id="${o.id}">
        <span class="nm">${lvChip(o)}${cleanName(o)}</span>
        <span class="km">${o.city} · ${km < 10 ? km.toFixed(1) : Math.round(km)} km</span>
      </button>`).join('');
  // N20：徒步路线（麦理浩径）在详情里列出 10 段官方分段与里程
  const tr = trailForSpot(s.id);
  const trHtml = tr && tr.sections && tr.sections.length ? `
      <div class="d-sec trail"><h4>● 路线分段（${tr.sectionCount || tr.sections.length} 段 · 官方全程 ${tr.lengthKm} km）</h4>
        <div class="d-trail">${tr.sections.map(sec => `<div class="d-trail-row"><b>第${sec.no}段</b><span>${sec.from} → ${sec.to}</span><em>${sec.lengthKm} km</em></div>`).join('')}</div>
        <p class="d-trail-note">地图上绿色双线为该远足径全程走向（${tr.sectionCount || tr.sections.length} 段折线由 OpenStreetMap route=hiking 关系拼接，几何里程 ${tr.geomKm || '—'} km）；图层栏「徒步路线」可开关，选中本景点时路线加粗高亮。</p>
      </div>` : '';
  detail.innerHTML = `
    <button class="fold-btn d-close" id="closeDetail" title="关闭详情" aria-label="关闭详情">✕</button>
    <div class="d-photo">${phBody}</div>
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
        <span>${ELEV_ICON_SVG} 海拔 ${sel} m</span>
        <span>🏷 ${s.tag}</span>
        ${s.level ? `<span>🏞 ${s.level} 级景区${s.area ? ' · ' + s.area : ''}</span>` : (s.area ? `<span>🏞 ${s.area}</span>` : '')}${s.lvConf === 'low' ? '<span>⚠ 等级口径存疑（非官方名录来源）</span>' : ''}
      </div>
      <div class="d-links"><a class="d-link" href="${ctripUrl(s)}" target="_blank" rel="noopener"
        style="display:inline-block;margin:10px 0 2px;padding:7px 12px;border-radius:8px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.18);color:#7fd4ff;text-decoration:none;font-size:13px">${SVG_ICO.compass} 携程旅行 · 攻略·景点 ↗</a></div>
      <div class="d-sec"><h4>● 主要看点</h4><p>${s.spot}</p></div>
      <div class="d-sec tips"><h4>● 游玩 tips</h4><p>${s.tips}</p></div>
      ${trHtml}
      <div class="d-sec"><h4>● 周边还有（直线距离最近 5 处）</h4><div class="d-nears">${near}</div></div>
      <div class="d-acts">
        <button class="tbtn" data-act="prev">${SVG_ICO.prev} 上一站</button>
        <button class="tbtn" data-act="focus">${SVG_ICO.focus} 定位</button>
        <button class="tbtn" data-act="next">下一站 ${SVG_ICO.next}</button>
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
  detail.querySelectorAll('.d-near').forEach(b => {
    b.addEventListener('click', () => selectSpot(b.dataset.id, true));
  });
}

/* ---------- 选择 / 导览 ---------- */
function selectSpot(id, fly) {
  const s = SPOTS.find(x => x.id === id);
  if (!s) return;
  state.active = id;
  // 深链：把当前景点写进地址栏，刷新 / 复制链接回来还是这一站
  // 全国模式：#/region=<区域代码>/spot=<景点id>（区域视图与景点同时保留）
  try {
    if (NATIONAL && currentView) history.replaceState(null, '', '#/region=' + currentView.code + (state.cityView ? '/city=' + encodeURIComponent(state.cityView.adcode) : '') + '/spot=' + encodeURIComponent(id));
    else history.replaceState(null, '', '#' + id);
  } catch (e) { /* file:// 下个别内核会拒绝，忽略即可 */ }
  renderDetail(s);
  renderList();
  pins.forEach(p => p.label.classList.toggle('act', p.spot.id === id));
  if (fly) focusSpot(id);
  updateTourUI();
}
function focusSpot(id) {
  const s = SPOTS.find(x => x.id === id);
  if (!s) return;
  cancelCamTween(false);
  const tier = TIERS[s.tier];
  state.cam.lon = s.lon; state.cam.lat = s.lat;
  // 全国模式：按当前视图的取景距离等比拉近（全国尺度远大于分省，固定 62–168 不够看）
  // N20：徒步路线（麦理浩径全程约 35 km 跨度）按「看得见整条线路」取景，而不是 0.18× 的街道级特写
  state.cam.dist = NATIONAL
    ? clamp(((currentView && currentView.view && currentView.view.dist) || PANO_DIST)
            * (trailForSpot(s.id) ? 0.32 : 0.18), 40, DIST_MAX)
    : { A: 62, B: 92, C: 128, D: 168 }[s.tier];
  state.cam.pitch = topLocked() ? TOP_PITCH : 0.95;   // 俯视锁定 ⇒ 点图钉也不切回有角度的视图
}
function step(dir) {
  const n = state.order.length;
  if (!n) return;                       // 筛选后一个不剩：导览不跳，避免选中已隐藏的景点
  const idx = state.order.indexOf(state.active);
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
  if (btn) { btn.innerHTML = (state.playing ? SVG_ICO.pause + ' 暂停' : SVG_ICO.play + ' 导览'); btn.title = state.playing ? '暂停自动导览' : '开始自动导览'; btn.classList.toggle('on', state.playing); }
  const idx = state.order.indexOf(state.active);
  const s = SPOTS.find(x => x.id === state.active);
  const now = document.getElementById('tourNow');
  if (now) now.innerHTML = idx >= 0 ? `<b>${s ? cleanName(s) : ''}</b> · 第 ${idx + 1}/${state.order.length} 站` : `共 ${state.order.length} 站`;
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
    e.currentTarget.textContent = '导览 ' + state.speed + '×';
    if (tourTimer) { clearInterval(tourTimer); tourTimer = null; if (state.playing) playTour(); }
  });
  const zoomBtn = document.getElementById('zoomBtn');
  if (zoomBtn) {
    zoomBtn.addEventListener('click', e => {
      cancelCamTween(true);
      const cur = zoomRatio();
      const down = e.ctrlKey || e.shiftKey;
      let target = down ? ZOOM_STEPS.filter(s => s < cur - 1e-6).pop()
                        : ZOOM_STEPS.find(s => s > cur + 1e-6);
      if (target === undefined) target = down ? 0.5 : 1;   // 已到最小/最大级 → 回到 1× / 0.5×
      state.cam.dist = clamp(ZOOM_REF / target, DIST_MIN, DIST_MAX);
    });
    syncZoomBtn();
  }
  const sideToggle = document.getElementById('sideToggle');
  sideToggle.addEventListener('click', () => {
    const col = sidebar.classList.toggle('collapsed');
    sideToggle.textContent = col ? '›' : '‹';          // 2026-12-17：与图层栏 / 详情统一成圆形箭头按钮
    setTimeout(onResize, 340);
  });
  detail.addEventListener('click', e => {
    if (e.target.closest('#closeDetail')) detail.classList.add('hidden');
  });
  document.getElementById('viewAll').addEventListener('click', () => {
    // N20：全国统一图下「全景」= 回到当前区域 / 省份视图的全景（相机飞回该视图默认取景 + 榜单复位）；
    // 只有本来就在全国总览（all）时才留在全国总览 —— 不再把区域视图一脚踢回全国。
    // N27：地市视图下「全景」= 重新完整显示该地市（相机飞回地市默认取景）。
    if (NATIONAL) {
      if (state.cityView) { applyCityView(state.cityView, {}); return; }
      applyView(currentView ? currentView.code : 'all', {});
      return;
    }
    const pv = panoramaView();
    clearTopLock();                        // 显式换视角 ⇒ 解除俯视锁定（否则按钮状态与实际视角不符）
    state.cam.lon = pv.lon; state.cam.lat = pv.lat; state.cam.dist = pv.dist; state.cam.pitch = pv.pitch;
    state.cam.bearing = -0.35;
    syncTopBtn();
  });
  document.getElementById('viewSH').addEventListener('click', () => {
    // N21：全国统一图下该按钮已改为「全国」——点击直接跳转到全国地图界面（全国总览视图 all）；
    // 单省模式（sh/henan）保持原语义：回到 viewCity 市区全景取景。
    if (NATIONAL) { applyView('all', {}); return; }
    clearTopLock();
    const vc = CFG.viewCity; state.cam.lon = vc.lon; state.cam.lat = vc.lat; state.cam.dist = vc.dist; state.cam.pitch = vc.pitch;
    syncTopBtn();
  });
  // N27：地市视图「← 返回全省」按钮（仅进入地市后显示）
  const cityBack = document.getElementById('cityBack');
  if (cityBack) cityBack.addEventListener('click', () => { if (currentView) applyView(currentView.code, {}); });
  const topBtn = document.getElementById('topBtn');
  if (topBtn) topBtn.addEventListener('click', () => setTopDown(!topLocked()));
  syncTopBtn();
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
  // 搜索同时筛地图：图钉、导览顺序、列表一起收窄（正在看的详情不跳走）
  searchEl.addEventListener('input', e => { state.query = e.target.value; state.listLimit = 150; applyFilters(true); });
  sortEl.addEventListener('change', e => { state.sortBy = e.target.value; state.listLimit = 150; renderList(); });
  // 列表分片：滚到底部再续 150 条，避免一次塞 1000 个 DOM
  listEl.addEventListener('scroll', () => {
    if (listEl.scrollTop + listEl.clientHeight < listEl.scrollHeight - 240) return;
    const total = sortedSpots().length;
    if (state.listLimit >= total) return;
    state.listLimit = Math.min(total, state.listLimit + 150);
    renderList();
  });
  document.querySelectorAll('.chip').forEach(ch => {
    ch.addEventListener('click', () => {
      const t = ch.dataset.tier;
      state.tierFilter[t] = !state.tierFilter[t];
      ch.classList.toggle('off', !state.tierFilter[t]);
      state.listLimit = 150;
      applyFilters();
    });
  });
  document.querySelectorAll('.lvchip').forEach(ch => {
    ch.addEventListener('click', () => toggleLv(ch.dataset.lv));
  });
  syncLvChips();
  window.addEventListener('keydown', e => {
    if (e.target.tagName === 'INPUT') return;
    if (e.code === 'Space') { e.preventDefault(); toggleTour(); }
    else if (e.code === 'ArrowRight') step(1);
    else if (e.code === 'ArrowLeft') step(-1);
    else if (e.code === 'Escape') {
      if (state.geoPicking) { stopGeoPick(); return; }      // N47：Esc 先取消手动选点
      detail.classList.add('hidden');
    }
  });
  const roadBtn = document.getElementById('roadBtn');
  if (roadBtn) {
    roadBtn.classList.toggle('on', state.roadOn);
    roadBtn.addEventListener('click', () => setRoad(!state.roadOn));
  }
  // N36：顶栏「铁路网」按钮（与图例里的铁路总开关同一条路径 setRail）
  const railBtn = document.getElementById('railBtn');
  if (railBtn) {
    railBtn.classList.toggle('on', state.railOn);
    railBtn.addEventListener('click', () => setRail(!state.railOn));
  }
  bindRoadClassUI();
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
  // N20：港澳全景榜单选择器（仅港澳视图显示；切榜单立即重算图钉 / 列表 / 统计）
  const rankSel = document.getElementById('rankSel');
  if (rankSel) rankSel.addEventListener('change', () => setRankFilter(rankSel.value));
  const trCb = document.getElementById('lyTrail');
  if (trCb) {
    trCb.checked = state.trailOn;
    trCb.addEventListener('change', () => setTrail(trCb.checked));
  }
  const rnCb = document.getElementById('lyRoadName');
  if (rnCb) {
    rnCb.checked = state.roadNameOn;
    rnCb.addEventListener('change', () => setRoadName(rnCb.checked));
  }
  const rlnCb = document.getElementById('lyRailName');
  if (rlnCb) {
    rlnCb.checked = state.railNameOn;
    rlnCb.addEventListener('change', () => setRailName(rlnCb.checked));
  }
  const wnCb = document.getElementById('lyWaterName');
  if (wnCb) {
    wnCb.checked = state.waterNameOn;
    wnCb.addEventListener('change', () => setWaterName(wnCb.checked));
  }
  // 2026-12-18 需求 2（r91）：山名标签勾选框
  const pnCb = document.getElementById('lyPeakName');
  if (pnCb) {
    pnCb.checked = state.peakNameOn;
    pnCb.addEventListener('change', () => setPeakName(pnCb.checked));
  }
  setPlaceLv(state.placeLv);

  // 2026-12-16 需求 4：图层栏「折叠」与「全部显示」
  const legend = document.getElementById('legend');
  const lgFold = document.getElementById('lgFold');
  if (legend && lgFold) {
    lgFold.addEventListener('click', () => {
      const col = legend.classList.toggle('collapsed');
      lgFold.textContent = col ? '▾' : '▴';             // 2026-12-17：与侧栏 / 详情统一成圆形箭头按钮
    });
  }
  const lgAll = document.getElementById('lgAll');
  if (lgAll) {
    lgAll.addEventListener('click', () => {
      ensureRoads();
      document.querySelectorAll('#roadCls input').forEach(cb => { cb.checked = true; setRoadClass(cb.dataset.cls, true); });
      setPlaceLv(4);
      const bcb = document.getElementById('lyBase');
      if (bcb) { bcb.checked = true; setBase(true); }
      const rcb = document.getElementById('lyRoadName');
      if (rcb) { rcb.checked = true; setRoadName(true); }
      const wcb = document.getElementById('lyWaterName');
      if (wcb) { wcb.checked = true; setWaterName(true); }
      const pcb = document.getElementById('lyPeakName');
      if (pcb) { pcb.checked = true; setPeakName(true); }
      const gcb = document.getElementById('lyGeo');                   // N47：当前位置图层
      if (gcb) { gcb.checked = true; setGeoOn(true); }
      // N11：铁路图层全开（内部会按需懒加载 rail.js）；N14：铁路名称标注
      setRail(true);
      setRailName(true);
      // N20：徒步路线图层全开（仅香港视图有数据）
      setTrail(true);
      // 2026-12-18 需求 1（r91）：景区等级勾选框全开
      Object.keys(state.lvFilter).forEach(k => { state.lvFilter[k] = true; });
      syncLvChips();
      state.listLimit = 150;
      applyFilters();
      setRoad(true);
    });
  }
  /* N48：窄屏 / 手机端排版 —— 侧栏与图层栏在窄屏默认收起（不挡地图），切回宽屏自动恢复。
     CSS 侧断点在 shared/app.css 的 N48 段（1180 / 980 / 900 / 640 / 420）。 */
  const NARROW_MAX = 900;          // 侧栏：≤900 改抽屉并默认收起
  const LEGEND_MAX = 1400;         // 图层栏：≤1400 时 280px 宽的图层栏会压住地图左中，默认收起
  let narrowState = null, legendState = null;
  function syncNarrowLayout(){
    const narrow = window.innerWidth <= NARROW_MAX;
    if(narrow !== narrowState){                    // 同一档位内不重复改状态（不覆盖用户的手动开合）
      narrowState = narrow;
      if(narrow){
        if(!sidebar.classList.contains('collapsed')){ sidebar.classList.add('collapsed'); sideToggle.textContent = '›'; }
      }else{
        if(sidebar.classList.contains('collapsed')){ sidebar.classList.remove('collapsed'); sideToggle.textContent = '‹'; }
      }
      setTimeout(onResize, 60);                    // 抽屉状态变了 → 画布尺寸要重算
    }
    const lg = document.getElementById('legend');
    const legendFolded = window.innerWidth <= LEGEND_MAX;
    if(lg && legendFolded !== legendState){
      legendState = legendFolded;
      const fold = document.getElementById('lgFold');
      if(legendFolded){
        if(!lg.classList.contains('collapsed')) lg.classList.add('collapsed');
        if(fold) fold.textContent = '▾';
      }else{
        if(lg.classList.contains('collapsed')) lg.classList.remove('collapsed');
        if(fold) fold.textContent = '▴';
      }
      setTimeout(onResize, 60);
    }
  }
  syncNarrowLayout();
  window.addEventListener('resize', syncNarrowLayout);
  window.addEventListener('resize', onResize);
  initGeoUI();                          // N47：设备定位（当前位置）控件与初始探测
}

/* ---------- N47：设备定位（当前位置 · 仅本机 · 不上传、不留存） ---------- */
const GEO_ICO_SVG = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="6.2"/><circle cx="12" cy="12" r="1.4"/><path d="M12 2.5v3.3M12 18.2v3.3M2.5 12h3.3M18.2 12h3.3"/></svg>';
const GEO_TITLE_DEFAULT = '定位当前位置（仅在本机计算与显示，不上传）';
const GEO_TITLE_MANUAL = '手动选点：点击地图选择当前位置（按 Esc 取消）';
const GEO_TITLE_DENIED = '定位权限被拒绝 · 点击查看如何开启定位权限（看过指引后再点即手动选点）';
const GEO_TITLE_POLICY = '定位被网站服务器的策略禁用 · 点击查看如何处理（可手动选点）';
const GEO_STATUS_TEXT = {
  idle: '点击「定位」获取当前位置（仅在本机计算与显示，不上传）',
  asking: '正在请求定位权限…',
  locating: '正在定位…',
  locatingNet: '正在使用网络定位…',
  ok: '已定位当前位置（仅本机显示）',
  denied: '定位权限被拒绝 · 点此查看如何开启定位权限',
  policy: '定位被网站服务器的策略禁用（不是你的浏览器设置问题）· 点此查看如何处理',
  unavailable: '定位不可用 · 点击「手动选点」在地图上选择当前位置',
  timeout: '定位超时 · 点击「手动选点」在地图上选择当前位置'
};
let geoReqId = 0;

function geoEnabled() { return CFG.geoEnabled !== false && state.geoEnabled !== false; }
function GEO_ACC_LIMIT() { return CFG.geoAccLimit != null ? +CFG.geoAccLimit : 300; }
function GEO_FLY_DIST() { return clamp(CFG.geoFlyDist != null ? +CFG.geoFlyDist : 2.5, DIST_MIN, DIST_MAX); }
function geoProbe() {
  try { return !!(navigator.geolocation && typeof navigator.geolocation.getCurrentPosition === 'function'); }
  catch (_) { return false; }
}
function geoContextOk() {
  try {
    if (window.isSecureContext) return true;
    const p = (location && location.protocol) || '';
    if (p === 'file:' || p === 'https:') return true;
    const h = (location && location.hostname) || '';
    return h === 'localhost' || h === '127.0.0.1' || h === '[::1]';
  } catch (_) { return false; }
}

/* ---------- N47 round27：定位权限指引（浏览器不弹授权框时给出可执行办法） ----------
   浏览器对定位的三种「不弹窗就拒绝」：
     ① 本地文件（file://）—— Chrome / Edge 一律拒绝且不弹窗（isSecureContext 为 true，但来源不授予定位）；
     ② 非安全来源（http 且非 localhost）—— 浏览器不弹授权框，直接判定为拒绝；
     ③ 用户此前点过「拒绝 / 阻止」—— 浏览器记住该站点选择，之后任何请求立刻返回拒绝，不再弹窗。
   三者的解决办法不同，页面必须分别给出对应步骤，而不是笼统提示「权限被拒绝」。 */
let geoGuideShown = false;
const GEO_ONLINE_BASE = 'https://www.aiec.fun/tripmap/';

function geoOriginKind() {
  let p = '', h = '';
  try { p = (location && location.protocol) || ''; h = (location && location.hostname) || ''; } catch (_) {}
  const loop = h === 'localhost' || h === '127.0.0.1' || h === '::1' || h === '[::1]' || /\.localhost$/i.test(h);
  if (p === 'https:') return 'https';
  if (p === 'http:' && loop) return 'loopback';
  if (p === 'http:') return 'insecure';
  if (p === 'file:') return 'file';
  return 'other';
}
function geoIsChromium() {
  const ua = (navigator && navigator.userAgent) || '';
  if (/Firefox\//.test(ua)) return false;
  return /Chrome\//.test(ua) || /Chromium\//.test(ua) || /Edg\//.test(ua);
}
function geoDesktopShell() {
  let h = '';
  try { h = (location && location.hostname) || ''; } catch (_) {}
  return /(^|\.)local$/i.test(h);
}
function geoRegionCode() {
  try {
    const p = (location && location.pathname) || '';
    const m = p.match(/\/(cn|sh|henan)\/index\.html/i) || p.match(/\/(cn|sh|henan)\//i);
    if (m) return m[1].toLowerCase();
  } catch (_) {}
  return 'cn';
}
function geoLocalUrl() {
  let rel = '';
  try {
    const p = (location && location.pathname) || '';
    const i = p.indexOf('/dist/');
    if (i >= 0) rel = p.slice(i + 6);
  } catch (_) {}
  if (!rel) rel = geoRegionCode() + '/index.html';
  return 'http://127.0.0.1:8765/' + rel;
}
function geoOnlineUrl() { return GEO_ONLINE_BASE + geoRegionCode() + '/index.html'; }
function geoSettingsUrl() {
  const ua = (navigator && navigator.userAgent) || '';
  if (/Edg\//.test(ua)) return 'edge://settings/content/location';
  if (/Firefox\//.test(ua)) return 'about:preferences#privacy';
  if (/Chrome\//.test(ua) || /Chromium\//.test(ua)) return 'chrome://settings/content/location';
  return 'edge://settings/content/location';
}
async function geoPermState() {
  try {
    if (navigator.permissions && navigator.permissions.query) {
      const r = await navigator.permissions.query({ name: 'geolocation' });
      return (r && r.state) ? r.state : 'unknown';
    }
  } catch (_) {}
  return 'unknown';
}
function geoPermLabel(st) {
  if (st === 'granted') return '已允许';
  if (st === 'denied') return '已拒绝（浏览器已记住，不会再弹授权框）';
  if (st === 'prompt') return '尚未询问（浏览器本应弹出授权框）';
  return '未知';
}
function geoOriginLabel(kind) {
  let p = '', h = '';
  try { p = (location && location.protocol) || ''; h = (location && location.hostname) || ''; } catch (_) {}
  if (kind === 'file') return '本地文件（' + p + '// 开头，Chrome / Edge 不给本地文件授予定位）';
  if (kind === 'insecure') return '普通 http 地址（' + h + '，非安全来源）';
  if (kind === 'loopback') return '本机地址（' + h + '，localhost 属安全来源）';
  if (kind === 'https') return '加密地址（' + h + '）';
  return '来源（' + p + '//' + h + '）';
}
function geoDeniedMessage() {
  const k = geoOriginKind();
  if (k === 'file' && geoIsChromium())
    return '定位权限被拒绝（本地文件方式打开，浏览器不会弹授权框）· 点此查看如何开启定位权限';
  if (k === 'insecure')
    return '定位权限被拒绝（当前地址不是安全来源，浏览器不会弹授权框）· 点此查看如何开启定位权限';
  return '定位权限被拒绝 · 点此查看如何重新允许定位权限';
}
/* N47 round28：服务器响应头 Permissions-Policy: geolocation=() 会在「文档层面」禁用定位接口，
   浏览器同样回 code=1，但原因与「用户点拒绝」完全不同：浏览器权限已设为允许也无效、也不会弹授权框。
   浏览器原始错误消息里会带 permissions policy，据此分流，避免给出无效的「改浏览器权限」指引。 */
function geoPolicyBlocked(e) {
  const m = ((e && e.message) || '').toLowerCase();
  return m.indexOf('permissions policy') >= 0 || m.indexOf('permissions-policy') >= 0;
}
function geoPolicyBlockedNow() {
  return /permissions[\s-]?policy/i.test((state.geo && state.geo.errMsg) || '');
}
function geoPolicyMessage() {
  return '定位被网站服务器的策略禁用（不是你的浏览器设置问题）· 点此查看如何处理';
}
function geoGuideContent(kind, perm, policy) {
  const online = geoOnlineUrl(), local = geoLocalUrl(), setUrl = geoSettingsUrl();
  if (policy) return {
    why: '网站服务器在响应头里声明了 Permissions-Policy: geolocation=()，浏览器因此在「文档层面」直接禁用了定位接口：即使你已在浏览器里把本站位置权限设为「允许」，定位依然会被拒绝，也不会弹出授权框。这不是你的浏览器设置问题，改系统定位服务同样无效。',
    steps: [
      '能联系到网站维护者时，请其把服务器响应头改成 Permissions-Policy: geolocation=(self)（只允许本站同源使用定位）。',
      '维护者放开后刷新页面（F5），再点「定位」，浏览器会正常弹出授权框。',
      '现在就想用：点「手动选点」，在地图上直接点一下你的位置（坐标只在本机计算与显示，不上传、不留存）。',
      '顺手确认浏览器权限：点地址栏左侧图标 →「网站设置」→「位置」→ 允许。'
    ],
    extra: '诊断：错误码 ' + ((state.geo && state.geo.err) || 0) + '；浏览器原始提示：' + ((state.geo && state.geo.errMsg) || '（无）')
  };
  if (kind === 'file' && geoIsChromium()) return {
    why: '你是在本地文件上打开本页的（地址以 file:// 开头）。Chrome / Edge 的安全策略禁止本地文件网页读取位置，所以浏览器不会弹出定位授权框，直接返回「权限被拒绝」——这不是系统权限没开，改系统设置也没用。',
    steps: [
      '改用线上地址打开（https 才会弹授权框）：' + online,
      '或在本机起一个本地服务再打开（localhost 也算安全来源）：运行项目里的 app\\serve_local.cmd，然后访问 ' + local,
      '不想改打开方式：点「手动选点」，在地图上直接点一下你的位置（坐标只在本机计算与显示，不上传、不留存）。'
    ],
    extra: '浏览器差异：Chrome / Edge 对 file:// 页面的定位请求一律拒绝且不弹授权框；Firefox 策略不同，可点「重新申请定位」试一次。'
  };
  if (kind === 'insecure') return {
    why: geoDesktopShell()
      ? '桌面版运行在 http://tripmap.local/ 上，不是浏览器认可的安全来源，所以不会弹定位授权框，直接判定为拒绝。'
      : '当前页面通过普通 http 打开（不是 localhost，也不是 https）。浏览器只允许在安全来源下申请定位，所以不会弹授权框，直接判定为拒绝。',
    steps: [
      '换用线上地址：' + online,
      '或用本机服务打开：运行 app\\serve_local.cmd 后访问 ' + local,
      '或点「手动选点」在地图上直接指定当前位置。'
    ],
    extra: '系统层面：Windows 设置 → 隐私和安全性 → 位置 → 打开「定位服务」，并允许浏览器访问位置。'
  };
  if (perm === 'denied') return {
    why: '浏览器记住了这个网站的位置权限是「拒绝」，之后不会再弹授权框，任何定位请求都会立刻返回拒绝。要恢复必须先在浏览器里把权限改回「允许」。',
    steps: [
      '点地址栏左侧的图标（锁形 / 调谐图标）→「网站设置」→「位置」→ 改成「允许」。',
      '刷新页面（F5）后，再点顶栏「定位」，此时浏览器会重新弹出授权框，选「允许」。',
      '也可以把下面的网址复制到地址栏打开，直接检查该站点的位置权限：' + setUrl,
      '仍然不弹框时，检查系统定位服务：Windows 设置 → 隐私和安全性 → 位置 → 打开「定位服务」。',
      '不想折腾权限：点「手动选点」在地图上直接指定当前位置。'
    ],
    extra: '提示：浏览器只记录「允许 / 拒绝」两种结果，拒绝后不会自动恢复；必须由你在网站设置里手动改回允许，页面代码无法代劳。'
  };
  return {
    why: '浏览器这次没有弹出定位授权框。常见原因：地址栏左侧图标里位置被设为「阻止」、系统定位服务没开，或当前来源不被浏览器允许申请定位。',
    steps: [
      '点「重新申请定位」再试一次（若浏览器仍不弹框，看下面几条）。',
      '点地址栏左侧图标 →「网站设置」→「位置」，确认不是「阻止」。',
      'Windows 设置 → 隐私和安全性 → 位置 → 打开「定位服务」，并允许浏览器访问位置。',
      '确认打开方式：线上 https 地址或本机 localhost 地址（' + local + '）；本地文件 file:// 不会被 Chrome / Edge 授予定位。',
      '或者点「手动选点」在地图上直接指定当前位置。'
    ],
    extra: '当前定位权限状态：' + geoPermLabel(perm) + '。坐标只在本机浏览器内计算与显示，不上传、不留存。'
  };
}
async function openGeoPermGuide() {
  const dlg = document.getElementById('geoPermDlg');
  if (!dlg) return;
  geoGuideShown = true;
  try { syncGeoUI(); } catch (_) {}   // N47 round27：看过指引后按钮切回「手动选点」
  const kind = geoOriginKind();
  const perm = await geoPermState();
  const c = geoGuideContent(kind, perm, geoPolicyBlockedNow());
  const why = document.getElementById('geoPermWhy');
  const stEl = document.getElementById('geoPermState');
  const steps = document.getElementById('geoPermSteps');
  const extra = document.getElementById('geoPermExtra');
  const ua = (navigator && navigator.userAgent) || '';
  const bn = (ua.match(/(Edg|Chrome|Chromium|Firefox|Safari)\/[\d.]+/) || ['未知浏览器'])[0];
  if (why) why.textContent = c.why;
  if (stEl) stEl.textContent = '来源：' + geoOriginLabel(kind) + '　·　浏览器：' + bn + '　·　定位权限：' + geoPermLabel(perm) + (state.geo.err ? '　·　错误码：' + state.geo.err : '') + (state.geo.errMsg ? '　·　浏览器提示：' + state.geo.errMsg : '');
  if (steps) {
    steps.textContent = '';
    c.steps.forEach(t => { const li = document.createElement('li'); li.textContent = t; steps.appendChild(li); });
  }
  if (extra) extra.textContent = c.extra;
  const on = document.getElementById('geoPermOnline');
  if (on) on.style.display = (kind === 'file' || kind === 'insecure') ? '' : 'none';
  dlg.style.display = 'flex';
}
function closeGeoPermGuide() {
  const dlg = document.getElementById('geoPermDlg');
  if (dlg) dlg.style.display = 'none';
}
function openSystemLocationSettings() {
  try {
    const a = document.createElement('a');
    a.href = 'ms-settings:privacy-location';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { try { a.remove(); } catch (_) {} }, 2000);
    geoSetToast('已尝试打开 Windows「位置」设置；若没反应请手动到 设置 → 隐私和安全性 → 位置');
  } catch (_) {
    geoSetToast('请手动打开：Windows 设置 → 隐私和安全性 → 位置');
  }
}
async function copyGeoSettingsUrl() {
  const url = geoSettingsUrl();
  let ok = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) { await navigator.clipboard.writeText(url); ok = true; }
  } catch (_) {}
  if (!ok) {
    try {
      const ta = document.createElement('textarea');
      ta.value = url; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      ok = document.execCommand('copy');
      ta.remove();
    } catch (_) {}
  }
  geoSetToast(ok ? ('已复制设置网址：' + url + '（粘贴到地址栏打开）') : ('请手动复制并在地址栏打开：' + url));
}
function initGeoPermDlg() {
  const dlg = document.getElementById('geoPermDlg');
  if (!dlg || dlg.__inited) return;
  dlg.__inited = true;
  const on = (id, fn) => { const b = document.getElementById(id); if (b) b.addEventListener('click', fn); };
  on('geoPermClose', () => closeGeoPermGuide());
  on('geoPermRetry', () => { closeGeoPermGuide(); geoLocate(true); });
  on('geoPermSys', () => openSystemLocationSettings());
  on('geoPermCopy', () => copyGeoSettingsUrl());
  on('geoPermPick', () => { closeGeoPermGuide(); startGeoPick(); });
  const online = document.getElementById('geoPermOnline');
  if (online) online.addEventListener('click', () => { try { location.href = geoOnlineUrl(); } catch (_) {} });
  dlg.addEventListener('click', e => { if (e.target === dlg) closeGeoPermGuide(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && dlg.style.display === 'flex') closeGeoPermGuide(); });
}
function geoFail(status, msg, errCode, errMsg) {
  geoReqId++;
  state.geo.status = status;
  state.geo.lon = null; state.geo.lat = null; state.geo.acc = null; state.geo.ts = 0; state.geo.manual = false; state.geo.src = '';
  state.geo.err = errCode || 0;
  state.geo.errMsg = errMsg || '';
  if (status === 'denied' || status === 'policy') geoGuideShown = false;   // N47 round27/28：新的拒绝 ⇒ 下次点击先重新给出获取权限指引
  syncGeoUI();
  geoSetToast(msg || GEO_STATUS_TEXT[status] || '定位失败 · 可手动选点');
}
function geoSetToast(txt) {
  const el = document.getElementById('geoToast');
  if (!el) return;
  if (txt) { el.textContent = txt; el.classList.add('on'); }
  else { el.textContent = ''; el.classList.remove('on'); }
}
function syncGeoUI() {
  const b = document.getElementById('geoBtn');
  if (!b) return;
  const s = state.geo.status;
  const busy = (s === 'asking' || s === 'locating');
  const manual = (s === 'denied' || s === 'policy' || s === 'unavailable' || s === 'timeout');
  b.classList.toggle('busy', busy);
  b.classList.toggle('manual', manual);
  b.classList.toggle('on', s === 'ok' && state.geoOn !== false);
  b.setAttribute('aria-busy', busy ? 'true' : 'false');
  const needGuide = ((s === 'denied' || s === 'policy') && !geoGuideShown);   // N47 round27/28：被拒或被站点策略禁用且还没看过指引 ⇒ 按钮仍是「定位」，首次点击弹指引
  b.innerHTML = GEO_ICO_SVG + (needGuide ? '定位' : (manual ? '手动选点' : (busy ? '定位中…' : '定位')));
  const tEl = document.getElementById('geoToast');
  if (tEl) tEl.classList.toggle('act', s === 'denied' || s === 'policy');
  const title = state.geoPicking ? '当前为手动选点：点击地图选择当前位置（按 Esc 取消）'
    : (needGuide ? (s === 'policy' ? GEO_TITLE_POLICY : GEO_TITLE_DENIED)
      : (manual ? GEO_TITLE_MANUAL : (busy ? '正在定位当前位置…' : GEO_TITLE_DEFAULT)));
  b.title = title; b.setAttribute('aria-label', title);
}
function flyToGeo() {
  const g = state.geo;
  if (!g || g.status !== 'ok' || g.lon == null || g.lat == null) return false;
  const cam = state.cam;
  // 只飞镜头（街道级距离），不切省/市视图；俯仰、水平角、俯视锁保持原样
  cam.lon = g.lon; cam.lat = g.lat; cam.dist = GEO_FLY_DIST();
  const dur = prefersReducedMotion() ? 1 : 1100;
  camTween = { t0: performance.now(), dur,
    from: { lon: state.cur.lon, lat: state.cur.lat, dist: state.cur.dist,
            pitch: state.cur.pitch, bearing: state.cur.bearing } };
  syncTopBtn();
  return true;
}
function geoLocate(fromUser) {
  if (!geoEnabled() || state.geoOn === false) return;
  if (state.geo.status === 'asking' || state.geo.status === 'locating') return;
  if (!geoProbe()) { geoFail('unavailable', '当前浏览器不支持设备定位 · 点击「手动选点」在地图上选择当前位置'); return; }
  if (!geoContextOk()) { geoFail('unavailable', '桌面版不提供设备定位 · 点击「手动选点」在地图上选择当前位置'); return; }
  const id = ++geoReqId;
  state.geo.status = 'asking';
  state.geo.manual = false;
  state.geo.src = '';
  syncGeoUI();
  geoSetToast(GEO_STATUS_TEXT.asking);
  setTimeout(() => {
    if (id !== geoReqId || state.geo.status !== 'asking') return;
    state.geo.status = 'locating';
    syncGeoUI();
    geoSetToast(GEO_STATUS_TEXT.locating);
    let done = false, netPhase = false;
    const ok = pos => {
      if (done || id !== geoReqId) return; done = true;
      const c = pos && pos.coords;
      if (!c || !isFinite(c.longitude) || !isFinite(c.latitude)) {
        geoFail('unavailable', '定位结果无效 · 点击「手动选点」在地图上选择当前位置'); return;
      }
      state.geo.status = 'ok';
      state.geo.lon = +c.longitude; state.geo.lat = +c.latitude;
      state.geo.acc = (c.accuracy != null && isFinite(c.accuracy)) ? +c.accuracy : null;
      state.geo.ts = Date.now();
      state.geo.manual = false;
      state.geo.src = netPhase ? 'net' : 'gps';
      state.geo.err = 0;
      state.geo.errMsg = '';
      geoGuideShown = false;
      syncGeoUI();
      const accTxt = (state.geo.acc != null && isFinite(state.geo.acc)) ? (' · 精度约 ' + Math.max(1, Math.round(state.geo.acc)) + ' 米') : '';
      // N47 round29：定位只标点、不动视图 —— 不飞镜头、不缩放、不切区域/省/市视图。
      // 聚焦改由用户点击「当前位置」标记触发（flyToGeo），或用户自行拖动/缩放地图。
      geoSetToast('已定位当前位置（' + (netPhase ? '网络定位 · ' : '') + '仅本机显示' + accTxt + '）· 视图未改变');
    };
    const err = e => {
      if (done || id !== geoReqId) return;
      const code = e && e.code;
      // N47 round26：高精度（GPS / Wi-Fi）超时或不可用 ⇒ 自动回退到网络定位（低精度：IP / 基站 / Wi-Fi 粗定位）
      if (!netPhase && code !== 1) {
        netPhase = true;
        geoSetToast(GEO_STATUS_TEXT.locatingNet);
        try {
          navigator.geolocation.getCurrentPosition(ok, err, {
            enableHighAccuracy: false,
            timeout: CFG.geoNetTimeout != null ? +CFG.geoNetTimeout : 15000,
            maximumAge: CFG.geoNetMaxAge != null ? +CFG.geoNetMaxAge : 300000
          });
          return;
        } catch (_) {}
      }
      done = true;
      // N47 round28：被服务器响应头 Permissions-Policy 禁用时，浏览器同样回 code=1，
      // 但原因与「用户拒绝」不同，必须分流，否则会给出无效的「去浏览器改允许」指引。
      const policy = (code === 1) && geoPolicyBlocked(e);
      const st = policy ? 'policy' : (code === 1 ? 'denied' : (code === 3 ? 'timeout' : 'unavailable'));
      const msg = policy ? geoPolicyMessage()
        : st === 'denied' ? geoDeniedMessage()
        : st === 'timeout' ? GEO_STATUS_TEXT.timeout : GEO_STATUS_TEXT.unavailable;
      geoFail(st, msg, code, (e && e.message) || '');
      if ((st === 'denied' || st === 'policy') && fromUser) setTimeout(() => openGeoPermGuide(), 260);
    };
    try {
      navigator.geolocation.getCurrentPosition(ok, err, {
        enableHighAccuracy: true,
        timeout: CFG.geoTimeout != null ? +CFG.geoTimeout : 10000,
        maximumAge: CFG.geoMaxAge != null ? +CFG.geoMaxAge : 30000
      });
    } catch (_) { err({ code: 2 }); }
  }, 0);
}
function startGeoPick() {
  if (!geoEnabled() || state.geoOn === false) return;
  if (state.geoPicking) return;
  state.geoPicking = true;
  document.body.classList.add('geo-picking');
  try { canvas.style.cursor = 'crosshair'; } catch (_) {}
  syncGeoUI();
  geoSetToast('点击地图选择当前位置 · 按 Esc 取消');
}
function stopGeoPick() {
  if (!state.geoPicking) return;
  state.geoPicking = false;
  document.body.classList.remove('geo-picking');
  try { canvas.style.cursor = ''; } catch (_) {}
  syncGeoUI();
  if (state.geo.status !== 'ok') geoSetToast('');
}
function setGeoManual(lon, lat) {
  if (!isFinite(lon) || !isFinite(lat)) return false;
  geoReqId++;
  state.geo.status = 'ok';
  state.geo.lon = +lon; state.geo.lat = +lat;
  state.geo.acc = null; state.geo.ts = Date.now(); state.geo.manual = true; state.geo.src = 'manual';
  syncGeoUI();
  geoSetToast('已手动选点（仅本机显示）');
  return true;
}
function pickGeoAtScreen(cx, cy) {
  let g = null;
  try { g = geoAtScreen(cx, cy); } catch (_) {}
  if (!g || g.lon == null || g.lat == null || !isFinite(g.lon) || !isFinite(g.lat)) {
    geoSetToast('该位置无法选择，请点击地图范围'); return false;
  }
  return setGeoManual(g.lon, g.lat);
}
function setGeoOn(on) {
  state.geoOn = !!on;
  const cb = document.getElementById('lyGeo');
  if (cb && cb.checked !== state.geoOn) cb.checked = state.geoOn;
  if (!state.geoOn) {
    if (state.geoPicking) stopGeoPick();
    geoSetToast('');
    const mark = document.getElementById('geoMark');
    if (mark) mark.style.display = 'none';
    const out = document.getElementById('geoOut');
    if (out) out.classList.remove('on');
  }
  syncGeoUI();
}
function updateGeoLayer(w, h) {
  const mark = document.getElementById('geoMark');
  if (!mark) return;
  const outEl = document.getElementById('geoOut');
  const g = state.geo;
  const show = geoEnabled() && state.geoOn !== false && g.status === 'ok' && g.lon != null && g.lat != null;
  if (!show) {
    if (mark.style.display !== 'none') mark.style.display = 'none';
    if (outEl) outEl.classList.remove('on');
    return;
  }
  const uv = uvOfLonLat(g.lon, g.lat);
  const wp = worldOfUV(clamp(uv[0], 0, 1), clamp(uv[1], 0, 1));
  wp.x = (uv[0] - 0.5) * MW; wp.y = (0.5 - uv[1]) * MH;
  const s = screenOf({ x: wp.x, y: wp.y, z: wp.z * state.vex });
  let out = false;
  if (!isFinite(s.x) || !isFinite(s.y) || s.z >= 1 || s.x < 0 || s.y < 0 || s.x > w || s.y > h) out = true;
  if (!out && (uv[0] < 0 || uv[0] > 1 || uv[1] < 0 || uv[1] > 1)) out = true;
  if (!out && NATIONAL && state.maskOn) {
    try { if (maskAt(uv[0], uv[1]) > 0.5) out = true; } catch (_) {}
  }
  if (mark.style.display !== 'block') { mark.style.display = 'block'; mark._dirty = true; }
  mark.classList.toggle('out', out);
  if (outEl) outEl.classList.toggle('on', out);
  const lim = GEO_ACC_LIMIT();
  const ringOn = g.acc != null && isFinite(g.acc) && g.acc <= lim;
  mark.classList.toggle('has-ring', ringOn);
  const ring = mark.querySelector('.geo-ring');
  if (ring) {
    if (ringOn) {
      const ppk = h / (2 * Math.max(0.001, state.cur.dist) * Math.tan(45 * Math.PI / 360));
      const rpx = Math.max(6, (g.acc / 1000) * ppk);
      ring.style.width = (rpx * 2) + 'px';
      ring.style.height = (rpx * 2) + 'px';
      ring.style.display = 'block';
    } else {
      ring.style.display = 'none';
    }
  }
  if (!mark.__skInit) { mark.__skInit = true; mark.__skRot = ''; }
  placeLabel(mark, s.x, s.y);
}
function initGeoUI() {
  const en = geoEnabled();
  const btn = document.getElementById('geoBtn');
  const row = document.getElementById('lyGeoRow');
  const cb = document.getElementById('lyGeo');
  if (btn) btn.style.display = en ? '' : 'none';
  if (row) row.style.display = en ? '' : 'none';
  if (cb) {
    cb.checked = state.geoOn !== false;
    cb.addEventListener('change', () => setGeoOn(cb.checked));
  }
  if (btn) {
    btn.addEventListener('click', () => {
      if (!geoEnabled() || state.geoOn === false) return;
      const s = state.geo.status;
      // N47 round27：被拒且还没看过获取权限指引 ⇒ 首次点击先弹指引（讲清为什么没弹授权框 + 怎么开启）；看过之后再点 = 手动选点
      if ((s === 'denied' || s === 'policy') && !geoGuideShown) { openGeoPermGuide(); return; }
      if (s === 'denied' || s === 'policy' || s === 'unavailable' || s === 'timeout') {
        if (state.geoPicking) stopGeoPick(); else { closeGeoPermGuide(); startGeoPick(); }
      } else {
        if (state.geoPicking) { stopGeoPick(); return; }
        geoLocate(true);
      }
    });
  }
  const toastEl = document.getElementById('geoToast');
  if (toastEl) toastEl.addEventListener('click', () => { if (state.geo.status === 'denied' || state.geo.status === 'policy') openGeoPermGuide(); });
  initGeoPermDlg();
  const mark = document.getElementById('geoMark');
  if (mark) {
    mark.__skInit = true; mark.__skRot = '';
    mark.addEventListener('click', e => { e.stopPropagation(); flyToGeo(); });
    mark.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flyToGeo(); }
    });
  }
  if (en && (!geoProbe() || !geoContextOk())) {
    const msg = !geoProbe()
      ? '当前浏览器不支持设备定位 · 点击「手动选点」在地图上选择当前位置'
      : '桌面版不提供设备定位 · 点击「手动选点」在地图上选择当前位置';
    geoFail('unavailable', msg);
  } else {
    syncGeoUI();
  }
}
/* N47 round26：浏览器打开即请求一次定位权限并自动获取当前位置（GPS / 网络定位自动回退）；
   桌面版（非安全上下文）与不支持定位的环境不自动请求，走手动选点降级 */
function maybeGeoAuto() {
  if (CFG.geoAuto === false) return;
  if (!geoEnabled() || state.geoOn === false) return;
  if (!geoProbe() || !geoContextOk()) return;
  const delay = CFG.geoAutoDelay != null ? Math.max(0, +CFG.geoAutoDelay) : 400;
  setTimeout(() => {
    if (!geoEnabled() || state.geoOn === false) return;
    if (state.geo.status !== 'idle' || state.geoPicking) return;
    geoLocate(false);
  }, delay);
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
  el.style.transform = `translate3d(${tx - ox}px,${ty - oy}px,0)` + skRot(el);
}
function hideLabel(el) { if (el.style.display !== 'none') { el.style.display = 'none'; el._dirty = true; } }
// N30 五轮：手绘模式标签随机小角度倾斜 + 不规则圆角（按文字哈希取，跨帧稳定；地图模式不加任何东西）
function skHashStr(t) { let h = 2166136261; for (let i = 0; i < t.length; i++) { h ^= t.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function skLabelVars(el) {
  if (el.__skInit) return;
  el.__skInit = true;
  const h = skHashStr(el.textContent || '');
  const a = ((h % 1000) / 1000 - 0.5) * 3.2;                       // -1.6° .. +1.6°
  const r1 = 5 + (h % 7), r2 = 3 + ((h >>> 3) % 5), r3 = 7 + ((h >>> 6) % 6), r4 = 3 + ((h >>> 9) % 5);
  el.__skRot = ' rotate(' + a.toFixed(2) + 'deg)';
  el.style.setProperty('--sk-r', r1 + 'px ' + r2 + 'px ' + r3 + 'px ' + r4 + 'px / ' + r4 + 'px ' + r3 + 'px ' + r2 + 'px ' + r1 + 'px');
}
function skRot(el) { return state.mapMode === 'sketch' ? (skLabelVars(el), el.__skRot) : ''; }
// 图钉标签的候选方位：up=图钉上方（默认）down=下方 right=右侧 left=左侧（带 2 后缀 = 远一档）
function placeLabelMode(el, x, y, mode) {
  const moving = isCamMoving();
  const lw = el._w, lh = el._h;
  const far = mode.length > 1 && mode.charAt(1) === '2';
  const dir = mode.charAt(0);
  const gap = far ? 34 : (dir === 'r' || dir === 'l' ? 12 : 14);
  let ax = x, ay = y - gap, ox = Math.round(lw / 2), oy = lh;
  if (dir === 'd') { ay = y + gap; oy = 0; }
  else if (dir === 'r') { ax = x + gap; ox = 0; oy = Math.round(lh / 2); }
  else if (dir === 'l') { ax = x - gap; ox = lw; oy = Math.round(lh / 2); }
  const tx = moving ? ax : Math.round(ax), ty = moving ? ay : Math.round(ay);
  el.style.transform = `translate3d(${tx - ox}px,${ty - oy}px,0)` + skRot(el);
}
// N34：带图标标签的落位 —— 直接给标签左边框的左上角（图标中心钉在景点地面点上）
function placeLabelBox(el, left, top) {
  const moving = isCamMoving();
  const lx = moving ? left : Math.round(left), ty = moving ? top : Math.round(top);
  el.style.transform = `translate3d(${lx}px,${ty}px,0)` + skRot(el);
}
let lastTickT = 0;
function tick() {
  raf = requestAnimationFrame(tick);
  // 相机缓动按真实时间步长计算（旧写法固定每帧 0.14，低帧率环境下飞行/「全景」回位会被拖慢到十几秒）；
  // 9/s 的指数收敛在 60fps 下每帧 k≈0.14，与旧手感一致；单步上限 0.25s 防切后台后瞬移。
  const nowT = performance.now();
  const dt = lastTickT ? Math.min(0.25, Math.max(0.001, (nowT - lastTickT) / 1000)) : 1 / 60;
  lastTickT = nowT;
  const c = state.cur, t = state.cam, k = 1 - Math.exp(-9 * dt);
  if (camTween) {
    // R3：区域切换补间（easeInOutCubic，dist 按对数插值保持缩放观感均匀）
    const p = clamp((nowT - camTween.t0) / camTween.dur, 0, 1), e = easeInOutCubic(p), f = camTween.from;
    c.lon = lerp(f.lon, t.lon, e); c.lat = lerp(f.lat, t.lat, e);
    c.bearing = lerp(f.bearing, t.bearing, e); c.pitch = lerp(f.pitch, t.pitch, e);
    c.dist = Math.exp(lerp(Math.log(f.dist), Math.log(t.dist), e));
    if (p >= 1) {
      c.lon = t.lon; c.lat = t.lat; c.bearing = t.bearing; c.pitch = t.pitch; c.dist = t.dist;
      camTween = null;
    }
  } else {
    c.lon = lerp(c.lon, t.lon, k);
    c.lat = lerp(c.lat, t.lat, k);
    c.bearing = lerp(c.bearing, t.bearing, k);
    c.pitch = lerp(c.pitch, t.pitch, k);
    c.dist = Math.exp(lerp(Math.log(c.dist), Math.log(t.dist), k));
  }
  if (maskTween) {
    const p = clamp((nowT - maskTween.t0) / maskTween.dur, 0, 1);
    uni.uMaskMix.value = easeInOutCubic(p);
    if (p >= 1) setMaskInstant();
  }
  updateCamera();

  const dist = c.dist;
  // N20：港澳视图 —— 镜头放大到视图默认距离 × RANK_ALL_FACTOR 以内 ⇒ 自动显示全部景点；缩回全景 ⇒ 收窄回所选榜单
  if (NATIONAL && state.rankProv) {
    const all = state.viewDist > 0 && dist <= state.viewDist * RANK_ALL_FACTOR;
    if (all !== state.rankZoomAll) {
      state.rankZoomAll = all;
      applyFilters(true);
      updateStat();
      updateRankUI();
    }
  }
  const [w, h] = syncViewSize();
  syncTopBtn();
  syncZoomBtn();
  // 1) 边界 / 山峰标签：先算屏幕位置，它们的占位框要参与图钉标签避让
  const isoBoxes = [];
  // N2 山系层：当前视图省份集合（全国视图 / 无 filter.provinces 时为 null = 不过滤省份）
  const vf = NATIONAL && state.viewFilter && Array.isArray(state.viewFilter.provinces) && state.viewFilter.provinces.length
    ? state.viewFilter.provinces : null;
  const RangeGate = CFG.rangeGate || [0, 1e9, 3600, 1500];
  const PeakLabelGate = CFG.peakLabelGate || 3000;
  // 显示并实测：返回 [x0, y0, x1, y1]（与 placeLabel 的 translate(-w/2, -h) 口径一致）
  const isoMeasure = l => {
    l.el.style.display = 'block';
    placeLabel(l.el, l.sx, l.sy - 12);
    const ew = l.el._w || isoHalfWidth(l) * 2, eh = l.el._h || 16;
    return [l.sx - ew / 2, l.sy - 12 - eh, l.sx + ew / 2, l.sy - 12];
  };
  const boxesOverlap = (a, b, pad) => !(a[2] + pad < b[0] || b[2] + pad < a[0] || a[3] + pad < b[1] || b[3] + pad < a[1]);
  isoLabels.forEach(l => {
    const wp = l.world;
    const s = screenOf({ x: wp.x, y: wp.y, z: wp.z * state.vex + 0.4 });
    let vis = s.z < 1 && s.x > -70 && s.x < w + 70 && s.y > -30 && s.y < h + 30;
    // 2026-12-18 需求 2（r91）：山名标签可单独关掉（海拔标签 lbl.peak 不受影响）
    if (l.kind === 'peakname' && !state.peakNameOn) vis = false;
    if (vis && NATIONAL) {
      if (l.range) {
        // N2 山系层：当前视图省份过滤 + 遮罩（所选区域外不显） + 缩放门控（rank 1 全国级 / 2 省级 / 3 地方级）
        const rg = l.range;
        if (vf && rg.provs.length && !rg.provs.some(p => vf.indexOf(p) >= 0)) vis = false;
        else if (state.maskOn && maskAt(l.uv[0], l.uv[1]) > 0.5) vis = false;
        else if (dist > (RangeGate[rg.rank] != null ? RangeGate[rg.rank] : 3200)) vis = false;
      } else if (l.peakname) {
        // N2：山区景区山名 —— 全国总览（dist > peakLabelGate）不显；推近到省视图按当前视图省份 + 遮罩显示
        if (dist > PeakLabelGate) vis = false;
        else if (vf && l.prov && vf.indexOf(l.prov) < 0) vis = false;
        else if (state.maskOn && maskAt(l.uv[0], l.uv[1]) > 0.5) vis = false;
      } else if (l.uv) {
        // N32：海拔 / 边缘名等其余 iso 标签同样受遮罩约束 —— 当前省 / 地市之外不显示
        if (state.maskOn && maskAt(l.uv[0], l.uv[1]) > 0.5) vis = false;
      }
    }
    if (vis && state.overview) vis = false;   // R1：全国概览不显示山系 / 山名 / 海拔等 iso 标签
    l.sx = s.x; l.sy = s.y; l.vis = vis;
    if (vis && NATIONAL) return;                    // 全国模式：延后到避让阶段统一落位
    if (vis) {
      l.el.style.display = 'block'; placeLabel(l.el, s.x, s.y - 12);
      const hw = isoHalfWidth(l);
      isoBoxes.push([s.x - hw, s.y - 28, s.x + hw, s.y - 4]);
    } else hideLabel(l.el);
  });
  if (NATIONAL) {
    // N2 全国模式避让：山系按 rank 升序占位（全国级优先），后到的山系与已占位山系重叠（边距 4px）则让位；
    // 山名（山区景区）与已占位山系重叠（边距 2px）则让位给山系。
    const rangeBoxes = [];
    isoLabels.filter(l => l.vis && l.range)
      .sort((a, b) => a.range.rank - b.range.rank || a.sy - b.sy || a.sx - b.sx)
      .forEach(l => {
        const box = isoMeasure(l);
        if (rangeBoxes.some(b => boxesOverlap(box, b, 4))) { l.vis = false; hideLabel(l.el); return; }
        l._box = box; rangeBoxes.push(box);
        const hw = isoHalfWidth(l);
        isoBoxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
      });
    isoLabels.forEach(l => {
      if (!l.vis || l.range) return;
      if (l.kind === 'peakname' && rangeBoxes.length) {
        const box = isoMeasure(l);
        if (rangeBoxes.some(b => boxesOverlap(box, b, 2))) { l.vis = false; hideLabel(l.el); return; }
        l._box = box;
      } else {
        l.el.style.display = 'block'; placeLabel(l.el, l.sx, l.sy - 12);
      }
      const hw = isoHalfWidth(l);
      isoBoxes.push([l.sx - hw, l.sy - 28, l.sx + hw, l.sy - 4]);
    });
  }
  // 2) 图钉：算屏幕位置 → 标签避让。旧做法按镜头距离整层隐藏（zoomGate：B<520 / C<330 / D<235），
  //    全景下只剩 A 层 15 个名称，安徽的景点全是 D 层 ⇒ 一个名称都不显示。
  //    现在所有层级都参与，按「当前站 > A>B>C>D > 车程近」优先占位；原位冲突时依次试 上/下/右/左，
  //    四个方位都被占才隐藏 —— 推近镜头后标签自然散开、全部露出。
  // 2) 图钉：按「当前站 > 5A > 4A > 3A > 2A > 1A/未评级 > 层级 > 车程近」排序后依次占位。
  //    · 等级闸门：5A/4A 任何距离都显示；3A 及以下要镜头推近到 LV_GATE 以内才出现（渐进显示）；
  //    · 遮挡避让：后占位的图钉若与已占位图钉的屏幕圆重叠，则整根隐藏 —— 密度高时自然只留下高等级。
  //    推近镜头后图钉在屏幕上散开，被挡住的低等级景区会陆续补出来。
  const cand = [];
  const pinBoxes = [];
  const lvRank = s => (s.level === '5A' ? 0 : s.level === '4A' ? 1 : s.level === '3A' ? 2 : s.level === '2A' ? 3 : s.level === '1A' ? 4 : 5);
  const LV_GATE = state.gateNow;   // N23：按视图默认距离动态缩放的等级闸门
  const LV_Z = [500, 400, 300, 200, 150, 100];      // 需求 5：名称图层按等级排序（5A 最高，未评级最低）
  const tierRank = t => (t === 'A' ? 0 : t === 'B' ? 1 : t === 'C' ? 2 : t === 'D' ? 3 : 9);
  if (state.overview) {
    // R1：全国概览不显示景区图钉与标签 —— 只隐藏一次，此后跳过排序 / 逐项遍历 / 标签避让
    if (!overviewPinsHidden) {
      pins.forEach(p => { p.g.visible = false; hideLabel(p.label); p.screen.vis = false; p.lbox = null; p.lmode = null; });
      if (pinGroup.parent) scene.remove(pinGroup);
      overviewPinsHidden = true;
    }
  } else {
    if (overviewPinsHidden) { overviewPinsHidden = false; scene.add(pinGroup); }
    const ordered = orderedPins(lvRank, tierRank);
    ordered.forEach(p => {
      const hide = () => { p.g.visible = false; hideLabel(p.label); p.screen.vis = false; p.lbox = null; p.lmode = null; };
      if (p.hidden || p.forceHidden || dist > LV_GATE[lvRank(p.spot)]) return hide();
    const wp = p.g.position;
    const hz = wp.z + p.tier.height * (dist / 150);
    const s = screenOf({ x: wp.x, y: wp.y, z: hz });
    const vis = s.z < 1 && s.x > -80 && s.x < w + 80 && s.y > -40 && s.y < h + 40;
    p.screen.x = s.x; p.screen.y = s.y;
    if (!vis) return hide();
    const hr = 0.30 * (p.lv ? p.lv.head : 1);
    const s2 = screenOf({ x: wp.x + hr, y: wp.y, z: hz });
    const r = Math.min(40, Math.max(4, Math.abs(s2.x - s.x)));
    // N28：地市视图默认显示本市全部景点 —— 不做图钉互相遮挡剔除（仅保留屏幕外剔除）
    if (!state.cityView) {
      for (let k = 0; k < pinBoxes.length; k++) {
        const o = pinBoxes[k], dx = s.x - o[0], dy = s.y - o[1], rr = (r + o[2]) * 1.1;
        if (dx * dx + dy * dy < rr * rr) return hide();
      }
    }
      // N31：地市视图下 5A 景点用手绘图标替代原图钉（head/cone 隐藏，地面环保留）
    pinBoxes.push([s.x, s.y, r, p]);   // N34：带上 pin 引用 —— 带图标的景点 3D 图钉已隐藏，占位圆作废
      p.g.visible = true; p.screen.vis = true;
      cand.push(p);
    });
  }
  updateSpotIcons();                 // N31：5A 手绘图标图层逐帧更新
  // 名称闸门：镜头没放大时只显示等级徽标（4A/3A…），推近到一定倍数后才显示景区名称，
  // 免得几百个名称标签把地图糊住；等级越高，名称出现得越早。
  const NAME_GATE = state.nameGateNow;   // N23：与 LV_GATE 同步，放出的景点同时显示名称
  cand.forEach(p => {                                   // 先量尺寸（必须 display:block 才量得到）
    const el = p.label, act = p.spot.id === state.active;
    const nameOn = act || dist <= NAME_GATE[lvRank(p.spot)];
    el.classList.toggle('act', act);
    el.classList.toggle('tiny', !act && dist > 300);
    el.classList.toggle('lvlonly', !nameOn && !!p.lv);
    el.classList.remove('icononly');                    // N34：先恢复成完整标签再量尺寸（降级态是上一帧留下的）
    // N35：没有手绘图标的标签不保留「文字在左」的翻转态（翻转只对图标芯片有意义）
    if (!p.iconOn && el.classList.contains('flip')) { el.classList.remove('flip'); el._dirty = true; }
    el.style.zIndex = act ? 900 : LV_Z[lvRank(p.spot)];   // 需求 5；悬停由 CSS !important 压过本行（需求 6）
    p.hideLbl = !nameOn && !p.lv;      // 无等级徽标 + 名称隐藏 = 空标签，直接不显示
    if (p.hideLbl) { hideLabel(el); return; }
    // N34：显示态清掉内联 display，交给 CSS 决定布局 —— 内联 block 会压过 .lbl.hascr{display:flex}，
    //   图标与文字就会上下堆叠（芯片变高、图标圆心偏高 ⇒ 放大时看起来在漂）。
    el.style.display = '';
    if (el._dirty || el._cls !== el.className) {
      el._cls = el.className; el._dirty = false;
      el._w = el.offsetWidth; el._h = el.offsetHeight;
    }
    // N34：量出图标在芯片内的真实偏移 —— 有了它，落位时钉住的是「图标圆心」而不是「芯片中心」，
    //   图标就精确落在景点地面点上，缩放时既不漂、也不会因芯片形态变化而跳。
    if (p.iconOn) {
      const ic = el.querySelector('img.spoticon');
      if (ic && ic.offsetWidth > 0) {
        const cs = getComputedStyle(el);
        p.iconDx = parseFloat(cs.borderLeftWidth) + ic.offsetLeft + ic.offsetWidth / 2;
        p.iconDy = parseFloat(cs.borderTopWidth) + ic.offsetTop + ic.offsetHeight / 2;
      } else { p.iconDx = iconOffX(); p.iconDy = (el._h || 0) / 2; }
    }
  });
  // N34：图标标签（图标 + 文字合成一体）只避让「已放好的标签 + 山名 / 水系注记」，
  //   不避让 3D 图钉的占位圆 —— 否则密集地市视图里图标标签永远放不下、只剩裸图标。
  const boxes = isoBoxes.slice();
  // N35：景点图标标签（图标 + 名称）不再避让山名 / 边界注记 ——
  //   密集地市里注记框会把景点名整块挤没、景点名直接看不见（N34 §7-1 的真实根因）。
  //   景点名是用户主动找的核心信息，优先级高于辅助注记；
  //   普通地名标签仍然避让注记（boxes 不变），注记框的其它行为一律不动。
  const boxesI = [];
  pinBoxes.forEach(b => {
    if (b[3] && b[3].iconOn) return;                    // 带图标的景点：3D 图钉已隐藏，占位圆作废
    boxes.push([b[0] - b[2], b[1] - b[2], b[0] + b[2], b[1] + b[2]]);
  });
  const LBL_GAP = 2;
  const clashOf = (b, list) => {
    // N34：修正轴向错配 —— 旧代码拿候选框的 x 去比别的框的 y、拿 y 去比 x，
    //   导致避让基本失效（密集地市里一堆标签互相叠着，图标也会被压住）。
    //   现在四个框统一是 [x1, y1, x2, y2]，按同轴比较。
    for (let k = 0; k < list.length; k++) {
      const o = list[k];
      if (b[3] + LBL_GAP > o[0] && b[1] - LBL_GAP < o[2] && b[4] + LBL_GAP > o[1] && b[2] - LBL_GAP < o[3]) return true;
    }
    return false;
  };
  // N35：第二轮名单 —— 第一轮（近档四个方位）放不下的普通标签
  const retry = [];
  cand.forEach(p => {
    if (p.hideLbl) return;
    const el = p.label;
    let lw = el._w, lh = el._h;
    const iconOn = !!(p.iconOn && p.iconAnchor);
    // N34：带图标的标签锚在「景点地面点」而不是图钉顶 ⇒ 图标不会随缩放上下漂移
    const x = iconOn ? p.iconAnchor.x : p.screen.x;
    const y = iconOn ? p.iconAnchor.y : p.screen.y;
    // N34：用实测的「图标圆心在芯片内的偏移」把图标圆心钉在地面点上（而不是钉芯片中心）——
    //   芯片形态变化（完整 ↔ 只留图标）时偏移才不会跳。
    let idx = 0, idy = 0;
    let hit = null;
    if (iconOn) {
      // N35：图标标签有两个候选方位 —— 「文字在右」与「文字在左」。两种情况图标圆心都钉在景点地面点上，
      //   区别只是文字往哪边展开；密集区右边被占时往左展开 ⇒ 更多「图标+名称」完整芯片、更少降级成 icononly。
      //   翻转用 CSS flex-direction:row-reverse 实现 ⇒ 图标在 DOM 里仍是首子元素（n34 I3 判据不破）；
      //   两种方位下图标圆心都落在地面点上 ⇒ 缩放漂移判据（I6）也不受影响。
      for (let vi = 0; vi < 2 && !hit; vi++) {
        const flip = vi === 1;
        if (el.classList.contains('flip') !== flip) { el.classList.toggle('flip', flip); el._dirty = true; }
        if (el._dirty || el._cls !== el.className) {
          el._cls = el.className; el._dirty = false;
          el._w = el.offsetWidth; el._h = el.offsetHeight;
          const ic = el.querySelector('img.spoticon');
          if (ic && ic.offsetWidth > 0) {
            const cs = getComputedStyle(el);
            p.iconDx = parseFloat(cs.borderLeftWidth) + ic.offsetLeft + ic.offsetWidth / 2;
            p.iconDy = parseFloat(cs.borderTopWidth) + ic.offsetTop + ic.offsetHeight / 2;
          } else { p.iconDx = iconOffX(); p.iconDy = (el._h || 0) / 2; }
        }
        lw = el._w; lh = el._h;
        idx = p.iconDx !== undefined ? p.iconDx : iconOffX();
        idy = p.iconDy !== undefined ? p.iconDy : (lh || 0) / 2;
        const b = ['icon' + (flip ? 'L' : 'R'), x - idx, y - idy, x - idx + lw, y - idy + lh];
        if (!clashOf(b, boxesI)) hit = b;
      }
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
        el.classList.remove('flip');        // N35：只留图标时方向无意义 ⇒ 复位，避免残留翻转态
        el.classList.add('icononly');
        el._cls = el.className; el._dirty = false;
        el._w = el.offsetWidth; el._h = el.offsetHeight;
        const bw = el._w, bh = el._h;
        // 降级成「只留图标」后内边距变了 ⇒ 图标偏移重新量一次，圆心仍钉在地面点上
        const ic2 = el.querySelector('img.spoticon');
        if (ic2 && ic2.offsetWidth > 0) {
          const cs2 = getComputedStyle(el);
          idx = parseFloat(cs2.borderLeftWidth) + ic2.offsetLeft + ic2.offsetWidth / 2;
          idy = parseFloat(cs2.borderTopWidth) + ic2.offsetTop + ic2.offsetHeight / 2;
        }
        const b = [x - idx, y - idy, x - idx + bw, y - idy + bh];
        p.lbox = [b[0], b[1], b[2], b[3]]; p.lmode = 'icononly';
        boxes.push(p.lbox); boxesI.push(p.lbox);
        el.style.display = '';
        el.style.opacity = p.spot.id === state.active ? '1' : '0.92';
        // N35：降级芯片的旋转中心同样钉在图标圆心 ⇒ 手绘随机小角度倾斜不再把图标带偏
        el.style.transformOrigin = idx + 'px ' + idy + 'px';
        placeLabelBox(el, b[0], b[1]);
        return;
      }
      // N35：近档四个方位全被占 ⇒ 收进「第二轮」名单（远一档再试一次），第二轮仍失败才隐藏
      retry.push(p);
      hideLabel(el); p.lbox = null; p.lmode = null; return;
    }
    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];
    boxes.push(p.lbox); boxesI.push(p.lbox);
    el.style.display = '';
    el.style.opacity = p.spot.id === state.active ? '1' : '0.92';
    if (iconOn) {
      // N35：手绘模式标签带随机小角度倾斜，旋转中心原本在芯片中心 ⇒ 会把离心的图标甩出去约 1px。
      //   把 transform-origin 钉在图标圆心上 ⇒ 倾斜只发生在文字上，图标圆心严丝合缝钉在地面点。
      el.style.transformOrigin = idx + 'px ' + idy + 'px';
      placeLabelBox(el, hit[1], hit[2]);
    }
    else { el.style.transformOrigin = ''; placeLabelMode(el, x, y, hit[0]); }
  });
  // N35：第二轮 —— 第一轮（近档四个方位）放不下的普通标签再试「远一档」四个方位，
  //   密集区因此能多放下几个地名标签（缓解 N34 修好标签避让后「可读标签变稀」）。
  //   远档标签不许压住手绘景点图标（图标优先于普通地名 ⇒ 同屏图标数量不受影响）。
  const iconBoxes = [];
  pins.forEach(p => {
    if (!p.iconOn || !p.iconAnchor) return;
    iconBoxes.push([p.iconAnchor.x - SPOT_ICON_PX / 2, p.iconAnchor.y - SPOT_ICON_PX / 2,
                    p.iconAnchor.x + SPOT_ICON_PX / 2, p.iconAnchor.y + SPOT_ICON_PX / 2]);
  });
  const clashIcon = (b) => {
    for (let i = 0; i < iconBoxes.length; i++) {
      const o = iconBoxes[i];
      if (b[3] > o[0] && b[1] < o[2] && b[4] > o[1] && b[2] < o[3]) return true;
    }
    return false;
  };
  retry.forEach(p => {
    const el = p.label, lw = el._w, lh = el._h;
    const x = p.screen.x, y = p.screen.y;
    const tries = [
      ['up2',    x - lw / 2,  y - 34 - lh, x + lw / 2,  y - 34],
      ['down2',  x - lw / 2,  y + 34,      x + lw / 2,  y + 34 + lh],
      ['right2', x + 34,      y - lh / 2,  x + 34 + lw, y + lh / 2],
      ['left2',  x - 34 - lw, y - lh / 2,  x - 34,      y + lh / 2]
    ];
    let hit = null;
    for (let i = 0; i < tries.length && !hit; i++) {
      const b = tries[i];
      if (!clashOf(b, boxes) && !clashIcon(b)) hit = b;
    }
    if (!hit) { hideLabel(el); p.lbox = null; p.lmode = null; return; }
    p.lbox = [hit[1], hit[2], hit[3], hit[4]]; p.lmode = hit[0];
    boxes.push(p.lbox); boxesI.push(p.lbox);
    el.style.display = '';
    el.style.opacity = p.spot.id === state.active ? '1' : '0.92';
    el.style.transformOrigin = '';           // N35：远档标签没有图标 ⇒ 复位旋转中心（否则会绕着上一帧的图标圆心转）
    placeLabelMode(el, x, y, hit[0]);
  });
  // 3) 高亮：仅当前站发光（全国全景图钉组已隐藏，跳过整表遍历）
  const pulse = 0.5 + 0.5 * Math.sin(performance.now() / 380);
  if (!state.overview) pins.forEach(p => {
    const on = p.spot.id === state.active, lv = p.lv;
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
  roadUni.uRoadW.value = 0.0012 * dist;          // 旧公式，已不参与着色，仅留作探针新旧对照
  roadUni.uLift.value = 0.0015 * dist;
  roadUni.uPxScale.value = renderer.domElement.height / (2 * Math.tan(camera.fov * Math.PI / 360));
  uni.uPixRatio.value = renderer.getPixelRatio();   // N33：河道线宽按 CSS px 定，高分屏不糊
  // 屏幕空间挤出需要绘图缓冲尺寸（设备像素）
  roadUni.uViewport.value.set(renderer.domElement.width, renderer.domElement.height);
  // 线宽：按 CSS 像素定（乘像素比，高分屏不变细），并随镜头距离收放 —— 全景用细线，避免把底图盖成一张网；
  // 推近后逐渐加粗到设计线宽。高速在半宽 ≥ 约 2 px 后才显出双线（全景线太细，双线读不出来）。
  const roadZoom = clamp(ROAD_ZOOM_MIN + (1 - ROAD_ZOOM_MIN) * (ROAD_ZOOM_FAR - dist) / (ROAD_ZOOM_FAR - ROAD_ZOOM_NEAR),
                         ROAD_ZOOM_MIN, 1);
  const roadPx = ROAD_MIN_HALF_PX * renderer.getPixelRatio() * roadZoom;
  const hwFloor = ROAD_MIN_HALF_PX_FLOOR * renderer.getPixelRatio();
  // N34：手绘路网的纸色晕圈宽度（设备像素）—— 只在手绘模式开启；其余模式 uHalo=0 ⇒ 像素零改动
  const haloPx = state.mapMode === 'sketch'
    ? Math.max(0.7, SKETCH_ROAD_HALO_PX * roadZoom) * renderer.getPixelRatio() : 0;
  roadMatList.forEach(m => {
    const u = m.uniforms;
    if (u.uHaloPx) { u.uHaloPx.value = haloPx; u.uHalo.value = haloPx > 0 ? 1 : 0; }
  });
  roadMeshes.forEach(r => {
    const u = r.mesh.material.uniforms, st = roadStyleOf(r.cls);
    const fade = (roadClassOn[r.cls] === false ? 0 : 1) * roadLodFade(r.cls, dist);
    roadFadeNow[r.cls] = fade;
    r.mesh.visible = fade > 0.004;        // 分级隐藏时整块不提交绘制，省填充率
    u.uFade.value = fade;
    const w = Math.max(st.w, hwFloor / roadPx);   // 半宽下限：亚像素线会被光栅化成断点
    u.uW.value = w;
    u.uRoadPx.value = roadPx;
    u.uDouble.value = st.double ? clamp((w * roadPx - 1.7) / 0.5, 0, 1) : 0;
  });
  // N11：铁路图层（独立分组，无 LOD 分级；线宽与公路同一套屏幕空间参数）
  railFadeNow = state.railOn ? 1 : 0;
  railMeshes.forEach(r => {
    const u = r.mesh.material.uniforms, st = roadStyleOf(r.cls) || { w: 1 };
    r.mesh.visible = railFadeNow > 0.004;
    u.uFade.value = railFadeNow;
    const w = Math.max(st.w, hwFloor / roadPx);
    u.uW.value = w;
    u.uRoadPx.value = roadPx;
    u.uDouble.value = st.double ? clamp((w * roadPx - 1.7) / 0.5, 0, 1) : 0;
  });
  // N19：港澳局部详细路网（无 LOD，港澳视图内常显；已加载后隐藏全国概览路网，避免粗线与详细街道重叠）
  const hkmoShow = state.roadOn && state.hkmoDetail && hkmoRoadMeshes.length > 0;
  if (state.hkmoDetail && hkmoRoadMeshes.length) roadGroup.visible = false;
  hkmoRoadGroup.visible = hkmoShow;
  hkmoRoadMeshes.forEach(r => {
    const u = r.mesh.material.uniforms, st = roadStyleOf(r.cls);
    r.mesh.visible = hkmoShow && roadClassOn[r.cls] !== false && !(state.mapMode === 'sketch' && SKETCH_ROAD_HIDE[r.cls]);
    u.uFade.value = 1;
    const w = Math.max(st.w, hwFloor / roadPx);
    u.uW.value = w;
    u.uRoadPx.value = roadPx;
    u.uDouble.value = st.double ? clamp((w * roadPx - 1.7) / 0.5, 0, 1) : 0;
  });
  // N20：徒步路线图层（麦理浩径；独立分组，仅在拥有路线数据的省份视图内显示；选中对应景点时加粗高亮）
  const trailShow = state.trailOn && trailMeshes.length > 0 && !!currentView && trailProvs.has(currentView.code);
  trailGroup.visible = trailShow;
  trailMeshes.forEach(r => {
    const u = r.mesh.material.uniforms, st = ROAD_STYLE.trail;
    const hot = !!state.active && r.spotId === state.active;
    r.mesh.visible = trailShow;
    u.uFade.value = 1;
    const w = Math.max(st.w * (hot ? 1.8 : 1), hwFloor / roadPx);
    u.uW.value = w;
    u.uRoadPx.value = roadPx;
    u.uDouble.value = st.double ? clamp((w * roadPx - 1.7) / 0.5, 0, 1) : 0;
  });
  // N10：未建网格的等级（县道分片尚未加载）也给出本帧 fade；进入县道淡入距离且高速分片已就绪时按需拉取 roads_low.js
  ((ROADS_META && ROADS_META.classes) || []).forEach(cls => {
    if (roadMeshes.some(r => r.cls === cls)) return;
    roadFadeNow[cls] = (roadClassOn[cls] === false ? 0 : 1) * roadLodFade(cls, dist);
  });
  if (!ROADS_LOW && !roadsLowLoading && ROADS && ROADS.data && state.roadOn && roadClassOn.secondary !== false &&
      roadLodFade('secondary', dist) > 0.004) ensureRoadsLow();
  drawPlaces(w, h);
  drawProvinces(w, h);
  drawCities(w, h);                      // N27：省级视图地市边界 / 悬停高亮 / 地市注记
  drawSouthSea(w, h);                    // N22：南海诸岛 / 九段线（屏幕空间 2D，不读遮罩）
  dedupeLabels(cand);                     // r92 需求 1：同屏重复的景区名只保留一个
  layoutWaterLabels(w, h);
  drawRoadLabels(w, h);
  drawRailLabels(w, h);
  drawSouthSeaInset();                  // N22：右下角南海诸岛插图（全国总览时显示）
  updateGeoLayer(w, h);                 // N47：设备定位标记（每帧屏幕投影 + 越界变暗）
  renderer.render(scene, camera);
}
/* ---------- r92 需求 1：景区重复 —— 同屏同名 / 近名标签只保留一个 ----------
   背景（build/_r92_dup_labels.txt 实测）：全景视角下「完全重名」的可见标签 62 组，
   例：普陀山 x5、天目山 x5、九华山 x4、茅山 x4、平山 x4、佘山 x3、黄山 x3、朱家尖 x3。
   两个来源：① 同一景区本身有多条 POI（普陀山 3 条：舟山普陀山 / 舟山普陀区普陀山风景旅游区 / 普陀山风景旅游区）；
   ② 同一处既有图钉标签、又有山名标签（山名标签文字 = 图钉标签文字）。
   判定：文字完全相同 ⇒ 地理 ≤ DUP_KM_SAME(8 km) 且屏幕 ≤ DUP_PX(60 px) 视为同一处；
        文字含短名（「朱家尖」⊃「朱家尖白山」）⇒ 收紧到 DUP_KM_SUB(2 km)。
   优先级：山名标签 > 图钉标签；图钉之间沿用既有「等级 → 层级 → 车程」优先级（cand 的顺序）。
   执行时机：drawPlaces() 之后 —— 此时山名标签是否因让位省/市注记而被隐藏已是最终状态；
   且**不回收占位框** ⇒ 省/市/县/镇注记的落位与数量不受影响（门禁不漂移）。 */
const DUP_PX = 60, DUP_M_SAME = 8000, DUP_M_NEAR = 2500, DUP_M_SUB = 2000;   // 屏幕 px / 世界米（worldOfUV 的单位是米）
const dupStats = { total: 0, hidden: 0, kept: 0, groups: 0 };
function dedupeLabels(orderedPins) {
  const cands = [];
  isoLabels.forEach(l => {
    if (l.kind !== 'peakname' || !l.vis) return;
    if (l.el.style.display === 'none') return;
    const t = (l.el.textContent || '').trim();
    if (!t) return;
    cands.push({ t, sx: l.sx, sy: l.sy, wx: l.world.x, wy: l.world.y, el: l.el, rank: 0 });
  });
  (orderedPins || []).forEach(p => {
    const el = p.label;
    if (!el || el.style.display === 'none' || !p.screen.vis || !p.lbox) return;
    const nm = el.querySelector('.nm');
    const t = ((nm || el).textContent || '').trim();
    if (!t) return;
    cands.push({ t, sx: p.screen.x, sy: p.screen.y, wx: p.g.position.x, wy: p.g.position.y, el, rank: 1 });
  });
  cands.sort((a, b) => a.rank - b.rank);          // 山名标签先占位
  const kept = [];
  const dupTexts = {};                    // 文本 → 被隐藏个数（统计“消掉了几个重名组”）
  let hidden = 0;
  cands.forEach(c => {
    let dup = false;
    for (const k of kept) {
      const same = k.t === c.t;
      const sub = k.t.length >= 2 && c.t.length >= 2 &&
                  (c.t.indexOf(k.t) >= 0 || k.t.indexOf(c.t) >= 0) && k.t !== c.t;
      if (!same && !sub) continue;
      const m = Math.hypot(k.wx - c.wx, k.wy - c.wy);           // 世界坐标单位＝米
      if (same) {
        // 完全同名：≤2.5 km 判「同一处的两条 POI」（南禅寺 89 m / 龙游石窟 272 m / 桃花岛 2.05 km）
        //   ⇒ 跨任何缩放层级都只留一个名字；
        // 否则要求「屏幕重叠（≤60 px）且 ≤8 km」才判视觉重复（同名但异地的不动）。
        if (m > DUP_M_SAME) continue;
        if (m > DUP_M_NEAR &&
            (Math.abs(k.sx - c.sx) > DUP_PX || Math.abs(k.sy - c.sy) > DUP_PX)) continue;
      } else {
        // 互为子串（「朱家尖」⊃「朱家尖白山」）：收紧到屏幕 ≤60 px 且 ≤2 km。
        if (Math.abs(k.sx - c.sx) > DUP_PX || Math.abs(k.sy - c.sy) > DUP_PX) continue;
        if (m > DUP_M_SUB) continue;
      }
      dup = true; break;
    }
    if (dup) { c.el.style.display = 'none'; hidden++; dupTexts[c.t] = (dupTexts[c.t] || 0) + 1; }
    else kept.push(c);
  });
  dupStats.total = cands.length;
  dupStats.hidden = hidden;
  dupStats.kept = kept.length;
  dupStats.groups = Object.keys(dupTexts).length;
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
/* 海域渐变场（make_sea.py → sea.png）：R = 海域标记，G = 浅蓝程度 0..1。
   图幅与底图图集完全一致，第 0 行 = 北；DataTexture 不翻转，可直接喂 ImageData。 */
async function loadSeaField() {
  const url = window.__SEA;
  if (!url) return;                       // 没注入就保持 null：着色器采样到全 0，海域着色自动关闭
  try {
    const im = await loadImage(url);
    const c = document.createElement('canvas');
    c.width = im.naturalWidth; c.height = im.naturalHeight;
    const g = c.getContext('2d');
    g.drawImage(im, 0, 0);
    const id = g.getImageData(0, 0, c.width, c.height);
    const t = new THREE.DataTexture(new Uint8Array(id.data.buffer), c.width, c.height,
                                    THREE.RGBAFormat, THREE.UnsignedByteType);
    t.minFilter = t.magFilter = THREE.LinearFilter;
    t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping;
    t.needsUpdate = true;
    uni.uSea.value = t;
    seaState = { data: id.data, W: c.width, H: c.height };
  } catch (e) {
    console.warn('sea field load failed:', e);
  }
}
/* ---------- 全景视角（默认视角与「全景」按钮共用） ---------- */
// 2026-12-13h：图幅南界下推 3 行后板子更高，中心需南移、镜头需拉远，
// 否则 5 小时范围的南缘（丽水 27.43°）会被视口底边切掉。
/* PANO_DLAT / PANO_DIST / PANO_PITCH / panoramaView() 已上移到「视角常量」块（defaultView() 要用）。 */
async function boot() {
  onResize();
  await applyBaseTexture(true);
  await loadSeaField();

  const eRaw = ELEV_RAW;
  const dt = new THREE.DataTexture(eRaw, GW, GH, THREE.RedFormat, THREE.UnsignedByteType);
  dt.minFilter = dt.magFilter = THREE.LinearFilter;
  dt.wrapS = dt.wrapT = THREE.ClampToEdgeWrapping;
  dt.needsUpdate = true;
  uni.uElev.value = dt;

  buildTerrain();
  buildPins();
  buildLabels();
  let maskInfo;
  let bootHash = null;
  if (NATIONAL) {
    // 全国统一图：先装配区域下拉，再按 hash（或默认「全国」）应用首个视图（遮罩 + 相机定位）
    initNationalUI();
    const hv0 = parseViewHash();
    bootHash = hv0;                       // 原始 hash（applyView 重写前）——供后续 /spot= 深链使用
    maskInfo = applyView(hv0 ? hv0.code : 'all', { initial: true, instant: true });
  } else {
    maskInfo = (await loadMask()) || buildMaskTexture();
  }
  buildPeakLabels();
  buildWaterLabels();
  buildLevelLegend();
  buildRoads();
  buildRoadLegend();
  buildRailLegend();
  sizeGeoCanvas();
  bindUI();

  state.order = SPOTS.filter(spotVisible).sort((a, b) => a.driveMin - b.driveMin).map(s => s.id);
  renderList();
  updateTourUI();
  updateStat();
  if (NATIONAL) {
    // 全国模式：相机 / 遮罩已由 applyView 设置；hash 带 spot= 时落到对应景点（N1 起有景点后生效）
    // 注意：applyView 会 replaceState 重写 hash（丢掉 /spot= 段），所以这里用 boot 前捕获的原始 hash。
    const hv = bootHash || parseViewHash();
    const wantN = hv && hv.spot ? SPOTS.find(x => x.id === hv.spot) : null;
    // N27：深链带 city=<adcode> ⇒ 等该省地市分片加载后直接进入地市视图（保持完整居中取景）
    if (hv && hv.city) {
      const list = await ensureCity(hv.code);
      const c = list ? (list.find(x => x.adcode === String(hv.city)) || list.find(x => x.code === hv.city)) : null;
      if (c && currentView && currentView.code === hv.code) {
        applyCityView(c, { instant: true, keepSpot: !!wantN });
        if (wantN && viewHit(wantN)) selectSpot(wantN.id, true);
      } else if (wantN) selectSpot(wantN.id, true);
    } else if (wantN) selectSpot(wantN.id, true);
  } else {
    // 深链：地址栏带 #景点id 时直接落到那一站（分享 / 刷新后回到原处）
    const wantId = (location.hash || '').replace(/^#/, '').trim();
    const want = wantId ? SPOTS.find(x => x.id === wantId) : null;
    selectSpot(want ? want.id : state.order[0], !!want);
    if (!want) {
      const dv = defaultView();
      state.cam.lon = dv.lon; state.cam.lat = dv.lat; state.cam.dist = dv.dist;
      state.cam.bearing = dv.bearing; state.cam.pitch = dv.pitch;
      state.cur.lon = dv.lon; state.cur.lat = dv.lat; state.cur.dist = dv.dist;
      state.cur.bearing = dv.bearing; state.cur.pitch = dv.pitch;
    } else {
      const c = state.cam;
      state.cur.lon = c.lon; state.cur.lat = c.lat; state.cur.dist = c.dist; state.cur.pitch = c.pitch;
    }
  }

  tick();
  setTimeout(() => document.getElementById('loading').classList.add('hide'), 260);

  window.__app = {
    state, pins, camera, scene, renderer,
    select: selectSpot, focus: focusSpot, step,
    spots: SPOTS, tiers: TIERS, cfg: CFG, spotVisible, viewHit, updateStat,
    views: VIEWS, applyView: (c, o) => applyView(c, o || {}),
    currentView: () => (currentView ? currentView.code : ''),
    viewFilter: () => state.viewFilter,
    // N20：港澳全景榜单（探针 / 验收）
    rankings: {
      present: !!HKMO_RANK, total: RANKINGS.length,
      list: () => RANKINGS.map(r => ({ id: r.id, prov: r.prov, name: r.name, short: r.short || '', count: r.spots.length, spots: r.spots.slice() })),
      prov: () => state.rankProv,
      current: () => state.rankFilter || '',
      active: () => { const r = rankActive(); return r ? r.id : ''; },
      zoomAll: () => !!state.rankZoomAll,
      zoomAllFactor: RANK_ALL_FACTOR,
      defaults: () => Object.assign({}, (HKMO_RANK && HKMO_RANK.meta && HKMO_RANK.meta.defaults) || {}),
      set: id => setRankFilter(id),
      visible: () => SPOTS.filter(s => spotVisible(s)).map(s => s.id),
      visibleCount: () => SPOTS.filter(s => spotVisible(s)).length,
      ui: () => { const r = document.getElementById('rankRow'), s = document.getElementById('rankSel'), h = document.getElementById('rankHint');
        return { rowShown: !!(r && r.style.display !== 'none'), value: s ? s.value : '', options: s ? s.options.length : 0, hint: h ? h.textContent : '' }; }
    },
    screenOf, worldOfSpot,
    // N23：当前可见图钉 / 名称（探针核验「全景只显 5A、推近逐级放出」）
    pinVis: () => pins.filter(p => p.g.visible).map(p => ({ id: p.spot.id, name: p.spot.name,
      level: p.spot.level || '', shown: !!(p.label && p.label.style.display !== 'none'),
      x: p.screen.x, y: p.screen.y, vis: !!p.screen.vis })),
    gate: () => ({ lv: state.gateNow.slice(), name: state.nameGateNow.slice(), viewDist: state.viewDist }),
    view: { topPitch: TOP_PITCH, isTopDown, setTopDown, locked: topLocked, clearLock: clearTopLock,
            pitch: () => ({ target: state.cam.pitch, cur: state.cur.pitch }) },
    pinScreen: id => { const p = pins.find(x => x.spot.id === id); return p ? { x: p.screen.x, y: p.screen.y, vis: p.screen.vis } : null; },
    glow: id => { const p = pins.find(x => x.spot.id === id); return p ? p.halo.material.opacity : -1; },
    tierColors: Object.keys(TIERS).reduce((m, k) => (m[k] = TIERS[k].color, m), {}),
    region: {
      present: !!REGION,
      units: REGION ? REGION.units.length : 0,
      rings: REGION ? REGION.units.reduce((a, u) => a + (u.polygons || []).length, 0) : 0,
      outsideRatio: maskInfo.ratio, holeFilled: maskInfo.holeFilled || 0,
      view: currentView ? currentView.code : '',
      title: currentView ? (currentView.title || currentView.name || '') : '',
      maskUnits: currentView ? currentView.maskUnits : null,
      maskOn: state.maskOn,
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
    seaAtGeo: (lon, lat) => {
      const [u, v] = uvOfLonLat(lon, lat);
      if (!seaState) return 0;
      const px = clamp(Math.floor(u * seaState.W), 0, seaState.W - 1);
      const py = clamp(Math.floor(v * seaState.H), 0, seaState.H - 1);
      return seaState.data[(py * seaState.W + px) * 4] / 255;
    },
    // N22：海域场 R/G 双通道采样（探针核验海闸门 / 渐变档）
    seaAtGeoRG: (lon, lat) => {
      const [u, v] = uvOfLonLat(lon, lat);
      if (!seaState) return [0, 0];
      const px = clamp(Math.floor(u * seaState.W), 0, seaState.W - 1);
      const py = clamp(Math.floor(v * seaState.H), 0, seaState.H - 1);
      const i = (py * seaState.W + px) * 4;
      return [seaState.data[i] / 255, seaState.data[i + 1] / 255];
    },
    seaGateMode: () => uni.uSeaGate.value,
    layers: {
      roads: {
        get present() { return !!(ROADS && ROADS.data); },
        get lowPresent() { return !!(ROADS_LOW && ROADS_LOW.data); },
        get loading() { return !!roadsLoading; },
        get lowLoading() { return !!roadsLowLoading; },
        on: () => state.roadOn,
        get meta() { return ROADS_META || (ROADS && ROADS.meta) || null; },
        get segments() { const m = ROADS_META || (ROADS && ROADS.meta); return m ? m.segments : 0; },
        get points() { const m = ROADS_META || (ROADS && ROADS.meta); return m ? m.points : 0; },
        get tol() { const m = ROADS_META || (ROADS && ROADS.meta); return m ? m.tol : 0; },
        load: cb => ensureRoads(typeof cb === 'function' ? cb : null),
        loadLow: cb => ensureRoadsLow(typeof cb === 'function' ? cb : null),
        get hkmoPresent() { return !!(ROADS_HKMO && ROADS_HKMO.data); },
        get hkmoLoading() { return !!roadsHkmoLoading; },
        get hkmoMeta() { return ROADS_HKMO_META || (ROADS_HKMO && ROADS_HKMO.meta) || null; },
        get hkmoSegments() { const m = ROADS_HKMO_META || (ROADS_HKMO && ROADS_HKMO.meta); return m ? m.segments : 0; },
        hkmoActive: () => !!(state.roadOn && state.hkmoDetail && hkmoRoadMeshes.length > 0),
        loadHkmo: cb => ensureHkmoRoads(typeof cb === 'function' ? cb : null),
        hkmoMeshes: () => hkmoRoadMeshes.map(r => ({ cls: r.cls, visible: r.mesh.visible, tris: r.mesh.geometry.index.count / 3 })),
        hkmoSamples: cls => hkmoRoadSamples[cls] || [],
        groups: () => ({ roads: roadGroup.visible, hkmo: hkmoRoadGroup.visible }),
        meshes: () => roadMeshes.map(r => ({ cls: r.cls, visible: r.mesh.visible, tris: r.mesh.geometry.index.count / 3 })),
        samples: cls => roadSamples[cls] || [],
        set: setRoad, setClass: setRoadClass,
        lod: on => { roadLodOn = !!on; }, lodOn: () => roadLodOn,
        fade: () => Object.assign({}, roadFadeNow),
        lodTable: () => JSON.parse(JSON.stringify(ROAD_LOD)),
        // N30：当前底图模式下的公路配色（手绘视图为奶油墨芯）
        palette: cls => (state.mapMode === 'sketch' && SKETCH_ROAD_STYLE[cls]) ? Object.assign({}, SKETCH_ROAD_STYLE[cls])
          : (ROAD_STYLE[cls] ? Object.assign({}, ROAD_STYLE[cls]) : null),
        // N46：材质实际颜色（探针用）—— 只查配色表看不出「材质没刷上色」这类 bug
        matColors: () => roadMatList.map(m => ({ cls: m.userData.cls, color: '#' + m.uniforms.uColor.value.getHexString() }))
      },
      rail: {
        get present() { return !!(RAIL && RAIL.data); },
        get loading() { return !!railLoading; },
        get meta() { return RAIL_META || (RAIL && RAIL.meta) || null; },
        get segments() { const m = RAIL_META || (RAIL && RAIL.meta); return m ? m.segments : 0; },
        get points() { const m = RAIL_META || (RAIL && RAIL.meta); return m ? m.points : 0; },
        get tol() { const m = RAIL_META || (RAIL && RAIL.meta); return m ? m.tol : 0; },
        on: () => state.railOn,
        set: setRail,
        load: cb => ensureRail(typeof cb === 'function' ? cb : null),
        meshes: () => railMeshes.map(r => ({ cls: r.cls, visible: r.mesh.visible, tris: r.mesh.geometry.index.count / 3 })),
        samples: cls => railSamples[cls] || [],
        fade: () => railFadeNow,
        style: () => Object.assign({}, ROAD_STYLE.rail),
        // N36：当前底图模式下的铁路配色（手绘视图为暖褐墨系）+ 斑马纹开关
        styles: () => ({ rail: Object.assign({}, roadStyleOf('rail')), hsr: Object.assign({}, roadStyleOf('hsr')) })
      },
      // N20：徒步路线图层（麦理浩径）
      trails: {
        get present() { return !!(TRAILS && Array.isArray(TRAILS.trails)); },
        get loading() { return !!trailsLoading; },
        get meta() { return TRAILS_META; },
        provs: () => Array.from(trailProvs),
        on: () => state.trailOn, set: setTrail,
        load: cb => ensureTrails(typeof cb === 'function' ? cb : null),
        meshes: () => trailMeshes.map(r => ({ id: r.id, name: r.name, spotId: r.spotId, prov: r.prov,
          visible: r.mesh.visible, tris: r.mesh.geometry.index.count / 3 })),
        samples: id => trailSamples[id] || [],
        group: () => trailGroup.visible,
        highlight: () => (trailMeshes.find(r => r.spotId === state.active) || {}).id || '',
        rowShown: () => { const r = document.getElementById('lyTrailRow'); return !!(r && r.style.display !== 'none'); },
        style: () => Object.assign({}, ROAD_STYLE.trail)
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
      roadLabels: {
        present: !!ROADLABELS, total: RL.length,
        on: () => state.roadNameOn, set: setRoadName,
        active: () => state.roadOn && state.roadNameOn,
        stats: () => ({ total: roadLabelStats.total, cand: roadLabelStats.cand,
                        drawn: roadLabelStats.drawn, names: roadLabelStats.names.slice(),
                        boxes: roadLabelStats.boxes.slice() })
      },
      railLabels: {
        present: !!RAILABELS, total: RLA.length,
        on: () => state.railNameOn, set: setRailName,
        active: () => state.railOn && state.railNameOn && railFadeNow >= 0.5,
        stats: () => ({ total: railLabelStats.total, cand: railLabelStats.cand,
                        drawn: railLabelStats.drawn, names: railLabelStats.names.slice(),
                        boxes: railLabelStats.boxes.slice() })
      },
      // N17：港澳局部高细节底图（供门禁探针核验视图联动与采样范围）
      details: {
        present: !!DETAILS,
        codes: DETAILS ? Object.keys(DETAILS) : [],
        active: () => uni.uDetailOn.value > 0.5,
        code: () => state.detailCode,
        rect: () => { const r = uni.uDetailRect.value; return [r.x, r.y, r.z, r.w]; },
        tex: () => { const t = uni.uDetail.value; return t && t.image ? [t.image.width, t.image.height] : null; },
        set: code => applyDetail(code || ''),
        size: c => { const d = detailMeta(c); return d ? { w: d.width, h: d.height, bbox: d.bbox.slice() } : null; },
        maskActive: () => uni.uMaskDOn.value > 0.5,
        maskTex: () => (maskStateD ? [maskStateD.W, maskStateD.H, maskStateD.rect.u0, maskStateD.rect.v0, maskStateD.rect.u1, maskStateD.rect.v1] : null),
        // N22：省级视图高清水系底图（懒加载分片）
        vpresent: !!VDETAIL_META,
        vcodes: VDETAIL_META ? Object.keys(VDETAIL_META) : [],
        vurls: VDETAIL_URLS ? Object.keys(VDETAIL_URLS) : [],
        loaded: () => Object.keys(window.__VDETAIL || {}),
        fade: () => uni.uDetailFade.value,
        vmeta: c => (VDETAIL_META && VDETAIL_META[c] ? Object.assign({}, VDETAIL_META[c]) : null)
      },
      waterLabels: {
        present: !!WATERLABELS, total: WL.length,
        on: () => state.waterNameOn, set: setWaterName,
        stats: () => ({ total: waterLabelStats.total, cand: waterLabelStats.cand,
                        drawn: waterLabelStats.drawn, names: waterLabelStats.names.slice(),
                        boxes: waterLabelStats.boxes.slice(), rep: waterLabelStats.rep }),
        list: () => WL.map(x => ({ kind: x.kind, name: x.name, lon: x.lon, lat: x.lat, rank: x.rank,
          provs: x.provs ? x.provs.slice() : [], reps: x.reps ? x.reps.length : 0 })),
        visible: () => WL.filter(x => x.drawn && x.el && x.el.style.display !== 'none')
          .map(x => x.name)
      },
      base: {
        on: () => state.baseOn, set: setBase,
        mode: () => state.mapMode, setMode: setBaseMode,
        kind: () => baseTex.kind, want: desiredBaseKind,
        hachure: () => uni.uHachure.value, setHachure: (v) => { uni.uHachure.value = v ? 1 : 0; return uni.uHachure.value; },
        sat: () => uni.uSat.value,
        sketch: () => uni.uSketch.value,
    // N33：手绘等高线墨线开关（探针同机位对照取证用；默认 0 = 手绘态不画等高线）
    sketchContour: (v) => { if (v === undefined) return uni.uSketchContour.value; uni.uSketchContour.value = v ? 1 : 0; return uni.uSketchContour.value; }, pinSketch: () => (pins && pins[0] && pins[0].head && pins[0].head.material && pins[0].head.material.color ? pins[0].head.material.color.getHexString() : null), sketchAsset: () => !!(CLEAN_URL || ATLAS_URL),
        clean: () => !!CLEAN_URL, satAsset: () => !!SAT_URL,
        settle: async () => { await applyBaseTexture(false); return baseTex.kind; }
      },
      ranges: { present: RANGES.length > 0, total: RANGES.length,
                on: () => state.peakNameOn,
                list: () => RANGES.map(r => ({ name: r.name, alias: r.alias || '', lon: r.lon, lat: r.lat, peak: r.peak || '', elev: r.elev || 0,
                  provs: Array.isArray(r.provs) ? r.provs.slice() : [], rank: r.rank || 0 })),
                visible: () => isoLabels.filter(l => l.range && l.vis && l.el.style.display !== 'none')
                  .map(l => (l.el.textContent || '').trim()) },
      peaks: { stats: () => Object.assign({}, peakLabelStats),
               on: () => state.peakNameOn, set: setPeakName,
               labels: () => isoLabels.map(l => ({ kind: l.kind, text: l.el.textContent, cls: l.el.className,
                 range: !!l.range, rank: l.range ? l.range.rank : 0, prov: l.prov || '', uv: l.uv,
                 sx: l.sx, sy: l.sy, vis: !!l.vis, shown: l.el.style.display !== 'none' })) }
    },
    setMask: on => {
      state.maskOn = !!on; uni.uMaskOn.value = on ? 1 : 0;
    },
    // N22：南海诸岛 / 九段线 / 插图（探针 / 验收）
    southSea: {
      present: !!SOUTHSEA,
      dashes: SOUTHSEA ? (SOUTHSEA.dashes || []).length : 0,
      islands: SOUTHSEA ? (SOUTHSEA.islands || []).length : 0,
      islandGroups: SOUTHSEA ? (SOUTHSEA.islands || []).reduce((m, it) => (m[it.g] = (m[it.g] || 0) + 1, m), {}) : {},
      points: SOUTHSEA ? (SOUTHSEA.points || []).length : 0,
      labels: SOUTHSEA ? (SOUTHSEA.labels || []).length : 0,
      views: SS_VIEWS.slice(),
      visible: () => southSeaVisible(),
      stats: () => ({ visible: southSeaStats.visible, dashes: southSeaStats.dashes, islands: southSeaStats.islands,
                      points: southSeaStats.points, labels: southSeaStats.labels, names: southSeaStats.names.slice(), inset: southSeaStats.inset }),
      atScreen: (lon, lat) => southSeaAtScreen(lon, lat),
      dashList: () => (SOUTHSEA ? (SOUTHSEA.dashes || []) : []).map(r => r.slice()),
      islandList: () => (SOUTHSEA ? (SOUTHSEA.islands || []) : []).map(it => ({ c: it.c.slice(), a: it.a, g: it.g, n: (it.r || []).length })),
      labelList: () => (SOUTHSEA ? (SOUTHSEA.labels || []) : []).map(x => Object.assign({}, x)),
      pointList: () => (SOUTHSEA ? (SOUTHSEA.points || []) : []).map(x => Object.assign({}, x)),
      inset: () => { const c = insetCv; if (!c) return null; const r = c.getBoundingClientRect();
        return { shown: insetShown && c.style.display !== 'none', x: r.left, y: r.top, w: r.width, h: r.height,
                 cx: r.left + r.width / 2, cy: r.top + r.height / 2 };
      },
      insetBox: () => ({ lon0: INSET_BB[0], lat0: INSET_BB[1], lon1: INSET_BB[2], lat1: INSET_BB[3] })
    },
    geoAtScreen,
    // N47：设备定位（当前位置）—— 探针 / 验收接口
    geo: {
      state: () => ({
        status: state.geo.status, lon: state.geo.lon, lat: state.geo.lat, acc: state.geo.acc,
        ts: state.geo.ts, manual: !!state.geo.manual, src: state.geo.src || '', enabled: geoEnabled(),
        on: state.geoOn !== false, picking: !!state.geoPicking,
        guideShown: !!geoGuideShown, err: state.geo.err || 0
      }),
      enabled: () => geoEnabled(),
      probe: () => geoProbe(),
      contextOk: () => geoContextOk(),
      origin: () => geoOriginKind(),
      permState: () => geoPermState(),
      guide: () => openGeoPermGuide(),
      guideOpen: () => { const d = document.getElementById('geoPermDlg'); return !!(d && d.style.display === 'flex'); },
      accLimit: () => GEO_ACC_LIMIT(),
      flyDist: () => GEO_FLY_DIST(),
      locate: () => geoLocate(),
      startPick: () => startGeoPick(),
      cancel: () => stopGeoPick(),
      pickAt: (x, y) => pickGeoAtScreen(x, y),
      on: v => setGeoOn(v),
      fly: () => flyToGeo(),
      mark: () => {
        const m = document.getElementById('geoMark');
        const out = document.getElementById('geoOut');
        const toast = document.getElementById('geoToast');
        const b = document.getElementById('geoBtn');
        if (!m) return null;
        const dot = m.querySelector('.geo-dot');
        const halo = m.querySelector('.geo-halo');
        const ring = m.querySelector('.geo-ring');
        const lbl = m.querySelector('.geo-lbl');
        const r = m.getBoundingClientRect();
        const rr = ring ? ring.getBoundingClientRect() : null;
        const rs = ring ? getComputedStyle(ring) : null;
        const cs = dot ? getComputedStyle(dot) : null;
        const ch = halo ? getComputedStyle(halo) : null;
        return {
          shown: m.style.display === 'block',
          out: m.classList.contains('out'),
          x: r.left, y: r.top,
          opacity: getComputedStyle(m).opacity,
          ringShown: m.classList.contains('has-ring') && !!rr && rr.width > 0,
          ringW: rr ? rr.width : 0,
          ringStyle: rs ? rs.borderTopStyle : '',
          ringColor: rs ? rs.borderTopColor : '',
          dotBg: cs ? cs.backgroundColor : '', dotBorder: cs ? cs.borderColor : '',
          haloBg: ch ? ch.backgroundColor : '',
          labelText: lbl ? (lbl.textContent || '').trim() : '',
          outShown: !!(out && out.classList.contains('on')),
          outText: out ? (out.textContent || '').trim() : '',
          toastShown: !!(toast && toast.classList.contains('on')),
          toastText: toast ? (toast.textContent || '').trim() : '',
          btnText: b ? (b.textContent || '').trim() : '',
          btnTitle: b ? (b.getAttribute('title') || '') : '',
          btnShown: !!(b && b.style.display !== 'none')
        };
      }
    },
    isOverview: () => !!state.overview,
    maskMix: () => uni.uMaskMix.value,
    camTweening: () => !!camTween,
    maskTweening: () => !!maskTween,
    // N27：地市边界 / 悬停 / 地市视图（探针 / 验收）
    cities: {
      meta: () => (CITY_META ? Object.keys(CITY_META) : []),
      metaOf: code => (CITY_META && CITY_META[code] ? Object.assign({}, CITY_META[code]) : null),
      urls: () => (CITY_URLS ? Object.keys(CITY_URLS) : []),
      loaded: () => Object.keys(cityIndex),
      prov: () => (currentView ? currentView.code : ''),
      ensure: code => ensureCity(code || (currentView && currentView.code)).then(l => (l ? l.length : 0)),
      total: code => { const c = code || (currentView && currentView.code); const l = c && cityIndex[c]; return l ? l.length : 0; },
      list: code => {
        const c = code || (currentView && currentView.code);
        const l = (c && cityIndex[c]) || [];
        return l.map(x => ({ adcode: x.adcode, code: x.code, name: x.name, disp: x.disp, level: x.level,
          parent: x.parent, center: [x.center.lon, x.center.lat], bbox: x.bbox.slice(),
          view: x.view ? Object.assign({}, x.view) : null, rings: x.rings.length,
          points: x.rings.reduce((a, r) => a + r.length, 0) }));
      },
      atGeo: (lon, lat) => {
        const prov = currentView && currentView.code;
        const c = prov ? cityAtLonLat(lon, lat, prov) : null;
        return c ? { adcode: c.adcode, code: c.code, name: c.name, disp: c.disp, level: c.level, view: c.view } : null;
      },
      atScreen: (x, y) => { const c = cityAtScreen(x, y); return c ? { adcode: c.adcode, code: c.code, name: c.name, disp: c.disp } : null; },
      hover: () => state.hoverCity,
      current: () => (state.cityView ? { adcode: state.cityView.adcode, code: state.cityView.code,
        name: state.cityView.name, disp: state.cityView.disp, parent: state.cityView.parent,
        view: state.cityView.view ? Object.assign({}, state.cityView.view) : null } : null),
      active: () => !!state.cityView,
      enter: (key, opts) => {
        const prov = currentView && currentView.code;
        const l = (prov && cityIndex[prov]) || [];
        const c = l.find(x => x.adcode === String(key) || x.code === key);
        return c ? applyCityView(c, opts || {}) : null;
      },
      back: () => { if (currentView) applyView(currentView.code, {}); },
      stats: () => ({ drawn: cityStats.drawn, names: cityStats.names, hover: cityStats.hover,
        active: cityStats.active, prov: cityStats.prov, loaded: cityStats.loaded, total: cityStats.total,
        boxes: cityStats.boxes.slice() }),
      spotCity: id => { const prov = currentView && currentView.code; const m = prov && citySpotMaps[prov]; return m ? (m[id] || '') : ''; },
      visible: () => SPOTS.filter(s => spotVisible(s)).map(s => s.id),
      backShown: () => { const b = document.getElementById('cityBack'); return !!(b && b.style.display !== 'none'); }
    },
    provinces: {
      total: () => buildProvIndex().length,
      stats: () => ({ drawn: provStats.drawn, names: provStats.names, hover: provStats.hover,
                      boxes: provStats.boxes.slice() }),
      atScreen: (x, y) => { const u = provinceAtScreen(x, y); return u ? { adcode: u.adcode, name: u.name, short: u.short, view: u.view } : null; },
      atGeo: (lon, lat) => { const u = unitAtLonLat(lon, lat); return u ? { adcode: u.adcode, name: u.name, short: u.short, view: u.view } : null; },
      hover: () => state.hoverUnit,
      views: () => { const m = {}; buildProvIndex().forEach(u => { if (u.view) m[u.adcode] = u.view; }); return m; },
      overview: () => !!state.overview
    }
  };
  if (insetCv) insetCv.addEventListener('click', e => { e.stopPropagation(); if (NATIONAL && VIEWS.some(v => v.code === 'hainan')) applyView('hainan', {}); });
  window.__tour = {
    play: playTour, pause: pauseTour, goto: i => selectSpot(state.order[i], true),
    step: step, order: state.order, index: () => state.order.indexOf(state.active)
  };
  // N31：5A 手绘图标图层挂到 __app（window.__app 在 boot() 内才创建，此处再挂）
  if (window.__app && window.__app.layers && !window.__app.layers.spotIcons) window.__app.layers.spotIcons = SPOT_ICON_LAYER;
  maybeGeoAuto();                              // N47 round26：页面就绪后自动申请定位权限
  window.__READY = true;
}

boot().catch(err => {
  console.error(err);
  const l = document.getElementById('loading');
  if (l) l.innerHTML = `<p style="color:#f4a261">加载失败：${err && err.message ? err.message : err}</p>`;
});
  /* ---------- N31：手绘路网 / 省级路名 / 5A 手绘景点图标 —— 对外探针接口 ---------- */
  const SPOT_ICON_LAYER = {
        present: !!(window.__SPOTICONS && window.__SPOTICONS.icons),
        meta: () => (SPOTICONS.meta || null),
        count: () => Object.keys(SPOTICONS.icons || {}).length,
        sprites: () => Object.keys(spotIconEls).length,      // N34：图标改为 DOM（并入标签），此处统计已登记的图标数
        ensure: (cb) => ensureSpotIcons(cb),
        cityActive: () => !!state.cityView,
        visible: () => Object.keys(spotIconEls).filter(id => {
          const e = spotIconEls[id];
          return e.style.display !== 'none' && (!e.parentNode || e.parentNode.style.display !== 'none');
        }).length,
        // N33：渐进显示 / 密度控制的实时口径（供探针观测）
        cap: () => ICON_STATE.cap,
        zoomT: () => ICON_STATE.zoomT,
        fit: () => ICON_STATE.fit,
        shown: () => ICON_STATE.shown,
        spriteVisible: () => pins.filter(p => p.iconOn && p.g.visible && p.screen.vis).length,
        debug: () => {
          const out = { total: pins.length, withIcon: 0, onScreen: [], screenIcons: 0, fiveAOnScreen: 0 };
          pins.forEach(p => {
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
          });
          return out;
        }
  };
  try {
    window.__n31 = {
      mapMode: () => state.mapMode,
      // N36：省级已改口径（原 roadLabelGenericMode 已移除）——给探针的新口径
      roadLabelGeneric: () => false,
      roadLabelsHiddenInProvince: () => roadLabelsHiddenInProvinceView(),
      sketchRoads: () => roadMatList.map(m => (m.uniforms.uSketch ? m.uniforms.uSketch.value : -1)),
      wobblePx: () => (roadMatList[0] && roadMatList[0].uniforms.uWobblePx ? roadMatList[0].uniforms.uWobblePx.value : -1)
    };
  } catch (_) {}
})();
