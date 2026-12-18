# -*- coding: utf-8 -*-
"""2026-12-18 r93 补丁 b：把「自然风景区」整体纳入可剥后缀。

背景：简称规则把「风景区」剥掉后，「苏州花山自然风景区」留下半截词「花山自然」。
      「自然」是修饰「风景区」的通用限定词，与「保护区」不同（后者是法定地名用词，必须保留），
      因此新增一个**更长的分支**「自然风景区」，让剥后缀一步到位得到「花山」。

做法：先扫描 data/spots.json，列出所有原始名含「自然风景区」的条目（影响面体检），
      再对 4 处后缀表做幂等替换（同一行内改，不增删行 ⇒ 文件行号不变）。
"""
import io, json, os, re, sys

ROOT = r'G:\SH_tripmap'
REPORT = os.path.join(ROOT, 'build', '_r93_residue.txt')

# ---------------------------------------------------------------- 1) 影响面体检
with io.open(os.path.join(ROOT, 'data', 'spots.json'), encoding='utf-8') as f:
    d = json.load(f)
spots = d['spots'] if isinstance(d, dict) else d
hits = []
for s in spots:
    nm = s.get('name') or ''
    if '自然风景区' in nm:
        hits.append('id=%s | name=%s | city=%s | area=%s | level=%s'
                    % (s.get('id'), nm, s.get('city'), s.get('area'), s.get('level')))
lines = ['数据层原始名含「自然风景区」的条目：%d 条' % len(hits)] + hits
with io.open(REPORT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines) + '\n')
print('\n'.join(lines))
if len(hits) > 20:
    print('!! 影响面过大（>%d 条），中止替换' % 20)
    sys.exit(1)

# ---------------------------------------------------------------- 2) 幂等替换
def patch(path, pairs):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding='utf-8') as f:
        txt = f.read()
    orig = txt
    for old, new in pairs:
        if new in txt and old not in txt:
            continue                                    # 已改过
        n = txt.count(old)
        assert n == 1, '锚点 %r 在 %s 命中 %d 次（期望 1）' % (old, path, n)
        txt = txt.replace(old, new)
    if txt != orig:
        with io.open(full, 'w', encoding='utf-8', newline='') as f:
            f.write(txt)
        print('patched %s' % path)
    else:
        print('skip (已幂等) %s' % path)

# 2.1 app.js —— 唯一显示层规则
patch('build/app.js', [(
    '|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|',
    '|旅游景区|自然风景区|风景区|景区|旅游区|度假区|国家森林公园|')])

# 2.2 dedupe_spots_pass2.py —— 流水线去重归一表（与 app.js 同源）
patch('build/dedupe_spots_pass2.py', [(
    "旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|",
    "旅游度假区|风景旅游区|风景名胜区|旅游景区|自然风景区|风景区|景区|旅游区|度假区|")])

# 2.3 merge_spots_r91.py —— 合并脚本后缀表
patch('build/merge_spots_r91.py', [(
    '"考古遗址公园", "水利风景区", "生态旅游区",',
    '"考古遗址公园", "水利风景区", "自然风景区", "生态旅游区",')])

# 2.4 skill 脚本 check_shortnames.py —— 清洗表 + 应剥集合
skill_py = os.path.join(ROOT, 'skill-tripmap', 'scripts', 'check_shortnames.py')
with io.open(skill_py, encoding='utf-8') as f:
    stxt = f.read()
before = stxt
stxt = stxt.replace("'风景区'", "'自然风景区', '风景区'")
with io.open(skill_py, 'w', encoding='utf-8', newline='') as f:
    f.write(stxt)
print('patched skill-tripmap/scripts/check_shortnames.py（替换 %d 处 \'风景区\' 列表项）'
      % (before.count("'风景区'")))

# ---------------------------------------------------------------- 3) 复核
print('--- 复核：所有含「自然风景区」的行 ---')
for path in ('build/app.js', 'build/dedupe_spots_pass2.py', 'build/merge_spots_r91.py',
             'skill-tripmap/scripts/check_shortnames.py'):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding='utf-8') as f:
        for i, ln in enumerate(f, 1):
            if '自然风景区' in ln:
                print('%s:%d  %s' % (path, i, ln.rstrip()[:160]))
print('OK')
