# -*- coding: utf-8 -*-
"""N35 收尾补记：把「n7 串行回归整页截图超时、单独复跑 32/32 PASS」如实写回
- docs/handoff-2026-12-25-n35-round10-icon-label-priority-far-label.md（不入库，仅文档）
- docs/plan-national-map-2026-12-20.md 台账第 36 条（入库）

两阶段：先在内存改完并校验命中数，再统一写盘。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HANDOFF = os.path.join(ROOT, "docs", "handoff-2026-12-25-n35-round10-icon-label-priority-far-label.md")
PLAN = os.path.join(ROOT, "docs", "plan-national-map-2026-12-20.md")

FLAKE = "**一处环境抖动（已排除）**：串行回归里 n7 在整页截图取帧处超时（`page.screenshot: Timeout 30000ms exceeded`），其前的 11 条断言全部 PASS；**单独复跑 n7 得 32/32 PASS（首屏 ready 10112ms）** ⇒ 判定为环境抖动（与 N34 handoff §143 记录的现象同类：整页截图取帧在 SwiftShader 软件渲染下偶发 30s 超时，每轮只中一套），**不是本轮改动引入的回退**。"

HOOK_1 = (
    "；n7 串行回归中在整页截图取帧处超时（其前 11 条断言全 PASS），"
    "单独复跑 32/32 PASS（ready 10112ms）—— 判定为环境抖动、非本轮回退；n0 TOTAL=31 FAIL=0 |"
)
HOOK_2 = "> 回归原始日志：`reports/_n31_logs/{n30,n28,n27,n25,n7,n0}_probe.txt`；构建产物 `dist/cn/index.html` 1042438 B。\n"
HOOK_3 = (
    "14. **标签的 `pointerdown` 里调了 `e.preventDefault()` ⇒ 浏览器派生的 `click` 事件根本不会到**"
)
HOOK_4 = "- **线上验收**：未做（未部署 ⇒ 无新版本可验）。\n"

PIT_15 = (
    "\n15. **整页截图取帧会偶发 30s 超时**：串行回归跑六套时，n7 在 `page.screenshot` 处超时退出（其前的断言全 PASS）；"
    "单独复跑同一套即 32/32 PASS ⇒ 判定为环境抖动（SwiftShader 软件渲染整页取帧慢），"
    "**不要据此判回退**；要确认就单独复跑那一套再看断言行数。"
)

RECEIPT = (
    "- **回归环境抖动已排除**：n7 在串行回归里整页截图超时，单独复跑 32/32 PASS（详见 §7.3）。\n"
)

PLAN_OLD = "；n7 PASS / 省级视图映射覆盖 34 省 + 上海 / 35；n0 TOTAL=31 FAIL=0。"
PLAN_NEW = (
    "；n7 串行回归中在整页截图取帧处超时（其前 11 条断言全 PASS），单独复跑 32/32 PASS（ready 10112ms）"
    "—— 判定为环境抖动、非本轮回退；n0 TOTAL=31 FAIL=0。"
)


def read(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(p, s):
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        f.write(s)


def main():
    edits = []  # (path, old, new, count_expected)

    # ---- handoff ----
    h = read(HANDOFF)
    assert "；n7 PASS / 省级视图映射覆盖 34 省 + 上海 / 35；n0 TOTAL=31 FAIL=0 |" in h, "handoff 7.3 行未命中"
    h = h.replace(
        "；n7 PASS / 省级视图映射覆盖 34 省 + 上海 / 35；n0 TOTAL=31 FAIL=0 |",
        HOOK_1,
    )
    assert HOOK_2 in h, "handoff 7.3 脚注未命中"
    h = h.replace(HOOK_2, HOOK_2 + "\n" + FLAKE + "\n")
    assert HOOK_3 in h, "handoff §9 第14条未命中"
    h = h.replace(HOOK_3, HOOK_3 + PIT_15)
    assert HOOK_4 in h, "handoff §13 回执未命中"
    h = h.replace(HOOK_4, HOOK_4 + RECEIPT)
    edits.append((HANDOFF, h))

    # ---- plan 台账第36条 ----
    p = read(PLAN)
    assert PLAN_OLD in p, "台账第36条 n7 片段未命中"
    p = p.replace(PLAN_OLD, PLAN_NEW)
    edits.append((PLAN, p))

    for path, content in edits:
        write(path, content)
        print("WROTE %s bytes=%d" % (os.path.relpath(path, ROOT), len(content.encode("utf-8"))))
    print("N7NOTE OK")


if __name__ == "__main__":
    sys.exit(main())
