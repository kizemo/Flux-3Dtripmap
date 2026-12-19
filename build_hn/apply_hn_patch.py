"""把 build_hn/ 下复制自上海的模板与 app.js 精确改写成河南版（带断言，缺锚点直接报错）。"""
import os

B = os.path.dirname(os.path.abspath(__file__))


def patch(rel, pairs):
    p = os.path.join(B, rel)
    s = open(p, encoding="utf-8").read()
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"[patch] {rel}: 锚点命中 {n} 次（期望 1）: {old[:90]!r}")
        s = s.replace(old, new)
    open(p, "w", encoding="utf-8").write(s)
    print(f"[patch] {rel}: {len(pairs)} 处替换")


TLP = [
    ("<title>上海周边 3D 旅行地图 · 5 小时自驾圈</title>",
     "<title>河南 3D 旅行地图 · 全域景点</title>"),
    ('content="上海出发、单程 5 小时车程内的 3D 旅行景点地图：真实地形、可交互图钉、实拍照片与游玩 tips，支持自动导览；圈外陆地压黑并绘制 5 小时车程边界。"',
     'content="河南全域 3D 旅行景点地图：真实地形、可交互图钉、景区等级与郑州出发车程估算，支持自动导览；省界外按画布背景色隐藏，只呈现河南省域。"'),
    ('<div class="brand"><b>上海周边 · 3D 旅行地图</b>',
     '<div class="brand"><b>河南 · 3D 旅行地图</b>'),
    ('<button class="tbtn" id="viewSH">上海市区</button>',
     '<button class="tbtn" id="viewSH">郑州市区</button>'),
    ('title="显示 / 隐藏 5 小时范围（范围外与画布同色）">◍ 5h 范围</button>',
     'title="显示 / 隐藏 河南范围（省界外与画布同色）">◍ 河南范围</button>'),
    ('<div class="ctl">地形夸张<input type="range" id="vex" min="1" max="60" step="0.5" value="24"><span id="vexv">24.0×</span></div>',
     '<div class="ctl">地形夸张<input type="range" id="vex" min="1" max="60" step="0.5" value="20"><span id="vexv">20.0×</span></div>'),
    ('<div class="sb-sub">上海出发 · 单程 5 小时自驾半径</div>',
     '<div class="sb-sub">郑州出发 · 单程车程估算 · 河南全域</div>'),
    ('<div class="chip" data-tier="A"><i style="background:#f4a261"></i>近程 ≤1.5h</div>',
     '<div class="chip" data-tier="A"><i style="background:#f4a261"></i>近程 ≤1h</div>'),
    ('<div class="chip" data-tier="B"><i style="background:#2a9d8f"></i>中程 1.5–3h</div>',
     '<div class="chip" data-tier="B"><i style="background:#2a9d8f"></i>中程 1–2h</div>'),
    ('<div class="chip" data-tier="C"><i style="background:#4d8fce"></i>远程 3–4.5h</div>',
     '<div class="chip" data-tier="C"><i style="background:#4d8fce"></i>远程 2–3.5h</div>'),
    ('<div class="chip" data-tier="D"><i style="background:#9a6fb8"></i>极限 4.5h+</div>',
     '<div class="chip" data-tier="D"><i style="background:#9a6fb8"></i>极限 3.5h+</div>'),
    ('<span>水系名称（标签图层：太湖 / 长江 等湖泊与河流名称，与山峰名同级）</span>',
     '<span>水系名称（标签图层：黄河 / 淮河 等湖泊与河流名称，与山峰名同级）</span>'),
    ('<span>山名标签（标签图层：黄山 / 三清山 等真山名称；只认名字以「山 / 峰」等结尾的）</span>',
     '<span>山名标签（标签图层：老君山 / 嵩山 等真山名称；只认名字以「山 / 峰」等结尾的）</span>'),
    ('<span class="lg-bar" style="background:#f4a261"></span>近程 · ≤1.5h · 图钉最高',
     '<span class="lg-bar" style="background:#f4a261"></span>近程 · ≤1h · 图钉最高'),
    ('<span class="lg-bar" style="background:#2a9d8f"></span>中程 · 1.5–3h',
     '<span class="lg-bar" style="background:#2a9d8f"></span>中程 · 1–2h'),
    ('<span class="lg-bar" style="background:#4d8fce"></span>远程 · 3–4.5h',
     '<span class="lg-bar" style="background:#4d8fce"></span>远程 · 2–3.5h'),
    ('<span class="lg-bar" style="background:#9a6fb8"></span>极限 · 4.5h+ · 图钉最矮',
     '<span class="lg-bar" style="background:#9a6fb8"></span>极限 · 3.5h+ · 图钉最矮'),
    ('<div class="lg-scale"><span>0</span><span>50</span><span>150</span><span>300</span><span>500</span><span>800</span><span>1100</span><span>1400+</span></div>',
     '<div class="lg-scale"><span>0</span><span>100</span><span>250</span><span>400</span><span>600</span><span>900</span><span>1300</span><span>1800+</span></div>'),
    ('超出 5 小时范围 = 画布背景色（与画布同色，无边界 · 按设区市行政区划）',
     '超出 河南范围（省界外）= 画布背景色（与画布同色，无边界 · 按河南省行政区划）'),
    ('<div id="loading"><div class="spin"></div><p>正在生成 3D 地形与实拍照片…</p></div>',
     '<div id="loading"><div class="spin"></div><p>正在生成 3D 地形与景点数据…</p></div>'),
    ('<p><b>5 小时范围</b>：范围 = 全部景点所覆盖的各设区市，<b>外加按「上海直线距离 → 车程」估算 5 小时内可达、但没有景点的金华、丽水、淮安、铜陵四市</b>，<b>以及上饶片区（婺源县 / 玉山县 / 德兴市 / 铅山县 / 弋阳县 / 广丰区，覆盖三清山、婺源篁岭等）</b>的行政区划边界并集（数据源：阿里云 DataV GeoAtlas），<b>不画边界线</b>，范围之外统一渲染为深蓝色。它属于<b>行政区划近似</b>，不是真实路网等时圈；被范围完全包围的飞地（如马鞍山市）一并算作范围内，边界内不再出现深蓝空洞；落在范围<b>之外</b>的行政飞地（如安庆潜山县境内的铜陵市飞地）按范围外处理，不会在暗区里留下孤立亮斑。</p>',
     '<p><b>河南范围</b>：范围 = 河南省 18 个地市（郑州、开封、洛阳、平顶山、安阳、鹤壁、新乡、焦作、濮阳、许昌、漯河、三门峡、南阳、商丘、信阳、周口、驻马店及济源示范区）的行政区划边界并集（数据源：阿里云 DataV GeoAtlas），<b>不画边界线</b>，省界之外统一渲染为画布背景色。它属于<b>行政区划近似</b>（河南省域全境），不是真实路网等时圈。</p>'),
    ('<p><b>景点照片</b>：带照片的站点由网络图片检索获取实拍照片，图钉详情底部逐张标注来源站点与原文链接，版权归原作者与来源平台所有，仅用于个人旅行规划参考；由公开名录批量导入的景点暂未配图。</p>',
     '<p><b>景点数据</b>：以公开 A 级旅游景区名录为底，并补充少量省内代表性地标；由公开名录批量导入的景点暂未配图，车程为按郑州出发高速里程折算的估算值（含上下高速缓冲），非实时路况，仅用于行程排序参考。</p>'),
    ('<p><b>携程外链</b>：景点详情里的携程链接指向<b>景点详情页</b>（形如 <code>you.ctrip.com/sight/anji686/55798.html</code>），不是搜索页；少数未匹配到详情页的景点退回该城市的景点列表页（不再使用带关键词的搜索链接）。</p>',
     '<p><b>携程外链</b>：景点详情里的携程链接在未匹配到景点详情页时退回郑州市景点列表页（不再使用带关键词的搜索链接）。</p>'),
    ('<p><b>坐标</b>：各景点经纬度用于在地图上定位；车程为按高速里程折算的估算值（含拥堵缓冲），非实时路况。</p>',
     '<p><b>坐标</b>：各景点经纬度已统一转换为 WGS84，用于在地图上定位。</p>'),
]

APP = [
    ("上海周边 3D 旅行地图 · 应用主体", "河南 3D 旅行地图 · 应用主体"),
    ("// 5 小时范围 = 景点覆盖城市 + 5 小时内可达城市的行政区划边界并集（make_region.py 生成）",
     "// 河南范围 = 河南省 18 个地市的行政区划边界并集（make_region_hn.py 生成）"),
    ("const PANO_DLAT = -0.6, PANO_DIST = 1200, PANO_PITCH = 0.74;",
     "const PANO_DLAT = 0.0, PANO_DIST = 800, PANO_PITCH = 0.74;"),
    ("""/* 全景取景：图幅中心略南移（画面下沿留白），拉远到 1200 km，俯角 0.74 rad。 */""",
     """/* 全景取景：河南图幅中心，距离 PANO_DIST（fit_view.mjs 实测回填，向上取整到 50 km 倍数），俯角 0.74 rad。 */"""),
    ("""/* 默认视角 = 全景取景 + 正俯视（2026-12-18 r93 需求 3）。
   俯视时可视范围：垂直 2×dist×tan(22.5°) ≈ 0.828×dist；dist=1200 ⇒ 约 994 km。
   经度沿用全景取景中心；纬度改用「实际有内容的纬度范围中点」—— 按图幅纬度中点-0.6° 取景时，
   最北景点（连云港花果山 34.54°）会被切到视口外 18px（r93 实测），改用内容中点后全部景点入画、四边留白 ≥24px。 */""",
     """/* 默认视角 = 全景取景 + 正俯视。
   俯视时可视范围：垂直 2×dist×tan(22.5°) ≈ 0.828×dist。
   经度用图幅中点；纬度改用「实际有内容的景点纬度范围中点」，
   使全部景点入画、四边留白 ≥24px（fit_view.mjs 实测校验）。 */"""),
    ("vex: 24.0, sunAz: 315", "vex: 20.0, sunAz: 315"),
    ("// 1× = 默认视角（= 全景取景距离 1200 km）", "// 1× = 默认视角（= 全景取景距离 PANO_DIST）"),
    ("""        vec3 c = vec3(0.310,0.522,0.278);                       //   2– 50 m 平原深绿
        c = band(h,   50.0,  150.0, vec3(0.545,0.725,0.388), c); //  50–150 m 浅绿
        c = band(h,  150.0,  300.0, vec3(0.820,0.808,0.420), c); // 150–300 m 黄绿
        c = band(h,  300.0,  500.0, vec3(0.933,0.741,0.345), c); // 300–500 m 麦黄
        c = band(h,  500.0,  800.0, vec3(0.871,0.569,0.302), c); // 500–800 m 橙棕
        c = band(h,  800.0, 1100.0, vec3(0.729,0.396,0.259), c); // 800–1100 m 棕红
        c = band(h, 1100.0, 1400.0, vec3(0.541,0.290,0.243), c); //1100–1400 m 深棕红
        c = band(h, 1400.0, 1700.0, vec3(0.937,0.925,0.914), c); // >1400 m 灰白（山巅）""",
     """        vec3 c = vec3(0.310,0.522,0.278);                       //   2– 100 m 平原深绿
        c = band(h,  100.0,  250.0, vec3(0.545,0.725,0.388), c); // 100–250 m 浅绿
        c = band(h,  250.0,  400.0, vec3(0.820,0.808,0.420), c); // 250–400 m 黄绿
        c = band(h,  400.0,  600.0, vec3(0.933,0.741,0.345), c); // 400–600 m 麦黄
        c = band(h,  600.0,  900.0, vec3(0.871,0.569,0.302), c); // 600–900 m 橙棕
        c = band(h,  900.0, 1300.0, vec3(0.729,0.396,0.259), c); // 900–1300 m 棕红
        c = band(h, 1300.0, 1800.0, vec3(0.541,0.290,0.243), c); //1300–1800 m 深棕红
        c = band(h, 1800.0, 2400.0, vec3(0.937,0.925,0.914), c); // >1800 m 灰白（山巅）"""),
    ("return (window.__CTRIP || {})[s.city] || 'https://you.ctrip.com/sight/shanghai2.html';",
     "return (window.__CTRIP || {})[s.city] || 'https://you.ctrip.com/sight/zhengzhou159.html';"),
    ("state.cam.lon = 121.47; state.cam.lat = 31.23; state.cam.dist = 78; state.cam.pitch = 1.02;",
     "state.cam.lon = 113.6254; state.cam.lat = 34.7466; state.cam.dist = 150; state.cam.pitch = 1.02;"),
    ("const LV_GATE = [1e9, 1e9, 900, 620, 420, 420];   // 各等级出现的最大镜头距离 dist",
     "const LV_GATE = [1e9, 1e9, 650, 500, 380, 380];   // 各等级出现的最大镜头距离 dist"),
    ("const NAME_GATE = [380, 380, 300, 250, 210, 210];   // 各等级出现名称的最大镜头距离 dist",
     "const NAME_GATE = [380, 380, 300, 250, 210, 210];   // 各等级出现名称的最大镜头距离 dist"),
    ("const ROAD_ZOOM_FAR = 1080, ROAD_ZOOM_NEAR = 300;",
     "const ROAD_ZOOM_FAR = 760, ROAD_ZOOM_NEAR = 220;"),
    ("`${SPOTS.length} 景点 · ${new Set(SPOTS.map(s => s.city)).size} 城市 · 5 小时范围`",
     "`${SPOTS.length} 景点 · ${new Set(SPOTS.map(s => s.city)).size} 城市 · 河南全域`"),
]

if __name__ == "__main__":
    patch("index_template.html", TLP)
    patch("app.js", APP)
    print("PATCH_DONE")
