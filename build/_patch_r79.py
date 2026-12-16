# -*- coding: utf-8 -*-
"""2026-12-16 需求 1/2/3 落地补丁：app.js + make_sea.py + build_html.py。
每个替换都断言「恰好命中 1 次」，命中数不对就整体放弃、不写盘。"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")


def patch(path, pairs):
    with io.open(path, encoding="utf-8") as f:
        src = f.read()
    out = src
    for i, (old, new) in enumerate(pairs):
        cnt = out.count(old)
        if cnt != 1:
            print("!! %s 补丁 #%d 命中 %d 次（应为 1），放弃写盘" % (os.path.basename(path), i, cnt))
            return False
        out = out.replace(old, new)
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(out)
    print("ok  %s  (%d 处)" % (os.path.basename(path), len(pairs)))
    return True


# ---------------- app.js ----------------
APP_OLD_ADMIN_ANCHOR = r'''  g = 0;
  while (g++ < 6) {
    let hit = false;
    for (const a of bareCity) {'''
APP_NEW_ADMIN_ANCHOR = r'''  /* 2026-12-16 需求 1：通用行政区前缀剥离。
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
    for (const a of bareCity) {'''

APP_OLD_SUFFIX_ANCHOR = r'''  g = 0;
  while (g++ < 4) {
    const t = n.replace(NAME_SUFFIX, '').trim();'''
APP_NEW_SUFFIX_ANCHOR = r'''  stripAdmin();                               // 裸城市名剥完可能又露出「市…」，再走一遍
  g = 0;
  while (g++ < 4) {
    const t = n.replace(NAME_SUFFIX, '').trim();'''

APP_OLD_ROADUNI = r'''const roadUni = {
  uRoadW: { value: 1 }, uLift: { value: 0.5 }, uSize: { value: new THREE.Vector2(MW, MH) },
  uRoadPx: { value: ROAD_MIN_HALF_PX }, uPxScale: { value: 1000 },
  uViewport: { value: new THREE.Vector2(1600, 950) }
};'''
APP_NEW_ROADUNI = r'''const roadUni = {
  uRoadW: { value: 1 }, uLift: { value: 0.5 }, uSize: { value: new THREE.Vector2(MW, MH) },
  uRoadPx: { value: ROAD_MIN_HALF_PX }, uPxScale: { value: 1000 },
  uViewport: { value: new THREE.Vector2(1600, 950) },
  // 2026-12-16 需求 3：道路专用遮罩（roadmask.png）。uRoadMaskOn=0 时退回按 uMask 裁剪。
  uRoadMask: { value: null }, uRoadMaskOn: { value: 0 }
};'''

APP_OLD_UNI = r'''      uVex: uni.uVex, uMask: uni.uMask, uMaskOn: uni.uMaskOn,'''
APP_NEW_UNI = r'''      uVex: uni.uVex, uMask: uni.uMask, uMaskOn: uni.uMaskOn,
      uRoadMask: roadUni.uRoadMask, uRoadMaskOn: roadUni.uRoadMaskOn,'''

APP_OLD_FS_DECL = r'''      uniform sampler2D uMask; uniform float uMaskOn; uniform vec3 uColor; uniform vec3 uColor2;'''
APP_NEW_FS_DECL = r'''      uniform sampler2D uMask; uniform float uMaskOn; uniform vec3 uColor; uniform vec3 uColor2;
      uniform sampler2D uRoadMask; uniform float uRoadMaskOn;'''

APP_OLD_FS_M = r'''        float m = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r) * uMaskOn;'''
APP_NEW_FS_M = r'''        float mMask = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r);
        float mRoad = smoothstep(0.47, 0.53, texture2D(uRoadMask, vUv).r);
        float m = mix(mMask, mRoad, uRoadMaskOn) * uMaskOn;'''

APP_OLD_LOADMASK = r'''async function loadMask() {
  const url = window.__MASK;
  if (!url) return null;'''
APP_NEW_LOADMASK = r'''/* 道路专用遮罩（make_sea.py → roadmask.png，2026-12-16 需求 3）：255 = 道路不可见。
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
  if (!url) return null;'''

# ---------------- make_sea.py ----------------
SEA_OLD_CONST = r'''RESCUE_SEA_KM = 30.0     # 离海 ≤ 该值才救援（内陆圈外陆地保持遮罩）'''
SEA_NEW_CONST = r'''RESCUE_SEA_KM = 30.0     # 离海 ≤ 该值才救援（内陆圈外陆地保持遮罩）

# 2026-12-16 需求 2：窄海湾沿水面测地生长
D_WIDE_KM = 1.2          # 测地生长只穿过离岸 > 该值的宽水面（窄河被挡住，不会被吞进海）
D_GEO_KM = 60.0          # 测地距离上限（实测：象山港 / 宁海湾连通块上限 55.5 km，乐清湾 51.4 km）
GEO_FILL_PX = 4          # 抵达后把 4 格（≈2 km）内的水面一并并入（岸线贴边的窄水带）
GEO_MAX_ITERS = 800      # chamfer 传播轮数上限（每 4 轮查一次收敛，提前停）

# 2026-12-16 需求 3：跨海公路救援
ROAD_RESCUE_KM = 150.0   # 跨海公路离范围内陆地 ≤ 该值才救援（且所在折线必须与范围内陆地相连）
ROAD_DILATE_PX = 3       # 公路栅格膨胀 3 px，保证 ribbon 整体落在可见区内'''


SEA_OLD_GEO_FN = r'''def main():'''
SEA_NEW_GEO_FN = r'''def _geodesic(src, passable, kx, ky, cap_km):
    """沿 passable 掩膜的 chamfer 测地距离（km），从 src 出发，上限 cap_km。"""
    kd = float(np.hypot(kx, ky))
    d = np.where(src, 0.0, np.inf).astype(np.float32)
    P = np.pad(d, 1, constant_values=np.inf)
    for it in range(GEO_MAX_ITERS):
        cur = P[1:-1, 1:-1]
        m = cur.copy()
        m = np.minimum(m, P[:-2, 1:-1] + ky)
        m = np.minimum(m, P[2:, 1:-1] + ky)
        m = np.minimum(m, P[1:-1, :-2] + kx)
        m = np.minimum(m, P[1:-1, 2:] + kx)
        m = np.minimum(m, P[:-2, :-2] + kd)
        m = np.minimum(m, P[:-2, 2:] + kd)
        m = np.minimum(m, P[2:, :-2] + kd)
        m = np.minimum(m, P[2:, 2:] + kd)
        m = np.where(passable | src, np.minimum(m, cap_km + 1.0), np.inf)
        if it % 4 == 3 and np.array_equal(m, cur):
            break
        P[1:-1, 1:-1] = m
    return P[1:-1, 1:-1]


def main():'''


SEA_OLD_BLOCK = r'''    d_core = ndimage.distance_transform_edt(~core_big, sampling=(px_lat_km, px_lon_km))
    sea_s = water_s & (d_core <= D_SEA_KM)
    # 只保留与核心连通的部分（防止隔着一段陆地跳到别处的水面）
    lab2, n2 = ndimage.label(sea_s)
    keep2 = np.unique(lab2[core_big])
    keep2 = keep2[keep2 > 0]
    sea_s = np.isin(lab2, keep2)
    del lab2
    gate = ndimage.binary_dilation(sea_s, iterations=GATE_DILATE_PX)'''
SEA_NEW_BLOCK = r'''    d_core = ndimage.distance_transform_edt(~core_big, sampling=(px_lat_km, px_lon_km))
    sea_s = water_s & (d_core <= D_SEA_KM)
    # 只保留与核心连通的部分（防止隔着一段陆地跳到别处的水面）
    lab2, n2 = ndimage.label(sea_s)
    keep2 = np.unique(lab2[core_big])
    keep2 = keep2[keep2 > 0]
    sea_s = np.isin(lab2, keep2)
    del lab2
    # 2026-12-16 需求 2：窄海湾（象山港 / 宁海湾 / 乐清湾）离核心的**欧氏**距离 > D_SEA_KM，
    # 虽与海连通却拿不到闸门 ⇒ 水面按底图水色画成浅蓝。补一条「沿水面测地生长」：
    #   · 只允许穿过宽水面（离岸 > D_WIDE_KM），窄河（钱塘江 / 苏州河 …）被挡住，不会被吞进海；
    #   · 测地上限 D_GEO_KM（实测：象山港 / 宁海湾连通块上限 55.5 km，乐清湾 51.4 km；
    #     太湖 / 巢湖 / 洪泽湖 / 鄱阳湖 / 长江南京段在 1/4 网格上与海不连通 ⇒ 天然排除）；
    #   · 抵达后把 GEO_FILL_PX 格内的水面一并并入（岸线贴边的窄水带）。
    wide = water_s & (d_coast > D_WIDE_KM)
    geod = _geodesic(core_big, wide, px_lon_km, px_lat_km, D_GEO_KM)
    reached = wide & (geod <= D_GEO_KM)
    near = ndimage.binary_dilation(reached, iterations=GEO_FILL_PX) & water_s
    _added = int((near & ~sea_s).sum())
    sea_s = sea_s | near
    print("geodesic sea: reached px %d  added px %d  sea frac %.4f"
          % (int(reached.sum()), _added, sea_s.mean()))
    gate = ndimage.binary_dilation(sea_s, iterations=GATE_DILATE_PX)'''


SEA_OLD_MASK_TAIL = r'''    print("mask written: outside ratio %.4f  bytes %d" % (ratio, os.path.getsize(dstm)))'''
SEA_NEW_MASK_TAIL = r'''    print("mask written: outside ratio %.4f  bytes %d" % (ratio, os.path.getsize(dstm)))

    # ---------------- 道路专用遮罩 roadmask.png ----------------
    # 2026-12-16 需求 3：连接大陆与海岛、海岛之间的公路必须完整显示。
    # 根因：道路片元着色器按 uMask 裁剪，而跨海桥 / 堤所在海面属「范围外」(mask=255) ⇒ 整段被裁掉。
    # 做法：另出一张**只给道路层**用的遮罩 —— 范围内陆地照旧可见，另外把
    #   「压在海闸门水面 ∧ 所在折线至少有一个顶点落在范围内陆地 ∧ 离范围内陆地 ≤ ROAD_RESCUE_KM」
    # 的公路栅格置为可见。不动 mask.png ⇒ 圈外陆地 / 湖河不会被带出来。
    roads_p = os.path.join(A, "roads.json")
    rm_stats = {"polylines": 0, "connected": 0, "rescuePx": 0}
    if os.path.exists(roads_p):
        import base64
        import struct
        rj = json.load(open(roads_p, encoding="utf-8"))
        raw = base64.b64decode(rj["data"])
        q = float(rj["meta"].get("quant", 10000))
        allimg = Image.new("L", (N, N), 0)
        conimg = Image.new("L", (N, N), 0)
        da = ImageDraw.Draw(allimg)
        dc = ImageDraw.Draw(conimg)
        p = 0
        nb = len(raw)
        n_poly = 0
        n_conn = 0
        while p + 12 <= nb:
            ci, cnt = struct.unpack_from("<HH", raw, p)
            qx, qy = struct.unpack_from("<ii", raw, p + 4)
            p += 12
            lons = [qx / q]
            lats = [qy / q]
            for _ in range(1, cnt):
                if p + 4 > nb:
                    break
                dx, dy = struct.unpack_from("<hh", raw, p)
                p += 4
                qx += dx
                qy += dy
                lons.append(qx / q)
                lats.append(qy / q)
            if len(lons) < 2:
                continue
            xs = (np.asarray(lons) + 180.0) / 360.0
            xs = (xs - u0) / (u1 - u0) * N
            ys = (0.5 - merc_y(np.asarray(lats)) / (2 * np.pi) - v0) / (v1 - v0) * N
            xs = np.clip(xs, 0, N - 1)
            ys = np.clip(ys, 0, N - 1)
            px = list(zip(xs.tolist(), ys.tolist()))
            da.line(px, fill=255, width=1)
            n_poly += 1
            ix = np.clip(xs.astype(np.int64), 0, N - 1)
            iy = np.clip(ys.astype(np.int64), 0, N - 1)
            if bool(final_inside[iy, ix].any()):
                dc.line(px, fill=255, width=1)
                n_conn += 1
        road_con = np.asarray(conimg, dtype=np.uint8) > 127
        gate_up = np.asarray(Image.fromarray((gate * 255).astype(np.uint8))
                             .resize((N, N), Image.BILINEAR)) > 127
        ins_s2 = np.asarray(Image.fromarray((final_inside * 255).astype(np.uint8))
                            .resize((w, h), Image.BILINEAR)) > 127
        d_land = ndimage.distance_transform_edt(~ins_s2, sampling=(px_lat_km, px_lon_km))
        near_land_up = np.asarray(Image.fromarray(((d_land <= ROAD_RESCUE_KM) * 255).astype(np.uint8))
                                  .resize((N, N), Image.BILINEAR)) > 127
        rescue_road = road_con & gate_up & near_land_up & (~final_inside)
        rescue_road = ndimage.binary_dilation(rescue_road, iterations=ROAD_DILATE_PX)
        rm_visible = final_inside | rescue_road
        rm_stats = {"polylines": n_poly, "connected": n_conn, "rescuePx": int(rescue_road.sum())}
        print("roadmask: polylines %d  connected %d  rescue px %d"
              % (n_poly, n_conn, int(rescue_road.sum())))
    else:
        print("!! 缺 roads.json：roadmask 退化为 mask（跨海公路仍会被裁）")
        rm_visible = final_inside
    outr = np.where(rm_visible, 0, 255).astype(np.uint8)
    dstr = os.path.join(A, "roadmask.png")
    Image.fromarray(outr, "L").save(dstr, optimize=True)
    print("roadmask written: hidden ratio %.4f  bytes %d"
          % (float((outr == 255).mean()), os.path.getsize(dstr)))
    json.dump({"built": "make_sea.py", "size": [N, N],
               "rescueKm": ROAD_RESCUE_KM, "dilatePx": ROAD_DILATE_PX,
               "bytes": os.path.getsize(dstr), **rm_stats},
              open(os.path.join(A, "roadmask.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)'''


# ---------------- build_html.py ----------------
HTML_OLD = r'''    ctrip_p = os.path.join(A, "ctrip.json")'''
HTML_NEW = r'''    roadmask_p = os.path.join(A, "roadmask.png")
    roadmask_js = ""
    if os.path.exists(roadmask_p):
        # 道路专用遮罩（make_sea.py）：255 = 道路不可见；跨海公路救援
        roadmask_js = "window.__ROADMASK='data:image/png;base64," + b64_file(roadmask_p) + "';\n"
    else:
        print("!! 缺 roadmask.png：跨海公路按范围遮罩裁剪（先跑 python build\\make_sea.py）")
    ctrip_p = os.path.join(A, "ctrip.json")'''

HTML_OLD2 = r'''        + sea_js + mask_js + ctrip_js + extra'''
HTML_NEW2 = r'''        + sea_js + mask_js + roadmask_js + ctrip_js + extra'''


def main():
    ok = True
    ok &= patch(os.path.join(B, "app.js"), [
        (APP_OLD_ADMIN_ANCHOR, APP_NEW_ADMIN_ANCHOR),
        (APP_OLD_SUFFIX_ANCHOR, APP_NEW_SUFFIX_ANCHOR),
        (APP_OLD_ROADUNI, APP_NEW_ROADUNI),
        (APP_OLD_UNI, APP_NEW_UNI),
        (APP_OLD_FS_DECL, APP_NEW_FS_DECL),
        (APP_OLD_FS_M, APP_NEW_FS_M),
        (APP_OLD_LOADMASK, APP_NEW_LOADMASK),
    ])
    ok &= patch(os.path.join(B, "make_sea.py"), [
        (SEA_OLD_CONST, SEA_NEW_CONST),
        (SEA_OLD_GEO_FN, SEA_NEW_GEO_FN),
        (SEA_OLD_BLOCK, SEA_NEW_BLOCK),
        (SEA_OLD_MASK_TAIL, SEA_NEW_MASK_TAIL),
    ])
    ok &= patch(os.path.join(B, "build_html.py"), [
        (HTML_OLD, HTML_NEW),
        (HTML_OLD2, HTML_NEW2),
    ])
    print("PATCH", "OK" if ok else "ABORTED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
