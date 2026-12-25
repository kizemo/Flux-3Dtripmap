#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N36：n7_probe.mjs 的整页截图加大超时。

背景（见 docs/handoff-2026-12-25-n36-round11-*.md §9-4）：
  全国概览页在无头 Edge + SwiftShader 下单次整页截图实测要 20.4~25.9 秒
  （N35 基线构建与 N36 构建 A/B 同一量级 ⇒ 非 N36 引入），
  而 Playwright 默认截图超时是 30 秒 ⇒ 机器一有负载就必然超时，
  探针在截图这一**取件步骤**上中断，后续断言根本没机会跑。

  这里只放宽「截图取件」的超时，**不放宽任何断言阈值**：
  n7 的 32 条判据与取值逻辑一行未动。

用法：py -3 -X utf8 reports/_patch_n36_probe_n7.py
"""
import io
import re
import sys

TARGET = 'reports/n7_probe.mjs'
TIMEOUT = 120000

with io.open(TARGET, 'r', encoding='utf-8', newline='') as f:
    src = f.read()

if re.search(r"page\.screenshot\(\{[^}]*timeout:", src):
    print('SKIP: screenshot call sites already carry an explicit timeout')
    sys.exit(0)

pattern = re.compile(r"page\.screenshot\(\{ path: path\.join\(OUT, '([^']+)'\) \}\)")
matches = pattern.findall(src)
if not matches:
    print('FAIL: no screenshot call site found')
    sys.exit(1)

def repl(m):
    return ("page.screenshot({ path: path.join(OUT, '%s'), timeout: %d })"
            % (m.group(1), TIMEOUT))

out = pattern.sub(repl, src)
with io.open(TARGET, 'w', encoding='utf-8', newline='') as f:
    f.write(out)

print('PATCHED %d screenshot call sites -> timeout %d ms' % (len(matches), TIMEOUT))
for name in matches:
    print('  - %s' % name)
