# 2026-12-18d: 回读线上实体（部署 + purge 之后），比哈希 + 统计本轮新标记
import hashlib

P = r'G:\SH_tripmap\build\_tmp_online_r90.html'
LOCAL_SHA = '5d9d9f69ee154c48126cdb4abb6e5f038b952ec8a6f3f888dffb241b31ae034a'

b = open(P, 'rb').read()
s = b.decode('utf-8', 'replace')
sha = hashlib.sha256(b).hexdigest()

print('online bytes =', len(b))
print('online sha256 =', sha)
print('local  sha256 =', LOCAL_SHA)
print('SHA MATCH =', sha == LOCAL_SHA)
print('--- new markers ---')
print('water droplet path  =', s.count('M12 2.5c4.4 5 7 8.4 7 11.4'))
print('mountain path       =', s.count('M12 3.6 20.8 19.6H3.2Z'))
print('elev icon path      =', s.count('M12 4.4 20 19.6H4Z'))
print('stroke-linejoin     =', s.count('stroke-linejoin="round"'))
print('droppedRings marker =', s.count('droppedRings'))
print('new help text       =', s.count('水系名（湖 / 河）同样带水滴图标'))
print('exclave help text   =', s.count('行政飞地'))
print('--- old markers (应为 0) ---')
print('old mountain char   =', s.count('\u26f0'))
print('old ▲ char          =', s.count('\u25b2'))
