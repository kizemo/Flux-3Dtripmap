# -*- coding: utf-8 -*-
"""app.js 补丁（第二次尝试）：原 #5 锚点 `float m = smoothstep(...) * uMaskOn;`
在 app.js 里命中 3 次（底图着色器也用同一行），这里换成带 `varying float vEdge;`
上下文的锚点（只有道路着色器有 vEdge）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _patch_r79 as P

OLD = r'''      varying vec2 vUv; varying float vEdge;
      void main(){
        float m = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r) * uMaskOn;'''
NEW = r'''      varying vec2 vUv; varying float vEdge;
      void main(){
        float mMask = smoothstep(0.47, 0.53, texture2D(uMask, vUv).r);
        float mRoad = smoothstep(0.47, 0.53, texture2D(uRoadMask, vUv).r);
        float m = mix(mMask, mRoad, uRoadMaskOn) * uMaskOn;'''

ok = P.patch(os.path.join(P.B, "app.js"), [
    (P.APP_OLD_ADMIN_ANCHOR, P.APP_NEW_ADMIN_ANCHOR),
    (P.APP_OLD_SUFFIX_ANCHOR, P.APP_NEW_SUFFIX_ANCHOR),
    (P.APP_OLD_ROADUNI, P.APP_NEW_ROADUNI),
    (P.APP_OLD_UNI, P.APP_NEW_UNI),
    (P.APP_OLD_FS_DECL, P.APP_NEW_FS_DECL),
    (OLD, NEW),
    (P.APP_OLD_LOADMASK, P.APP_NEW_LOADMASK),
])
print("PATCH", "OK" if ok else "ABORTED")
sys.exit(0 if ok else 1)
