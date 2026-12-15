import io, os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_sea.py")
with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"

def nl(t):
    return t.replace("\n", EOL)

reps = [
    # 1) 离岸距离场：灰度开运算，抹掉「海上小岛」造成的局部极小值（舟山岛链的浅蓝斑块）
    ("    d_coast_px = ndimage.distance_transform_edt(sea_s, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))",
     "    d_coast_px = ndimage.distance_transform_edt(sea_s, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))\n"
     "    # 2026-12-15：灰度开运算 —— 消除「海上小岛」造成的离岸距离局部极小值，\n"
     "    # 否则舟山岛链一带海面会冒出浅蓝斑块，与相邻深蓝形成台阶（探针 Δ=113）。\n"
     "    d_coast_px = ndimage.grey_opening(d_coast_px, size=5)"),
    # 2) 海标记只在海侧羽化，陆地侧强制 0（去掉 wat 依赖后圈外陆地 alpha≠0，撞 A1 判据）
    ("    flag = ndimage.gaussian_filter(sea_s.astype(np.float32), sigma=0.8)",
     "    # 2026-12-15：海标记只在海侧羽化，陆地侧强制 0 ——\n"
     "    # 否则陆地边缘残留海标记，海域 alpha 不再依赖 wat 后圈外陆地片元 alpha≠0（撞 mask_south A1）。\n"
     "    flag = np.where(sea_s, ndimage.gaussian_filter(sea_s.astype(np.float32), sigma=0.8), 0.0)"),
    # 3) alpha 带加长
    ("D_FADE_KM = 150.0     # 离岸多远海域可见度降到 0（alpha 淡出带；与颜色带同步 ⇒ 海面连续化进背景）",
     "D_FADE_KM = 250.0     # 离岸多远海域可见度降到 0（alpha 淡出带 ≈ 540 px；先变深色再渐隐 ⇒ 更缓）"),
]

for old, new in reps:
    o = nl(old)
    if o not in src:
        print("MISS: %s" % old.splitlines()[0][:70])
        sys.exit(2)
    cnt = src.count(o)
    src = src.replace(o, nl(new))
    print("HIT x%d : %s" % (cnt, old.splitlines()[0][:70]))

with io.open(P, "w", encoding="utf-8-sig", newline="") as f:
    f.write(src)
print("PATCH13 OK ->", P)
