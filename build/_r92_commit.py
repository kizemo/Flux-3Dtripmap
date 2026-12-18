# -*- coding: utf-8 -*-
"""r92 提交：显式列路径 git add（禁 -A），并还原被门禁链覆盖的历史证据目录。

用法：python build\\_r92_commit.py "<英文提交标题>"
"""
import subprocess
import sys

ROOT = r'G:\SH_tripmap'

PATHS = [
    'SH_tripmap.html',
    'build/app.js',
    'build/app.css',
    'data/spots.json',
    'docs/handoff-2026-12-18f.md',
    'build/_probe_r92.mjs',
    'build/_probe_r92_dup_labels.mjs',
    'build/_run_gates_r92.ps1',
    'build/_r92_online_check.py',
    'build/_r92_run_all.py',
    'build/_r92_t2s_diag.py',
    'build/_r92_t2s_fix.py',
    'build/_r92_dup_diag.py',
    'build/_r92_dup_clusters.py',
    'build/_r92_merge_dupes.py',
    'build/_r92_merge_dupes.txt',
    'build/_r92_r89_dup_records.py',
    'build/_r92_r89_dup_records.txt',
    'build/_r92_spots_backup_premerge.json',
    'build/_r92_fill_handoff.py',
    'build/_r92_commit.py',
    'build/_r92_ack.md',
    'build/_r92_run_all.log',
    'build/_r92_final_report.txt',
    'build/_r92_probe.txt',
    'build/_r92_probes.log',
    'build/_r92_probes2.log',
    'build/_r92_dup_labels.txt',
    'build/_r92_dup_diag.txt',
    'build/_r92_dup_clusters.txt',
    'build/_r92_t2s.txt',
    'build/_r92_t2s_fix.txt',
    'build/_r92_taohua.png',
    'build/_gates_r92_summary.txt',
    'build/logs/gates_r92',
]


def sh(args, check=True):
    p = subprocess.run(args, cwd=ROOT, capture_output=True)
    out = (p.stdout or b'').decode('utf-8', 'replace') + (p.stderr or b'').decode('utf-8', 'replace')
    print('>>> ' + ' '.join(args))
    if out.strip():
        print(out.strip()[:4000])
    print('    EXIT=%d' % p.returncode)
    if check and p.returncode != 0:
        raise SystemExit('命令失败: ' + ' '.join(args))
    return p.returncode, out


if __name__ == '__main__':
    title = sys.argv[1] if len(sys.argv) > 1 else 'fix(r92): dedupe scenic labels and raise hovered mountain labels'
    # 门禁链里的 _probe_r90/_probe_r89 会覆盖历史证据目录 ⇒ 提交前还原
    sh(['git', 'checkout', '--', 'build/logs/gates_r90/', 'build/logs/gates_r89/'], check=False)
    sh(['git', 'add', '--'] + PATHS, check=False)
    st = sh(['git', 'status', '--porcelain'], check=False)[1]
    print('--- 暂存区状态 ---')
    print(st[:6000])
    sh(['git', 'commit', '-m', title], check=False)
    sh(['git', 'log', '--oneline', '-3'], check=False)
    sh(['git', 'status', '--porcelain'], check=False)
