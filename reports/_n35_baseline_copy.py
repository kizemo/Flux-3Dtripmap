# -*- coding: utf-8 -*-
"""留存 N34 基线构建副本（N35 门禁用同一套探针对比「改前 / 改后」）。

绝对路径调用（cd 之后紧跟写文件会被本地安全策略拦截）。
"""
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'dist', 'cn')
DST = os.path.join(ROOT, 'dist', 'base_n34')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

n = sum(len(f) for _, _, f in os.walk(DST))
idx = os.path.join(DST, 'index.html')
out = {
    'src_index_bytes': os.path.getsize(os.path.join(SRC, 'index.html')),
    'dst_index_bytes': os.path.getsize(idx),
    'files': n,
    'dst': DST,
}
with open(os.path.join(ROOT, 'reports', '_n35', 'baseline_copy.json'), 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print('BASELINE_COPY_OK ' + json.dumps(out, ensure_ascii=False))
