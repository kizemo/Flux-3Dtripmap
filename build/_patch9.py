import io, os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_sea.py")
with io.open(P, "r", encoding="utf-8-sig", newline="") as f:
    src = f.read()

EOL = "\r\n" if "\r\n" in src else "\n"

def nl(t):
    return t.replace("\n", EOL)

old = "    out = np.zeros((h, w, 3), dtype=np.uint8)"
new = """    # ---- 逐列海面几何诊断（2026-12-15，参数标定用）----
    print("col-diag (full-res x): sea_px  d_outside[min,max]  d_coast[min,max]")
    _sw = sea_s.shape[1]
    for _i in range(0, _sw, 16):
        _col = sea_s[:, _i]
        _n = int(_col.sum())
        if _n == 0:
            print("  x=%4d sea=0" % (_i * DOWN))
            continue
        _do = d_outside[_col, _i]
        _dc = d_coast[_col, _i]
        print("  x=%4d sea=%4d d_outside %5.0f..%5.0f d_coast %5.0f..%5.0f" % (
            _i * DOWN, _n, _do.min(), _do.max(), _dc.min(), _dc.max()))
    out = np.zeros((h, w, 3), dtype=np.uint8)"""

if nl(old) not in src:
    print("MISS anchor")
    sys.exit(2)
src = src.replace(nl(old), nl(new), 1)

with io.open(P, "w", encoding="utf-8-sig", newline="") as f:
    f.write(src)
print("PATCH9 OK")
