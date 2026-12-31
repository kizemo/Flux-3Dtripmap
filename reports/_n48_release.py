# -*- coding: utf-8 -*-
"""N47 round30：发布版本号 1.0.0.0 -> 1.1.0.0（安装器 / 版本资源 / 桌面 README / 打包脚本）

版本策略：1.0.0.0 是首个可装机版本；此后新增了「默认手绘底图 + 真实高程分层设色 + 南海诸岛与九段线
+ 省级地市渐进视图 + GPS/网络双模定位（定位不改视图）+ 定位权限指引弹窗」等一批用户可见能力，
按语义化版本取次版本号 1.1.0.0（功能新增、不破坏既有数据与链接结构）。

用法：py -3 -X utf8 reports\\_n48_release.py
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD_V = '1.0.0.0'
NEW_V = '1.1.0.0'


def read(rel):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        raise SystemExit('!! 缺文件：%s' % rel)
    return io.open(p, encoding='utf-8-sig' if rel.endswith('.nsi') else 'utf-8').read()


def write(rel, s, bom=False):
    p = os.path.join(ROOT, rel)
    enc = 'utf-8-sig' if bom else 'utf-8'
    with io.open(p, 'w', encoding=enc, newline='') as f:
        f.write(s)
    print('  写入 %s（%d B）' % (rel, os.path.getsize(p)))


def rep(s, old, new, tag, count=1):
    c = s.count(old)
    if c != count:
        raise SystemExit('!! 锚点未命中 %s：%d（期望 %d）' % (tag, c, count))
    return s.replace(old, new)


# 1) NSIS 安装器：版本号
rel = 'app/native/installer.nsi'
s = read(rel)
s = rep(s, '!define VERSION "%s"' % OLD_V, '!define VERSION "%s"' % NEW_V, 'nsi VERSION')
write(rel, s, bom=True)

# 2) Win32 版本资源：FILEVERSION / PRODUCTVERSION / FileVersion / ProductVersion
rel = 'app/native/tripmap.rc'
s = read(rel)
s = rep(s, ' FILEVERSION 1,0,0,0', ' FILEVERSION 1,1,0,0', 'rc FILEVERSION')
s = rep(s, ' PRODUCTVERSION 1,0,0,0', ' PRODUCTVERSION 1,1,0,0', 'rc PRODUCTVERSION')
s = rep(s, 'VALUE "FileVersion", "1.0.0.0"', 'VALUE "FileVersion", "%s"' % NEW_V, 'rc FileVersion')
s = rep(s, 'VALUE "ProductVersion", "1.0.0.0"', 'VALUE "ProductVersion", "%s"' % NEW_V, 'rc ProductVersion')
write(rel, s)

# 3) 桌面版 README：版本号 + 补定位能力说明
rel = 'app/README.txt'
s = read(rel)
s = rep(s, '中国 3D 旅行地图 · Windows 桌面版 (v1.0.0)',
        '中国 3D 旅行地图 · Windows 桌面版 (v%s)' % NEW_V, 'app README 版本')
s = rep(s, '运行 Flux-3Dtripmap-Setup-1.0.0.0.exe，按提示安装到',
        '运行 Flux-3Dtripmap-Setup-%s.exe，按提示安装到' % NEW_V, 'app README 安装器名')
s = rep(s, """  5A 渐进式景点标签、全国地名 9,005 条（省/市/县/镇）、省级地市边界
  与悬停交互（点击可进入地市全景）等，与网页版""",
        """  5A 渐进式景点标签、全国地名 9,005 条（省/市/县/镇）、省级地市边界
  与悬停交互（点击可进入地市全景）、GPS / 网络双模定位（定位只标点、不改视图）
  等，与网页版""", 'app README 定位说明')
write(rel, s)

# 4) 打包脚本：便携包文件名
rel = 'reports/pack_app.py'
s = read(rel)
s = rep(s, "'Flux-3Dtripmap-Portable-%s.zip'" % OLD_V, "'Flux-3Dtripmap-Portable-%s.zip'" % NEW_V, 'pack_app ZIP')
write(rel, s)

# 5) 门禁脚本：便携包文件名
rel = 'reports/check_n44_app_package.py'
s = read(rel)
s = rep(s, "'Flux-3Dtripmap-Portable-%s.zip'" % OLD_V, "'Flux-3Dtripmap-Portable-%s.zip'" % NEW_V, 'check_n44 ZIP')
write(rel, s)

print('RELEASE PATCH OK: %s -> %s' % (OLD_V, NEW_V))
