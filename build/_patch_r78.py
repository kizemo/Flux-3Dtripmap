# -*- coding: utf-8 -*-
"""2026-12-16 一次性补丁：把 7 条用户意见落到 app.js / app.css / build_html.py。

每条替换都断言「恰好命中 1 次」，命中数不对就整体报错退出，不写盘。
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")

APP = os.path.join(B, "app.js")
CSS = os.path.join(B, "app.css")
HTML = os.path.join(B, "build_html.py")

fails = []


def sub_regex(text, pattern, repl, tag, flags=re.S):
    new, n = re.subn(pattern, lambda m: repl, text, flags=flags)
    if n != 1:
        fails.append("%s: 命中 %d 次（应为 1）" % (tag, n))
        return text
    print("  ok  %s" % tag)
    return new


def sub_exact(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        fails.append("%s: 命中 %d 次（应为 1）" % (tag, n))
        return text
    print("  ok  %s" % tag)
    return text.replace(old, new)


# ============================ app.js ============================
app = io.open(APP, encoding="utf-8").read()

SEA_NEW = """        // 2026-12-16（需求 1/2/3）：海域**不再涂色**，改成与「5 小时范围外」遮罩完全一样透明
        // （alpha = 0，透出页面背景渐变）⇒ 有遮罩 / 无遮罩时海域颜色逐像素相同，也没有硬边。
        // uSea.r = 海域闸门（make_sea.py：开放水域核心 ∪ 核心周围 D_SEA_KM 内的水面；
        // 太湖 / 巢湖 / 鄱阳湖 / 洪泽湖 / 长江上游拿不到闸门 ⇒ 保持底图水色）。
        // 岸线由**全分辨率**底图水色判据 wat 决定（1 texel ≈ 0.12 km），
        // 1/4 降采样的闸门只负责「是不是海」，不再负责岸线 ⇒ 海岸线是底图原始精度，不渗色。
        vec4 seaF = texture2D(uSea, vUv);
        float seaGate = clamp(seaF.r, 0.0, 1.0);
        float seaAmt = wat * seaGate;      // wat 已含 (1.0 - uSat)：卫星模式不做水色处理"""

ALPHA_NEW = """        // 2026-12-16：alpha = 圈外遮罩 × 非海域。
        //   · 圈外（m=1）⇒ 0：范围外一律不显示，边界外的湖 / 河流自然消失（需求 3）；
        //   · 海域（seaAmt=1）⇒ 0：与遮罩区同色（需求 1）；
        //   · 圈内陆地 / 圈内湖河 ⇒ 1：正常显示。
        // 陆地像素 wat=0 ⇒ seaAmt=0 ⇒ alpha=1-m，海闸门不会把陆地染透（海岸线无残留蓝边）。
        gl_FragColor = vec4(col, (1.0 - m) * (1.0 - seaAmt));"""

app = sub_regex(
    app,
    r"        vec4 seaF = texture2D\(uSea, vUv\);.*?        col = mix\(col, mix\(seaDeep, seaShallow, seaG\), seaAmt\);",
    SEA_NEW, "app.js 海域着色块")
app = sub_regex(
    app,
    r"        // 海域不再被「5 小时范围」遮罩切成硬边.*?        gl_FragColor = vec4\(col, max\(1\.0 - m, seaAlpha\)\);",
    ALPHA_NEW, "app.js alpha 块")

CLEAN_NEW = """/* 景区名精简（2026-12-16 需求 4）：去掉行政区前缀与通用后缀，**只用于显示**；
   搜索与携程 query 仍用原始 s.name。
   · 行政区前缀只用「数据里出现过的城市名 / area + 省份白名单」剥离，
     且要求剥离后至少剩 2 个字 ⇒ 不误伤「沙市 / 津市 / 沙县」这类地名；
     短城市名（杭州市 → 杭州）只有在已经剥掉过完整行政名之后才允许再剥，
     否则「杭州乐园」会被剥成「乐园」。
   · 通用后缀可叠加（「风景区」+「景区」），剥完不足 2 个字就回退原名。 */
const PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
                   '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省'];
const NAME_SUFFIX = /(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)/;
function cleanName(s) {
  const raw = (s && s.name) || '';
  let n = raw.replace(/[（(].*?[)）]/g, '').trim();
  if (!n) return raw;
  const admins = [];
  if (s && s.city) admins.push(s.city);
  if (s && s.area && /[省市区县]$/.test(s.area)) admins.push(s.area);
  PROVINCES.forEach(p => admins.push(p));
  const full = admins.filter(a => a && a.length >= 2).sort((a, b) => b.length - a.length);
  const short = admins.map(a => (a || '').replace(/[省市区县]$/, '')).filter(a => a.length >= 2)
                      .sort((a, b) => b.length - a.length);
  let stripped = false, guard = 0;
  while (guard++ < 6) {
    let hit = false;
    for (const a of full) if (n.length > a.length + 1 && n.startsWith(a)) { n = n.slice(a.length); hit = true; stripped = true; break; }
    if (!hit) break;
  }
  if (stripped) {
    guard = 0;
    while (guard++ < 4) {
      let hit = false;
      for (const a of short) if (n.length > a.length + 1 && n.startsWith(a)) { n = n.slice(a.length); hit = true; break; }
      if (!hit) break;
    }
  }
  let g = 0;
  while (g++ < 4) {
    const t = n.replace(NAME_SUFFIX, '');
    if (t === n || t.length < 2) break;
    n = t;
  }
  n = n.trim();
  return n.length >= 2 ? n : raw;
}
const shortName = s => cleanName(s);"""

app = sub_exact(
    app,
    "const shortName = s => (s.name || '').replace(/[（(].*?[)）]/g, '').replace(/风景区|风景名胜区|景区$/g, '').trim() || s.name;",
    CLEAN_NEW, "app.js cleanName / shortName")

app = sub_exact(app, "    nm.textContent = p.spot.name;", "    nm.textContent = cleanName(p.spot);",
                "app.js 标签名")
app = sub_exact(app, "${lvChip(s)}${s.name}", "${lvChip(s)}${cleanName(s)}", "app.js 列表标题")
app = sub_exact(app, "<h2>${s.name}</h2>", "<h2>${cleanName(s)}</h2>", "app.js 详情标题")
app = sub_exact(app, "<b>${s ? s.name : ''}</b>", "<b>${s ? cleanName(s) : ''}</b>", "app.js 导览条")

app = sub_exact(
    app,
    "  const LV_GATE = [1e9, 1e9, 900, 620, 420, 420];   // 各等级出现的最大镜头距离 dist",
    "  const LV_GATE = [1e9, 1e9, 900, 620, 420, 420];   // 各等级出现的最大镜头距离 dist\n"
    "  const LV_Z = [500, 400, 300, 200, 150, 100];      // 需求 5：名称图层按等级排序（5A 最高，未评级最低）",
    "app.js LV_Z")

app = sub_exact(
    app,
    "    el.classList.toggle('lvlonly', !nameOn && !!p.lv);",
    "    el.classList.toggle('lvlonly', !nameOn && !!p.lv);\n"
    "    el.style.zIndex = act ? 900 : LV_Z[lvRank(p.spot)];   // 需求 5；悬停由 CSS !important 压过本行（需求 6）",
    "app.js 标签 z-index")

CTRIP_NEW = """// 携程外链（2026-12-16 需求 7）：
// 旧链接 https://you.ctrip.com/searchsite/?query=xxx 在真实浏览器里是 **404**（已用 Edge 实测：
// /searchsite/、/searchsite/all、/search/?keyword=、www.ctrip.com/search/?keyword= 全部 404）。
// 现改用**城市景点列表页**（you.ctrip.com/sight/<slug><id>.html，实测 200）并带上 keyword，
// 城市 → URL 映射由 build/make_ctrip.py 写入 build/assets/ctrip.json，build_html.py 注入 window.__CTRIP。
function ctripUrl(s) {
  const base = (window.__CTRIP || {})[s.city] || 'https://you.ctrip.com/sight/shanghai2.html';
  return base + '?keyword=' + encodeURIComponent(cleanName(s));
}"""
app = sub_regex(app, r"// 携程「攻略·景点」外链.*?\n\}\n", CTRIP_NEW + "\n", "app.js ctripUrl")

MASK_NEW = """/* 遮罩（make_sea.py → mask.png，2026-12-16）：255 = 范围外。
   与旧 buildMaskTexture 同 UV 口径、同数据约定，区别是分辨率 4096（旧的 2048），
   并且多了「海岸带陆地救援」：圈外**陆地**且离海 ≤ RESCUE_SEA_KM 一律显示
   ⇒ 靠近海岸的海岛 / 公路不被遮罩盖掉；圈外**水面**不救援 ⇒ 边界外的湖 / 河流不显示。
   没注入 window.__MASK 时返回 null，boot() 退回旧的按多边形现场生成。 */
async function loadMask() {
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
function maskAt(u, v) {"""
app = sub_exact(app, "function maskAt(u, v) {", MASK_NEW, "app.js loadMask")

app = sub_exact(app, "  const maskInfo = buildMaskTexture();",
                "  const maskInfo = (await loadMask()) || buildMaskTexture();", "app.js boot 用 loadMask")

# ============================ app.css ============================
css = io.open(CSS, encoding="utf-8").read()
CSS_NEW = """.lbl:hover{background:rgba(9,20,32,.95);border-color:rgba(255,255,255,.45);
  /* 需求 6：悬停把该名称图层提到最前（tick() 每帧写 inline z-index，必须用 !important 压过它） */
  z-index:999!important}"""
css = sub_exact(css, ".lbl:hover{background:rgba(9,20,32,.95);border-color:rgba(255,255,255,.45)}",
                CSS_NEW, "app.css 悬停置顶")
css = sub_exact(
    css,
    ".lbl.lvlonly{padding:1px 5px}",
    ".lbl.lvlonly{padding:1px 5px}\n"
    "/* 需求 6：原本只显示级别徽标时，悬停要显示景区名称 */\n"
    ".lbl.lvlonly:hover .nm{display:inline!important}\n"
    ".lbl.lvlonly:hover .lv{margin-right:4px}\n"
    ".lbl.lvlonly:hover{padding:2px 8px;font-size:12px}",
    "app.css 悬停显示名称")

# ============================ build_html.py ============================
html = io.open(HTML, encoding="utf-8").read()
HTML_NEW = """    mask_p = os.path.join(A, "mask.png")
    mask_js = ""
    if os.path.exists(mask_p):
        # 遮罩（make_sea.py）：255 = 范围外；含海岸带陆地救援
        mask_js = "window.__MASK='data:image/png;base64," + b64_file(mask_p) + "';\\n"
        mm_p = os.path.join(A, "mask.json")
        if os.path.exists(mm_p):
            mask_js += ("window.__MASKMETA=" + json.dumps(json.load(open(mm_p, encoding="utf-8")),
                       ensure_ascii=False, separators=(",", ":")) + ";\\n")
    else:
        print("!! 缺 mask.png：退回运行时按行政区多边形生成遮罩（先跑 python build\\\\make_sea.py）")
    ctrip_p = os.path.join(A, "ctrip.json")
    ctrip_js = ""
    if os.path.exists(ctrip_p):
        ctrip_js = ("window.__CTRIP=" + json.dumps(json.load(open(ctrip_p, encoding="utf-8")),
                    ensure_ascii=False, separators=(",", ":")) + ";\\n")
    else:
        print("!! 缺 ctrip.json：携程外链退回上海城市景点页（先跑 python build\\\\make_ctrip.py）")
    if os.path.exists(clean_path):"""
html = sub_exact(html, "    if os.path.exists(clean_path):", HTML_NEW, "build_html.py 注入 __MASK/__CTRIP")
html = sub_exact(html, "+ sea_js + extra", "+ sea_js + mask_js + ctrip_js + extra", "build_html.py data_js")

if fails:
    print("\\n!! 补丁未应用：")
    for f in fails:
        print("   " + f)
    sys.exit(1)

io.open(APP, "w", encoding="utf-8", newline="").write(app)
io.open(CSS, "w", encoding="utf-8", newline="").write(css)
io.open(HTML, "w", encoding="utf-8", newline="").write(html)
print("\\nwritten: app.js %d B, app.css %d B, build_html.py %d B"
      % (os.path.getsize(APP), os.path.getsize(CSS), os.path.getsize(HTML)))
