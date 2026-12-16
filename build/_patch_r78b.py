# -*- coding: utf-8 -*-
"""2026-12-16 补丁 b：给探针暴露海域闸门（seaAtGeo），便于按像素判定「海域 = 背景色」。
每处断言恰好命中 1 次，否则整体报错不写盘。"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "build", "app.js")
fails = []


def sub(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        fails.append("%s: 命中 %d 次（应为 1）" % (tag, n))
        return text
    print("  ok  %s" % tag)
    return text.replace(old, new)


app = io.open(APP, encoding="utf-8").read()

app = sub(app, "let maskState = null;", "let maskState = null;\nlet seaState = null;   // 海域闸门场（sea.png R 通道），仅供探针按像素判定", "seaState 声明")

app = sub(app, "    uni.uSea.value = t;\n",
          "    uni.uSea.value = t;\n    seaState = { data: id.data, W: c.width, H: c.height };\n",
          "loadSeaField 记录 seaState")

app = sub(app,
          "    maskAtGeo: (lon, lat) => { const [u, v] = uvOfLonLat(lon, lat); return maskAt(u, v); },",
          "    maskAtGeo: (lon, lat) => { const [u, v] = uvOfLonLat(lon, lat); return maskAt(u, v); },\n"
          "    seaAtGeo: (lon, lat) => {\n"
          "      const [u, v] = uvOfLonLat(lon, lat);\n"
          "      if (!seaState) return 0;\n"
          "      const px = clamp(Math.floor(u * seaState.W), 0, seaState.W - 1);\n"
          "      const py = clamp(Math.floor(v * seaState.H), 0, seaState.H - 1);\n"
          "      return seaState.data[(py * seaState.W + px) * 4] / 255;\n"
          "    },",
          "__app.seaAtGeo")

if fails:
    print("\n!! 补丁未应用：")
    for f in fails:
        print("   " + f)
    sys.exit(1)

io.open(APP, "w", encoding="utf-8", newline="").write(app)
print("\nwritten: app.js %d B" % os.path.getsize(APP))
