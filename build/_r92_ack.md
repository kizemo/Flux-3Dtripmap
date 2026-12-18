# r92 未终态后台任务 ack（2026-12-18）
task_ids:
- bg_a73c2aff-a750-4e04-9e2d-fab40d6e931b  # 重建+探针+15步门禁+部署+线上回读（编排脚本 build\_r92_run_all.py）
- bg_f917b5ae-e26b-422b-8657-5c95a9b7ad76  # 等 build\_r92_final_report.txt 落盘
until_ms: 1797600000000
resume_actions:
- 读 build\_r92_final_report.txt 取终值
- python build\_r92_fill_handoff.py 回填 handoff §6
- python build\_r92_commit.py "<英文标题>"
- 回答正文给出接力 prompt（只给全路径指针）
