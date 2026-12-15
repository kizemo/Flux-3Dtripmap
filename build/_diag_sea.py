import os
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "build", "assets")

sea_p = os.path.join(A, "sea.png")
atlas_p = os.path.join(A, "atlas_clean.jpg")

im = np.asarray(Image.open(sea_p).convert("RGB")).astype(np.int16)
print("sea.png size (w,h) =", im.shape[1], im.shape[0])
chans = [("R flag", im[:, :, 0]), ("G field", im[:, :, 1]), ("B vis", im[:, :, 2])]
for name, ch in chans:
    d = np.abs(np.diff(ch, axis=1))
    r, c = np.unravel_index(int(np.argmax(d)), d.shape)
    print("%-8s max h-jump %3d at row %4d col %4d  (%d -> %d)   >30:%d  >60:%d" % (
        name, int(d.max()), r, c, int(ch[r, c]), int(ch[r, c + 1]),
        int((d > 30).sum()), int((d > 60).sum())))
    dr = np.abs(np.diff(ch, axis=0))
    r2, c2 = np.unravel_index(int(np.argmax(dr)), dr.shape)
    print("%-8s max v-jump %3d at row %4d col %4d  (%d -> %d)" % (
        name, int(dr.max()), r2, c2, int(ch[r2, c2]), int(ch[r2 + 1, c2])))

if os.path.exists(atlas_p):
    at = Image.open(atlas_p)
    print("atlas_clean size =", at.size, "mode", at.mode)

# 沿若干纹理行打印 field/vis 剖面（找台阶）
rows = [int(im.shape[0] * f) for f in (0.30, 0.45, 0.55, 0.65)]
for r in rows:
    prof = []
    for c in range(800, 1408, 40):
        prof.append("c%4d G%3d B%3d R%3d" % (c, im[r, c, 1], im[r, c, 2], im[r, c, 0]))
    print("row %4d: %s" % (r, " ".join(prof)))
