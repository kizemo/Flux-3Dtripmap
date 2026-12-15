import io, os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_sea.py")
with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"

def nl(t):
    return t.replace("\n", EOL)

reps = [
    # 1) 先把后面那行 d_outside 定义改成注释（此时全文唯一）
    ("    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))",
     "    # d_outside 已在上面（field 的边界渐变因子）算过"),
    # 2) field：离岸层次 × 范围边界渐变因子
    ("    light = np.clip(1.0 - d_coast / D_COAST_KM, 0.0, 1.0)\n    field = light",
     "    # 「到 5 小时范围边界的距离」（圈内 = 0；出圈后按真实 km 增长）\n"
     "    d_outside = ndimage.distance_transform_edt(~inside, sampling=(px_lat_km * DOWN, px_lon_km * DOWN))\n"
     "    # 浅蓝程度 L = 离岸层次 × 边界渐变因子：\n"
     "    #   离岸层次：近岸最浅、远海渐深（D_COAST_KM，真实 km）\n"
     "    #   边界渐变：出圈后随「到 5 小时范围边界的距离」线性降到 0\n"
     "    #            ⇒ 浅蓝连续溶进遮罩深蓝，没有一刀切的硬边\n"
     "    light = np.clip(1.0 - d_coast / D_COAST_KM, 0.0, 1.0)\n"
     "    boundary = np.clip(1.0 - d_outside / D_BOUND_KM, 0.0, 1.0)\n"
     "    field = light * boundary"),
    # 3) vis（alpha 淡出）：改成单段线性（去掉平台段）
    ("    t = np.clip((D_FADE_KM - d_outside) / (D_FADE_KM - D_FLAT_KM), 0.0, 1.0)\n"
     "    vis = np.where(sea_s, t ** VIS_GAMMA, 0.0)",
     "    t = np.clip(1.0 - d_outside / D_FADE_KM, 0.0, 1.0)\n"
     "    vis = np.where(sea_s, t ** VIS_GAMMA, 0.0)"),
    # 4) 常量重新标定（真实 km；1 km ≈ 1.91 px，海面离岸最远 ~168 km、东缘离范围边界 ≤45 km）
    ("D_COAST_KM = 120.0    # 离岸多远完全变成深蓝（颜色渐变宽度 ⇒ 浅蓝色带宽度）",
     "D_COAST_KM = 400.0    # 离岸多远完全变成深蓝（离岸层次；取大值以压平舟山岛链处的等距线抖动）"),
    ("D_FLAT_KM = 15.0     # 平台段：离「5 小时范围」边界 15 km 内可见度保持 1（不透明的浅蓝海面）",
     "D_FLAT_KM = 15.0     # （已弃用：第 8 组起 alpha 淡出改为单段线性）"),
    ("D_FADE_KM = 60.0      # 平台之后用 45 km 把可见度线性降到 0（长渐变带）",
     "D_FADE_KM = 120.0     # 出圈后用 120 km 把海域可见度线性降到 0（alpha 淡出带 ≈ 230 px）\n"
     "D_BOUND_KM = 120.0    # 出圈后用 120 km 把浅蓝程度降到 0（颜色渐变带 ≈ 230 px）"),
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
print("PATCH10 OK ->", P)
