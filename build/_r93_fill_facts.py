# -*- coding: utf-8 -*-
"""把 build/_r93_final_facts.txt 转成 markdown，填进 handoff-2026-12-18g.md 的 §5 占位符。"""
import io
import re
import sys

FACTS = r"G:\SH_tripmap\build\_r93_final_facts.txt"
DOC = r"G:\SH_tripmap\docs\handoff-2026-12-18g.md"
PLACEHOLDER = "<!-- FINAL-FACTS -->"


def to_md(text):
    out = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("----") and line.endswith("----"):
            out.append("")
            out.append("**%s**" % line.strip("- "))
            out.append("")
            continue
        if line[:1].isspace():
            out.append("- `%s`" % line.strip())
            continue
        m = re.match(r"^(.*?)\s{2,}(\S.*)$", line)
        if m:
            out.append("| %s | %s |" % (m.group(1).strip(), m.group(2).strip()))
        else:
            out.append(line)
    # 表格前后补空行
    fixed = []
    for i, l in enumerate(out):
        if l.startswith("| ") and (i == 0 or not out[i - 1].startswith("| ")):
            fixed.append("")
            fixed.append("| 项 | 值 |")
            fixed.append("| --- | --- |")
        fixed.append(l)
    return "\n".join(fixed)


def main():
    with io.open(FACTS, encoding="utf-8-sig") as f:
        facts = f.read()
    md = to_md(facts)
    with io.open(DOC, encoding="utf-8") as f:
        doc = f.read()
    if PLACEHOLDER not in doc:
        print("ERROR: 占位符不存在，文档已填过或被改")
        return 2
    header = (
        "以下全部为**盘上回读**的终值（采集脚本 `build/_r93_final_facts.py`，"
        "输出 `build/_r93_final_facts.txt`），采集时间见下表首行。\n"
    )
    doc = doc.replace(PLACEHOLDER, header + md)
    with io.open(DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)
    print("FILLED ok, doc bytes =", len(doc.encode("utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
