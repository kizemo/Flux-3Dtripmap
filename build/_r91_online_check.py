# -*- coding: utf-8 -*-
"""r91 线上回读：拉 https://www.aiec.fun/tripmap/ 与本地 SH_tripmap.html 比对 sha256 + 本轮新标记。"""
import hashlib, io, os, urllib.request

ROOT = r'G:\SH_tripmap'
LOCAL = os.path.join(ROOT, 'SH_tripmap.html')
TMP = os.path.join(ROOT, 'build', '_tmp_online_r91.html')
URL = 'https://www.aiec.fun/tripmap/'

req = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0 r91-check', 'Cache-Control': 'no-cache'})
with urllib.request.urlopen(req, timeout=120) as r:
    b = r.read()
with io.open(TMP, 'wb') as f:
    f.write(b)

lb = open(LOCAL, 'rb').read()
lsha = hashlib.sha256(lb).hexdigest()
osha = hashlib.sha256(b).hexdigest()
s = b.decode('utf-8', 'replace')

print('local  bytes =', len(lb))
print('online bytes =', len(b))
print('local  sha256 =', lsha)
print('online sha256 =', osha)
print('SHA MATCH =', lsha == osha)
print('--- r91 新标记（线上出现次数）---')
print('lvchk 勾选框类      =', s.count('lvchk'))
print('lyPeakName 山名开关 =', s.count('lyPeakName'))
print('peakNameOn 状态位   =', s.count('peakNameOn'))
print('peakname 样式类     =', s.count('lbl peakname'))
# 注意：build/app.css 里的字面量是**无空格**形式（rgba(6,26,14,.92)），
# 浏览器 getComputedStyle 才补空格成 'rgba(6, 26, 14, 0.92)'。这里必须按源码形式匹配。
print('山名底色 rgba(6,26,14   =', s.count('rgba(6,26,14'))
print('水系底色 rgba(16,104,152=', s.count('rgba(16,104,152'))
print('河道底色 rgba(12,74,130 =', s.count('rgba(12,74,130'))
print('--- 数据量标记 ---')
print('window.__SPOTS 出现 =', s.count('window.__SPOTS'))
print('敕木山 / 怀玉山 / 圣井山 =', s.count('敕木山'), s.count('怀玉山'), s.count('圣井山'))
