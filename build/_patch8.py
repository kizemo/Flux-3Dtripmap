import io, os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_sea.py")
with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"

def nl(text):
    return text.replace("\n", EOL)

reps = [
    # ---- 1) 修单位错配：距离场在 1/DOWN 网格上算，sampling 必须乘 DOWN ----
    ("    d_coast_px = ndimage.distance_transform_edt(sea_s, sampling=(px_lat_km, px_lon_km))",
     "    d_coast_px = ndimage.distance_transform_edt(sea_s, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))"),
    ("    d_out_px = ndimage.distance_transform_edt(inside, sampling=(px_lat_km, px_lon_km))",
     "    d_out_px = ndimage.distance_transform_edt(inside, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))"),
    ("    d_core = ndimage.distance_transform_edt(~core, sampling=(px_lat_km, px_lon_km))",
     "    d_core = ndimage.distance_transform_edt(~core, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))"),
    ("    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km, px_lon_km))",
     "    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))"),
    # ---- 2) 打印真实尺度 ----
    ('    print("km per px (1/%d): lon %.4f  lat %.4f" % (DOWN, px_lon_km, px_lat_km))',
     '    print("km per px (FULL res): lon %.5f  lat %.5f  | dist-grid step = %d full px" % (px_lon_km, px_lat_km, DOWN))\n'
     '    print("grid w,h = %d x %d ; lon %.3f..%.3f lat %.3f..%.3f" % (w, h, lon0, lon1, lat_bot, lat_top))'),
    ("    vis = ndimage.gaussian_filter(vis, sigma=1.2)",
     "    vis = ndimage.gaussian_filter(vis, sigma=1.2)\n"
     "    # ---- 真实尺度诊断（2026-12-15 修正 4 倍单位错配后）----\n"
     "    _sd = d_coast[sea_s]\n"
     "    print('d_coast(km) in sea: p50=%.1f p90=%.1f p99=%.1f max=%.1f' % (\n"
     "        np.percentile(_sd, 50), np.percentile(_sd, 90), np.percentile(_sd, 99), _sd.max()))\n"
     "    _os = (~inside) & sea_s\n"
     "    if _os.any():\n"
     "        print('d_outside(km) outside-sea: p50=%.1f p90=%.1f max=%.1f' % (\n"
     "            np.percentile(d_outside[_os], 50), np.percentile(d_outside[_os], 90), d_outside[_os].max()))\n"
     "    else:\n"
     "        print('d_outside: no sea outside region')"),
    # ---- 3) 参数改标（单位修正后重新标定）----
    ("D_COAST_KM = 160.0    # 离岸多远完全变成深蓝（颜色渐变宽度 ⇒ 浅蓝色带宽度）",
     "D_COAST_KM = 120.0    # 离岸多远完全变成深蓝（颜色渐变宽度 ⇒ 浅蓝色带宽度）"),
    ("D_FADE_KM = 82.0      # 平台之后用 67 km 把可见度线性降到 0（长渐变带 ≈ 128px），",
     "D_FADE_KM = 60.0      # 平台之后用 45 km 把可见度线性降到 0（长渐变带）"),
    ("                      # 且必须在图幅东缘（距海岸 ~76 km）之前降完 ⇒ 海面不被图幅边界切断",
     "                      # 2026-12-15：距离场此前在 1/4 降采样网格上算却按全分辨率像素给 sampling\n"
     "                      #           ⇒ 所有 km 距离被低估 4 倍，已修正（sampling 乘 DOWN）"),
]

for old, new in reps:
    old_n = nl(old)
    if old_n not in src:
        print("MISS: %s" % old.splitlines()[0][:70])
        sys.exit(2)
    cnt = src.count(old_n)
    src = src.replace(old_n, nl(new))
    print("HIT x%d : %s" % (cnt, old.splitlines()[0][:70]))

with io.open(P, "w", encoding="utf-8-sig", newline="") as f:
    f.write(src)
print("PATCH8 OK ->", P)
