# -*- coding: utf-8 -*-
"""把 build/assets/levels.json 的 A 级旅游景区等级合入 data/spots.json（幂等）。

合入字段（插在 city 之后，保持可读）：
  level   : '5A' / '4A' / '3A' / '2A' / '1A'，未评级为 null
  area    : 官方名录中的景区全称；未评级时为「未评级（原因）」说明
  lvConf  : 数据置信度 high / medium / low（low = 口径存疑，界面会标出）

用法：python build/merge_levels.py
"""
import collections
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOTS = os.path.join(ROOT, 'data', 'spots.json')
LEVELS = os.path.join(ROOT, 'build', 'assets', 'levels.json')


def main():
    with io.open(SPOTS, encoding='utf-8') as f:
        data = json.load(f)
    with io.open(LEVELS, encoding='utf-8') as f:
        lv = json.load(f)['levels']

    spots = data['spots']
    ids = [s['id'] for s in spots]
    missing = [i for i in ids if i not in lv]
    extra = [k for k in lv if k not in ids]
    if missing or extra:
        print('!! id 不匹配，终止：missing=%s extra=%s' % (missing, extra))
        return 1

    merged = []
    for s in spots:
        info = lv[s['id']]
        out = {}
        for k, v in s.items():
            out[k] = v
            if k == 'city':
                out['level'] = info.get('level')
                out['area'] = info.get('area')
                out['lvConf'] = info.get('confidence')
        if 'level' not in out:
            out['level'] = info.get('level')
            out['area'] = info.get('area')
            out['lvConf'] = info.get('confidence')
        merged.append(out)
    data['spots'] = merged

    with io.open(SPOTS, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')

    cnt = collections.Counter((s.get('level') or '无') for s in merged)
    low = [s['id'] for s in merged if s.get('lvConf') == 'low']
    print('spots=%d' % len(merged))
    print('levels=%s' % json.dumps(dict(cnt), ensure_ascii=False, sort_keys=True))
    print('low_confidence=%s' % json.dumps(low, ensure_ascii=False))
    print('bytes=%d' % os.path.getsize(SPOTS))
    return 0


if __name__ == '__main__':
    sys.exit(main())
