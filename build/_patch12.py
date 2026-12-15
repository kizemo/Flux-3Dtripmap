import io, os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_sea.py")
with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"

def nl(t):
    return t.replace("\n", EOL)

reps = [
    # 1) field 不再乘「到行政区边界的距离」因子（该场在海岸/岛链处骤变 ⇒ 硬边）
    ("    light = np.clip(1.0 - d_coast / D_COAST_KM, 0.0, 1.0)\n"
     "    boundary = np.clip(1.0 - d_outside / D_BOUND_KM, 0.0, 1.0)\n"
     "    field = light * boundary",
     "    light = np.clip(1.0 - d_coast / D_COAST_KM, 0.0, 1.0)\n"
     "    field = light"),
    # 2) vis（alpha 淡出）改由「离岸距离」驱动 —— d_coast 是平滑场，d_outside 不是
    ("    t = np.clip(1.0 - d_outside / D_FADE_KM, 0.0, 1.0)\n"
     "    vis = np.where(sea_s, t ** VIS_GAMMA, 0.0)",
     "    t = np.clip(1.0 - d_coast / D_FADE_KM, 0.0, 1.0)\n"
     "    vis = np.where(sea_s, t ** VIS_GAMMA, 0.0)"),
    # 3) 常量重新标定
    ("D_COAST_KM = 400.0    # 离岸多远完全变成深蓝（离岸层次；取大值以压平舟山岛链处的等距线抖动）",
     "D_COAST_KM = 150.0    # 离岸多远完全变成深蓝（颜色带；图幅最东一列海面离岸最远 ~168 km ⇒ 取 150 让东缘化进背景）"),
    ("D_FADE_KM = 120.0     # 出圈后用 120 km 把海域可见度线性降到 0（alpha 淡出带 ≈ 230 px）",
     "D_FADE_KM = 150.0     # 离岸多远海域可见度降到 0（alpha 淡出带；与颜色带同步 ⇒ 海面连续化进背景）"),
    ("D_BOUND_KM = 120.0    # 出圈后用 120 km 把浅蓝程度降到 0（颜色渐变带 ≈ 230 px）",
     "D_BOUND_KM = 120.0    # （已弃用：第 10 组起颜色/可见度统一由离岸距离场驱动）"),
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
print("PATCH12 OK ->", P)
