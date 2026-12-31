# -*- coding: utf-8 -*-
"""把 docs/img/*.png 转成同名 .jpg（README 用的就是 jpg）。"""
import os
from PIL import Image

IMG = os.path.join('docs', 'img')
NAMES = ['sketch-national', 'sketch-henan', 'sketch-kaifeng-city', 'map-henan', 'phone-sketch', 'phone-detail']
for n in NAMES:
    p = os.path.join(IMG, n + '.png')
    j = os.path.join(IMG, n + '.jpg')
    if not os.path.exists(p):
        print('MISSING', p)
        continue
    im = Image.open(p).convert('RGB')
    im.save(j, 'JPEG', quality=88, optimize=True)
    print('JPG', j, os.path.getsize(j), 'size=%dx%d' % im.size)
print('TOJPG OK')
