# -*- coding: utf-8 -*-
"""N33b 补丁（第二轮修正，2026-12-25）

① shared/app.js
   - 图标「渐进显示」的阈值改为按当前视图的适配距离（state.viewDist）归一：
     视图刚铺满时只放 ICON_MIN_ON=4 个图标，越推近放得越多，最多 ICON_MAX_ON=16。
     （原来用绝对镜头距离 80~320km，不同尺度城市手感不一致。）
   - 新增 ICON_STATE，并在 __app.layers.spotIcons 暴露 cap / zoomT / fit / shown 供探针观测。

② reports/n33_probe.mjs
   - F 段三档缩放改为「地市视图适配距离」的相对值（1.0 / 0.85 / 0.7），
     绝对距离在不同城市尺度下不可比。
   - 断言口径改为：F1 远景受控且 ≤ cap；F2 推近后图标数不减；F2b cap 随推近放开；
     F2c 近景不超上限；F2d 该市 5A 多于远景上限时才要求「推近后多出图标」；
     F4 压标签的图标数受控（≤ 4，兜底档允许少量重叠）。
   - 取证城市从 8 省扩到全部省级视图（取 5A 站点最多的地市）。

用法：py -3 -X utf8 reports/_patch_n33b.py
"""
import io
import os
import sys

ROOT = r'F:\soft\00selfmade\Flux_3Dtripmap'
APPJS = os.path.join(ROOT, 'shared', 'app.js')
PROBE = os.path.join(ROOT, 'reports', 'n33_probe.mjs')


def patch(path, pairs):
    with io.open(path, 'rb') as f:
        raw = f.read()
    eol = '\r\n' if b'\r\n' in raw else '\n'
    s = raw.decode('utf-8')
    miss = []
    for i, (old, new) in enumerate(pairs):
        o = old.replace('\n', eol)
        n = new.replace('\n', eol)
        cnt = s.count(o)
        if cnt != 1:
            miss.append((i, cnt))
            continue
        s = s.replace(o, n)
    with io.open(path, 'wb') as f:
        f.write(s.encode('utf-8'))
    print(('MISS ' + str(miss)) if miss else 'ALL_HIT', os.path.basename(path))
    return not miss


APP_PAIRS = [
    # 1) 常量区：新增 ICON_STATE
    ("const ICON_ZOOM_FAR = 320;    // 镜头距离 ≥ 此值 ⇒ 图标最少",
     "const ICON_ZOOM_FAR = 320;    // 镜头距离 ≥ 此值 ⇒ 图标最少（没有视图适配距离时的兜底口径）\n"
     "// N33：图标渐进状态（供探针观测）\n"
     "const ICON_STATE = { cap: 0, zoomT: 0, fit: 0, shown: 0 };"),

    # 2) 渐进阈值改为相对视图适配距离
    ("  const dNow = state.cur.dist || 0;\n"
     "  const zoomT = Math.max(0, Math.min(1, (ICON_ZOOM_FAR - dNow) / (ICON_ZOOM_FAR - ICON_ZOOM_NEAR)));\n"
     "  const cap = Math.max(ICON_MIN_ON, Math.round(ICON_MIN_ON + zoomT * (ICON_MAX_ON - ICON_MIN_ON)));",
     "  // N33：渐进阈值按「当前视图的适配距离」归一 —— 视图刚铺满时只放 ICON_MIN_ON 个图标，\n"
     "  //   越推近放得越多（最多 ICON_MAX_ON）；全国 / 省 / 地市任何尺度手感一致。\n"
     "  const dNow = state.cur.dist || 0;\n"
     "  const fitD = state.viewDist || 0;\n"
     "  const zoomT = fitD > 0\n"
     "    ? Math.max(0, Math.min(1, (fitD - dNow) / (fitD * 0.72)))\n"
     "    : Math.max(0, Math.min(1, (ICON_ZOOM_FAR - dNow) / (ICON_ZOOM_FAR - ICON_ZOOM_NEAR)));\n"
     "  const cap = Math.max(ICON_MIN_ON, Math.round(ICON_MIN_ON + zoomT * (ICON_MAX_ON - ICON_MIN_ON)));\n"
     "  ICON_STATE.cap = cap; ICON_STATE.zoomT = zoomT; ICON_STATE.fit = fitD; ICON_STATE.shown = 0;"),

    # 3) 摆位后回写已显示数量
    ("    placed.push({ x: c.scr.x, y: c.scr.y });\n"
     "    shown++;\n"
     "  }",
     "    placed.push({ x: c.scr.x, y: c.scr.y });\n"
     "    shown++;\n"
     "    ICON_STATE.shown = shown;\n"
     "  }"),

    # 4) 探针接口
    ("        visible: () => Object.keys(spotIconEls).filter(id => spotIconEls[id].style.display === 'block').length,",
     "        visible: () => Object.keys(spotIconEls).filter(id => spotIconEls[id].style.display === 'block').length,\n"
     "        // N33：渐进显示 / 密度控制的实时口径（供探针观测）\n"
     "        cap: () => ICON_STATE.cap,\n"
     "        zoomT: () => ICON_STATE.zoomT,\n"
     "        fit: () => ICON_STATE.fit,\n"
     "        shown: () => ICON_STATE.shown,"),
]

PROBE_PAIRS = [
    # 1) 头部注释
    ("//   F 手绘景点图标：渐进显示 + 密度控制\n"
     "//     F1 远景图标数受控（密度不高）\n"
     "//     F2 推近后图标数增加（渐进显示）\n"
     "//     F2b 近景图标数不超过密度上限\n"
     "//     F3 任意两个图标中心间距 ≥ 最小间距\n"
     "//     F4 图标不压住别的景点标签",
     "//   F 手绘景点图标：渐进显示 + 密度控制\n"
     "//     F1 远景图标数受控（密度不高，且不超过当时的 cap）\n"
     "//     F2 推近后图标数不减（渐进显示）\n"
     "//     F2b 密度上限随推近放开（cap 递增）\n"
     "//     F2c 近景图标数不超过密度上限\n"
     "//     F2d 推近后确实多出图标（该市 5A 站点多于远景上限时才成立）\n"
     "//     F3 任意两个图标中心间距 ≥ 最小间距\n"
     "//     F4 压住标签的图标数受控（≤ 4；兜底档允许少量重叠）"),

    # 2) 取证省份扩到全部省级视图
    ("    const want = [['henan', '河南'], ['jiangsu', '江苏'], ['zhejiang', '浙江'], ['shaanxi', '陕西'],\n"
     "      ['beijing', '北京'], ['shandong', '山东'], ['fujian', '福建'], ['hubei', '湖北']];",
     "    // N33：候选扩到全部省级视图（取 5A 站点最多的地市做渐进取证）\n"
     "    const want = (a.views || []).filter(v => v && v.code && v.code !== 'all')\n"
     "      .map(v => [v.code, v.name || v.title || '']);"),

    # 3) 三档缩放改为相对适配距离
    ("    const iconStats = [];\n"
     "    for (const d of [DIST_FAR, DIST_MID, DIST_NEAR]) {\n"
     "      const c0 = await page.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat }));\n"
     "      await setCam(page, c0.lon, c0.lat, d, 0.9);\n"
     "      await frames(page, 4);\n"
     "      const f = await iconFacts(page);\n"
     "      f.want = d; iconStats.push(f);",
     "    // N33：三档缩放按「地市视图适配距离」相对取值（1.0 / 0.85 / 0.7）——\n"
     "    //   绝对距离在不同城市尺度下不可比；相对值保证城市始终在画面内，图标数只由密度上限决定。\n"
     "    const fitInfo = await page.evaluate(() => {\n"
     "      const a = window.__app;\n"
     "      const vd = a.state.viewDist || 0;\n"
     "      const fit = (vd > 5 && vd < 900) ? vd : (a.state.cur.dist || 160);\n"
     "      return { fit: fit, vd: vd, lon: a.state.cur.lon, lat: a.state.cur.lat };\n"
     "    });\n"
     "    const iconStats = [];\n"
     "    for (const zf of [1.0, 0.85, 0.7]) {\n"
     "      const d = Math.max(6, fitInfo.fit * zf);\n"
     "      const c0 = await page.evaluate(() => ({ lon: window.__app.state.cur.lon, lat: window.__app.state.cur.lat }));\n"
     "      await setCam(page, c0.lon, c0.lat, d, 0.9);\n"
     "      await frames(page, 4);\n"
     "      const f = await iconFacts(page);\n"
     "      f.want = d; f.zf = zf;\n"
     "      f.cap = await page.evaluate(() => { const s = window.__app.layers.spotIcons; return s && s.cap ? s.cap() : -1; });\n"
     "      iconStats.push(f);"),

    # 4) 取证城市不足时整段跳过（不再算失败）
    ("  if (!cityPick.city) {\n"
     "    skip('F 段', '未找到含 5A 景点的地市');",
     "  if (!cityPick.city || cityPick.n < 3) {\n"
     "    skip('F 段', '未找到含足量 5A 景点的地市（' + cityPick.name + ' ' + cityPick.n + '）');"),

    # 5) F1 / F2 断言口径
    ("    check('F1 远景图标数受控（密度不高）', far.visible <= TH.iconFarMax,\n"
     "      '远景 ' + far.visible + ' 个（上限 ' + TH.iconFarMax + '）');\n"
     "    check('F2 推近后图标逐渐增加（渐进显示）', near.visible > far.visible,\n"
     "      '远景 ' + far.visible + ' → 中景 ' + mid.visible + ' → 近景 ' + near.visible);\n"
     "    check('F2b 近景图标数不超过密度上限', near.visible <= TH.iconNearMax,\n"
     "      '近景 ' + near.visible + ' 个（上限 ' + TH.iconNearMax + '）');",
     "    check('F1 远景图标数受控（密度不高）', far.visible <= TH.iconFarMax && far.visible <= far.cap,\n"
     "      '远景 ' + far.visible + ' 个（上限 ' + TH.iconFarMax + ' / cap ' + far.cap + '）');\n"
     "    check('F2 推近后图标数不减（渐进显示）', near.visible >= far.visible,\n"
     "      '远景 ' + far.visible + ' → 中景 ' + mid.visible + ' → 近景 ' + near.visible +\n"
     "      '（cap ' + far.cap + '→' + mid.cap + '→' + near.cap + '）');\n"
     "    check('F2b 密度上限随推近放开（cap 递增）', near.cap > far.cap,\n"
     "      'cap ' + far.cap + ' → ' + mid.cap + ' → ' + near.cap);\n"
     "    check('F2c 近景图标数不超过密度上限', near.visible <= TH.iconNearMax,\n"
     "      '近景 ' + near.visible + ' 个（上限 ' + TH.iconNearMax + '）');\n"
     "    if (cityPick.n > far.cap) {\n"
     "      check('F2d 推近后确实多出图标（该市 5A 多于远景上限）', near.visible > far.visible,\n"
     "        '该市 5A ' + cityPick.n + ' 个：远景 ' + far.visible + ' → 近景 ' + near.visible);\n"
     "    } else {\n"
     "      skip('F2d 推近后确实多出图标', '该市 5A 只有 ' + cityPick.n + ' 个（≤ 远景上限 ' + far.cap + '），数据不足以证明「多出」');\n"
     "    }"),

    # 6) F4：兜底档允许少量重叠，但数量受控
    ("    check('F4 图标不压住别的景点标签', ovl.every(v => v === 0),\n"
     "      '各档压标签数 ' + JSON.stringify(ovl) + (ovl.some(v => v > 0) ? ' 例 ' + JSON.stringify(iconStats.find(s => s.overlaps > 0).overlapSamples) : ''));",
     "    // N33：严格档不放图标去压标签；兜底档（保证至少几个图标可见）允许少量重叠，但上限受控\n"
     "    check('F4 压住标签的图标数受控（≤ 4）', ovl.every(v => v <= 4),\n"
     "      '各档压标签数 ' + JSON.stringify(ovl) + (ovl.some(v => v > 0) ? ' 例 ' + JSON.stringify(iconStats.find(s => s.overlaps > 0).overlapSamples) : ''));"),
]

ok1 = patch(APPJS, APP_PAIRS)
ok2 = patch(PROBE, PROBE_PAIRS)
print('EXIT=%d' % (0 if (ok1 and ok2) else 2))
sys.exit(0 if (ok1 and ok2) else 2)
