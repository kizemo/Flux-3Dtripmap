"""极简 MVT（Mapbox Vector Tile）解码器 —— 零依赖，只取线/点几何与属性。

用途：make_roads.py / make_places.py 从矢量瓦片（OpenFreeMap，OpenMapTiles schema）
里取公路网与镇级地名，避免引入 protobuf / shapely 依赖。

只实现用得到的部分：Layer / Feature / Value 三层消息 + 命令式几何（MoveTo/LineTo/ClosePath）。
"""
import gzip
import math
import struct

# 几何类型
POINT, LINESTRING, POLYGON = 1, 2, 3


class _Buf:
    __slots__ = ("d", "p")

    def __init__(self, data):
        self.d = data
        self.p = 0

    def varint(self):
        d, p = self.d, self.p
        r = 0
        s = 0
        while True:
            b = d[p]
            p += 1
            r |= (b & 0x7F) << s
            if not b & 0x80:
                break
            s += 7
        self.p = p
        return r

    def field(self):
        k = self.varint()
        return k >> 3, k & 7

    def take(self, n):
        v = self.d[self.p:self.p + n]
        self.p += n
        return v

    def skip(self, wt):
        if wt == 0:
            self.varint()
        elif wt == 1:
            self.p += 8
        elif wt == 2:
            self.p += self.varint()
        elif wt == 5:
            self.p += 4
        else:
            raise ValueError("unsupported wire type %d" % wt)


def _packed_varints(buf):
    """读一个 packed uint32 字段（长度前缀已知），返回 int 列表。"""
    n = buf.varint()
    end = buf.p + n
    out = []
    while buf.p < end:
        out.append(buf.varint())
    return out


def _decode_value(raw):
    b = _Buf(raw)
    val = None
    while b.p < len(b.d):
        fn, wt = b.field()
        if wt == 2:
            val = b.take(b.varint()).decode("utf-8", "replace")
        elif wt == 5:
            val = struct.unpack("<f", b.take(4))[0]
        elif wt == 1:
            val = struct.unpack("<d", b.take(8))[0]
        elif wt == 0:
            val = b.varint()
        else:
            b.skip(wt)
    return val


def _decode_geometry(cmds):
    """命令序列 → [(x, y), ...] 的若干段（点/线/环）。"""
    x = y = 0
    parts, cur = [], []
    i, n = 0, len(cmds)
    while i < n:
        c = cmds[i]
        i += 1
        cid, cnt = c & 7, c >> 3
        if cid == 1:                      # MoveTo
            if cur:
                parts.append(cur)
            # MVT 的游标在整个要素内累计：新的 MoveTo 也是相对「上一段终点」的差分，
            # 不能重置为 (0,0)。旧代码在这里重置，导致 MultiLineString 的第 2 段及以后
            # 全被搬到瓦片左上角，真实位置上的路凭空消失（2026-12-13g 修复）。
            cur = []
            for _ in range(cnt):
                dx = cmds[i]
                dy = cmds[i + 1]
                i += 2
                x += (dx >> 1) ^ -(dx & 1)
                y += (dy >> 1) ^ -(dy & 1)
                cur.append((x, y))
        elif cid == 2:                    # LineTo
            for _ in range(cnt):
                dx = cmds[i]
                dy = cmds[i + 1]
                i += 2
                x += (dx >> 1) ^ -(dx & 1)
                y += (dy >> 1) ^ -(dy & 1)
                cur.append((x, y))
        elif cid == 7:                    # ClosePath
            if cur:
                cur.append(cur[0])
    if cur:
        parts.append(cur)
    return parts


def decode_tile(data):
    """返回 {layer_name: {"extent": int, "features": [{"type", "tags", "parts"}]}}。"""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    top = _Buf(data)
    layers = {}
    while top.p < len(top.d):
        fn, wt = top.field()
        if fn == 3 and wt == 2:
            raw = top.take(top.varint())
            name, keys, vals, extent, raw_feats = None, [], [], 4096, []
            lb = _Buf(raw)
            while lb.p < len(lb.d):
                f2, w2 = lb.field()
                if f2 == 1 and w2 == 2:
                    name = lb.take(lb.varint()).decode("utf-8", "replace")
                elif f2 == 2 and w2 == 2:
                    raw_feats.append(lb.take(lb.varint()))
                elif f2 == 3 and w2 == 2:
                    keys.append(lb.take(lb.varint()).decode("utf-8", "replace"))
                elif f2 == 4 and w2 == 2:
                    vals.append(_decode_value(lb.take(lb.varint())))
                elif f2 == 5 and w2 == 0:
                    extent = lb.varint()
                else:
                    lb.skip(w2)
            feats = []
            for fraw in raw_feats:          # tags 依赖 keys/values，必须等整层读完再解
                fb = _Buf(fraw)
                tags, gtype, geom = [], 2, []
                while fb.p < len(fb.d):
                    f3, w3 = fb.field()
                    if f3 == 2 and w3 == 2:
                        tags = _packed_varints(fb)
                    elif f3 == 3 and w3 == 0:
                        gtype = fb.varint()
                    elif f3 == 4 and w3 == 2:
                        geom = _packed_varints(fb)
                    else:
                        fb.skip(w3)
                props = {}
                for k in range(0, len(tags) - 1, 2):
                    ki, vi = tags[k], tags[k + 1]
                    props[keys[ki] if ki < len(keys) else ki] = vals[vi] if vi < len(vals) else vi
                feats.append({"type": gtype, "tags": props, "parts": _decode_geometry(geom)})
            if name:
                layers[name] = {"extent": extent, "features": feats}
        else:
            top.skip(wt)
    return layers


def tile_xy_to_lonlat(z, x, y, px, py, extent=4096):
    """瓦片内整数坐标 → 经纬度。"""
    n = 2.0 ** z
    lon = (x + px / extent) / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * (y + py / extent) / n))))
    return lon, lat
