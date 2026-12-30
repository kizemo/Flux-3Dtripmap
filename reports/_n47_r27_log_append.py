# -*- coding: utf-8 -*-
"""把 round27 的「henan 强制重传」真实执行记录追加进部署日志（保持既有行尾格式）。

背景：三方比对发现远端 henan/index.html 是 round26 旧文件（同名同尺寸 ⇒ 续传逻辑跳过覆盖），
本轮修复 deploy_aiec.py 后重传一次；此处把该次执行的真实输出补录进部署日志，
使台账/交接文档回填脚本能从盘上日志读到这一笔（RE_STEP / RE_UP 格式）。

用法：py -3 -X utf8 reports/_n47_r27_log_append.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'reports', '_n47_r27_deploy.log')

BLOCK = [
    '',
    '--- 追加修正（2026-12-30）：三方比对发现远端 henan/index.html 仍是 round26 旧文件'
    '（同名同尺寸 => 续传逻辑跳过覆盖），修 deploy_aiec.py 后强制重传 ---',
    '本地已就位: E:\\办公文件\\L1网站\\tripmap\\henan/index.html  (12266829 bytes, sha256=ea3fe63d8b2b3832)',
    '--- STEP henan-fix : deploy_aiec.py --region henan ---',
    '上传: henan/index.html -> /var/www/wordpress/tripmap/henan/index.html  用时 26.6s  '
    '远端 12266829 bytes  sha256 ea3fe63d8b2b3832 / 远端 size-only => OK',
    '--- STEP henan-fix EXIT=0 ---',
    '--- 追加修正后三方比对：index/cn/sh/henan 四个文件服务器磁盘与本地产物逐字节一致；'
    '线上 HTTPS 仅多 Jetpack EditURI 105 B + Cloudflare beacon 367 B = 472 B 宿主注入 ---',
]


def main():
    raw = open(LOG, 'rb').read()
    eol = '\r\n' if b'\r\n' in raw else '\n'
    text = raw.decode('utf-8')
    if 'STEP henan-fix' in text:
        print('SKIP: 日志里已有 henan-fix 记录')
        return 0
    if not text.endswith(('\n', eol)):
        text += eol
    text += eol.join(BLOCK) + eol
    with open(LOG, 'wb') as f:
        f.write(text.encode('utf-8'))
    print('APPENDED: %s（%d B）' % (LOG, len(text.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
