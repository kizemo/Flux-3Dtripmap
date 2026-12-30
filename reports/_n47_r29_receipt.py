# -*- coding: utf-8 -*-
"""N47 round28/29 回执回填：把台账第 56 条 ⑥ 与交接文档 §6 的「提交推送」段落
替换为真实提交号（盘上 git 回读，不手抄）。用法：
    py -3 -X utf8 reports/_n47_r29_receipt.py <主提交sha> [回执提交sha]
"""
import os
import re
import subprocess
import sys

ROOT = r"F:\soft\00selfmade\Flux_3Dtripmap"
os.chdir(ROOT)
LEDGER = os.path.join(ROOT, "docs", "plan-national-map-2026-12-20.md")
HANDOFF = os.path.join(ROOT, "docs", "handoff-2026-12-30-n47-round29-geo-policy-and-no-view-change.md")

if len(sys.argv) < 2:
    print("usage: _n47_r29_receipt.py <main_sha> [receipt_sha]")
    sys.exit(1)
sha1 = sys.argv[1]
sha2 = sys.argv[2] if len(sys.argv) > 2 else None


def git(*a):
    r = subprocess.run(["git"] + list(a), cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip()


subject = git("log", "-1", "--pretty=%s", sha1)
if sha2:
    text = ("主提交 `%s`（%s）已推送；本条回执提交 `%s`（回执自洽补记）。"
            % (sha1, subject, sha2))
else:
    text = ("主提交 `%s`（%s）已推送（`git push origin main` EXIT=0，工作区与 `origin/main` 同步）；"
            "台账/交接的回执提交号见后续补记。" % (sha1, subject))


def rewrite(path, pattern, repl):
    with open(path, "rb") as f:
        raw = f.read()
    crlf = b"\r\n" in raw
    t = raw.decode("utf-8").replace("\r\n", "\n")
    t2, n = re.subn(pattern, repl, t, count=1)
    if n != 1:
        print("ABORT: pattern not found in %s" % path)
        return False
    out = t2.replace("\n", "\r\n") if crlf else t2
    with open(path, "wb") as f:
        f.write(out.encode("utf-8"))
    print("OK %s (replaced=%d, crlf=%s)" % (os.path.basename(path), n, crlf))
    return True


ok = rewrite(LEDGER, r"⑥\*\*提交推送\*\*：[^。]*。", "⑥**提交推送**：" + text)
ok = rewrite(HANDOFF, r"提交推送：[^。]*。", "提交推送：" + text) and ok
sys.exit(0 if ok else 2)
