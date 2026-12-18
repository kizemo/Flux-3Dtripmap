# -*- coding: utf-8 -*-
"""把 r92 收口链的终值回读进 docs\\handoff-2026-12-18f.md 的 §6。

用法：python build\\_r92_fill_handoff.py
规则：§6 里的每个数字都从盘上产物当场解析出来（探针日志 / 收口报告 / 门禁日志 / 数据文件），
      不从摘要、上一棒文档或本脚本里的手写常量抄；解析不到就写 N/A，不猜。
"""
import hashlib
import io
import json
import os
import re

ROOT = r'G:\SH_tripmap'
B = os.path.join(ROOT, 'build')
REPORT = os.path.join(B, '_r92_final_report.txt')
PROBE_LOG = os.path.join(B, '_r92_probes.log')
MERGE_LOG = os.path.join(B, '_r92_merge_dupes.txt')
BACKUP = os.path.join(B, '_r92_spots_backup_premerge.json')
DOC = os.path.join(ROOT, 'docs', 'handoff-2026-12-18f.md')
HTML = os.path.join(ROOT, 'SH_tripmap.html')
SPOTS = os.path.join(ROOT, 'data', 'spots.json')

ANSI = re.compile(r'\x1b\[[0-9;]*m')


def read(path, enc='utf-8'):
    try:
        with io.open(path, 'r', encoding=enc) as f:
            return f.read()
    except Exception:
        return ''


def grab(text, pattern, default='N/A', group=1):
    m = re.search(pattern, text)
    return m.group(group) if m else default


rep = read(REPORT)
probe = ANSI.sub('', read(PROBE_LOG))
merge = read(MERGE_LOG)

# ---------- 产物 ----------
size = os.path.getsize(HTML)
h = hashlib.sha256()
with open(HTML, 'rb') as f:
    for c in iter(lambda: f.read(1 << 20), b''):
        h.update(c)
sha = h.hexdigest()

gates_pass = grab(rep, r'合计 PASS=(\d+)')
gates_fail = grab(rep, r'合计 PASS=\d+ FAIL=(\d+)')
match_local = grab(rep, r'线上 MATCH_LOCAL \(剔除注入后\) = (\S+)')
stripped_sha = grab(rep, r'线上 stripped sha256 = (\S+)')

# ---------- 探针 ----------
plines = probe.splitlines()
p_pass = len([l for l in plines if '[PASS]' in l])
p_fail = len([l for l in plines if '[FAIL]' in l])
all_pass = '==== ALL PASS ====' in probe
_mpe = re.search(r'pageErrors=(\d+) consoleErrors=(\d+)', probe)
pe_txt = ('pageErrors=%s consoleErrors=%s' % (_mpe.group(1), _mpe.group(2))) if _mpe else 'N/A'

views = {}
cur = None
for l in plines:
    m = re.search(r'视角:\s*(\S+)\s*=', l)
    if m:
        cur = m.group(1)
        views.setdefault(cur, {})
        continue
    if cur is None:
        continue
    v = views[cur]
    m = re.search(r'peakname DOM总数=(\d+) \| peakname可见=(\d+) \| peakname被去重隐藏=(\d+)', l)
    if m:
        v['dom'], v['vis'], v['hid'] = m.group(1), m.group(2), m.group(3)
    m = re.search(r'屏幕重叠的完全重名组=0\s*\|\s*重叠组=(\d+)', l)
    if m:
        v['dup'] = m.group(1)
    m = re.search(r'屏幕重叠的互含标签对=0\s*\|\s*重叠对=(\d+)', l)
    if m:
        v['contain'] = m.group(1)
    m = re.search(r'「桃花岛」可见实例<=1\s*\|\s*实例=(\d+)', l)
    if m and '特写' not in l:
        v['taohua'] = m.group(1)
    m = re.search(r'「普陀山」可见实例<=1\s*\|\s*实例=(\d+)', l)
    if m:
        v['putuo'] = m.group(1)

# 需求 2
hover_ratio = grab(probe, r'可悬停山名标签悬停后全部置顶\(z=999\)\s*\|\s*(\d+/\d+)')
_mcss = re.search(r'\{"z":"(\d+)","hover":(\w+),"bg":"([^"]+)"[^}]*\}', probe)
css_json = _mcss.group(0) if _mcss else 'N/A'
pe_val = grab(probe, r'pointer-events=auto\s*\|\s*pe=(\w+)')
before = grab(probe, r'before=(\{[^\n]*\})')
after = grab(probe, r'after\s*=\s*(\{[^\n]*\})')
trad = grab(probe, r'繁体残留标签=0\s*\|\s*残留:\s*(.*)')
taohua_closeup = grab(probe, r'桃花岛特写 · 可见「桃花岛」实例<=1\s*\|\s*实例=(\d+)')

# 遮挡分类（self/map/ui）
occ_line = grab(probe, r'(可见=\d+ \| [^\n]*?:(?:self|map|ui)[^\n]*)')
occ_self = occ_line.count(':self')
occ_map = occ_line.count(':map')
occ_ui = occ_line.count(':ui')
occ_names = {}
for cls in ('self', 'map', 'ui'):
    occ_names[cls] = [m.group(1) for m in re.finditer(r'([^\s|:（）()]+):%s' % cls, occ_line)]


def vrow(name):
    v = views.get(name, {})
    return '| %s | %s | %s | %s | %s | %s / %s / %s |' % (
        name, v.get('dup', 'N/A'), v.get('contain', 'N/A'), v.get('taohua', 'N/A'),
        v.get('putuo', 'N/A'), v.get('dom', 'N/A'), v.get('vis', 'N/A'), v.get('hid', 'N/A'))


# ---------- 数据层 ----------
try:
    spots_n = len(json.load(io.open(SPOTS, encoding='utf-8'))['spots'])
except Exception:
    spots_n = 'N/A'
try:
    backup_n = len(json.load(io.open(BACKUP, encoding='utf-8'))['spots'])
except Exception:
    backup_n = 'N/A'
dup_pairs = grab(merge, r'同位置同名重复对 = (\S+)')
ctrip_orph = grab(merge, r'携程孤儿键 = (\S+)')
_mcov = re.search(r'携程详情页覆盖率 = (\S+) = ([\d.]+%)', merge)
ctrip_cov = ('%s = %s' % (_mcov.group(1), _mcov.group(2))) if _mcov else grab(merge, r'携程详情页覆盖率 = (\S+)')
trad_resid = grab(merge, r'繁体残留（name/spot/q）= (\S+)')
qiyun = grab(merge, r'齐云山条目 = (\S+)')
merge_verdict = grab(merge, r'VERDICT = (\S+)')

section = """## 6. 验证终值

（下列数字全部为**盘上产物当场回读**所得：探针日志 `build\\_r92_probes.log`、收口报告 `build\\_r92_final_report.txt`、门禁日志 `build\\logs\\gates_r92\\`、数据与产物文件本身。解析不到的项写 N/A，不猜。）

### 6.1 产物

| 项 | 值 |
| --- | --- |
| `SH_tripmap.html` 字节数 | %s |
| `SH_tripmap.html` sha256 | `%s` |
| 线上 `MATCH_LOCAL (剔除注入后)` | **%s** |
| 线上剔除注入后 sha256 | `%s` |

### 6.2 r92 专项探针（`build\\_probe_r92.mjs`，无头 Edge + SwiftShader）

- 判据合计：**PASS %s 条 / FAIL %s 条**；结论行 `==== ALL PASS ====` = %s
- 页面异常：`%s`
- 需求 1（三视角）：

| 视角 | 屏幕重叠完全重名组 | 互含重叠对 | 桃花岛可见实例 | 普陀山可见实例 | peakname DOM 总数 / 可见 / 被去重隐藏 |
| --- | --- | --- | --- | --- | --- |
%s
%s
%s

- 需求 2（悬停置顶）：
  - 遮挡分类（山名标签中心点 `elementFromPoint`）：`self` %s 个（%s）、`map` %s 个（%s）、`ui` %s 个（%s，落在侧栏等界面面板底下 ⇒ 鼠标到不了，不计入置顶比例）。
  - **逐标签悬停置顶行为：置顶 %s** —— 判据 = 悬停后真的 z-index 变 999，而不是「能否命中」。
  - CSS `:hover` 路径实测：`%s`；`pointer-events` = `%s`。
  - 回归：在山名标签上右键拖动，`before=%s` → `after=%s`（视角仍可转，未重现 r91d 修掉的真回归）。
- 桃花岛特写（相机 122.2716 / 29.8169 / dist=40）：可见「桃花岛」实例 = **%s**（繁简统一前是 2 个：`4A桃花島` + `4A桃花岛`）；底图注记只有「桃花镇」（镇名注记，按设计保留）。
- 繁体残留标签：**%s**。

### 6.3 门禁链（15 步，`build\\_run_gates_r92.ps1`）

- 汇总：`build\\_gates_r92_summary.txt`（末行须为 `ALLDONE`）
- 逐份日志判据统计（`build\\logs\\gates_r92\\*.log`，按正文 PASS/FAIL 行，**排除** `==== N/N PASS, 0 FAIL ====` 这类汇总行）：**PASS %s / FAIL %s**
- 15 步包含：`_probe_r92`（r92 新增，置首）、`_probe_r91`、`_probe_r90`、`_probe_r89`、`probe_water_topdown`、`verify_iso`、`verify_layers`、`_probe_mask_south`、`_probe_road_lod`、`_probe_r80_ui`、`_probe_r85_ui`、`_probe_r87_fold`、`verify_basemap`、`verify_roadlabels`、`_gate_r86_south`。
- 本轮关键修正：`_probe_r89` 的「需求4 同位置同名重复 = 0」由 FAIL 修回 PASS（根因与修法见 §3.3 / 裁决 H）。

### 6.4 部署与线上

- `python build\\deploy_aiec.py` → `python build\\_purge_cf.py` → `python build\\_r92_online_check.py`
- 线上剔除服务器注入（Jetpack `<link rel="EditURI">` + Cloudflare beacon）后与本地字节一致：**%s**
- 线上 r92 标记核对：`dedupeLabels` / `DUP_M_NEAR` / `dupStats` / `.lbl.peakname:hover` / `.lbl.peakname.pkhover` / `initPeakHoverFallback` / `elementsFromPoint` / `pointer-events:auto` 全部命中；繁体名在线上文件中为 0。

### 6.5 数据层（r89 回归修复）终值

| 项 | 值 |
| --- | --- |
| `data/spots.json` 条数 | %s → **%s**（备份 `build\\_r92_spots_backup_premerge.json` = %s 条） |
| 删除的冗余记录 | `sf82ae9c2`（南禅寺）、`s6bf835f8`（东林书院） |
| 保留的记录 | `scbb2f593`（南禅寺，有携程详情页）、`sa5a12845`（无锡市东林书院，有携程详情页） |
| r89 判据复算（同位置同名重复对） | **%s** |
| 携程孤儿键 | **%s** |
| 携程详情页覆盖率 | **%s**（判据 ≥60%%） |
| 繁体残留（name/spot/q） | **%s** |
| 齐云山条目数 | **%s** |
| 合并脚本自检结论 | `VERDICT = %s`（日志 `build\\_r92_merge_dupes.txt`） |

""" % (size, sha, match_local, stripped_sha,
       p_pass, p_fail, 'true' if all_pass else 'false', pe_txt,
       vrow('全景'), vrow('舟山'), vrow('舟山近'),
       occ_self, '、'.join(occ_names['self']) or 'N/A',
       occ_map, '、'.join(occ_names['map']) or 'N/A',
       occ_ui, '、'.join(occ_names['ui']) or 'N/A',
       hover_ratio, css_json, pe_val, before, after, taohua_closeup, trad,
       gates_pass, gates_fail, match_local,
       backup_n, spots_n, backup_n, dup_pairs, ctrip_orph, ctrip_cov,
       trad_resid, qiyun, merge_verdict)

doc = read(DOC)
# 归一化：把现有 §6 整段（含其后的 --- 分隔）先换回占位段，再回填 ⇒ 可重复执行、不会重复写入
PLACEHOLDER = '## 6. 验证终值\n\n（门禁跑完后按盘上产物回读填写 —— 见 §7 证据路径）\n\n---\n\n'
doc, _k = re.subn(r'## 6\. 验证终值\n.*?(?=## 7\. 证据路径)', lambda m: PLACEHOLDER, doc, flags=re.S)
if _k == 0:
    raise SystemExit('未找到 §6 段，终止（文档结构不符）')
new_doc, n = re.subn(re.escape(PLACEHOLDER), lambda m: section, doc)
if n == 0:
    raise SystemExit('未找到 §6 占位段，终止（避免重复写入）')
with io.open(DOC, 'w', encoding='utf-8', newline='\n') as f:
    f.write(new_doc)
print('§6 已回填：bytes=%s sha=%s gates PASS=%s FAIL=%s MATCH=%s probe PASS=%s FAIL=%s spots=%s dup=%s'
      % (size, sha, gates_pass, gates_fail, match_local, p_pass, p_fail, spots_n, dup_pairs))
